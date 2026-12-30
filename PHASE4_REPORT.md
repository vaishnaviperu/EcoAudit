# Phase 4 report

## Added
Five domains, stored findings with source/version/effective date and multiple evidence excerpts (table
compliance_findings holds each requirement with its assessment), weighted risk score with append-only history,
compliance API, migration 0003, five synthetic scenarios. Upload accepts effective_date (YYYY-MM-DD, API only).

## Scoring
0.30 severity + 0.25 likelihood + 0.30 environmental impact + 0.15 urgency; high >= 3.7, medium >= 2.4.
Insufficient evidence stays "undetermined" with no score. Factors are model or reviewer judgments.
Weights are a project choice, not a regulatory standard.

## API (/api/v1/compliance)
GET /findings?audit_id=&domain=&status=, GET /findings/{id}, POST /findings/{id}/risk

## Expected scenario results (eval/scenarios.json)
water: supported; waste: potential_gap; air: non_compliance_indicator; energy: insufficient_evidence;
reporting: not_applicable.
The pytest scenarios use a scripted model, so they do NOT measure accuracy. To measure it:
`python -m eval.run_scenarios` (real Gemini). Not run yet.

## Verification
See PHASE4_TEST_RESULTS.txt. Not run: Docker, PostgreSQL, Qdrant server, real Gemini.

## Limits
- Audits created before this phase are not copied into the new tables.
- Each requirement is stored per audit; there is no shared requirement catalogue or version comparison.
- At most 8 requirements per audit. No login, so reviewer identity is not recorded. No new UI.
