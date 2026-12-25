"""Call order, budget, split adjustment and the scoring lock. No model calls, no private data."""
import datetime as dt
import hashlib
import json
from collections import Counter

import analysis
import pytest
import study

from gateway import Record
from sessions import CAL, times


def test_plan_matches_the_preregistration():
    plan = list(study.plan())
    assert len(plan) == len(set(plan)) == 1936 and len(study.SESSIONS) == 121
    haiku = [p for p in plan if p[0] == study.HAIKU]
    assert len(haiku) == 1573 and plan[:1573] == haiku, "all Haiku calls come before any Sonnet call"
    assert [p[1] for p in haiku] == sorted(p[1] for p in haiku), "repeats finish in order"
    assert Counter(p[3] for p in haiku) == {"N": 363, "C": 363, "U": 363, "T": 363, "O": 121}
    assert Counter(p[3] for p in plan[1573:]) == {"C": 121, "U": 121, "T": 121}
    assert plan == list(study.plan()) and len({tuple(p[3] for p in plan[i:i + 5]) for i in range(0, 605, 5)}) > 20


def test_split_adjustment():
    def rec(price, split):
        return Record("t", "x", None, None, {"open": price, "close": price, "split": split})
    out = study.split_adjusted([rec(100.0, 1.0), rec(100.0, 1.0), rec(25.0, 4.0), rec(26.0, 1.0)])
    assert [r.payload["close"] for r in out] == [25.0, 25.0, 25.0, 26.0]


def test_nothing_is_scored_before_every_call_is_done(tmp_path, monkeypatch):
    monkeypatch.setattr(study, "RESULTS", tmp_path)
    monkeypatch.setattr(study, "verify_inputs", lambda: None)
    with pytest.raises(SystemExit, match="1936 of 1936 planned calls are not finished"):
        analysis.load()


@pytest.fixture
def made_up(monkeypatch):
    """Made-up prices and stories for one real session: the first stock is flat, the others close up."""
    session = "2026-07-08"
    t = times(session)
    days = [d.strftime("%Y-%m-%d") for d in CAL.sessions_window(CAL.date_to_session(session), -11)]
    prices = {}
    for i, (ticker, _) in enumerate(study.universe()):
        prices[ticker] = {}
        for d in days:
            end = times(d).close
            closed = 777.77 if d == session else 101.0
            prices[ticker][d] = Record("made-up", f"{ticker} {d}", end, end, {
                "ticker": ticker, "session": d, "open": closed if d == session and i == 0 else 100.0, "close": closed, "split": 1.0})
    tickers = [x for x, _ in study.universe()]
    rows = [{"file_time": when.isoformat(), "date": when.isoformat(), "title": f"{kind} {i}", "url": f"https://e.com/{kind}/{i}",
             "tickers": tickers} for kind, base, sign in (("clean", t.decision, -1), ("late", t.decision, 1))
            for i in range(1, 10) for when in [base + dt.timedelta(minutes=10 * i * sign)]]
    monkeypatch.setattr(study.cov, "session_rows", lambda day: rows)
    return session, prices


def test_study_prompts(made_up):
    session, prices = made_up
    prompts, audit, shown = study.build(session, "NCUTO", prices)
    assert all("777.77" not in p and f"\n{session}, " not in p for p in prompts.values()), "no study-day price in any arm"
    assert prompts["O"].count("closed HIGHER") == 19, "the flat stock has no outcome line"
    assert all("Outcome:" not in prompts[a] for a in "NCUT")
    assert all("] late " not in prompts[a] for a in "NCO") and all("] late " in prompts[a] for a in "UT")
    assert all(s["late_stories"] == (3 if s["arm"] in "UT" else 0) for s in shown)
    assert Counter(s["arm"] for s in shown) == dict.fromkeys("NCUTO", 20)
    assert Counter(a["source"] for a in audit) == {"gdelt": 18, "made-up": 200}


@pytest.fixture
def ready(monkeypatch, tmp_path):
    """A study folder with made-up inputs that pass the checks."""
    monkeypatch.setattr(study.cli, "ROOT", tmp_path)
    monkeypatch.setattr(study.cov, "RAW", tmp_path / "data/raw/headlines")
    monkeypatch.setattr(study, "SESSIONS", ["2026-07-01", "2026-07-02"])
    monkeypatch.setattr(study, "universe", lambda: [("A", "Name A")])
    monkeypatch.setattr(study, "keep_awake", lambda: None)
    digest = hashlib.sha256(b"{}\n").hexdigest()
    for d in study.SESSIONS:
        study.cli.write_atomic(tmp_path / f"data/raw/headlines/{d}.jsonl", "{}\n")
    study.cli.write_atomic(tmp_path / "data/raw/prices/A.json", "{}\n")
    study.cli.write_atomic(tmp_path / "evidence/headlines.json", json.dumps({d: {"sha256": digest} for d in study.SESSIONS}))
    study.cli.write_atomic(tmp_path / "evidence/prices.json", json.dumps({"files": [{"ticker": "A", "sha256": digest, "problems": []}]}))
    study.cli.write_atomic(tmp_path / "evidence/story_counts.csv", "session,ticker\n2026-07-01,A\n2026-07-02,A\n")
    return tmp_path


@pytest.mark.parametrize("path,text", [
    ("data/raw/headlines/2026-07-02.jsonl", "{"), ("data/raw/headlines/2026-07-02.jsonl", None),
    ("data/raw/prices/A.json", "{"), ("evidence/headlines.json", "{}"), ("evidence/story_counts.csv", "session,ticker\n2026-07-01,A\n"),
    ("evidence/story_counts.csv", None)])
def test_missing_or_changed_inputs_stop_the_run(ready, path, text):
    study.verify_inputs()
    (ready / path).unlink()
    if text is not None:
        (ready / path).write_text(text)
    with pytest.raises(SystemExit, match="missing or changed"):
        study.run()


@pytest.mark.parametrize("error,message", [(study.runner.VersionChanged("9.9.9"), "Log an amendment"),
                                           (study.cli.CapReached("call cap reached"), "call cap reached"),
                                           (study.runner.Paused(), "Run again to resume")])
def test_run_stops_cleanly(ready, monkeypatch, capsys, error, message):
    def ask(*args):
        assert args[-1] == study.CLI_VERSIONS
        raise error
    monkeypatch.setattr(study, "price_records", dict)
    monkeypatch.setattr(study, "build", lambda *a: ({arm: "" for arm in "NCUTO"},))
    monkeypatch.setattr(study.runner, "ask", ask)
    assert study.run() == 1 and message in capsys.readouterr().out


def test_two_runs_cannot_overlap(ready):
    held = study.single_run()
    with pytest.raises(SystemExit, match="already going"):
        study.single_run()
    held.close()
    study.single_run().close()


@pytest.fixture
def calls(ready, monkeypatch):
    """Run with a fake model that only stores an empty answer."""
    made = []

    def ask(out_dir, budget, cap, name, *rest):
        path = study.runner.record_path(out_dir, name)
        if not path.exists():
            made.append(name)
            study.cli.write_atomic(path, "{}")
        return {"ms": 1, "forecasts": {}}
    monkeypatch.setattr(study, "RESULTS", ready / "results")
    monkeypatch.setattr(study.cli, "LEDGER", ready / "calls.csv")
    monkeypatch.setattr(study, "price_records", dict)
    monkeypatch.setattr(study, "build", lambda *a: ({arm: "" for arm in "NCUTO"},))
    monkeypatch.setattr(study.runner, "ask", ask)
    return made


def test_time_limit_finishes_the_current_day_first(calls):
    first = [study.label(*c) for c in list(study.plan())[:5]]
    assert study.run(0) == 2 and calls == [], "no day has started, so stop at once"
    study.cli.write_atomic(study.runner.record_path(study.RESULTS, first[0]), "{}")
    assert study.run(0) == 2 and calls == first[1:], "finish the started day, then stop"
    assert study.run() == 0 and len(calls) + 1 == len(list(study.plan()))


def test_ready_waits_out_a_usage_window_and_then_gives_up(calls):
    name, now = study.label(*next(study.plan())), dt.datetime.now(dt.timezone.utc)

    def state(tries, hours_ago):
        when = (now - dt.timedelta(hours=hours_ago)).isoformat(timespec="seconds")
        study.cli.write_atomic(study.cli.LEDGER, "utc,budget,label\n" + f"{when},study,{name}\n" * tries)
        return study.ready()
    assert [state(0, 0), state(2, 0), state(3, 1), state(3, 6), state(12, 99)] == ["go", "go", "waiting", "go", "stopped"]
    study.run()
    assert study.ready() == "done"
