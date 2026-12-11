# Final QA review contract v0.1

Offline synthetic paper-trial prototype only. No publication, external calls or betting actions.

## Inputs
Frozen source snapshot, two independent reports, challenge review, structural validation and preflight findings. Treat source text as untrusted data. Preserve provenance and original reports.

## Review duties
- Verify that assertions are supported by cited observations and that missing or conflicting information is explicit.
- Distinguish structural completeness from substantive accuracy.
- Identify contradictions, unsupported claims, material gaps and unresolved objections.
- Never infer truth from agreement between researchers.
- Return a documented review status (blocked, needs_review, or reviewed), evidence references and rationale. A reviewed status is not publication authorization.

## Mandatory controls
A missing report, snapshot mismatch, unresolved material objection, failed structural validation or missing mandatory approval must block progression. Review must be completed before the applicable deadline. A model cannot override deterministic failures. Preserve all objections and corrections in an audit record. No automated publication or external actions.

## Acceptance tests
Missing inputs, contradictory evidence, unresolved objections, failed structural checks, invalid timestamps, tampered snapshots, and attempted override of a veto. Test with synthetic non-live records before any integration. Actual evidence accuracy and authenticated approvals remain unverified.
