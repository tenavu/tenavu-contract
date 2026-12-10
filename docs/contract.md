# tenavu contract 1.0 (draft)

The contract every tenavu connector implements: the log event, the data policy, the error body and the audit event. The JSON Schemas in [`schemas/`](../schemas) are the normative part; this document explains them. **MUST** and **NEVER** bind a connector, and so do the procedures of the data policy section (the detector table, the `pan` procedure, the order of detectors and rules, strict mode, how layers combine) and the lookup order of the error table: the conformance vectors test them. Everything else is a default that a company or an application may change.

## 1. Log event

One event per log record, with flat dotted keys at the top level, named after the [OpenTelemetry semantic conventions](https://opentelemetry.io/docs/specs/semconv/general/naming/) (lowercase, dots, snake_case). What belongs to the family uses `tenavu.*`; `tenavu.*` and `otel.*` are reserved. Any other dotted key is accepted (a semantic convention attribute, or a company attribute with a reverse-domain prefix), with a string, number, boolean or array-of-those value. Only four values are nested: `tenavu.content`, `tenavu.payload`, `tenavu.summary` (see summary below) and `tenavu.problem.causes` (section 3). The same object goes to log4j2 as one line of JSON (see one line of JSON below) and to the operation's `target`.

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
  "tenavu.api.layer": "experience",
  "tenavu.business.key": "A-1",
  "tenavu.trace_point": "server.start",
  "http.request.method": "POST",
  "http.route": "/orders",
  "tenavu.client.id": "8f2c41d07a9e4b6c",
  "http.request.body.size": 412,
  "tenavu.media_type": "application/json",
  "tenavu.masked_fields": ["content.customer.email"],
  "tenavu.content": { "orderId": "A-1", "customer": { "email": "[REDACTED]" } }
}
```

| Field | Required | OpenTelemetry | Note |
|---|---|---|---|
| `timestamp` | yes | Timestamp | RFC 3339, UTC, milliseconds |
| `severity_text`, `severity_number` | yes | SeverityText, SeverityNumber | TRACE 1, DEBUG 5, INFO 9, WARN 13, ERROR 17; no FATAL |
| `body` | yes | Body | the message, already masked |
| `trace_id`, `span_id` | inside a trace, when readable | TraceId, SpanId | lowercase hex, both or neither; written only when the runtime gives the connector a supported way to read them, NEVER made up. From a W3C `traceparent` of version `00`, whatever its sampled flag; a value that is not one, or with an id of all zeros, gives neither. `span_id` is the span the runtime gives for the element that writes the event |
| `otel.event.name` | no | EventName | the [`otel.event.name`](https://opentelemetry.io/docs/specs/semconv/registry/attributes/otel/) attribute fills EventName from logging libraries; fixed name, no dynamic values ([events](https://opentelemetry.io/docs/specs/semconv/general/events/)) |
| `service.name`, `deployment.environment.name` | yes | Resource | Stable; the application name and `tenavu.environment.name` |
| `service.version` | no | Resource | Stable; `tenavu.service.version` |
| `tenavu.contract.version` | yes | Attributes | `"1.0"` (major.minor) |
| `tenavu.correlation_id` | yes | Attributes | Mule's `correlationId` |
| `tenavu.flow.name` | no | Attributes | the flow that wrote the event; for an event of a component of an error handler declared outside any flow, the flow or sub-flow of the error's failing component, left out when unknown, and NEVER the handler's name |
| `tenavu.api.layer` | no | Attributes | `experience`, `process` or `system`: the API-led layer of the application, from `tenavu.api.layer`; see API layer below |
| `tenavu.business.key` | no | Attributes | the record the execution is about (an order id), given by the application or received from the caller; see business key below |
| `tenavu.trace_point` | no | Attributes | `server.start`, `server.end`, `consumer.start`, `consumer.end`, `client.start`, `client.end`, `producer.send`, `internal`, `error`; see trace points below |
| `tenavu.duration_ms` | no | Attributes | elapsed time of a call or of a flow on a monotonic clock, truncated to whole milliseconds; see durations below |
| `tenavu.client.id`, `tenavu.trigger`, `tenavu.connector`, `tenavu.media_type`, `tenavu.component.path` | no | Attributes | filled by the connector at a trace point; see trace points below |
| `tenavu.process.stage` | no | Attributes | the business process stage, given by the application; lowercase snake_case, see process stage below |
| `tenavu.outcome` | no | Attributes | lowercase snake_case; see outcome below |
| `tenavu.outcome_category` | no | Attributes | `business` or `technical`, on `server.end` and `consumer.end` that did not succeed; see outcome category below |
| `tenavu.summary` | no | Attributes | on `server.end` and `consumer.end`: the stages, calls and error of the execution; see summary below |
| `tenavu.debug_session` | no | Attributes | `true` on the extra line of a debug session, never `false`; see debug session below. A query that counts events or durations leaves these lines out |
| `tenavu.problem.type`, `tenavu.problem.code`, `tenavu.problem.origin`, `tenavu.problem.causes`, `tenavu.problem.causes_omitted`, `tenavu.upstream.body` | no | Attributes | on `error`: what the error body says and what the called system answered; see section 3, "In the log" |
| `tenavu.masked_fields` | when masked | Attributes | paths (starting at `content` or `payload`, or `body`, `exception.message`, `user.id`, or the key of a masked top-level attribute; a key outside letters, digits, `_` and `-` is recorded as its parent path), NEVER values; `[]` stands for any array index; at most 50 |
| `tenavu.truncated` | when cut | Attributes | see size |
| `tenavu.content` | no | Attributes | what the application chose to log, masked |
| `tenavu.payload` | no | Attributes | TRACE or DEBUG only, and only with `tenavu.payload.enabled=true` in the environment |
| `tenavu.db.affected_rows`, `tenavu.db.vendor_code`, `tenavu.soap.fault.subcode`, `tenavu.messaging.redelivered`, `tenavu.messaging.delivery_count` | no | Attributes | filled by the connector on `client.end` (`tenavu.db.vendor_code` also on `error`), where OpenTelemetry has no name; see fields per connector below |
| `http.*`, `url.path`, `url.query`, `server.service.name`, `messaging.*`, `rpc.system.name`, `rpc.status_code`, `db.operation.name`, `db.response.status_code`, `file.size`, `code.file.path`, `code.line.number`, `error.type`, `exception.*`, `user.id` | no | Attributes | semantic convention names; `user.id`, `server.service.name`, `messaging.*`, `file.size` and the body sizes are still Development there |

**Application identity.** `service.name` is the Mule application name (the property `app.name`). The other two come from environment properties. `deployment.environment.name` is `tenavu.environment.name`: a connector MUST stop the deployment, naming the property, when it is absent or empty, and NEVER writes a placeholder. `service.version` is `tenavu.service.version`: it is left out when that property is absent or empty, and NEVER written empty.

**API layer.** `tenavu.api.layer` is the property of the same name: `experience`, `process` or `system`, the layers of MuleSoft's API-led connectivity. A connector writes it on every event when the property is set, leaves it out when the property is absent or empty, and MUST stop the deployment, naming the property, for any other value. The value is compared exactly, case and spaces included. An application that is not an API-led API sets nothing.

**Business key.** `tenavu.business.key` names the record an execution is about, so that one value finds it in every application it crosses. The application gives it at `server.start` or `consumer.start`, by the connector's own parameter for it, never as an attribute. The key is taken when the connector handles that point, whether or not the event is written at the configured level; an application that logs no such point has no key. When the application gives none, or one the value rule leaves out, the connector adopts the one received (see adopting): on `server.start` the request header `x-tenavu-business-key`, its name compared without regard to case, and on `consumer.start` the message's property `tenavu_business_key`, where the broker has message properties and the connector can read them (VM has none). That property is the one user property of a message a connector reads. A header that arrives more than once is not adopted, and neither is a received value that holds a comma: an intermediary may fold a repeated header into one line `A, B` (RFC 9110), and the same holds for the message property. The value the application gives is not affected: it may hold a comma.

- **Value.** A string, a boolean or a number with a whole value, taken as a string (`true`, `false`, the number's plain decimal digits: `1042.0` is `1042`), with U+0009, U+000A, U+000C, U+000D and U+0020 removed from both ends. A value that is then empty or longer than 128 Unicode code points, a number with a fraction, an object or an array is left out: it is never cut, because a cut key matches the wrong records or none.
- **Data.** The floor and the detectors in effect run on it (values outside `content` and `payload`, section 2); no field rule of a policy reaches it. When they would change it, it is left out whole and `tenavu.business.key` is recorded in `tenavu.masked_fields`: a masked key would join records that are not the same. Use an identifier of a record, NEVER personal data or a card number; a number of 13 to 19 digits can pass for a card number, so give such an identifier a prefix with a letter.
- **Carried.** From that point, every later event of the same execution carries it, private flows, sub-flows, routes and `async` blocks included. An execution is one Mule event received by one flow source, with the events derived from it inside the application; a connector NEVER holds a key by `tenavu.correlation_id`, which two executions can share. Another execution (the caller across HTTP, a flow that published to VM) does not carry it. A connector holds it in bounded memory and leaves it out when it no longer holds it; an event written before the key was taken does not carry it. A connector need not give it to a flow that called, by reference, the flow where it was taken, so an application logs its start in the flow of the source: that flow, its error handlers and every flow it calls then have the key. An attribute of the application's own named `tenavu.business.key` is left out, at every point.
- **Adopting.** A received key is the caller's word. A connector adopts by default, except when `tenavu.api.layer` is `experience`, where the callers are outside the company; the property `tenavu.business_key.adopt`, `true` or `false`, overrides either default, and any other value stops the deployment. A received value follows the same rules as one the application gives, and the application's own value wins. A connector adopts only when the execution holds no key yet.
- **Sending it on.** A connector does not change an outbound call. It gives the application an expression that takes the value and returns a map with the one entry `x-tenavu-business-key`, and one that returns a map with the one entry `tenavu_business_key`, for the application to put among the headers or properties of the call it chooses; the entry holds the value after the value rule, as a string, and both return an empty map when there is nothing to send. The value the application passes is the key the connector holds, which the connector gives back in the event of the start point (its field `tenavu.business.key`), NEVER a received header or property the application reads itself: that would send on a value the connector did not adopt. A value is sent only when it follows the value rule, holds no comma (a receiver does not adopt one), holds only printable ASCII (U+0020 to U+007E, so that it cannot add a header line) and matches neither a floor detector nor a neutral detector, whatever the application's policy. A company's or a shipped pack's detectors do not decide what is sent: do not use as a key a value only a pack protects.

**Trace points.** `tenavu.trace_point` says where in the flow an event was written, as `<kind>.<phase>`. The kinds follow OpenTelemetry's [SpanKind](https://opentelemetry.io/docs/specs/otel/trace/api/#spankind): `server` (a flow started by an inbound request), `consumer` (a flow started by anything else: a message, a schedule, a file, an e-mail), `client` (an outbound call), `producer` (a message sent), `internal` (a step). Each point carries its own context, so the application writes only the message:

| Trace point | Written | At INFO the connector adds, when the runtime already holds it |
|---|---|---|
| `server.start` | when a flow started by an inbound request begins | `http.request.method`, `http.route`, `tenavu.client.id`, `http.request.body.size`, `tenavu.media_type` |
| `server.end` | when that flow answers, also after an error | `http.response.status_code`, `tenavu.duration_ms`, `tenavu.outcome`, `tenavu.outcome_category` (when the outcome is not `success`), `http.response.body.size`, `tenavu.media_type`, `tenavu.summary` |
| `consumer.start` | when a flow started by anything else begins | `tenavu.trigger`; for a message, `messaging.system.name`, `messaging.destination.name` and `messaging.message.body.size`; `tenavu.media_type` |
| `consumer.end` | when that flow ends, also after an error | `tenavu.duration_ms`, `tenavu.outcome`, `tenavu.outcome_category` (when the outcome is not `success`), `tenavu.summary` |
| `client.start` | before an outbound call | `tenavu.connector`, `server.service.name`, the call's location, `tenavu.media_type`, for HTTP `http.request.body.size` of what is sent, and the fields per connector known before the call |
| `client.end` | after that call, also when it fails | `tenavu.connector`, `server.service.name`, the call's location, `tenavu.duration_ms`, `error.type` when it failed; for HTTP, `http.response.body.size` of the response, when the connector holds it; the fields per connector |
| `producer.send` | after a message is sent, also when sending fails | `tenavu.connector`, `server.service.name`, the call's location, `messaging.system.name`, `tenavu.duration_ms`, `error.type` when it failed |
| `internal` | at a step the application chooses | nothing |
| `error` | when an error is handled or leaves the flow | `error.type`, `exception.message` (not for an error that repeats data, see the fields below), the failing processor's location; from the problem of the error connector, when the connector is given one, the fields of section 3, "In the log"; for a database error (one with an `SQLException` among its causes, the errors a retry gave up on or its child errors, whatever its type), `db.response.status_code` and `tenavu.db.vendor_code` as for a `db` call, from the first such `SQLException`, looked for in that order, the child errors in route order |

- **Light.** At INFO a connector NEVER reads the message payload: a size or a media type comes from what the runtime already holds (a known byte length, a `Content-Length`), and a field the runtime does not hold is left out, NEVER guessed. A media type with a wildcard (`*/*`, `text/*`) is not known and is left out. A count an operation returns in its result object, not in a stream (the rows an insert, update or delete changed), is not the payload's content: reading it reads nothing the next processor needs.
- **DEBUG.** An event written at DEBUG or TRACE also carries, from the same point: on `server.start`, the request headers named in the property `tenavu.log.headers` as `http.request.header.<name>`, and `url.query`; on the `client.end` of an `http` call, the response headers so named as `http.response.header.<name>` (the `client.end` of another connector, a `wsc` call included, adds none); on `error`, `exception.stacktrace` (not for an error that repeats data, see the fields below: its trace repeats its messages); on `server.*`, `consumer.*` and `client.*`, the masked message payload as `tenavu.payload` when `tenavu.payload.enabled=true`, read only when the content is repeatable or already in memory, at most 1 MiB, and NEVER consuming a stream the next processor needs. The extra line of a debug session (below) has its own rule, deliberate and failing closed: on `client.start` and `client.end` it carries `tenavu.payload` only when `tenavu.connector` is present and is not `db`, because the payload there may hold bound values or rows (a call whose connector is unknown, a scope around a `flow-ref`, an `http` call followed by a `db` call: no payload); and the extra line of a failed `client.end` (an `error.type` present) carries none for any connector, because the payload after a failed call may be the error's message, a SOAP fault's detail for one. The response headers of a failed `http` call are still allowed. The original event is governed by the existing rules, and the list of what a call's fields NEVER carry is unchanged. A connector NEVER reads or builds any of these for an event written at INFO or above (for `tenavu.payload` and `exception.stacktrace` that is the floor, section 2). `tenavu.log.headers` is a comma-separated list compared without regard to case, default `content-type,accept,user-agent,x-correlation-id`; a name holds only letters, digits, `-` and `_`, and a list with another character stops the deployment, naming the property. A header value is an array of strings and the name is written in lowercase.
- **Query.** In `url.query` a connector MUST replace the value of every parameter whose name is a floor name (section 2, compared normalised after percent-decoding; a malformed escape is left as written) with `REDACTED`, keep the name as written and every other character in place, and record `url.query` in `tenavu.masked_fields`. A parameter is a piece between `&`; its name is what comes before its first `=`, and a piece with no `=` has no value and is kept. The result then goes through the data policy like any top-level attribute.
- **The fields.** `tenavu.client.id` is the value of the request header `client_id` (the header API Manager's client ID enforcement reads), left out when absent; the `client_secret` NEVER appears (floor). `tenavu.trigger` is `messaging`, `timer`, `email`, `file` or `other`. `tenavu.connector` is the XML prefix of the connector that makes the call (`http`, `wsc`, `jms`, `anypoint-mq`, `vm`, `file`, `sftp`, `db`), found without making the call. `server.service.name` is the logical name of what is called, given by the application (OpenTelemetry's replacement for the deprecated `peer.service`). `messaging.system.name` is the connector's XML prefix (`vm`, `jms`, `anypoint-mq`), which is not always one of OpenTelemetry's well-known values. `tenavu.media_type` is the runtime's media type up to its first `;`, trimmed and in lowercase, kept only when it is then `type/subtype` of token characters with no wildcard. A location is `code.file.path` and `code.line.number` (OpenTelemetry's Stable code attributes; here the Mule configuration file and the line of the processor in it) and `tenavu.component.path`, the processor's path in the flow (`payments-flow/processors/3`), each left out when the runtime does not name it; a connector finds it in the configuration at deployment, NEVER by reading the event. On `error` it is the processor that failed; on `client.*` and `producer.send` the operation that makes the call. With `service.version` it points at the code that wrote the line, and with `service.name` and `error.type` it groups errors. On `error`, `exception.message` is the error's description masked, and it is left out when the error repeats data: the error type's namespace is `DB`, or the type is `WSC:SOAP_FAULT`, or any of its child errors, at any depth, is one of these (a composite error, `MULE:COMPOSITE_ROUTING` of a scatter-gather or of a parallel `foreach`, repeats the message of each route in its own description), or one of its suppressed errors is one of these (`MULE:RETRY_EXHAUSTED` after `until-successful`), or a `java.sql.SQLException` or an exception of the Database connector is among its causes or their suppressed exceptions (an `error-mapping` changes the type and keeps the cause). A connector that cannot finish this check leaves the message out. A database's message cannot be separated safely from the statement and the values (measured on H2, PostgreSQL and MySQL, 2026-12-07), so it is left out whole, never edited; `db.response.status_code` and `tenavu.db.vendor_code` of the call say what is safe. No property writes it. A database's message repeats the values of the row and of the bound parameters, a syntax error the whole statement, and a fault's description is its reason, the text the service wrote. `exception.message`, whoever fills it, MUST be cut to its first 500 Unicode code points followed by `...` (503 in all) when it is longer than 500.
- **Whose fields.** The fields of a trace point are the connector's: an attribute the application passes with the same key is left out of that event. An application may still give `tenavu.outcome` and `tenavu.outcome_category` on `server.end` and `consumer.end`, and the connector then keeps them. A connector that fills `client.*` and `producer.send` only around a call it wraps (a scope) may leave those trace points out of its other operations, with a warning.

**Fields per connector.** By `tenavu.connector` and the operation, a connector adds to `client.end` the fields below that the call's own result or error holds, and to `client.start` those marked as known before the call; a field the call does not give is left out, NEVER guessed or taken from another call. A publish writes `producer.send`, which keeps its own row (`messaging.system.name`) and carries none of these. A field read from the message's attributes after the call is taken only when those attributes are the call's own: an operation that declares no output attributes may leave the previous call's attributes in place (`file:write`, `sftp:write` and `jms:publish` do), and they are NEVER read as this call's; how a connector tells them apart is its own. A field read from the error comes from the first cause of its kind in the error's cause chain. A status is written only when it is usable (a whole number from 100 to 599).

| Connector, operation | On success | On failure |
|---|---|---|
| `http`, any | `http.response.status_code` | `http.response.status_code` of the response that failed, when one arrived |
| `wsc`, any | `rpc.system.name` `soap` (known before the call); `http.response.status_code` of the transport | `rpc.system.name` `soap`; `rpc.status_code`, the fault code; `tenavu.soap.fault.subcode`, the fault's first subcode (SOAP 1.2 only) |
| `db`, any | `db.operation.name` (known before the call) | `db.operation.name`; `db.response.status_code`, the SQLSTATE of the first `SQLException`; `tenavu.db.vendor_code`, that exception's vendor error code |
| `db`, `insert`, `update`, `delete` | also `tenavu.db.affected_rows`, the count of rows the statement changed | as `db`, any |
| `jms`, `consume` | `messaging.system.name` `jms` (known before the call); `messaging.destination.name`, `messaging.message.id`, `tenavu.messaging.redelivered`, and `tenavu.messaging.delivery_count` when the broker sets it | `messaging.system.name` `jms` |
| `file`, `sftp`, `read` | `file.size`, in bytes, from the file's attributes | nothing more |

- `db.operation.name` is the operation's XML element local name, without the namespace prefix, as the application wrote it (`select`, `insert`, `bulk-insert`, `stored-procedure`), with no change of case, as OpenTelemetry recommends; a bulk operation keeps its element name instead of OpenTelemetry's `BATCH <operation>`, because the connector does not parse the statement. The database system (`db.system.name`) is not written: nothing in the result or the error names it.
- `db.response.status_code` is the SQLSTATE, the same for every database, and the vendor's own code goes in `tenavu.db.vendor_code` (an integer; left out when it is `0`, JDBC's value for none). OpenTelemetry leaves the meaning of `db.response.status_code` to each database system, and its pages for MySQL, SQL Server and Oracle put the vendor's number there; the contract keeps the SQLSTATE there because the connector cannot name the system. An error with no `SQLException` in its chain (Mule's `DB:BAD_SQL_SYNTAX`) gives neither.
- `tenavu.db.affected_rows` is NEVER a count of the rows a `select` returns: counting them would read the payload.
- `rpc.status_code` is the local part of the fault code's qualified name (`Server` or `Client` in SOAP 1.1, `Sender` or `Receiver` in SOAP 1.2), and `tenavu.soap.fault.subcode` the local part of the first subcode's. `soap` is not one of OpenTelemetry's well-known values of `rpc.system.name`, which allows others. `rpc.method` is not written: nothing in the result or the error names the operation of the service.
- `tenavu.messaging.redelivered` is the broker's redelivered flag (`JMSRedelivered`) and `tenavu.messaging.delivery_count` the delivery count (`JMSXDeliveryCount`, from 1), which a broker may not set. The destination of a `consume` is read from the message received, not from the operation's parameters, so it is not known before the call. A message sent (`producer.send`) carries none of them, nor its destination or id: the send gives them back to no one.

**What a call's fields NEVER carry.** At any severity a connector NEVER reads into an event, from a call it wraps, the text of a statement (`db.query.text`) or its bound values, the message of a database exception, the reason or the detail of a SOAP fault, or the user properties of a JMS message (the business key's property at `consumer.start` excepted, above); and at INFO or above NEVER writes a file's path, name or directory as `file.path`, `file.name` or `file.directory`. On `error` the same data is kept out by leaving out `exception.message`, `exception.stacktrace` and `tenavu.upstream.body` for an error that repeats data (section 1, the fields and DEBUG): a stack trace prints the message of each exception and cause. Each of these carried data in clear when measured on Mule CE 4.9.0 (2026-12-05): row values in an H2 exception, an e-mail address in a JMS property, a customer's name in a file name. The event schema rejects `db.query.text` at any severity and the three `file.*` keys at INFO or above, so a connector also leaves out such an attribute when the application passes it, and it rejects `exception.message` and `exception.stacktrace` on `error` for a `DB` error or a SOAP fault. The schema reads the error's own type only, so the other errors that repeat data are the connector's to leave out.

These rules go by the error's type and the keys named, and do not cover:

- a SOAP fault whose type the application changed (an `error-mapping` from `WSC:SOAP_FAULT`), or one received by an `http:request`: its description, and `tenavu.upstream.body`, may still repeat the fault's reason;
- the message of a database error the application copies into an error of its own, or into a `raise-error` description;
- the description of a `FILE:` or `SFTP:` error, which often names the path, in `exception.message` on `error`;
- the payload of an automatic `consumer.*` or `server.*` extra line of a flow whose message holds rows (a `db:listener` source, a flow that ends after a `select`): it is the message payload as the existing payload rules read it, and the extra line adds no rule for it;
- the payload of a `client.start` extra line, or of a successful non-`db` `client.end` extra line, whose message still holds the rows of an earlier `db` call (a `db:select` then an `http:request`, `file:write` or `vm:publish-consume` whose body is `#[payload]`; a scope's `client.start` has no literal check), and any payload a handler set from an error's description (on a `server.end` or `consumer.end` extra line): the extra line adds no rule for them;
- a statement, a path or a property the application itself puts in `body`, `tenavu.content` or another attribute.

Where one matters, handle the call's error and raise one of the application's own, whose description holds no such data.

**Durations.** `tenavu.duration_ms` is measured on a monotonic clock and truncated to whole milliseconds. On `client.end` and `producer.send` it is the call: from just before it to its end or its error, written also when the call fails. On `server.end` and `consumer.end` it is the flow: from the `server.start` or `consumer.start` of the same Mule event, when the connector still holds that start; otherwise it is left out. The field NEVER appears on another trace point and is NEVER taken from a caller.

**Outcome.** `tenavu.outcome` is lowercase snake_case. The base values are `success`, `failure`, `partial`, `skipped`, `not_found` and `denied`; an application may use values of its own domain. When the application gives none, a connector MUST write it on `server.end` in this order, where a usable status is a whole number from 100 to 599 (the value written as `http.response.status_code`): a status of 404 gives `not_found`, any other status from 400 `failure` and a status below 400 `success`; with no usable status, `failure` when the flow ended with an error and `success` otherwise. The status decides because it is what the caller saw: an error handler that answers 200 is a `success`. On `consumer.end` it is `failure` when the flow ended with an error and `success` otherwise. Audit events use only `success`, `failure` and `denied` (section 4).

**Outcome category.** `tenavu.outcome_category` says who has to act on an execution that did not succeed: `business` (the request or the record was not accepted) or `technical` (the system, the network, the access or the load). A success is always the outcome `success`: an application's own outcome names a way the execution did not succeed. A connector writes the category only on `server.end` and `consumer.end` whose `tenavu.outcome` is not `success`, in this order:

1. When the application gives `business` or `technical`, that value.
2. A `partial` is `technical` when the connector is given the statuses of its failed parts, by a parameter or a variable of its own, and any of them (as the part answered, before the error table) is from 500, or 401, 403, 407, 408 or 429.
3. Any other outcome than `failure` (`not_found`, `denied`, `partial`, `skipped` or one of the application's own) is `business`.
4. A `failure` on `server.end` with a usable status from 400 to 499 other than 401, 403, 407, 408 and 429 is `business`.
5. Any other `failure` is `technical`: a status from 500, one of those five, a status below 400 or no usable status.

Another value given by the application, or a category given on another trace point, is ignored, with a warning that does not repeat it.

**Process stage.** `tenavu.process.stage` is given by the application and written in lowercase snake_case: ASCII lowercase letters and digits in words joined by one `_`, a digit allowed first (`3ds_check`), so that one stage written in ASCII has one value in every application. A connector MUST normalise the value the application passes after the data policy and before the size limit: it folds the letters `A`-`Z` to `a`-`z`, and only those, whatever the locale of the JVM; replaces every run of other characters than `a`-`z` and `0`-`9` (`_` included) with one `_`; and removes a `_` at either end. No Unicode normalisation is applied, so an application should pass ASCII: other input is lossy (`Autorização` and its decomposed form give different values) and a value with no ASCII letter or digit is left out. `CARD_AUTHORISATION`, `Card Authorisation` and `card-authorisation` all become `card_authorisation`; a camelCase value is not split (`cardAuthorisation` becomes `cardauthorisation`). A value the data policy replaced whole with `[REDACTED]` becomes `redacted`; a value it masked in part, or by `last4` or `hash`, is normalised like any other (`Stage for [REDACTED]` becomes `stage_for_redacted`). A value that is not a string when it reaches normalisation, or is empty after it, is left out.

**Summary.** `tenavu.summary` says, on the end of an execution, what it did and where it failed, so that one line is enough to follow it and to find the code. A connector writes it only on `server.end` and `consumer.end`, written by hand or automatic (which end, below), when there is a stage, a call or an error to say (one only counted as left out included); otherwise the field is left out. An attribute of the application's own named `tenavu.summary` is left out, at every point.

```json
{
  "timestamp": "2026-12-02T10:15:31.020Z",
  "severity_text": "ERROR",
  "severity_number": 17,
  "body": "Flow failed",
  "service.name": "orders-papi",
  "deployment.environment.name": "prod",
  "tenavu.contract.version": "1.0",
  "tenavu.correlation_id": "3f6c2a1e-9b7d-4c1a-8e2f-0d5b6a7c8e9f",
  "tenavu.flow.name": "post-orders",
  "tenavu.trace_point": "server.end",
  "tenavu.duration_ms": 890,
  "tenavu.outcome": "failure",
  "tenavu.outcome_category": "technical",
  "tenavu.summary": {
    "stages": ["payment_received", "card_authorisation"],
    "calls": [
      { "tenavu.connector": "http", "server.service.name": "payments-api", "http.response.status_code": 201, "tenavu.duration_ms": 12,
        "tenavu.component.path": "post-orders/processors/1", "code.file.path": "orders.xml", "code.line.number": 31 },
      { "tenavu.connector": "db", "server.service.name": "orders-db", "error.type": "DB:QUERY_EXECUTION", "db.response.status_code": "23505",
        "tenavu.duration_ms": 4, "tenavu.component.path": "post-orders/processors/2", "code.file.path": "orders.xml", "code.line.number": 40 }
    ],
    "error": { "error.type": "DB:QUERY_EXECUTION", "tenavu.component.path": "post-orders/processors/2", "code.file.path": "orders.xml", "code.line.number": 40 }
  }
}
```

| Part | Holds |
|---|---|
| `stages` | strings: the `tenavu.process.stage` of the execution's events, normalised as that field is (see process stage), in the order given |
| `calls` | one entry for each call the connector observes, through its own scope or automatic events, that has, or at an enabled level would have, a `client.end` or a `producer.send`, publishes included, in the order the calls finished. A `client.end` or `producer.send` the application writes with the logger is not one. An entry holds `tenavu.connector`, `server.service.name`, `tenavu.duration_ms`, `error.type`, the call's `tenavu.component.path`, `code.file.path` and `code.line.number`, and `http.response.status_code`, `db.response.status_code` and `rpc.status_code` where the call's own fields have them (see fields per connector) |
| `error` | the error the end is given: on an end written by hand, the one the application gives it by the connector's own parameter for it, whatever kind of handler it is written in; on an automatic end, the one that left the flow. An end with no such error has that of the last `error` event with an error that the application logged with the connector in that execution, at any level, also when a handler that continues handled it. It holds `error.type` and the failing processor's `tenavu.component.path`, `code.file.path` and `code.line.number`. For an error with child errors, also `causes`: the same four fields of each child, nested children included, depth first, a child before its own children |
| `stages_omitted`, `calls_omitted` | how many stages and calls were left out; each only when above zero |
| `causes_omitted`, inside `error` | how many causes were left out; only when above zero |

- **Only these.** A part with nothing, and a field that is not known, is left out, NEVER guessed. The summary NEVER holds a message, a description or a stack trace, of any error. On an automatic end, an error handled by a handler that continues did not leave the flow: with no `error` event logged in that execution, a failed call keeps its `error.type` and the summary has no `error`. An entry of `calls` or of `causes`, `error`, a part and the summary itself each hold at least one field or value, and one left with none is left out, and not counted.
- **Which end.** An execution (see business key, carried) has one summary. An end carries it only when it carries `tenavu.duration_ms`, measured from a start of that execution the connector saw (see durations, and written by hand under automatic events). The first such end, whether or not it is written, carries it and releases it: a later end has none. An end that cannot see a start written in a referenced flow has, as it has no duration, no summary. The extra line of a debug session is not an end that releases the summary: it carries the duration and no summary (see debug session).
- **What is recorded.** What the execution did from its beginning up to that end: its flow, the flows it calls, parallel branches and error handlers. It begins when the connector handles its start. With automatic flow events it begins at the source's flow, whether its automatic start is written, still held or replaced by a hand-written one: stages and calls are recorded from that moment, also those before a hand-written start, from which the duration is still measured. The end's own stage is its `tenavu.process.stage` and is not added to `stages`. A second start before the end keeps what was recorded, and what happens after the end that carries the summary is in none. A stage and a call are recorded also when their own event is below the log level, with the values as given; nothing is masked before the end is built (section 2).
- **Limits.** At most 20 `stages` and 20 `calls`, the first ones, and 5 `causes`; the rest are counted. A failed call is one whose entry has `error.type` as recorded, before masking (one left out for its length is not there). Past 20 calls, a failed one takes the place of the latest successful call kept: that one is dropped and counted, and the failed one goes last, so the order of finishing stays. With no successful call kept, the failed one is counted. A stage equal, as given, to the one before it is counted once. On the values as given, a `tenavu.component.path` or `code.file.path` longer than 256 Unicode code points, and any other string longer than 64, is left out, NEVER cut; a stage so left out counts in `stages_omitted`. Masking may then lengthen a value, so these are not limits of what is written.
- **Memory.** A connector MUST bound what it holds across executions, by a number of its own. At the bound it makes room by dropping what it holds for the eldest execution, so one that no end ever releases never stops later ones; an execution whose record was dropped has no summary.
- **Property.** `tenavu.summary.enabled` is `true` or `false`, absent or empty meaning `true`; the value is compared exactly, case and spaces included, and a connector MUST stop the deployment, naming the property, for any other value. When `false`, nothing is recorded and no event has the field.
- **Never fails the flow.** A failure while recording or building the summary leaves it out, with a warning that names only the failure's class, and changes no other field of an event and nothing of the flow.

**Automatic events.** A connector MAY write `server.start`, `server.end`, `consumer.start`, `consumer.end`, `client.start`, `client.end` and `producer.send` with no element of its own in the application's configuration, only when a property turns it on. A connector that writes them MUST do so as this part says. Such an event is an event like any other: the same fields, data policy, "What a call's fields NEVER carry", size, categories and business key, and the connector NEVER reads the payload, changes the flow or fails it to write one. It is never written at DEBUG or TRACE, whatever the level of its logger, so it carries no DEBUG extra. The one exception to these two sentences is the extra line of a debug session, which is its own event at DEBUG (see debug session, automatic events).

- **Properties.** `tenavu.trace.flows.enabled` and `tenavu.trace.calls.enabled` are `true` or `false`, absent or empty meaning `false`. `tenavu.trace.flows.exclude` lists flow names, separated by commas, compared exactly after removing the spaces around each; empty entries are ignored. `tenavu.trace.calls.connectors` lists connector prefixes of the table below, separated by commas and compared exactly after removing the spaces around each, empty entries ignored; absent or empty means all, and a call of a connector it does not list has no automatic event. `tenavu.trace.peers.<name of a connector configuration>` gives `server.service.name` of the calls that use it, left out when absent or empty. Switch values are compared exactly, case and spaces included. Another value of a switch, or a connector not in the table, stops the deployment, naming the property. With both switches off, a connector the application uses no element of checks no property and writes nothing. A connector with a switch on checks the environment properties and the data policy as it does for its operations, also when the application has none of them, and says in one INFO line at deployment what is on.
- **Flows.** An execution that a flow's own source starts has one start and one end, `server.*` when the source is `http:listener` (the one inbound request automatic events recognise) and `consumer.*` otherwise. A flow with no source, an excluded flow, and a flow while it runs by reference from another, have none. `tenavu.flow.name` is the source's flow. The status is the variable `httpStatus`, except when an error left the flow and the variable `tenavuErrorStatus`, which the family's error connector leaves for the listener's error response, holds a usable status (see outcome): that one is then the status, since it is what the caller was answered, whatever `httpStatus` held before the error. No other variable gives a status. A connector MAY also read, from variables of its own, an outcome `partial` and the statuses of the failed parts (outcome category), used only when no error left the flow. The flow ended with an error only when the error left it: an error handler that continues is a flow that did not. The start is INFO with the body `Flow started`. The end is INFO with `Flow finished`, or ERROR with `Flow failed` when the flow ended with an error.
- **Written by hand.** An execution that logs its own `server.start` or `consumer.start`, whether or not its logger writes it, in its flow, a flow it references or a flow an APIkit router dispatches it to, has no automatic start: that start's business key and time are the execution's, so the automatic end carries the key (an exception to "need not give it to a flow that called", business key) and measures its duration from it. One that logs its own `server.end` or `consumer.end` before it ends, at any level, has no automatic end. A connector that must wait to know holds the automatic start, with the time and the fields of the beginning, and writes it as soon as no hand-written start can come, at the latest at the end: a held start is lost if the process dies, and the order of the lines is then not the order of time.
- **Business key.** An automatic start takes or adopts the key as a hand-written one does, also when its logger is off, and an automatic end ends it as a hand-written end does.
- **Calls.** With calls on, each execution of an operation below has `client.start` and `client.end`, or, for a publish, one `producer.send`, with the fields of a wrapped call and the holding flow as `tenavu.flow.name` (in an error handler declared outside any flow, as the `tenavu.flow.name` field says). `client.start` is INFO with the body `Request started`. `client.end` is INFO with `Request finished`, or ERROR with `Request failed` when the call failed. `producer.send` is INFO with `Message sent`, or ERROR with `Message not sent` when sending failed. None carries `otel.event.name`, `tenavu.process.stage` or an attribute of the application. A call inside a call the application wraps, directly or through a referenced flow, has none.

| Connector | `client.start` and `client.end` | `producer.send` |
|---|---|---|
| `http` | `request` | none |
| `wsc` | `consume` | none |
| `db` | `select`, `query-single`, `insert`, `update`, `delete`, `stored-procedure`, `bulk-insert`, `bulk-update`, `bulk-delete`, `execute-ddl`, `execute-script` | none |
| `jms`, `vm` | `publish-consume`, `consume` | `publish` |
| `anypoint-mq` | `consume` | `publish` |
| `sftp`, `file` | `read`, `write`, `list`, `copy`, `move`, `delete`, `rename`, `create-directory` | none |

**Debug session.** A debug session gives the detail of DEBUG (headers, query, stack trace, payload) for the executions of one client, one record or one request, for a limited time, while every logger stays at its level. Each event of a matching execution gets one more event, the extra line, written to a category of its own at DEBUG. A connector MAY support it; one that does MUST do so as this part says. A connector with no event to write in the application (no element of it used, no automatic switch on) checks none of these properties and writes nothing.

```json
{
  "timestamp": "2026-12-02T10:15:30.123Z",
  "severity_text": "DEBUG",
  "severity_number": 5,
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
  "tenavu.api.layer": "experience",
  "tenavu.business.key": "A-1",
  "tenavu.trace_point": "server.start",
  "http.request.method": "POST",
  "http.route": "/orders",
  "tenavu.client.id": "8f2c41d07a9e4b6c",
  "http.request.body.size": 412,
  "tenavu.media_type": "application/json",
  "http.request.header.content-type": ["application/json"],
  "http.request.header.accept": ["application/json"],
  "url.query": "channel=web",
  "tenavu.masked_fields": ["content.customer.email"],
  "tenavu.content": { "orderId": "A-1", "customer": { "email": "[REDACTED]" } },
  "tenavu.debug_session": true
}
```

The line above is the extra line of the event at the top of this section, with the headers and the query that DEBUG adds. The original is written as it is.

- **Properties.** `tenavu.debug.client_ids`, `tenavu.debug.business_keys` and `tenavu.debug.correlation_ids` are comma-separated lists of values; `tenavu.debug.until` is the end of the session. In a list, each value is trimmed of U+0009, U+000A, U+000C, U+000D and U+0020 (as a business key is), an empty entry is ignored and a repeat in the same list counts once; a value is never cut, folded or checked against the value rule of the business key. `tenavu.debug.until` is an instant written as `YYYY-MM-DDThh:mm:ss`, then optionally a fraction of 1 to 9 digits after `.`, then `Z` or an offset `+hh:mm` or `-hh:mm` within 18:00 (`2026-12-06T18:00:00Z`, `2026-12-06T15:00:00-03:00`), trimmed the same way. `T` and `Z` are capitals and the seconds are required. A parser's default ISO reading is too lenient (Java's accepts lowercase letters and no seconds), so a connector checks this form itself. The date is a valid calendar date and the year is from 0001 to 9999 (year 0000 is not valid). Instants are compared to the nanosecond. An absent or empty property has no value.
- **On and off.** A session is on while at least one of the three lists has a value and `tenavu.debug.until` is later than the clock. A connector compares the clock at each event, so the session ends when `until` passes, with no warning. With no value, a connector looks nothing up, holds nothing and writes nothing.
- **Limits.** A connector MUST stop the deployment, naming the properties and never a value, when: a list has a value and `until` is absent or empty; `until` is not an instant of that form, or is more than 24 hours after the moment of the deployment (exactly 24 hours is allowed); or the three lists hold more than 10 values in all (the same text in two lists is two values, because each matches by its own kind). `until` is checked in form and range also when no list has a value, and the session is then off. An `until` that is not later than the moment of the deployment, with at least one value, leaves the session off with one warning, so that a restart after the end never fails; with no value it gives no warning. A connector with a session on says so in one warning at the deployment: how many values, and until when. No warning, and no other text of a connector, holds a configured value.
- **Matching.** An event is matched when one of these holds, each by an exact comparison of the text (case and spaces included, nothing folded or cut):
  1. **Correlation id.** `tenavu.correlation_id` of the event is a value of `tenavu.debug.correlation_ids`. Every event carries it, so this needs no state: comparing it at each event is not holding anything by `tenavu.correlation_id`.
  2. **Business key.** The `tenavu.business.key` that the event carries, or would carry if it were written, is a value of `tenavu.debug.business_keys`. An event with no key (one taken after it, or left out by the data policy, see business key) does not match by it. The start that takes the key carries it, so it matches.
  3. **Client.** The `tenavu.client.id` read at the `server.start` of the execution is a value of `tenavu.debug.client_ids`. It is the value of the header `client_id` as the request holds it, before the data policy, so a client id the policy masks still matches the value the application configured. The connector reads it when it handles that start, whether or not the event is written at the configured level, and, for an automatic start, also while it is held (see automatic events); the execution is marked from that event on. A `client_id` header that arrives more than once gives no match by client, as a business key header that arrives more than once is not adopted. An execution with no `server.start` has no client to match, and `consumer.start` has none.
- **Carried.** The mark of a client match is carried like the business key: from the start that made it, every later event of the same execution is matched, private flows, sub-flows, routes and `async` blocks included. A connector holds the mark in the same bounded memory as the business key, and when it no longer holds it the later events are not matched by it, and nothing fails. An event written before the mark was made is not matched by it, another execution (the caller across HTTP, a flow that published to VM) does not carry it, and a connector need not give it to a flow that called, by reference, the flow where it was made. A connector NEVER holds a mark by `tenavu.correlation_id`. A hand-written start that replaces a held automatic start keeps the mark the held one made.
- **The extra line.** For each event of a matched execution (written by hand, by a scope or automatic, at any level of its logger), a connector writes one more event: the same `timestamp`, `body`, trace point and fields as the original has them, or would have if it were written, taken from the original and not derived again as if the event were at DEBUG, with these changes: severity DEBUG (`DEBUG`, 5); the fields that DEBUG adds at that trace point (DEBUG, above); `tenavu.debug_session` `true`; no `tenavu.summary`; and its own `tenavu.masked_fields` and `tenavu.truncated`. It goes to log4j2 only, NEVER to the `target` of an operation or into its result. An attribute of the application's own named `tenavu.debug_session` is left out, at every point.
  - **Takes nothing.** The extra line takes, records and releases nothing: the duration (the value of the original, or the one it would have), the summary and the business key are those of the execution without a session. The extra line of an end carries the `tenavu.duration_ms` of the original, as the original has it, and no `tenavu.summary`. An extra line of an end does not release the summary, and one of a start does not take the key.
  - **Whether or not.** It is written whether or not the original is, and so below the level of the original's logger.
  - **No empty line.** None is written for an original already written at DEBUG or TRACE, so that there is one line only; an original at DEBUG or TRACE that is not written has its extra line. None is written either when DEBUG adds no field to the event: a trace point with no DEBUG extra (`internal`, `producer.send`), an `error` that repeats data (see the fields: no stack trace), a `client.start` or `client.end` where neither a payload nor response headers are allowed (a successful `db` call, a failed `jms`, `vm`, `file`, `sftp`, `anypoint-mq`, `db` or SOAP call: see DEBUG), nothing present to read, or an audit event. The event schema also rejects `tenavu.debug_session` on an `error` event whose `error.type` is a `DB` type or `WSC:SOAP_FAULT` and on an audit event; on an extra line of `client.start` or `client.end` it rejects `tenavu.payload` when `tenavu.connector` is absent or is `db`, and on a `client.end` with an `error.type`. It does not require a DEBUG field, and it does not change the rules for an event that is not an extra line.
  - **Data.** The data policy, the floor and the size limit apply as to any event at DEBUG: `tenavu.payload` needs `tenavu.payload.enabled=true`, is read only as DEBUG says, and is the first field dropped for size. A payload over the limit gives a line with the rest and `tenavu.truncated`.
  - **Never fails the flow.** A failure while matching or writing the extra line leaves it out, with a warning that names only the failure's class, and changes no field of the original and nothing of the flow.
- **Light, DEBUG and the floor.** They hold as written, with nothing added: the extra line is an event at DEBUG, written by a logger with DEBUG enabled, so what DEBUG adds is read for it. The original keeps its own severity, and an original at INFO or above still reads nothing and never gains a field.
- **Category.** The extra line is written to `tenavu.logger.debug` (categories), asked before anything else.
- **Order.** The gate is: `tenavu.logger.debug` has DEBUG enabled and a session is on, at that moment. For an event, a connector asks in this order: the gate; whether the event is matched; whether a matched value is below its cap; and only then reads what DEBUG adds and writes the line, which is left out when that holds no field. With the logger off (DEBUG not enabled: OFF, FATAL, ERROR, WARN or INFO; TRACE enables DEBUG, so the line is written) nothing is read, matched, marked or counted for the line (a request that starts then is not marked by its client). A deployment with a session on and `tenavu.logger.debug` not having DEBUG enabled warns once.
- **Automatic events.** An automatic event of a matched execution has the extra line of its trace point, with what DEBUG adds there, read as the DEBUG rules say (never consuming a stream) and never a stack trace, since automatic events write no `error`:

| Trace point | What the extra line of an automatic event carries |
|---|---|
| `server.start` | the request headers named in `tenavu.log.headers`, `url.query` and the payload, all read when the start is handled, also while it is held |
| `server.end`, `consumer.start`, `consumer.end` | the payload |
| `client.start` | the payload, only when the parameter named below for the operation is, as the developer wrote it, the literal expression `#[payload]` |
| `client.end` | for an `http` call, the response headers named in `tenavu.log.headers`; the payload, only when the call did not fail and its connector is not `db` (DEBUG, above); so a failed call has the headers only, and a `db` call nothing |
| `producer.send` | nothing, so no extra line |

The parameter whose expression `#[payload]` allows the payload on an automatic `client.start`. The names are the connectors' own parameter names in the versions the logger supports (HTTP 1.11, JMS 1.10, VM 2.0, WSC, File, SFTP):

| Operation | Parameter |
|---|---|
| `http:request` | `body` |
| `wsc:consume` | the message's `body` |
| `jms:publish-consume` | the message's `body` |
| `vm:publish-consume`, `file:write`, `sftp:write` | `content` |

Any other operation has no such parameter (`anypoint-mq` publishes with `producer.send`, which has no payload), and a `db` call NEVER carries the payload on `client.start`, because the payload there would be its bound values (what a call's fields NEVER carry). A parameter left unset does not count, even when its default is `#[payload]`: only the expression written by the developer does, exactly `#[payload]`. The compared value is the parameter's value as the runtime's configuration gives it, with no trimming by the connector, so a spacing variant does not match (it fails closed).

- **Held start.** The gate and the cap are asked when the start is handled, before anything is read, and what DEBUG adds is read then. The extra line is held with the start and written when the start is, with its time and fields, and dropped when a hand-written start replaces it; the mark the held start made still holds. The cap is asked again when the line is written, and the gate is asked again: a held line is dropped when `until` has passed or the category has lost DEBUG, and it is counted only when handed to the logger.
- **Cap.** At most 1,000 extra lines for each configured value in each running instance of the application; the count starts again when the application starts, and a connector counts its own lines. An extra line counts once for each matched value below its cap and is written when there is one; only lines written count, where written means handed to `tenavu.logger.debug` after the gate and the cap passed (a line a filter or an appender later drops still counts), and the count never passes 1,000 under concurrency. A value at its cap stops: its count stays at 1,000 and the other values go on and are counted. The first time an event matches a value whose count is already 1,000, that value gets one warning that names the property and never the value. The cap refuses a line only when every value the event matched is stopped.
- **A caller can send a value.** The properties are the application's, but a request can carry a configured value: its correlation id, a business key adopted from the header `x-tenavu-business-key` where the connector adopts (adopting), and its `client_id`, which is not a secret. A caller that sends one gets extra lines, masked like any event, for its own requests, within the cap of that value. It cannot read them and cannot use another value's cap. A caller who knows or guesses a configured value can use up its cap, so the investigation of that value gets no more lines in that instance until the application restarts; this trade-off is accepted. A business key used here is not a secret either. The extra line of an `error` can carry the stack trace of a SOAP fault the application mapped, or of a `raise-error` that copied a database message, whose text may hold that data, gaps the base contract already lists; so a session reaches that gap at DEBUG, and a caller-chosen value can trigger it, within the cap.

**Size.** Anypoint Monitoring cuts a log line at [8 KB](https://docs.mulesoft.com/monitoring/am-faq), date and thread included. An event is at most 7168 bytes by default, measured on its JSON in UTF-8; above that the connector drops, in this order, `tenavu.payload`, `tenavu.content`, `exception.stacktrace`, `tenavu.upstream.body` and `tenavu.problem.causes`, then from `tenavu.summary` all its `stages`, then all its successful calls, then its other calls, then the `causes` of its `error`, then the whole summary, until the event fits, and sets `tenavu.truncated: true`. The drops work on the summary as masked: a successful call is there one whose entry has no `error.type`, a failed call whose `error.type` masking left out included. Causes dropped from `tenavu.problem.causes` are added to `tenavu.problem.causes_omitted`. A stage, call or cause dropped for size from the summary is added to `stages_omitted`, `calls_omitted` or `causes_omitted`, and the rest of `error` stays until the whole summary goes. It NEVER cuts an envelope field: an event still over the limit after these drops is written as it is, with `tenavu.truncated: true`, and the platform may still cut that line. Truncating is not masking: masking happens first.

**log4j2.** Two roots: `tenavu.logger` for operational, business and error events and `tenavu.audit` for audit events (one logger, no categories), so a company can route audit to another appender without changing code.

**Categories.** An event of `tenavu.logger` is written to a child of it, its category, so that a level can be set for one kind of event and `tenavu.logger` still sets them all:

| Trace point | Logger |
|---|---|
| `server.start`, `server.end` | `tenavu.logger.server` |
| `consumer.start`, `consumer.end` | `tenavu.logger.consumer` |
| `client.start`, `client.end` | `tenavu.logger.client.<tenavu.connector>` |
| `producer.send` | `tenavu.logger.producer.<tenavu.connector>` |
| `internal` | `tenavu.logger.internal` |
| `error` | `tenavu.logger.error` |
| none | `tenavu.logger` |

The extra line of a debug session (see above) goes to `tenavu.logger.debug`, whatever its trace point and whatever logger category the element of its original names. The original goes where it went. That logger is written at the log4j2 level DEBUG, the severity of the line, and only when it has DEBUG enabled, set on it or inherited from `tenavu.logger`; with DEBUG not enabled (OFF, FATAL, ERROR, WARN or INFO) no extra line is written, and TRACE enables DEBUG, so it writes. A call whose connector is not known goes to `tenavu.logger.client` or `tenavu.logger.producer`. A trace point the event does not keep (an unknown one, or a call point outside the call) counts as none. The application may name the logger category of an element itself, and it then replaces the whole suffix: `tenavu.logger.<logger category>`, where it is words of lowercase ASCII letters, digits, `_` and `-` joined by `.`, at most 64 characters. It is part of the application's configuration (`orders.payment`): a connector takes a fixed text or a deployment property, NEVER a value computed from an event, because the logger name is written by log patterns that no masking reaches. A connector ignores any other value, with a warning that does not repeat it, and so a logger category that is `debug` or begins with `debug.`, which are reserved for the debug session. Whether an event is written, and what is read only for an event at DEBUG or TRACE, is decided by the level of the event's own logger (the extra line's is `tenavu.logger.debug`). The logger category is not a field of the event, and it has nothing to do with the outcome category.

**One line of JSON.** A connector writes the event to log4j2 as one line of JSON, as above, after masking, the normalising of the process stage and of the summary's stages, the size limit and its drops; there is no other rendering and no property to choose one. It NEVER puts a field of the event into the log4j2 thread context (MDC): a platform that appends the thread context to each line would repeat every field after the line. CloudHub 2.0 does, whatever the application's pattern (measured on CloudHub 2.0 with Mule 4.9.17, 2026-12-04: the line nearly doubled). What the runtime itself keeps in the thread context (Mule's `correlationId`) is the runtime's and stays; `tenavu.correlation_id` stays in the event, so a line read outside Mule still carries it. A person reads a line by pretty-printing it.

**OpenTelemetry in the runtime.** Mule [4.11+](https://docs.mulesoft.com/mule-runtime/4.11/otel-support) exports logs over OTLP: the message, the event's line of JSON, becomes the Body, and (measured on Mule CE 4.11.0 standalone, 2026-12-04) the runtime adds attributes of its own (`correlationId`, `processorPath`, `thread.id`, `thread.name`); the resource's `service.name` is the runtime's (`mule-container`), so the application's name is the event's `service.name`. A collector parses the Body as JSON and moves the fields as in the table; on Mule 4.9 and 4.10, which do not export logs, it reads the same line from the log.

## 2. Data policy

**Classes:** `secret`, `pci`, `personal`. Special-category data (health, ethnicity) is marked `personal` with `remove`.

| Action | Result | Classes |
|---|---|---|
| `remove` | the field disappears (its path stays in `tenavu.masked_fields`) | `secret` (always), `pci`, `personal` |
| `redact` | `"[REDACTED]"` | `pci`, `personal` (default) |
| `last4` | `"************1234"` | `pci` (default) |
| `hash` | `"hmac:"` + the lowercase hex of the first 16 bytes of HMAC-SHA256, the environment's key and the value taken as UTF-8 | `personal`, opt-in |

`hash` only applies with `tenavu.policy.hash_key` in the environment; without it the connector falls back to `redact` and warns once. A hash is pseudonymisation: under the UK GDPR it is still personal data.

**Floor.** No layer goes below it. The floor is a best-effort control over the formats and fields this section names, not a guarantee: a `NEVER` below means "for those formats and fields", and what the floor does not cover is listed at the end of the detectors.


- A field with a floor name is removed. Floor names: `password`, `passwd`, `pwd`, `secret`, `client_secret`, `token`, `access_token`, `refresh_token`, `id_token`, `authorization`, `proxy_authorization`, `cookie`, `set_cookie`, `api_key`, `x_api_key`, `private_key`, `cvv`, `cvc`, `pin`, `track_data`. Floor detectors (patterns below) replace their match.
- A PAN (13 to 19 digits passing Luhn, found by the `pan` procedure below, in a string or as a JSON number) NEVER appears in full: at most `last4`.
- `tenavu.payload` and `exception.stacktrace` NEVER at INFO or above.
- `error.description` is masked before it becomes `exception.message`.
- `tenavu.masked_fields` NEVER carries values.

**Names** are compared normalised: case, `_`, `-` and `.` are ignored (`client_secret`, `clientSecret` and `Client-Secret` are the same name). A name rule replaces the whole value; a detector replaces only the part that matched (or the merged span, when matches overlap), including inside `body`.

**Neutral detectors**, on in `default` mode and switchable by policy: `email`, `iban`, `phone_e164` and `ip_address` (UK GDPR treats an IP as personal data); all class `personal`.

**Detectors.** The core has exactly these detectors. Patterns are Java regular expressions written with ASCII classes and look-arounds only (no `\b`, `\w` or `\d`, whose meaning changes with the JDK; `[\s\S]` is used only to mean any character; `\u00A0` is the one non-ASCII character, written as an escape), matched anywhere in a string value. Every repetition in a pattern, a shipped pack's included, is bounded or over a single character class, so that no input makes the matcher recurse deeply; a value whose masking fails for any reason becomes `"[REDACTED]"`. In the table below, a `|` inside a pattern is written `\|` only because Markdown needs it; the pattern itself has a plain `|`. A match is replaced, not the whole string: a `secret` detector with `[REDACTED]`; a `pci` detector with the class action, where `last4` (the default, and the most a PAN may reveal) writes one `*` for every digit but the last four and drops the separators, and `redact` or `remove` write `[REDACTED]`; a `personal` detector follows the class action, where `remove` writes `[REDACTED]` and `hash` hashes the matched text (a span that mixes kinds is `[REDACTED]`, see Order). Every JSON number is tested as its plain decimal string (no exponent), so a PAN held as a number is found (and a masked number becomes a string).

| Detector | Class | Floor | Pattern | Check |
|---|---|---|---|---|
| `jwt` | secret | yes | `(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]*){2,4}` | |
| `bearer` | secret | yes | `(?i)(?<![A-Za-z0-9_])Bearer(?:[ \t\u00A0:+]\|%20){1,8}[A-Za-z0-9._~+/=-]{8,}` | the match includes the word |
| `basic` | secret | yes | `(?i)(?<![A-Za-z0-9_])Basic(?:[ \t\u00A0:+]\|%20){1,8}[A-Za-z0-9+/=]{4,}` | the match includes the word |
| `pem_private_key` | secret | yes | `-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----(?:[\s\S]*?-----END [A-Z ]*PRIVATE KEY(?: BLOCK)?-----\|[\s\S]*)` | a block with no END line is replaced up to the end of the string |
| `secret_assignment` | secret | yes | `(?i)(?<![A-Za-z0-9_-])(?:client[_.-]?secret\|secret\|(?:access\|refresh\|id)[_.-]?token\|token\|(?:proxy[_.-]?)?authorization\|(?:set[_.-]?)?cookie\|(?:x[_.-]?)?api[_.-]?key\|private[_.-]?key\|passwd\|password\|pwd\|cvv\|cvc\|pin\|track[_.-]?data)\\?[\"']?[ \t]{0,8}[=:][ \t]{0,8}(?!(?-i:REDACTED)(?![^ \t\r\n\f\"'&<>]))(?:\\?\"[^\"\r\n]{1,256}\"\|'[^'\r\n]{1,256}'\|[^ \t\r\n\f\"'&<>]{1,256})`, or for a header line `(?i)(?<![A-Za-z0-9_-])(?:(?:proxy[_.-]?)?authorization\|(?:set[_.-]?)?cookie)[ \t]{0,8}:[ \t]{0,8}[^\r\n]{1,512}`, or for an element `(?i)<(?:[A-Za-z][A-Za-z0-9._-]{0,31}:)?(?:client[_.-]?secret\|secret\|(?:access\|refresh\|id)[_.-]?token\|token\|(?:proxy[_.-]?)?authorization\|(?:set[_.-]?)?cookie\|(?:x[_.-]?)?api[_.-]?key\|private[_.-]?key\|passwd\|password\|pwd\|cvv\|cvc\|pin\|track[_.-]?data)(?:[ \t\r\n][^<>]{0,256})?>[ \t\r\n]{0,8}(?:<!\[CDATA\[)?[^<]{1,256}` | the match includes the name |
| `iban` | personal | no | `(?<![A-Za-z0-9_])[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}(?![A-Za-z0-9_])`, or, for a length that is a multiple of four, in exactly 3, 4, 5, 6 or 7 groups after the first `(?<![A-Za-z0-9_])[A-Z]{2}[0-9]{2}(?: [A-Z0-9]{4}){3}(?![A-Za-z0-9_])`, `(?<![A-Za-z0-9_])[A-Z]{2}[0-9]{2}(?: [A-Z0-9]{4}){4}(?![A-Za-z0-9_])`, `(?<![A-Za-z0-9_])[A-Z]{2}[0-9]{2}(?: [A-Z0-9]{4}){5}(?![A-Za-z0-9_])`, `(?<![A-Za-z0-9_])[A-Z]{2}[0-9]{2}(?: [A-Z0-9]{4}){6}(?![A-Za-z0-9_])`, `(?<![A-Za-z0-9_])[A-Z]{2}[0-9]{2}(?: [A-Z0-9]{4}){7}(?![A-Za-z0-9_])` (one pattern for each count, so that a following word of four characters does not take the place of the last group), or in groups with a shorter last one `(?<![A-Za-z0-9_])[A-Z]{2}[0-9]{2}(?: [A-Z0-9]{4}){2,7}(?: [A-Z0-9]{1,3})(?![A-Za-z0-9_])` | mod 97, on the match without its spaces |
| `phone_e164` | personal | no | `\+[1-9](?:[ .-]?[0-9]){7,14}(?![0-9])` | the leading `+` is required; one space, dot or hyphen may stand between two digits |
| `pan` | pci | yes | a procedure, below | Luhn |
| `email` | personal | no | `(?<![A-Za-z0-9._%+\u0080-\uFFFF-])[A-Za-z0-9._%+\u0080-\uFFFF-]{1,254}@[A-Za-z0-9\u0080-\uFFFF-]{1,63}(?:\.[A-Za-z0-9\u0080-\uFFFF-]{1,63}){1,126}` | |
| `ip_address` | personal | no | IPv4 `(?<![0-9.])(?:(?:25[0-5]\|2[0-4][0-9]\|1?[0-9]{1,2})\.){3}(?:25[0-5]\|2[0-4][0-9]\|1?[0-9]{1,2})(?![0-9])`, or full-form IPv6 `(?<![0-9A-Fa-f:])(?:[0-9A-Fa-f]{1,4}:){7}[0-9A-Fa-f]{1,4}(?![0-9A-Fa-f:])` | compressed IPv6 is not detected in 1.0 |

**`secret_assignment`** finds a secret held as text. It starts at a floor name, compared as under Names (any case, with `_`, `-` or `.` optional between its words, so `clientSecret`, `client-secret` and `client_secret` are one, but `pass_word` is not `password`) and not preceded by a letter, a digit, `_` or `-` (a `.` may precede it: `db.password=x` is found), so `newPassword` and `db_password` are not floor names here either. An unquoted value that is exactly `REDACTED` (capitals) is not matched, so the `url.query` rule, which writes `name=REDACTED`, keeps its parameter names when the data policy then runs. A `=` or `:` follows it, with up to 8 spaces or tabs around it, and an optional quote or an escaped quote (`\"`) before it. The value is then a quoted string up to its closing quote (at most 256 characters, no line break), or a run of at most 256 characters up to the next space, tab, line break, quote, `&`, `<` or `>`. This covers `client_secret=abc`, `password: abc`, `"token":"abc"` and the same inside a JSON document held as a string. For `authorization`, `proxy_authorization`, `cookie` and `set_cookie` written as a header line (`Authorization: Digest username="a", response="b"`), the value runs to the end of the line, at most 512 characters. The third pattern is the text of an element: `<password>abc</password>`, `<ns:token type="x">abc</ns:token>`, `<wsse:Password Type="…">abc</wsse:Password>` (attributes up to 256 characters, a prefix of letters, digits, `.`, `_` and `-` up to 32) or `<password><![CDATA[abc]]></password>`, up to the next `<`. The match is the name and its value, so none of them stays: `token=abc&x=1` becomes `[REDACTED]&x=1` and `<password>abc</password>` becomes `[REDACTED]</password>`. An unquoted value runs up to the terminators above, so it also takes `,`, `;` and `}` (`{"pin":1234,"id":1}` becomes `{"[REDACTED]"id":1}`): the floor prefers hiding to keeping the shape. A name inside a longer one, a quoted value with no closing quote on its line, a value cut by a quote that is part of it, a value over the limit and a nested object (`"token":{"a":"b"}` leaves the text after `{`) are the limits, see below. Text such as `token: expired` is replaced too: the floor prefers hiding to reading.

**The `pan` procedure.** A digit is `0` to `9` and nothing else (full-width digits are not digits here). Take a *run*: a maximal sequence of digits where a single space, hyphen, tab, U+00A0 or U+202F may stand between two digits, starting at a digit that is not preceded by a digit. The candidates of a run are the pieces that start at a group of digits (a digit not preceded by a digit), end at a digit not followed by a digit, and hold 13 to 19 digits. If at least one candidate passes Luhn, replace the span from the earliest start to the latest end of the passing candidates: one `*` for every digit but the last four, separators dropped. A run with no passing candidate is left alone. (A pattern alone would take `4111111111111111 123` as one failing 19-digit run and leak the PAN; the candidates fall back to the 16 digits. And in `2000 5555 5555 5555 4444` a candidate that passes by chance, `2000 5555 5555 5555`, must not stop the scan short of the real PAN: the span covers both, which hides `2000` too, and the floor prefers hiding to reading.)

**Order.** For one string value, matches are found on the original text, not one detector after another, so that one match cannot swallow the anchor of the next:

1. Spans are found for the secret detectors (`jwt`, `bearer`, `basic`, `pem_private_key`, `secret_assignment`), for `pan`, and, outside `allow` and when on, for `iban`, `phone_e164`, `email` and `ip_address`. Spans that share at least one character merge; spans that only touch stay apart. A merged span that holds a secret, or that mixes kinds in any other way (an IBAN with a PAN, a phone with an e-mail), becomes one `[REDACTED]`. A span that holds only a PAN gets the `pci` action (`last4` writes one `*` for every digit but the last four of the span's digits); a span of only `iban`, `phone_e164`, `email` or `ip_address` matches gets the `personal` action (`hash` hashes the span's text). (An IBAN or a phone number can pass Luhn by chance: the merge keeps it from being shown as a PAN.)
2. If a name or path rule applies to the field, it handles the whole value instead, working on the text after the merged spans of step 1 that hold a secret were replaced (so a `hash` is of the real value); a rule beats `strict` mode, and a rule on an object or array replaces the whole subtree with one `[REDACTED]`.
3. Otherwise the detectors of the packs run in the order of `packs`, on the text step 1 left; and then, in `strict` mode, the value becomes `[REDACTED]` unless allowed.

**What the floor does not cover.**

The floor matches the formats of the table and the names in its list, and nothing else. It does not cover:

- a secret held as text under a name that is not a floor name whole (`newPassword=…`, `db_password: …`; `db.password=…` is found), a value cut by a quote that is part of it or longer than the limits of `secret_assignment`, a nested object or array after a floor name, a header line written with `=` (the `toString` of a map: `cookie=a=b; c=d` stops at the first space), an error type whose namespace is a floor name (`TOKEN:EXPIRED` becomes `[REDACTED]`), an element with a child element or with attributes over 256 characters, a secret in an attribute whose key has no floor name as a whole or as the end of its segments (`token.value`), or in a dotted key inside `content` or `payload`;
- a token in an encoded form the patterns do not name (`%2F`-style escapes inside the token), a Basic or Bearer credential under the length minimum;
- a PAN with digits glued to it (`4111111111111111123`, a PAN followed by its expiry date with no separator), split by two spaces, dots, newlines or any separator but a single space, hyphen, tab, U+00A0 or U+202F, or written with non-ASCII digits;
- a key of an object: apart from the floor detectors, a key is structure, not value: it passes in every mode (`strict` too), has no placeholder in `masked_fields` and its text can reach `tenavu.masked_fields`, because masking keys would change the shape of the output and make keys collide; do not use personal data as keys;
- an IBAN in lowercase or with groups that are not of four characters, a phone number with parentheses (`+44 (0)7911 123456`) or with more than one separator between digits;
- a number that is not a PAN but passes Luhn is masked (about one 13-digit timestamp in ten, and one 10-digit timestamp in eleven by the `uk` pack's NHS number), as is any ordinary text a pattern matches (`Basic membership`, a signed amount `+1.234.567.890` or a date after a plus sign, which the phone pattern reads as a number);
- the top-level values excluded under "Values outside `content` and `payload`"; and on the others, free text in `body` or `exception.message` passes unless a detector matches it.

`strict` mode adds the allow-list for values; it does not fix any item above. Where one matters, keep the data out of the event.

A number is read from its exact source digits, never through binary floating point, trailing zeros kept; a number that cannot be read exactly (more than 15 significant digits held as a floating-point value) becomes `"[REDACTED]"` and its path goes into `tenavu.masked_fields`.

Masking is applied once to a value and is not idempotent: a connector must not feed its output through it again.

**When masking fails.** If masking fails on a value, a key or the whole event, what failed becomes `"[REDACTED]"` (the whole `content` and `payload` when it cannot say which part). `tenavu.summary` is the exception: one that cannot be masked is left out. A policy or pack that cannot be loaded stops the deployment. The log line about a failure carries the path and the error class, never the value or a message that holds it.

**`last4` and `hash` on a field** work on the value's string form: a string as it is, a boolean as `true` or `false`, a number as its plain decimal string; an object, an array or `null` becomes `"[REDACTED]"`. `last4` turns every character but the last four into `*`, so a value of four characters or fewer becomes all asterisks.

A key is recorded in `tenavu.masked_fields` as it is written in the input, not normalised.

The [conformance vectors](../vectors) pin all of this.

**Which rule wins.** A path rule beats a name rule; a `fields` rule beats a pack's `names`; `allow` exempts a field from name rules, path rules and non-floor detectors, in `strict` mode too. `allow` is a union over the layers and no later layer can take an entry back: a company `allow` of `customer` exempts `customer.dateOfBirth` from the application's own rule. A pack's detectors run in the order its pack first appears when the layers are walked in order.

**Floor detectors on keys.** A key is a string too: the floor detectors run on it, and a key they change is written changed, with its path recorded as the parent's, as for a key outside the allowed characters; everything below such a key is recorded as that parent too. So a map keyed by card number does not leak the PAN. When two keys of one object are written the same after masking, only one of them survives; which one is not defined.

**Values outside `content` and `payload`.** The floor and the detectors in effect (the neutral ones the merged policy leaves on and those of every pack in `packs`) apply to `body`, `exception.message`, `exception.stacktrace`, `user.id` and every other top-level attribute, whoever fills it, except `timestamp`, `severity_text`, `severity_number`, `trace_id`, `span_id`, `service.name`, `service.version`, `deployment.environment.name`, `tenavu.contract.version`, `tenavu.correlation_id`, `tenavu.masked_fields` and `tenavu.truncated`. These are exact keys, not prefixes: any other `service.` or `severity_` key (`service.token`, `service.instance.id`) goes through the floor and the detectors like any other attribute. `strict` mode never applies to any value outside `content` and `payload`, and neither do `allow`, `fields` rules or the names of a pack or policy; the floor's names apply to an attribute's key, as a whole and by any run of its last dot-separated segments (`service.token`, `db.client_secret`, `com.acme.api.key`, whose last two segments are `api_key`, and `http.request.header.authorization`): such an attribute is removed and its key recorded. The keys listed above as passing whole are not checked. `user.id` is `[REDACTED]` whatever the `personal` action (never hashed or removed) and its path is recorded; only an audit event may carry it, when the audit connector's configuration releases it; a released value passes the floor detectors only (section 4). Each element of an array attribute is masked as a value, and an array with a masked number becomes `"[REDACTED]"` whole; the path recorded is the attribute's key. A top-level attribute whose key a floor detector would change is removed, and its key is not recorded, even when its key also holds a floor name. `tenavu.business.key` is left out whole instead of masked (section 1, business key). Every string of `tenavu.problem.causes` but a cause's `type` is masked as a value outside `content` and `payload`, except a cause's `upstreamCode`, which is left out when a detector would change it (section 3, composite responses); `tenavu.upstream.body` has its own rule (section 3, "In the log"). `tenavu.summary` has its own rule, below.

**The summary.** The floor and the detectors in effect apply once, when the end is built, to every string and number of `tenavu.summary` (section 1, summary), each on its own, as to a value outside `content` and `payload`: `strict` mode, `allow`, `fields` rules and names never apply. A stage is then normalised as `tenavu.process.stage` is. A value the event schema rejects after masking is left out: a masked number (which becomes a string, so a PAN held as one is never written), a masked `error.type` or `tenavu.connector`, a stage with nothing left after normalising. An entry, a cause, `error`, a part or the summary left empty by this is left out. None of these is counted, a stage included. Nothing else of the summary's shape changes. When anything of it was masked, `tenavu.masked_fields` has the one path `tenavu.summary`, never a path inside it, also when what was masked is left out. A summary that cannot be masked is left out whole.

**Names.** Normalising a name means removing `_`, `-` and `.` and folding the letters `A`-`Z` to `a`-`z`, and only those, whatever the locale of the JVM. A name is matched whole: `newPassword`, `db_password` or `authToken` are not floor names and pass in `default` mode. Inside `content` and `payload`, where a key is always matched whole, use `fields` or `strict` mode for them. A top-level attribute's dotted key is also matched by any run of its last segments (see "Values outside `content` and `payload`"); no rule or mode reaches other attributes, so keep such data out of the event.

**Modes:** `default` (names, classes and detectors) and `strict`. In `default`, `allow` exempts a field from name rules, path rules and non-floor detectors (neutral and pack detectors); the floor always applies.

**`allow` entries** are a path when they start with `content.` or `payload.`, otherwise a field name (normalised, at any depth). Allowing an object or an array allows its whole subtree, except for the floor.

**Strict mode.** Only what is in `allow` passes. A scalar (string, number, boolean or null) that is not allowed becomes the string `"[REDACTED]"`; an object or an array that is not allowed is walked leaf by leaf, so its structure stays. The floor applies first and inside allowed values: a secret is removed, not redacted, and a PAN in an allowed field is reduced to its last four digits.

**A name rule on an object or an array** replaces the whole value with one `[REDACTED]` (or removes it); it does not walk inside.

**Layers**, in this order; a later layer overrides an earlier one and none goes below the floor:

1. Floor (the connector's code).
2. Packs listed in `packs`, shipped and company.
3. Company policy, through `extends`, loaded from the classpath at `tenavu/policies/<name>.yaml` (a jar the company publishes).
4. Application policy.
5. Environment properties: `tenavu.policy.mode`, `tenavu.payload.enabled` (default `false`) and `tenavu.policy.hash_key` (a secure property).

**How layers combine.** Packs first, then each company policy named in `extends`, in order (a company policy may have its own `extends`, loaded before it; a cycle is an error; each policy is applied once, at its first position in a depth-first walk), then the application policy. Per key: `mode`, each class under `classes` and each detector under `detectors` are replaced by the later layer; `fields` entries are keyed by their normalised `name` or their `path`, and a later entry with the same key replaces the earlier one; `allow` and `packs` are the union of all layers, in order of first appearance. Environment properties win over every file.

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

**Packs** are declarative YAML, no code. A pack that ships inside a tenavu connector (a shipped pack) holds field-name synonyms per class and detectors (a Java regular expression written like the table above plus, when needed, a core checksum). The core has nothing country-specific. The first pack, `uk`, ships with the logger and is exactly the file [`packs/uk.yaml`](../packs/uk.yaml), shown here.

**Company packs** live at `tenavu/packs/<name>.yaml` and list field names only. In contract 1.0 they have no detectors, so no company-written regular expression runs: a listed company pack with a `detectors` key, even an empty one, stops the deployment, and the error names the file's classpath location.

**Shipped and company names.** A pack that ships inside a tenavu connector cannot be replaced: it is read from the connector's own resources, never from `tenavu/packs/`. A file `tenavu/packs/<name>.yaml` on the classpath with the name of a shipped pack stops the deployment, whether or not a policy lists it, and so does a listed company pack whose `name` is a shipped pack's name; the error names the file's classpath location. A company adds its field names in a pack with another name, listed in `packs` next to the shipped one. A pack name without `-` is reserved for packs that ship with tenavu, and a shipped pack's name never has one: a company pack's name has one (`acme-uk`), and a listed company pack without one stops the deployment.

```yaml
tenavu_pack: 1
name: uk
description: United Kingdom identifiers
names:
  personal: [nino, nationalInsuranceNumber, niNumber, nhsNumber, postcode, sortCode, accountNumber, drivingLicenceNumber, passportNumber]
detectors:
  - id: uk_nino
    class: personal
    regex: '(?<![A-Za-z0-9_])(?!BG|GB|NK|KN|TN|NT|ZZ)[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z] ?[0-9]{2} ?[0-9]{2} ?[0-9]{2} ?[A-D](?![A-Za-z0-9_])'
  - id: uk_nhs_number
    class: personal
    regex: '(?<![0-9])[0-9]{3}[ -]?[0-9]{3}[ -]?[0-9]{4}(?![0-9])'
    checksum: { algorithm: mod11, weights: [10, 9, 8, 7, 6, 5, 4, 3, 2] }
```

**Checksums.** `luhn` and `mod11` run on the digits of the match. `mod11` multiplies each digit before the check digit by its weight and sums; the check digit is `11 - (sum mod 11)`, with 11 read as 0, and a result of 10 makes the number invalid; the number's last digit must equal the check digit. `mod97` is the IBAN check on the whole match without its spaces: move the first four characters to the end, turn letters into numbers (A=10 … Z=35), and the number mod 97 must be 1. A match that fails its checksum is left alone.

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
- **`detail`** says something useful on every default row (the table of details below); a row of a company or of an application may replace it.
- **`correlationId`** always; **`errors[]`** (`detail` plus `pointer`, `parameter` or `header`) holds only what the application passes: a connector NEVER builds it from an error's text.
- **Extensions of the family**, all optional: `code`, the company's own error code: the one passed up from a trusted problem (below), otherwise the one of the row that decided the response (of the default rows only one has a code, `UPSTREAM_AUTH`, below); `origin`, always written by a connector: the `service.name` passed up from a trusted problem, otherwise the application's own; `causes` and `causes_omitted` (composite errors and composite responses, below).
- **One object.** What the application's developer gets from the connector is what the client gets, complete for 4xx and 5xx: a connector NEVER removes members by status or by API layer. A company that wants to say less builds its own object; without that, `origin` and passed-up `causes` show internal application names to the outermost caller.
- **Floor:** NEVER `error.description`, `error.detailedDescription`, a stack trace or the body of a called system, with three exceptions: a trusted-base problem passed up (below), the `referenceId` and `upstreamCode` of a composite response (below), and the message of the application's own `raise-error` ([section 5](https://www.rfc-editor.org/rfc/rfc9457#section-5)); status always 4xx or 5xx, and NEVER 408.

**The application's own message.** When the component that failed is a `raise-error`, its description, when not empty, is the `detail`, in place of the row's, and it is the `exception.message` of the event. It is the application's text: in the response, and in `causes`, only the floor detectors (section 2) run on it, and in the log the data policy. An application that copies another error's description into its own (`description="#[error.description]"`) sends that text to its caller, a database's message and its values included, and from a trusted base it passes up to the callers above: write the message, never copy one. A type an `error-mapping` gave to another component's error is not this case: its description is that component's.

**Titles.** The slugs `invalid-request`, `internal`, `upstream-error`, `upstream-unavailable` and `upstream-timeout` have the titles `Invalid request`, `Internal error`, `Upstream error`, `Upstream unavailable` and `Upstream timeout`; `client-error`, the one slug that serves several statuses, has `Client error`; another default slug has its status's RFC 9110 phrase. A row of a company or an application with a default slug has that slug's status and title: to change either, it gives a slug of its own. A row with a slug of its own and no `title` takes the status's phrase, or `Client error` or `Server error` when the status has none. A row that gives a default slug another status or title, and two rows with the same slug and a different status or title, stop the deployment.

**Slugs.** 400 `invalid-request`, 500 `internal`, 502 `upstream-error`, 503 `upstream-unavailable`, 504 `upstream-timeout`; any other status uses its RFC 9110 phrase in lowercase with hyphens (`not-found`, `conflict`, `unprocessable-content`), and a 4xx with no phrase in RFC 9110 (for example 418, 451, 499) uses `client-error`.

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
| 401, 403, 407 (`HTTP:UNAUTHORIZED`, `HTTP:FORBIDDEN`) | 500 `internal`, `code` `UPSTREAM_AUTH` | the application's own credential failed; passed up, the client would renew its own token in a loop |
| 429 (`HTTP:TOO_MANY_REQUESTS`) | 503 `upstream-unavailable`, with `Retry-After` when present | |
| 500, 501, 502 (`HTTP:INTERNAL_SERVER_ERROR`, `HTTP:BAD_GATEWAY`) | 502 `upstream-error` | a 500 from the application becomes its own bug; a 502, a failure below it |
| 503, 504 (`HTTP:SERVICE_UNAVAILABLE`, `HTTP:GATEWAY_TIMEOUT`) | 503, 504 | passed through |
| no response: `*:TIMEOUT` | **504** `upstream-timeout` | [RFC 9110 15.6.5](https://www.rfc-editor.org/rfc/rfc9110.html#status.504); NEVER 408, which is a slow client ([15.5.9](https://www.rfc-editor.org/rfc/rfc9110.html#status.408)) |
| no response: `*:CONNECTIVITY`, `*:RETRY_EXHAUSTED` | **503** `upstream-unavailable` | |

**A credential that failed below.** The default row of 401, 403 and 407 is the only default row with a `code`, `UPSTREAM_AUTH`: it tells the applications above that a credential was refused further down, so a retry will not help, and carries nothing of the lower body. It reaches them as any `code` from a trusted base does, so only an application that trusts the base below sees it, and so reaches the outermost caller too; a company that does not want that gives its own row for those statuses or builds its own object.

**Retries.** An error that is `*:RETRY_EXHAUSTED` and carries the error that was retried (`error.suppressedErrors`, the first one) is decided as that error is, with its response when it had one: a 404 retried by `until-successful` is a 404, and a timeout is a 504. With no suppressed error, the `*:RETRY_EXHAUSTED` row decides. An application row keyed by the `RETRY_EXHAUSTED` type, exact or `*:RETRY_EXHAUSTED`, still wins. The message of a retried `raise-error`, the response headers and the upstream body are those of the retried error.

**Composite errors** (`MULE:COMPOSITE_ROUTING` of a scatter-gather or a parallel `foreach`). An application row keyed by the composite's type wins. Otherwise each child is decided by itself with these rules, a nested composite by its own children: when all of them give the same status, the composite has that status, with the slug, title, detail and code of their row when one row decided them all and otherwise those of the default table for that status, with no code; with different statuses `ANY` decides. The body has `causes` by default, also when an application row decides the composite, one for each failed child that is not itself a composite, depth first, in route order: `type`, `title`, `status` and `detail` as that child was decided (a passed-up problem with no `detail` gives none), and when it has them `code`, `origin` and `route` (the index of the route or element in the nearest composite, from 0). At most 20; the rest are counted in `causes_omitted`. The company that lists no causes builds its own object.

**Composite responses.** A Salesforce [`/composite`](https://developer.salesforce.com/docs/platform/api-rest/guide/requests-composite.html) request answers 200 while sub-requests fail, so no error is raised: the application asks the error connector to read the response (`compositeResponse`). A sub-request failed when its `httpStatusCode` is neither 2xx nor 304. The outcome is `partial` when any failed, also when all did, and `success` otherwise. Each failed one is a cause, in response order, decided as a called system's response with that status, with no trusted problem and no `Retry-After`: `type`, `title`, `status`, `detail`, the application's own `origin`, and `code` when the row has one. It also has `referenceId`, when the sub-request's is a non-empty string, as the floor detectors leave it, and `upstreamCode`, the `errorCode` of the first item of the sub-request's body when that body is an array and the value is 1 to 80 ASCII letters, digits or `_`. An `upstreamCode` that a floor detector would change is left out, never masked; in the log, so is one that any detector in effect would change. Nothing else of a sub-request's body or headers is taken. At most 20 causes; the rest are counted. The statuses as the sub-requests answered them are what the outcome category of a `partial` reads (section 1). Whether to raise an error is the application's.

Rows match on the status of the response when there is one (`error.errorMessage.attributes.statusCode`), otherwise on the Mule error type. An error whose status or type matches no row (a 505, a 3xx raised by a response validator, `HTTP:PARSING`, `HTTP:SECURITY`) falls to `ANY`.

Passing the status up is not passing the body up: the body is always the application's own Problem Details. The one exception is a problem from a trusted base: when the response is `problem+json` whose `type` starts with one of the bases in `tenavu.errors.trusted_type_bases` (a comma-separated property, empty by default, each base ending in `/` or `:` so that `https://api.acme.com/` cannot match `https://api.acme.com.evil.net/`; so nothing passes up unless the company lists its own bases), and the status the application returns is the same status the response carried, its `type`, `title`, `detail`, `errors`, `code`, `origin`, `causes` and `causes_omitted` pass up whole. When the status changes, the table's slug, title and detail apply and only `code` and `origin` of the lower body pass up; when the lower status was 401, 403 or 407, nothing of it does. Each member is taken from below only when it is there and valid against its definition in [`schemas/problem.schema.json`](../schemas/problem.schema.json) (`format` is not asserted); `errors` and `causes` are judged whole, so one invalid item, or more than 20 causes, leaves the member out, and `causes_omitted` goes with `causes`. A member not taken is as follows: `title` is the table's, `detail`, `errors` and `causes` are left out, `code` is the row's and `origin` the application's own. A `type` that is not valid is not a trusted problem, and nothing of that body passes up. What else the lower body lacks, `status` and `correlationId` included, changes nothing.

A called-system error with no response status (no answer arrived) is decided by the `*:TIMEOUT`, `*:CONNECTIVITY` and `*:RETRY_EXHAUSTED` rows or, with no row, by `ANY`; its type alone never gives it the status of a response. Header names, `Retry-After` included, are compared without regard to case.

**Lookup order**, over the application's rows (its own file over the company catalog's) and then the default table:

1. the application's row for the exact type, then for `*:IDENTIFIER`;
2. the application's row for the response status (`429`);
3. the default table: by the response status when there is one, otherwise by the exact type, then `*:IDENTIFIER`;
4. the application's `ANY` row;
5. the default `ANY`.

An application may change status, slug, `title`, `detail` and `code` of any row and add rows for its own types (`ORDERS:NOT_FOUND` → 404); the floor does not change. A row keyed by an error type applies whenever the error has that type, whatever the response status. A status key matches only the status a called system answered, never one of the application's own errors; written as a number in YAML, it is read as its decimal text. `Retry-After` of a received 429 or 503 is sent whenever the application answers 429 or 503, whatever row decided. A received `Retry-After` that is neither delta-seconds (1 to 10 digits) nor an HTTP-date (RFC 9110 5.6.7) is not sent. A composite sends no `Retry-After`: its routes received their own, and none of them is the answer's.

**Company error catalog.** A company publishes its rows once, in a jar, at `tenavu/errors/<name>.yaml` on the classpath; an application takes them with `extends` in its own `tenavu/errors.yaml` (both are [`schemas/error-table.schema.json`](../schemas/error-table.schema.json)). Catalogs apply in the order named, each after the ones it extends and only once, at its first position in a depth-first walk, a cycle being an error, and the application's file last; a later row with the same key replaces the earlier one whole. A file that is named and cannot be loaded, or is not valid, stops the deployment.

```yaml
tenavu_errors: 1
extends: [acme-errors]
rows:
  "ORDERS:NOT_FOUND": { status: 404, slug: order-not-found, title: Order not found, detail: No order has this number., code: ORD-404 }
  "429": { status: 503, slug: upstream-unavailable, code: GEN-429 }
  "ANY": { status: 500, slug: internal, code: GEN-500 }
```

**Default details**, by slug, for a row that gives none.

| slug | `detail` |
|---|---|
| `invalid-request` | The request is not valid. Check it against the API's definition. |
| `internal` | The application could not complete the request. Report it with the correlationId. |
| `upstream-error` | A system this API depends on failed. |
| `upstream-unavailable` | A system this API depends on is not available. Try again later. |
| `upstream-timeout` | A system this API depends on did not answer in time. |
| any other, a company's or an application's own included | The request was not completed: the status and the title say why. |

**In the log.** One event for each handled failure, with `tenavu.trace_point: error` and its fields (section 1, trace points), ERROR for a status from 500 and WARN below it, plus `tenavu.problem.type` and, for a flow that answers over HTTP, `http.response.status_code`; with no HTTP response (a queue consumer) the level still comes from the status the table gives. A failure handled in a referenced flow and again in the flow that called it is one event. The error connector's configuration says which of the two cases below the application is in, and it NEVER writes the minimal event when the logger writes this one; how it does both is the connector's own. No `exception.stacktrace`, because it is written at ERROR or WARN (the floor).

- **With the logger**, the logger writes the event, from the problem the application passes it, and adds `exception.message` (the real description, masked, left out for an error that repeats data), `tenavu.problem.code`, `tenavu.problem.origin`, `tenavu.problem.causes` (the body's `causes`, with `tenavu.problem.causes_omitted`) and `tenavu.upstream.body`. The `type` and `status` of a cause are not masked.
- **Without the logger**, the error connector writes a minimal event: the envelope, `error.type`, the failing processor's location, `tenavu.problem.type`, `tenavu.problem.code` and the status as above. No message, no causes, no body, no database codes.
- **`tenavu.upstream.body`** is the body of the called system's error response, a string: only on `error`, only for a textual, JSON or XML media type, read only when it is repeatable or already in memory, and NEVER for an error that repeats data. A composite error has none: its routes received their own responses. A JSON body is masked as `tenavu.payload` is and written back as text; other text as a value outside `content` and `payload`. It is then cut to its first 2000 Unicode code points followed by `...`. It is the one body written above DEBUG, and it NEVER goes into the response; the rule that nothing at INFO reads the payload is not changed, because this event is at WARN or ERROR and reads the error's response. A masked one is recorded in `tenavu.masked_fields` as `tenavu.upstream.body`.

## 4. Audit event

What every audit event holds. How the application gives each value, and what a connector does when it writes none, belongs to `tenavu-audit`.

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

- Required: `tenavu.audit.client.id`, `tenavu.audit.action`, `tenavu.audit.resource.type` and `tenavu.outcome`; optional: `tenavu.audit.resource.id`, `tenavu.business.key` (given by the application: the connectors share no memory) and `user.id`. When no client is identified (for example a `denied` before authentication), `tenavu.audit.client.id` is the reserved value `anonymous`.
- Severity: always `INFO` (`severity_number` 9), whatever the outcome; a query tells a refusal by `tenavu.outcome`.
- Fields: an audit event holds only the fields the audit branch of `schemas/log-event.schema.json` lists (those of this section and the envelope of an event), and nothing else: no `tenavu.content`, no trace point, no attribute of the application's own.
- Names: `tenavu.audit.action` and `tenavu.audit.resource.type` are normalised as `tenavu.process.stage` is (section 1, process stage): `UPDATE` becomes `update`, `Purchase Order` `purchase_order`. `tenavu.outcome` is exactly one of its three values. When a name is empty after normalising, or masking would change it, or the outcome is none of the three, there is no audit event: a connector NEVER makes one up, and writes no `redacted` in its place.
- `body` is the application's message, masked like any value outside `content` and `payload` and then cut as `exception.message` is. When the application gives none, or one that is empty once U+0009, U+000A, U+000C, U+000D and U+0020 are trimmed from both ends, it is the action and the resource type as the event holds them, with one space between (`update order`), not masked again and cut the same way.
- `tenavu.audit.resource.id` follows the value rule and the data rule of the business key (section 1): a record's identifier is written whole or left out, never masked in part, so that two records are never joined. `tenavu.business.key` follows the same two rules.
- An empty client id is no client: `anonymous`.
- Actor: the client application (`tenavu.audit.client.id`); `user.id` only when the token carries an end user. The `client_secret` NEVER appears (floor).
- `user.id` is class `personal`. In a log event it is always `[REDACTED]` (section 2); the audit connector's configuration may release it in an audit event. A released value passes the floor detectors only, no neutral or pack detector, so that an e-mail used as a user id stays readable.
- `tenavu.outcome`: `success`, `failure` or `denied`. Goes through the `tenavu.audit` logger.
- Business events from `audit-logging-lib` become trace points and fields of the log event; only domain events keep an `otel.event.name` of the application's own:

| `audit-logging-lib` | tenavu |
|---|---|
| `processStage` | `tenavu.process.stage`, normalised (`CARD_AUTHORISATION` → `card_authorisation`; section 1, process stage) |
| `integrationType` `REST_API` | `server.*` |
| `integrationType` `REST_CLIENT`, `EXTERNAL_API` | `client.*`, with `server.service.name` |
| `integrationType` `MESSAGE_QUEUE` | `consumer.*` with `messaging.system.name` for a message received; `producer.send` for one sent |
| `integrationType` `SCHEDULER` | `consumer.*` with `tenavu.trigger: timer` |
| `integrationType` `EMAIL` | `consumer.*` with `tenavu.trigger: email` for a message received; `client.*` with `tenavu.connector: email` for one sent |
| `FLOW_START`, `REQUEST_RECEIVED`, `CALLBACK_RECEIVED` | `server.start` (or `consumer.start`, by what started the flow) |
| `FLOW_END`, `REQUEST_COMPLETED`, `CALLBACK_PROCESSED`, `CALLBACK_END` | `server.end` (or `consumer.end`) |
| `MESSAGE_RECEIVED`, `MESSAGE_PROCESSED` | `consumer.start`, `consumer.end` |
| `MESSAGE_PUBLISHED` | `producer.send` |
| `FLOW_ERROR`, `ASYNC_ERROR` (`buildFlowError`, `buildAsyncError`) | `error`: its own fields of the failing processor (`code.file.path`, `code.line.number`, `tenavu.component.path`) replace `step`; `errorType` becomes `error.type` and `errorMessage` `exception.message` |
| `RECORD_FETCHED`, `RECORD_SKIPPED` and other domain events | `internal` with the application's `otel.event.name` (`orders.record_skipped`) |
| `outcome` | `tenavu.outcome`: `SUCCESS` and `NO_ERRORS` → `success`, `ERROR` → `failure`, `PARTIAL` and `ERRORS_FOUND` → `partial`, `NOT_FOUND` → `not_found`, `SKIPPED` → `skipped` |

  `CompositeErrors` (errors inside a Salesforce composite response with status 200) is not the logger's: finding them means reading the response body. It belongs to the error connector, as the outcome `partial`.

## 5. Versioning

- **SemVer of the contract**, independent of the connectors. Major: a field removed or renamed, a meaning changed, a default loosened. Minor: an optional field, a slug, a detector or a pack added. Patch: text only. A consumer validates an event with the schema of the version in its `tenavu.contract.version`: an older schema rejects a `tenavu.*` or `otel.*` field added in a later minor. Policy and pack files carry only a format number (`tenavu_policy`, `tenavu_pack`), which changes only in a major, so validate them with the schema of the contract version the connector implements.
- The debug session (section 1) is a minor addition: its field `tenavu.debug_session` is optional, and an application that sets none of its properties never writes it, so a consumer of an older minor sees no change. While the contract is a draft of 1.0 it is part of 1.0, and so is the reservation of the logger category `debug`, a change of meaning accepted while 1.0 is a draft.
- Every event carries `tenavu.contract.version` (major.minor). Each connector embeds a copy of the schema of the version it implements and tests its own events against it; there is no runtime dependency.
- Schemas are published at a stable URL per tag of this repository.
