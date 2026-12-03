import unittest
from datetime import datetime, timedelta
from test_validate_research import fixture
from publication_gate import preflight, digest

class GateTests(unittest.TestCase):
    def setUp(self):
        self.record = fixture()
        self.now = datetime.fromisoformat("2026-12-03T08:02:00+00:00")
        self.approval = dict(record_sha256=digest(self.record), decision="approve",
                             approved_at="2026-12-03T08:01:00+00:00")

    def run_gate(self, age=300):
        result = preflight(self.record, self.approval, now=self.now,
                           max_price_age_seconds=age)
        self.assertFalse(result["publication_authorized"])
        return result

    def reject(self, code, age=300):
        result = self.run_gate(age)
        self.assertFalse(result["preflight_pass"])
        self.assertIn(code, result["errors"])

    def test_valid(self):
        self.assertTrue(self.run_gate()["preflight_pass"])

    def test_changed_price(self):
        self.record["price"]["odds"] = 4.2
        self.reject("APPROVAL_RECORD_MISMATCH")

    def test_changed_evidence(self):
        self.record["evidence"][0]["observation"] = "Changed"
        self.reject("APPROVAL_RECORD_MISMATCH")

    def test_stale_price(self):
        self.reject("STALE_OR_FUTURE_PRICE", age=119)

    def test_future_price(self):
        self.record["price"]["retrieved_at"] = "2026-12-03T08:03:00+00:00"
        self.reject("STALE_OR_FUTURE_PRICE")

    def test_late_evidence(self):
        self.record["evidence"][0]["retrieved_at"] = "2026-12-03T08:01:00+00:00"
        self.reject("EVIDENCE_AFTER_REPORT")

    def test_veto(self):
        self.record["qa"]["decision"] = "reject"
        self.reject("QA_NOT_APPROVED")

    def test_missing_approval(self):
        self.approval = {}
        self.reject("INCOMPLETE_PREFLIGHT")

    def test_denied_approval(self):
        self.approval["decision"] = "deny"
        self.reject("HUMAN_APPROVAL_MISSING")

    def test_early_approval(self):
        self.approval["approved_at"] = "2026-12-03T07:59:00+00:00"
        self.reject("APPROVAL_TIMING")

    def test_future_approval(self):
        self.approval["approved_at"] = "2026-12-03T08:03:00+00:00"
        self.reject("APPROVAL_TIMING")

    def test_race_deadline(self):
        self.now = datetime.fromisoformat(self.record["scheduled_off"])
        self.reject("INVALID_REVIEW_WINDOW")

    def test_invalid_policy(self):
        self.reject("INCOMPLETE_PREFLIGHT", age=0)

if __name__ == "__main__":
    unittest.main()
