# Ryan Core helpers

PyRORB ships three unchanged modules from
[Ryan Core](https://github.com/Chain-Frost/ryan-core/tree/d2a2c8205a200a7e2b9574d10b709027edb9ad86/src/ryan_core/functions)
under the same [Sustainable Use License](../../LICENSE). See the
[original notices](RYAN_CORE_NOTICES.md). The restricted installation continues
to need only typing_extensions. Installing another Ryan Core version cannot
change an existing model's results.

* The engineering selector uses the rounded midpoint rule. For five peaks
  of 0.1 and five of 0.2 the reported mean rounds to 0.15, below the rounded
  midpoint of 0.15000000000000002. Both nearest rules therefore return 0.1.
  Ryan Core callers can request `selection="rounded_midpoint"` to reproduce
  this policy. Its standard mean rule accounts for the residual and can
  choose 0.2. PyRORB preserves all matching event IDs and checks the horizon
  and population before ranking. Neither rule establishes native equivalence.
* Numeric validation rejects booleans, nonfinite peaks and integers outside
  floating-point range. PyRORB supplies its own result diagnostics. Rainfall
  export retains the exact decimal clock and one-microsecond bound.
* File hashing uses one MiB reads. Source containment, exclusive creation,
  multi-file cleanup and appendable checkpoint recovery remain PyRORB
  responsibilities. A staged rename cannot replace those operations.

## Refresh the subset

Review the donor diff, licence and notices. Copy the three files named in
[the integrity test](../../tests/test_ryan_core_snapshot.py) from
`src/ryan_core/functions` without editing them. Update the donor link and
digests after checking the original bytes. Run the integrity, design batch,
result summary, Monte Carlo and regression tests plus full-index preflight
and the restricted installed-wheel smoke check. Keep any fixes in Ryan Core
and refresh the snapshot from its reviewed revision.
