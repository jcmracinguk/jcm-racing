"""Connect the Phase One stages using injected, offline adapters."""

import json

from agent_controller import canonical, run_research
from challenge_review import review
from publication_gate import digest
from qa_controller import audit
from validate_research import check, timestamp

SNAPSHOT_FIELDS = {
    "schema_version", "methodology", "timezone", "race_id", "scheduled_off",
    "field", "evidence",
}
ROW_FIELDS = {
    "field": {"horse_id", "name", "status"},
    "evidence": {"id", "source_url", "retrieved_at", "observation"},
}


def prepare(snapshot, primary, independent, challenger, decide, *, clock, price=None):
    """Freeze a proposal for later, exact-record approval and final audit.

    The adapters receive copies. Only the decision adapter sees the price.
    Adapter failures propagate to the caller, leaving no approvable proposal.
    """
    snapshot = json.loads(canonical(snapshot))
    price = json.loads(canonical(price))
    if set(snapshot) != SNAPSHOT_FIELDS:
        raise ValueError("Unexpected or missing snapshot fields")
    for key, fields in ROW_FIELDS.items():
        if not isinstance(snapshot[key], list) or any(
            not isinstance(row, dict) or set(row) != fields for row in snapshot[key]
        ):
            raise ValueError(f"Invalid snapshot {key}")
    now = clock()
    off = timestamp(snapshot["scheduled_off"])
    if now.utcoffset() is None or now >= off:
        raise ValueError("Snapshot outside pre-race window")
    if any(timestamp(item["retrieved_at"]) > now for item in snapshot["evidence"]):
        raise ValueError("Evidence unavailable at start")

    research = run_research(snapshot, primary, independent, clock=clock)
    record = {**snapshot, "reports": research["reports"]}
    for report in record["reports"]:
        _validate_report_shape(report)
    findings = check(record)
    if not findings["structural_pass"]:
        raise ValueError(f"Invalid research: {', '.join(findings['errors'])}")

    challenge = review(snapshot, research, challenger, clock=clock)
    payload = {**record, "challenge": challenge["review"], "price": price}
    decision = json.loads(canonical(decide(json.loads(canonical(payload)))))
    reviewed = clock()
    if reviewed.utcoffset() is None or not timestamp(challenge["completed_at"]) <= reviewed < off:
        raise ValueError("Invalid decision time")
    if decision["decision"] not in ("pick", "watchlist", "pass", "reject"):
        raise ValueError("Invalid decision")
    reasons = decision["reason_codes"]
    if not isinstance(reasons, list) or not reasons or any(
        not isinstance(reason, str) or not reason.strip() for reason in reasons
    ):
        raise ValueError("Decision requires reason codes")

    record["qa"] = {
        "decision": decision["decision"],
        "reason_codes": reasons,
        "reviewed_at": reviewed.isoformat(),
    }
    if decision["decision"] in ("pick", "watchlist"):
        record["challenge"] = _countercase(challenge["review"])
        if price is not None:
            record["price"] = price
    return {
        "record": record,
        "challenge": challenge,
        "proposal_sha256": digest({"record": record, "challenge": challenge}),
        "publication_authorized": False,
    }


def _validate_report_shape(report):
    role = report["role"]
    for key in ("runners", "shortlist", "important_passes"):
        if not isinstance(report.get(key), list):
            raise ValueError(f"{role} research: {key} must be an array")
    for key in ("shortlist", "important_passes"):
        if any(not isinstance(item, str) for item in report[key]):
            raise ValueError(f"{role} research: {key} entries must be strings")
    for index, runner in enumerate(report["runners"], start=1):
        if not isinstance(runner, dict):
            raise ValueError(f"{role} research: runner {index} must be an object")
        for key in ("horse_id", "assessment"):
            if not isinstance(runner.get(key), str):
                raise ValueError(f"{role} research: runner {index} needs a string {key}")
        for key in ("evidence_ids", "material_gaps"):
            items = runner.get(key)
            if not isinstance(items, list) or any(not isinstance(item, str) for item in items):
                raise ValueError(f"{role} research: runner {index} needs a string array for {key}")


def _countercase(verdict):
    return {
        "horse_id": verdict["horse_id"],
        "strongest_winning_case": verdict["strongest_winning_case"],
        "weakening_evidence_ids": verdict["weakening_evidence_ids"],
        "unresolved_material_objection": verdict["material_objection"],
    }


def finalize(proposal, approval, *, now, max_price_age_seconds):
    """Audit the exact offline proposal. Approval is supplied by the caller."""
    errors = []
    try:
        record = proposal["record"]
        challenge = proposal["challenge"]
        if proposal["proposal_sha256"] != digest({"record": record, "challenge": challenge}):
            errors.append("PROPOSAL_MISMATCH")
        snapshot = {key: record[key] for key in SNAPSHOT_FIELDS}
        snapshot_sha256 = digest(snapshot)
        reports = record["reports"]
        if challenge["snapshot_sha256"] != snapshot_sha256 or any(
            report["input_snapshot_sha256"] != snapshot_sha256 for report in reports
        ):
            errors.append("SNAPSHOT_MISMATCH")
        if challenge["input_sha256"] != digest({"snapshot": snapshot, "reports": reports}):
            errors.append("REVIEW_INPUT_MISMATCH")

        reviewed = timestamp(record["qa"]["reviewed_at"])
        completed = timestamp(challenge["completed_at"])
        if not (
            all(timestamp(report["completed_at"]) <= completed for report in reports)
            and completed <= reviewed <= now < timestamp(record["scheduled_off"])
        ):
            errors.append("REVIEW_TIMING")

        decision = record["qa"]["decision"]
        if decision in ("pass", "reject"):
            errors.extend(check(record)["errors"])
            status = decision
        else:
            verdict = challenge["review"]
            if record["challenge"] != _countercase(verdict):
                errors.append("REVIEW_COUNTERCASE_MISMATCH")
            if not approval or approval.get("proposal_sha256") != proposal["proposal_sha256"]:
                errors.append("APPROVAL_PROPOSAL_MISMATCH")
            findings = audit(
                record,
                approval,
                {
                    "record_sha256": digest(record),
                    "material_objection": verdict["material_objection"],
                    "reason": verdict["reason"],
                    "completed_at": challenge["completed_at"],
                },
                now=now,
                max_price_age_seconds=max_price_age_seconds,
            )
            errors.extend(findings["errors"])
            status = findings["status"]
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        errors.append("INCOMPLETE_WORKFLOW")
    return {
        "status": "blocked" if errors else status,
        "errors": sorted(set(errors)),
        "publication_authorized": False,
    }
