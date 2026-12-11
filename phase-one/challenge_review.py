"""Offline evidence review; no external calls or publication."""
import json
import hashlib
from agent_controller import canonical
from validate_research import timestamp

def review(snapshot, research, reviewer, *, clock):
    """Review sealed reports using an injected reviewer; fail closed."""
    frozen = canonical(snapshot)
    fingerprint = hashlib.sha256(frozen.encode()).hexdigest()
    reports = json.loads(canonical(research["reports"]))
    if research["snapshot_sha256"] != fingerprint:
        raise ValueError("Snapshot mismatch")
    if len(reports) != 2 or {r["role"] for r in reports} != {"primary", "independent"}:
        raise ValueError("Missing independent report")
    if any(r["input_snapshot_sha256"] != fingerprint for r in reports):
        raise ValueError("Report snapshot mismatch")
    off = timestamp(snapshot["scheduled_off"])
    started = clock()
    if started.utcoffset() is None or not all(timestamp(r["completed_at"]) <= started < off for r in reports):
        raise ValueError("Invalid review window")
    payload = {"snapshot": json.loads(frozen), "reports": reports}
    result = json.loads(canonical(reviewer(json.loads(canonical(payload)))))
    completed = clock()
    if completed.utcoffset() is None or not started <= completed < off:
        raise ValueError("Invalid review completion")
    if not isinstance(result, dict) or type(result.get("material_objection")) is not bool:
        raise ValueError("Missing review verdict")
    if not isinstance(result.get("reason"), str) or not result["reason"].strip():
        raise ValueError("Missing review rationale")
    return {"review": result, "snapshot_sha256": fingerprint,
            "input_sha256": hashlib.sha256(canonical(payload).encode()).hexdigest(),
            "completed_at": completed.isoformat(),
            "requires_further_review": True,
            "publication_authorized": False}
