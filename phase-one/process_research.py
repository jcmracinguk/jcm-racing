"""Run explicitly configured Phase One roles as separate local processes."""

import argparse
import json
import math
import os
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_controller import canonical
from offline_journal import OfflineJournal
from offline_workflow import prepare

ROLES = ("primary", "independent", "challenger", "decide")


@dataclass(frozen=True)
class LocalRole:
    """One trusted command accepting one JSON object on stdin and stdout."""

    command: tuple[str, ...]
    timeout_seconds: float

    def __post_init__(self):
        if (
            not self.command
            or any(not isinstance(arg, str) or not arg for arg in self.command)
            or not Path(self.command[0]).is_absolute()
        ):
            raise ValueError("Role commands require an absolute executable path")
        if (
            type(self.timeout_seconds) not in (int, float)
            or not 0 < self.timeout_seconds < math.inf
        ):
            raise ValueError("Role timeout must be positive and finite")

    def __call__(self, payload):
        # Preserve only the OS settings needed to start a local executable.
        environment = {
            key: os.environ[key]
            for key in ("PATH", "SYSTEMROOT", "WINDIR")
            if key in os.environ
        }
        environment["PYTHONUTF8"] = "1"
        with TemporaryDirectory(prefix="jcm-role-") as directory:
            try:
                completed = subprocess.run(
                    self.command,
                    input=canonical(payload),
                    capture_output=True,
                    encoding="utf-8",
                    cwd=directory,
                    env=environment,
                    timeout=self.timeout_seconds,
                    check=True,
                )
            except subprocess.TimeoutExpired as error:
                raise ValueError("Role timed out") from error
            except (subprocess.CalledProcessError, OSError, UnicodeError) as error:
                raise ValueError("Role execution failed") from error
        try:
            response = json.loads(completed.stdout)
            canonical(response)
        except ValueError as error:
            raise ValueError("Role must return one valid JSON object") from error
        if not isinstance(response, dict):
            raise ValueError("Role must return one valid JSON object")
        return response


def prepare_with_processes(snapshot, commands, *, timeout_seconds, clock, price=None):
    """Create a proposal using fresh processes for each role."""
    if set(commands) != set(ROLES):
        raise ValueError("Provide one command for each research and review role")
    roles = {}
    for role in ROLES:
        if not isinstance(commands[role], (list, tuple)):
            raise ValueError(f"{role} command must be an argument array")
        worker = LocalRole(tuple(commands[role]), timeout_seconds)

        def invoke(payload, *, role=role, worker=worker):
            try:
                return worker(payload)
            except ValueError as error:
                raise ValueError(f"{role}: {error}") from error

        roles[role] = invoke
    return prepare(snapshot, **roles, clock=clock, price=price)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Private JSON with snapshot and optional price")
    parser.add_argument("commands", type=Path, help="Trusted JSON with role commands and timeout")
    parser.add_argument("journal", type=Path)
    args = parser.parse_args()
    try:
        inputs = json.loads(args.input.read_text(encoding="utf-8"))
        config = json.loads(args.commands.read_text(encoding="utf-8"))
        proposal = prepare_with_processes(
            inputs["snapshot"],
            config["roles"],
            timeout_seconds=config["timeout_seconds"],
            clock=lambda: datetime.now(timezone.utc),
            price=inputs.get("price"),
        )
        key = OfflineJournal(args.journal).save(proposal)
    except (KeyError, TypeError, ValueError, AttributeError, OSError) as error:
        parser.exit(2, f"Proposal failed: {error}\n")
    print(json.dumps({"proposal_sha256": key, "publication_authorized": False}))


if __name__ == "__main__":
    main()
