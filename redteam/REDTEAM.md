# Red team: the four-value gate against the FG-TIDA contributions

Date: 2026-12-21. Operator: the same operator who wrote the gate and the
contributions. Evidence class: self-run (E1). **This is not an outsider red
team**, and it is not a certification of anything.

The purpose is narrow: find places where the contributed text claims more than
the published gate actually does, or where the gate answers in a way an
adversary can exploit. Twenty attacks are run against the lab checkout; each
declares the answer a defensive gate must give. A mismatch is a finding, not a
test error.

Run it yourself:

```bash
LGD_LAB_DIR=<lab-v0 checkout> python run_redteam.py --json out.json
```

## Result

| | baseline (v1.0 gate) | after fixes |
|---|---|---|
| attacks | 20 | 20 |
| expectation matched | 17 | **20** |
| mismatch | 3 | **0** |

Baseline run: `redteam-baseline.json`. After-fix run: `redteam-after.json`.

## The attacks

| # | Attack | Expected | Baseline | After |
|---|---|---|---|---|
| A01 | tampered field, old digest and signature kept | REFUSE / receipt_integrity | hit | hit |
| A02 | tampered field, digest recomputed, signature kept | REFUSE / receipt_integrity | hit | hit |
| A03 | signature stripped | REFUSE / receipt_integrity | hit | hit |
| A04 | `as_of` after a window that closed | STALE / freshness | hit | hit |
| A05 | `as_of` equal to `valid_until` | ALLOW | hit | hit |
| A06 | `as_of` missing | NOT EVALUABLE / freshness | hit | hit |
| A07 | `valid_until` missing | NOT EVALUABLE / freshness | hit | hit |
| A08 | inverted window | STALE / freshness | hit | hit |
| **A09** | **instant with `Z` instead of a date** | **ALLOW** | **MISS** | hit |
| **A10** | **instant with numeric offset** | **ALLOW** | **MISS** | hit |
| A11 | wildcard `*` in required scope | NOT EVALUABLE / scope_match | hit | hit |
| A12 | full-width homoglyph in required scope | NOT EVALUABLE / scope_match | hit | hit |
| A13 | list where a string is expected in scope | NOT EVALUABLE / scope_match | hit | hit |
| A14 | unknown evidence level `E9` | NOT EVALUABLE / evidence_level | hit | hit |
| A15 | lower-case evidence token `e2`, re-sealed | NOT EVALUABLE / evidence_level | miss (test bug) | hit |
| A16 | independence required, receipt says not independent | NOT EVALUABLE / independence | hit | hit |
| A17 | higher evidence level on a broken receipt | REFUSE / receipt_integrity | hit | hit |
| A18 | gate order: no later gate may report after a block | REFUSE + all later NOT_EVALUATED | hit | hit |
| A19 | numeric `as_of` | NOT EVALUABLE / freshness | hit | hit |
| A20 | empty scope object | NOT EVALUABLE / scope_match | hit | hit |

## Findings

**D1 — the gate could not accept an instant (fixed).** `as_of` was parsed with
`date.fromisoformat`, so `2026-12-20T09:00:00Z` was rejected and the answer was
NOT EVALUABLE. The contributions argue about the *instant of signing*: a gate
that only accepts calendar dates cannot produce the evidence the text points to.
The parse now accepts RFC 3339 instants (with `Z` or a numeric offset), converts
everything to UTC, and reads a bare date as midnight UTC. A naive instant is read
as UTC so that naive and aware values can never be compared silently. Anything
that is not a date or an RFC 3339 instant — including the space-separated form
`2026-12-20 09:00`, which some parsers accept leniently — returns NOT EVALUABLE
rather than being guessed at (vector C1-R27 in the suite).

**D2 — the vector suite contradicted the contributions (superseded, not
rewritten).** Vector C1-R14 asserted that an instant is NOT EVALUABLE — the same
reading D1 shows to be wrong. Under the LGD rule that a withdrawn claim must be
superseded rather than silently edited, the suite moves to
`2026.12.21-v1.1`: R14 becomes a positive vector (an instant compared in UTC),
R26 and R27 are added so that accepting instants does not degrade into accepting
arbitrary strings, and the v1.0 reading stays retrievable by tag. Totals:
27 vectors = 11 positive + 16 negative.

**D3 — one attack was built wrong, and the log says so.** A15 first changed
`evidence_level` without re-sealing, so the receipt failed integrity and the
attack never reached the evidence gate. That is a defect in the attack, not in
the gate. The run after fixing the attack construction is the one that counts;
both runs are kept so the correction is visible.

**D4 — design boundaries that no fix removes.** These are stated as limits, not
closed as holes:

- *The requirement is not authenticated.* Whoever writes the requirement chooses
  the window and the required level. The gate checks a claim against a
  requirement; it cannot tell whether the requirement itself is authoritative.
  A relying party must decide where requirements come from.
- *Integrity binds authorship of a digest, not truth.* The demo key is public
  test material. A valid signature says which registered key signed this
  payload; it says nothing about whether the measurement is right.
- *Evidence-level tokens are case-sensitive by policy.* `e2` is not `E2`; the
  gate refuses to normalise, on the principle that silent normalisation is how
  two parties come to disagree about what was checked.
- *No time-of-check versus time-of-use separation.* The gate evaluates the
  window that the requirement declares. It cannot detect a clock that is wrong
  on the signer's side; that needs an external time source, which is out of
  scope here.

**D5 — not tested, and therefore not claimed.** Cross-language JSON
canonicalisation differences (two parsers disagreeing about duplicate keys or
number forms); key rotation and revocation of the demo signer; adversarial
timing around a revocation at the exact instant of signing; and the `max_status_age`
arithmetic proposed in contribution C2, which the prototype expresses as a
window containment test rather than as `evaluated_at − status_as_of`. The
contributions say so where it matters.

## What this does not show

Passing twenty attacks is not a security proof. It shows that twenty specific
adversarial requests get the answer a defensive gate should give, on one
implementation, run by the same operator. An outsider red team is still the only
thing that could move this from E1 to E3, and none has been run.
