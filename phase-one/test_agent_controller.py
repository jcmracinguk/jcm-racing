import unittest
from datetime import datetime, timezone
from agent_controller import run_research

def t(hour):
    return datetime(2026, 12, 3, hour, tzinfo=timezone.utc)

class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = {"scheduled_off": t(12).isoformat(), "field": ["a", "b"]}
    def run_pair(self, first, second, times=None):
        clock = iter(times or [t(8), t(9), t(9), t(10)])
        return run_research(self.snapshot, first, second, clock=lambda: next(clock))
    def test_isolation(self):
        def first(data):
            data["field"].append("fake")
            return {"shortlist": ["a"]}
        def second(data):
            self.assertEqual(data["field"], ["a", "b"])
            self.assertNotIn("shortlist", data)
            return {"shortlist": ["b"]}
        result = self.run_pair(first, second)
        self.assertEqual(self.snapshot["field"], ["a", "b"])
        self.assertEqual(result["reports"][0]["shortlist"], ["a"])
        self.assertEqual(result["reports"][1]["shortlist"], ["b"])
        self.assertFalse(result["publication_authorized"])
    def test_metadata_override(self):
        def researcher(data):
            return {"role": "fake", "input_snapshot_sha256": "fake", "completed_at": "fake"}
        result = self.run_pair(researcher, researcher)
        for role, report in zip(("primary", "independent"), result["reports"]):
            self.assertEqual(report["role"], role)
            self.assertEqual(report["input_snapshot_sha256"], result["snapshot_sha256"])
            self.assertNotEqual(report["completed_at"], "fake")
    def test_late_completion(self):
        with self.assertRaises(ValueError):
            self.run_pair(lambda d: {}, lambda d: {}, [t(8), t(12)])
    def test_late_start(self):
        with self.assertRaises(ValueError):
            self.run_pair(lambda d: {}, lambda d: {}, [t(12)])
    def test_reversed_clock(self):
        with self.assertRaises(ValueError):
            self.run_pair(lambda d: {}, lambda d: {}, [t(9), t(8)])
    def test_failure_stops_pipeline(self):
        def fail(data):
            raise RuntimeError("research failed")
        def forbidden(data):
            self.fail("Second researcher must not run")
        with self.assertRaises(RuntimeError):
            self.run_pair(fail, forbidden)
