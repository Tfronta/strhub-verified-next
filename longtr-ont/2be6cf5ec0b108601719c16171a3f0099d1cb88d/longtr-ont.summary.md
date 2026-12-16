# STRhub Verified: LongTR (longtr-ont)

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

### Planned command

The run step was skipped. This command was not executed by that step.

```
cd '.' && touch /tmp/.strhub_mark && ( set -o pipefail; ./LongTR --bams             run1.bam,run2.bam,run3.bam,run4.cram --fasta            /data/ref/hg38.fa --regions          /data/in/regions.bed --tr-vcf           tr_calls.vcf.gz --bam-samps        SAMPLE1,SAMPLE1,SAMPLE2,SAMPLE3 --bam-libs         LIB1,LIB2,LIB3,LIB4 ); rc=$?; find . -xdev -type f -newer /tmp/.strhub_mark -size +0 ! -path './.git/*' ! -path './proc/*' ! -path './sys/*' ! -path './dev/*' ! -path './data/*' ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name '*.pyo' 2>/dev/null | head -500 | while IFS= read -r f; do mkdir -p "/data/out/$(dirname "$f")" && cp "$f" "/data/out/$f"; done; exit $rc
```
- Log (build): [`longtr-ont.log-build.txt`](longtr-ont.log-build.txt)

## 2. Automated run with suggested documentation adjustments

- Outcome: **Evaluated automatically (container run not launched)**
- Diagnostic: Automated Run 2 inspected the Run 1 build log, and the compilation failure did not match a standard system package, submodule, or Python version adjustment.

## Run details

- Source: `https://github.com/gymrek-lab/LongTR` @ `2be6cf5ec0b108601719c16171a3f0099d1cb88d`
- Environment: ubuntu-22.04 (`Dockerfile`)
- Generated: 2026-12-16T18:22:06+00:00
- Upstream: The verified commit is 8 commit(s) behind `master`. That is context, not a fault: a pinned release is often meant to sit behind, and the attestation describes the commit it names.
- CI run: https://github.com/Tfronta/strhub-verified-next/actions/runs/49870006228

## Reference sample scope

Reference sample scope: STRhub's standard reference dataset is a bounded genomic slice on GRCh38/hg38 covering a defined subset of STR panel loci rather than a whole-genome alignment. Programs targeting loci outside that slice, or requiring genome-wide background depth distributions, may emit zero calls or unverified content on this sample without implying a software defect.

## Verification matrix

| Leg | Available | Result | Errors reported | Dataset |
|---|---|---|---|---|
| External data | N/A | N/A | — | None |
| Tool's own example | N/A | N/A | — | — |

## Evidence

What this run's configuration rests on, each item at the verified commit. Open any of them to check the claim it supports.
- Install method: [`Makefile`](https://github.com/gymrek-lab/LongTR/blob/2be6cf5ec0b108601719c16171a3f0099d1cb88d/Makefile)
- Run command: [`README.md` line 127](https://github.com/gymrek-lab/LongTR/blob/2be6cf5ec0b108601719c16171a3f0099d1cb88d/README.md#L127): `./LongTR --bams             run1.bam,run2.bam,run3.bam,run4.cram`
- Example data: [`test/input/chr1_regions.bed`](https://github.com/gymrek-lab/LongTR/blob/2be6cf5ec0b108601719c16171a3f0099d1cb88d/test/input/chr1_regions.bed)
- Example data: [`test/input/chr1_regions_v2.bed`](https://github.com/gymrek-lab/LongTR/blob/2be6cf5ec0b108601719c16171a3f0099d1cb88d/test/input/chr1_regions_v2.bed)
- Example data: [`test_data/test_regions_hg38.bed`](https://github.com/gymrek-lab/LongTR/blob/2be6cf5ec0b108601719c16171a3f0099d1cb88d/test_data/test_regions_hg38.bed)
- Example data: [`test_data/HG002_sample_reads.bam`](https://github.com/gymrek-lab/LongTR/blob/2be6cf5ec0b108601719c16171a3f0099d1cb88d/test_data/HG002_sample_reads.bam)
- Example data: [`test_data/HG004_sample_reads.bam`](https://github.com/gymrek-lab/LongTR/blob/2be6cf5ec0b108601719c16171a3f0099d1cb88d/test_data/HG004_sample_reads.bam)
- Documented input: [`README.md` line 35](https://github.com/gymrek-lab/LongTR/blob/2be6cf5ec0b108601719c16171a3f0099d1cb88d/README.md#L35): `./LongTR --bams             long_read_sample1.bam,long_read_sample2.bam,...`

## Provenance of this trial (upstream vs. STRhub choices)

### From upstream documentation

- Install (make): `README.md:L25`
- Command: `README.md:L127-L132`
- Input format: `bam` (`README.md:L35`)
- Supported platforms: ont (`README.md:L1`), pacbio (`README.md:L1`)
- Reference assembly: not specified in repository documentation
- Regions schema: `motif` (`README.md:L142-L155`)

### Mechanically derived bindings

- `genome.fa` -> `/data/ref/hg38.fa` (registered reference genome mount)
- `tr_regions.bed` -> `/data/in/regions.bed` (registered regions file (motif))
- Regions layout `motif` matched `motif` (`README.md:L142-L155`)

### Selected by STRhub for this trial

- Dataset selected by STRhub: `ont-bam-hg38` — STRhub selected 'ont-bam-hg38' as compatible with upstream input 'bam' and platform 'ont'
- Platform chosen by STRhub: `ont` from documented platforms (ont, pacbio)
- Assembly chosen by STRhub: `hg38` (upstream unspecified; STRhub staged coherent BAM, FASTA and regions on hg38)
- Regions file mounted: `motif`
- Base environment supplied by STRhub: `ubuntu:22.04@sha256:b000e69a50ff940390233025e7a337fb8469b509e2334fa4d018ac30f3e18cdb`; added beyond plain Ubuntu: minimal build toolchain: ca-certificates, curl, git, build-essential, python3, python3-pip, python3-venv (no tool-specific libraries)

## What this run needed beyond the repository

The result above describes a run configured as follows. Anyone repeating it needs the same things.

- A base environment for the documented installation: STRhub ran the repository's install commands unchanged on constant baseline ubuntu:22.04@b000e69a50ff, noninteractive apt-get update, ca-certificates, curl, git, build-essential, python3, python3-pip, python3-venv. Base-image and package versions are not frozen by the commands.
- A target-regions catalog (motif layout): the documented command reads a locus definition file, and STRhub mounted its shared reference panel catalog matching the documented schema.

## Notes from reading the repository

Recorded automatically from the tool's public files when this run was configured. **Not verified by execution**, and not part of the gates above. Useful for what to check by hand.

- Environment: documented install transcribed unchanged into STRhub's carrier (constant baseline ubuntu:22.04@b000e69a50ff, noninteractive apt-get update, ca-certificates, curl, git, build-essential, python3, python3-pip, python3-venv).
- Input: the README documents BAM (line 35); this plan selects STRhub's ont-bam-hg38 reference data. Supported platforms documented: ont, pacbio; STRhub selected ont for this trial.
- Regions catalog: STRhub supplied its shared 'motif' locus catalog (/data/in/regions.*) matching the schema documented by upstream.
- reference_path: genome.fa -> /data/ref/hg38.fa.
- regions_path: tr_regions.bed -> /data/in/regions.bed.
- Evaluator limitation: input list cardinality is not changed to fit one available sample.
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

