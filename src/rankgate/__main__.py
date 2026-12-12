"""Run the RankGate CLI or standard-library HTTP service."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import sys

from rankgate.diagnostics import bench, fuzz, isolated_demo
from rankgate.ledger.contracts import Conflict
from rankgate.workbench import Workbench


def respond(workbench, method, path, data):
    if method == "GET" and path == "/healthz":
        return 200, {"status": "ready"}
    if method == "GET" and path == "/routes":
        return 200, {"post": ["/api/" + route for route in workbench.routes()]}
    if method != "POST" or not path.startswith("/api/"):
        return 404, {"error": "unknown path"}
    action = path.removeprefix("/api/")
    if action not in workbench.routes():
        return 404, {"error": "unknown operation"}
    try:
        return 200, workbench.execute(action, data)
    except Conflict as error:
        return 409, {"error": str(error)}
    except ValueError as error:
        return 400, {"error": str(error)}


def serve(workbench, host, port):
    class Handler(BaseHTTPRequestHandler):
        def dispatch(self):
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 <= length <= 4 * 1024 * 1024:
                    raise ValueError("request body exceeds the local limit")
                data = json.loads(self.rfile.read(length)) if length else {}
                code, body = respond(
                    workbench, self.command, self.path, data)
            except ValueError as error:
                code, body = 400, {"error": str(error)}
            raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        do_GET = dispatch
        do_POST = dispatch

    with ThreadingHTTPServer((host, port), Handler) as server:
        server.serve_forever()


def bounded(low, high):
    def parse(value):
        number = int(value)
        if not low <= number <= high:
            raise argparse.ArgumentTypeError(f"expected range {low}..{high}")
        return number
    return parse


def main(argv=None):
    parser = argparse.ArgumentParser(prog="rankgate")
    parser.add_argument(
        "--db", type=Path,
        default=os.environ.get("RANKGATE_DB", "rankgate.db"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo")
    operation = commands.add_parser("op")
    operation.add_argument("action")
    operation.add_argument("data", nargs="?", default="{}")
    server = commands.add_parser("serve")
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=bounded(1, 65535), default=8080)
    measure = commands.add_parser("bench")
    measure.add_argument("--size", type=bounded(1, 32768), default=1024)
    measure.add_argument("--repeats", type=bounded(2, 100), default=6)
    fault = commands.add_parser("fuzz")
    fault.add_argument("--size", type=bounded(3, 32768), default=83)
    fault.add_argument("--rounds", type=bounded(1, 1000), default=10)
    fault.add_argument("--seed", type=int, default=15)
    args = parser.parse_args(argv)
    try:
        if args.command == "demo":
            result = isolated_demo()
        elif args.command == "op":
            result = Workbench(args.db).execute(
                args.action, json.loads(args.data))
        elif args.command == "bench":
            result = bench(args.size, args.repeats)
        elif args.command == "fuzz":
            result = fuzz(args.size, args.rounds, args.seed)
        else:
            serve(Workbench(args.db), args.host, args.port)
            return 0
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except ValueError as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False),
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
