"""Check future JCM Picks before requesting an app publication."""

import json
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo


FIRST_PROTECTED_DAY = date(2027, 1, 2)
LONDON = ZoneInfo("Europe/London")
IDENTITY = ("date", "race_date", "race_id", "horse_id", "horse", "course", "off_time_uk")


def number(value):
    try:
        value = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError("Missing or invalid numerical evidence") from error
    if not value.is_finite():
        raise ValueError("Missing or invalid numerical evidence")
    return value


def timestamp(value):
    result = datetime.fromisoformat(value)
    if result.tzinfo is None:
        raise ValueError("Price and race times must include a timezone")
    return result


def validate_pick(row, day):
    if row.get("discretionary_daily_selection") or row.get("edge_status") == "UNPROVEN":
        raise ValueError("Discretionary or unproven selections belong on the Watchlist")
    if any(row.get(key) == "PASS" for key in ("strict_method_verdict", "challenged_method_verdict")):
        raise ValueError("Selection failed the strict review")

    odds = number(row["lay_odds"])
    upper = number(row["estimated_win_probability_upper_percent"])
    if not (1 < odds <= 8 and 0 < upper <= 100):
        raise ValueError("Lay price or upper win estimate outside the permitted range")
    band_minimum = 0 if odds < 3 else 2 if odds <= 7 else 1
    cushion = max(band_minimum, number(row.get("cushion_pp", 0)))
    break_even = Decimal(94) / (odds - Decimal("0.06"))
    edge = break_even - upper
    if edge <= 0 or edge < cushion:
        raise ValueError("Upper win estimate leaves insufficient edge at the frozen price")

    quote = row["lay_price_provenance"]
    observed = timestamp(row["price_observed_at"])
    off = timestamp(row["scheduled_off_dt"])
    if observed.astimezone(LONDON).date() != day or observed >= off:
        raise ValueError("Price was not observed on race day before the off")
    if not quote.get("snapshot_commit") or quote.get("verification_status") != "VERIFIED_API_LAY":
        raise ValueError("Verified Exchange capture required")
    if number(quote["price"]) != odds or any(
        not quote.get(key) or str(quote[key]) != str(row.get(f"betfair_{field}"))
        for key, field in (("market_id", "win_market_id"), ("selection_id", "selection_id"))
    ):
        raise ValueError("Exchange quote does not match the published price and runner")


def validate_pick_publication(data_dir, first_day=FIRST_PROTECTED_DAY):
    for research_path in sorted(data_dir.glob("competition-research-*.json")):
        day = date.fromisoformat(research_path.stem.removeprefix("competition-research-"))
        if day < first_day:
            continue
        research = json.loads(research_path.read_text(encoding="utf-8"))
        picks = research["high_competition"]
        if not picks:
            continue
        try:
            if sum(bool(row.get("pick_of_the_day")) for row in picks) > 1:
                raise ValueError("Multiple Pick of the Day badges")
            companions = []
            for prefix, records in (("result-card-details", "details"), ("bet-builder", "rows")):
                source = data_dir / f"{prefix}-{day}.json"
                companion = json.loads(source.read_text(encoding="utf-8"))
                if companion["date"] != day.isoformat():
                    raise ValueError(f"Wrong race day in {source.name}")
                companions.append((source.name, companion[records]))
            for row in picks:
                identity = tuple(row.get(key) for key in IDENTITY)
                if not all(identity) or identity[:2] != (day.isoformat(), day.isoformat()):
                    raise ValueError("Missing or mismatched Pick identity")
                validate_pick(row, day)
                for name, records in companions:
                    matches = [entry for entry in records if tuple(entry.get(key) for key in IDENTITY) == identity]
                    if len(matches) != 1 or any(
                        matches[0].get(key) != row.get(key) for key in ("lay_odds", "result_status")
                    ):
                        raise ValueError(f"{row['horse']} needs one matching settlement row in {name}")
        except (OSError, KeyError, TypeError, ValueError) as error:
            raise SystemExit(f"Pick publication blocked for {day}: {error}") from error


if __name__ == "__main__":
    validate_pick_publication(Path(__file__).resolve().parents[1] / "data")
    print("JCM Pick publication checks passed")
