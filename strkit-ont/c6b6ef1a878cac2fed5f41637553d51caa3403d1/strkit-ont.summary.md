# STRhub Verified: strkit (strkit-ont)

**Could not be determined.**

## As it is in the repository

**Step 1, the documented run: As documented, a third party cannot tell how to run it.** No repository document shows an installation this profile can transcribe literally; no missing step, dependency or choice was supplied by STRhub. Nothing was executed. That does not mean the tool does not work: what the guide asks for is missing from the repository documentation (README, linked docs, and build files) at this commit. We suggest adding it so you can try the link again on the new commit.

Missing from the commit, by the blocks docs/GUIA-PASO-1.md asks for:

- Installation, copyable

**Verdict: Could not be determined.** No repository document shows an installation this profile can transcribe literally; no missing step, dependency or choice was supplied by STRhub.

What stopped it, and what its owner can be asked:

- No repository document shows an installation this profile can transcribe literally; no missing step, dependency or choice was supplied by STRhub.
  - The tool's owner: open an issue, "Write the installation as commands that can be copied and run".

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
cd '.' && touch /tmp/.strhub_mark && ( set -o pipefail; strkit call --loci /path/to/catalog --ref /path/to/ref.fa.gz --processes 10 --seed 342 --vcf sample.vcf /data/in/input.bam ); rc=$?; find . -xdev -type f -newer /tmp/.strhub_mark -size +0 ! -path './.git/*' ! -path './proc/*' ! -path './sys/*' ! -path './dev/*' ! -path './data/*' ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name '*.pyo' 2>/dev/null | head -500 | while IFS= read -r f; do mkdir -p "/data/out/$(dirname "$f")" && cp "$f" "/data/out/$f"; done; exit $rc
```

## 2. Automated run with suggested documentation adjustments

- Outcome: **Evaluated automatically (container run not launched)**
- Diagnostic: Automated Run 2 was evaluated, and the documented command still carries values to fill in (`path/to/catalog`, `path/to/ref.fa.gz`) that cannot be supplied without inventing them, so it was not run.

## Run details

- Source: `https://github.com/davidlougheed/strkit` @ `c6b6ef1a878cac2fed5f41637553d51caa3403d1`
- Environment: ubuntu-22.04 (`Dockerfile`)
- Generated: 2026-12-16T18:20:01+00:00
- Upstream: The verified commit is the head of `master`.
- CI run: https://github.com/Tfronta/strhub-verified-next/actions/runs/49870098531

## Reference sample scope

Reference sample scope: STRhub's standard reference dataset is a bounded genomic slice on GRCh38/hg38 covering a defined subset of STR panel loci rather than a whole-genome alignment. Programs targeting loci outside that slice, or requiring genome-wide background depth distributions, may emit zero calls or unverified content on this sample without implying a software defect.

## Verification matrix

| Leg | Available | Result | Errors reported | Dataset |
|---|---|---|---|---|
| External data | N/A | N/A | — | None |
| Tool's own example | N/A | N/A | — | — |

## Evidence

What this run's configuration rests on, each item at the verified commit. Open any of them to check the claim it supports.
- Install method: [`pyproject.toml`](https://github.com/davidlougheed/strkit/blob/c6b6ef1a878cac2fed5f41637553d51caa3403d1/pyproject.toml)
- Fallback environment: [`README.md` line 94](https://github.com/davidlougheed/strkit/blob/c6b6ef1a878cac2fed5f41637553d51caa3403d1/README.md#L94): `docker pull ghcr.io/davidlougheed/strkit:latest`
- Run command: [`docs/caller_usage.md` line 151](https://github.com/davidlougheed/strkit/blob/c6b6ef1a878cac2fed5f41637553d51caa3403d1/docs/caller_usage.md#L151): `strkit call \`
- Example data: [`tests/data/test_loci.bed`](https://github.com/davidlougheed/strkit/blob/c6b6ef1a878cac2fed5f41637553d51caa3403d1/tests/data/test_loci.bed)
- Documented input: [`README.md` line 111](https://github.com/davidlougheed/strkit/blob/c6b6ef1a878cac2fed5f41637553d51caa3403d1/README.md#L111): `/inputs/file.bam \`

## Provenance of this trial (upstream vs. STRhub choices)

### From upstream documentation

- Install (pip): `repo_file:pyproject.toml`
- Command: `docs/caller_usage.md:L151`
- Input format: `bam` (`README.md:L111`)
- Supported platforms: ont (`README.md:L5`), pacbio (`README.md:L5`)
- Reference assembly: `both` (`README.md:L250`)

### Mechanically derived bindings

- `path/to/sample.bam` -> `/data/in/input.bam` (declared dataset mount)

### Selected by STRhub for this trial

- Dataset selected by STRhub: `ont-bam-hg38` — STRhub selected 'ont-bam-hg38' as compatible with upstream input 'bam' and platform 'ont'
- Platform chosen by STRhub: `ont` from documented platforms (ont, pacbio)

## Notes from reading the repository

Recorded automatically from the tool's public files when this run was configured. **Not verified by execution**, and not part of the gates above. Useful for what to check by hand.

- Environment: no proven installation profile; STRhub did not manufacture installation steps.
- Input: the README documents BAM (line 111); this plan selects STRhub's ont-bam-hg38 reference data. Supported platforms documented: ont, pacbio; STRhub selected ont for this trial.
- read_path: path/to/sample.bam -> /data/in/input.bam.
- Evaluator limitation: the command reads the reference genome in a form STRhub does not mount (it mounts an uncompressed FASTA with its .fai index).
- Evaluator limitation: unresolved placeholder; no value was invented.
- Run command: the one documented in docs/caller_usage.md (line 151), rewritten to STRhub's mounts; the capture wrapper is planned only if the procedure review passes.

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

