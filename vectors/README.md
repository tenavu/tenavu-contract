# Conformance vectors

Language-neutral JSON cases that every tenavu connector runs in its own tests. A connector loads the files of the contract version it implements (copied into its repository with the schemas, like [`schemas/`](../schemas)), feeds each case's `input` to its implementation and checks that the output equals `expected`. A connector that fails a vector does not implement the contract. The shape of a file is [`vectors.schema.json`](vectors.schema.json).

| File | What it checks |
|---|---|
| [`masking/floor.json`](masking/floor.json) | The floor: secret names, JWT, Bearer, PEM, PAN with Luhn, `cvv`; `allow` never exempts it |
| [`masking/default.json`](masking/default.json) | Default mode: neutral detectors, fields by name and by path, actions, hash with and without a key, `allow`, payload, `masked_fields` |
| [`masking/strict.json`](masking/strict.json) | Strict mode, the floor first, the environment overriding the mode |
| [`masking/layers.json`](masking/layers.json) | Company policy by `extends` and the application overriding it |
| [`masking/uk-pack.json`](masking/uk-pack.json) | The `uk` pack: NINO, NHS number with its checksum, name synonyms |
| [`errors/default-table.json`](errors/default-table.json) | The default error table for the application's own errors and for errors from a called system |
| [`errors/override-and-passup.json`](errors/override-and-passup.json) | Application rows and lookup order, the default type base, the trusted pass-up of a lower problem |

## Reading a case

**Masking.** `input` has `content` and/or `payload`; the optional `policy`, `policies` (company policies by name), `packs` and `environment` set up the layers. `expected` has the masked `content` and/or `payload` and the `masked_fields` paths; the order of the paths is not significant. Where the value of a masked field is a string, `[REDACTED]` is literally that text. `hash` is `hmac:` plus the lowercase hex of the first 16 bytes of HMAC-SHA256, the key and the value taken as UTF-8.

**Errors.** `scenario` is `own` (the request that arrived failed) or `called` (a system the application called failed). Rows match on `response_status` when there is one, otherwise on `error_type`; a case with no `error_type` is decided by the status alone. `expected.status` and `expected.slug` are always checked; `type`, `retry_after` and `body_from_below` only when present. `config` sets `type_base` (default `urn:tenavu:problem:`), `trusted_type_bases` and `application_table`.

## Rules the vectors rely on

The contract text leaves these to the vectors; if a connector reads them differently, the vector wins until the contract changes:

- A detector of class `secret` replaces its match with `[REDACTED]`; a field is removed only by a name rule or a `fields` entry.
- A `pci` detector replaces its match with twelve asterisks and the last four digits (`************1111`) for a sixteen-digit PAN: one asterisk per digit but the last four.
- Detectors never look inside a field that `allow` exempts, except the floor's.
- In strict mode the floor applies first: a secret is removed, not redacted.
