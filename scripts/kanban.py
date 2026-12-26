"""Dreadnoughts project board. Run 'python scripts/kanban.py --help'."""
import argparse
import json
import hashlib
import sqlite3
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qsl, urlsplit
from urllib.request import urlopen

from kanban_store import DB, EPIC, LIMIT, ROOT, SEED, TASK, WEB, Conflict, Store, compact, need

PORT = 8774
STATIC = {"": ("Board.html", "text/html"), "/": ("Board.html", "text/html"),
          "/Board.html": ("Board.html", "text/html"), "/board.js": ("board.js", "text/javascript"),
          "/board.css": ("board.css", "text/css"), "/lab.js": ("lab.js", "text/javascript"),
          "/lab.css": ("lab.css", "text/css"), "/economy": ("economy.html", "text/html")}

sys.path.insert(0, str(ROOT))
from economy.model import simulate


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *args):
        pass

    def reply(self, status, data, mime="application/json", policy=None):
        if not isinstance(data, bytes):
            data = compact(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", policy or
                         "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'")
        self.end_headers()
        self.wfile.write(data)

    def request_api(self):
        host = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host") != host or self.headers.get("Origin", "http://" + host) != "http://" + host:
            return self.reply(403, {"error": "Local requests only"})
        parsed = urlsplit(self.path)
        path = parsed.path
        if self.command == "GET":
            if path in STATIC:
                name, mime = STATIC[path]
                return self.reply(200, (WEB / name).read_bytes(), mime)
            if path.startswith("/reference/"):
                alias = path.removeprefix("/reference/")
                if alias == "Lab":
                    return self.reply(200, (WEB / "economy.html").read_bytes(), "text/html")
                file = (ROOT / SEED["paths"][alias]).resolve()
                if not file.is_relative_to(ROOT) or not file.is_file():
                    raise KeyError(alias)
                mime = "text/html" if file.suffix == ".html" else "text/plain"
                return self.reply(200, file.read_bytes(), mime,
                                  "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:; frame-ancestors 'none'")
            if path == "/api/identity":
                return self.reply(200, {"dreadnoughts": board_id(self.server.store)})
            if path == "/api/simulate":
                pairs = parse_qsl(parsed.query, max_num_fields=20, strict_parsing=True, keep_blank_values=True)
                need(len(pairs) == len(dict(pairs)), "Duplicate simulation parameter")
                return self.reply(200, simulate(dict(pairs)))
            if path == "/api/meta":
                return self.reply(200, {k: SEED[k] for k in ("roles", "pages", "paths", "states", "picks", "gates")})
        if not path.startswith("/api/"):
            raise KeyError(path)
        route = path[5:]
        if self.command == "GET":
            return self.reply(200, self.server.store.query(route, dict(parse_qsl(parsed.query, max_num_fields=20))))
        if self.headers.get_content_type() != "application/json":
            return self.reply(415, {"error": "Use application/json"})
        rev = self.headers.get("If-Match", "").strip('"')
        if not rev.isdecimal():
            return self.reply(428, {"error": "Send If-Match with the latest numeric revision"})
        n = int(self.headers.get("Content-Length", 0))
        if not 0 <= n <= LIMIT:
            return self.reply(413, {"error": "Body too large"})
        data = json.loads(self.rfile.read(n).decode("utf-8")) if n else {}
        return self.reply(200, self.server.store.write(self.command, route, data, int(rev)))

    def dispatch(self):
        try:
            self.request_api()
        except Conflict as exc:
            self.reply(409, {"error": str(exc)})
        except (KeyError, FileNotFoundError):
            self.reply(404, {"error": "Unknown record or unavailable file"})
        except (ValueError, TypeError, RecursionError) as exc:
            self.reply(400, {"error": str(exc)[:250]})
        except (OSError, sqlite3.Error) as exc:
            self.reply(503, {"error": str(exc)[:250]})

    do_GET = do_POST = do_PATCH = do_DELETE = dispatch


def board_id(store):
    return hashlib.sha256(str(store.path.resolve()).encode()).hexdigest()[:16]


def make_server(store, port):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.store = store
    return server


def serve(store, port, launch):
    url = f"http://127.0.0.1:{port}/"
    try:
        server = make_server(store, port)
    except OSError:
        if not launch:
            raise
        with urlopen(url + "api/identity", timeout=2) as response:
            need(json.load(response) == {"dreadnoughts": board_id(store)}, "Another board uses this port")
        webbrowser.open(url)
        return
    with server:
        print(f"Dreadnoughts board at {url}\nDatabase: {store.path}\nPress Ctrl+C to stop.", flush=True)
        if launch:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def route_for(item):
    return ("tasks/" if "-" in item else "epics/") + item.upper()


def parse_fields(args):
    data = {}
    for arg in args:
        if arg == "-":
            obj = json.load(sys.stdin)
            need(isinstance(obj, dict), "Expected an object via stdin")
            data.update(obj)
            continue
        key, sep, value = arg.partition("=")
        need(sep, "Use field=value or - for JSON on stdin")
        default = TASK.get(key, EPIC.get(key))
        if type(default) in (bool, list):
            value = json.loads(value)
        data[key] = value
    return data


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DB, help="Use a separate SQLite file")
    sub = parser.add_subparsers(dest="cmd", required=True)
    server = sub.add_parser("serve", help="Open the local UI and HTTP API")
    server.add_argument("--port", type=int, default=PORT)
    server.add_argument("--open", action="store_true")
    sub.add_parser("revision", help="Get the current revision")
    changes = sub.add_parser("changes", help="Changed and deleted IDs since a revision")
    changes.add_argument("since", type=int)
    for cmd in ("list", "epics", "get"):
        p = sub.add_parser(cmd, help={"list": "Compact task list", "epics": "Compact epic list",
                                     "get": "One task or epic by ID"}[cmd])
        p.add_argument("--fields", help="Comma-separated output fields")
        if cmd == "get":
            p.add_argument("id")
        else:
            for name in ("q", "limit", "offset"):
                p.add_argument("--" + name)
            if cmd == "list":
                for name in ("status", "epic", "priority", "owner", "assignee"):
                    p.add_argument("--" + name)
    for cmd in ("add", "add-epic", "update", "delete", "undo", "restore"):
        p = sub.add_parser(cmd)
        if cmd in ("update", "delete"):
            p.add_argument("id")
        if cmd in ("add", "add-epic", "update"):
            p.add_argument("fields", nargs="+", help="field=value or - to read a JSON object on stdin")
        if cmd == "restore":
            p.add_argument("file", type=Path)
        if cmd in ("delete", "undo", "restore"):
            p.add_argument("--yes", required=True, action="store_true")
        p.add_argument("--rev", type=int, help="Reject stale writes")
    p = sub.add_parser("export", help="Save the whole board to a new JSON file")
    p.add_argument("file", type=Path)
    a = parser.parse_args()
    store = Store(a.db)
    if a.cmd == "serve":
        return serve(store, a.port, a.open)
    if a.cmd == "changes":
        return store.changes(a.since)
    if a.cmd == "revision":
        return store.head()
    if a.cmd == "export":
        payload = compact(store.query("board"))
        with a.file.open("x", encoding="utf-8") as output:
            output.write(payload)
        return {"file": str(a.file)}
    if a.cmd in ("list", "epics", "get"):
        opts = {k: v for k, v in vars(a).items() if v is not None and k not in ("db", "id", "cmd")}
        route = route_for(a.id) if a.cmd == "get" else ("tasks" if a.cmd == "list" else "epics")
        return store.query(route, opts)
    data = parse_fields(getattr(a, "fields", []))
    if a.cmd == "restore":
        need(a.file.stat().st_size <= LIMIT, "Backup too large")
        data = json.loads(a.file.read_text(encoding="utf-8-sig"))
    if a.cmd in ("update", "delete"):
        method, route = ("PATCH" if a.cmd == "update" else "DELETE"), route_for(a.id)
    else:
        method, route = "POST", {"add": "tasks", "add-epic": "epics"}.get(a.cmd, a.cmd)
    return store.write(method, route, data, a.rev)


if __name__ == "__main__":
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if stream is not None:
            stream.reconfigure(encoding="utf-8")
    try:
        result = run()
        if result is not None:
            print(compact(result))
    except (ValueError, TypeError, OSError, sqlite3.Error, KeyError, RecursionError, URLError) as exc:
        sys.exit(f"Board: {exc}")
