# Conformance vectors for a four-value authorization check

25 machine-readable vectors — 10 positive, 15 negative — that pin down what a
receipt-evaluating gate must answer, and what it must refuse to answer, when a
relying party asks whether a recorded result may still be relied on.

This is a **preview**. It is not a standard, not a conformance suite,
and not a certification.

## Why negative first

Interoperability in authorization fails when an invalid request is accepted, not
when a valid one is rejected. Every negative vector here is a case where a gate
that answers "valid" would be wrong, and where the wrong answer is silent:
a raised pass count, an edited claim, an upgraded evidence level, an empty scope
read as a wildcard, a missing window read as "still valid".

## The four outcomes

| Outcome | Meaning | Precedence |
|---|---|---|
| `REFUSE` | the record is not the one that was sealed, or a rule was violated | 1 |
| `NOT EVALUABLE` | something required to answer is absent or unreadable | 2 |
| `STALE` | the answer exists but the asked time is outside its window | 3 |
| `ALLOW` | every declared gate passed, for this requirement only | 4 |

`ALLOW` is not an entitlement. It says the gates named here passed; it does not
authorise an action.

## Gate order is part of the contract

```
receipt_integrity → scope_match → evidence_level → independence → freshness
```

Gates are evaluated in this fixed order and stop at the first non-PASS gate.
Every later gate must be reported `NOT_EVALUATED` — not as a second refusal.
A gate that reports two independent failures at once has changed the contract.

## Vector format

```json
{
  "id": "C1-R03",
  "kind": "negative",
  "intent": "raising the pass count after sealing is the classic invalid-accepted failure",
  "receipt_ops": [{"op": "set", "path": ["counts", "PASS"], "value": 74}],
  "requirement": { "required_evidence_level": "E2", "as_of": "2026-12-20", "valid_until": "2026-12-31" },
  "expect": {"outcome": "REFUSE", "first_blocking_gate": "receipt_integrity"}
}
```

- `receipt_ops` — `set` / `delete` applied to a copy of the base receipt. Sealing
  is deliberately not recomputed: a mutated body must fail, that is the point.
- `requirement` — what the relying party declares it needs.
- `expect` — the outcome and the first blocking gate. Later gates are checked by
  the runner, not declared per vector.

## Run it

```bash
python run_vectors.py
# 25/25 passed; writes receipt-C1-VECTORS.json
```

The runner exits non-zero on any deviation, including a changed gate order or a
later gate that was evaluated after a blocking one.

Against the published gate:

```bash
uvx --from git+https://github.com/SynomosAI/lgd-lab lgd-lab check receipt.json --requirement requirement.json
```

Browser, no install: https://synomosai.github.io/lgd-lab/

The vectors in this repository, for a runner that fetches rather than clones:

```
https://raw.githubusercontent.com/SynomosAI/lgd-conformance-vectors/main/vectors.json
```

Repository: https://github.com/SynomosAI/lgd-conformance-vectors

## What this does not show

- The run is **same-operator (E1)**. It is not an outsider rerun, and no vector
  here has been executed by an unrelated third party.
- Passing these vectors is not evidence that any implementation is correct, only
  that one gate implementation answers the way the vectors declare.
- The vectors encode one reading of the four outcomes. A different reading is a
  legitimate objection, and the place to file it is an issue, not a silent fork.

## Files

| File | What it is |
|---|---|
| `vectors.json` | the 25 vectors, with intent per vector |
| `run_vectors.py` | runner; asserts outcome, blocking gate, gate order, tail statuses |
| `receipt-C1-VECTORS.json` | last run receipt, with sha256 of the vectors and base receipt |

## Version

`lgd-lab-c1 / 2026.12.21` — first public version. The vector suite is versioned
separately from the gate; a change to any `expect` value is a new version, and
the previous file stays citable.
