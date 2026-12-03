"""Offline prototype: structural checks only; never authorizes publication."""
from datetime import datetime
import re
import math

def timestamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.utcoffset() is None:
        raise ValueError("timezone required")
    return dt

def check(record):
    errors = []
    def require(ok, code):
        if not ok:
            errors.append(code)
    try:
        require(record["schema_version"] == "0.1", "SCHEMA_VERSION")
        require(record["methodology"] == "evidence_and_price_review_v4_2026-11-05", "METHOD_VERSION")
        require(record["timezone"] == "Europe/London", "TIMEZONE")
        off = timestamp(record["scheduled_off"])
        field = record["field"]
        ids = [r["horse_id"] for r in field]
        require(bool(ids) and len(ids) == len(set(ids)), "FIELD_DUPLICATE_OR_EMPTY")
        active = {r["horse_id"] for r in field if r["status"] == "declared"}
        require(bool(active), "NO_ACTIVE_RUNNERS")
        evidence = record["evidence"]
        refs = {e["id"] for e in evidence}
        require(bool(refs) and len(refs) == len(evidence), "EVIDENCE_DUPLICATE_OR_EMPTY")
        for e in evidence:
            require(e["source_url"].startswith("https://") and bool(e["observation"].strip()), "EVIDENCE_MISSING")
            require(timestamp(e["retrieved_at"]) < off, "POST_OFF_EVIDENCE")
        reports = record["reports"]
        require(len(reports) == 2 and {r["role"] for r in reports} == {"primary", "independent"}, "REPORT_ROLES")
        require(len({r["input_snapshot_sha256"] for r in reports}) == 1, "SNAPSHOT_MISMATCH")
        for report in reports:
            completed = timestamp(report["completed_at"])
            require(completed < off, "POST_OFF_REPORT")
            require(bool(re.fullmatch("[a-f0-9]{64}", report["input_snapshot_sha256"])), "INVALID_SNAPSHOT_HASH")
            runners = report["runners"]
            seen = [r["horse_id"] for r in runners]
            require(set(seen) == active and len(seen) == len(set(seen)), "FIELD_COVERAGE")
            require(set(report["shortlist"]) <= active, "SHORTLIST_IDENTITY")
            for runner in runners:
                require(bool(runner["assessment"].strip()), "EMPTY_ASSESSMENT")
                require(bool(runner["evidence_ids"]) and set(runner["evidence_ids"]) <= refs, "UNKNOWN_EVIDENCE")
                require(not runner["material_gaps"], "MATERIAL_GAP")
        qa = record.get("qa", {})
        if qa.get("decision") in ("pick", "watchlist"):
            challenge = record["challenge"]
            horse = challenge["horse_id"]
            require(horse in active, "CHALLENGE_IDENTITY")
            require(bool(challenge["strongest_winning_case"].strip()), "MISSING_COUNTERCASE")
            require(bool(challenge["weakening_evidence_ids"]) and set(challenge["weakening_evidence_ids"]) <= refs, "COUNTERCASE_EVIDENCE")
            reviewed = timestamp(qa["reviewed_at"])
            require(all(timestamp(r["completed_at"]) <= reviewed for r in reports) and reviewed < off, "QA_TIMING")
            require(bool(qa["reason_codes"]), "QA_REASON_MISSING")
            if qa["decision"] == "pick":
                require(not challenge["unresolved_material_objection"], "UNRESOLVED_OBJECTION")
                require(all(horse in r["shortlist"] for r in reports), "INDEPENDENT_DISAGREEMENT")
                price = record["price"]
                require(price["horse_id"] == horse and price["side"] == "LAY", "PRICE_IDENTITY_OR_SIDE")
                require(bool(price["market_id"] and price["selection_id"] and price["provenance"]), "PRICE_PROVENANCE")
                require(math.isfinite(price["odds"]) and 1.01 <= price["odds"] <= 1000 and math.isfinite(price["available_gbp"]) and price["available_gbp"] > 0, "INVALID_PRICE")
                require(price["delay_status"] in ("live", "delayed"), "UNKNOWN_DELAY")
                require(timestamp(price["retrieved_at"]) <= reviewed, "PRICE_TIMING")
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        errors.append("MALFORMED_OR_INCOMPLETE")
    return {"structural_pass": not errors, "errors": sorted(set(errors)), "publication_authorized": False}
