"""Self-check of this repository: schemas, documentation examples and conformance vectors.

Run from the repository root:
    uv run --with jsonschema --with pyyaml python scripts/check.py
"""
import glob, json, re, sys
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
            for pk in list(c.get("packs", [])) + list((c.get("policy") or {}).get("packs", [])) + [x for pol in pols.values() for x in pol.get("packs", [])]:
                if pk not in known_packs:
                    fail(f"{c['id']}: unknown pack {pk}")
            for section in ("payload", "attributes"):
                if section in c["expected"] and section not in c["input"]:
                    fail(f"{c['id']}: expected.{section} without input.{section}")
            # A masked path starts at content or payload, or is the key of an input attribute.
            for path in c["expected"]["masked_fields"]:
                if not re.match(r"(content|payload)($|\.|\[)", path) and path not in c["input"].get("attributes", {}):
                    fail(f"{c['id']}: masked path {path} is not in the input")
print(f"{total} vector cases, {len(schemas)} schemas, {len(docs)} examples:", "ok" if not bad else f"{bad} problem(s)")
sys.exit(1 if bad else 0)
