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
PINNED = ROOT / "data/raw/cli/claude-2.1.355.exe"  # own copy, so an automatic update cannot change or stop the study
ENV = {"CLAUDE_CODE_DISABLE_ATTACHMENTS": "1", "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1",
       "CLAUDE_CODE_MAX_RETRIES": "0", "CLAUDE_CODE_DISABLE_NONSTREAMING_FALLBACK": "1",
       "DISABLE_AUTOUPDATER": "1"}


class CapReached(RuntimeError):
    """The registered number of calls has been used."""


def write_atomic(path, text):
    """Write a file completely or not at all, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_text(text, encoding="utf-8", newline="\n")
    os.replace(part, path)


def clean_env():
    """The parent's variables without any Claude or Anthropic setting, so the launching shell cannot change a call."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("CLAUDE", "ANTHROPIC", "ASOF_"))}
    if os.environ.get("ASOF_CLAUDE_TOKEN"):  # the subscription login on GitHub, where no one is signed in
        env["CLAUDE_CODE_OAUTH_TOKEN"] = os.environ["ASOF_CLAUDE_TOKEN"]
    return env


def binary():
    return str(PINNED) if PINNED.exists() else shutil.which("claude")


def installed_version():
    out = subprocess.run([binary(), "--version"], capture_output=True, text=True, timeout=60).stdout.split()
    return out[0] if out else "unknown"


def command(system, schema, model="claude-haiku-5-5"):
    return [binary(), "-p", "--model", model, "--effort", "medium", "--tools", "",
            "--strict-mcp-config", "--setting-sources", "", "--safe-mode",
            "--disable-slash-commands", "--no-session-persistence", "--system-prompt", system,
            "--json-schema", json.dumps(schema), "--output-format", "stream-json", "--verbose"]


def run(system, schema, message, model="claude-haiku-5-5", extra_env=None, timeout=180):
    """One CLI run from a new empty folder."""
    with tempfile.TemporaryDirectory() as empty:
        return subprocess.run(command(system, schema, model), input=message, capture_output=True,
                              text=True, encoding="utf-8", cwd=empty, timeout=timeout,
                              env={**clean_env(), **ENV, **(extra_env or {})})


def calls_used(budget):
    if not LEDGER.exists():
        return 0
    with LEDGER.open(encoding="utf-8") as f:
        return sum(row["budget"] == budget for row in csv.DictReader(f))


def counted_run(budget, cap, label, *args, **kwargs):
    """Record the attempt before it starts, so a crash still counts against the cap."""
    if calls_used(budget) >= cap:
        raise CapReached(f"call cap reached: {budget} {cap}")
    new = not LEDGER.exists()
    with LEDGER.open("a", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        if new:
            writer.writerow(["utc", "budget", "label"])
        writer.writerow([dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), budget, label])
    return run(*args, **kwargs)


def events(stdout):
    """The JSON lines that are complete; a killed process can leave a cut-off last line."""
    out = []
    for line in stdout.splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return [e for e in out if isinstance(e, dict)]


def result_event(stdout):
    return next((e for e in reversed(events(stdout)) if e.get("type") == "result"), None)


def redact(text):
    text = re.sub(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "[redacted]", text)
    text = re.sub(r"[A-Za-z]:(?:\\+|/)Users(?:\\+|/)[^\s\"',;]*", "[redacted]", text)
    text = re.sub(r"\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b", "[redacted]", text)
    text = re.sub(r"\b[0-9a-f]{64}\b", "[redacted]", text)
    user = os.environ.get("USERNAME")
    return re.sub(re.escape(user), "[redacted]", text, flags=re.I) if user else text
