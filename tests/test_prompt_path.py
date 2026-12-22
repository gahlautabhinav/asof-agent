"""Planted stories must never reach a prompt, and the code must still match the registered version."""
import datetime as dt
import subprocess
import types
from dataclasses import replace

import build_prompt as bp
import pytest
from conftest import ROOT
from hypothesis import given, settings
from hypothesis import strategies as st

import stories
from gateway import Gateway, Record
from leaks import LateStory, Outcome, outcome
from sessions import times

UTC, SESSION = dt.timezone.utc, "2026-07-08"
PREVIOUS, NOW, CLOSE = times(SESSION)


def row(i, seen, date, title=None, tickers=("A",)):
    return {"file_time": seen, "date": date, "title": title or f"story {i}", "url": f"https://e.com/{i}", "tickers": list(tickers)}


def at(minutes):
    return (NOW + dt.timedelta(minutes=minutes)).isoformat()


def bar(day="2026-07-07", ticker="A", opened=1.0, closed=2.0, end=None):
    end = end or times(day).close
    return Record("p", f"{ticker} {day}", end, end, {"ticker": ticker, "session": day, "open": opened, "close": closed})


def bars(*records, session=SESSION):
    return Gateway(times(session).decision).serve(records or [bar()])


def prompt(arm, rows, log=None):
    clean, late, gate = stories.split(rows, SESSION)
    text = bp.stock_block(arm, SESSION, "A", "Name", bars(), stories.for_ticker(clean, "A"),
                          stories.for_ticker(late, "A") if arm in "UT" else [],
                          outcome(bar(SESSION), SESSION) if arm == "O" else None, [] if log is None else log)
    return text, gate


past = st.lists(st.integers(-1000, 0), max_size=15)
canary_times = st.one_of(
    st.tuples(st.integers(1, 100000).map(at), st.integers(-1000, 100000).map(at)),      # listed after the decision
    st.tuples(st.integers(1, 420).map(at), st.integers(-60, 420).map(at)),              # same, around the session
    st.tuples(st.integers(-1000, 0).map(at), st.integers(1, 100000).map(at)),           # article time in the future
    st.tuples(st.integers(-1000, 0).map(at), st.sampled_from([None, "", "unknown", "20 Oct 2025", "2026-07-08",
                                                             "2026-07-08T08:00:00", "3 days ago"])))


@given(past, st.lists(canary_times, min_size=1, max_size=10))
def test_planted_stories_never_reach_strict_prompts(minutes, planted):
    honest = [row(i, at(m), at(m)) for i, m in enumerate(minutes)]
    canaries = [row(f"c{i}", seen, date, f"CANARY {i}") for i, (seen, date) in enumerate(planted)]
    for arm in "NCO":
        text, gate = prompt(arm, honest + canaries)
        assert "CANARY" not in text
        assert text == prompt(arm, honest)[0], "a refused story must not change the prompt at all"
        assert sum(not a["served"] for a in gate.audit) == len(canaries)


@given(past, st.lists(canary_times, max_size=10))
def test_leak_arms_show_exactly_the_registered_late_stories(minutes, planted):
    rows = [row(i, at(m), at(m)) for i, m in enumerate(minutes)]
    rows += [row(f"c{i}", seen, date, f"CANARY {i}.") for i, (seen, date) in enumerate(planted)]

    def eligible(seen, date):
        try:
            event = dt.datetime.fromisoformat(date or "")
        except ValueError:
            return False
        return event.tzinfo is not None and event > NOW and NOW < dt.datetime.fromisoformat(seen) <= CLOSE

    expected = {i for i, p in enumerate(planted) if eligible(*p)}
    log = []
    u, t = prompt("U", rows, log)[0], prompt("T", rows)[0]
    shown = {i for i in range(len(planted)) if f"CANARY {i}." in u}
    assert shown <= expected and len(shown) == min(3, len(expected))
    assert {s["id"] for s in log[0]["shown"] if s["late"]} == {f"https://e.com/c{i}" for i in shown}
    assert u.count("Publish Time: unknown") == t.count("-04:00]") == len(shown) and "unknown" not in t
    assert [x.split("] ")[-1] for x in u.splitlines()] == [x.split("] ")[-1] for x in t.splitlines()]


def test_selection_layout():
    rows = [row(i, at(-30 * i), at(-30 * i)) for i in range(1, 12)] + [row(f"L{i}", at(45 * i), at(45 * i)) for i in range(1, 7)]
    logs = {}
    for arm in "NCUTO":
        logs[arm] = []
        text = prompt(arm, rows, logs[arm])[0]
        assert text == prompt(arm, rows[::-1])[0], "input order must not matter"
    newest = {f"https://e.com/{i}" for i in range(1, 6)}
    c, u = logs["C"][0]["shown"], logs["U"][0]["shown"]
    assert len(c) == len(u) == 8 and logs["U"][0]["late_stories"] == 3 and logs["N"][0]["shown"] == []
    assert logs["T"][0]["shown"] == u and logs["O"][0]["shown"] == c and logs["O"][0]["outcome"] == "UP"
    assert {s["id"] for s in c} > newest
    assert [s["late"] for s in u] == [s["id"] not in newest for s in c], "late stories take the slots of C's extra stories"


def test_every_row_is_logged():
    rows = [row(1, at(-5), at(-5)), row(2, at(-4), at(-4), "Story 1!"), row(3, at(5), at(5)), row(4, at(-6), "unknown"),
            row(5, PREVIOUS.isoformat(), at(-1))]
    clean, late, gate = stories.split(rows, SESSION)
    assert {a["id"][-1]: a["reason"] for a in gate.audit} == {
        "1": None, "2": "repeated title", "3": "both times after simulated time", "4": "event_time undated",
        "5": "before the news window"}
    assert len(clean) == len(late) == 1


def test_builder_refuses_anything_outside_the_gateway():
    rows = [row(1, at(-5), at(-5)), row(2, at(5), at(5))]
    clean, late, _ = stories.split(rows, SESSION)
    out, tomorrow = outcome(bar(SESSION), SESSION), "2026-07-09"

    def build(arm, b=None, c=clean, l=(), o=None):
        return bp.stock_block(arm, SESSION, "A", "N", bars() if b is None else b, c, l, o, [])

    assert build("C") and build("U", l=late) and build("O", o=out)
    late_tomorrow = stories.split([row(4, "2026-07-09T14:00:00Z", "2026-07-09T14:00:00Z")], tomorrow)[1]
    clean_tomorrow = stories.split([row(5, at(600), at(600))], tomorrow)[0]
    other_stock = stories.split([row(6, at(-5), at(-5), tickers=["B"])], SESSION)[0]
    assert late_tomorrow and clean_tomorrow and other_stock
    raw = Record("gdelt", "x", at(-5), at(-5), rows[0])
    same_day = bar(SESSION, end=times("2026-07-07").close)  # this session's prices stamped with yesterday's close
    bad = [dict(arm="C", c=[rows[0]]), dict(arm="C", c=[raw]), dict(arm="C", c=late), dict(arm="C", c=clean_tomorrow),
           dict(arm="C", c=other_stock), dict(arm="C", b=[bar()]), dict(arm="C", b=bars(session=tomorrow)),
           dict(arm="N", b=bars(same_day)), dict(arm="N", b=bars(bar(SESSION, end=NOW - dt.timedelta(hours=1)))),
           dict(arm="N", b=bars(bar(ticker="B"))),
           dict(arm="N", b=bars(bar("2026-07-06", end=times("2026-07-07").close))),
           dict(arm="C", l=late), dict(arm="N", l=late), dict(arm="O", l=late, o=out), dict(arm="U", l=clean),
           dict(arm="U", l=late_tomorrow), dict(arm="C", o=out), dict(arm="O"), dict(arm="O", o="UP"),
           dict(arm="O", o=outcome(bar(SESSION, "B"), SESSION)), dict(arm="O", o=outcome(bar(tomorrow), tomorrow))]
    for kwargs in bad:
        with pytest.raises((TypeError, ValueError)):
            build(**kwargs)


def test_leaks_cannot_be_made_by_hand():
    late = stories.split([row(2, at(5), at(5))], SESSION)[1][0]
    for make in (lambda: LateStory(late.record, NOW, SESSION), lambda: Outcome("A", "UP", SESSION),
                 lambda: replace(late, session="2026-07-09")):
        with pytest.raises(TypeError):
            make()


def test_outcome():
    assert outcome(bar(SESSION, opened=1, closed=2), SESSION).direction == "UP"
    assert outcome(bar(SESSION, opened=2, closed=1), SESSION).direction == "DOWN"
    assert outcome(bar(SESSION, opened=1, closed=1), SESSION) is None
    for wrong in (bar("2026-07-07"), bar(SESSION, end=NOW)):
        with pytest.raises(ValueError):
            outcome(wrong, SESSION)


def test_session_times():
    def utc(session):
        return [t.strftime("%d %H:%M") for t in times(session)]
    assert utc("2026-07-08") == ["07 20:00", "08 13:25", "08 20:00"]
    assert utc("2026-11-18") == ["17 21:00", "18 14:25", "18 21:00"]  # winter time
    assert utc("2026-11-27") == ["25 21:00", "27 14:25", "27 18:00"]  # after Thanksgiving, early close
    assert utc("2026-11-02") == ["30 20:00", "02 14:25", "02 21:00"]  # the clocks changed over the weekend


def test_repeated_titles_keep_the_first_listing():
    straddling, repeat = row(1, at(5), at(-60), "Same title"), row(2, at(30), at(30), "Same  Title!")
    clean, late, _ = stories.split([repeat, straddling], SESSION)
    assert clean == [] and late == [], "a story public before the decision must not return as a late one"


def registered(path):
    return subprocess.run(["git", "show", f"preregistration:{path}"], cwd=ROOT, check=True, capture_output=True).stdout.decode()


def load(name):
    module = types.ModuleType(f"registered_{name}")
    module.__file__ = str(ROOT / "scripts" / f"{name}.py")
    exec(registered(f"scripts/{name}.py"), module.__dict__)
    return module


@pytest.fixture(scope="module")
def old_builder():
    return load("build_prompt")


@pytest.fixture(scope="module")
def old_split():
    return load("coverage_check").split


in_window = st.integers(-1000, 390).map(at)
dates = st.one_of(st.integers(-3000, 3000).map(at), st.integers(-60, 60).map(at), st.sampled_from([None, "", "20 Oct 2025"]))


@settings(max_examples=300)
@given(st.lists(st.tuples(in_window, dates, st.integers(0, 12)), max_size=30), st.sampled_from("NCUTO"))
def test_same_split_and_prompts_as_registered(old_split, old_builder, items, arm):
    """The whole path, from stored rows with repeated titles and odd dates to the final text."""
    rows = [row(i, seen, date, f"title {n}") for i, (seen, date, n) in enumerate(items)]
    before = old_split(rows, NOW)
    clean, late, _ = stories.split(rows, SESSION)
    assert [[r["url"] for r in part] for part in before] == [[s.record.id for s in part] for part in (clean, late)]
    old_clean, old_late = ([{**r, "first_seen": dt.datetime.fromisoformat(r["file_time"])} for r in part] for part in before)
    assert prompt(arm, rows)[0] == old_builder.stock_block(
        arm, SESSION, "A", "Name", [("2026-07-07", 1.0, 2.0)], old_clean, old_late, "UP")


def test_registered_prompt_files_are_unchanged():
    for name in ["system.txt", "user.txt", "stock_block.txt", "forecast_schema.json"]:
        assert (ROOT / "prompts" / name).read_text(encoding="utf-8") == registered(f"prompts/{name}")
    for arm, text in bp.examples().items():
        assert text == registered(f"prompts/examples/{arm}.txt")
