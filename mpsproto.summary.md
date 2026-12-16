# STRhub Verified: MPSproto (mpsproto)

**Could not be determined.**

## As it is in the repository

**Step 1, the documented run: STRhub could not attempt the documented run.** STRhub Verified evaluates standalone Linux command-line tools on MPS/NGS sequencing reads; interactive library or R function APIs without a CLI entry point are outside the automated scope. Automatic verification stopped at this scope boundary without executing or faulting the software. The limitation is ours. Nothing here is a finding about the tool.

**Verdict: Could not be determined.** STRhub Verified evaluates standalone Linux command-line tools on MPS/NGS sequencing reads; interactive library or R function APIs without a CLI entry point are outside the automated scope. Automatic verification stopped at this scope boundary without executing or faulting the software.

What the README does not say:

- The README's example commands do not show where the input file goes.
- The README does not say what kind of data the tool takes (FASTQ or BAM; Illumina or nanopore; reference build).

Reached **Available**: the pinned public source exists.

### Gates

| Gate | Status | Meaning |
|---|---|---|
| Available | PASS | the pinned public source exists |
| Installs | — | the environment builds from source |
| Runs | — | it executes end-to-end without crashing |
| Runs + Expected IO | — | it produces a non-empty file in the declared format |
| Runs + Plausible output | — | its output looks like plausible genotype-bearing data (declared columns, DNA sequences, integer read counts, and enough recognisable forensic loci) |

### What the README or repository could add

Read off the repository at the verified commit. None of these changes the result above; each would make the tool easier for a new user, and for STRhub, to run as documented.

- The repository ships no example input. A small example the documented command can read, with the output it should produce, would let any user reproduce the run without outside data.

### Planned command

The run step was skipped. This command was not executed by that step.

```
cd '.' && touch /tmp/.strhub_mark && ( set -o pipefail; dat = insertMissingTrueAlleles(dat) ); rc=$?; find . -xdev -type f -newer /tmp/.strhub_mark -size +0 ! -path './.git/*' ! -path './proc/*' ! -path './sys/*' ! -path './dev/*' ! -path './data/*' ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name '*.pyo' 2>/dev/null | head -500 | while IFS= read -r f; do mkdir -p "/data/out/$(dirname "$f")" && cp "$f" "/data/out/$f"; done; exit $rc
```

## 2. Automated run with suggested documentation adjustments

- Outcome: **Evaluated automatically (container run not launched)**
- Diagnostic: Automated Run 2 was evaluated and skipped because interactive library or R function APIs without a standalone command-line executable are outside the automated MPS/NGS CLI scope.

## Run details

- Source: `https://github.com/oyvble/MPSproto` @ `16080a8c7a71493d89670ba39f2a33779c62dccf`
- Environment: ubuntu-22.04 (`Dockerfile`)
- Generated: 2026-12-16T18:19:32+00:00
- Upstream: The verified commit is the head of `master`.
- CI run: https://github.com/Tfronta/strhub-verified-next/actions/runs/49870020740

## Verification matrix

| Leg | Available | Result | Errors reported | Dataset |
|---|---|---|---|---|
| External data | N/A | N/A | — | None |
| Tool's own example | N/A | N/A | — | — |

## Evidence

What this run's configuration rests on, each item at the verified commit. Open any of them to check the claim it supports.
- Install method: [`DESCRIPTION`](https://github.com/oyvble/MPSproto/blob/16080a8c7a71493d89670ba39f2a33779c62dccf/DESCRIPTION)
- Run command: [`doc/MPSproto_tutorial.Rmd` line 47](https://github.com/oyvble/MPSproto/blob/16080a8c7a71493d89670ba39f2a33779c62dccf/doc/MPSproto_tutorial.Rmd#L47): `dat = insertMissingTrueAlleles(dat)`

## Provenance of this trial (upstream vs. STRhub choices)

### From upstream documentation

- Install (r): `repo_file:DESCRIPTION`
- Command: `doc/MPSproto_tutorial.Rmd:L47`
- Reference assembly: not specified in repository documentation

## Notes from reading the repository

Recorded automatically from the tool's public files when this run was configured. **Not verified by execution**, and not part of the gates above. Useful for what to check by hand.

- Environment: no proven installation profile; STRhub did not manufacture installation steps.
- Run command: the one documented in doc/MPSproto_tutorial.Rmd (line 47), unchanged (no mount substitutions applied); the capture wrapper is planned only if the procedure review passes.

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

