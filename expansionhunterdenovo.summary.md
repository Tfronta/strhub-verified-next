# STRhub Verified: ExpansionHunterDenovo (expansionhunterdenovo)

**Does not run as documented: stops at install.**

## As it is in the repository

**Step 1, the documented run: As documented, it does not run.** The environment did not build from the declared install steps. That does not mean the tool does not work. It means a third party following the repository documentation at this commit cannot run it from start to finish. We suggest updating the documentation, or the step where it broke, so you can try the link again on the new commit.

**Verdict: Fails.** The environment did not build from the declared install steps.

What stopped it, and what its owner can be asked:

- The environment did not build from the install steps found in the repository.
  - The tool's owner: open an issue, "Build fails from a clean checkout".

Reached **Available**: the pinned public source exists.

### Gates

| Gate | Status | Meaning |
|---|---|---|
| Available | PASS | the pinned public source exists |
| Installs | — | the environment builds from source |
| Runs | — | it executes end-to-end without crashing |
| Runs + Expected IO | — | it produces a non-empty file in the declared format |
| Runs + Plausible output | — | its output looks like plausible genotype-bearing data (declared columns, DNA sequences, integer read counts, and enough recognisable forensic loci) |

### It did not build from source

STRhub tried to build the tool from its source at the pinned commit, following the build steps the repository declares, and the build failed. Nothing below the Installs gate ran.

What this means:

- **If you are trying to run it:** A build from source at this commit stopped in a clean environment; the observed build log lines are cited below.
- **If you are reviewing a paper:** Nothing ran, so this says nothing about the software's output. It records that this build attempt stopped at the Installs stage and cites the observed build log lines below.
- **If you maintain it:** Observed in the build log: the build stopped on missing packages, headers, or declared build steps during the executed install sequence. Whether the omission originates in the upstream documentation, an implicit dependency, or environment differences is not automatically determined from the log alone. Re-verifying after updating the repository is free.

What failed:

| What happened | Times | What the log establishes |
|---|---|---|
| Command not found: cmake | 2 | Observed: 'cmake' was not found on PATH after running the documented installation steps. Declare the package providing 'cmake' or add its install directory to PATH in the installation instructions. |

Full build output: [`expansionhunterdenovo.log-build.txt`](expansionhunterdenovo.log-build.txt)

### Author-documented warnings and limitations

Quoted from the repository's README at the verified commit. STRhub did not establish any of this by running the tool; it is the author's own note about their own software.

**Limitations** (README line 36)

> - STRs shorter than the read length are ignored; the program is appropriate
> only for detecting expansions that exceed the read length.
> - The location of each reported STR is approximate (up to about 500bp-1Kbp)
> - STRs are not genotyped; the program reports a depth-normalized count of reads
> originating inside each STR; this count can be used as a very approximate
> measure of the repeat length
> - To achieve best results all samples must be sequenced on the same instrument
> to similar coverage, have the same read and fragment lengths, and be subjected
> to the same computational pre-processing (e.g.…

### Planned command

The run step was skipped. This command was not executed by that step.

```
cd '.' && touch /tmp/.strhub_mark && ( set -o pipefail; ExpansionHunterDenovo profile --reads /data/in/input.bam --reference /data/ref/hg38.fa --output-prefix output --min-anchor-mapq 50 --max-irr-mapq 40 ); rc=$?; find . -xdev -type f -newer /tmp/.strhub_mark -size +0 ! -path './.git/*' ! -path './proc/*' ! -path './sys/*' ! -path './dev/*' ! -path './data/*' ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name '*.pyo' 2>/dev/null | head -500 | while IFS= read -r f; do mkdir -p "/data/out/$(dirname "$f")" && cp "$f" "/data/out/$f"; done; exit $rc
```
- Log (build): [`expansionhunterdenovo.log-build.txt`](expansionhunterdenovo.log-build.txt)
- Log (assisted-build): [`expansionhunterdenovo.log-assisted-build.txt`](expansionhunterdenovo.log-assisted-build.txt)

## 2. Automated run with suggested documentation adjustments

- Outcome: **Stopped at Available** (`available`)
- Source code modified: **No** (the verified commit was executed read-only without modifying any source files).

### Adjustments attempted

| What stopped literal run | Adjustment applied | Suggested repository change |
|---|---|---|
| Build failed due to undeclared system packages (missing command `cmake`). | Installed standard Ubuntu 22.04 build packages: `cmake autoconf automake libtool pkg-config zlib1g-dev libbz2-dev liblzma-dev libdeflate-dev libcurl4-openssl-dev libssl-dev libgtest-dev libncurses5-dev`. | Add `sudo apt-get update && sudo apt-get install -y cmake autoconf automake libtool pkg-config zlib1g-dev libbz2-dev liblzma-dev libdeflate-dev libcurl4-openssl-dev libssl-dev libgtest-dev libncurses5-dev` to README.md. |

## Run details

- Source: `https://github.com/Illumina/ExpansionHunterDenovo` @ `5a48ed8b6dceb8d772f702e239c5afede9d5108c`
- Environment: ubuntu-22.04 (`Dockerfile`)
- Generated: 2026-12-16T18:19:40+00:00
- Upstream: The verified commit is 7 commit(s) behind `master`. That is context, not a fault: a pinned release is often meant to sit behind, and the attestation describes the commit it names.
- CI run: https://github.com/Tfronta/strhub-verified-next/actions/runs/49869954526

## Reference sample scope

Reference sample scope: STRhub's standard reference dataset is a bounded genomic slice on GRCh38/hg38 covering a defined subset of STR panel loci rather than a whole-genome alignment. Programs targeting loci outside that slice, or requiring genome-wide background depth distributions, may emit zero calls or unverified content on this sample without implying a software defect.

## Verification matrix

| Leg | Available | Result | Errors reported | Dataset |
|---|---|---|---|---|
| External data | yes | — | — | Illumina BAM (hg38), NA12878 (autosomal, female) |
| Tool's own example | N/A | N/A | — | — |

## Evidence

What this run's configuration rests on, each item at the verified commit. Open any of them to check the claim it supports.
- Run command: [`documentation/05_Computing_profiles.md` line 35](https://github.com/Illumina/ExpansionHunterDenovo/blob/5a48ed8b6dceb8d772f702e239c5afede9d5108c/documentation/05_Computing_profiles.md#L35): `ExpansionHunterDenovo profile \`
- Example data: [`examples/outlier/reference.fasta`](https://github.com/Illumina/ExpansionHunterDenovo/blob/5a48ed8b6dceb8d772f702e239c5afede9d5108c/examples/outlier/reference.fasta)
- Example data: [`examples/case-control/reference.fasta`](https://github.com/Illumina/ExpansionHunterDenovo/blob/5a48ed8b6dceb8d772f702e239c5afede9d5108c/examples/case-control/reference.fasta)
- Example data: [`examples/outlier/bamlets/sample10.bam`](https://github.com/Illumina/ExpansionHunterDenovo/blob/5a48ed8b6dceb8d772f702e239c5afede9d5108c/examples/outlier/bamlets/sample10.bam)
- Example data: [`examples/outlier/bamlets/sample12.bam`](https://github.com/Illumina/ExpansionHunterDenovo/blob/5a48ed8b6dceb8d772f702e239c5afede9d5108c/examples/outlier/bamlets/sample12.bam)
- Example data: [`examples/outlier/bamlets/sample14.bam`](https://github.com/Illumina/ExpansionHunterDenovo/blob/5a48ed8b6dceb8d772f702e239c5afede9d5108c/examples/outlier/bamlets/sample14.bam)
- Known issue: [`README.md` line 36](https://github.com/Illumina/ExpansionHunterDenovo/blob/5a48ed8b6dceb8d772f702e239c5afede9d5108c/README.md#L36): `Limitations`
- Documented input: [`README.md` line 10](https://github.com/Illumina/ExpansionHunterDenovo/blob/5a48ed8b6dceb8d772f702e239c5afede9d5108c/README.md#L10): `During the first step, genome-wide STR profiles are extracted from the input BAM`

## Provenance of this trial (upstream vs. STRhub choices)

### From upstream documentation

- Install (release_binary): `documentation/02_Installation.md:L19-L30`
- Command: `documentation/05_Computing_profiles.md:L35`
- Input format: `bam` (`README.md:L10`)
- Supported platforms: illumina (`README.md:L5`)
- Reference assembly: `both` (`documentation/08_Annotation.md:L41`)

### Mechanically derived bindings

- `input.bam` -> `/data/in/input.bam` (declared dataset mount)
- `reference.fasta` -> `/data/ref/hg38.fa` (registered reference genome mount)

### Selected by STRhub for this trial

- Dataset selected by STRhub: `illumina-bam-hg38` — STRhub selected 'illumina-bam-hg38' as compatible with upstream input 'bam' and platform 'illumina'
- Platform used: `illumina` (the documentation states short reads and names no platform; STRhub selected the dataset registry's short-read default `illumina-bam-hg38`)
- Base environment supplied by STRhub: `ubuntu:22.04@sha256:b000e69a50ff940390233025e7a337fb8469b509e2334fa4d018ac30f3e18cdb`; added beyond plain Ubuntu: minimal build toolchain: ca-certificates, curl, git, build-essential, python3, python3-pip, python3-venv (no tool-specific libraries)

## What this run needed beyond the repository

The result above describes a run configured as follows. Anyone repeating it needs the same things.

- Test data: a public reference sample was selected, but was not executed because installation did not complete.
- A base environment for the documented installation: STRhub ran the repository's install commands unchanged on constant baseline ubuntu:22.04@b000e69a50ff, noninteractive apt-get update, ca-certificates, curl, git, build-essential, python3, python3-pip, python3-venv. Base-image and package versions are not frozen by the commands.

## Notes from reading the repository

Recorded automatically from the tool's public files when this run was configured. **Not verified by execution**, and not part of the gates above. Useful for what to check by hand.

- Environment: documented install transcribed unchanged into STRhub's carrier (constant baseline ubuntu:22.04@b000e69a50ff, noninteractive apt-get update, ca-certificates, curl, git, build-essential, python3, python3-pip, python3-venv).
- Input: the README documents BAM (line 10); this plan selects STRhub's illumina-bam-hg38 reference data. The documentation states short reads and names no sequencing platform; illumina-bam-hg38 is the dataset registry's short-read default.
- read_path: input.bam -> /data/in/input.bam.
- reference_path: reference.fasta -> /data/ref/hg38.fa.
- Run command: the one documented in documentation/05_Computing_profiles.md (line 35), rewritten to STRhub's mounts; the capture wrapper is planned only if the procedure review passes.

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

