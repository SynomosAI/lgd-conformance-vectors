#!/usr/bin/env python3
"""Run the C1 conformance vectors against the LGD Lab four-value gate.

Usage:
    python run_vectors.py [--receipt PATH] [--vectors PATH] [--out PATH]

Exit code 0 only when every vector produced the expected outcome AND the
expected first blocking gate, and every gate after a blocking one is reported
NOT_EVALUATED. Any other result is a failure of the suite, not of the vector.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import platform
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_env_lab = os.environ.get("LGD_LAB_DIR", "").strip()
if not _env_lab:
    print("set LGD_LAB_DIR to the lab-v0 checkout, e.g.\n"
          "  LGD_LAB_DIR=/path/to/lgd-lab/lab-v0 python run_vectors.py",
          file=sys.stderr)
    raise SystemExit(2)
LAB = Path(_env_lab)
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))
from claim_outcome import GATE_ORDER, evaluate_claim  # noqa: E402


def apply_ops(receipt, ops):
    r = copy.deepcopy(receipt)
    for op in ops:
        path = op["path"]
        cur = r
        for part in path[:-1]:
            cur = cur[part]
        if op["op"] == "set":
            cur[path[-1]] = op["value"]
        elif op["op"] == "delete":
            cur.pop(path[-1], None)
        else:
            raise SystemExit("unknown op %r" % op["op"])
    return r


def sha256_of(path):
    h = hashlib.sha256()
    h.update(Path(path).read_bytes())
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--receipt", default=str(LAB / "receipts" / "LAB-20261219-0001.json"))
    ap.add_argument("--vectors", default=str(HERE / "vectors.json"))
    ap.add_argument("--out", default=str(HERE / "receipt-C1-VECTORS.json"))
    args = ap.parse_args()

    receipt = json.loads(Path(args.receipt).read_text(encoding="utf-8"))
    suite = json.loads(Path(args.vectors).read_text(encoding="utf-8"))

    rows, failures = [], []
    for v in suite["vectors"]:
        r = apply_ops(receipt, v.get("receipt_ops", []))
        got = evaluate_claim(r, v["requirement"])
        exp = v["expect"]

        ok_outcome = got["outcome"] == exp["outcome"]
        ok_gate = got["first_blocking_gate"] == exp["first_blocking_gate"]

        # gate-order contract: after a blocking gate, every later gate is NOT_EVALUATED
        names = [g["name"] for g in got["gates"]]
        order_ok = names == list(GATE_ORDER)
        tail_ok = True
        if got["first_blocking_gate"]:
            idx = names.index(got["first_blocking_gate"])
            tail_ok = all(
                g["status"] == "NOT_EVALUATED"
                for g in got["gates"][idx + 1:]
            )

        passed = ok_outcome and ok_gate and order_ok and tail_ok
        rows.append({
            "id": v["id"],
            "kind": v["kind"],
            "intent": v["intent"],
            "expected": exp,
            "observed": {
                "outcome": got["outcome"],
                "first_blocking_gate": got["first_blocking_gate"],
                "gates": [{"name": g["name"], "status": g["status"]} for g in got["gates"]],
            },
            "checks": {
                "outcome_matches": ok_outcome,
                "blocking_gate_matches": ok_gate,
                "gate_order_fixed": order_ok,
                "later_gates_not_evaluated": tail_ok,
            },
            "pass": passed,
        })
        if not passed:
            failures.append(v["id"])
        print("%-8s %-9s %-15s blocking=%-18s %s" % (
            v["id"], v["kind"], got["outcome"],
            str(got["first_blocking_gate"]), "PASS" if passed else "FAIL"))

    total = len(rows)
    passed_n = sum(1 for r in rows if r["pass"])
    receipt_out = {
        "what": "C1 conformance vector suite run (LGD Lab four-value gate)",
        "suite": suite["suite"],
        "suite_version": suite["version"],
        "when_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "base_receipt": Path(args.receipt).name,
        "base_receipt_sha256": sha256_of(args.receipt),
        "vectors_file_sha256": sha256_of(args.vectors),
        "gate_order": list(GATE_ORDER),
        "counts": {
            "total": total,
            "passed": passed_n,
            "failed": total - passed_n,
            "positive": sum(1 for r in rows if r["kind"] == "positive"),
            "negative": sum(1 for r in rows if r["kind"] == "negative"),
        },
        "failed_ids": failures,
        "result": "ALL VECTORS AS EXPECTED" if not failures else "SUITE FAILURE",
        "not_claimed": [
            "this run is same-operator (E1); it is not an outsider rerun",
            "passing these vectors is not a certification, not an accreditation, and not a conformance claim about any product",
            "the suite tests one gate implementation against declared expectations; it does not prove the expectations are the right ones",
        ],
        "rows": rows,
    }
    Path(args.out).write_text(json.dumps(receipt_out, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n%d/%d passed; wrote %s" % (passed_n, total, args.out))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
