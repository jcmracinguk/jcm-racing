"""Offline controller. Injected researchers only; no API or publication."""
import json
import hashlib
from datetime import datetime

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)

def run_research(snapshot, primary, independent, *, clock):
    frozen = canonical(snapshot)
    fingerprint = hashlib.sha256(frozen.encode()).hexdigest()
    off = datetime.fromisoformat(snapshot["scheduled_off"].replace("Z", "+00:00"))
    if off.utcoffset() is None:
        raise ValueError("Timezone required")
    sealed = []
    for role, researcher in (("primary", primary), ("independent", independent)):
        started = clock()
        if started.utcoffset() is None or started >= off:
            raise ValueError("Research outside pre-race window")
        # Each callback receives a fresh copy, never the other report.
        report = json.loads(canonical(researcher(json.loads(frozen))))
        completed = clock()
        if completed.utcoffset() is None or not started <= completed < off:
            raise ValueError("Invalid completion time")
        report.update(role=role, input_snapshot_sha256=fingerprint,
                      completed_at=completed.isoformat())
        sealed.append(canonical(report))
    return {"snapshot_sha256": fingerprint,
            "reports": [json.loads(item) for item in sealed],
            "publication_authorized": False}
