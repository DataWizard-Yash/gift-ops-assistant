"""The four SOP rules as plain Python. A 3B model cannot reliably count consecutive hours, so code does it.

Each check returns incidents: start, end, hours, peak and, when the SOP asks for one, the work-order priority and team.
"""
from .data import Dataset, fmt, runs


def _incident(b, sop_id, series, group, unit, **extra):
    peak_at = max(group, key=lambda t: series[t])
    return {
        "building_id": b["building_id"], "building_name": b["name"], "sop_id": sop_id,
        "first_reading": fmt(group[0]), "last_reading": fmt(group[-1]), "hours": len(group),
        "peak": series[peak_at], "unit": unit, "peak_at": fmt(peak_at),
        "priority": None, "team": None, **extra,
    }


def check_chiller(ds: Dataset, b: dict) -> list[dict]:
    s = ds.series[b["building_id"], "chw_supply_temp_c"]
    out = []
    for g in runs(s, lambda t, v: v > 7.5):
        over = sum(s[t] > 9.0 for t in g)
        i = _incident(b, "SOP-H02", s, g, "°C", hours_above_9=over)
        if over and b["type"] == "data centre":
            i.update(priority="P1", team=b["hvac_team"],
                     action=f"Notify facility manager {b['facility_manager']} immediately. Check the standby chiller. If the duty chiller has tripped, start the standby one.")
        elif over:
            i.update(priority="P2", team=b["hvac_team"], action="Raise to the HVAC team.")
        elif len(g) >= 3:
            i.update(priority="P3", team=b["hvac_team"], action="Raise to the HVAC team.")
        else:
            i["action"] = "Log it and keep monitoring. No work order needed."
        out.append(i)
    return out


def check_water(ds: Dataset, b: dict) -> list[dict]:
    if b["type"] == "residential":
        return []
    s = ds.series[b["building_id"], "water_kl"]
    day = sorted(v for t, v in s.items() if t.hour >= 6)
    usual = day[len(day) // 2]
    night = {t: v for t, v in s.items() if t.hour < 6}
    out = []
    for g in runs(night, lambda t, v: v > 1.0):
        if len(g) < 2:
            continue
        i = _incident(b, "SOP-W01", s, g, "kl/h", priority="P1", team=b["plumbing_team"],
                      action=f"Ask {b['facility_manager']} to check the meter on each floor within 4 hours.")
        if i["peak"] > 3.0:
            i["action"] += " Flow is above 3.0 kl/h, so isolate the riser valves floor by floor."
        nights = {t.date() for t, v in night.items() if v > 1.0}
        # Same flow day and night, all week, looks like process water (cooling), not a leak that started.
        if len(nights) >= 5 and sum(s[t] for t in g) / len(g) <= 1.25 * usual:
            i["caution"] = "Meets the written rule, but night flow equals normal daytime flow all week. Likely cooling water: verify before treating it as a leak."
        out.append(i)
    return out


def check_air(ds: Dataset, b: dict) -> list[dict]:
    s = ds.series[b["building_id"], "pm25_ugm3"]
    out = []
    for g in runs(s, lambda t, v: v >= 60):
        above = max((len(r) for r in runs({t: s[t] for t in g}, lambda t, v: v > 100)), default=0)
        i = _incident(b, "SOP-A03", s, g, "µg/m³", consecutive_hours_above_100=above)
        if above >= 2:
            i.update(priority="P2", team=b["hvac_team"], action="Inspect the AHU filters and fresh-air dampers.")
        else:
            i["action"] = "Advisory only. No work order. Mention it in the daily report."
        if i["peak"] > 150:
            i["action"] += f" Notify {b['facility_manager']} and tell occupants to keep windows closed."
        out.append(i)
    return out


def check_after_hours(ds: Dataset, b: dict) -> list[dict]:
    if b["type"] != "commercial office":
        return []
    s = ds.series[b["building_id"], "energy_kwh"]
    day = [v for t, v in s.items() if t.weekday() < 5 and 8 <= t.hour < 20]
    base = sum(day) / len(day)
    out = []
    for g in runs(s, lambda t, v: (t.hour >= 20 or t.hour < 6) and v > 0.45 * base):
        if len(g) < 4:
            continue
        avg = sum(s[t] for t in g) / len(g)
        out.append(_incident(b, "SOP-E04", s, g, "kWh", priority="P3", team=b["hvac_team"],
                             average_after_hours_kwh=round(avg, 1), daytime_average_kwh=round(base, 1),
                             percent_of_daytime=round(100 * avg / base, 1),
                             action="Check the BMS schedules and equipment left running."))
    return out


CHECKS = {"SOP-H02": check_chiller, "SOP-W01": check_water, "SOP-A03": check_air, "SOP-E04": check_after_hours}


def describe(i: dict) -> str:
    """One plain sentence. Used as the tool summary, the work-order evidence and the safe fallback answer."""
    s = (f"{i['building_name']} ({i['building_id']}): {i['sop_id']} incident, readings too high for {i['hours']} hourly readings from "
         f"{i['first_reading']} to {i['last_reading']}, peak {i['peak']} {i['unit']} at {i['peak_at']}")
    if i.get("hours_above_9"):
        s += f", {i['hours_above_9']} hours above 9.0 °C"
    if i.get("consecutive_hours_above_100"):
        s += f", {i['consecutive_hours_above_100']} consecutive hours above 100 µg/m³"
    if "percent_of_daytime" in i:
        s += f". The average over those hours was {i['average_after_hours_kwh']} kWh, and that average is {i['percent_of_daytime']}% of the daytime average"
    s += f". SOP priority {i['priority']}, to be fixed by team {i['team']}." if i["priority"] else "."
    return " ".join(filter(None, [s, i["action"], i.get("caution")]))
