"""Each SOP rule at its limits, on made-up readings. The starter data only covers some of these branches."""
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app.data import IST
from app.sop_checks import CHECKS

MONDAY = datetime(2026, 12, 7, tzinfo=IST)
OFFICE, DATA_CENTRE, HOMES = "commercial office", "data centre", "residential"


def check(sop_id, metric, values, kind=OFFICE, start=MONDAY):
    building = {"building_id": "B", "name": "B", "type": kind, "hvac_team": "HVAC", "plumbing_team": "PLUMB", "facility_manager": "Manager"}
    series = {start + timedelta(hours=h): v for h, v in enumerate(values)}
    return CHECKS[sop_id](SimpleNamespace(series={("B", metric): series}), building)


@pytest.mark.parametrize("values,kind,priorities", [
    ([7.5, 7.5, 7.5], OFFICE, []),              # 7.5 is still normal
    ([7.6, 7.6], OFFICE, [None]),               # logged only
    ([7.6, 7.6, 7.6], OFFICE, ["P3"]),
    ([9.0], DATA_CENTRE, [None]),               # 9.0 is not above 9.0
    ([9.1], OFFICE, ["P2"]),
    ([9.1], DATA_CENTRE, ["P1"]),
    ([7.6, 7.6, 7.0, 7.6], OFFICE, [None, None]),  # a normal hour breaks the run
])
def test_chilled_water(values, kind, priorities):
    assert [i["priority"] for i in check("SOP-H02", "chw_supply_temp_c", values, kind)] == priorities


@pytest.mark.parametrize("values,priorities", [
    ([59.9], []),
    ([60], [None]),
    ([100, 100, 100], [None]),
    ([101, 90, 101], [None]),                   # not consecutive
    ([101, 101], ["P2"]),
])
def test_air_quality(values, priorities):
    assert [i["priority"] for i in check("SOP-A03", "pm25_ugm3", values)] == priorities


def test_air_above_150_notifies_the_manager():
    assert "Notify" not in check("SOP-A03", "pm25_ugm3", [150])[0]["action"]
    assert "Notify Manager" in check("SOP-A03", "pm25_ugm3", [151])[0]["action"]


@pytest.mark.parametrize("night,kind,count,isolate", [
    ([1.0, 1.0, 0, 0, 0, 0], OFFICE, 0, False),
    ([1.1, 0, 1.1, 0, 0, 0], OFFICE, 0, False),
    ([1.1, 1.1, 0, 0, 0, 0], OFFICE, 1, False),
    ([3.0, 3.0, 0, 0, 0, 0], OFFICE, 1, False),
    ([3.1, 3.1, 0, 0, 0, 0], OFFICE, 1, True),
    ([3.1, 3.1, 0, 0, 0, 0], HOMES, 0, False),
])
def test_water_leak(night, kind, count, isolate):
    found = check("SOP-W01", "water_kl", night + [0.5] * 18, kind)
    assert len(found) == count
    assert any("riser" in i["action"] for i in found) is isolate


@pytest.mark.parametrize("evening,kind,count", [
    ([46, 46, 46, 0], OFFICE, 0),
    ([45, 45, 45, 45], OFFICE, 0),              # exactly 45% is not above 45%
    ([46, 46, 46, 46], OFFICE, 1),
    ([46, 46, 46, 46], HOMES, 0),
])
def test_after_hours_energy(evening, kind, count):
    values = [0] * 8 + [100] * 12 + evening     # weekday average is 100, so the limit is 45
    assert len(check("SOP-E04", "energy_kwh", values, kind)) == count
