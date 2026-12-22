"""Planted stories must never reach a prompt, and the builder must still match the registered one."""
import datetime as dt
import subprocess
import types

import build_prompt as bp
import pytest
from conftest import ROOT
from hypothesis import given, settings
from hypothesis import strategies as st

import stories
from gateway import Gateway, Record
from leaks import LateStory, Outcome

UTC, SESSION = dt.timezone.utc, "2026-07-08"
NOW, CLOSE = stories.decision_time(SESSION), stories.decision_time(SESSION).replace(hour=16, minute=0)


def row(i, seen, date, title=None):
    return {"file_time": seen, "date": date, "title": title or f"story {i}", "url": f"https://e.com/{i}", "tickers": ["A"]}


def at(minutes):
    return (NOW + dt.timedelta(minutes=minutes)).astimezone(UTC).isoformat()


def bars(session=SESSION):
    t = "2026-07-07T20:00:00Z"
    return Gateway(stories.decision_time(session)).serve(
        [Record("p", "bar", t, t, {"session": "2026-07-07", "open": 1.0, "close": 2.0})])


def prompt(arm, rows):
    clean, late, gate = stories.split(rows, NOW, CLOSE)
    text = bp.stock_block(arm, SESSION, "A", "Name", bars(), stories.for_ticker(clean, "A"),
                          stories.for_ticker(late, "A") if arm in "UT" else (),
                          Outcome("UP", gate.as_of) if arm == "O" else None)
    return text, gate


past = st.lists(st.integers(-1000, 0), max_size=15)
canary_times = st.one_of(
    st.tuples(st.integers(1, 100000).map(at), st.integers(-1000, 100000).map(at)),      # listed after the decision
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
def test_leak_arms_admit_only_registered_late_stories(minutes, planted):
    rows = [row(i, at(m), at(m)) for i, m in enumerate(minutes)]
    rows += [row(f"c{i}", seen, date, f"CANARY {i}.") for i, (seen, date) in enumerate(planted)]
    decision, close = NOW.astimezone(UTC), CLOSE.astimezone(UTC)
    for i, (seen, date) in enumerate(planted):
        if f"CANARY {i}." in prompt("U", rows)[0]:
            assert decision < dt.datetime.fromisoformat(seen) <= close and dt.datetime.fromisoformat(date) > decision
    u, t = prompt("U", rows)[0], prompt("T", rows)[0]
    assert u.count("Publish Time: unknown") == t.count("-04:00]") and "unknown" not in t
    assert [x.split("] ")[-1] for x in u.splitlines()] == [x.split("] ")[-1] for x in t.splitlines()]


def test_builder_refuses_anything_outside_the_gateway():
    clean, late, gate = stories.split([row(1, at(-5), at(-5)), row(2, at(5), at(5))], NOW, CLOSE)
    out = Outcome("UP", gate.as_of)
    build = lambda arm, b=bars(), c=clean, l=(), o=None: bp.stock_block(arm, SESSION, "A", "N", b, c, l, o)
    assert build("C") and build("U", l=late) and build("O", o=out)
    raw = {"title": "raw", "url": "u", "first_seen": NOW}
    other_day = Gateway(stories.decision_time("2026-07-09")).serve([stories.to_records([row(3, at(60), at(60))])[0]])
    assert other_day and isinstance(late[0], LateStory)
    bad = [dict(arm="C", c=[raw]), dict(arm="C", c=[stories.to_records([row(1, at(-5), at(-5))])[0]]), dict(arm="C", c=late),
           dict(arm="C", c=other_day), dict(arm="C", b=[raw]), dict(arm="C", b=bars("2026-07-09")), dict(arm="C", l=late),
           dict(arm="N", l=late), dict(arm="O", l=late, o=out), dict(arm="U", l=clean), dict(arm="C", o=out), dict(arm="O")]
    for kwargs in bad:
        with pytest.raises(TypeError):
            build(**kwargs)


def test_daylight_saving():
    for session, served in (("2026-07-08", False), ("2026-11-18", True)):  # 09:25 is 13:25 UTC in July, 14:25 in November
        t = f"{session}T14:00:00Z"
        assert bool(Gateway(stories.decision_time(session)).serve([Record("x", "x", t, t, {})])) == served


def test_repeated_titles_keep_the_first_listing():
    straddling, repeat = row(1, at(5), at(-60), "Same title"), row(2, at(30), at(30), "Same  Title!")
    clean, late, _ = stories.split([repeat, straddling], NOW, CLOSE)
    assert clean == [] and late == [], "a story public before the decision must not return as a late one"


def registered(path):
    return subprocess.run(["git", "show", f"preregistration:{path}"], cwd=ROOT, check=True, capture_output=True).stdout.decode()


@pytest.fixture(scope="module")
def old():
    module = types.ModuleType("registered_build_prompt")
    module.__file__ = str(ROOT / "scripts" / "build_prompt.py")
    exec(registered("scripts/build_prompt.py"), module.__dict__)
    return module


@settings(max_examples=300)
@given(st.lists(st.integers(-1000, 0), max_size=20), st.lists(st.integers(1, 390), max_size=8), st.sampled_from("NCUTO"))
def test_same_prompts_as_the_registered_builder(old, clean_minutes, late_minutes, arm):
    rows = [row(i, at(m), at(m)) for i, m in enumerate(clean_minutes)]
    rows += [row(f"L{i}", at(m), at(m)) for i, m in enumerate(late_minutes)]
    as_old = [{**r, "first_seen": dt.datetime.fromisoformat(r["file_time"])} for r in rows]
    n = len(clean_minutes)
    before = old.stock_block(arm, SESSION, "A", "Name", [("2026-07-07", 1.0, 2.0)], as_old[:n], as_old[n:], "UP")
    assert prompt(arm, rows)[0] == before


def test_registered_prompt_files_are_unchanged():
    for name in ["system.txt", "user.txt", "stock_block.txt", "forecast_schema.json"]:
        assert (ROOT / "prompts" / name).read_text(encoding="utf-8") == registered(f"prompts/{name}")
    for arm, text in bp.examples().items():
        assert text == registered(f"prompts/examples/{arm}.txt")
