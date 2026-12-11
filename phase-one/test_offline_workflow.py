import json
import subprocess
import sys
import unittest
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from offline_journal import OfflineJournal
from offline_workflow import SNAPSHOT_FIELDS, finalize, prepare
from publication_gate import digest
from test_validate_research import fixture
from validate_research import timestamp


class OfflineWorkflowTests(unittest.TestCase):
    def setUp(self):
        record = fixture()
        self.snapshot = {key: record[key] for key in SNAPSHOT_FIELDS}
        self.report = record["reports"][0]
        self.price = record["price"]
        self.now = timestamp(record["qa"]["reviewed_at"])
        self.verdict = {
            "horse_id": "a",
            "strongest_winning_case": "Synthetic countercase",
            "weakening_evidence_ids": ["e"],
            "material_objection": False,
            "reason": "Synthetic review rationale",
        }
        self.decision = {"decision": "pick", "reason_codes": ["SYNTHETIC"]}

    def prepare(self, **overrides):
        adapters = {
            "primary": lambda _: self.report,
            "independent": lambda _: self.report,
            "challenger": lambda _: self.verdict,
            "decide": lambda _: self.decision,
            "clock": lambda: self.now,
            "price": self.price,
        }
        return prepare(self.snapshot, **(adapters | overrides))

    def approval(self, proposal):
        return {
            "decision": "approve",
            "record_sha256": digest(proposal["record"]),
            "proposal_sha256": proposal["proposal_sha256"],
            "approved_at": self.now.isoformat(),
        }

    def finalize(self, proposal, approval, *, now=None):
        result = finalize(proposal, approval, now=now or self.now, max_price_age_seconds=60)
        self.assertFalse(result["publication_authorized"])
        return result

    def test_complete_pick_stops_at_manual_review(self):
        proposal = self.prepare()
        self.assertEqual(self.finalize(proposal, self.approval(proposal))["status"], "needs_review")

    def test_pass_without_price_or_approval(self):
        self.decision["decision"] = "pass"
        proposal = self.prepare(price=None, challenger=lambda _: {
            "material_objection": False, "reason": "Neither runner qualified",
        })
        self.assertEqual(self.finalize(proposal, None)["status"], "pass")

    def test_qa_reject_is_preserved(self):
        self.decision["decision"] = "reject"
        proposal = self.prepare()
        self.assertEqual(self.finalize(proposal, self.approval(proposal))["status"], "reject")

    def test_material_objection_blocks_watchlist(self):
        self.decision["decision"] = "watchlist"
        self.verdict["material_objection"] = True
        proposal = self.prepare()
        result = self.finalize(proposal, self.approval(proposal))
        self.assertIn("OBJECTION_NOT_CLEARED", result["errors"])

    def test_adapters_are_isolated(self):
        def primary(snapshot):
            snapshot["field"].clear()
            return self.report

        def independent(snapshot):
            self.assertEqual(snapshot, self.snapshot)
            return self.report

        def decide(payload):
            payload["reports"].clear()
            payload["challenge"]["horse_id"] = "b"
            return self.decision

        proposal = self.prepare(primary=primary, independent=independent, decide=decide)
        self.assertEqual(self.finalize(proposal, self.approval(proposal))["status"], "needs_review")

    def test_future_evidence_rejected_before_research(self):
        self.snapshot["evidence"][0]["retrieved_at"] = (self.now + timedelta(seconds=1)).isoformat()
        with self.assertRaisesRegex(ValueError, "Evidence unavailable"):
            self.prepare(primary=lambda _: self.fail("Research was called"))

    def test_result_fields_rejected_before_research(self):
        self.snapshot["field"][0]["result"] = "won"
        with self.assertRaisesRegex(ValueError, "Invalid snapshot field"):
            self.prepare(primary=lambda _: self.fail("Research was called"))

    def test_incomplete_report_identifies_the_role_and_field(self):
        incomplete = deepcopy(self.report)
        del incomplete["runners"][0]["evidence_ids"]
        with self.assertRaisesRegex(ValueError, "independent research: runner 1.*evidence_ids"):
            self.prepare(independent=lambda _: incomplete)

    def test_missing_runner_stops_before_challenge(self):
        self.report["runners"].pop()
        with self.assertRaisesRegex(ValueError, "FIELD_COVERAGE"):
            self.prepare(challenger=lambda _: self.fail("Challenger was called"))

    def test_missing_approval_blocks_progression(self):
        result = self.finalize(self.prepare(), None)
        self.assertIn("APPROVAL_PROPOSAL_MISMATCH", result["errors"])

    def test_quote_can_expire_during_approval(self):
        proposal = self.prepare()
        result = self.finalize(proposal, self.approval(proposal), now=self.now + timedelta(seconds=61))
        self.assertIn("STALE_OR_FUTURE_PRICE", result["errors"])

    def test_changed_challenge_invalidates_approval(self):
        proposal = self.prepare()
        approval = self.approval(proposal)
        proposal["challenge"]["review"]["reason"] = "Rewritten rationale"
        self.assertIn("PROPOSAL_MISMATCH", self.finalize(proposal, approval)["errors"])

    def test_challenge_cannot_be_reused_with_another_report(self):
        proposal = deepcopy(self.prepare())
        proposal["record"]["reports"][0]["runners"][0]["assessment"] = "Changed assessment"
        proposal["proposal_sha256"] = digest({
            "record": proposal["record"], "challenge": proposal["challenge"],
        })
        result = self.finalize(proposal, self.approval(proposal))
        self.assertIn("REVIEW_INPUT_MISMATCH", result["errors"])

    def test_journal_reopens_and_preserves_blocked_and_successful_audits(self):
        proposal = self.prepare()
        with TemporaryDirectory() as directory:
            path = Path(directory) / "offline.sqlite"
            key = OfflineJournal(path).save(proposal)
            journal = OfflineJournal(path)
            journal.save(proposal)
            options = {"now": self.now, "max_price_age_seconds": 60}
            self.assertEqual(journal.audit(key, None, **options)["status"], "blocked")
            approval = self.approval(proposal)
            result = journal.audit(key, approval, **options)
            self.assertEqual(result["status"], "needs_review")
            self.assertFalse(result["publication_authorized"])
            self.assertEqual(journal.audit(key, approval, **options), result)
            history = OfflineJournal(path).history(key)
            self.assertEqual([event["kind"] for event in history], ["proposal", "audit", "audit"])
            self.assertEqual(history[0]["payload"], proposal)
            self.assertEqual(history[1]["payload"]["findings"]["status"], "blocked")
            self.assertEqual(history[2]["payload"]["findings"], result)

    def test_journal_rejects_tampered_proposal_before_writing(self):
        proposal = self.prepare()
        proposal["record"]["race_id"] = "different-race"
        with TemporaryDirectory() as directory:
            journal = OfflineJournal(Path(directory) / "offline.sqlite")
            with self.assertRaisesRegex(ValueError, "Proposal hash mismatch"):
                journal.save(proposal)
            self.assertEqual(journal.history(proposal["proposal_sha256"]), [])

    def test_replay_command_records_synthetic_approval_and_is_repeatable(self):
        with TemporaryDirectory() as directory:
            fixture_path = Path(directory) / "fixture.json"
            journal_path = Path(directory) / "offline.sqlite"
            fixture_path.write_text(json.dumps({
                "synthetic": True,
                "as_of": self.now.isoformat(),
                "snapshot": self.snapshot,
                "primary": self.report,
                "independent": self.report,
                "challenge": self.verdict,
                "qa": self.decision,
                "price": self.price,
                "simulate_approval": True,
                "max_price_age_seconds": 60,
            }), encoding="utf-8")
            command = [
                sys.executable, str(Path(__file__).with_name("replay_offline.py")),
                str(fixture_path), str(journal_path),
            ]
            first = subprocess.run(command, check=True, capture_output=True, text=True)
            second = subprocess.run(command, check=True, capture_output=True, text=True)
            self.assertEqual(first.stdout, second.stdout)
            output = json.loads(first.stdout)
            self.assertEqual(output["status"], "needs_review")
            self.assertFalse(output["publication_authorized"])
            history = OfflineJournal(journal_path).history(output["proposal_sha256"])
            self.assertEqual(len(history), 2)
            self.assertIs(history[1]["payload"]["approval"]["synthetic"], True)
