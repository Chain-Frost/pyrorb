# Canonical pyrorb namespace migration (#266; 29 November 2026)

Parent [#1](https://github.com/Chain-Frost/pyrorb/issues/1), [#266](https://github.com/Chain-Frost/pyrorb/issues/266), [PR #270](https://github.com/Chain-Frost/pyrorb/pull/270), release #213; downstream [ryan-tools #346](https://github.com/Chain-Frost/ryan-tools/issues/346).

## Owner decision and integrated base

The owner explicitly rejected backward compatibility for the retired import package. This is a clean rename: the product PyRORB, distribution `pyrorb`, and sole Python package `pyrorb`. No legacy module aliases, forwarding files, fallback imports or old module CLI paths. The commands retain their subcommands, options and numerical semantics. Existing users must change imports and module invocations when upgrading to the migrated release. Existing wheels retain their actual original code and import paths. Do not rebind frozen studies.

PY-A agreed [integration base 0ed35f52](https://github.com/Chain-Frost/pyrorb/commit/0ed35f526f7d37f51eb0736c7ad8cc92d558cf9b): parents main `e2b55041e6ab1407be3d8c9dfa84eadaeb1f5c2b`, #271 `6c209386a1415e89721d50832c8381c266008607`, #269 `ea8afed982d8e06242f36cbe5897a0a82f787d6d`. Retain both shared MC test contributions. The previous two-root proposal and isolated synthetic preparation in [f2b7d31f](https://github.com/Chain-Frost/pyrorb/commit/f2b7d31fdbd8efcdc9703432b1200f45a7f9779c) are superseded, not evidence for the clean rename. #251 remains separate pending #348; port its reviewed narrow reader/test changes after acceptance. Later overlapping work stacks on canonical paths.

## Implementation inventory

- Relocate all 86 package files, including py.typed; 53 moved blobs are byte-identical to the agreed base. The staged tree has no old package directory and no missing moved file. No existing fixture, research record or dated work-receipt blob changed (except the maintained work index).
- Migrate absolute and dynamic imports, canonical resource discovery, public CLI/MCP entry points, maintained scripts and examples. Scan 93 baseline test modules and maintained top-level guides; update import paths, monkeypatch targets and file/path assertions. Preserve the existing MCP configuration key; it is not a Python import alias.
- Build/verify wheel and sdist with sole canonical namespace; assert absence of legacy imports in source and isolated installed checks. Verify exact wheel/source inventory and bytes, reject retired package members. Retain the old synthetic fingerprint test vector as a historical domain control. Existing package hash domain bytes, prefix, generator name, file-format strings, schema URNs and RNG namespaces remain unchanged. Code/source-path identity legitimately changes.
- Retain the manufactured MC code-identity mismatch refusal test with canonical monkeypatch target; no old ledger rewritten. Existing spawn and replay controls remain part of the suite.
- Preserve historical commit-pinned links, fixture bytes and observations. No numerical algorithm or engine-selection changes, native launch, study execution or repeat performance campaign.
- Update ordinary quality artifact checks and complete source/installed probe comparison, plus isolated publishing checks. Keep publication triggers, protected environment and release policy unchanged.

## Downstream handoff

RT-D must migrate the reader facades, calibration codec/model imports, dynamic BoM IFD imports in nested-storm and rainfall-loss paths, import/physical-path assertions, installed-wheel smoke checks and dependency-wheel exclusion check. Keep the bare `pyrorb` dependency. Do not merge consumers requiring the new import path before a qualified published release is available. No fallback imports. Earlier pinned environments remain unchanged.

## Validation disposition

The exact integrated tree inventory was compared before committing. Source paths and preserved fixture/research/evidence blobs were verified; the earlier two-root synthetic tests do not qualify this migration. Direct git access from this environment fails DNS resolution; authenticated GitHub tree/commit access is available. No fresh local full-suite, Ruff, Pyright, actual wheel/sdist, numerical probe or multiprocessing acceptance is claimed. Ordinary PR CI 3.11, independent review and final integrated 3.11/3.14 artifact qualification remain required. Record exact candidate SHAs, wheel/sdist hashes and results. No merge or publication authorised.

## Repository hygiene follow-up

On candidate `bda967a30f9427846cf0abf4aa3e27d9fb6640f6`, [quality run 46282079818](https://github.com/Chain-Frost/pyrorb/actions/runs/46282079818) stopped at the repository link check: 11 relative links in four historical work records referred to the removed package directory. Their targets are now linked to the source revisions named in the corresponding records; all 11 target files were verified through GitHub. Only link destinations changed in those four records. No historical observations, receipts or source bytes were changed. Subsequent lint, typing, tests and artifact checks were skipped in that run; the correction requires fresh CI.
