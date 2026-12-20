# GE 6.52 editor gauge and output selections

This #414 follow-up starts from `00ef176785b60cd5bcdb2add67c728959f9234d2`,
which contains the merged #415 source work. Its evidence is the five
[PyRomb #29 native saves](https://github.com/Chain-Frost/pyromb/tree/add77f8423f6e513eb28a2e74885cc3d54f53081/documentation/evidence/romb1-d-gauge-editor-ge652).
The saves are synthetic GE 6.52 T F files from the bounded editor session.
The copies under `tests/fixtures/rorb/ge652-editor-gauges` retain the
original bytes and CRLF. The focused tests pin and check each SHA-256.

| Case | Verified CATG binding |
| --- | --- |
| Actual gauges | Three 7.1 controls with no observation name in CATG, bound to L, U and O in that order |
| Design conversion | Two 7.2 controls and one terminal 7, with the three original location records |
| Mixed impervious fractions | The design controls plus 0.25, 0.10, 0 and 0 assigned in the native B/C/A/J source order |
| Raw excess selection | Ordinary prints at U and O with original blank location records. Raw excess at C and A in computational order |
| Unprinted outlet | Ordinary U print with its blank location record, positive final R6 route to O, physical outlet ID 7 and excess field zero |

The annotated graph grounds each print in the running branch and checks
the reach and node identities against the original ordered vector. It
validates the mixed fractions against the graphical source records at
their written precision and leaves the computational values intact.
The prior labelled and reference-background profiles retain their
separate admission rules. These editor files supply no matched PAR/STM
and native solver outputs, so numerical qualification remains separate.

## Software verification

Windows CPython 3.14.6. The focused GE 6.52 suite passed 150 tests from
source and from an isolated installation of the candidate wheel. This
includes five exact editor saves and five deliberately inconsistent
variants.

Wheel SHA-256
`24ad23d63471039a67d63b526f4a41ae67d10ff34575eeadb4d6ba20b708e51e`.
The installed package resolved outside the checkout. All 96 package
files matched the source. The implementation revision is
`package-code-v1-sha256:2b267e3e892c7cf0470bed28f8fddc270d2cb8dd71a77ae3536776ea44bc9c96`.

The ordinary public index verified 254 files. Complete fresh 50-case
source and installed-wheel diagnostic reports matched byte-for-byte.
All 19,550 printed discharges matched, with 48 reporting passes and the
two retained undefined zero-flow peak times.
