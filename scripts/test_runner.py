"""Checks of the retry, pause, cache and validity rules with a fake CLI. No model calls."""
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace

import claude_cli as cli
import runner

T = ["A", "B"]
GOOD = {"forecasts": [{"ticker": t, "direction": "UP", "confidence": 0.6} for t in T]}
SHORT = {"forecasts": GOOD["forecasts"][:1]}


def fake(*answers):
    queue = list(answers)

    def run(*args, **kwargs):
        a = queue.pop(0)
        event = {"type": "result", "is_error": a is None, "structured_output": a, "duration_ms": 1}
        return SimpleNamespace(returncode=int(a is None), stdout=json.dumps(event))
    cli.run = run
    return queue


def ask(folder, label="x", cap=10):
    return runner.ask(Path(folder) / "out", "test", cap, label, "s", {}, "p", "m", T, Path(folder) / "raw")


for name, answers, used, missing in [("good", [GOOD], 1, 0), ("one invalid", [SHORT, GOOD], 2, 0),
                                     ("two invalid", [SHORT, SHORT], 2, 1), ("two crashes", [None, None, GOOD], 3, 0)]:
    with tempfile.TemporaryDirectory() as d:
        cli.LEDGER = Path(d) / "calls.csv"
        left = fake(*answers)
        rec = ask(d)
        assert (cli.calls_used("test"), 2 - len(rec["forecasts"]), left) == (used, missing, []), name
        assert ask(d) == rec and cli.calls_used("test") == used, "cached answer must not call again"
with tempfile.TemporaryDirectory() as d:
    cli.LEDGER = Path(d) / "calls.csv"
    fake(None, None, None, GOOD)
    try:
        ask(d)
        raise AssertionError("should pause")
    except runner.Paused:
        assert cli.calls_used("test") == 3
with tempfile.TemporaryDirectory() as d:
    cli.LEDGER = Path(d) / "calls.csv"
    fake(GOOD, GOOD)
    ask(d, cap=1)
    try:
        ask(d, "y", cap=1)
        raise AssertionError("cap ignored")
    except RuntimeError as e:
        assert "cap" in str(e)
dup = {"forecasts": GOOD["forecasts"] + GOOD["forecasts"][:1] + [{"ticker": "Z", "direction": "UP"}]}
assert set(runner.valid_forecasts(dup, T)) == {"B"} and runner.valid_forecasts(None, T) == {}
print("runner checks ok")
