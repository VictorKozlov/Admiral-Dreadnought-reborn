"""Local board model shared by the command line and HTTP API. Python 3.10+."""
import json
import re
import sqlite3
from contextlib import closing
from copy import deepcopy
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "docs" / "board"
DB = ROOT / ".kanban" / "board.sqlite3"
SEED = json.loads((WEB / "seed.json").read_text(encoding="utf-8"))
STATES = SEED["states"]
LIMIT = 5_000_000
APP_ID = 0x55414431  # UAD1
VERSION = 1
SCHEMA = "dreadnoughts-board"
EPIC = dict(name="", goal="", gate="", color="#226960", pages=[])
TASK = dict(epic="", title="", description="", deliverable="", kind="Engineering",
            priority="P1", size="S", scope="Project", owner="DEV", assignee="",
            status="Backlog", criteria=[], checks=[], gate="", passed=False,
            note="", requires=[], related=[], files=[], pages=[])
EPIC_ID = r"[A-Z][A-Z0-9]{0,9}"
TASK_ID = EPIC_ID + r"-[0-9]{2,10}"


class Conflict(ValueError):
    """A newer revision exists."""


def need(condition, message):
    if not condition:
        raise ValueError(message)


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def initial():
    return dict(tasks=deepcopy(SEED["tasks"]), epics=deepcopy(SEED["epics"]), counters={})


def index(items, pattern):
    result = {}
    need(isinstance(items, list), "Expected a list of records")
    for item in items:
        key = item.get("id") if isinstance(item, dict) else None
        need(isinstance(key, str) and re.fullmatch(pattern, key), "Invalid item ID")
        need(key not in result, f"Duplicate ID {key}")
        result[key] = item
    return result


def check_fields(item, defaults):
    key = item["id"]
    need(set(item) == set(defaults) | {"id"}, f"{key} has missing or unknown fields")
    for field, default in defaults.items():
        value = item[field]
        need(type(value) is type(default), f"Invalid {field} on {key}")
        if isinstance(value, str):
            need(len(value) <= 40000 and "\x00" not in value, f"Invalid {field} on {key}")
        if isinstance(value, list):
            subtype = {"checks": bool, "pages": int}.get(field, str)
            for entry in value:
                need(type(entry) is subtype, f"Invalid {field} on {key}")
                if subtype is str:
                    need(entry.strip() and len(entry) <= 4000, f"Empty or long {field} on {key}")
            if field != "checks":
                need(len(set(value)) == len(value), f"Duplicate {field} on {key}")
    need(all(str(p) in SEED["pages"] for p in item["pages"]), "Unknown review page")


def dependencies(tasks):
    try:
        return list(TopologicalSorter({k: t["requires"] for k, t in tasks.items()}).static_order())
    except CycleError as error:
        raise ValueError("Circular dependency: " + " → ".join(error.args[1])) from None


def blocked(task, tasks):
    return any(tasks[k]["status"] != "Done" for k in task["requires"])


def validate(doc):
    need(isinstance(doc, dict) and set(doc) == {"tasks", "epics", "counters"}, "Invalid board")
    epics = index(doc["epics"], EPIC_ID)
    tasks = index(doc["tasks"], TASK_ID)
    numbers = doc["counters"]
    need(isinstance(numbers, dict) and all(
        re.fullmatch(EPIC_ID, key) and type(n) is int and 0 <= n < 10**10
        for key, n in numbers.items()), "Invalid ID counters")
    for key, epic in epics.items():
        check_fields(epic, EPIC)
        need(epic["name"].strip() and len(epic["name"]) <= 90, "Enter an epic name up to 90 characters")
        need(re.fullmatch(r"#[a-fA-F0-9]{6}", epic["color"]), "Use a six-digit color")
    for key, t in tasks.items():
        check_fields(t, TASK)
        prefix, n = key.split("-")
        numbers[prefix] = max(numbers.get(prefix, 0), int(n))
        need(t["epic"] in epics and t["owner"] in SEED["roles"], f"Unknown epic or role on {key}")
        need(t["title"].strip() and len(t["title"]) <= 200, "Enter a title up to 200 characters")
        need(t["priority"] in ("P0", "P1", "P2") and t["size"] in ("S", "M", "L"), "Invalid priority or size")
        need(t["kind"].strip() and t["scope"].strip(), "Enter a type and scope")
        need(t["status"] in STATES, f"Invalid status on {key}")
        need(len(t["criteria"]) == len(t["checks"]), f"Check count differs from criteria on {key}")
        need(set(t["files"]) <= SEED["paths"].keys(), f"Unknown project reference on {key}")
        refs = set(t["requires"] + t["related"])
        need(key not in refs and refs <= tasks.keys(), f"Self link or unknown task on {key}")
        need(not t["passed"] or t["gate"].strip(), "There is no gate to pass")
        if t["status"] == "Done":
            need(all(t["checks"]) and t["note"].strip() and (not t["gate"] or t["passed"]),
                 f"{key} needs all checks, evidence and any release gate")
    dependencies(tasks)
    for key, t in tasks.items():
        need(all(key in tasks[r]["related"] for r in t["related"]), f"One-sided link on {key}")
        need(t["status"] == "Backlog" or not blocked(t, tasks), f"Finish dependencies of {key} first")
    need(len(compact(doc).encode()) < LIMIT - 1024, "Board exceeds the 5 MB storage limit")


def cascade(tasks, previously_blocked, edited):
    """Reverse dependent progress when reopened. Only promote newly unblocked tasks."""
    affected = []
    for key in dependencies(tasks):
        task = tasks[key]
        if key == edited:
            continue
        if blocked(task, tasks) and task["status"] != "Backlog":
            task.update(status="Backlog", passed=False, checks=[False] * len(task["checks"]))
        elif key in previously_blocked and not blocked(task, tasks) and task["status"] == "Backlog":
            task["status"] = "Ready"
        else:
            continue
        affected.append(key)
    return affected


def change(doc, method, collection, key, fields):
    need(isinstance(fields, dict), "Expected an object containing changed fields")
    creating = method == "POST"
    deleting = method == "DELETE"
    is_task = collection == "tasks"
    defaults = TASK if is_task else EPIC
    tasks = {t["id"]: t for t in doc["tasks"]}
    epics = {e["id"]: e for e in doc["epics"]}
    items = tasks if is_task else epics
    fields = dict(fields)
    before = {k for k, t in tasks.items() if blocked(t, tasks)}
    if creating:
        if is_task:
            prefix = fields.get("epic")
            need(isinstance(prefix, str) and prefix in epics, "Choose an existing epic")
            key = f'{prefix}-{doc["counters"].get(prefix, 0) + 1:02d}'
        else:
            key = fields.pop("id", "")
            need(isinstance(key, str) and re.fullmatch(EPIC_ID, key), "Use 1–10 uppercase letters or digits, starting with a letter")
        need(key not in items, f"{key} already exists")
        items[key] = dict(deepcopy(defaults), id=key)
        doc[collection].append(items[key])
    if key not in items:
        raise KeyError(key)
    item = items[key]
    unknown = set(fields) - defaults.keys()
    need(not unknown, "Unknown fields: " + ", ".join(sorted(unknown)))
    if deleting:
        need(not fields, "Delete takes no fields")
        if not is_task:
            need(not any(t["epic"] == key for t in tasks.values()), "Move or delete this epic’s tasks first")
        doc[collection].remove(items.pop(key))
        if is_task:
            for t in tasks.values():
                for link in ("requires", "related"):
                    if key in t[link]:
                        t[link].remove(key)
    else:
        previous = deepcopy(item)
        item.update(fields)
        if is_task:
            if "criteria" in fields and "checks" not in fields:
                old = dict(zip(previous["criteria"], previous["checks"]))
                need(isinstance(item["criteria"], list) and all(isinstance(c, str) for c in item["criteria"]), "Invalid criteria")
                item["checks"] = [old.get(c, False) for c in item["criteria"]]
            if item["gate"] != previous["gate"] and "passed" not in fields:
                item["passed"] = False
            check_fields(item, TASK)
            for r in set(previous["related"]) ^ set(item["related"]):
                need(r in tasks and r != key, "Invalid related task")
                if r in item["related"]:
                    tasks[r]["related"].append(key)
                else:
                    tasks[r]["related"].remove(key)
            need(set(item["requires"]) <= tasks.keys(), "Unknown prerequisite")
            if "status" not in fields:
                if blocked(item, tasks):
                    item.update(status="Backlog", passed=False)
                elif key in before:
                    item["status"] = "Ready"
                elif previous["status"] == "Done" and any(
                        item[f] != previous[f] for f in ("criteria", "gate", "requires", "checks", "passed")):
                    item.update(status="Review", passed=False)
            if previous["status"] == "Done" and item["status"] != "Done":
                item["passed"] = False
    affected = cascade(tasks, before, key) if is_task else []
    return {"id": key, **({"affected": affected} if affected else {})}



def restore(payload, current):
    need(isinstance(payload, dict), "Expected a board backup")
    schema = payload.get("schema")
    if schema == SCHEMA:
        need(type(payload.get("version")) is int and payload.get("version") == VERSION, "Unsupported backup version")
        doc = payload.get("board")
        validate(doc)
        # Never reuse an ID that was allocated after this backup.
        for k, n in current["counters"].items():
            doc["counters"][k] = max(n, doc["counters"].get(k, 0))
        return doc
    raise ValueError("Expected a Dreadnoughts board backup")


class Store:
    """An append-only revision per transaction, retaining the latest 20 snapshots."""

    def __init__(self, path=DB):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            app = db.execute("PRAGMA application_id").fetchone()[0]
            need(app == (APP_ID if version else 0), "Database belongs to another application")
            if version == 0:
                need(not db.execute("SELECT 1 FROM sqlite_master").fetchone(), "Unrecognized database")
                doc = initial()
                validate(doc)
                sql = (WEB / "schema.sql").read_text(encoding="utf-8")
                for statement in sql.split(";"):
                    if statement.strip():
                        db.execute(statement)
                db.execute(f"PRAGMA application_id={APP_ID}")
                db.execute("INSERT INTO revisions(action,document) VALUES('Initial board',?)", (compact(doc),))
                db.execute(f"PRAGMA user_version={VERSION}")
            else:
                need(version == VERSION, "Unsupported database version. Existing file left untouched.")
            self.latest(db)

    def connect(self):
        return sqlite3.connect(self.path, timeout=5)

    @staticmethod
    def latest(db):
        row = db.execute("SELECT revision, document FROM revisions ORDER BY revision DESC LIMIT 1").fetchone()
        need(row, "Missing board revision")
        doc = json.loads(row[1])
        validate(doc)
        return row[0], doc

    def read(self):
        with closing(self.connect()) as db:
            return self.latest(db)

    def head(self):
        with closing(self.connect()) as db:
            rev, saved, action = db.execute(
                "SELECT revision,saved,action FROM revisions ORDER BY revision DESC LIMIT 1").fetchone()
            return dict(revision=rev, saved=saved, action=action)

    def write(self, method, route, data, expected=None):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            rev, doc = self.latest(db)
            if expected is not None and expected != rev:
                raise Conflict(f"Board changed to revision {rev}. Refresh before saving.")
            original = compact(doc)
            result = {}
            if method == "POST" and route == "restore":
                doc = restore(data, doc)
                action = "Import backup"
            elif method == "POST" and route == "undo":
                row = db.execute("SELECT document FROM revisions WHERE revision=?", (rev-1,)).fetchone()
                need(row, "No earlier revision")
                doc = restore(dict(schema=SCHEMA, version=VERSION, board=json.loads(row[0])), doc)
                action = "Undo revision " + str(rev)
            else:
                group, _, key = route.partition("/")
                need(group in ("tasks", "epics") and ((method == "POST" and not key) or
                     (method in ("PATCH", "DELETE") and key)), "Invalid write route")
                result = change(doc, method, group, key, data)
                action = {"POST": "Add", "DELETE": "Delete", "PATCH": "Edit"}[method] + " " + result["id"]
            validate(doc)
            encoded = compact(doc)
            if original != encoded:
                # Old snapshots remain readable. Check the aggregate note
                # length on writes before allocating the new SQL revision.
                from ridgeline_board import portable_description
                for task in doc["tasks"]:
                    portable_description(task)
                rev += 1
                db.execute("INSERT INTO revisions(revision,action,document) VALUES(?,?,?)", (rev, action, encoded))
                db.execute("DELETE FROM revisions WHERE revision<=?", (rev-20,))
            return dict(revision=rev, **result)

    def changes(self, since):
        """Compare endpoints, returning only IDs. A stale cursor requires a fresh list."""
        with closing(self.connect()) as db, db:
            db.execute("BEGIN")
            rev, current = self.latest(db)
            need(0 < since <= rev, "Expected a known positive revision")
            if since == rev:
                return {"revision": rev}
            row = db.execute("SELECT document FROM revisions WHERE revision=?", (since,)).fetchone()
        if not row:
            return {"revision": rev, "refresh": True}
        previous = json.loads(row[0])
        result = {"revision": rev}
        for group in ("tasks", "epics"):
            old = {t["id"]: t for t in previous[group]}
            new = {t["id"]: t for t in current[group]}
            # A reverse link is derived, so both endpoints may need updating.
            changed = {k for k, value in new.items() if old.get(k) != value}
            if group == "tasks":
                for k in (changed | (old.keys() - new.keys())):
                    changed.update(set(old.get(k, {}).get("requires", ())) ^
                                   set(new.get(k, {}).get("requires", ())))
            changed.intersection_update(new)
            removed = sorted(old.keys() - new.keys())
            if changed or removed:
                result[group] = {"changed": sorted(changed), "deleted": removed}
        return result

    def query(self, route, params=None):
        if route == "revision":
            return self.head()
        if route == "changes":
            return self.changes(int((params or {}).get("since", 0)))
        rev, doc = self.read()
        if route == "board":
            return dict(schema=SCHEMA, version=VERSION, revision=rev, board=doc)
        params = params or {}
        group, _, key = route.partition("/")
        if group not in ("tasks", "epics"):
            raise KeyError(route)
        items = doc[group]
        if group == "tasks":
            lookup = {t["id"]: t for t in items}
            for t in items:
                t["unlocks"] = []
            for t in items:
                for dep in t["requires"]:
                    lookup[dep]["unlocks"].append(t["id"])
            default = "id,status,title"
        else:
            default = "id,name"
        fields = params.get("fields") or ("" if key else default)
        allowed = set(TASK) | {"id", "unlocks"} if group == "tasks" else set(EPIC) | {"id"}
        need(not params.keys() - {"fields", "limit", "offset", "q", "status", "epic", "priority", "assignee", "owner"},
             "Unsupported query parameter")
        names = [f.strip() for f in fields.split(",")] if fields else []
        need(set(names) <= allowed, "Unknown projection field")

        def project(row):
            return {f: row[f] for f in names} if names else row

        if key:
            for row in items:
                if row["id"] == key:
                    return dict(revision=rev, item=project(row))
            raise KeyError(key)
        for param in ("status", "epic", "priority", "assignee", "owner"):
            if param in params:
                need(param in allowed, "Invalid filter")
                items = [r for r in items if r[param].casefold() == params[param].casefold()]
        if params.get("q"):
            q = params["q"].casefold()
            items = [r for r in items if q in " ".join(map(str, r.values())).casefold()]
        offset, limit = int(params.get("offset", 0)), int(params.get("limit", 15))
        need(offset >= 0 and 1 <= limit <= 100, "Use offset >= 0 and limit 1–100")
        return dict(revision=rev, total=len(items), items=[project(r) for r in items[offset:offset+limit]])
