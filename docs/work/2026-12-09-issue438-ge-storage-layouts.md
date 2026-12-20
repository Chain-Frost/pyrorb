# GE 6.52 graphical storage layouts (9 December 2026)

[PyRORB #438](https://github.com/Chain-Frost/pyrorb/issues/438) supports the
bounded storage reader handoff from [PyRomb #22](https://github.com/Chain-Frost/pyromb/pull/22).
The reader now admits all eleven [public original editor captures][witnesses]
from writer evidence revision `d00ed98e7f0e921db998d741e77bd9f775810b20`.
The previously verified byte-identical native reopen saves were reused.
No native process was run for this reader change.

The single-storage layouts cover parametric and tabulated discharge with
absent, tabulated or formula elevation storage, and free-weir and combined
spillway/pipe discharge with tabulated or formula elevation storage. The
branched layout contains parametric code 16 at physical nodes 2→3 and
tabulated code 6 at nodes 3→4. The reader checks the counted continuations,
active relations, initial operand, code and name. It binds by the
declaration properties and the directed running hydrograph. A regression
swaps the drawing declarations and confirms that computation and
diagnostic order are preserved.

Original bytes and raw graphical continuation spans retain inactive data,
including pipe groups on free-weir records. Only the selected fields
enter the typed model. The native calculation format puts individual
spillway rows before a separate coefficient, pipe loss and group-count
record. Those rows are bound to the same typed outlet model used by the
existing compact form. The blank native outlet name and the truncated
`Table power elevatio` name are preserved. Pipe-only and fractional
storage control codes remain outside this source profile.

## Verification

Windows CPython 3.14.6. Ruff and strict Pyright passed. The same focused
selection passed 339 tests from source and from an isolated installed
wheel. Five checks skipped for the optional compiled dependency, public
archived settings checkout and Windows symlink permission. The checks
include exact original hashes, original-byte recovery, typed JSON
round-trip, active operand and count refusals, and the existing compact
source and selected-engine regression tests.

The full public index verified 254 files and 50 cases. The fresh source
and installed CMD reports matched byte-for-byte for all 50 cases,
including 48 scalar passes and two retained undefined zero-flow peak times.

- Wheel SHA-256 `679ffbf2d01a061613c52dfea1eaaed2a0e438a5f327c9903ca0c39e9a9603a2`
- Package implementation `package-code-v1-sha256:da52225cd281e782450db0799c2067c8cc70e5bf9b5a3544a73cd4dcce9faa4b`
- Complete source and installed report SHA-256
  `d5fc9fa7b638a19b28ca6157bbe555dc15b457d929633b29536cbbaf523682f0`

This reader result leaves storage numerical applicability governed by the
existing selected-engine profiles and separate wet references. It adds no
solver profile and does not extend the earlier numerical evidence to every
archived storage combination.

[witnesses]: https://github.com/Chain-Frost/pyromb/tree/d00ed98e7f0e921db998d741e77bd9f775810b20/documentation/evidence/romb1-e-storage-ge652
