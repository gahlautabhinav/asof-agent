"""Run `claude -p` with the study's flags, count every attempt, and redact evidence."""
import csv
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEDGER = ROOT / "evidence" / "calls.csv"
ENV = {"CLAUDE_CODE_DISABLE_ATTACHMENTS": "1", "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1",
       "CLAUDE_CODE_MAX_RETRIES": "0", "CLAUDE_CODE_DISABLE_NONSTREAMING_FALLBACK": "1",
       "DISABLE_AUTOUPDATER": "1"}


def command(system, schema, model="claude-haiku-5-5"):
    return [shutil.which("claude"), "-p", "--model", model, "--effort", "medium", "--tools", "",
            "--strict-mcp-config", "--setting-sources", "", "--safe-mode",
            "--disable-slash-commands", "--no-session-persistence", "--system-prompt", system,
            "--json-schema", json.dumps(schema), "--output-format", "stream-json", "--verbose"]


def run(system, schema, message, model="claude-haiku-5-5", extra_env=None, timeout=180):
    """One CLI run from a new empty folder."""
    with tempfile.TemporaryDirectory() as empty:
        return subprocess.run(command(system, schema, model), input=message, capture_output=True,
                              text=True, encoding="utf-8", cwd=empty, timeout=timeout,
                              env={**os.environ, **ENV, **(extra_env or {})})


def calls_used(budget):
    if not LEDGER.exists():
        return 0
    with LEDGER.open(encoding="utf-8") as f:
        return sum(row["budget"] == budget for row in csv.DictReader(f))


def counted_run(budget, cap, label, *args, **kwargs):
    """Record the attempt before it starts, so a crash still counts against the cap."""
    if calls_used(budget) >= cap:
        raise RuntimeError(f"call cap reached: {budget} {cap}")
    new = not LEDGER.exists()
    with LEDGER.open("a", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        if new:
            writer.writerow(["utc", "budget", "label"])
        writer.writerow([dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), budget, label])
    return run(*args, **kwargs)


def result_event(stdout):
    events = [json.loads(line) for line in stdout.splitlines() if line.startswith("{")]
    return next((e for e in reversed(events) if e.get("type") == "result"), None)


def redact(text):
    text = re.sub(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "[redacted]", text)
    text = re.sub(r"[A-Za-z]:(?:\\+|/)Users(?:\\+|/)[^\s\"',;]*", "[redacted]", text)
    text = re.sub(r"\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b", "[redacted]", text)
    text = re.sub(r"\b[0-9a-f]{64}\b", "[redacted]", text)
    user = os.environ.get("USERNAME")
    return re.sub(re.escape(user), "[redacted]", text, flags=re.I) if user else text
