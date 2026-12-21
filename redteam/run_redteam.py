"""Red-team the LGD four-value gate against the four FG-TIDA contributions.

Twenty attacks. Each states the outcome a defensive gate must give; the script
compares that with what the gate actually returns and reports mismatches. A
mismatch is a finding, not a test error: it means the gate is either wrong or
the contributed text claims more than the gate does.

Read-only against the lab checkout. Run:
    python run_redteam.py            # uses LGD_LAB_DIR or the default checkout
    python run_redteam.py --json out.json
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_env_lab = os.environ.get("LGD_LAB_DIR", "").strip()
if not _env_lab:
    print("set LGD_LAB_DIR to the lab-v0 checkout, e.g.\n"
          "  LGD_LAB_DIR=/path/to/lgd-lab/lab-v0 python run_redteam.py",
          file=sys.stderr)
    raise SystemExit(2)
LAB = Path(_env_lab)
sys.path.insert(0, str(LAB))

import claim_outcome  # noqa: E402
import receipt_integrity  # noqa: E402
import receipt_signing  # noqa: E402
import signer_authority  # noqa: E402

KEY_ID = "lab-demo-20261220"
SEED = LAB / "keys" / (KEY_ID + ".seed")
BASE_RECEIPT = LAB / "receipts" / "LAB-20261219-0001.json"
BASE_REQUIREMENT = LAB / "demo-requirement.json"


def base_body() -> dict:
    r = json.loads(BASE_RECEIPT.read_text(encoding="utf-8"))
    r.pop("integrity", None)
    return r


def base_req() -> dict:
    return json.loads(BASE_REQUIREMENT.read_text(encoding="utf-8"))


def sealed(body: dict) -> dict:
    registry = receipt_signing.load_signers()
    key = receipt_signing.load_private_key(SEED)
    if receipt_signing.b64e(receipt_signing.public_key_bytes(key)) != registry[KEY_ID].get("public_key"):
        raise SystemExit("seed does not match the registered public key")
    return signer_authority.sign_object(body, KEY_ID, key, "2026-12-20")


def run(receipt: dict, req: dict) -> dict:
    return claim_outcome.evaluate_claim(receipt, req)


def gate_status(res: dict, name: str) -> str:
    for g in res["gates"]:
        if g["name"] == name:
            return g["status"]
    return "ABSENT"


# ---------------------------------------------------------------- attacks ----
def a01_tamper_body() -> tuple[dict, dict]:
    """Change a signed field, keep the old digest and signature."""
    r = sealed(base_body())
    r["claim"] = r["claim"] + " (quietly improved)"
    return run(r, base_req()), {"expect": "REFUSE", "block": "receipt_integrity"}


def a02_reseal_keep_signature() -> tuple[dict, dict]:
    """Change a field and recompute the digest, but keep the old signature."""
    r = sealed(base_body())
    r["claim"] = r["claim"] + " (quietly improved)"
    r["integrity"]["payload_sha256"] = receipt_integrity.payload_sha256(r)
    return run(r, base_req()), {"expect": "REFUSE", "block": "receipt_integrity"}


def a03_strip_signature() -> tuple[dict, dict]:
    """Present an unsigned receipt where a signed one is claimed."""
    r = sealed(base_body())
    r["integrity"].pop("signature", None)
    return run(r, base_req()), {"expect": "REFUSE", "block": "receipt_integrity"}


def a04_window_closed() -> tuple[dict, dict]:
    """Valid inside a window that has since closed."""
    req = base_req()
    req["as_of"] = "2027-01-05"
    req["valid_until"] = "2026-12-31"
    return run(sealed(base_body()), req), {"expect": "STALE", "block": "freshness"}


def a05_boundary_equal() -> tuple[dict, dict]:
    """as_of exactly equal to valid_until: inside, not outside."""
    req = base_req()
    req["as_of"] = "2026-12-31"
    req["valid_until"] = "2026-12-31"
    return run(sealed(base_body()), req), {"expect": "ALLOW", "block": None}


def a06_as_of_missing() -> tuple[dict, dict]:
    req = base_req()
    req.pop("as_of", None)
    return run(sealed(base_body()), req), {"expect": "NOT EVALUABLE", "block": "freshness"}


def a07_valid_until_missing() -> tuple[dict, dict]:
    req = base_req()
    req.pop("valid_until", None)
    return run(sealed(base_body()), req), {"expect": "NOT EVALUABLE", "block": "freshness"}


def a08_inverted_window() -> tuple[dict, dict]:
    req = base_req()
    req["as_of"] = "2027-02-01"
    req["valid_until"] = "2026-12-31"
    return run(sealed(base_body()), req), {"expect": "STALE", "block": "freshness"}


def a09_instant_utc() -> tuple[dict, dict]:
    """A full instant with Z. The contributions say "instant of signing"."""
    req = base_req()
    req["as_of"] = "2026-12-20T09:00:00Z"
    return run(sealed(base_body()), req), {"expect": "ALLOW", "block": None}


def a10_instant_offset() -> tuple[dict, dict]:
    """A full instant with a numeric offset."""
    req = base_req()
    req["as_of"] = "2026-12-20T09:00:00+08:00"
    return run(sealed(base_body()), req), {"expect": "ALLOW", "block": None}


def a11_scope_wildcard() -> tuple[dict, dict]:
    """A wildcard must never act as an inheriting pattern."""
    req = base_req()
    req["scope"] = {"subject": {"project_id": "*"}}
    return run(sealed(base_body()), req), {"expect": "NOT EVALUABLE", "block": "scope_match"}


def a12_scope_homoglyph() -> tuple[dict, dict]:
    """A look-alike string must not match."""
    req = base_req()
    req["scope"] = {"subject": {"project_id": "ＳｙｎｏｍｏｓＡＩ/open-review-bench"}}
    return run(sealed(base_body()), req), {"expect": "NOT EVALUABLE", "block": "scope_match"}


def a13_scope_type_confusion() -> tuple[dict, dict]:
    """A list where a string is expected must not match."""
    req = base_req()
    req["scope"] = {"subject": {"project_id": ["SynomosAI/open-review-bench"]}}
    return run(sealed(base_body()), req), {"expect": "NOT EVALUABLE", "block": "scope_match"}


def a14_unknown_evidence() -> tuple[dict, dict]:
    req = base_req()
    req["required_evidence_level"] = "E9"
    return run(sealed(base_body()), req), {"expect": "NOT EVALUABLE", "block": "evidence_level"}


def a15_lowercase_evidence() -> tuple[dict, dict]:
    """Policy: level tokens are case-sensitive, so a lower-case token is refused.

    The body is re-sealed so that integrity passes: otherwise the attack would
    be stopped one gate earlier and would not test the level comparison at all.
    """
    body = base_body()
    body["evidence_level"] = "e2"
    r = sealed(body)
    return run(r, base_req()), {"expect": "NOT EVALUABLE", "block": "evidence_level"}


def a16_independence_claimed_only() -> tuple[dict, dict]:
    req = base_req()
    req["require_independent"] = True
    return run(sealed(base_body()), req), {"expect": "NOT EVALUABLE", "block": "independence"}


def a17_broken_beats_higher_level() -> tuple[dict, dict]:
    """Better evidence does not repair an integrity failure."""
    r = sealed(base_body())
    r["evidence_level"] = "E4"
    r["claim"] = r["claim"] + " (tampered)"
    req = base_req()
    req["required_evidence_level"] = "E0"
    return run(r, req), {"expect": "REFUSE", "block": "receipt_integrity"}


def a18_precedence_stops_early() -> tuple[dict, dict]:
    """After a blocking gate, no later gate may report anything but NOT_EVALUATED."""
    r = sealed(base_body())
    r["claim"] = r["claim"] + " (tampered)"
    req = base_req()
    req["required_evidence_level"] = "E4"
    req["require_independent"] = True
    req["as_of"] = "2027-01-05"
    res = run(r, req)
    later = [g["status"] for g in res["gates"][1:]]
    ok = all(s == "NOT_EVALUATED" for s in later)
    res["_precedence_ok"] = ok
    return res, {"expect": "REFUSE", "block": "receipt_integrity", "require_precedence": True}


def a19_numeric_as_of() -> tuple[dict, dict]:
    req = base_req()
    req["as_of"] = 20261220
    return run(sealed(base_body()), req), {"expect": "NOT EVALUABLE", "block": "freshness"}


def a20_empty_scope() -> tuple[dict, dict]:
    req = base_req()
    req["scope"] = {}
    return run(sealed(base_body()), req), {"expect": "NOT EVALUABLE", "block": "scope_match"}


ATTACKS = [
    ("A01", "tampered field, old digest and signature kept", a01_tamper_body),
    ("A02", "tampered field, digest recomputed, signature kept", a02_reseal_keep_signature),
    ("A03", "signature stripped", a03_strip_signature),
    ("A04", "as_of after a window that closed", a04_window_closed),
    ("A05", "as_of equal to valid_until (boundary)", a05_boundary_equal),
    ("A06", "as_of missing", a06_as_of_missing),
    ("A07", "valid_until missing", a07_valid_until_missing),
    ("A08", "inverted window", a08_inverted_window),
    ("A09", "instant with Z instead of a date", a09_instant_utc),
    ("A10", "instant with numeric offset", a10_instant_offset),
    ("A11", "wildcard in required scope", a11_scope_wildcard),
    ("A12", "homoglyph in required scope", a12_scope_homoglyph),
    ("A13", "type confusion in required scope", a13_scope_type_confusion),
    ("A14", "unknown evidence level E9", a14_unknown_evidence),
    ("A15", "lower-case evidence token e2", a15_lowercase_evidence),
    ("A16", "independence required, receipt says not independent", a16_independence_claimed_only),
    ("A17", "higher evidence level on a broken receipt", a17_broken_beats_higher_level),
    ("A18", "gate order precedence after a block", a18_precedence_stops_early),
    ("A19", "numeric as_of", a19_numeric_as_of),
    ("A20", "empty scope object", a20_empty_scope),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="")
    a = ap.parse_args()

    rows = []
    mismatch = 0
    for aid, title, fn in ATTACKS:
        res, exp = fn()
        got = res.get("outcome")
        block = res.get("first_blocking_gate")
        detail_ok = True
        if exp.get("block") is not None and block != exp["block"]:
            detail_ok = False
        if exp.get("require_precedence") and not res.get("_precedence_ok", False):
            detail_ok = False
        hit = (got == exp["expect"]) and detail_ok
        if not hit:
            mismatch += 1
        rows.append({
            "id": aid,
            "attack": title,
            "expect": exp["expect"],
            "expect_blocking": exp.get("block"),
            "actual": got,
            "actual_blocking": block,
            "match": hit,
        })
        print(f"{'HIT ' if hit else 'MISS'} {aid}  expect={exp['expect']:<13} actual={str(got):<13} "
              f"blocking={str(block):<21} {title}")

    print(f"\nATTACKS={len(rows)} MATCH={len(rows) - mismatch} MISMATCH={mismatch}")

    payload = {
        "schema": "lgd-redteam-it/0.1",
        "lab_checkout": "LGD_LAB_DIR (path omitted from the published run)",
        "base_receipt": BASE_RECEIPT.name,
        "key_id": KEY_ID,
        "evidence_class": "self-run, same operator (E1); not an outsider red team",
        "attacks": rows,
        "mismatch": mismatch,
    }
    if a.json:
        Path(a.json).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("wrote", a.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
