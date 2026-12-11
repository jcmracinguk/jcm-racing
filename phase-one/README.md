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
