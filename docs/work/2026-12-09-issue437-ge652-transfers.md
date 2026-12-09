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

Windows CPython 3.14.6. The focused GE 6.52, CMD transfer, ordinary reach
and reader regression selection passed **349 tests** from source and from
the installed wheel, with nine skips for optional compiled dependencies,
unavailable archived settings, and Windows symlink permissions.

Wheel SHA-256
`753e34b0e4ad9459fae6ce691c15c9c5818aa21b0ea68c9edc2d58fa3abed211`.
The installed package resolved outside the checkout. Its implementation
revision is
`package-code-v1-sha256:ec55b913b444423fb06bdee649e5f599275d063178b00448f66aa44da6945ec5`.
The ordinary public regression index verified all 254 files.
The complete fresh 50-case source and installed-wheel reports matched
byte-for-byte, with SHA-256
`9f34f0f1a01a87f6fb96318840c2d115baf10f9d73476b9926b75d35db4224fc`.
All 19,550 printed ordinates matched. There were 48 reporting passes and
the two retained undefined zero-flow peak times.
