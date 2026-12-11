"""Read a single indicative Lay quote from an existing private checker capture."""

import math
import re
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from validate_research import timestamp

CHECKER_CAPTURE = (
    "https://github.com/jcmracinguk/jcm-betfair-checker/blob/"
    "{commit}/data/delayed-quotes-latest.json"
)


@dataclass(frozen=True)
class VerifiedMapping:
    """Caller-verified mapping between a racecard runner and exchange identifiers."""

    race_id: str
    horse_id: str
    horse_name: str
    venue: str
    country_code: str
    market_id: str
    selection_id: int


def _normalized(name):
    return " ".join(name.split()).casefold()


def _unique(rows, key, expected):
    matches = [row for row in rows if row[key] == expected]
    if len(matches) != 1:
        raise ValueError(f"Expected one capture entry for {key}")
    return matches[0]


def _positive_number(value):
    return type(value) in (int, float) and 0 < value < math.inf


def import_lay_quote(capture, snapshot, mapping, *, commit, now: datetime, max_age_seconds):
    """Validate an exact market and runner and return the best displayed Lay level.

    Callers must fetch the capture at the given immutable commit and verify
    the Racing API to exchange ID mapping independently before invoking this.
    """
    try:
        return _import_lay_quote(
            capture, snapshot, mapping, commit=commit, now=now,
            max_age_seconds=max_age_seconds,
        )
    except (KeyError, TypeError, AttributeError, OverflowError) as error:
        raise ValueError("Malformed checker capture or race mapping") from error


def _import_lay_quote(capture, snapshot, mapping, *, commit, now, max_age_seconds):
    if not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("Capture requires an immutable commit SHA")
    if not _positive_number(max_age_seconds) or now.utcoffset() is None:
        raise ValueError("Explicit freshness policy and timezone required")
    if (
        type(capture["schema_version"]) is not int or capture["schema_version"] != 1
        or capture["mode"] != "PRIVATE_DELAYED_QUOTE_RESEARCH"
        or capture["source"] != "Betfair Exchange API"
        or capture["currency"] != "GBP"
        or capture["indicative_only"] is not True
    ):
        raise ValueError("Unsupported checker capture")

    off = timestamp(snapshot["scheduled_off"])
    if now >= off or snapshot["race_id"] != mapping.race_id:
        raise ValueError("Snapshot does not match a pre-off race")
    horse = _unique(snapshot["field"], "horse_id", mapping.horse_id)
    expected_name = _normalized(mapping.horse_name)
    if horse["status"] != "declared" or not expected_name or _normalized(horse["name"]) != expected_name:
        raise ValueError("Racecard runner mismatch")

    market = _unique(capture["markets"], "market_id", mapping.market_id)
    uk_off = off.astimezone(ZoneInfo("Europe/London"))
    if (
        not _normalized(mapping.venue)
        or _normalized(market["venue"]) != _normalized(mapping.venue)
        or market["country_code"] != mapping.country_code
        or timestamp(market["scheduled_off_utc"]) != off
        or timestamp(market["scheduled_off_uk"]) != uk_off
        or market["race_date_uk"] != uk_off.date().isoformat()
    ):
        raise ValueError("Capture race identity mismatch")
    if (
        market["market_type"] != "WIN" or market["market_status"] != "OPEN"
        or market["inplay"] is not False or market["is_market_data_delayed"] is not True
        or market["currency"] != "GBP"
    ):
        raise ValueError("Capture market is ineligible")

    retrieved = timestamp(market["retrieved_at_utc"])
    if not 0 <= (now - retrieved).total_seconds() <= max_age_seconds:
        raise ValueError("Capture market retrieval is stale or in the future")
    if type(mapping.selection_id) is not int or mapping.selection_id <= 0:
        raise ValueError("Expected a positive exchange selection ID")
    runner = _unique(market["runners"], "selection_id", mapping.selection_id)
    if (
        type(runner["selection_id"]) is not int or runner["status"] != "ACTIVE"
        or _normalized(runner["horse"]) != expected_name
    ):
        raise ValueError("Capture runner identity or status mismatch")
    levels = runner["available_to_lay"]
    if not isinstance(levels, list) or not levels or any(
        not _positive_number(level["price"])
        or not 1.01 <= level["price"] <= 1000
        or not _positive_number(level["size_gbp"])
        for level in levels
    ):
        raise ValueError("Missing or invalid Lay ladder")
    best = min(levels, key=lambda level: level["price"])
    if sum(level["price"] == best["price"] for level in levels) != 1:
        raise ValueError("Ambiguous Lay ladder")
    return {
        "horse_id": mapping.horse_id,
        "market_id": mapping.market_id,
        "selection_id": str(mapping.selection_id),
        "side": "LAY",
        "odds": best["price"],
        "available_gbp": best["size_gbp"],
        "retrieved_at": market["retrieved_at_utc"],
        "delay_status": "delayed",
        "provenance": CHECKER_CAPTURE.format(commit=commit),
    }
