"""Validation shared by all SQLite writes, including full restores."""

from datetime import date
import json

EMPTY = dict(format="ridgeline/1", name="", tasks=[], epics=[], nextTask=1, nextEpic=1)
STATUSES = ("Backlog", "Ready", "In progress", "Review", "Done")
PRIORITIES = ("Low", "Medium", "High", "Urgent")
LIMIT = 2_000_000


def check(condition, error="Invalid board data"):
    if not condition:
        raise ValueError(error)


def fields(obj, names):
    check(isinstance(obj, dict) and obj.keys() == set(names.split()), "Unexpected or missing fields")


def number(value, low=1, high=999_999_999):
    check(type(value) is int and low <= value <= high, "Invalid number")
    return value


def string(value, size, required=False):
    check(isinstance(value, str) and len(value.encode("utf-16-le")) <= 2 * size
          and "\0" not in value and (not required or value.strip()), "Invalid or missing text")


def items(value):
    check(isinstance(value, list), "Expected an array")
    return value


def index(rows, counter):
    number(counter)
    result = {}
    for row in items(rows):
        check(isinstance(row, dict))
        key = number(row.get("id"))
        check(key < counter and key not in result, "Duplicate ID or invalid counter")
        result[key] = row
    return result


def validate(board):
    fields(board, "format name tasks epics nextTask nextEpic")
    check(board["format"] == EMPTY["format"], "Incompatible backup format")
    string(board["name"], 100)
    epics = index(board["epics"], board["nextEpic"])
    tasks = index(board["tasks"], board["nextTask"])
    for epic in epics.values():
        fields(epic, "id name description color")
        string(epic["name"], 80, True)
        string(epic["description"], 10000)
        number(epic["color"], 0, 5)

    # Kahn's algorithm avoids recursion limits on long prerequisite chains.
    children = {key: [] for key in tasks}
    degree = {}
    for key, task in tasks.items():
        fields(task, "id title description status priority assignee due epic labels checklist requires")
        string(task["title"], 200, True)
        string(task["description"], 10000)
        string(task["assignee"], 80)
        check(task["status"] in STATUSES and task["priority"] in PRIORITIES, "Invalid status or priority")
        check(task["epic"] is None or number(task["epic"]) in epics, "Missing epic")
        string(task["due"], 10)
        if task["due"]:
            check(date.fromisoformat(task["due"]).isoformat() == task["due"], "Invalid date")
        for label in items(task["labels"]):
            string(label, 40, True)
            check("," not in label, "Invalid label")
        for step in items(task["checklist"]):
            fields(step, "text done")
            string(step["text"], 300, True)
            check(type(step["done"]) is bool)
            check(task["status"] != "Done" or step["done"], "Finish the checklist first")
        parents = items(task["requires"])
        for parent in parents:
            check(number(parent) in tasks and parent != key, "Invalid prerequisite")
            check(task["status"] != "Done" or tasks[parent].get("status") == "Done",
                  "A completed task has open prerequisites")
            children[parent].append(key)
        degree[key] = len(parents)
        check(len(set(parents)) == len(parents), "Repeated prerequisite")

    ready = [key for key in tasks if not degree[key]]
    while ready:
        for child in children[ready.pop()]:
            degree[child] -= 1
            if not degree[child]:
                ready.append(child)
    check(not any(degree.values()), "Circular prerequisites")
    raw = json.dumps(board, ensure_ascii=False, separators=(",", ":"))
    check(len(raw.encode()) <= LIMIT, "Board exceeds the 2 MB limit")
    return raw
