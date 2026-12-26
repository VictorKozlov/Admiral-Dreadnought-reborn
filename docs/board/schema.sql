-- These statements run within Store's BEGIN IMMEDIATE on first startup.
CREATE TABLE revisions (
    revision INTEGER PRIMARY KEY,
    saved TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    action TEXT NOT NULL,
    document TEXT NOT NULL CHECK(json_valid(document))
);

CREATE VIEW current_epics AS
SELECT e.value ->> '$.id' AS id, e.value ->> '$.name' AS name,
       e.value ->> '$.goal' AS goal, e.value ->> '$.gate' AS gate
FROM revisions r, json_each(r.document, '$.epics') e
WHERE r.revision = (SELECT max(revision) FROM revisions);

CREATE VIEW current_tasks AS
SELECT r.revision, t.value ->> '$.id' AS id, t.value ->> '$.epic' AS epic,
       t.value ->> '$.title' AS title, t.value ->> '$.priority' AS priority,
       t.value ->> '$.status' AS status, t.value ->> '$.scope' AS area,
       t.value ->> '$.owner' AS owner, t.value ->> '$.assignee' AS assignee,
       t.value ->> '$.note' AS evidence, t.value AS task
FROM revisions r, json_each(r.document, '$.tasks') t
WHERE r.revision = (SELECT max(revision) FROM revisions);

CREATE VIEW open_dependencies AS
SELECT t.id AS task_id, dep.id AS prerequisite, dep.status
FROM current_tasks t, json_each(t.task, '$.requires') d
JOIN current_tasks dep ON dep.id = d.value WHERE dep.status <> 'Done';
