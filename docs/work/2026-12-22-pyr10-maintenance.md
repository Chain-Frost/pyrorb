# PYR10 maintenance and verification

[Issue #461](https://github.com/Chain-Frost/pyrorb/issues/461) compares this change with [main at #460](https://github.com/Chain-Frost/pyrorb/tree/3e0426959b26696854a7193531468f5faa12017c). Keep the existing public entry points. Native acceptance and method limits remain in the [feature matrix](../CMD_FEATURE_MATRIX.md).

## Where changes belong

| Area | Responsibility |
| --- | --- |
| A and H | Use `_output` for exclusive report sets. Report writers retain their own destination diagnostics. Rollback checks file identity before cleanup, which is best effort and cannot make a set of paths atomic. Checkpoint append and recovery remain separate. |
| B | Five strict readers share duplicate-key and nonstandard constant handling in `_json`. Each format controls decoding, exception type and disclosure of field names. Decimal input grammars retain their own parser. |
| C and D | Project and ARR reports consume the same CSV rows. ARR preparation shares member identities, clock metadata and horizon arithmetic. Decimal and binary64 rainfall methods keep their original order of operations. |
| E | `_hydrograph` provides first-peak and trapezoid calculations. Preserve the placement of the factor of one half for each caller. CMD reported volumes and integrated routing fluxes retain their own meanings. |
| F | Import through `rorb_codec`. Internals in `_codec` handle source records, annotations, graphics, storage, CATG, STM, CMD parameters, writing and computational binding. The existing report readers remain canonical. |
| G | Run via `monte_carlo_execution`. Ledger verification, workers, orchestration and extension have separate internal modules. A changed source identity still prevents resuming another build's checkpoint. |
| I | [Status](../STATUS.md) describes capability. [Backlog](../BACKLOG.md) links outstanding decisions and preserves a pinned link to the earlier dispositions. |

## J — comparison evidence

Linux CPython 3.12.16, synthetic and public inputs only. These results describe software behaviour.

- The codec comparison covered 147 fixtures. Original and candidate agreed on 93 serialisations, 41 writer refusals and 13 parse refusals.
- Three synthetic ARR scenarios produced matching sets of six outputs after normalising the package code fingerprint. Repeating the 40-event batch 30 times yielded 9,600 CSV rows. The CSV SHA-256 was `1f101f4dc5f5d5e2e9593ea793b8e38556572ad3d72b758a4e23f20fc86672ff` in both versions. Five-run median export time changed from 1.067 to 0.722 seconds and peak traced allocation from 24,440,168 to 11,520,434 bytes.
- Run `python repo-scripts/benchmark_mc_execution.py --output NEW_DIRECTORY --events 256 --workers 1` on each revision. The reference implementation produced byte-identical requests and frequency CSV/text. All 256 event records agreed except revision-dependent chain hashes. Frequency JSON differed only by the two input paths. There were 245 positive and 11 zero peaks. Total elapsed times of 204.81 and 77.29 seconds came from a shared host with different concurrent work. Do not infer a speedup or designated-hardware throughput from them.

See [#461](https://github.com/Chain-Frost/pyrorb/issues/461) for the tested Git revision, archive identity and final checks.
