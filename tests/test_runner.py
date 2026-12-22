"""Retry, pause, cache, cap and validity rules, checked with a fake CLI. No model calls."""
import json
from types import SimpleNamespace

import claude_cli as cli
import pytest

import runner

T = ["A", "B"]
GOOD = {"forecasts": [{"ticker": t, "direction": "UP", "confidence": 0.6} for t in T]}
SHORT = {"forecasts": GOOD["forecasts"][:1]}


@pytest.fixture
def ask(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "LEDGER", tmp_path / "calls.csv")

    def go(answers, label="x", cap=10):
        queue = list(answers)

        def fake(*args, **kwargs):
            a = queue.pop(0)
            event = {"type": "result", "is_error": a is None, "structured_output": a, "duration_ms": 1}
            return SimpleNamespace(returncode=int(a is None), stdout=json.dumps(event))
        monkeypatch.setattr(cli, "run", fake)
        return runner.ask(tmp_path / "out", "test", cap, label, "s", {}, "p", "m", T, tmp_path / "raw")
    return go


@pytest.mark.parametrize("answers,used,valid", [([GOOD], 1, 2), ([SHORT, GOOD], 2, 2), ([SHORT, SHORT], 2, 1),
                                                ([None, None, GOOD], 3, 2)])
def test_retries_and_cache(ask, answers, used, valid):
    record = ask(answers)
    assert cli.calls_used("test") == used and len(record["forecasts"]) == valid
    assert ask([]) == record and cli.calls_used("test") == used, "a stored answer must not call again"


def test_pause_after_three_unanswered(ask):
    with pytest.raises(runner.Paused):
        ask([None, None, None, GOOD])
    assert cli.calls_used("test") == 3


def test_cap(ask):
    ask([GOOD], cap=1)
    with pytest.raises(RuntimeError, match="cap"):
        ask([GOOD], label="y", cap=1)


def test_validity():
    twice = {"forecasts": GOOD["forecasts"] + GOOD["forecasts"][:1] + [{"ticker": "Z", "direction": "UP"}]}
    assert set(runner.valid_forecasts(twice, T)) == {"B"}
    assert runner.valid_forecasts(None, T) == {} == runner.valid_forecasts({"forecasts": None}, T)


def test_an_invalid_answer_is_replaced_once_even_across_a_pause(ask):
    with pytest.raises(runner.Paused):
        ask([SHORT, None, None, None])
    record = ask([SHORT])
    assert len(record["forecasts"]) == 1 and record["invalid_first_answer"] and cli.calls_used("test") == 5
