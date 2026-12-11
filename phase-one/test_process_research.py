import json
import os
import subprocess
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from offline_journal import OfflineJournal
from offline_workflow import SNAPSHOT_FIELDS, finalize
from process_research import LocalRole, prepare_with_processes
from test_validate_research import fixture
from validate_research import timestamp


class ProcessResearchTests(unittest.TestCase):
    def command(self, source):
        return [sys.executable, "-c", source]

    def test_workflow_runs_each_role_in_fresh_process_with_expected_inputs(self):
        record = fixture()
        snapshot = {key: record[key] for key in SNAPSHOT_FIELDS}
        now = timestamp(record["qa"]["reviewed_at"])
        prefix = (
            "import json, os, sys; "
            "from pathlib import Path; "
            "data = json.load(sys.stdin); "
            "assert not Path('prior-role').exists(); "
            "Path('prior-role').touch(); "
        )
        report = record["reports"][0] | {"worker_pid": None}
        worker = self.command(
            prefix + "assert 'reports' not in data and 'price' not in data; "
            f"response = {report!r}; response['worker_pid'] = os.getpid(); "
            "print(json.dumps(response))"
        )
        commands = {
            "primary": worker,
            "independent": worker,
            "challenger": self.command(
                prefix + "assert len(data['reports']) == 2 and 'price' not in data; "
                "assert len({r['worker_pid'] for r in data['reports']}) == 2; "
                "print(json.dumps({'material_objection': False, 'reason': 'Synthetic pass'}))"
            ),
            "decide": self.command(
                prefix + "assert data['price']['side'] == 'LAY'; "
                "print(json.dumps({'decision': 'pass', 'reason_codes': ['SYNTHETIC']}))"
            ),
        }
        proposal = prepare_with_processes(
            snapshot, commands, clock=lambda: now,
            timeout_seconds=5, price=record["price"],
        )
        result = finalize(proposal, None, now=now, max_price_age_seconds=60)
        self.assertEqual(result["status"], "pass")
        self.assertFalse(result["publication_authorized"])

    def test_role_does_not_inherit_private_environment(self):
        command = self.command(
            "import json, os; print(json.dumps({'seen': 'JCM_TEST_SECRET' in os.environ}))"
        )
        with patch.dict(os.environ, {"JCM_TEST_SECRET": "synthetic"}):
            self.assertEqual(LocalRole(tuple(command), 5)({}), {"seen": False})

    def test_failure_does_not_echo_worker_stderr(self):
        command = self.command("import sys; sys.stderr.write('private'); sys.exit(1)")
        with self.assertRaisesRegex(ValueError, "^Role execution failed$"):
            LocalRole(tuple(command), 5)({})

    def test_timeout_fails_closed(self):
        command = self.command("import time; time.sleep(2)")
        with self.assertRaisesRegex(ValueError, "timed out"):
            LocalRole(tuple(command), 0.05)({})

    def test_non_object_and_non_finite_outputs_rejected(self):
        for output in ([], {"bad": float("nan")}):
            with self.subTest(output=output):
                command = self.command(f"print({json.dumps(output)!r})")
                with self.assertRaisesRegex(ValueError, "valid JSON object"):
                    LocalRole(tuple(command), 5)({})

    def test_relative_executable_rejected(self):
        with self.assertRaisesRegex(ValueError, "absolute executable"):
            LocalRole((Path(sys.executable).name,), 5)

    def test_cli_journals_proposal_without_approval(self):
        record = fixture()
        snapshot = {key: record[key] for key in SNAPSHOT_FIELDS}
        snapshot["scheduled_off"] = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()

        def response(payload):
            return self.command(f"print({json.dumps(payload)!r})")

        with TemporaryDirectory() as directory:
            root = Path(directory)
            inputs = root / "race.json"
            commands = root / "commands.json"
            journal = root / "journal.sqlite"
            inputs.write_text(json.dumps({"snapshot": snapshot}), encoding="utf-8")
            commands.write_text(json.dumps({
                "timeout_seconds": 5,
                "roles": {
                    "primary": response(record["reports"][0]),
                    "independent": response(record["reports"][1]),
                    "challenger": response({"material_objection": False, "reason": "Synthetic"}),
                    "decide": response({"decision": "pass", "reason_codes": ["SYNTHETIC"]}),
                },
            }), encoding="utf-8")
            completed = subprocess.run(
                [sys.executable, str(Path(__file__).with_name("process_research.py")),
                 str(inputs), str(commands), str(journal)],
                check=True, capture_output=True, text=True,
            )
            output = json.loads(completed.stdout)
            self.assertFalse(output["publication_authorized"])
            history = OfflineJournal(journal).history(output["proposal_sha256"])
            self.assertEqual([entry["kind"] for entry in history], ["proposal"])
            self.assertEqual(history[0]["payload"]["record"]["qa"]["decision"], "pass")
