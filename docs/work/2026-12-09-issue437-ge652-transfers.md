# GE 6.52 graphical transfers

[Issue #437](https://github.com/Chain-Frost/pyrorb/issues/437) extends the
canonical CATG reader from PyRORB main
`00ef176785b60cd5bcdb2add67c728959f9234d2`. The source is the
[public PyRomb custody receipt](https://github.com/Chain-Frost/pyromb/tree/bd75c22ec0c5660a76e323897a631811944abef6/documentation/evidence/romb1-f-graphical-transfers).
The four fixture files retain their original bytes and CRLF. The
tests verify their source hashes, and the three accepted files retain
their typed computational order through JSON.

| GE 6.52 T F editor capture | Computational order | Graphical binding |
| --- | --- | --- |
| Point inflow | Code 19, prescribed flag 0, direction 1 | Record 1, external to J1 |
| Distributed outflow with point inflow | Codes 19 then 19 | Records 1 then 2. The second control is a flag 1 formula, direction 0, over R2 and R3 |
| Reversed distributed inflow with point outflow | Codes 9 then 19 | Records 2 then 1. The first control is a flag 1 formula, direction 1, over R2 and R3 |
| First mixed attempt | Code 19 declares a zero-reach graphical formula | Rejected. Retained as adverse editor evidence |

The reader validates the counted header and X/Y records, reserved fields,
external endpoint, running physical node, coordinate agreement and the
vector operands. It requires a unique match for each computational
control. The distributed scope binds the next two directed routing
controls to the running branch, allowing the intervening point transfer
seen in the reversed file. The parser retains native labels and editor
print flags as source spans. Prescribed flag 0 has no vector series name.
Series and clocks still come from the existing STM binding.

The editor flag identifies its displayed transfer declaration. The
accepted cases supply no new numerical convergence, flow or native
output-report qualification. The existing CMD transfer results keep
their own scope.

## Software verification

Windows CPython 3.14.6. The focused GE 6.52, CMD transfer, ordinary reach,
storage and reader regression selection passed **367 tests** from source and from
the installed wheel, with nine skips for optional compiled dependencies,
unavailable archived settings, and Windows symlink permissions.

Wheel SHA-256
`530a1f317dee2732875e2b3f84cd63a28966eac5d91c0f9a62640d78a354dcb7`.
The installed package resolved outside the checkout. Its implementation
revision is
`package-code-v1-sha256:b2e9e68c7e0ce70d47d2de8d661a75a4395d6090a19c1f6e76f54533229cfe27`.
The ordinary public regression index verified all 254 files.
The complete fresh 50-case source and installed-wheel reports matched
byte-for-byte, with SHA-256
`87fe227b020385924c95dbfb0b10f9ab048b993e25a291ca7737befe83aece49`.
All 19,550 printed ordinates matched. There were 48 reporting passes and
the two retained undefined zero-flow peak times.
