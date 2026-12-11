import unittest
from datetime import datetime, timezone
from agent_controller import run_research
from challenge_review import review

def t(hour):
    return datetime(2026, 12, 11, hour, tzinfo=timezone.utc)

class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = {"scheduled_off": t(12).isoformat(), "field": ["a", "b"]}
        times = iter([t(6), t(7), t(7), t(8)])
        self.research = run_research(self.snapshot, lambda d: {}, lambda d: {},
                                     clock=lambda: next(times))
    def run_review(self, callback, times=None):
        clock = iter(times or [t(9), t(10)])
        return review(self.snapshot, self.research, callback, clock=lambda: next(clock))
    def test_isolation(self):
        def reviewer(data):
            data["snapshot"]["field"].clear()
            data["reports"].clear()
            return {"material_objection": True, "reason": "Synthetic contradiction"}
        result = self.run_review(reviewer)
        self.assertEqual(self.snapshot["field"], ["a", "b"])
        self.assertEqual(len(self.research["reports"]), 2)
        self.assertTrue(result["requires_further_review"])
        self.assertFalse(result["publication_authorized"])
    def test_no_objection_never_authorizes(self):
        result = self.run_review(lambda d: {"material_objection": False, "reason": "Synthetic"})
        self.assertFalse(result["publication_authorized"])
    def test_missing_verdict(self):
        with self.assertRaises(ValueError):
            self.run_review(lambda d: {"reason": "Synthetic"})
    def test_missing_reason(self):
        with self.assertRaises(ValueError):
            self.run_review(lambda d: {"material_objection": False, "reason": " "})
    def test_snapshot_mismatch(self):
        self.snapshot["field"].append("c")
        with self.assertRaises(ValueError):
            self.run_review(lambda d: {})
    def test_missing_report(self):
        self.research["reports"].pop()
        with self.assertRaises(ValueError):
            self.run_review(lambda d: {})
    def test_late_completion(self):
        with self.assertRaises(ValueError):
            self.run_review(lambda d: {}, [t(9), t(12)])
    def test_early_review(self):
        with self.assertRaises(ValueError):
            self.run_review(lambda d: {}, [t(7), t(9)])
