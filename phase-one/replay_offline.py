"""Replay a synthetic Phase One fixture into a local SQLite journal."""

import argparse
import json
from pathlib import Path

from offline_journal import OfflineJournal
from offline_workflow import prepare
from publication_gate import digest
from validate_research import timestamp


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("journal", type=Path)
    args = parser.parse_args()
    try:
        fixture = json.loads(args.fixture.read_text(encoding="utf-8"))
        if fixture["synthetic"] is not True:
            raise ValueError("Replay requires a synthetic fixture")
        now = timestamp(fixture["as_of"])
        proposal = prepare(
            fixture["snapshot"],
            lambda _: fixture["primary"],
            lambda _: fixture["independent"],
            lambda _: fixture["challenge"],
            lambda _: fixture["qa"],
            clock=lambda: now,
            price=fixture.get("price"),
        )
        approval = None
        if fixture.get("simulate_approval") is True:
            approval = {
                "decision": "approve",
                "approved_at": now.isoformat(),
                "record_sha256": digest(proposal["record"]),
                "proposal_sha256": proposal["proposal_sha256"],
                "synthetic": True,
            }
        journal = OfflineJournal(args.journal)
        key = journal.save(proposal)
        findings = journal.audit(
            key, approval, now=now,
            max_price_age_seconds=fixture["max_price_age_seconds"],
        )
    except (KeyError, TypeError, ValueError, AttributeError, OSError) as error:
        parser.exit(2, f"Replay failed: {error}\n")
    print(json.dumps({"proposal_sha256": key, **findings}, indent=2))
    return int(findings["status"] == "blocked")


if __name__ == "__main__":
    raise SystemExit(main())
