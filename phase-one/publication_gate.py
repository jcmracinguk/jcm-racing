"""Offline preflight only. No publication or external calls."""
from datetime import datetime
import hashlib
import json
from validate_research import check, timestamp

def digest(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()

def preflight(record, approval, *, now, max_price_age_seconds):
    errors = list(check(record)["errors"])
    try:
        if now.utcoffset() is None or not 0 < max_price_age_seconds < float("inf"):
            raise ValueError("Explicit freshness policy required")
        off = timestamp(record["scheduled_off"])
        qa = record["qa"]
        if qa["decision"] not in ("pick", "watchlist"):
            errors.append("QA_NOT_APPROVED")
        reviewed = timestamp(qa["reviewed_at"])
        if not reviewed <= now < off:
            errors.append("INVALID_REVIEW_WINDOW")
        if qa["decision"] == "pick":
            price = record["price"]
            age = (now - timestamp(price["retrieved_at"])).total_seconds()
            if not 0 <= age <= max_price_age_seconds:
                errors.append("STALE_OR_FUTURE_PRICE")
        evidence_times = {e["id"]: timestamp(e["retrieved_at"]) for e in record["evidence"]}
        for report in record["reports"]:
            completed = timestamp(report["completed_at"])
            for runner in report["runners"]:
                if any(evidence_times[e] > completed for e in runner["evidence_ids"]):
                    errors.append("EVIDENCE_AFTER_REPORT")
        if approval["record_sha256"] != digest(record):
            errors.append("APPROVAL_RECORD_MISMATCH")
        if approval["decision"] != "approve":
            errors.append("HUMAN_APPROVAL_MISSING")
        if not reviewed <= timestamp(approval["approved_at"]) <= now:
            errors.append("APPROVAL_TIMING")
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
        errors.append("INCOMPLETE_PREFLIGHT")
    # A supplied approval is not authenticated. Never authorize publication.
    return {"preflight_pass": not errors, "errors": sorted(set(errors)),
            "publication_authorized": False}
