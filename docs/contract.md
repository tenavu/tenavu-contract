# tenavu contract 1.0 (draft)

The contract every tenavu connector implements: the log event, the data policy, the error body and the audit event. The JSON Schemas in [`schemas/`](../schemas) are the normative part; this document explains them. **MUST** and **NEVER** bind a connector; everything else is a default that a company or an application may change.

## 1. Log event

One line of JSON per event, with flat dotted keys at the top level, named after the [OpenTelemetry semantic conventions](https://opentelemetry.io/docs/specs/semconv/general/naming/) (lowercase, dots, snake_case). What belongs to the family uses `tenavu.*`; `tenavu.*` and `otel.*` are reserved. Any other dotted key is accepted (a semantic convention attribute, or a company attribute with a reverse-domain prefix), with a string, number, boolean or array-of-those value. Only two values are nested: `tenavu.content` and `tenavu.payload`. The same object goes to log4j2 and to the operation's `target`.

```json
{
  "timestamp": "2026-12-02T10:15:30.123Z",
  "severity_text": "INFO",
  "severity_number": 9,
  "body": "Order received",
  "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
  "span_id": "00f067aa0ba902b7",
  "otel.event.name": "orders.order_received",
  "service.name": "orders-papi",
  "service.version": "1.4.0",
  "deployment.environment.name": "prod",
  "tenavu.contract.version": "1.0",
  "tenavu.correlation_id": "3f6c2a1e-9b7d-4c1a-8e2f-0d5b6a7c8e9f",
  "tenavu.flow.name": "post:\\orders:orders-config",
  "tenavu.trace_point": "START",
  "http.request.method": "POST",
  "http.route": "/orders",
  "tenavu.masked_fields": ["content.customer.email"],
  "tenavu.content": { "orderId": "A-1", "customer": { "email": "[REDACTED]" } }
}
```

| Field | Required | OpenTelemetry | Note |
|---|---|---|---|
| `timestamp` | yes | Timestamp | RFC 3339, UTC, milliseconds |
| `severity_text`, `severity_number` | yes | SeverityText, SeverityNumber | TRACE 1, DEBUG 5, INFO 9, WARN 13, ERROR 17; no FATAL |
| `body` | yes | Body | the message, already masked |
| `trace_id`, `span_id` | inside a trace | TraceId, SpanId | lowercase hex |
| `otel.event.name` | no | EventName | the [`otel.event.name`](https://opentelemetry.io/docs/specs/semconv/registry/attributes/otel/) attribute fills EventName from logging libraries; fixed name, no dynamic values ([events](https://opentelemetry.io/docs/specs/semconv/general/events/)) |
| `service.name`, `deployment.environment.name` | yes | Resource | Stable |
| `service.version` | no | Resource | Stable |
| `tenavu.contract.version` | yes | Attributes | `"1.0"` (major.minor) |
| `tenavu.correlation_id` | yes | Attributes | Mule's `correlationId` |
| `tenavu.flow.name`, `tenavu.trace_point` | no | Attributes | trace points: `START`, `END`, `BEFORE_REQUEST`, `AFTER_REQUEST`, `FLOW`, `EXCEPTION` |
| `tenavu.masked_fields` | when masked | Attributes | paths (starting at `content` or `payload`, or `body`, `exception.message`, `user.id`, or the key of a masked top-level attribute; a key outside letters, digits, `_` and `-` is recorded as its parent path), NEVER values; `[]` stands for any array index; at most 50 |
| `tenavu.truncated` | when cut | Attributes | see size |
| `tenavu.content` | no | Attributes | what the application chose to log, masked |
| `tenavu.payload` | no | Attributes | TRACE or DEBUG only, and only with `tenavu.payload.enabled=true` in the environment |
| `http.*`, `url.path`, `error.type`, `exception.*`, `user.id` | no | Attributes | semantic convention names; `user.id` is still Development there |

**Size.** Anypoint Monitoring cuts a log line at [8 KB](https://docs.mulesoft.com/monitoring/am-faq), date and thread included. An event is at most 7168 bytes by default; above that the connector drops, in this order, `tenavu.payload`, `tenavu.content` and `exception.stacktrace`, and sets `tenavu.truncated: true`. It NEVER cuts an envelope field. Truncating is not masking: masking happens first.

**log4j2.** Two fixed loggers: `tenavu.log` (operational, business and error events) and `tenavu.audit` (audit events), so a company can route audit to another appender without changing code.

**OpenTelemetry in the runtime.** Mule [4.11+](https://docs.mulesoft.com/mule-runtime/4.11/otel-support) exports logs over OTLP: the message becomes the Body and every MDC entry becomes an attribute. Mule 4.9 and 4.10 do not export logs; a collector reads the JSON line and moves the fields as in the table.

## 2. Data policy

**Classes:** `secret`, `pci`, `personal`. Special-category data (health, ethnicity) is marked `personal` with `remove`.

| Action | Result | Classes |
|---|---|---|
| `remove` | the field disappears (its path stays in `tenavu.masked_fields`) | `secret` (always), `pci`, `personal` |
| `redact` | `"[REDACTED]"` | `pci`, `personal` (default) |
| `last4` | `"************1234"` | `pci` (default) |
| `hash` | `"hmac:"` + hex of the first 16 bytes of HMAC-SHA256 with the environment's key | `personal`, opt-in |

`hash` only applies with `tenavu.policy.hash_key` in the environment; without it the connector falls back to `redact` and warns once. A hash is pseudonymisation: under the UK GDPR it is still personal data.

**Floor.** No layer goes below it:

- A field with a floor name is removed. Floor names: `password`, `passwd`, `pwd`, `secret`, `client_secret`, `token`, `access_token`, `refresh_token`, `id_token`, `authorization`, `proxy_authorization`, `cookie`, `set_cookie`, `api_key`, `x_api_key`, `private_key`, `cvv`, `cvc`, `pin`, `track_data`. Floor detectors (patterns below) replace their match.
- A PAN (13 to 19 digits passing Luhn) NEVER appears in full: at most `last4`.
- `tenavu.payload` and `exception.stacktrace` NEVER at INFO or above.
- `error.description` is masked before it becomes `exception.message`.
- `tenavu.masked_fields` NEVER carries values.

**Names** are compared normalised: case, `_`, `-` and `.` are ignored (`client_secret`, `clientSecret` and `Client-Secret` are the same name). A name rule replaces the whole value; a detector replaces only the part that matched, including inside `body`.

**Neutral detectors**, on in `default` mode and switchable by policy: `email`, `iban`, `phone_e164` and `ip_address` (UK GDPR treats an IP as personal data); all class `personal`.

**Detector patterns.** The core has exactly these detectors (Java regular expressions, matched anywhere in a string value). A match is replaced, not the whole string: a `secret` detector with `[REDACTED]`; a `pci` detector with the class action, where `last4` (the default and the most a PAN may reveal) writes one `*` for every digit but the last four and drops the separators, and `redact` or `remove` write `[REDACTED]`; a `personal` detector follows the class action, where `remove` writes `[REDACTED]` and `hash` hashes the matched text.

| Detector | Class | Pattern | Check |
|---|---|---|---|
| `jwt` | secret | `\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*` | |
| `bearer` | secret | `(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+` | the match includes the word |
| `basic` | secret | `(?i)\bBasic\s+[A-Za-z0-9+/=]{8,}` | the match includes the word |
| `pem_private_key` | secret | `-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----` | |
| `pan` | pci | `\b[0-9](?:[ -]?[0-9]){12,18}\b` | Luhn on the digits; 13 to 19 digits, one space or hyphen allowed between digits |
| `email` | personal | `[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+` | |
| `iban` | personal | `\b[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}\b` | mod 97 |
| `phone_e164` | personal | `\+[1-9][0-9]{7,14}\b` | the leading `+` is required |
| `ip_address` | personal | IPv4 `\b(?:(?:25[0-5]\|2[0-4][0-9]\|1?[0-9]{1,2})\.){3}(?:25[0-5]\|2[0-4][0-9]\|1?[0-9]{1,2})\b`, or full-form IPv6 `\b(?:[0-9A-Fa-f]{1,4}:){7}[0-9A-Fa-f]{1,4}\b` | compressed IPv6 is not detected in 1.0 |

**`last4` on a field** works on the value's string form: every character but the last four becomes `*`, so a value of four characters or fewer becomes all asterisks.

A key is recorded in `tenavu.masked_fields` as it is written in the input, not normalised.

The [conformance vectors](../vectors) pin all of this.

**Modes:** `default` (names, classes and detectors) and `strict`. In `default`, `allow` exempts a field from name rules and non-floor detectors (neutral and country pack); the floor always applies.

**`allow` entries** are a field name (normalised, at any depth) or a path, as in `fields`. Allowing an object or an array allows its whole subtree, except for the floor.

**Strict mode.** Only what is in `allow` passes. A scalar (string, number, boolean or null) that is not allowed becomes the string `"[REDACTED]"`; an object or an array that is not allowed is walked leaf by leaf, so its structure stays. The floor applies first and inside allowed values: a secret is removed, not redacted, and a PAN in an allowed field is reduced to its last four digits.

**A name rule on an object or an array** replaces the whole value with one `[REDACTED]` (or removes it); it does not walk inside.

**Layers**, in this order; a later layer overrides an earlier one and none goes below the floor:

1. Floor (the connector's code).
2. Country packs listed in `packs`.
3. Company policy, through `extends`, loaded from the classpath at `tenavu/policies/<name>.yaml` (a jar the company publishes).
4. Application policy.
5. Environment properties: `tenavu.policy.mode`, `tenavu.payload.enabled` (default `false`) and `tenavu.policy.hash_key` (a secure property).

```yaml
tenavu_policy: 1
extends: [acme-baseline]
packs: [uk]
mode: default
classes:
  personal: { action: redact }
fields:
  - { name: dateOfBirth, class: personal }
  - { path: content.customer.email, class: personal, action: hash }
allow: [orderId, status, amount]
```

**Country packs** are declarative YAML, no code: field-name synonyms per class and detectors (a Java regular expression plus, when needed, a generic core checksum: `luhn`, `mod97` or `mod11` with weights). The core has nothing country-specific. The first pack, `uk`, ships with the logger; a company pack lives at `tenavu/packs/<name>.yaml`.

```yaml
tenavu_pack: 1
name: uk
description: United Kingdom identifiers
names:
  personal: [nino, nationalInsuranceNumber, niNumber, nhsNumber, postcode, sortCode, accountNumber, drivingLicenceNumber, passportNumber]
detectors:
  - id: uk_nino
    class: personal
    regex: '\b(?!BG|GB|NK|KN|TN|NT|ZZ)[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z] ?\d{2} ?\d{2} ?\d{2} ?[A-D]\b'
  - id: uk_nhs_number
    class: personal
    regex: '\b\d{3}[ -]?\d{3}[ -]?\d{4}\b'
    checksum: { algorithm: mod11, weights: [10, 9, 8, 7, 6, 5, 4, 3, 2] }
```

Sort code, account number, postcode, driving licence and passport are matched by name only: as values they give too many false positives (a sort code looks like a date).

## 3. Error body

[RFC 9457](https://www.rfc-editor.org/rfc/rfc9457), `application/problem+json`.

```json
{
  "type": "https://api.acme.com/problems/upstream-timeout",
  "title": "Upstream timeout",
  "status": 504,
  "detail": "A system this API depends on did not answer in time.",
  "correlationId": "3f6c2a1e-9b7d-4c1a-8e2f-0d5b6a7c8e9f"
}
```

- **`type`** = base + slug. The base comes from `tenavu.errors.type_base`; without it, `urn:tenavu:problem:` (RFC 9457 accepts a non-resolvable URI, section 3.1.1). A company chooses the base before its first deployment: changing it later changes the API's contract. The [IANA registry](https://www.rfc-editor.org/rfc/rfc9457#section-4.2) does not accept vendor-specific types.
- **`title`** is fixed per `type` (section 3.1.3), in English.
- **`correlationId`** always; **`errors[]`** (`detail` plus `pointer`, `parameter` or `header`) on validation 400s.
- **Floor:** NEVER `error.description`, `error.detailedDescription`, a stack trace or the body of a called system, except a trusted-base problem passed up unchanged (below) ([section 5](https://www.rfc-editor.org/rfc/rfc9457#section-5)); status always 4xx or 5xx, and NEVER 408.

**Slugs.** 400 `invalid-request`, 500 `internal`, 502 `upstream-error`, 503 `upstream-unavailable`, 504 `upstream-timeout`; any other status uses its RFC 9110 phrase in lowercase with hyphens (`not-found`, `conflict`, `unprocessable-content`).

**An error of the application itself** (the request that arrived):

| Mule error | Status | slug |
|---|---|---|
| `APIKIT:BAD_REQUEST`, `MULE:VALIDATION` | 400 | `invalid-request` |
| `MULE:SERVER_SECURITY` | 401 | `unauthorized` |
| `MULE:NOT_PERMITTED` | 403 | `forbidden` |
| `APIKIT:NOT_FOUND`, `APIKIT:METHOD_NOT_ALLOWED`, `APIKIT:NOT_ACCEPTABLE`, `APIKIT:UNSUPPORTED_MEDIA_TYPE`, `APIKIT:NOT_IMPLEMENTED` | 404, 405, 406, 415, 501 | the status phrase |
| `MULE:EXPRESSION`, `MULE:TRANSFORMATION`, `ANY` | 500 | `internal` |

**An error from a called system** (experience → process → system → external):

| What came from below | The application returns | Why |
|---|---|---|
| 4xx other than 401, 403, 407, 408 and 429 (`HTTP:BAD_REQUEST`, `HTTP:NOT_FOUND`, 409, 422…) | the same status; a 408 from below becomes 504 `upstream-timeout` (NEVER 408) | in an API-led chain a 4xx from below is almost always the client's intent |
| 401, 403, 407 (`HTTP:UNAUTHORIZED`, `HTTP:FORBIDDEN`) | 500 `internal` | the application's own credential failed; passed up, the client would renew its own token in a loop |
| 429 (`HTTP:TOO_MANY_REQUESTS`) | 503 `upstream-unavailable`, with `Retry-After` when present | |
| 500, 501, 502 (`HTTP:INTERNAL_SERVER_ERROR`, `HTTP:BAD_GATEWAY`) | 502 `upstream-error` | a 500 from the application becomes its own bug; a 502, a failure below it |
| 503, 504 (`HTTP:SERVICE_UNAVAILABLE`, `HTTP:GATEWAY_TIMEOUT`) | 503, 504 | passed through |
| no response: `*:TIMEOUT` | **504** `upstream-timeout` | [RFC 9110 15.6.5](https://www.rfc-editor.org/rfc/rfc9110.html#status.504); NEVER 408, which is a slow client ([15.5.9](https://www.rfc-editor.org/rfc/rfc9110.html#status.408)) |
| no response: `*:CONNECTIVITY`, `*:RETRY_EXHAUSTED` | **503** `upstream-unavailable` | |

Rows match on the status of the response when there is one (`error.errorMessage.attributes.statusCode`), otherwise on the Mule error type. An error whose status or type matches no row (a 505, a 3xx raised by a response validator, `HTTP:PARSING`, `HTTP:SECURITY`) falls to `ANY`.

Passing the status up is not passing the body up: the body is always the application's own Problem Details. The one exception is a problem from a trusted base: when the response is `problem+json` whose `type` starts with one of the bases in `tenavu.errors.trusted_type_bases` (a comma-separated property, empty by default, each base ending in `/` or `:` so that `https://api.acme.com/` cannot match `https://api.acme.com.evil.net/`; so nothing passes up unless the company lists its own bases), and the status the application returns is the same status the response carried, its `type`, `title`, `detail` and `errors` pass up whole. When the status changes (a 401 from below becomes 500), the table's slug and title apply and nothing of the lower body passes up.

**Lookup order:** application table (exact type, then `*:IDENTIFIER`), default table (exact type, then `*:IDENTIFIER`), `ANY`. An application may change status, slug, `title` and `detail` of any row and add rows for its own types (`ORDERS:NOT_FOUND` → 404); the floor does not change.

**In the log:** the error connector logs an event with `tenavu.trace_point: EXCEPTION`, ERROR for 5xx and WARN for 4xx, `error.type` (the Mule type), `http.response.status_code`, `tenavu.problem.type` and a masked `exception.message`; `exception.stacktrace` only at DEBUG or TRACE.

## 4. Audit event

Only what the logger needs so it does not block `tenavu-audit` later; the rest belongs to that connector.

```json
{
  "timestamp": "2026-12-02T10:15:31.004Z",
  "severity_text": "INFO",
  "severity_number": 9,
  "body": "order updated",
  "otel.event.name": "tenavu.audit",
  "service.name": "orders-papi",
  "deployment.environment.name": "prod",
  "tenavu.contract.version": "1.0",
  "tenavu.correlation_id": "3f6c2a1e-9b7d-4c1a-8e2f-0d5b6a7c8e9f",
  "tenavu.audit.client.id": "8f2c41d07a9e4b6c",
  "tenavu.audit.action": "update",
  "tenavu.audit.resource.type": "order",
  "tenavu.audit.resource.id": "A-1",
  "tenavu.outcome": "success"
}
```

- Required: `tenavu.audit.client.id`, `tenavu.audit.action`, `tenavu.audit.resource.type` and `tenavu.outcome`; optional: `tenavu.audit.resource.id` and `user.id`. When no client is identified (for example a `denied` before authentication), `tenavu.audit.client.id` is the reserved value `anonymous`.
- Actor: the client application (`tenavu.audit.client.id`); `user.id` only when the token carries an end user. The `client_secret` NEVER appears (floor).
- `user.id` is class `personal`; the audit policy may release it explicitly.
- `tenavu.outcome`: `success`, `failure` or `denied`. Goes through the `tenavu.audit` logger.
- Business events from `audit-logging-lib`: `processStage` → `tenavu.process.stage`, `eventType` → `otel.event.name` with the application's domain (`orders.request_completed`), `outcome` → `tenavu.outcome` in lowercase.

## 5. Versioning

- **SemVer of the contract**, independent of the connectors. Major: a field removed or renamed, a meaning changed, a default loosened. Minor: an optional field, a slug, a detector or a pack added. Patch: text only. A consumer validates an event with the schema of the version in its `tenavu.contract.version`: an older schema rejects a `tenavu.*` or `otel.*` field added in a later minor. Policy and pack files carry only a format number (`tenavu_policy`, `tenavu_pack`), which changes only in a major, so validate them with the schema of the contract version the connector implements.
- Every event carries `tenavu.contract.version` (major.minor). Each connector embeds a copy of the schema of the version it implements and tests its own events against it; there is no runtime dependency.
- Schemas are published at a stable URL per tag of this repository.
