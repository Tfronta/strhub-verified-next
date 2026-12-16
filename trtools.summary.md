# STRhub Verified: TRTools (trtools)

**Could not be determined.**

## As it is in the repository

**Step 1, the documented run: As documented, a third party cannot tell how to run it.** An installation step is outside this profile (doc/index.rst, line 77: `conda run -n trtools poetry install`); STRhub does not interpret, complete or skip it. Nothing was executed. That does not mean the tool does not work: what the guide asks for is missing from the repository documentation (README, linked docs, and build files) at this commit. We suggest adding it so you can try the link again on the new commit.

Missing from the commit, by the blocks docs/GUIA-PASO-1.md asks for:

- Installation, copyable

**Verdict: Could not be determined.** An installation step is outside this profile (doc/index.rst, line 77: `conda run -n trtools poetry install`); STRhub does not interpret, complete or skip it.

What stopped it, and what its owner can be asked:

- An installation step is outside this profile (doc/index.rst, line 77: `conda run -n trtools poetry install`); STRhub does not interpret, complete or skip it.
  - The tool's owner: open an issue, "Write the installation as commands that can be copied and run".
- STRhub could not identify a declared input file format (such as BAM or FASTQ) or a runnable CLI example in the evaluated documentation, so nothing was executed.
  - The tool's owner: open an issue, "Document the expected input format and a runnable CLI example".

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

### Planned command

The run step was skipped. This command was not executed by that step.

```
cd '.' && touch /tmp/.strhub_mark && ( set -o pipefail; test_trtools.sh ); rc=$?; find . -xdev -type f -newer /tmp/.strhub_mark -size +0 ! -path './.git/*' ! -path './proc/*' ! -path './sys/*' ! -path './dev/*' ! -path './data/*' ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name '*.pyo' 2>/dev/null | head -500 | while IFS= read -r f; do mkdir -p "/data/out/$(dirname "$f")" && cp "$f" "/data/out/$f"; done; exit $rc
```

## 2. Automated run with suggested documentation adjustments

- Outcome: **Evaluated automatically (container run not launched)**
- Diagnostic: Automated Run 2 was evaluated, and STRhub could not identify a declared sequencing input format (such as BAM or FASTQ) or a runnable CLI example in the evaluated documentation, so automatic staging stopped without guessing.

## Run details

- Source: `https://github.com/gymreklab/TRTools` @ `ce22d847ea954e4f015818dc288dfa87a47761a8`
- Environment: ubuntu-22.04 (`Dockerfile`)
- Generated: 2026-12-16T18:19:59+00:00
- Upstream: The verified commit is 6 commit(s) behind `master`. That is context, not a fault: a pinned release is often meant to sit behind, and the attestation describes the commit it names.
- CI run: https://github.com/Tfronta/strhub-verified-next/actions/runs/49870172012

## Verification matrix

| Leg | Available | Result | Errors reported | Dataset |
|---|---|---|---|---|
| External data | N/A | N/A | — | None |
| Tool's own example | N/A | N/A | — | — |

## Evidence

What this run's configuration rests on, each item at the verified commit. Open any of them to check the claim it supports.
- Install method: [`pyproject.toml`](https://github.com/gymreklab/TRTools/blob/ce22d847ea954e4f015818dc288dfa87a47761a8/pyproject.toml)
- Run command: [`doc/index.rst` line 151](https://github.com/gymreklab/TRTools/blob/ce22d847ea954e4f015818dc288dfa87a47761a8/doc/index.rst#L151): `test_trtools.sh`
- Example data: [`example-files/dummy_A_pos.bed`](https://github.com/gymreklab/TRTools/blob/ce22d847ea954e4f015818dc288dfa87a47761a8/example-files/dummy_A_pos.bed)
- Example data: [`trtools/testsupport/sample_simtrdata/CBL.fa`](https://github.com/gymreklab/TRTools/blob/ce22d847ea954e4f015818dc288dfa87a47761a8/trtools/testsupport/sample_simtrdata/CBL.fa)
- Example data: [`example-files/sample1_advntr.vcf.gz`](https://github.com/gymreklab/TRTools/blob/ce22d847ea954e4f015818dc288dfa87a47761a8/example-files/sample1_advntr.vcf.gz)
- Example data: [`example-files/sample2_advntr.vcf.gz`](https://github.com/gymreklab/TRTools/blob/ce22d847ea954e4f015818dc288dfa87a47761a8/example-files/sample2_advntr.vcf.gz)
- Example data: [`trtools/testsupport/sample_vcfs/mergeSTR_vcfs/test_file_advntr2.vcf.gz`](https://github.com/gymreklab/TRTools/blob/ce22d847ea954e4f015818dc288dfa87a47761a8/trtools/testsupport/sample_vcfs/mergeSTR_vcfs/test_file_advntr2.vcf.gz)

## Provenance of this trial (upstream vs. STRhub choices)

### From upstream documentation

- Install (pip): `repo_file:pyproject.toml`
- Command: `doc/index.rst:L151`
- Supported platforms: ont (`doc/CALLERS.rst:L43`)
- Reference assembly: `both` (`doc/CALLERS.rst:L62`)

## Notes from reading the repository

Recorded automatically from the tool's public files when this run was configured. **Not verified by execution**, and not part of the gates above. Useful for what to check by hand.

- Environment: no proven installation profile; STRhub did not manufacture installation steps.
- Run command: the one documented in doc/index.rst (line 151), unchanged (no mount substitutions applied); the capture wrapper is planned only if the procedure review passes.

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

