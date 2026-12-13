# tenavu-contract

The common contract of the **tenavu** family of open-source Mule 4 connectors (`tenavu-logger`, `tenavu-errors`, `tenavu-audit`): one log event, one data policy, one error body and one audit event, so that every connector, and any log backend, agrees on the same shapes. Apache-2.0. Version **1.0.0**, the tag `v1.0.0`. The three connectors follow it. Their version is `1.0.0-SNAPSHOT`, to try.

| Part | Schema | Implemented by |
|---|---|---|
| Log event | [`schemas/log-event.schema.json`](schemas/log-event.schema.json) | `tenavu-logger`, `tenavu-errors`, `tenavu-audit` |
| Data policy | [`schemas/policy.schema.json`](schemas/policy.schema.json) | `tenavu-logger` |
| Pack (country or company) | [`schemas/pack.schema.json`](schemas/pack.schema.json) | `tenavu-logger` |
| Error body (RFC 9457 Problem Details) | [`schemas/problem.schema.json`](schemas/problem.schema.json) | `tenavu-errors` |
| Error table (company catalog or application) | [`schemas/error-table.schema.json`](schemas/error-table.schema.json) | `tenavu-errors` |
| Conformance vectors | [`vectors/`](vectors) | every connector, in its own tests |

Read [`docs/contract.md`](docs/contract.md) for what each part means: the field names (OpenTelemetry semantic conventions, `tenavu.*` for what is the family's own), the data classes and their floor, the default error table and the audit event.

## Versioning

The contract follows SemVer, independent of the connectors: a field removed or renamed, a meaning changed or a default loosened is a major version; an optional field, slug, detector or pack is a minor one. A consumer validates an event with the schema of the version in its `tenavu.contract.version`, since an older schema rejects a `tenavu.*` or `otel.*` field added in a later minor. The audit event is a profile of `log-event.schema.json`, not a separate schema. Each connector embeds a copy of the schema of the version it implements; nothing depends on this repository at runtime. Every log event carries `tenavu.contract.version`.

## Checking the repository

```bash
uv run --with jsonschema --with pyyaml python scripts/check.py
```

CI runs it on every pull request. It validates the schemas, the examples in `docs/contract.md`, the packs in `packs/` and the conformance vectors. To check one event, validate it against `schemas/log-event.schema.json` with any JSON Schema 2020-12 validator.

## Licence

Apache-2.0, see [`LICENSE`](LICENSE).
