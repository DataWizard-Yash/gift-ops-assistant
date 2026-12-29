"""Loads the starter-kit files and does all the arithmetic. The model never sees raw rows."""
import csv
import json
import re
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache

from . import config

IST = timezone(timedelta(hours=5, minutes=30))
HOUR = timedelta(hours=1)
UNITS = {
    "energy_kwh": "kWh",
    "water_kl": "kl",
    "chw_supply_temp_c": "°C",
    "pm25_ugm3": "µg/m³",
}


class ToolError(Exception):
    """An error the model can read and act on."""

    def __init__(self, code: str, message: str, **extra):
        super().__init__(message)
        self.payload = {"error": code, "message": message, **extra}


def fmt(t: datetime) -> str:
    return t.strftime("%Y-%m-%d %H:%M")


class Dataset:
    def __init__(self, folder):
        self.buildings = {b["building_id"]: b for b in json.loads((folder / "buildings.json").read_text("utf-8"))}
        self.series: defaultdict[tuple[str, str], dict[datetime, float]] = defaultdict(dict)
        with open(folder / "readings.csv", newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                t = datetime.fromisoformat(r["timestamp"]).astimezone(IST)
                self.series[r["building_id"], r["metric"]][t] = float(r["value"])
        self.sops = {}
        for path in sorted((folder / "sops").glob("*.md")):
            text = path.read_text("utf-8").strip()
            sop_id = re.search(r"SOP-[A-Z]\d+", text)
            if not sop_id:
                raise ValueError(f"{path.name} has no SOP ID")
            self.sops[sop_id.group()] = {"title": text.splitlines()[0].lstrip("# "), "text": text}
        times = [t for s in self.series.values() for t in s]
        self.first, self.last = min(times), max(times)

    @property
    def coverage(self) -> str:
        return f"{self.first:%Y-%m-%d} to {self.last:%Y-%m-%d}"

    # ---- lookups -------------------------------------------------------
    def resolve(self, name: str) -> dict:
        """Match an ID, short ID, name or type. No fuzzy matching: a wrong guess is worse than an error."""
        q = re.sub(r"[^a-z0-9]+", " ", name.lower().replace("center", "centre")).strip()
        q = re.sub(r"^the ", "", q)
        hits = []
        for b in self.buildings.values():
            bid = b["building_id"].lower().replace("-", " ")
            title = b["name"].lower()
            if q in (bid, bid.split()[-1], title):
                return b
            if q and (q == b["type"] or q in b["type"].split() or q in title.split() or q == re.sub(r" \d+$", "", title)):
                hits.append(b)
        if len(hits) == 1:
            return hits[0]
        valid = [f"{b['building_id']} ({b['name']})" for b in self.buildings.values()]
        if hits:
            raise ToolError("ambiguous_building", f"'{name}' matches more than one building. Call the tool for each one, or ask.",
                            matches=[f"{b['building_id']} ({b['name']})" for b in hits])
        raise ToolError("unknown_building", f"There is no building '{name}'. Do not guess its data.", valid_buildings=valid)

    def missing_building(self, message: str) -> dict | None:
        """The error to give when every building named in the operator's message does not exist."""
        errors = []
        for name in re.findall(r"\b(?:GIFT-\w+|(?:tower|building|data cent(?:re|er)) \d+)\b", message, re.I):
            try:
                self.resolve(name)
                return None
            except ToolError as e:
                errors.append(e.payload)
        return errors[0] if errors else None

    def period(self, start: str | None, end: str | None) -> tuple[datetime, datetime]:
        """Inclusive range. A date-only end means the whole of that day."""
        a = self._parse(start, time(0)) if start else self.first
        if end:
            b = self._parse(end, time(23))
        elif start:
            b = datetime.combine(a.date(), time(23), IST)
        else:
            b = self.last
        if a > b:
            raise ToolError("bad_dates", "start_date is after end_date.")
        if b < self.first or a > self.last:
            raise ToolError("no_data", f"There are no readings for {a:%Y-%m-%d} to {b:%Y-%m-%d}. Data covers {self.coverage} only. "
                            "Tell the operator there is no data for that date. Do not use another date instead.")
        return a, b

    @staticmethod
    def _parse(value: str, default: time) -> datetime:
        value = value.strip()
        try:
            if len(value) == 10:
                return datetime.combine(date.fromisoformat(value), default, IST)
            t = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return t.replace(tzinfo=IST) if t.tzinfo is None else t.astimezone(IST)
        except ValueError:
            raise ToolError("bad_dates", f"'{value}' is not a date. Use YYYY-MM-DD.") from None

    def values(self, bid: str, metric: str, a: datetime, b: datetime) -> dict:
        return {t: v for t, v in self.series[bid, metric].items() if a <= t <= b}


def runs(series: dict, test) -> list[list[datetime]]:
    """Groups of consecutive hours where test(time, value) is true."""
    groups: list[list[datetime]] = []
    for t in sorted(series):
        if not test(t, series[t]):
            continue
        if groups and t - groups[-1][-1] == HOUR:
            groups[-1].append(t)
        else:
            groups.append([t])
    return groups


@lru_cache
def dataset() -> Dataset:
    return Dataset(config.DATA_DIR)
