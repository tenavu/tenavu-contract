"""Self-check of this repository: schemas, documentation examples and conformance vectors.

Run from the repository root:
    uv run --with jsonschema --with pyyaml python scripts/check.py
"""
import glob, json, re, sys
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

# Examples in docs/contract.md, in the order they appear: log event, policy, pack, problem, audit event.
blocks = re.findall(r"```(json|yaml)\n(.*?)```", (root / "docs" / "contract.md").read_text(), re.S)
docs = [json.loads(b) if k == "json" else yaml.safe_load(b) for k, b in blocks]
if len(docs) != 5:
    fail(f"docs/contract.md has {len(docs)} examples, expected 5")
for kind, doc in zip(["log-event", "policy", "pack", "problem", "log-event"], docs):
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

# The trace points of 1.0 draft before 2026-12-04 are gone, and the fields a trace point fills are typed.
for label, extra, valid in [
    ("old trace point", {"tenavu.trace_point": "START"}, False),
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
]:
    if V(schemas["log-event"]).is_valid(dict(docs[0], **extra) if docs else {}) != valid:
        fail(f"trace point field {label}: expected {'valid' if valid else 'invalid'}")

# The packs shipped in packs/ validate, and the pack shown in the document is the same file.
for f in sorted((root / "packs").glob("*.yaml")):
    pk = yaml.safe_load(f.read_text())
    for e in V(schemas["pack"]).iter_errors(pk):
        fail(f"{f.name}: {e.message[:120]}")
    if pk.get("name") != f.stem or "-" in f.stem:
        fail(f"{f.name}: a shipped pack is named as its file, with no hyphen")
    if f.name == "uk.yaml" and len(docs) > 2 and docs[2] != pk:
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
floor_patterns = [p for n, p in compiled.items() if n.split("[")[0] in ("jwt", "bearer", "basic", "pem_private_key")]
pass_text = re.search(r"every other top-level attribute, whoever fills it, except (.*?)\. These are exact keys", (root / "docs" / "contract.md").read_text()).group(1)
pass_whole = set(re.findall(r"`([^`]+)`", pass_text))


def luhn(digits):
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def holds_pan(text):
    for run in re.finditer(r"[0-9](?:[ -]?[0-9])*", text):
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



# Reference implementations of the rules the rendering and trace point vectors pin (section 1). They
# check that each expected value follows the contract text; a connector implements them itself.
TEXT_LEFT_OUT = {"timestamp", "severity_text", "severity_number", "body", "tenavu.trace_point", "tenavu.correlation_id",
                 "service.name", "service.version", "deployment.environment.name", "tenavu.contract.version",
                 "tenavu.content", "tenavu.payload"}


def escaped(ch):
    o = ord(ch)
    return o <= 0x1F or 0x7F <= o <= 0x9F or o in (0x2028, 0x2029)


def esc(text, quoted):
    out = []
    for ch in text:
        if ch == "\\":
            out.append("\\\\")
        elif ch in "\n\r\t":
            out.append({"\n": "\\n", "\r": "\\r", "\t": "\\t"}[ch])
        elif ch == '"' and quoted:
            out.append('\\"')
        elif escaped(ch):
            out.append("\\u%04X" % ord(ch))
        else:
            out.append(ch)
    return "".join(out)


def as_json(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if v is None:
        return "null"
    if isinstance(v, (int, float)):
        return json.dumps(v)
    if isinstance(v, str):
        return '"' + esc(v, True) + '"'
    if isinstance(v, list):
        return "[" + ",".join(as_json(x) for x in v) + "]"
    return "{" + ",".join(as_json(k) + ":" + as_json(x) for k, x in v.items()) + "}"


def text_value(v):
    if isinstance(v, str) and v and not any(c in ' "=' or escaped(c) for c in v):
        return v
    return as_json(v)


def render_text(event, debug):
    line = (f"{event['timestamp']} {event['severity_text']} {event.get('tenavu.trace_point', '-')} "
            f"{esc(event['body'], False)} correlation_id={text_value(event['tenavu.correlation_id'])}")
    line += "".join(f" {k}={text_value(event[k])}" for k in sorted(set(event) - TEXT_LEFT_OUT))
    lines = [line]
    if debug:
        lines += [f"    {n}={as_json(event[k])}" for k, n in (("tenavu.content", "content"), ("tenavu.payload", "payload")) if k in event]
    return lines


def outcome(inp):
    if "application_outcome" in inp:
        return inp["application_outcome"]
    status = inp.get("status") if inp["trace_point"] == "server.end" else None
    if isinstance(status, int) and not isinstance(status, bool) and 100 <= status <= 599:
        return "not_found" if status == 404 else "failure" if status >= 400 else "success"
    return "failure" if inp["error"] else "success"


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


texts = re.findall(r"```text\n(.*?)\n```", (root / "docs" / "contract.md").read_text(), re.S)
if docs and texts != render_text(docs[0], False):
    fail("the text example in docs/contract.md is not the text rendering of the log event example")

masked_paths = V(schemas["log-event"]["properties"]["tenavu.masked_fields"])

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
        if d["kind"] == "rendering":
            for e in V(schemas["log-event"]).iter_errors(c["input"]["event"]):
                fail(f"{c['id']}: event: {e.message[:120]}")
            got = render_text(c["input"]["event"], c["input"]["debug"])
            if got != c["expected"]["lines"]:
                fail(f"{c['id']}: the contract's text rendering gives {got}")
        if d["kind"] == "trace-points":
            inp, exp, rule = c["input"], c["expected"], c["rule"]
            got = {"outcome": lambda: {"outcome": outcome(inp)},
                   "query": lambda: dict(zip(("query", "masked"), redact_query(inp["query"]))),
                   "message": lambda: {"message": cut_message(inp["message"])},
                   "media_type": lambda: {"media_type": media_type(inp["media_type"])}}[rule]()
            if got != exp:
                fail(f"{c['id']}: the contract's rule gives {got}")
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
            for section in ("content", "payload"):
                for leak in leaks(c["expected"].get(section), section):
                    fail(f"{c['id']}: expected output still holds {leak}")
            for key, value in c["expected"].get("attributes", {}).items():
                if key in pass_whole:
                    continue
                if norm(key) in floor_names or norm(key.rsplit(".", 1)[-1]) in floor_names:
                    fail(f"{c['id']}: expected attribute {key} has a floor name")
                for leak in [*leaks(key, f"{key} key"), *leaks(value, key)]:
                    fail(f"{c['id']}: expected output still holds {leak}")
print(f"{total} vector cases, {len(schemas)} schemas, {len(docs)} examples:", "ok" if not bad else f"{bad} problem(s)")
sys.exit(1 if bad else 0)
