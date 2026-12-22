"""Call order, budget, split adjustment and the scoring lock. No model calls, no private data."""
import datetime as dt
from collections import Counter
from types import SimpleNamespace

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
    assert all("late " not in prompts[a].split("AAPL")[0] for a in "NCO")
    assert all(s["late_stories"] == (3 if s["arm"] in "UT" else 0) for s in shown)
    assert Counter(s["arm"] for s in shown) == dict.fromkeys("NCUTO", 20)
    assert Counter(a["source"] for a in audit) == {"gdelt": 18, "made-up": 200}


def test_run_stops_on_another_cli_version(monkeypatch, capsys):
    monkeypatch.setattr(study, "keep_awake", lambda: None)
    monkeypatch.setattr(study.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout="9.9.9 (Claude Code)"))
    monkeypatch.setattr(study.runner, "ask", lambda *a, **k: pytest.fail("must not call a model"))
    assert study.run() == 1 and "Log an amendment" in capsys.readouterr().out
