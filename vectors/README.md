# Conformance vectors

Language-neutral JSON cases that every tenavu connector runs in its own tests. A connector loads the files of the contract version it implements (copied into its repository with the schemas, like [`schemas/`](../schemas)), feeds each case's `input` to its implementation and checks that the output equals `expected`. A connector that fails a vector does not implement the contract. The shape of a file is [`vectors.schema.json`](vectors.schema.json).

| File | What it checks |
|---|---|
| [`masking/floor.json`](masking/floor.json) | The floor: secret names, JWT, Bearer, Basic, PEM, PAN with Luhn, `cvv`, overlapping matches that merge; `allow` never exempts it |
| [`masking/default.json`](masking/default.json) | Default mode: neutral detectors, fields by name and by path, actions, hash with and without a key, `allow`, payload, `masked_fields` |
| [`masking/strict.json`](masking/strict.json) | Strict mode, the floor first, the environment overriding the mode |
| [`masking/layers.json`](masking/layers.json) | Company policy by `extends` (chains too), the application overriding it, `allow` and detector switches across layers, a company pack's names |
| [`masking/uk-pack.json`](masking/uk-pack.json) | The `uk` pack: NINO, NHS number with its checksum, name synonyms |
| [`masking/attributes.json`](masking/attributes.json) | Top-level attributes: only the exact envelope keys pass whole, floor names as the last segment of a dotted key, other `service.` or `severity_` keys through the detectors |
| [`packs/company.json`](packs/company.json) | Loading a company pack: field names only, no `detectors`, a name with a hyphen |
| [`errors/default-table.json`](errors/default-table.json) | The default error table for the application's own errors and for errors from a called system |
| [`errors/override-and-passup.json`](errors/override-and-passup.json) | Application rows and lookup order, the default type base, the trusted pass-up of a lower problem |
| [`trace-points/fields.json`](trace-points/fields.json) | Fields a connector derives: the outcome on `server.end` and `consumer.end`, the query redaction, the cut of `exception.message`, the media type, the process stage, the outcome category, the business key as written and as sent on |
| [`trace-points/call-fields.json`](trace-points/call-fields.json) | The fields per connector on `client.start` and `client.end` (HTTP status also on a failed call, SOAP fault code and subcode, DB operation, SQLSTATE, vendor code and affected rows, JMS consume, file size), attributes left by an earlier call never read, what a call never writes, and no `exception.message` on `error` for a `DB` error |

## Reading a case

**Masking.** `input` has `content`, `payload` and/or `attributes` (top-level attributes of the event); the optional `policy`, `policies` (company policies by name, for `extends`), `packs` (the packs a policy turns on), `company_packs` (company packs by name, for `packs`) and `environment` set up the layers. `expected` has the masked `content`, `payload` and/or `attributes` and the `masked_fields` paths; the order of the paths is not significant, and a key is recorded as written in the input. `[REDACTED]` is literally that text. `hash` is `hmac:` plus the lowercase hex of the first 16 bytes of HMAC-SHA256, the key and the value taken as UTF-8.

These vectors test masking only. Whether `tenavu.payload` appears at all (the severity and `tenavu.payload.enabled`), truncation and where the event is written are the connector's own tests, against `schemas/log-event.schema.json`. Outside `content` and `payload`, only top-level attributes have vectors: which keys pass whole, floor names in keys and detectors on values. `body`, `exception.message`, `user.id`, the elements of an array attribute (a masked number redacting the whole array included) and floor detectors on attribute keys have none yet.

**Trace points.** `rule` names the rule; `input` and `expected` carry only its fields. `outcome`: `trace_point`, the `status` the flow answers with when it is usable, whether it ended with an `error`, and the `application_outcome` when the application gave one. `query`: `url.query` as received and as written, and whether `url.query` is recorded in `tenavu.masked_fields`; the vectors test the floor-name rule only, before the data policy's detectors. `message`: the error description after masking, and `exception.message`. `media_type`: what the runtime holds as text, and the field, or `null` when it is left out. `process_stage`: the value the application passes, after the data policy, and the field, or `null` when it is left out. `outcome_category`: the `outcome` written, the usable `status`, whether it ended with an `error` and the `application_category` when given, and the field, or `null`. `business_key`: the value as the application gives it or the caller sent it, and the field before the data policy, or `null`. `business_key_sent`: the same input, and the value the outbound header or property carries, or `null`. Which of the application's value and a received one wins, and adopting, are each connector's own tests. `call`: what the runtime holds around one call (`call.trace_point`, `producer.send` for a publish, the `connector` and `operation`, whether the attributes after the call are the call's own (`attributes_own`, absent meaning false), and what its `attributes`, `result` and `error` carry, a fault code as `{namespace}local`), and as `fields` exactly the keys of the per-connector table, plus `exception.message` on `error` and `messaging.system.name` on `producer.send`, that the connector writes; a key of that set missing from `fields` is left out. Inputs the contract says are never written (`statement`, `fault_reason`, `fault_detail`, `user_properties`, `path`, a `DB` error's `description`) are there to show they stay out; how a connector learns whether the attributes are the call's own is its own.

**Packs.** `pack` is a company pack found at `tenavu/packs/<name>.yaml`, where `<name>` is its `name`, and listed in `packs`. `expected.loads` false means the deployment stops.

**Errors.** `scenario` is documentation only: an implementation decides from the input alone, and a `response_status` makes it an error from a called system. Rows match on `response_status` when there is one, otherwise on `error_type`; a case with no `error_type` is decided by the status alone. `expected.status` and `expected.slug` are always checked, where `slug` is the slug of the table row that decided the status; `type`, `retry_after` and `body_from_below` only when present. When `body_from_below` is true the `type` comes from the lower problem and is not base + slug. `config` sets `type_base` (default `urn:tenavu:problem:`), `trusted_type_bases` and `application_table`.

## The rules live in the contract

Every rule these vectors pin is written in [`docs/contract.md`](../docs/contract.md) or in a pack file under [`packs/`](../packs), in the data policy section (the detector patterns, `last4`, strict mode, `allow`, packs), the log event section (outcome, outcome category, business key, query, the cut of `exception.message`, media type, process stage) and the error section. A vector that disagrees with the contract text is a defect of the vector: open an issue or a pull request.

## Checking the vectors

```bash
uv run --with jsonschema --with pyyaml python scripts/check.py
```

It validates the schemas, the examples in the documentation, every vector file against `vectors.schema.json`, every embedded policy against `schemas/policy.schema.json`, each pack case against `schemas/pack.schema.json` and the hyphen rule, that the detector patterns compile (with Python's engine), that `masked_fields` fits the event schema and that no expected output still holds a floor name or floor pattern, that each trace point case equals what the contract's rules give (reference implementations in the script), and that case ids are unique. It does not run a connector: that is each connector's job.
