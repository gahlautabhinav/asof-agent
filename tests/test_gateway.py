import datetime as dt
from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from gateway import Gateway, Record, Served, read_time, write_log

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 7, 8, 13, 25, tzinfo=UTC)
zones = st.integers(-14 * 60, 14 * 60).map(lambda m: dt.timezone(dt.timedelta(minutes=m)))
aware = st.datetimes(dt.datetime(2026, 1, 1), dt.datetime(2027, 1, 1), timezones=zones)
messy = st.one_of(aware, aware.map(dt.datetime.isoformat), st.none(), st.text(max_size=30), st.integers(),
                  st.datetimes().map(str), st.dates().map(str), st.just("unknown"))


def rec(seen, event, name="x"):
    return Record("test", name, seen, event, {})


@given(st.lists(st.tuples(messy, messy), max_size=20))
def test_only_readable_past_records_are_served_and_all_are_logged(times):
    gate = Gateway(NOW)
    served = gate.serve(rec(*t, name=str(i)) for i, t in enumerate(times))
    for s in served:
        assert s.first_seen <= NOW and s.event <= NOW
        assert read_time(s.record.first_seen_time) == (s.first_seen, None)
    assert [a["id"] for a in gate.audit] == [str(i) for i in range(len(times))]
    assert [a["id"] for a in gate.audit if a["served"]] == [s.record.id for s in served]
    assert all(a["reason"] for a in gate.audit if not a["served"])


@given(aware, aware)
def test_aware_times_are_served_exactly_when_both_are_past(seen, event):
    assert bool(Gateway(NOW).serve([rec(seen, event)])) == (seen <= NOW and event <= NOW)


@pytest.mark.parametrize("value,reason", [
    (None, "undated"), ("", "undated"), ("Unknown", "undated"), ("20 Oct 2025", "unreadable"), (1751980000, "unreadable"),
    ("2026-07-08T10:00:00", "no timezone"), ("2026-07-08", "no timezone"), ("0001-01-01T00:00:00+14:00", "unreadable")])
def test_bad_times_are_refused_with_a_reason(value, reason):
    good = "2026-07-08T10:00:00Z"
    for r in (rec(value, good), rec(good, value)):
        gate = Gateway(NOW)
        assert gate.serve([r]) == [] and reason in gate.audit[0]["reason"]


def test_boundary_and_simulated_time():
    assert Gateway(NOW).serve([rec(NOW, NOW)])
    assert not Gateway(NOW).serve([rec(NOW, NOW + dt.timedelta(microseconds=1))])
    with pytest.raises(ValueError):
        Gateway(dt.datetime(2026, 7, 8, 9, 25))


def test_served_cannot_be_made_by_hand():
    with pytest.raises(TypeError):
        Served(rec(NOW, NOW), NOW, NOW, NOW)
    served = Gateway(NOW).serve([rec(NOW, NOW)])[0]
    with pytest.raises(TypeError):
        replace(served, record=rec("2027-01-01T00:00:00Z", "2027-01-01T00:00:00Z"))


def test_served_payload_cannot_change():
    payload = {"title": "before", "tickers": ["A"]}
    served = Gateway(NOW).serve([Record("t", "x", NOW, NOW, payload)])[0]
    payload["title"] = "after"
    payload["tickers"].append("B")
    assert served.record.payload["title"] == "before" and served.record.payload["tickers"] == ["A"]
    with pytest.raises(TypeError):
        served.record.payload["title"] = "after"


def test_reasons_name_the_late_time():
    gate, later = Gateway(NOW), NOW + dt.timedelta(hours=1)
    gate.serve([rec(NOW, later), rec(later, NOW), rec(later, later)])
    assert [a["reason"].split()[0] for a in gate.audit] == ["event_time", "first_seen_time", "both"]


def test_audit_file(tmp_path):
    gate = Gateway(NOW)
    gate.serve([rec(NOW, NOW), rec("unknown", NOW)])
    write_log(tmp_path / "a" / "audit.jsonl", gate.audit)
    assert len((tmp_path / "a" / "audit.jsonl").read_text().splitlines()) == 2
