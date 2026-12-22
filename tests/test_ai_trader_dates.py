"""The fail-open date cases from AI-Trader's December 2025 filter, and what our gateway does with them.

This compares one design choice, not the projects: their filter keeps a result whose date it cannot
parse, ours refuses it. Relative dates ("3 days ago") are not treated as a leak and are not tested.
"""
import pytest
from ai_trader_date_filter import keeps

from gateway import Gateway, Record

NOW_TEXT, NOW = "2025-10-01 15:00:00", "2025-10-01T15:00:00+00:00"


def ours(date):
    return bool(Gateway(NOW).serve([Record("web", "x", date, date, {})]))


@pytest.mark.parametrize("date", ["unknown", "2025-10-20T10:00:00-04:00", "2025-10-20 10:00:00", "20 Oct 2025"])
def test_kept_by_their_filter_refused_by_ours(date):
    assert keeps(date, NOW_TEXT)
    assert not ours(date)


@pytest.mark.parametrize("date", ["2025-10-20T10:00:00+00:00", "2025-10-20", "Oct 20, 2025"])
def test_future_dates_their_filter_drops_correctly(date):
    assert not keeps(date, NOW_TEXT)
    assert not ours(date)


@pytest.mark.parametrize("date", ["2025-09-30T10:00:00+00:00", "2025-09-30T10:00:00Z"])
def test_past_dates_both_keep(date):
    assert keeps(date, NOW_TEXT) and ours(date)


@pytest.mark.parametrize("date", ["2025-09-30 10:00:00", "2025-09-30", "Sep 30, 2025"])
def test_the_cost_of_failing_closed(date):
    """Ours also refuses genuine past stories whose date has no time zone."""
    assert keeps(date, NOW_TEXT) and not ours(date)
