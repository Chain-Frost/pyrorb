# Working on PyRORB

## Before editing

1. Verify the repository, branch, base SHA, open PRs, checks and selected issue.
   Check [roadmap #1](https://github.com/Chain-Frost/pyrorb/issues/1),
   [backlog](docs/BACKLOG.md), [status](docs/STATUS.md) and [work records](docs/work/README.md).
   Dated receipts describe specific revisions. Do not restart completed work from old briefs.
2. Read the [development guide](docs/DEVELOPMENT.md), [compatibility contract](docs/COMPATIBILITY.md)
   and [CMD feature matrix](docs/CMD_FEATURE_MATRIX.md). Use [MCP](docs/MCP.md) for API discovery only.
3. Work on a topic branch or isolated worktree. Preserve concurrent changes.
   Limit the product to Python APIs, command-line tools and text files. Exclude GUI work
   and broad native investigations.

## Implementation

- Use `src/pyrorb` and the sole import namespace `pyrorb`. Preserve [stored identifiers](docs/NAMING.md),
  CLI options, schemas, provenance, sampling domains, computational order and frozen runtimes.
- Keep report parsing in `pyrorb.rorb_readers`. Preserve licence and provenance.
  Avoid duplicate readers, standalone distributions and dependencies on ryan-tools.
  Develop the bundled CATG writer in the PyRomb fork. Follow the [vendor procedure](docs/third_party/PYROMB_WRITER.md).
- Support Python 3.11–3.14. Use built-in generics, union syntax and explicit public annotations.
  Follow [Ruff](ruff.toml) and strict Pyright. Fix findings. Explain narrow rule-specific exceptions.
- Separate parsing, typed models, pure computation, sampling, orchestration and reporting.
  Keep I/O, randomness, logging configuration and process control out of numerical kernels.
  Preserve path spelling with `Path.absolute()` unless physical identity requires tested resolution.
  Retain containment and overwrite protection.
- Keep documentation task-oriented. Place changing assignments in issues, capabilities
  in the matrix and results in the [validation reports](docs/work/README.md). Index new
  receipts and handoffs as described in [development](docs/DEVELOPMENT.md#maintain-the-evidence-index). Preserve unique evidence
  and incoming links when retiring obsolete handoffs.

## Routing and evidence

- Prioritise `python-cmd/cmd-6.44`, the temporary default for new schema-2 projects.
  The independent `python` engine is the intended future default. Preserve engine-less
  schema-1 projects as `python/engineering-v1` and honour every saved selection.
  Keep `rorb-cmd`, conservative profiles and compiled backends explicit. Reject unsupported
  behaviour without fallback. Retain reference implementations and avoid silent fast-math.
- Require `python-cmd` to reproduce supported `rorb-cmd` results exactly at native reporting precision.
  Qualify independent `python` against analytical or independent numerical references,
  timestep convergence and physical water balance. CMD comparisons are diagnostic for
  this engine. Preserve the evidence and investigate unexplained differences.
  Only independently matched `python-cmd` profiles can serve as labelled offline proxies.
  Keep recognition, computation, native agreement and physical correctness distinct.
- Follow [regression policy](docs/REGRESSION.md) and the [existing dataset and comparator](docs/REGRESSION_DATASET.md).
  Keep the three-case dedicated dry-event budget, all natural zero flows and incomplete states.
  Never regenerate goldens silently, relax tolerances or present cached output as fresh execution.
- Preserve indexed fixture bytes and Git attributes. For authorised changes update sizes,
  hashes, `native-cmd/index.json` and its parent hash together. Run `preflight --full-index`
  on the actual checkout. Avoid duplicate runners, inventories and benchmarks.

## Data and execution boundaries

- Public tests must run independently of private data and native executables.
  Keep restricted observations in `runoff-routing-investigations`. Never require that
  repository at runtime, as an engine or as a checkout. Only use approved public fixtures
  and documented sanitised derivatives. Exclude binaries, manuals, traces and client data.
- Respect active pauses and experiment limits. Standing permission covers scoped local
  Windows execution on legitimate installations. Separate CMD and RORBwin profiles, pin
  hashes and effective inputs, freeze predictions first and use isolated, bounded runs.
  Preserve failures. Never execute native programs on hosted runners, decompile, modify
  or redistribute them. Use the [deferred evidence handoff](https://github.com/Chain-Frost/pyrorb/issues/451).
- Baseline changes and costly benchmarks require explicit approval. Preserve study limits,
  original ledgers and independently qualified runtimes.

## Verify and deliver

Follow the [checks by change type](docs/DEVELOPMENT.md#choose-the-checks).
Report exact revisions, environment, passes, failures, omissions, limitations and next action
in the PR and applicable issue or work record. Keep software delivery separate from scientific acceptance.

Recheck remote heads before pushing a coherent batch. With the GitHub API use one tree,
commit and branch update per batch. No unapproved merges, branch retirement, force pushes,
visibility changes, hosted automation or releases. Preserve [protected publication](docs/PUBLISHING.md),
the required quality aggregate and the disabled one-shot publisher. Never bypass protections.
