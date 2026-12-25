from types import SimpleNamespace

import pytest

from backend.waffo_popup import _popup_bounds


@pytest.mark.parametrize(
    ("left", "top", "width", "height", "expected"),
    [
        (0, 0, 1920, 1040, (360, 70, 1200, 900)),
        (-1600, 40, 1600, 960, (-1400, 70, 1200, 900)),
        (0, 0, 1366, 728, (83, 0, 1200, 728)),
        (1920, 0, 640, 960, (1920, 30, 640, 900)),
    ],
)
def test_google_pay_popup_centers_and_fits_working_area(left, top, width, height, expected):
    area = SimpleNamespace(Left=left, Top=top, Width=width, Height=height)
    assert _popup_bounds(area) == expected
