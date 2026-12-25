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

    def go(answers, label="x", cap=10, versions=None):
        queue = list(answers)

        def fake(*args, **kwargs):
            a = queue.pop(0)
            if isinstance(a, SimpleNamespace):
                return a
            event = {"type": "result", "is_error": a is None, "structured_output": a, "duration_ms": 1, "modelUsage": {"m": {}}}
            init = {"type": "system", "subtype": "init", "claude_code_version": "1"}
            return SimpleNamespace(returncode=int(a is None), stdout=json.dumps(init) + "\n" + json.dumps(event))
        monkeypatch.setattr(cli, "run", fake)
        return runner.ask(tmp_path / "out", "test", cap, label, "s", {}, "p", "m", T, tmp_path / "raw", versions)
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


def reply(code=1, model="m", **event):
    return SimpleNamespace(returncode=code, stdout=json.dumps(
        {"type": "result", "is_error": bool(code), "modelUsage": {model: {}}, **event}))


def test_failed_structured_output_is_an_invalid_answer(ask):
    unparsed = reply(subtype="error_max_structured_output_retries")
    record = ask([unparsed, unparsed])
    assert record["forecasts"] == {} and record["invalid_first_answer"] and cli.calls_used("test") == 2


def test_cut_off_output_and_the_wrong_model_are_no_answer(ask):
    cut = SimpleNamespace(returncode=1, stdout='{"type":"result","is_er')
    other = reply(0, model="another", structured_output=GOOD)
    assert len(ask([cut, other, GOOD])["forecasts"]) == 2 and cli.calls_used("test") == 3


def test_only_amended_cli_versions_are_used(ask, monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "installed_version", lambda: "2")
    with pytest.raises(runner.VersionChanged):
        ask([], versions={"1"})
    assert cli.calls_used("test") == 0
    monkeypatch.setattr(cli, "installed_version", lambda: "1")
    ask([GOOD], versions={"1"})
    monkeypatch.setattr(cli, "installed_version", lambda: "2")
    assert ask([], versions={"1", "2"})["cli_version"] == "1", "earlier answers stay valid after an amendment"
    with pytest.raises(runner.VersionChanged):
        ask([GOOD], label="y", versions={"2"})  # the fake answers as version 1
    assert not (tmp_path / "out/y.json").exists()


def test_launching_shell_cannot_change_a_call(monkeypatch):
    for name in ("CLAUDE_EFFORT", "ANTHROPIC_API_KEY", "ANTHROPIC_MODEL"):
        monkeypatch.setenv(name, "x")
    assert "PATH" in {k.upper() for k in cli.clean_env()}
    assert not [k for k in cli.clean_env() if k.upper().startswith(("CLAUDE", "ANTHROPIC"))]
    monkeypatch.setenv("ASOF_CLAUDE_TOKEN", "t")
    assert {k: v for k, v in cli.clean_env().items() if k.startswith(("CLAUDE", "ASOF"))} == {"CLAUDE_CODE_OAUTH_TOKEN": "t"}
