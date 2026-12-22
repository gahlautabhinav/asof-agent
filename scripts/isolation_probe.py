"""Record what `claude -p` sends under the study's flags, without calling a model.

The CLI is pointed at a local server that keeps the request body and refuses the request.
Request headers are never stored, because they hold credentials. The raw capture stays in
data/raw/ (gitignored); only the redacted copy goes in evidence/.
"""
import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import claude_cli as cli

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["answer"],
          "properties": {"answer": {"type": "string"}}}


def capture(system, message):
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            raw = self.rfile.read(int(self.headers.get("content-length", 0)))
            seen.append({"path": self.path, "body": json.loads(raw)})
            reply = b'{"type":"error","error":{"type":"invalid_request_error","message":"capture only"}}'
            self.send_response(400)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(reply)))
            self.end_headers()
            self.wfile.write(reply)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    cli.run(system, SCHEMA, message, extra_env={"ANTHROPIC_BASE_URL": f"http://127.0.0.1:{server.server_port}"})
    server.shutdown()
    return seen


if __name__ == "__main__":
    system = (cli.ROOT / "prompts" / "system.txt").read_text(encoding="utf-8").format(now="2026-07-08 09:25")
    seen = capture(system, "Capture test message.")
    version = subprocess.run([cli.shutil.which("claude"), "--version"], capture_output=True, text=True).stdout.strip()
    record = {"cli_version": version, "env": cli.ENV, "command": cli.command(system, SCHEMA)[1:], "requests": seen}
    text = json.dumps(record, indent=1)
    (cli.ROOT / "data/raw/isolation/capture.json").write_text(text, encoding="utf-8")
    (cli.ROOT / "evidence/isolation/capture_redacted.json").write_text(cli.redact(text), encoding="utf-8")
    sent = json.dumps([s["body"].get("messages") for s in seen])
    print(version, "| requests:", len(seen), "| tools:", [t["name"] for t in seen[0]["body"].get("tools", [])])
    print({k: k in sent for k in ("Today's date is", "userEmail", "Primary working directory", "knowledge cutoff")})
