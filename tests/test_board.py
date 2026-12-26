from contextlib import closing
from http.client import HTTPConnection
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
from kanban_store import SEED, Store, Conflict
from kanban import make_server
from plan_api import graph, index, merge, CODES


class BoardTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"board.sqlite3"
        self.store = Store(self.path)

    def test_schema_and_references(self):
        with closing(self.store.connect()) as db:
            for view, count in [("current_tasks", 65), ("current_epics", 11)]:
                self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {view}").fetchone()[0], count)
            self.assertTrue(db.execute("SELECT COUNT(*) FROM open_dependencies").fetchone()[0] > 0)
        for name in SEED["paths"].values():
            self.assertTrue((ROOT/name).is_file(), name)

    def test_live_state_and_undo(self):
        add = self.store.write("POST", "tasks", dict(epic="ECO", title="Test"), 1)
        self.assertEqual(add["id"], "ECO-07")
        other = Store(self.path)
        with self.assertRaises(Conflict):
            other.write("PATCH", "tasks/ECO-07", {"title":"Stale"}, 1)
        other.write("POST", "undo", {}, 2)
        self.assertEqual(self.store.write("POST", "tasks", dict(epic="ECO", title="New"), 3)["id"], "ECO-08")
        self.assertEqual(self.store.query("tasks/ECO-08")["item"]["title"], "New")
        self.store.write("DELETE", "tasks/ECO-08", {}, 4)
        self.assertEqual(other.head()["revision"], 5)

    def test_plan_is_reachable_and_merge_preserves_existing_work(self):
        before = self.store.query("board")
        doc = before["board"]
        self.assertEqual(len(graph(index(doc["tasks"]))), 52)
        doc["epics"] = [e for e in doc["epics"] if e["id"] not in CODES]
        doc["tasks"] = [t for t in doc["tasks"] if t["scope"] != "Campaign simulator"]
        self.assertEqual(len(doc["tasks"]), 24)
        doc["counters"] = {k:v for k,v in doc["counters"].items() if k not in CODES}
        doc["counters"]["SIM"] = 5
        doc["tasks"][0]["assignee"] = "Existing tester"
        after, diff = merge(before, SEED)
        self.assertEqual((len(diff["epics"]), len(diff["tasks"])), (6, 41))
        self.assertEqual(after["board"]["tasks"][:24], doc["tasks"])
        self.assertEqual(merge(after, SEED)[0], after)
        self.store.write("POST", "restore", after, 1)
        self.assertEqual(self.store.query("board")["board"], after["board"])
        collision = after["board"]["tasks"][-1]
        collision["title"] = "Other work"
        with self.assertRaises(ValueError):
            merge(after, SEED)

    def test_historical_plan_upgrade_preserves_assignment_and_user_links(self):
        before = self.store.query("board")
        doc = before["board"]
        new = {"WORLD-05", "RULE-06"}
        doc["tasks"] = [r for r in doc["tasks"] if r["id"] not in new]
        for r in doc["tasks"]:
            r["requires"] = [k for k in r["requires"] if k not in new]
        doc["counters"].update(WORLD=4,RULE=5)
        old = index(doc["tasks"])["WORLD-01"]
        old["assignee"] = "Existing tester"
        old["requires"].append("RULE-01")
        after, diff = merge(before, SEED)
        self.assertEqual(set(diff["tasks"]), new)
        upgraded = index(after["board"]["tasks"])["WORLD-01"]
        self.assertEqual(upgraded["requires"], old["requires"]+["WORLD-05"])
        self.assertEqual(upgraded["assignee"],old["assignee"])
        self.assertEqual(merge(after,SEED)[0],after)

    def test_dependency_changes_and_rollback(self):
        for key, change in [("ECO-01", {"requires":["ECO-03"]}), ("ECO-04", {"status":"Ready"}),
                            ("ECO-03", {"status":"Done"})]:
            with self.assertRaises(ValueError):
                self.store.write("PATCH", "tasks/"+key, change, 1)
        self.assertEqual(self.store.head()["revision"], 1)
        self.store.write("PATCH", "tasks/ECO-01", {"status":"Ready"}, 1)
        self.assertEqual(self.store.query("tasks/SIM-01")["item"]["status"], "Backlog")
        self.store.write("POST", "undo", {}, 2)
        self.assertEqual(self.store.query("tasks/SIM-01")["item"]["status"], "Done")

    def test_isolation_and_revision_limit(self):
        with self.assertRaises(ValueError):
            self.store.write("POST", "restore", {"schema":"another-board"}, 1)
        foreign = self.path.parent/"foreign.sqlite3"
        with closing(sqlite3.connect(foreign)) as db:
            db.execute("PRAGMA user_version=1")
        with self.assertRaises(ValueError):
            Store(foreign)
        for n in range(22):
            self.store.write("PATCH", "tasks/ECO-02", dict(note=str(n)))
        with closing(self.store.connect()) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM revisions").fetchone()[0], 20)

    def test_api(self):
        server = make_server(self.store, 0)
        t = Thread(target=server.serve_forever, daemon=True)
        t.start()
        self.addCleanup(server.server_close)
        self.addCleanup(t.join, 3)
        self.addCleanup(server.shutdown)

        def call(path, expected=200, method="GET", body=None, **headers):
            with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=4)) as client:
                client.request(method, path, json.dumps(body) if body is not None else None,
                               headers={"Content-Type":"application/json", **headers})
                response = client.getresponse()
                data = response.read()
                self.assertEqual(response.status, expected, data[:130])
                if data and response.getheader("Content-Type").startswith("application/json"):
                    return json.loads(data)

        for path in ["/", "/board.js", "/board.css", "/economy", "/lab.js", "/lab.css", "/reference/Economy"]:
            call(path)
        call("/api/board", 403, Origin="https://unrelated.example")
        call("/api/board", 403, Host="unrelated.example")
        call("/reference/../.kanban/board.sqlite3", 404)
        call("/api/simulate?months=400", 400)
        call("/api/simulate?tech=10&tech=20", 400)
        self.assertEqual(len(call("/api/simulate?months=4")["trial"]["rows"]), 4)
        task = "/api/tasks/ECO-02"
        call(task, 428, "PATCH", {"note":"new"})
        call(task, 200, "PATCH", {"note":"new"}, **{"If-Match":"1"})
        call(task, 409, "PATCH", {"note":"old"}, **{"If-Match":"1"})
        self.assertEqual(call(task)["item"]["note"], "new")
        self.assertEqual(call("/api/tasks?status=Ready")["total"],
                         sum(t["status"] == "Ready" for t in SEED["tasks"]))
        self.assertIn("ECO-02", call("/api/tasks/ECO-03")["item"]["requires"])
