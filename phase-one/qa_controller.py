"""Offline QA audit gate. Never authorizes publication."""
from publication_gate import digest, preflight
from validate_research import timestamp

def audit(record, approval, challenge, *, now, max_price_age_seconds):
    errors = []
    try:
        findings = preflight(record, approval, now=now,
                             max_price_age_seconds=max_price_age_seconds)
        errors.extend(findings["errors"])
        if not findings["preflight_pass"]:
            errors.append("PREFLIGHT_FAILED")
        if challenge["record_sha256"] != digest(record):
            errors.append("REVIEW_RECORD_MISMATCH")
        if challenge["material_objection"] is not False:
            errors.append("OBJECTION_NOT_CLEARED")
        if not isinstance(challenge["reason"], str) or not challenge["reason"].strip():
            errors.append("MISSING_RATIONALE")
        if not timestamp(challenge["completed_at"]) <= timestamp(record["qa"]["reviewed_at"]) <= now:
            errors.append("REVIEW_TIMING")
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        errors.append("INCOMPLETE_AUDIT")
    return {"status": "blocked" if errors else "needs_review",
            "errors": sorted(set(errors)),
            "publication_authorized": False}
