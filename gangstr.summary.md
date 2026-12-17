# STRhub Verified: GangSTR (gangstr)

**Could not be determined.**

## As it is in the repository

**Step 1, the documented run: As documented, a third party cannot tell how to run it.** An installation step is outside this profile (README.md, line 49: `tar -xzvf GangSTR-X.X.tar.gz`); STRhub does not interpret, complete or skip it. Nothing was executed. That does not mean the tool does not work: what the guide asks for is missing from the repository documentation (README, linked docs, and build files) at this commit. We suggest adding it so you can try the link again on the new commit.

Missing from the commit, by the blocks docs/GUIA-PASO-1.md asks for:

- Installation, copyable

**Verdict: Could not be determined.** An installation step is outside this profile (README.md, line 49: `tar -xzvf GangSTR-X.X.tar.gz`); STRhub does not interpret, complete or skip it.

What stopped it, and what its owner can be asked:

- An installation step is outside this profile (README.md, line 49: `tar -xzvf GangSTR-X.X.tar.gz`); STRhub does not interpret, complete or skip it.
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
cd '.' && touch /tmp/.strhub_mark && ( set -o pipefail; GangSTR --bam /data/in/input.bam --ref /data/ref/hg38.fa --regions /data/in/regions.bed --out outprefix ); rc=$?; find . -xdev -type f -newer /tmp/.strhub_mark -size +0 ! -path './.git/*' ! -path './proc/*' ! -path './sys/*' ! -path './dev/*' ! -path './data/*' ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name '*.pyo' 2>/dev/null | head -500 | while IFS= read -r f; do mkdir -p "/data/out/$(dirname "$f")" && cp "$f" "/data/out/$f"; done; exit $rc
```
- Log (assisted-build): [`gangstr.log-assisted-build.txt`](gangstr.log-assisted-build.txt)

## 2. Automated run with suggested documentation adjustments

- Outcome: **Stopped at Available** (`available`)
- Source code modified: **No** (the verified commit was executed read-only without modifying any source files).

### Adjustments attempted

| What stopped literal run | Adjustment applied | Suggested repository change |
|---|---|---|
| No literally copyable installation code block was admitted from README.md. | Installed standard Ubuntu 22.04 C/C++ build packages and ran CMake against the root `CMakeLists.txt` shipped in the commit. | Add a copyable CMake installation block (`cmake -B build && cmake --build build`) to README.md. |
| Repository contains `.gitmodules`, but README.md did not specify `--recursive`. | Initialized Git submodules (`git submodule update --init --recursive`) before building. | Document `git clone --recursive <repo-url>` in README.md. |

## Run details

- Source: `https://github.com/gymreklab/GangSTR` @ `6ea9b2b8daca51dcab1f0e46210622b94b52ff17`
- Environment: ubuntu-22.04 (`Dockerfile`)
- Generated: 2026-12-17T20:44:31+00:00
- Upstream: The verified commit is the head of `master`.
- CI run: https://github.com/Tfronta/strhub-verified-next/actions/runs/50152557812

## Reference sample scope

Reference sample scope: STRhub's standard reference dataset is a bounded genomic slice on GRCh38/hg38 covering a defined subset of STR panel loci rather than a whole-genome alignment. Programs targeting loci outside that slice, or requiring genome-wide background depth distributions, may emit zero calls or unverified content on this sample without implying a software defect.

## Verification matrix

| Leg | Available | Result | Errors reported | Dataset |
|---|---|---|---|---|
| External data | N/A | N/A | — | None |
| Tool's own example | N/A | N/A | — | — |

## Evidence

What this run's configuration rests on, each item at the verified commit. Open any of them to check the claim it supports.
- Install method: [`CMakeLists.txt`](https://github.com/gymreklab/GangSTR/blob/6ea9b2b8daca51dcab1f0e46210622b94b52ff17/CMakeLists.txt)
- Fallback environment: [`README.md` line 18](https://github.com/gymreklab/GangSTR/blob/6ea9b2b8daca51dcab1f0e46210622b94b52ff17/README.md#L18): `A Docker with GangSTR plus the dumpSTR filtering tool installed is available at [gymreklab/str-toolkit](https://hub.docker.com/r/gymreklab/str-toolkit) from Docker hub.`
- Run command: [`README.md` line 101](https://github.com/gymreklab/GangSTR/blob/6ea9b2b8daca51dcab1f0e46210622b94b52ff17/README.md#L101): `GangSTR --bam file.bam`
- Example data: [`test/HTT.bed`](https://github.com/gymreklab/GangSTR/blob/6ea9b2b8daca51dcab1f0e46210622b94b52ff17/test/HTT.bed)
- Example data: [`test/alignment/nc190_25.sorted.bam`](https://github.com/gymreklab/GangSTR/blob/6ea9b2b8daca51dcab1f0e46210622b94b52ff17/test/alignment/nc190_25.sorted.bam)
- Example data: [`test/alignment/nc10_25.sorted.bam`](https://github.com/gymreklab/GangSTR/blob/6ea9b2b8daca51dcab1f0e46210622b94b52ff17/test/alignment/nc10_25.sorted.bam)
- Example data: [`test/alignment/nc30_15.sorted.bam`](https://github.com/gymreklab/GangSTR/blob/6ea9b2b8daca51dcab1f0e46210622b94b52ff17/test/alignment/nc30_15.sorted.bam)
- Example data: [`experimental/supplement_bed/hg38_codis.bed`](https://github.com/gymreklab/GangSTR/blob/6ea9b2b8daca51dcab1f0e46210622b94b52ff17/experimental/supplement_bed/hg38_codis.bed)
- Documented input: [`README.md` line 6](https://github.com/gymreklab/GangSTR/blob/6ea9b2b8daca51dcab1f0e46210622b94b52ff17/README.md#L6): `GangSTR takes aligned reads (BAM) and a set of repeats in the reference genome as input and outputs a VCF file containing genotypes for each locus.`

## Provenance of this trial (upstream vs. STRhub choices)

### From upstream documentation

- Install (cmake): `repo_file:CMakeLists.txt`
- Command: `README.md:L101-L104`
- Input format: `bam` (`README.md:L6`)
- Supported platforms: illumina (`README.md:L4`)
- Reference assembly: `both` (`README.md:L187`)
- Regions schema: `bed5_period_motif` (`README.md:L176-L190`)

### Mechanically derived bindings

- `file.bam` -> `/data/in/input.bam` (declared dataset mount)
- `ref.fa` -> `/data/ref/hg38.fa` (registered reference genome mount)
- `regions.bed` -> `/data/in/regions.bed` (registered regions file (bed5_period_motif))
- Regions layout `bed5_period_motif` matched `bed5_period_motif` (`README.md:L176-L190`)

### Selected by STRhub for this trial

- Dataset selected by STRhub: `illumina-bam-hg38` — STRhub selected 'illumina-bam-hg38' as compatible with upstream input 'bam' and platform 'illumina'
- Platform used: `illumina` (the documentation states short reads and names no platform; STRhub selected the dataset registry's short-read default `illumina-bam-hg38`)
- Regions file mounted: `bed5_period_motif`

## What this run needed beyond the repository

The result above describes a run configured as follows. Anyone repeating it needs the same things.

- A target-regions catalog (bed5_period_motif layout): the documented command reads a locus definition file, and STRhub mounted its shared reference panel catalog matching the documented schema.

## Notes from reading the repository

Recorded automatically from the tool's public files when this run was configured. **Not verified by execution**, and not part of the gates above. Useful for what to check by hand.

- Environment: no proven installation profile; STRhub did not manufacture installation steps.
- Input: the README documents BAM (line 6); this plan selects STRhub's illumina-bam-hg38 reference data. The documentation states short reads and names no sequencing platform; illumina-bam-hg38 is the dataset registry's short-read default.
- Regions catalog: STRhub supplied its shared 'bed5_period_motif' locus catalog (/data/in/regions.*) matching the schema documented by upstream.
- read_path: file.bam -> /data/in/input.bam.
- reference_path: ref.fa -> /data/ref/hg38.fa.
- regions_path: regions.bed -> /data/in/regions.bed.
- Run command: the README's own command, rewritten to STRhub's mounts; the capture wrapper is planned only if the procedure review passes.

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

