"""The five tools the model can call. Every result carries a plain-English `summary` written by code."""
import json
import re
from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

from .data import UNITS, ToolError, dataset, fmt
from .sop_checks import CHECKS, describe

Metric = Literal["energy_kwh", "water_kl", "chw_supply_temp_c", "pm25_ugm3"]
SopId = Literal["SOP-H02", "SOP-W01", "SOP-A03", "SOP-E04"]


class Args(BaseModel):
    @field_validator("*", mode="before")
    @classmethod
    def blank_is_missing(cls, v):
        return None if isinstance(v, str) and v.strip().lower() in ("", "null", "none") else v


class GetBuilding(Args):
    building: str = Field(description="Building ID or name, e.g. GIFT-T1, Tower 1, data centre")


class QueryReadings(Args):
    building: str = Field(description="Building ID or name, or 'all' to compare every building")
    metric: Metric = Field(description="energy_kwh = electricity, water_kl = water, chw_supply_temp_c = chilled water temperature, pm25_ugm3 = indoor air quality")
    start_date: str | None = Field(None, description="YYYY-MM-DD, exactly the date the operator asked for. Leave out for the whole week.")
    end_date: str | None = Field(None, description="YYYY-MM-DD, last day included. Leave out for a single day.")


class CheckSop(Args):
    sop_id: SopId = Field(description="SOP-H02 = chilled water, SOP-W01 = water leak, SOP-A03 = indoor air, SOP-E04 = equipment left on overnight")
    building: str = Field("all", description="Building ID or name, or 'all'")

    @field_validator("building", mode="after")
    @classmethod
    def default_all(cls, v):
        return v or "all"


class SearchSops(Args):
    query: str = Field(description="Topic or SOP ID, e.g. chilled water temperature")


class CreateWorkOrder(Args):
    building: str = Field(description="Building ID or name")
    sop_id: SopId = Field(description="The SOP the incident falls under")
    summary: str = Field(max_length=300, description="One line describing the problem")


def get_building(a: GetBuilding, ctx) -> dict:
    b = dataset().resolve(a.building)
    return {**b, "summary": f"{b['name']} ({b['building_id']}) is a {b['type']} with {b['floors']} floors and {b['gross_area_m2']} m². "
            f"Facility manager: {b['facility_manager']}. HVAC team: {b['hvac_team']}. Plumbing team: {b['plumbing_team']}."}


def query_readings(a: QueryReadings, ctx) -> dict:
    ds = dataset()
    targets = list(ds.buildings.values()) if a.building.lower() == "all" else [ds.resolve(a.building)]
    start, end = ds.period(a.start_date, a.end_date)
    unit, rows = UNITS[a.metric], []
    for b in targets:
        s = ds.values(b["building_id"], a.metric, start, end)
        hi, lo = max(s, key=s.__getitem__), min(s, key=s.__getitem__)
        row = {"building_id": b["building_id"], "name": b["name"], "max": s[hi], "max_at": fmt(hi),
               "min": s[lo], "min_at": fmt(lo), "average": round(sum(s.values()) / len(s), 2)}
        if a.metric in ("energy_kwh", "water_kl"):  # a total only makes sense for quantities, not temperatures
            row["total"] = round(sum(s.values()), 2)
        rows.append(row)
    rows.sort(key=lambda r: r["max"], reverse=True)
    lines = [f"{r['name']} ({r['building_id']}): " + (f"total {r['total']} {unit}, " if "total" in r else "")
             + f"average {r['average']} {unit}, highest hour {r['max']} {unit} at {r['max_at']}, lowest {r['min']} {unit} at {r['min_at']}" for r in rows]
    used_a, used_b = max(start, ds.first), min(end, ds.last)
    out = {"metric": a.metric, "unit": unit, "from": fmt(used_a), "to": fmt(used_b), "results": rows,
           "summary": f"{a.metric} from {fmt(used_a)} to {fmt(used_b)}. " + ("Highest first. " if len(rows) > 1 else "") + "; ".join(lines) + "."}
    if (used_a, used_b) != (start, end):
        out["note"] = f"Only part of that period has data. Data covers {ds.coverage}."
    return out


def _incidents(sop_id: str, building: str) -> list[dict]:
    ds = dataset()
    targets = list(ds.buildings.values()) if building.lower() == "all" else [ds.resolve(building)]
    return [i for b in targets for i in CHECKS[sop_id](ds, b)]


def check_sop(a: CheckSop, ctx) -> dict:
    ds = dataset()
    found = _incidents(a.sop_id, a.building)
    where = "all buildings" if a.building.lower() == "all" else ds.resolve(a.building)["name"]
    flagged = [i for i in found if not i.get("caution")]
    repeats = [i for i in found if i.get("caution")]
    lines = [describe(i) for i in sorted(flagged, key=lambda i: i["priority"] or "P9")]
    for name in dict.fromkeys(i["building_name"] for i in repeats):  # seven identical nights become one line
        same = [i for i in repeats if i["building_name"] == name]
        lines.append(f"{name}: night flow above 1.0 kl/h on {len(same)} nights, peak {max(i['peak'] for i in same)} kl/h. {same[0]['caution']}")
    head = f"Checked {a.sop_id} for {where}, {ds.coverage}. "
    return {"sop_id": a.sop_id, "incident_count": len(lines),
            "summary": head + (" ".join(lines) if lines else "No incidents found.")}


STOP = set("a an and are about be do does for from how in is it of on or our say should sop the to we what when".split())


def _words(text: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9.]+", text.lower()) if w not in STOP}


def search_sops(a: SearchSops, ctx) -> dict:
    """Keyword overlap, title counts triple. Four short files do not justify a vector database."""
    sops, q = dataset().sops, _words(a.query)
    direct = [s for s in sops if s.lower() in a.query.lower()]
    score = {s: 3 * len(q & _words(d["title"])) + len(q & _words(d["text"])) for s, d in sops.items()}
    best = direct[0] if direct else max(score, key=score.__getitem__)
    if not direct and score[best] == 0:
        titles = [d["title"] for d in sops.values()]
        return {"found": False, "available": titles, "summary": "No SOP matches that. Available SOPs: " + "; ".join(titles) + "."}
    return {"found": True, "sop_id": best, "summary": sops[best]["text"]}


def create_work_order(a: CreateWorkOrder, ctx) -> dict:
    """Model picks building and SOP. Code decides priority, team and evidence, so they cannot be made up."""
    if not ctx.may_create:
        raise ToolError("not_requested", "The operator has not asked for a work order in this message. Do not create one. Offer to raise it instead.")
    b = dataset().resolve(a.building)
    due = [i for i in _incidents(a.sop_id, b["building_id"]) if i["priority"]]
    if not due:
        raise ToolError("no_incident", f"No {a.sop_id} incident at {b['name']} needs a work order. Nothing was created.")
    i = min(due, key=lambda i: (i["priority"], -i["peak"]))
    order, created = ctx.store.add_work_order(
        building_id=b["building_id"], sop_id=a.sop_id, priority=i["priority"], team=i["team"], summary=a.summary,
        evidence=describe(i), incident_start=i["first_reading"], session_id=ctx.session_id)
    ctx.order_ok = True
    state = "Created" if created else "This work order already existed, so no duplicate was made:"
    return {"created": created, "work_order_id": order["work_order_id"], "priority": order["priority"], "team": order["team"],
            "summary": f"{state} {order['work_order_id']}, {order['priority']} to {order['team']}. {order['evidence']}"}


TOOLS: dict[str, tuple[type[Args], Callable[..., dict], str]] = {
    "get_building": (GetBuilding, get_building, "Look up a building: type, size, facility manager and maintenance teams."),
    "query_readings": (QueryReadings, query_readings, "Get totals, averages, highest and lowest sensor values for a building and period."),
    "check_sop": (CheckSop, check_sop, "Find out if anything was wrong this week. Checks readings against an SOP's limits and returns incidents."),
    "search_sops": (SearchSops, search_sops, "Read what an SOP says to do."),
    "create_work_order": (CreateWorkOrder, create_work_order, "Create a work order. Only when the operator asks for one to be raised."),
}


def _schema(model) -> dict:
    """Flat JSON schema: small models do worse with anyOf and titles."""
    raw = model.model_json_schema()
    props = {}
    for name, p in raw["properties"].items():
        kind = p.get("type") or next(x["type"] for x in p["anyOf"] if x["type"] != "null")
        props[name] = {"type": kind, "description": p["description"], **({"enum": p["enum"]} if "enum" in p else {})}
    return {"type": "object", "properties": props, "required": raw.get("required", [])}


SCHEMAS: list[dict] = [{"type": "function", "function": {"name": n, "description": d, "parameters": _schema(m)}} for n, (m, _, d) in TOOLS.items()]


def run_tool(name: str, args, ctx) -> dict:
    """Never raises for a model mistake. The error goes back to the model so it can correct itself."""
    if name not in TOOLS:
        return {"error": "unknown_tool", "message": f"There is no tool '{name}'. Use one of: {', '.join(TOOLS)}."}
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            args = None
    if not isinstance(args, dict):
        return {"error": "bad_arguments", "message": "Arguments must be a JSON object."}
    model, fn, _ = TOOLS[name]
    try:
        return fn(model(**args), ctx)
    except ValidationError as e:
        problems = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())
        return {"error": "bad_arguments", "message": f"Fix these arguments and call {name} again. {problems}"}
    except ToolError as e:
        return e.payload
