import pytest

from app.tools import run_tool


def test_building_lookup(ctx):
    for name in ("GIFT-D1", "d1", "the data centre", "Data Center 1"):
        assert run_tool("get_building", {"building": name}, ctx)["facility_manager"] == "Vikram Desai"
    assert run_tool("get_building", {"building": "GIFT-X9"}, ctx)["error"] == "unknown_building"
    assert run_tool("get_building", {"building": "Tower 9"}, ctx)["error"] == "unknown_building"
    assert run_tool("get_building", {"building": "tower"}, ctx)["error"] == "ambiguous_building"


def test_water_total_and_no_raw_rows(ctx):
    r = run_tool("query_readings", {"building": "Tower 2", "metric": "water_kl", "start_date": "2026-12-11"}, ctx)
    assert r["results"][0]["total"] == 60.13
    assert len(str(r)) < 1000


def test_worst_air(ctx):
    top = run_tool("query_readings", {"building": "all", "metric": "pm25_ugm3"}, ctx)["results"][0]
    assert (top["building_id"], top["max"], top["max_at"]) == ("GIFT-R1", 151.0, "2026-12-09 20:00")
    assert "total" not in top


@pytest.mark.parametrize("day", ["2026-12-01", "2023-12-11", "2027-01-01"])
def test_dates_without_data(ctx, day):
    r = run_tool("query_readings", {"building": "T1", "metric": "energy_kwh", "start_date": day}, ctx)
    assert r["error"] == "no_data" and "2026-12-07 to 2026-12-13" in r["message"]


def test_chiller_incident(ctx):
    r = run_tool("check_sop", {"sop_id": "SOP-H02", "building": "data centre"}, ctx)
    assert r["incident_count"] == 1
    for part in ("peak 11.2", "2026-12-12 16:00", "4 hours above 9.0", "P1, to be fixed by team HVAC-Critical", "Vikram Desai"):
        assert part in r["summary"]


def test_after_hours_crosses_midnight(ctx):
    r = run_tool("check_sop", {"sop_id": "SOP-E04"}, ctx)
    assert r["incident_count"] == 1
    for part in ("Tower 1", "2026-12-10 20:00 to 2026-12-11 05:00", "10 hourly", "934.5", "84.7%"):
        assert part in r["summary"]


def test_water_leak_and_flat_data_centre_flow(ctx):
    r = run_tool("check_sop", {"sop_id": "SOP-W01"}, ctx)
    assert r["incident_count"] == 2
    assert "peak 3.49" in r["summary"] and "isolate the riser valves" in r["summary"]
    assert "on 7 nights" in r["summary"] and "verify" in r["summary"]
    assert "Riverfront" not in r["summary"]


def test_advisories_get_no_priority(ctx):
    assert "No work order needed" in run_tool("check_sop", {"sop_id": "SOP-H02", "building": "T2"}, ctx)["summary"]
    assert "Advisory only" in run_tool("check_sop", {"sop_id": "SOP-A03", "building": "T1"}, ctx)["summary"]


@pytest.mark.parametrize("query,sop", [("high chilled water temperature", "SOP-H02"), ("water leak at night", "SOP-W01"),
                                       ("PM2.5 indoor air quality", "SOP-A03"), ("equipment left running after hours", "SOP-E04"),
                                       ("SOP-A03", "SOP-A03")])
def test_sop_search(ctx, query, sop):
    assert run_tool("search_sops", {"query": query}, ctx)["sop_id"] == sop


def test_sop_search_no_match(ctx):
    assert run_tool("search_sops", {"query": "parking permits"}, ctx)["found"] is False


def test_work_order_fields_come_from_code_and_no_duplicates(ctx, store):
    args = {"building": "GIFT-D1", "sop_id": "SOP-H02", "summary": "Chilled water too warm"}
    first, second = run_tool("create_work_order", args, ctx), run_tool("create_work_order", args, ctx)
    assert (first["priority"], first["team"], first["created"]) == ("P1", "HVAC-Critical", True)
    assert second["created"] is False and len(store.work_orders()) == 1
    assert "11.2" in store.work_orders()[0]["evidence"]


def test_work_order_refused(ctx, store):
    args = {"building": "T2", "sop_id": "SOP-H02", "summary": "x"}
    assert run_tool("create_work_order", args, ctx)["error"] == "no_incident"
    ctx.may_create = False
    assert run_tool("create_work_order", {**args, "building": "D1"}, ctx)["error"] == "not_requested"
    assert store.work_orders() == []


def test_model_mistakes_become_readable_errors(ctx):
    assert run_tool("delete_work_orders", {}, ctx)["error"] == "unknown_tool"
    assert run_tool("query_readings", {"building": "T1", "metric": "humidity"}, ctx)["error"] == "bad_arguments"
    assert run_tool("query_readings", "{oops", ctx)["error"] == "bad_arguments"
    assert run_tool("query_readings", {"building": "T1", "metric": "water_kl", "start_date": "last Friday"}, ctx)["error"] == "bad_dates"
