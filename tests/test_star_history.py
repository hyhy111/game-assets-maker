from datetime import date, timedelta
from xml.etree import ElementTree

import pytest

from scripts.update_star_history import render


def test_star_history_counts_today_and_six_prior_days_and_breaks_peak_ties_by_date():
    today = date(2026, 12, 28)
    days = [today - timedelta(days=offset) for offset in (6, 6, 0, 7, 7)]
    for dark in (False, True):
        chart = ElementTree.fromstring(render(days, today, dark=dark))
        assert chart.findtext("{*}desc") == "5 stars, 3 in the last 7 days. Peak day: 2026-12-21 with 2 stars."


@pytest.mark.parametrize("span", [0, 3650])
def test_star_history_renders_single_day_and_long_histories_in_both_themes(span):
    today = date(2026, 12, 28)
    days = [today - timedelta(days=span), today]
    light = render(days, today, dark=False)
    dark = render(days, today, dark=True)
    assert light != dark
    for image in (light, dark):
        chart = ElementTree.fromstring(image)
        assert chart.tag == "{http://www.w3.org/2000/svg}svg"
        assert chart.findtext("{*}desc").startswith("2 stars,")


def test_star_history_rejects_empty_input():
    with pytest.raises(ValueError):
        render([], date(2026, 12, 28), dark=False)
