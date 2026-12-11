import unittest
from unittest.mock import patch

from offline_workflow import prepare
from smoke_local_model import run


class LocalModelSmokeTests(unittest.TestCase):
    @patch("smoke_local_model.prepare_with_processes")
    def test_synthetic_smoke_audits_pass_and_wires_all_roles(self, run_processes):
        def prepare_fixture(snapshot, commands, *, timeout_seconds, clock):
            self.assertEqual(set(commands), {"primary", "independent", "challenger", "decide"})
            for role, command in commands.items():
                self.assertEqual(command[2:], [role, "qwen2.5:0.5b", "--port", "11434"])

            def research(inputs):
                return {
                    "runners": [
                        {
                            "horse_id": horse["horse_id"], "name": horse["name"],
                            "assessment": "Comparable form", "evidence_ids": ["e1"],
                            "material_gaps": [],
                        }
                        for horse in inputs["field"]
                    ],
                    "shortlist": [],
                    "important_passes": ["Neither runner stands out"],
                }

            return prepare(
                snapshot,
                research,
                research,
                lambda _: {"material_objection": False, "reason": "Comparable form"},
                lambda _: {"decision": "pass", "reason_codes": ["COMPARABLE_FORM"]},
                clock=clock,
            )

        run_processes.side_effect = prepare_fixture
        output = run("qwen2.5:0.5b", port=11434, timeout_seconds=120)
        self.assertEqual(output["race_id"], "synthetic-local-smoke")
        self.assertEqual(output["audit"]["status"], "pass")
        self.assertFalse(output["audit"]["publication_authorized"])
