# Fixed-cell deterministic ARF reuse (#295 / #265 / #8)

PY-G bounded follow-up, based on qualified engineering integration
[#306](https://github.com/Chain-Frost/pyrorb/pull/306) at
`50d9967e052e0a3914a1cc30c2194c750e81b41d`. The exact accepted #286/#297 changes are already incorporated.
Do not reapply their deltas. NP-B owns shared ARF arithmetic after
[the ownership transfer](https://github.com/Chain-Frost/pyrorb/issues/295#issuecomment-7302864556).

## Method

A deterministic duration/AEP cell holds immutable source admission,
selected ensemble, area, coefficients, representation and preparation
policy. The full ARF result is evaluated lazily at the existing factor
call site and reused only within that cell. No cross-cell or request-wide
factor cache. BoM gross construction still precedes ARF; the admitted
RecIFD path retains its existing evaluation/check sequence. Every TP is
still materialised and validated separately, and all original Decimal
operations, source order and report records remain unchanged.

The deterministic API historically uses the active Decimal context.
Do not silently force a new context. Reuse requires matching arithmetic
settings and traps and preservation of already raised sticky flags.
Otherwise the original scalar factor evaluator is called again.
No change to the frozen #290 result, MC sampling or routing arithmetic,
preparation representation, scientific policy, schema or default engine.
The forthcoming versioned arithmetic-profile adapter must remain
explicit and independent; this increment does not admit float64.

## Validation gates

Focused tests compare the actual cached and original per-member
evaluation on the same inputs, using the same canonical equation. Cover
four ordinary BoM cells, the bounded RecIFD cell, written-depth
representation and complete-storm preparation. Require 40-to-4 or
10-to-1 canonical ARF calls respectively, with exact six-file report
bytes, event request, effective audit and each gross boundary export.
First and later gross-source failures must preserve the original
refusal and population; changed Decimal precision, cleared flags and
changed traps must preserve original behavior. No unmeasured speed
claim; ordinary quality and independent review pending.

Coordinate final inclusion with #306/#301, retaining both report
receipts and the #290 compiled gates. No new native execution, repeated
800,000-event benchmark, independent main merge or publication.
