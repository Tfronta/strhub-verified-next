# STRhub Verified: ConSTRain (constrain)

**Could not be determined.**

## As it is in the repository

**Step 1, the documented run: STRhub could not attempt the documented run.** STRhub holds no reference sample of the kind this procedure reads, and the repository ships no example to run, so nothing was executed. The limitation is ours. Nothing here is a finding about the tool.

**Verdict: Could not be determined.** STRhub holds no reference sample of the kind this procedure reads, and the repository ships no example to run, so nothing was executed.

What stopped it, and what its owner can be asked:

- STRhub has no reference sample of the kind this tool reads, and the repository ships no example to run, so nothing was executed.
  - The tool's owner: open an issue, "Ship a small example dataset".

Reached **Available**: the pinned public source exists.

### Gates

| Gate | Status | Meaning |
|---|---|---|
| Available | PASS | the pinned public source exists |
| Installs | — | the environment builds from source |
| Runs | — | it executes end-to-end without crashing |
| Runs + Expected IO | — | it produces a non-empty file in the declared format |
| Runs + Plausible output | — | its output looks like plausible genotype-bearing data (declared columns, DNA sequences, integer read counts, and enough recognisable forensic loci) |

### Planned command

The run step was skipped. This command was not executed by that step.

```
cd '.' && touch /tmp/.strhub_mark && ( set -o pipefail; ConSTRain vcf -v <VCF> -k <KARYOTYPE> -r <REPEATS> -s <SAMPLE> ); rc=$?; find . -xdev -type f -newer /tmp/.strhub_mark -size +0 ! -path './.git/*' ! -path './proc/*' ! -path './sys/*' ! -path './dev/*' ! -path './data/*' ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name '*.pyo' 2>/dev/null | head -500 | while IFS= read -r f; do mkdir -p "/data/out/$(dirname "$f")" && cp "$f" "/data/out/$f"; done; exit $rc
```

## 2. Automated run with suggested documentation adjustments

- Outcome: **Evaluated automatically (container run not launched)**
- Diagnostic: Automated Run 2 was evaluated, and no public single-sample reference dataset is registered for pre-called variant files (VCF).

## Run details

- Source: `https://github.com/acg-team/ConSTRain` @ `09c3becdcb32ccde95b8bfc7a4487d0c9b3c3c7a`
- Environment: ubuntu-22.04 (`Dockerfile`)
- Generated: 2026-12-17T12:32:32+00:00
- Upstream: The verified commit is 3 commit(s) behind `main`. That is context, not a fault: a pinned release is often meant to sit behind, and the attestation describes the commit it names.
- CI run: https://github.com/Tfronta/strhub-verified-next/actions/runs/50053333972

## Verification matrix

| Leg | Available | Result | Errors reported | Dataset |
|---|---|---|---|---|
| External data | N/A | N/A | — | None |
| Tool's own example | N/A | N/A | — | — |

## Evidence

What this run's configuration rests on, each item at the verified commit. Open any of them to check the claim it supports.
- Run command: [`README.md` line 113](https://github.com/acg-team/ConSTRain/blob/09c3becdcb32ccde95b8bfc7a4487d0c9b3c3c7a/README.md#L113): `ConSTRain vcf -v <VCF> -k <KARYOTYPE> -r <REPEATS> -s <SAMPLE>`
- Example data: [`ConSTRain/tests/data/cnv_test.bed`](https://github.com/acg-team/ConSTRain/blob/09c3becdcb32ccde95b8bfc7a4487d0c9b3c3c7a/ConSTRain/tests/data/cnv_test.bed)
- Example data: [`ConSTRain/tests/data/APC_repeats.bed`](https://github.com/acg-team/ConSTRain/blob/09c3becdcb32ccde95b8bfc7a4487d0c9b3c3c7a/ConSTRain/tests/data/APC_repeats.bed)
- Example data: [`ConSTRain/tests/data/duplication_cn3_out1.bam`](https://github.com/acg-team/ConSTRain/blob/09c3becdcb32ccde95b8bfc7a4487d0c9b3c3c7a/ConSTRain/tests/data/duplication_cn3_out1.bam)
- Documented input: [`README.md` line 123](https://github.com/acg-team/ConSTRain/blob/09c3becdcb32ccde95b8bfc7a4487d0c9b3c3c7a/README.md#L123): `ConSTRain expects alignments to adhere to [file specifications](https://samtools.github.io/hts-specs/) maintained by the GA4GH, and outputs variant calls in VCF format.`

## Provenance of this trial (upstream vs. STRhub choices)

### From upstream documentation

- Install (release_binary): `release_asset:ConSTRain-x86_64-unknown-linux-gnu`
- Command: `README.md:L113`
- Input format: `vcf` (not explicitly stated)
- Reference assembly: not specified in repository documentation

## Notes from reading the repository

Recorded automatically from the tool's public files when this run was configured. **Not verified by execution**, and not part of the gates above. Useful for what to check by hand.

- Environment: no proven installation profile; STRhub did not manufacture installation steps.
- Evaluator limitation: unresolved placeholder; no value was invented.
- Run command: the README's own command, unchanged (no mount substitutions applied); the capture wrapper is planned only if the procedure review passes.

## Out of scope

This report does not evaluate any of the following:

- Interactive R or Python library packages without a standalone CLI executable
- Desktop graphical interfaces (GUI) or capillary electrophoresis (.fsa/.hid) software
- Comparative benchmarking or performance ranking across competing tools
- Genotype correctness, allele calling accuracy, or concordance against truth sets
- Sensitivity, specificity, stutter modeling, or mixture deconvolution
- Forensic casework suitability, clinical validation, or regulatory accreditation (SWGDAM, ISFG, ISO/IEC 17025)

## Limitations

- Single reference dataset slice per input type (not a multi-dataset benchmark)
- Single containerized environment (Docker / ubuntu-22.04)
- No comparative benchmarking or performance ranking across competing tools
- No truth-set comparison, ground-truth genotypes, accuracy, or concordance assessment
- No forensic casework suitability, clinical validation, or regulatory compliance (SWGDAM, ISFG, ISO/IEC 17025)
- No sequencing data were processed because execution did not complete

## Scope (read this)

Assessment of documented execution in the stated environment and output format. Concerns reproducible execution only; no claim of accuracy, casework fitness, or regulatory validation.

This is **not** a claim that the genotypes are correct, nor that the tool is fit for casework or meets any regulatory standard. Concordance against known truth is out of scope.

Verified automatically, in a clean environment, on the tool's public source at the pinned commit. This is a record of what happened, not an endorsement by the tool's author.

