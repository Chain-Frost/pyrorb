# #265 — PERF-C follow-up: bounded effective-event validation reuse

## Scope and immutable baseline

Owner authorised this follow-up after the independently accepted frequency
increment #293. It is prospective, not part of the frozen #290 target-host
candidate. Base `8019e06a541767ec0050f9501e03c57ddb9ef810`, tree
`b301fede18f02c611a2e27042276fb5ae5fdbfc5`, exact green CI 46538894667 and
[independent clearance](https://github.com/Chain-Frost/pyrorb/issues/265#issuecomment-7295913809).
Do not change or substitute that qualified wheel for the designated-host
800k acceptance run. Coordination: [scope receipt](https://github.com/Chain-Frost/pyrorb/issues/265#issuecomment-7295857344).
No change to A's prepared materialiser, canonical ARF or source preparation
bridge; no D-owned execution, reader, scheduler, ledger or checksum edit.
The common EffectiveMCEvent validation is used by both generated and
persisted events, so generated-event validation can benefit too.

The authenticated CI artifact 15436665822 ZIP SHA-256
`3cbdd8c1789c96f7da53d11dd5de9fa10dc0329d56711171d1de6e07c31d7b19`
was downloaded, extracted, and both distribution hashes verified:
wheel `feeab3276aa6176a5b331e9a9ada66d793f8ee55e540463e6c2d6831af40ec6e`,
sdist `9749d8ee62aa6154eb4593dc706de538beaacf042065ad7cd6eba0af41257c5d`.
External wheel import fingerprint
`package-code-v1-sha256:9ff0b70e98f79a93f98178203317cf3ac334e30b909205e1299fb505987cc44b`
and verify_installed_wheel returned the expected identities. Candidate is the
actual extracted integrated sdist plus only the effective validation change
(baseline blob 69f171f15b07dd707247e7a536faa259a0c73d54, candidate blob
d39c0f2cf9fbe0c0a6d6a76d6498ac4c2bbecab9), with exact local source fingerprint
`8928fb17ec3e8278e292561ab73cd71754de7be5771fd060af6018dc68312d14`.
Candidate wheel not yet built; new focused test blob
d526d61aee47daa08c0377e669cd327e12ee184e.

## Implementation and exactness

Use the exact original string tokens, never Decimal numeric equivalence or
rounded float keys, to reuse successful parsing of repeated percentages and
subarea depths within one record. A repeated burst increment is computed
lazily at its first occurrence, in the original multiply/divide/multiply
order in the existing fixed Decimal-28 context. Feed every increment into
the original ordered sum. This preserves first arithmetic refusal ordering
and rounding; never regroup or multiply a rounded increment by its count.
Burst weights still must sum to exactly 100 under the existing context.
All actual depth tokens are checked against the resulting total, in their
first-occurrence order (short-circuit on mismatch preserved). Complete-storm
prefix, selected preburst basis/profile, duration/horizon, loss and
probability calculations remain unchanged. No schema, API or dependencies
changed. The C regex scans only builtin strings for the same control-code
range; unusual public API subclasses use the original iteration path.
Short (<8) and all-distinct patterns keep scalar parsing/arithmetic.
Only exact builtin list/string tokens and builtin Decimal operands use
reuse; no shared mutable data, no cross-record cache, no context setting
snapshot or global state. Temporary storage is proportional to a single
record, bounded by the existing persisted 64 KiB line limit.
No validation elision across records; all source, header, count,
allocation, duplicate, raw byte/digest and verified-reader checks remain.

## Executed evidence

Linux CPython 3.13.5, four-CPU quota/five visible logical CPUs. Tests executed
on actual candidate package source and baseline installed wheel, not mocked
package modules. Existing source tests for preparation bridge, integration,
frequency, interval contributions, plan and new decode module: 134 passed
on final candidate. New 23 controls also passed on baseline (before final
test-only equivalent list construction/style cleanup); existing complete
storm and execution modules 39 passed/8 deselected for the noncompiled
selection excluding conditional research script. Longer combined run
timed out during compiled checks; no pass attributed to that run. Two
research-script-dependent cases excluded because release artifact does not
include mc_conditional_research.py. Pinned Ruff/Pyright and full candidate
source/installed qualification remain ordinary CI gates.

Actual deterministic scratch comparison: first 48 records from each of the
four frozen requests below; 96 variants per row (original; each of eight
identity/scalar fields replaced by eight invalid/alternate values; each
of two arrays one seeded position replaced with each of 13 values incl
NaN, nonstrings, zero/exponent/whitespace/underscore/Unicode spellings; five
replacement pattern vectors). RNG random.Random(265), four caller Decimal
contexts: (28, HALF_EVEN, InvalidOperation trap on, Inexact/Rounded off),
(3, DOWN, on/on), (17, UP, off/on), (60, HALF_EVEN, off/off).
73,728 comparisons each: 12,956 successes, 60,388 MCInputError and 384
ARRFormatError refusals. SHA-256 of canonical ordered result JSONL (success
full to_dict, event/computation digests; refusal exception/message/cause
type; all Decimal flags) identical
`8b92f256c36bb8c2c54cd931c9e0a78abe33095a21d54fed72c640db8f81bb9d`.
New tests cover literal operation-order counterexample to gross*ARF,
rounding/traps, signed zero, long complete storm with both depth bases,
first refusal, custom string/list subclasses, fresh mutable lists and
late duplicate/count validation.

Reused actual original authored 10k request, no reroute. Separately verified
its original ledger using genuine published 26.12.1.1 installed wheel
SHA 2400d7fcbb3a5db500709ea0f36d423c416ca67fd52c11a7af02e6628d113d4a,
code 5cdb0be95c9049dc73322ccfd4c09d4d5ec0d7475aa373b6be07b3f10631bde9.
Fully exhausted original iter_verified_mc_results, retained ordered sample
ID/effective event hash pairs (digest 39d1b15ef00b7caf545342265abea9f0a84546f23445faf668108411df382055).
Fully exhausted candidate iter_validated_effective_events against same
original request and compared each pair: 10,000/10,000 exact. This is a
decode/ledger-binding comparator, not an assertion that the candidate
runtime may open an old differently bound ledger. No identity override,
reader substitution or checksum rebinding. Original ledger
44c539f6ce10a88aa1e449216bc0aa145b3a0b49532683882a34878450fb633b
and request hash unchanged after both executions.

## Request-only performance

Use exact retained harness b343cb1e3e2f318ba5aba6b4c532602e9fcd940aec700332e37cdfc58374a4bf
with baseline wheel and manifest 04e7a663926a52ada6b0c9de743b2951c2fd3be88f2957c9aa497fd22099a7a6
for --saved-plan-cohort and --events 100000 --prepare-only (no routing).
Verify all input hashes against manifest. Author's 100k input-only materialisation
completed in 25.682 s (not counted in validation timing). Three saved
preburst variants each reproduce exact frozen request bytes, 256 distinct
AEPs/loss draws and two patterns, positive PB counts 0/256/256.
Time complete validate_effective_request(path), including full stream
exhaustion and request/source integrity; separate untimed canonical
record stream digests. Fresh external Python -I process for each
implementation batch; baseline imports extracted unchanged wheel,
candidate imports actual modified sdist source. Three alternating process
batches per version, three 10k validations and 12 validations of each
saved request per process (nine/36 trials each); one command timeout
interrupted final candidate batch before receipt, reran only that batch
in a new process. 10k and saved results use whitespace-only predecessor
of final production blob, same algorithm and signature (code fingerprint
6fa8373be8e05cbd7552fd115d3a877f3d32f4090fde5c542b70f4eedcecbf12);
100k measurements use exact final source fingerprint above. Do not
attribute profile instrumentation time to normal elapsed.

| Request | Baseline median s | Candidate median s | Reduction |
| --- | ---: | ---: | ---: |
| 10,000 authored | 0.975866 | 0.772160 | 20.9% |
| 256 PB=0 | 0.020635 | 0.017533 | 15.0% |
| 256 fixed exported PB | 0.028862 | 0.025529 | 11.5% |
| 256 ratio PB | 0.027598 | 0.025797 | 6.5% |
| 100,000 authored | 9.434763 | 8.255133 | 12.5% |

10k ranges baseline .873495–1.069177, candidate .718164–.804447.
Saved timing ranges overlap, especially ratio PB; avoid claiming robust
speedup for every such workload. Medium-scale run order base/candidate/
candidate/base, two fresh validations per variant: 8.764441/10.105085
versus 8.111231/8.399035 seconds. Transport timeout on last grouped
command but both full result files were present and parsed with exact
count/hash. 100k peak process RSS 109.76/109.77 MiB baseline,
109.77/109.87 candidate; 10k process high-water ~100.5 MiB both.
No memory-reduction claim. No routing performed to obtain these timings;
no extrapolated target-host or whole-application acceptance.

Raw request SHA-256 (full bytes including header) / ordered canonical
record-only SHA-256 (encode_jsonl_line(record.to_dict()) for all records):
- 10k: 63abfd4002c344a3eb90f5cddfd6465fc7a7be109cf813dbc3968c94e5150ef6 /
  17647eae756af3fc418b32098e76543d13ab6b21ccb4cb1778623d3b0aa97e31.
- 100k: 53716a00f9db70e3cdd7617121dcc98829ef0dbe1298ad8339f402c876a41074 /
  d43b90abf734d45fce269f81af27498d24f7e8588e049ffb832396d3dff8cb9b.
- PB=0: 03624dd7ea7c8367525b4b82b3678057a34823496c5724770f7da2cbfc7d2e77 /
  cce761db5a3b55516e572ca88528ce88d3841bd527f282fbe9a366fa41d02822.
- Fixed PB: b39d35f924a9ab773b3ed606560e783a41530431422bcc44fc089a573892296e /
  7a3f7953945759b7189d416740eaa99bf17d54fc5bb3a21db681091fdd06c8d6.
- Ratio PB: 80234e25e6f5f85e4cade5cf728a4164bcbaa5f85e58a94542abdff833851a9d /
  8ea2cb1772c785f66346cc8ddd1fc35020a1332bf897722dd8b13d12191d5479.

## Disposition

New narrow draft, preserve #293 acceptance and #290 frozen wheel. Actual
ordinary CI and independent E review required; D retains adoption,
integration and target-host performance. A/D informed before source edit;
only validation helpers/calls and dedicated tests changed in isolated
branch. If adopted, compare full same-input preparation bytes, ordered
ledger semantic rows, complete reports and total performance at exact
combined candidate. Do not repeat completed 800k target run merely to
incorporate this prospective optimisation; use owner decision. No #258
reopening, #148 change, native execution, merge or publication.
