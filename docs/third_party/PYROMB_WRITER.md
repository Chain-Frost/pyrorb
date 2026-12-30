# Internal PyRomb CATG writer snapshot

The [Chain-Frost/pyromb fork](https://github.com/Chain-Frost/pyromb) is the
canonical writer development repository. PyRORB temporarily bundles its
ordered writer from
[PR #69, exact revision 262de75ee65eaf26d824754c420e6df1481e5ffb](https://github.com/Chain-Frost/pyromb/tree/262de75ee65eaf26d824754c420e6df1481e5ffb)
rather than importing a moving fork or an unrelated installed PyRomb version.

The [GE 6.52 correction](https://github.com/Chain-Frost/pyromb/pull/69) restores
both version notices for T F and T T. PyRORB's public drawing exporter selects
002 or 6.45. Updating the formatter does not enable 6.52 authoring, rewrite
preserved source documents or qualify a new native case. The original 704180a
output hashes remain the regression reference for the public writer.

The snapshot resides under `pyrorb._vendor.pyromb` and is not a public API or
a new PyRomb distribution. Its [MIT terms](PYROMB_LICENSE.txt) remain separate
from PyRORB's licence and are included in distribution licence files.

The [manifest](PYROMB_WRITER.json) authenticates the original source dependency
closure and the generated files. The [synchronisation script](../../repo-scripts/sync_pyromb_writer.py)
makes the following mechanical changes only:

- Retain the ordered writer, its pure formatting and record helpers, and the
  original reach-type enumeration; omit legacy Traveller entry points and
  geometry/traversal classes.
- Supply private package initialisers rather than importing the upstream public
  package initialisers (which load the GIS and numerical stack).
- Embed the exact formatting JSON as a Python string so package-code and wheel
  verification authenticate it with the Python sources.
- Add source attribution headers. First-party lint/typing rules apply outside
  this mechanically extracted donor snapshot; the snapshot itself is checked
  against its reviewed byte manifest. Never hand-edit the generated code.

Run `python repo-scripts/sync_pyromb_writer.py` to verify the installed source
snapshot within a checkout. To independently reproduce the files without
executing donor code, obtain a clean PyRomb checkout at the exact revision and
run `python repo-scripts/sync_pyromb_writer.py --source /path/to/pyromb`.
An explicit `--write` restores the same reviewed, hash-verified snapshot;
it cannot silently admit a different donor revision.

A future fork update must review and pin a new source closure and generated
manifest, compare complete emitted bytes (including refusals and semantic
round-trip), qualify source and wheel, and update the provenance. It does not
widen PyRORB's existing authoring support automatically. Native executable
qualification remains independent and paused.
