"""Self-check of this repository: schemas, documentation examples and conformance vectors.

Run from the repository root:
    uv run --with jsonschema --with pyyaml python scripts/check.py
"""
import glob, json, re, sys
from datetime import datetime
from urllib.parse import unquote
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator as V

root = Path(__file__).resolve().parent.parent
bad = 0


def fail(msg):
    global bad
    bad += 1
    print("FAIL", msg)


schemas = {p.name.removesuffix(".schema.json"): json.loads(p.read_text()) for p in (root / "schemas").glob("*.schema.json")}
for name, s in schemas.items():
    try:
        V.check_schema(s)
    except Exception as e:  # noqa: BLE001
        fail(f"schema {name}: {e}")

# Examples in docs/contract.md, in the order they appear: log event, end with a summary, extra line of a
# debug session, policy, pack, problem, error table, audit event.
blocks = re.findall(r"```(json|yaml)\n(.*?)```", (root / "docs" / "contract.md").read_text(), re.S)
docs = [json.loads(b) if k == "json" else yaml.safe_load(b) for k, b in blocks]
if len(docs) != 8:
    fail(f"docs/contract.md has {len(docs)} examples, expected 8")
for kind, doc in zip(["log-event", "log-event", "log-event", "policy", "pack", "problem", "error-table", "log-event"], docs):
    errs = list(V(schemas[kind]).iter_errors(doc))
    if errs:
        fail(f"docs/contract.md example for {kind}: {errs[0].message[:120]}")

# A duration is accepted only on the end of a call or of a flow, as a whole number from zero.
call_end = dict(docs[0], **{"tenavu.trace_point": "client.end", "tenavu.duration_ms": 12}) if docs else {}
no_point = {k: v for k, v in call_end.items() if k != "tenavu.trace_point"}
cases = [(f"on {tp}", dict(call_end, **{"tenavu.trace_point": tp}), True)
         for tp in ["client.end", "producer.send", "server.end", "consumer.end"]]
cases += [(f"on {tp}", dict(call_end, **{"tenavu.trace_point": tp}), False)
          for tp in ["server.start", "consumer.start", "client.start", "internal", "error"]]
cases += [
    ("without a trace point", no_point, False),
    ("negative", dict(call_end, **{"tenavu.duration_ms": -1}), False),
    ("not whole", dict(call_end, **{"tenavu.duration_ms": 1.5}), False),
]
for label, event, valid in cases:
    if V(schemas["log-event"]).is_valid(event) != valid:
        fail(f"tenavu.duration_ms {label}: expected {'valid' if valid else 'invalid'}")

# An audit event is INFO, its names are lowercase snake_case as a process stage, and an empty resource id is left out.
audit = docs[7] if len(docs) == 8 else {}
for label, extra, valid in [
    ("with a digit first in the action", {"tenavu.audit.action": "3ds_check"}, True),
    ("at WARN", {"severity_text": "WARN", "severity_number": 13}, False),
    ("with an action not normalised", {"tenavu.audit.action": "UPDATE"}, False),
    ("with a doubled underscore", {"tenavu.audit.resource.type": "purchase__order"}, False),
    ("with an empty resource id", {"tenavu.audit.resource.id": ""}, False),
    ("with content", {"tenavu.content": {"a": 1}}, False),
    ("with an attribute of the application's own", {"com.acme.reason": "x"}, False),
    ("with a trace point", {"tenavu.trace_point": "internal"}, False),
]:
    if V(schemas["log-event"]).is_valid(dict(audit, **extra)) != valid:
        fail(f"audit event {label}: expected {'valid' if valid else 'invalid'}")

# The trace points of 1.0 draft before 2026-12-04 are gone, and the fields a trace point fills are typed.
for label, extra, valid in [
    ("old trace point", {"tenavu.trace_point": "START"}, False),
    ("api layer", {"tenavu.api.layer": "process"}, True),
    ("api layer in another case", {"tenavu.api.layer": "Process"}, False),
    ("business key", {"tenavu.business.key": "ORD-1"}, True),
    ("empty business key", {"tenavu.business.key": ""}, False),
    ("numeric business key", {"tenavu.business.key": 1}, False),
    ("category of a failed flow", {"tenavu.trace_point": "server.end", "tenavu.outcome": "failure", "tenavu.outcome_category": "technical"}, True),
    ("category of a success", {"tenavu.trace_point": "server.end", "tenavu.outcome": "success", "tenavu.outcome_category": "business"}, False),
    ("category without an outcome", {"tenavu.trace_point": "server.end", "tenavu.outcome_category": "business"}, False),
    ("category on server.start", {"tenavu.trace_point": "server.start", "tenavu.outcome": "failure", "tenavu.outcome_category": "business"}, False),
    ("trigger", {"tenavu.trigger": "timer"}, True),
    ("unknown trigger", {"tenavu.trigger": "cron"}, False),
    ("connector", {"tenavu.connector": "anypoint-mq"}, True),
    ("connector in capitals", {"tenavu.connector": "HTTP"}, False),
    ("media type with parameters", {"tenavu.media_type": "application/json; charset=UTF-8"}, False),
    ("empty client id", {"tenavu.client.id": ""}, False),
    ("call location", {"tenavu.trace_point": "client.start", "tenavu.connector": "http", "tenavu.component.path": "orders-flow/processors/2/processors/0",
                       "code.file.path": "orders.xml", "code.line.number": 40}, True),
    ("error location", {"tenavu.trace_point": "error", "tenavu.component.path": "orders-flow/processors/3",
                        "code.file.path": "orders.xml", "code.line.number": 25}, True),
    ("line number as text", {"code.line.number": "25"}, False),
    ("body size as text", {"http.request.body.size": "412"}, False),
    ("negative body size", {"http.response.body.size": -1}, False),
    ("message of 503 code points", {"exception.message": "a" * 500 + "..."}, True),
    ("message of 504 code points", {"exception.message": "a" * 501 + "..."}, False),
    ("wildcard media type", {"tenavu.media_type": "*/*"}, False),
    ("db call", {"tenavu.trace_point": "client.end", "tenavu.connector": "db", "db.operation.name": "insert",
                 "db.response.status_code": "23505", "tenavu.db.vendor_code": 23505}, True),
    ("vendor code 0", {"tenavu.db.vendor_code": 0}, False),
    ("vendor code as text", {"tenavu.db.vendor_code": "23505"}, False),
    ("SQLSTATE as a number", {"db.response.status_code": 23505}, False),
    ("negative affected rows", {"tenavu.db.affected_rows": -1}, False),
    ("statement text at DEBUG", {"severity_text": "DEBUG", "severity_number": 5, "db.query.text": "SELECT 1"}, False),
    ("soap fault", {"rpc.system.name": "soap", "rpc.status_code": "Sender", "tenavu.soap.fault.subcode": "InvalidCustomer"}, True),
    ("redelivered as text", {"tenavu.messaging.redelivered": "true"}, False),
    ("delivery count 0", {"tenavu.messaging.delivery_count": 0}, False),
    ("file size as text", {"file.size": "1024"}, False),
    ("file name at INFO", {"file.name": "customer-jane.txt"}, False),
    ("file path at WARN", {"severity_text": "WARN", "severity_number": 13, "file.path": "/data/in/a.txt"}, False),
    ("file directory at INFO", {"file.directory": "/data/in"}, False),
    ("file name at DEBUG", {"severity_text": "DEBUG", "severity_number": 5, "file.name": "a.txt"}, True),
    ("message of a DB error", {"tenavu.trace_point": "error", "error.type": "DB:QUERY_EXECUTION", "exception.message": "x"}, False),
    ("message of a SOAP fault", {"tenavu.trace_point": "error", "error.type": "WSC:SOAP_FAULT", "exception.message": "x"}, False),
    ("message of another WSC error", {"tenavu.trace_point": "error", "error.type": "WSC:CONNECTIVITY", "exception.message": "x"}, True),
    ("DB error without a message", {"tenavu.trace_point": "error", "error.type": "DB:QUERY_EXECUTION"}, True),
    ("stack trace of a DB error", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "error",
                                   "error.type": "DB:QUERY_EXECUTION", "exception.stacktrace": "x"}, False),
    ("stack trace of a SOAP fault", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "error",
                                     "error.type": "WSC:SOAP_FAULT", "exception.stacktrace": "x"}, False),
    ("stack trace of another error", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "error",
                                      "error.type": "HTTP:NOT_FOUND", "exception.stacktrace": "x"}, True),
    ("extra line of a debug session", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.debug_session": True}, True),
    ("extra line on client.end", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "client.end",
                                  "tenavu.connector": "http", "tenavu.debug_session": True, "tenavu.payload": {"a": 1}}, True),
    ("extra line on error", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "error",
                             "error.type": "HTTP:NOT_FOUND", "exception.stacktrace": "x", "tenavu.debug_session": True}, True),
    ("extra line at INFO", {"tenavu.debug_session": True}, False),
    ("extra line at TRACE", {"severity_text": "TRACE", "severity_number": 1, "tenavu.debug_session": True}, False),
    ("extra line on internal", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "internal", "tenavu.debug_session": True}, False),
    ("extra line on producer.send", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "producer.send", "tenavu.debug_session": True}, False),
    ("extra line of a DB error event", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "error",
                                        "error.type": "DB:QUERY_EXECUTION", "tenavu.debug_session": True}, False),
    ("extra line of a SOAP fault event", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "error",
                                          "error.type": "WSC:SOAP_FAULT", "tenavu.debug_session": True}, False),
    ("extra line of a failed DB client.end without a payload", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "client.end",
                                                                "tenavu.connector": "db", "error.type": "DB:QUERY_EXECUTION", "tenavu.debug_session": True}, True),
    ("extra line of another WSC error", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "error",
                                         "error.type": "WSC:CONNECTIVITY", "tenavu.debug_session": True}, True),
    ("extra line of an audit event", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "server.start",
                                      "otel.event.name": "tenavu.audit", "tenavu.audit.client.id": "a", "tenavu.audit.action": "x",
                                      "tenavu.audit.resource.type": "y", "tenavu.outcome": "success", "tenavu.debug_session": True}, False),
    ("db client.start with a payload, not an extra line", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "client.start",
                                                           "tenavu.connector": "db", "tenavu.payload": {"a": 1}}, True),
    ("db client.end with a payload, not an extra line", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "client.end",
                                                         "tenavu.connector": "db", "tenavu.payload": {"a": 1}}, True),
    ("extra line of a db client.end with a payload", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "client.end",
                                                      "tenavu.connector": "db", "tenavu.payload": {"a": 1}, "tenavu.debug_session": True}, False),
    ("extra line of a db client.start with a payload", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "client.start",
                                                        "tenavu.connector": "db", "tenavu.payload": {"a": 1}, "tenavu.debug_session": True}, False),
    ("extra line of a client.end with a payload and no connector", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "client.end",
                                                                   "tenavu.payload": {"a": 1}, "tenavu.debug_session": True}, False),
    ("extra line of an http client.end with a payload", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "client.end",
                                                         "tenavu.connector": "http", "tenavu.payload": {"a": 1}, "tenavu.debug_session": True}, True),
    ("extra line of a failed http client.end with a payload", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "client.end",
                                                              "tenavu.connector": "http", "error.type": "HTTP:NOT_FOUND", "tenavu.payload": {"a": 1},
                                                              "tenavu.debug_session": True}, False),
    ("extra line of a failed http client.end with headers", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "client.end",
                                                             "tenavu.connector": "http", "error.type": "HTTP:NOT_FOUND",
                                                             "http.response.header.content-type": ["text/plain"], "tenavu.debug_session": True}, True),
    ("extra line of a server.end with a payload", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "server.end",
                                                   "tenavu.payload": {"a": 1}, "tenavu.debug_session": True}, True),
    ("http client.end with a payload", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "client.end",
                                        "tenavu.connector": "http", "tenavu.payload": {"a": 1}}, True),
    ("db client.end without a payload", {"tenavu.trace_point": "client.end", "tenavu.connector": "db"}, True),
    ("extra line of an event named like an audit one", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.trace_point": "server.start",
                                                       "otel.event.name": "tenavu.auditor_seen", "tenavu.debug_session": True}, True),
    ("debug session false", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.debug_session": False}, False),
    ("debug session as text", {"severity_text": "DEBUG", "severity_number": 5, "tenavu.debug_session": "true"}, False),
    ("message of a DB error on client.end", {"tenavu.trace_point": "client.end", "error.type": "DB:QUERY_EXECUTION", "exception.message": "x"}, True),
]:
    if V(schemas["log-event"]).is_valid(dict(docs[0], **extra) if docs else {}) != valid:
        fail(f"trace point field {label}: expected {'valid' if valid else 'invalid'}")

# The extra line of a debug session (the example of section 1) has a trace point; without it, or with a summary, it is rejected.
extra = docs[2] if len(docs) > 2 else {}
for label, event in [("without a trace point", {k: v for k, v in extra.items() if k != "tenavu.trace_point"}),
                     ("with a summary", dict(extra, **{"tenavu.trace_point": "server.end", "tenavu.summary": {"stages": ["a"]}}))]:
    if V(schemas["log-event"]).is_valid(event):
        fail(f"extra line of a debug session {label}: expected invalid")

# A summary is accepted only on the end of a flow, with nothing outside its shape.
end = docs[1] if len(docs) > 1 else {}
summary = end.get("tenavu.summary", {})
for label, event, valid in [
    ("on consumer.end", dict(end, **{"tenavu.trace_point": "consumer.end"}), True),
    ("on client.end", dict(docs[0] if docs else {}, **{"tenavu.trace_point": "client.end", "tenavu.summary": summary}), False),
    ("on internal", dict(docs[0] if docs else {}, **{"tenavu.trace_point": "internal", "tenavu.summary": summary}), False),
    ("on an extra line of a debug session", dict(end, **{"severity_text": "DEBUG", "severity_number": 5, "tenavu.debug_session": True}), False),
    ("without a trace point", {k: v for k, v in end.items() if k not in ("tenavu.trace_point", "tenavu.duration_ms", "tenavu.outcome_category")}, False),
    *[(label, dict(end, **{"tenavu.summary": value}), False) for label, value in [
        ("empty", {}),
        ("with a message", {"error": {"error.type": "MULE:EXPRESSION", "exception.message": "x"}}),
        ("with a message in a call", {"calls": [{"exception.message": "x"}]}),
        ("with a message in a cause", {"error": {"causes": [{"exception.message": "x"}]}}),
        ("with another part", {"messages": ["x"]}),
        ("with 21 stages", {"stages": ["a"] * 21}),
        ("with 21 calls", {"calls": [{"tenavu.connector": "http"}] * 21}),
        ("with 6 causes", {"error": {"causes": [{"error.type": "A:B"}] * 6}}),
        ("with a count of 0", {"calls_omitted": 0}),
        ("with an empty call", {"calls": [{}]}),
        ("with an empty cause", {"error": {"causes": [{}]}}),
        ("with an empty error", {"error": {}}),
        ("with a stage not normalised", {"stages": ["Card Authorisation"]}),
    ]],
]:
    if V(schemas["log-event"]).is_valid(event) != valid:
        fail(f"tenavu.summary {label}: expected {'valid' if valid else 'invalid'}")

# The packs shipped in packs/ validate, and the pack shown in the document is the same file.
for f in sorted((root / "packs").glob("*.yaml")):
    pk = yaml.safe_load(f.read_text())
    for e in V(schemas["pack"]).iter_errors(pk):
        fail(f"{f.name}: {e.message[:120]}")
    if pk.get("name") != f.stem or "-" in f.stem:
        fail(f"{f.name}: a shipped pack is named as its file, with no hyphen")
    if f.name == "uk.yaml" and len(docs) > 4 and docs[4] != pk:
        fail("the pack shown in docs/contract.md differs from packs/uk.yaml")
known_packs = {f.stem for f in (root / "packs").glob("*.yaml")}

# Every pattern of the detector table and of the shipped packs compiles. Python's engine is close to
# Java's for these ASCII patterns, not identical: a connector still compiles them itself.
table = re.search(r"^\| Detector \|.*?\n\n", (root / "docs" / "contract.md").read_text(), re.S | re.M).group(0)
patterns = {}
for row in table.strip().splitlines()[2:]:
    cells = re.split(r"(?<!\\)\|", row)
    for n, p in enumerate(re.findall(r"`([^`]+)`", cells[4])):
        patterns[f"{cells[1].strip(' `')}[{n}]"] = p.replace("\\|", "|")
for f in sorted((root / "packs").glob("*.yaml")):
    for det in yaml.safe_load(f.read_text()).get("detectors", []):
        patterns[det["id"]] = det["regex"]
compiled = {}
for name, p in patterns.items():
    try:
        compiled[name] = re.compile(p)
    except re.error as e:
        fail(f"pattern {name}: {e}")

# No expected output of a vector may still hold something the floor removes or replaces.
floor_names_text = re.search(r"Floor names: (.*?)\. Floor detectors", (root / "docs" / "contract.md").read_text()).group(1)


def norm(name):
    return re.sub(r"[_.\-]", "", name).lower()


floor_names = {norm(n) for n in re.findall(r"`([^`]+)`", floor_names_text)}
# Each floor name, written as it is and in camel case and with hyphens, is found by secret_assignment.
for n in re.findall(r"`([^`]+)`", floor_names_text):
    words = n.split("_")
    for form in (n, "-".join(words), words[0] + "".join(w.capitalize() for w in words[1:]), n.upper()):
        for sample in (f"{form}=x", f'"{form}": "x"', f"{form}: x", f"<{form}>x</{form}>"):
            if not any(pt.search(sample) for k, pt in compiled.items() if k.startswith("secret_assignment")):
                fail(f"secret_assignment does not find {sample!r}")
floor_patterns = [p for n, p in compiled.items() if n.split("[")[0] in ("jwt", "bearer", "basic", "pem_private_key", "secret_assignment")]
pass_text = re.search(r"every other top-level attribute, whoever fills it, except (.*?)\. These are exact keys", (root / "docs" / "contract.md").read_text()).group(1)
pass_whole = set(re.findall(r"`([^`]+)`", pass_text))


def luhn(digits):
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def holds_pan(text):
    for run in re.finditer(r"[0-9](?:[ \-\t\u00a0\u202f]?[0-9])*", text):
        groups = re.findall(r"[0-9]+", run.group(0))
        for i in range(len(groups)):
            for j in range(i + 1, len(groups) + 1):
                digits = "".join(groups[i:j])
                if 13 <= len(digits) <= 19 and luhn(digits):
                    return True
    return False


def leaks(value, where):
    if isinstance(value, dict):
        for k, v in value.items():
            if norm(k) in floor_names:
                yield f"{where}.{k}: floor name"
            yield from leaks(k, f"{where} key")
            yield from leaks(v, f"{where}.{k}")
    elif isinstance(value, list):
        for v in value:
            yield from leaks(v, f"{where}[]")
    elif isinstance(value, (str, int, float)) and not isinstance(value, bool):
        text = str(value)
        if holds_pan(text) or any(p.search(text) for p in floor_patterns):
            yield f"{where}: floor pattern"



# Reference implementations of the rules the trace point vectors pin (section 1). They check that
# each expected value follows the contract text; a connector implements them itself.
def outcome(inp):
    if "application_outcome" in inp:
        return inp["application_outcome"]
    status = inp.get("status") if inp["trace_point"] == "server.end" else None
    if isinstance(status, int) and not isinstance(status, bool) and 100 <= status <= 599:
        return "not_found" if status == 404 else "failure" if status >= 400 else "success"
    return "failure" if inp["error"] else "success"


def outcome_category(inp):
    if inp["outcome"] == "success":
        return None
    if inp.get("application_category") in ("business", "technical"):
        return inp["application_category"]
    technical = (401, 403, 407, 408, 429)
    if inp["outcome"] == "partial" and any(s >= 500 or s in technical for s in inp.get("cause_statuses", [])):
        return "technical"
    if inp["outcome"] != "failure":
        return "business"
    status = inp.get("status") if inp["trace_point"] == "server.end" else None
    if status is not None and 400 <= status <= 499 and status not in (401, 403, 407, 408, 429):
        return "business"
    return "technical"


def business_key(value):
    if isinstance(value, bool):
        value = "true" if value else "false"
    elif isinstance(value, int) or isinstance(value, float) and value.is_integer():
        value = str(int(value))
    if not isinstance(value, str):
        return None
    value = value.strip(" \t\n\r\f")
    return value if 0 < len(value) <= 128 else None


def iban_ok(text):
    text = text.replace(" ", "")
    return int("".join(str(int(c, 36)) for c in text[4:] + text[:4])) % 97 == 1


def business_key_sent(value):
    value = business_key(value)
    if value is None or "," in value or not all(" " <= c <= "~" for c in value) or holds_pan(value):
        return None
    for name, pattern in compiled.items():
        detector = name.split("[")[0]
        if detector in ("jwt", "bearer", "basic", "pem_private_key", "secret_assignment", "phone_e164", "email", "ip_address") and pattern.search(value):
            return None
        if detector == "iban" and any(iban_ok(m.group(0)) for m in pattern.finditer(value)):
            return None
    return value


def business_key_received(value):
    """A received header or property value: the value rule, and no comma (a repeated header folded into one line)."""
    value = business_key(value)
    return None if value is None or "," in value else value


def repeats_data(err):
    """An error that repeats data: a DB error, a SOAP fault, one with an SQLException, or one holding such an error."""
    return (err["type"].split(":")[0] == "DB" or err["type"] == "WSC:SOAP_FAULT"
            or "sql_state" in err or "vendor_code" in err
            or any(repeats_data(c) for c in err.get("suppressed", []) + err.get("children", [])))


def composite_response(response):
    """Which sub-requests failed and what a cause takes from one (section 3, composite responses); the table is not checked."""
    failed = [i for i in response["compositeResponse"] if not (200 <= i["httpStatusCode"] <= 299 or i["httpStatusCode"] == 304)]
    causes = []
    for item in failed[:20]:
        cause, body = {}, item.get("body")
        if isinstance(item.get("referenceId"), str) and item["referenceId"]:
            cause["referenceId"] = item["referenceId"]
        if isinstance(body, list) and body and isinstance(body[0], dict):
            code = body[0].get("errorCode")
            if isinstance(code, str) and re.fullmatch(r"[A-Za-z0-9_]{1,80}", code) and not holds_pan(code):
                cause["upstreamCode"] = code
        causes.append(cause)
    out = {"outcome": "partial" if failed else "success", "causes": causes,
           "failed_statuses": [i["httpStatusCode"] for i in failed]}
    if len(failed) > 20:
        out["causes_omitted"] = len(failed) - 20
    return out


def redact_query(query):
    pieces, masked = [], False
    for piece in query.split("&"):
        name, eq, _ = piece.partition("=")
        if eq and norm(unquote(name)) in floor_names:
            pieces.append(name + "=REDACTED")
            masked = True
        else:
            pieces.append(piece)
    return "&".join(pieces), masked


def cut_message(message):
    return message if len(message) <= 500 else message[:500] + "..."


def media_type(text):
    value = text.split(";", 1)[0].strip().lower()
    return value if re.fullmatch(r"[a-z0-9!#$&^_.+-]+/[a-z0-9!#$&^_.+-]+", value) else None


def process_stage(value):
    value = re.sub(r"[^a-z0-9]+", "_", "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in value)).strip("_")
    return value or None


SUMMARY_LOCATION = ("error.type", "tenavu.component.path", "code.file.path", "code.line.number")


def short(fields):
    """The values as given that fit their length limit; a longer string is left out, never cut."""
    return {k: v for k, v in fields.items()
            if not isinstance(v, str) or len(v) <= (256 if k in ("tenavu.component.path", "code.file.path") else 64)}


def build_summary(inp):
    """tenavu.summary before the data policy, from what one execution recorded (section 1, summary)."""
    stages, calls, out = [], [], {}
    stages_omitted = calls_omitted = 0
    previous = None
    for stage in inp.get("stages", []):
        if stage == previous:
            continue
        previous = stage
        if len(stage) <= 64 and len(stages) < 20:
            stages.append(stage)
        else:
            stages_omitted += 1
    for call in filter(None, map(short, inp.get("calls", []))):
        if len(calls) < 20:
            calls.append(call)
            continue
        calls_omitted += 1
        successful = [i for i, kept in enumerate(calls) if "error.type" not in kept]
        if "error.type" in call and successful:
            del calls[successful[-1]]
            calls.append(call)
    if stages:
        out["stages"] = stages
    if stages_omitted:
        out["stages_omitted"] = stages_omitted
    if calls:
        out["calls"] = calls
    if calls_omitted:
        out["calls_omitted"] = calls_omitted
    if "error" in inp:
        def location(error):
            return short({k: error[k] for k in SUMMARY_LOCATION if k in error})

        def children(error):
            for child in error.get("children", []):
                yield location(child)
                yield from children(child)

        error, causes = location(inp["error"]), [c for c in children(inp["error"]) if c]
        if causes:
            error["causes"] = causes[:5]
        if len(causes) > 5:
            error["causes_omitted"] = len(causes) - 5
        if error:
            out["error"] = error
    return out or None


def summary_drops(summary, drops):
    """The summary after the first `drops` size steps, those of "Size" after the stack trace."""
    out = dict(summary)

    def drop(part, gone):
        kept = [x for x in out.get(part, []) if not gone(x)]
        if len(kept) < len(out.get(part, [])):
            out[f"{part}_omitted"] = out.get(f"{part}_omitted", 0) + len(out[part]) - len(kept)
            out[part] = kept
            if not kept:
                del out[part]

    def drop_causes():
        error = dict(out.get("error", {}))
        causes = error.pop("causes", [])
        if causes:
            error["causes_omitted"] = error.get("causes_omitted", 0) + len(causes)
            out["error"] = error

    steps = [lambda: drop("stages", lambda _: True),
             lambda: drop("calls", lambda call: "error.type" not in call),
             lambda: drop("calls", lambda _: True),
             drop_causes,
             out.clear]
    for step in steps[:drops]:
        step()
    return out or None


DEBUG_WHITE = " \t\n\r\f"
DEBUG_LISTS = ("client_ids", "business_keys", "correlation_ids")


def debug_list(text):
    """One list of the debug session: trimmed, no empty entry, a repeat once, in order (section 1, debug session)."""
    values = []
    for entry in text.split(","):
        entry = entry.strip(DEBUG_WHITE)
        if entry and entry not in values:
            values.append(entry)
    return values


def debug_instant(text):
    """`YYYY-MM-DDThh:mm:ss`, a fraction of 1 to 9 digits, then Z or +hh:mm / -hh:mm within 18:00, as nanoseconds since the epoch, or None."""
    m = re.fullmatch(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]{1,9}))?(?:Z|([+-])([0-9]{2}):([0-9]{2}))", text)
    if not m:
        return None
    y, mo, d, h, mi, s = map(int, m.groups()[:6])
    nanos = int((m.group(7) or "0").ljust(9, "0"))
    offset = 0
    if m.group(8):
        hh, mm = int(m.group(9)), int(m.group(10))
        if mm > 59 or hh * 60 + mm > 18 * 60:
            return None
        offset = (hh * 3600 + mm * 60) * (1 if m.group(8) == "+" else -1)
    try:
        local = datetime(y, mo, d, h, mi, s)
    except ValueError:
        return None
    return ((local - datetime(1970, 1, 1)).days * 86400 + (local - datetime(1970, 1, 1)).seconds - offset) * 10**9 + nanos


def debug_properties(inp):
    """What the deployment does with the four properties of the debug session (limits, on and off)."""
    props, now = inp["debug_properties"], debug_instant(inp["now"])
    values = {k: debug_list(props.get(f"tenavu.debug.{k}", "")) for k in DEBUG_LISTS}
    count = sum(len(v) for v in values.values())
    text = props.get("tenavu.debug.until", "").strip(DEBUG_WHITE)
    until = debug_instant(text) if text else None
    if (text and until is None) or (count and not text) or count > 10 or (until is not None and until - now > 24 * 3600 * 10**9):
        return {"stops": True}
    return {"stops": False, "on": bool(count and until is not None and until > now), "warning": bool(count and until is not None and until <= now), "values": values}


# The parameter whose expression `#[payload]` allows the payload on an automatic client.start (section 1).
DEBUG_PAYLOAD_PARAMETER = {"http:request", "wsc:consume", "jms:publish-consume", "vm:publish-consume", "file:write", "sftp:write"}


def debug_client_start_payload(inp):
    """Whether the extra line of an automatic client.start carries the payload: the literal `#[payload]`, written, on one of those operations."""
    return {"payload": inp["operation"] in DEBUG_PAYLOAD_PARAMETER and inp.get("parameter") == "#[payload]"}


def debug_match(inp):
    """Which of the three an event matches, by exact comparison."""
    values, event = inp["debug_values"], inp["debug_event"]
    return {"matches": [name for name, key, value in (("correlation_id", "correlation_ids", event["correlation_id"]),
                                                     ("business_key", "business_keys", event.get("business_key")),
                                                     ("client_id", "client_ids", event.get("client_id")))
                        if value is not None and value in values.get(key, [])]}


def debug_line(inp):
    """Whether an extra line is written for an original: not for one written at DEBUG or TRACE, not with no field to add."""
    original = inp["debug_original"]
    return {"line": bool(original["adds"]) and not (original["written"] and original["severity"] in ("DEBUG", "TRACE"))}


DEBUG_CAP = 1000


def debug_cap(inp):
    """The cap of extra lines for each value: one count for each matched value below it, written when there is one."""
    counts, matched = dict(inp["debug_counts"]), inp["debug_matched"]
    live = [m for m in matched if counts[m] < DEBUG_CAP]
    for m in live:
        counts[m] += 1
    return {"written": bool(live), "counts": counts, "stopped": [m for m in matched if m not in live]}


def usable(status):
    return isinstance(status, int) and not isinstance(status, bool) and 100 <= status <= 599


def first_sql(err):
    """The first error holding an SQLException: itself, then what a retry gave up on, then its children."""
    if "sql_state" in err or "vendor_code" in err:
        return err
    for nested in err.get("suppressed", []) + err.get("children", []):
        found = first_sql(nested)
        if found:
            return found
    return {}


def db_codes(err):
    out = {}
    if err.get("sql_state"):
        out["db.response.status_code"] = err["sql_state"]
    if err.get("vendor_code"):
        out["tenavu.db.vendor_code"] = err["vendor_code"]
    return out


def call_fields(call):
    """The fields per connector (section 1) and exception.message on error, for one call."""
    tp, err, out = call["trace_point"], call.get("error"), {}
    if tp == "error":
        if not repeats_data(err) and "description" in err:
            out["exception.message"] = cut_message(err["description"])
        out.update(db_codes(first_sql(err)))
        return out
    if tp == "producer.send":
        # Its own row's messaging.system.name, and none of the fields per connector.
        return {"messaging.system.name": call["connector"]}
    conn, op = call.get("connector"), call.get("operation")
    if conn == "jms" and op == "consume":
        out["messaging.system.name"] = "jms"
    if conn == "wsc":
        out["rpc.system.name"] = "soap"
    if conn == "db":
        out["db.operation.name"] = op
    if tp == "client.start":
        return out
    attrs = call.get("attributes", {}) if call.get("attributes_own") else {}
    status = None
    if conn == "http":
        status = err.get("response_status") if err else attrs.get("status_code")
    elif conn == "wsc" and err:
        if "fault_code" in err:
            out["rpc.status_code"] = err["fault_code"].rsplit("}", 1)[-1]
        if "fault_subcode" in err:
            out["tenavu.soap.fault.subcode"] = err["fault_subcode"].rsplit("}", 1)[-1]
    elif conn == "wsc":
        status = attrs.get("transport_status_code")
    elif conn == "db" and err:
        out.update(db_codes(err))
    elif conn == "db" and op in ("insert", "update", "delete") and "affected_rows" in call.get("result", {}):
        out["tenavu.db.affected_rows"] = call["result"]["affected_rows"]
    elif conn == "jms" and op == "consume" and not err:
        for src, key in [("destination", "messaging.destination.name"), ("message_id", "messaging.message.id"),
                         ("redelivered", "tenavu.messaging.redelivered"), ("delivery_count", "tenavu.messaging.delivery_count")]:
            if src in attrs:
                out[key] = attrs[src]
    elif conn in ("file", "sftp") and op == "read" and not err and "size" in attrs:
        out["file.size"] = attrs["size"]
    if usable(status):
        out["http.response.status_code"] = status
    return out


def never_written(call):
    """What a call carries that its fields NEVER do: statement, DB message, fault reason and detail, user properties, path."""
    err, attrs = call.get("error", {}), call.get("attributes", {})
    values = [call.get("statement"), err.get("fault_reason"), err.get("fault_detail"), attrs.get("path")]
    values += [str(v) for v in attrs.get("user_properties", {}).values()]
    if err and repeats_data(err):
        values.append(err.get("description"))
    return [v for v in values if v]


def trace_context(value):
    m = re.fullmatch(r"00-(?!0{32})([0-9a-f]{32})-(?!0{16})([0-9a-f]{16})-[0-9a-f]{2}", value or "")
    return {"trace_id": m and m.group(1), "span_id": m and m.group(2)}


def automatic_points(operation):
    """The trace points of an automatic call, from the table of "Automatic events"."""
    prefix, element = operation.split(":")
    parts = (root / "docs" / "contract.md").read_text().split("| Connector | `client.start` and `client.end` |", 1)
    if len(parts) != 2:
        fail("docs/contract.md: the table of automatic calls is not found")
        return []
    for row in parts[1].split("\n\n", 1)[0].splitlines()[2:]:
        cells = [c.strip() for c in row.strip("|").split("|")]
        if prefix in re.findall(r"`([^`]+)`", cells[0]):
            if element in re.findall(r"`([^`]+)`", cells[1]):
                return ["client.start", "client.end"]
            return ["producer.send"] if element in re.findall(r"`([^`]+)`", cells[2]) else []
    return []


masked_paths = V(schemas["log-event"]["properties"]["tenavu.masked_fields"])
summary_schema = V({**schemas["log-event"]["properties"]["tenavu.summary"], "$defs": schemas["log-event"]["$defs"]})

vs = json.loads((root / "vectors" / "vectors.schema.json").read_text())
try:
    V.check_schema(vs)
except Exception as e:  # noqa: BLE001
    fail(f"vectors.schema.json: {e}")
ids, total = set(), 0
for f in sorted(glob.glob(str(root / "vectors" / "*" / "*.json"))):
    d = json.loads(Path(f).read_text())
    for e in V(vs).iter_errors(d):
        fail(f"{Path(f).name}: {e.message[:120]}")
    for c in d["cases"]:
        total += 1
        if c["id"] in ids:
            fail(f"duplicate case id {c['id']}")
        ids.add(c["id"])
        if d["kind"] == "composite-response":
            got, exp = composite_response(c["input"]["response"]), c["expected"]
            seen = dict(exp, causes=[{k: v for k, v in x.items() if k in ("referenceId", "upstreamCode")} for x in exp["causes"]])
            if got != seen:
                fail(f"{c['id']}: expected {seen}, the rule gives {got}")
        if d["kind"] == "trace-points":
            inp, exp, rule = c["input"], c["expected"], c["rule"]
            got = {"outcome": lambda: {"outcome": outcome(inp)},
                   "outcome_category": lambda: {"outcome_category": outcome_category(inp)},
                   "business_key": lambda: {"business_key": business_key(inp["business_key"])},
                   "business_key_sent": lambda: {"sent": business_key_sent(inp["business_key"])},
                   "business_key_received": lambda: {"adopted": business_key_received(inp["business_key"])},
                   "query": lambda: dict(zip(("query", "masked"), redact_query(inp["query"]))),
                   "message": lambda: {"message": cut_message(inp["message"])},
                   "media_type": lambda: {"media_type": media_type(inp["media_type"])},
                   "process_stage": lambda: {"process_stage": process_stage(inp["process_stage"])},
                   "call": lambda: {"fields": call_fields(inp["call"])},
                   "automatic_call": lambda: {"points": automatic_points(inp["operation"])},
                   "automatic_source": lambda: {"kind": "server" if inp["source"] == "http:listener" else "consumer"},
                   "summary": lambda: {"summary": build_summary(inp["recorded"])},
                   "summary_size": lambda: {"summary": summary_drops(inp["summary"], inp["drops"])},
                   "debug_properties": lambda: debug_properties(inp),
                   "debug_match": lambda: debug_match(inp),
                   "debug_line": lambda: debug_line(inp),
                   "debug_cap": lambda: debug_cap(inp),
                   "trace_context": lambda: trace_context(inp["traceparent"]),
                   "debug_client_start_payload": lambda: debug_client_start_payload(inp)}[rule]()
            if got != exp:
                fail(f"{c['id']}: the contract's rule gives {got}")
            if rule in ("summary", "summary_size"):
                for value in (inp.get("summary"), exp["summary"]):
                    if value is not None:
                        for e in summary_schema.iter_errors(value):
                            fail(f"{c['id']}: the schema rejects the summary: {e.message[:80]}")
            if rule == "call":
                # The expected fields fit the event schema at their trace point, and hold nothing the call never writes.
                event = dict(docs[0], **{"tenavu.trace_point": inp["call"]["trace_point"]}, **exp["fields"]) if docs else {}
                for e in V(schemas["log-event"]).iter_errors(event):
                    fail(f"{c['id']}: the schema rejects the expected fields: {e.message[:80]}")
                for secret in never_written(inp["call"]):
                    if any(secret in str(v) for v in exp["fields"].values()):
                        fail(f"{c['id']}: an expected field holds what is never written: {secret[:40]}")
            if rule == "process_stage" and exp["process_stage"] is not None:
                for e in V(schemas["log-event"]["properties"]["tenavu.process.stage"]).iter_errors(exp["process_stage"]):
                    fail(f"{c['id']}: the schema rejects the expected stage: {e.message[:80]}")
        if d["kind"] == "packs":
            # A listed company pack loads when the schema accepts it and its name has a hyphen.
            loads = "-" in c["pack"].get("name", "") and V(schemas["pack"]).is_valid(c["pack"])
            if loads != c["expected"]["loads"]:
                fail(f"{c['id']}: expected loads={c['expected']['loads']}, the schema and name rule give {loads}")
        if d["kind"] == "masking":
            for pol in [c.get("policy")] + list(c.get("policies", {}).values()):
                if pol is not None:
                    for e in V(schemas["policy"]).iter_errors(pol):
                        fail(f"{c['id']}: policy: {e.message[:120]}")
            pols = c.get("policies", {})
            for name in (c.get("policy") or {}).get("extends", []):
                if name not in pols:
                    fail(f"{c['id']}: extends {name} has no entry in policies")
            for pn, pol in pols.items():
                for name in pol.get("extends", []):
                    if name not in pols:
                        fail(f"{c['id']}: policies.{pn} extends unknown {name}")
            used, todo = set(), list((c.get("policy") or {}).get("extends", []))
            while todo:
                n = todo.pop()
                if n not in used:
                    used.add(n)
                    todo += pols.get(n, {}).get("extends", [])
            for pn in set(pols) - used:
                fail(f"{c['id']}: policies.{pn} is never extended")
            company = c.get("company_packs", {})
            for name, pk in company.items():
                for e in V(schemas["pack"]).iter_errors(pk):
                    fail(f"{c['id']}: company pack {name}: {e.message[:120]}")
                if pk.get("name") != name:
                    fail(f"{c['id']}: company pack {name} has another name")
            listed = list(c.get("packs", [])) + list((c.get("policy") or {}).get("packs", [])) + [x for pol in pols.values() for x in pol.get("packs", [])]
            for name in set(company) - set(listed):
                fail(f"{c['id']}: company pack {name} is never listed")
            for pk in listed:
                if pk not in known_packs and pk not in company:
                    fail(f"{c['id']}: unknown pack {pk}")
            for section in ("payload", "attributes"):
                if section in c["expected"] and section not in c["input"]:
                    fail(f"{c['id']}: expected.{section} without input.{section}")
            # A masked path starts at content or payload, or is the key of an input attribute.
            for path in c["expected"]["masked_fields"]:
                if not re.match(r"(content|payload)($|\.|\[)", path) and path not in c["input"].get("attributes", {}):
                    fail(f"{c['id']}: masked path {path} is not in the input")
            for e in masked_paths.iter_errors(c["expected"]["masked_fields"]):
                fail(f"{c['id']}: masked_fields does not fit the event schema: {e.message[:120]}")
            masked_summary = c["expected"].get("attributes", {}).get("tenavu.summary")
            if masked_summary is not None:
                for e in summary_schema.iter_errors(masked_summary):
                    fail(f"{c['id']}: the schema rejects the expected summary: {e.message[:80]}")
            for section in ("content", "payload"):
                for leak in leaks(c["expected"].get(section), section):
                    fail(f"{c['id']}: expected output still holds {leak}")
            for key, value in c["expected"].get("attributes", {}).items():
                if key in pass_whole:
                    continue
                if any(norm(".".join(key.split(".")[i:])) in floor_names for i in range(len(key.split(".")))):
                    fail(f"{c['id']}: expected attribute {key} has a floor name")
                for leak in [*leaks(key, f"{key} key"), *leaks(value, key)]:
                    fail(f"{c['id']}: expected output still holds {leak}")
print(f"{total} vector cases, {len(schemas)} schemas, {len(docs)} examples:", "ok" if not bad else f"{bad} problem(s)")
sys.exit(1 if bad else 0)
