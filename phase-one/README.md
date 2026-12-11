# Phase One offline workflow

Run the integration and regression suite from the repository root.

```sh
python3 -m unittest discover -s phase-one -v
```

The offline entry point is `offline_workflow.prepare`. Pass a pre-race racecard and evidence snapshot, two independent researcher callbacks, a challenge callback, a QA decision callback and an explicit timezone-aware clock. A caller may supply a frozen exchange quote. The researchers and challenger receive no quote. The QA callback receives the sealed reports, challenge and supplied quote and returns a decision with reason codes. Callbacks run in the same Python process. Copies isolate their inputs from accidental mutation. Separate execution and model access would require separate adapters.

Save the proposal with `OfflineJournal.save` using a local SQLite path outside the repository. For an audit, call `OfflineJournal.audit` with the saved proposal hash, approval record, current time and explicit quote freshness limit in seconds. Approval for a Pick or Watchlist includes `decision: "approve"`, `approved_at`, `record_sha256` and `proposal_sha256`. An audit records its findings and can be repeated after a restart. Repeating the exact event is idempotent. Use `OfflineJournal.history` to retrieve the original proposal and audit attempts in insertion order.

A successful Pick or Watchlist audit reports `needs_review`. Pass and reject are recorded as their own outcomes. The offline prototype supplies no authenticated approvals, remote storage, provider connections or publication capability. Use synthetic evidence and approvals for testing. Hashes check consistency between stages and an approval record. They do not authenticate someone with write access to the journal. Source quality and the current canonical racing methodology require validation before a prospective paper trial.

## Synthetic replay

Run `python3 phase-one/replay_offline.py fixture.json /path/to/offline.sqlite` to exercise the workflow with recorded synthetic inputs. Supply a JSON object with `synthetic: true`, a timezone-aware `as_of` timestamp, `snapshot`, `primary`, `independent`, `challenge`, `qa` and `max_price_age_seconds`. A `price` is needed for a Pick. A fixture may set `simulate_approval: true` to exercise approval checks with a labelled synthetic approval. The replay clock stays at `as_of`, so repeated runs of the same fixture produce the same proposal and audit entry. The command prints the proposal hash and audit findings. Exit codes 0, 1 and 2 represent a completed audit, a blocked audit and a fixture error respectively. The integration suite exercises the command with a generated fixture.

## Import a private Betfair capture

Use `betfair_capture.import_lay_quote` with the checker cache fetched at a full Git commit SHA, the race snapshot and a `VerifiedMapping` supplied by the caller. Verify the mapping against the Racing API racecard and the exchange market independently. It carries the Racing API race and horse IDs, horse name, venue, country, exchange market ID and numeric exchange selection ID. Pass a timezone-aware audit time and a positive freshness limit. The importer checks race and runner identity, pre-off market state and the market's own retrieval time. It returns the lowest displayed Lay price and the GBP amount at that exact level. Pass this result as `price` to `offline_workflow.prepare`.

The returned price remains indicative. The import preserves the delayed flag and an immutable private capture reference. Keep captures and generated journals outside the public repository. The importer works on data supplied by the caller and makes no request to the exchange.

## Run separate local research processes

Run `python3 phase-one/process_research.py race.json commands.json /path/to/offline.sqlite`. The private race file contains `snapshot` and an optional `price`. A separate trusted commands file supplies `timeout_seconds` and a `roles` object with argument arrays for `primary`, `independent`, `challenger` and `decide`. Each array starts with an absolute executable path. Use absolute paths for scripts and other files required by a command.

Each command reads one JSON object on standard input and writes one JSON object on standard output. The researcher commands receive the same snapshot in separate processes and temporary working directories. The challenger receives the snapshot and both sealed reports. The decision command receives the challenge, reports and any supplied price. The runner uses the actual UTC clock and stores a proposal only after all required role calls succeed. Audit and approval use the existing journal interface.

Configure commands that you trust. Separate processes and temporary directories isolate ordinary working files and inputs. The runner does not sandbox local workers or prevent them from sharing external services or files. Tests use local synthetic commands. No model backend is configured by default.

## Connect an installed local Ollama model

Use a local Ollama instance with cloud features disabled and an already installed model. Start or configure the instance separately using the [Ollama local-only instructions](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features). Select the exact installed model name and tag. No worker command installs or downloads models.

For each role in the process runner's trusted commands file, use an argument array shaped like this, with absolute paths and the corresponding role name.

```json
["/path/to/python", "/path/to/phase-one/ollama_worker.py", "primary", "installed-model:tag"]
```

The worker checks the installed model list and calls the chat endpoint on 127.0.0.1. Use `--port` only if your local instance listens on a different port. Give the process runner a timeout appropriate for your hardware and the available pre-off window. The worker creates new chat input for every role. Verify research quality with a private paper trial before relying on any outputs. The test suite uses synthetic API replies.

To check a model on the machine running Ollama, run
`python phase-one/smoke_local_model.py qwen2.5:0.5b` from the repository root
with the exact installed tag. This runs all four local roles on an artificial
race and audits the result using a temporary journal. Expected status is
`pass`. The exercise checks integration and abstention on this fixture. It
does not establish research quality on real racecards.
