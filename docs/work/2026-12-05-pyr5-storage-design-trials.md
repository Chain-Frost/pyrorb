# PYR5 special-storage design trial applicability

Issue [#341](https://github.com/Chain-Frost/pyrorb/issues/341) covers the
Version 6 design operations 6.1 and 16.1. The manual's Table 5-2 describes
the CATG fields for the design operation and Table 6.1 places the trial
drawdown, spillway and pipe dimensions in RORBwin's interactive storage
design screen. The installed CMD PAR example supplies model/storm paths,
verbosity, routing and loss inputs. It exposes no trial geometry field.

The original [PYR4-I probes](2026-12-04-pyr4-i-specialised-routing.md#special-storage-design-341)
both recognised the design code and entered its routing branch, then
failed with an empty spillway list. A targeted read-only static check of
the installed CMD 6.44 executable (12 March 2019, SHA-256
`10999ca29f9516c6a7abd26df37cafd433a1cd4ae70d7ac61aa7213845c5ab6f`)
confirmed a call from basin routing to the interactive input routine.
In this CMD build the routine returns without performing a file,
console or dialog read or populating outlet dimensions. Inspection
addresses and disassembly are retained in private custody.

A third, discriminating CMD run used the retained wet 16.1 CATG and STM
bytes, changed only the PAR path operands, and supplied candidate trial
geometry on standard input. The report again echoed an empty spillway
table and failed at 0.15 m³/s despite exit status zero. It contained no
complete hydrograph. Report SHA-256
`aca3f415cccb9d377c6d006a420dde8d1f66589edff1b4205a30f03d18179f8d`.
The original input and executable hashes were verified before launch.

**Disposition.** Trial entry is a documented RORBwin operation. The
pinned CMD build recognises the controls but its interactive input
routine is inert. Its supported file and standard-input workflow cannot
supply the demonstrated trial conditions. No CMD-compatible 6.1/16.1
computation can be qualified from these inputs. Reopen the applicability
finding if a different supported build or a documented CMD trial
interface supplies the geometry and completes a wet trial.

A text-file alternative is an ordered set of independent fixed-storage
projects. Use codes 6 or 16 with explicitly populated, qualified rating
and initial-state data. Run each existing project with
`python -m pyrorb.project_batch PROJECT OUTPUT_BASE` and give each trial
a distinct project identifier and output path. Code 16 supplies separate
inflow and outflow, and the fixed-storage state diagnostics supply volume
and applicable elevation. A caller can apply its own acceptance criteria
to those results. The RORBwin interactive acceptance and stopping rules
remain a separate workflow.
