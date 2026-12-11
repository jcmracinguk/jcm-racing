import unittest
from datetime import datetime
from test_validate_research import fixture
from publication_gate import digest
from qa_controller import audit

class AuditTests(unittest.TestCase):
    def setUp(self):
        self.record = fixture()
        self.now = datetime.fromisoformat("2026-12-03T08:02:00+00:00")
        self.approval = dict(record_sha256=digest(self.record), decision="approve",
                             approved_at="2026-12-03T08:01:00+00:00")
        self.challenge = dict(record_sha256=digest(self.record), material_objection=False,
                              reason="Synthetic review", completed_at="2026-12-03T08:00:00+00:00")
    def run_audit(self):
        result = audit(self.record, self.approval, self.challenge, now=self.now,
                       max_price_age_seconds=300)
        self.assertFalse(result["publication_authorized"])
        return result
    def reject(self, code):
        result = self.run_audit()
        self.assertEqual(result["status"], "blocked")
        self.assertIn(code, result["errors"])
    def test_valid_requires_review(self):
        self.assertEqual(self.run_audit()["status"], "needs_review")
    def test_objection(self):
        self.challenge["material_objection"] = True
        self.reject("OBJECTION_NOT_CLEARED")
    def test_missing_challenge(self):
        self.challenge = {}
        self.reject("INCOMPLETE_AUDIT")
    def test_tampered_record(self):
        self.record["evidence"][0]["observation"] = "Changed"
        self.reject("REVIEW_RECORD_MISMATCH")
    def test_missing_rationale(self):
        self.challenge["reason"] = ""
        self.reject("MISSING_RATIONALE")
    def test_late_review(self):
        self.challenge["completed_at"] = "2026-12-03T08:01:00+00:00"
        self.reject("REVIEW_TIMING")
    def test_missing_approval(self):
        self.approval = {}
        self.reject("PREFLIGHT_FAILED")
    def test_failed_validation(self):
        self.record["reports"].pop()
        self.reject("PREFLIGHT_FAILED")
