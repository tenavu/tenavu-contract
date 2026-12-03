# tenavu-contract: project context

The common contract of the tenavu family: the document, its JSON schemas, the shipped packs and
the conformance vectors every connector runs from a pinned commit. See the README.

## Technology

Stack: Markdown, JSON Schema 2020-12, YAML, Python (`scripts/check.py`), GitHub Actions
Standards: none
Delivery: E reference
Integration branch: `main`
Data: none
Spec: none: every change takes the small path
Tracker: Linear brunosouzas, team SW, label mulesoft
Approver: brunosouzas
Docs: README.md, docs/, vectors/README.md, AGENTS.md; external: brain vault 10-personal/projects/mulesoft/tenavu/
Article: none

- Build: not applicable
- Test: `uv run --with jsonschema --with pyyaml python scripts/check.py`. CI
  (`.github/workflows/ci.yml`) runs it, with pinned versions, and `actionlint` on every pull request
- Required checks on `main`: `vectors`, `workflows / lint`. Renaming a job changes the ruleset
- Run locally: not applicable
- Deliver and verify: a merge into `main` is read by a connector only when it moves its pinned
  commit; check the CI run on `main`

## Rules for this repository

- Repository text is in English.
- The contract follows SemVer (README, Versioning).
- A behaviour the family shares is changed here first, with its vectors, then in the connectors.
