"""Exercise all Phase One roles against a synthetic race with no exchange quote."""

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from offline_journal import OfflineJournal
from process_research import ROLES, prepare_with_processes


def clock():
    return datetime.now(timezone.utc)


def run(model, *, port, timeout_seconds):
    now = clock()
    snapshot = {
        "schema_version": "0.1",
        "methodology": "evidence_and_price_review_v4_2026-11-05",
        "timezone": "Europe/London",
        "race_id": "synthetic-local-smoke",
        "scheduled_off": (now + timedelta(hours=1)).isoformat(),
        "field": [
            {"horse_id": "a", "name": "Synthetic A", "status": "declared"},
            {"horse_id": "b", "name": "Synthetic B", "status": "declared"},
        ],
        "evidence": [{
            "id": "e1",
            "source_url": "https://example.invalid/synthetic",
            "retrieved_at": now.isoformat(),
            "observation": (
                "Synthetic A and Synthetic B have identical demonstrated form and weights. "
                "All relevant conditions are comparable. Neither has a supported reason "
                "to be shortlisted. There is no material data gap and no exchange quote."
            ),
        }],
    }
    worker = str(Path(__file__).resolve().with_name("ollama_worker.py"))
    commands = {
        role: [sys.executable, worker, role, model, "--port", str(port)]
        for role in ROLES
    }
    proposal = prepare_with_processes(
        snapshot, commands, timeout_seconds=timeout_seconds, clock=clock,
    )
    with TemporaryDirectory(prefix="jcm-smoke-") as directory:
        journal = OfflineJournal(Path(directory) / "audit.sqlite")
        key = journal.save(proposal)
        audit = journal.audit(key, None, now=clock(), max_price_age_seconds=60)
    return {
        "model": model,
        "race_id": snapshot["race_id"],
        "proposal_sha256": key,
        "audit": audit,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    parser.add_argument("--port", type=int, default=11434)
    parser.add_argument("--timeout", type=float, default=120)
    args = parser.parse_args()
    print("Running four local roles on a synthetic race. This may take a few minutes.", flush=True)
    try:
        output = run(args.model, port=args.port, timeout_seconds=args.timeout)
    except (ValueError, KeyError, TypeError, OSError) as error:
        parser.exit(2, f"Synthetic run failed: {error}\n")
    print(json.dumps(output, indent=2))
    return int(output["audit"]["status"] != "pass")


if __name__ == "__main__":
    raise SystemExit(main())
