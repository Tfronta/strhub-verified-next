# STRhub Verified: HipSTR (hipstr)

**Runs with adjustments.**

## As it is in the repository

**Step 1, the documented run: STRhub could not attempt the documented run.** This evaluator cannot establish that the cited command reads the declared reference input; no config or input list was rewritten to make it do so. Input list cardinality is not changed to fit one available sample. Automatic verification stopped at this scope boundary without executing or faulting the software. The limitation is ours. Nothing here is a finding about the tool.

**Verdict: Could not be determined.** This evaluator cannot establish that the cited command reads the declared reference input; no config or input list was rewritten to make it do so. Input list cardinality is not changed to fit one available sample. Automatic verification stopped at this scope boundary without executing or faulting the software.

Reached **Installs**: the environment builds from source.

### Gates

| Gate | Status | Meaning |
|---|---|---|
| Available | PASS | the pinned public source exists |
| Installs | PASS | the environment builds from source |
| Runs | — | it executes end-to-end without crashing |
| Runs + Expected IO | — | it produces a non-empty file in the declared format |
| Runs + Plausible output | — | its output looks like plausible genotype-bearing data (declared columns, DNA sequences, integer read counts, and enough recognisable forensic loci) |

### Planned command

The run step was skipped. This command was not executed by that step.

```
cd '.' && touch /tmp/.strhub_mark && ( set -o pipefail; ./HipSTR --bams          run1.bam,run2.bam,run3.bam,run4.bam --fasta         /data/ref/hg38.fa --regions       /data/in/regions.bed --str-vcf       str_calls.vcf.gz ); rc=$?; find . -xdev -type f -newer /tmp/.strhub_mark -size +0 ! -path './.git/*' ! -path './proc/*' ! -path './sys/*' ! -path './dev/*' ! -path './data/*' ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name '*.pyo' 2>/dev/null | head -500 | while IFS= read -r f; do mkdir -p "/data/out/$(dirname "$f")" && cp "$f" "/data/out/$f"; done; exit $rc
```
- Log (build): [`hipstr.log-build.txt`](hipstr.log-build.txt)
- Log (assisted-build): [`hipstr.log-assisted-build.txt`](hipstr.log-assisted-build.txt)
- Log (assisted-external): [`hipstr.log-assisted-external.txt`](hipstr.log-assisted-external.txt)
- Log (assisted-run-1): [`hipstr.log-assisted-run-1-illumina-bam-hg38.txt`](hipstr.log-assisted-run-1-illumina-bam-hg38.txt)

## 2. Automated run with suggested documentation adjustments

- Outcome: **PASS: Runs with adjustments** (`content`)
- Source code modified: **No** (the verified commit was executed read-only without modifying any source files).

### Adjustments applied

| What stopped literal run | Adjustment applied | Suggested repository change |
|---|---|---|
| The documented command passes a multi-sample comma-separated input list. | Collapsed the multi-sample input list to the single reference sample `/data/in/input.bam`. | Include a single-sample invocation example in README.md alongside multi-sample syntax. |

### Verified commands (reproducible today)

```bash
apt install make g++ zlib1g-dev libhts-dev libbz2-dev liblzma-dev
make
./HipSTR --bams          /data/in/input.bam --fasta         /data/ref/hg38.fa --regions       /data/in/regions.bed --str-vcf       str_calls.vcf.gz
```

### Suggested README.md block

## Installation

```bash
git clone https://github.com/tfwillems/HipSTR
cd HipSTR
apt install make g++ zlib1g-dev libhts-dev libbz2-dev liblzma-dev
make
```

## Usage

```bash
./HipSTR --bams sample.bam --fasta hg38.fa --regions regions.bed --str-vcf str_calls.vcf.gz
```

### Assisted output preview (`str_calls.vcf.gz`, 7482 bytes)

```text
##fileformat=VCFv4.1
##command=HipSTR-v0.7 --bams /data/in/input.bam --fasta /data/ref/hg38.fa --regions /data/in/regions.bed --str-vcf str_calls.vcf.gz
##reference=/data/ref/hg38.fa
##contig=<ID=chr1,length=248956422>
# ... (489 VCF meta-header lines omitted) ...
#CHROM	POS	ID	REF	ALT	QUAL	FILTER	INFO	FORMAT	NA12878
chr1	230769616	D1S1656	CCTATCTATCTATCTATCTATCTATCTATCTATCTATCTATCTATCTATCTATCTATCTATCTATCTA	CCTATCTATCTATCTATCTATCTATCTATCTATCTATCTATCTATCTATCTATCTA,CCTATCTATCTATCTATCTATCTATCTATCTATCTATCTATCTATCATCTATCTATCTATCTA	.	.	INFRAME_PGEOM=0.95;INFR…
chr10	129294244	D10S1248	GGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAA	GGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAA,GGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAAGGAA	.	.	INFRAME_PGEOM=0.97;INFRAME_UP=0.…
chr11	2171088	TH01	AATGAATGAATGAATGAATGAATGAATG	AATGAATGAATGAATGAATGAATGATGAATGAATGAATG	.	.	INFRAME_PGEOM=0.95;INFRAME_UP=0.01;INFRAME_DOWN=0.01;OUTFRAME_PGEOM=0.95;OUTFRAME_UP=0.01;OUTFRAME_DOWN=0.01;START=2171088;END=2171115;PERIOD=4;NSKI…
chr12	5983969	vWA	TAGATGGATAGATAGATAGATAGATAGATAGATAGATAGATAGATAGATAGACAGACAGACAGACAGACAGATAGA	TAGATGGATAGATAGATAGATAGATAGATAGATAGATAGATAGATAGATAGACAGACAGACAGATAGA,TAGATGGATAGATAGATAGATAGATAGATAGATAGATAGATAGATAGATAGATAGACAGACAGACAGACAGATAGA…
chr12	12297020	D12S391	AGATAGATAGATAGATAGATAGATAGATAGATAGATAGATAGATAGACAGACAGACAGACAGACAGACAGACAGAT	AGATAGATAGATAGATAGATAGATAGATAGATAGATAGACAGACAGACAGACAGACAGACAGAT,AGATAGATAGATAGATAGATAGATAGATAGATAGATAGATAGACAGACAGACAGACAGACAGACAGAT	.	.	IN…
chr13	82148025	D13S317	TATCTATCTATCTATCTATCTATCTATCTATCTATCTATCTATCA	TATCTATCTATCTATCTATCTATCTATCTATCTATCTATCTATCTATCT	.	.	INFRAME_PGEOM=0.98;INFRAME_UP=0.02;INFRAME_DOWN=0.02;OUTFRAME_PGEOM=0.95;OUTFRAME_UP=0.01;OUTFRAME_DOWN=0.01;START=82…
chr15	96831014	PentaE	TTCTTTTCTTTTCTTTTCTTTTCTTT	TTCTTTTCTTTTCTTTTCTTTTCTTTTCTTTTCTTT,TTCTTTTCTTTTCTTTTCTTTTCTTTTCTTTTCTTTTCTTTTCTTTTCTTTTCTTTTCTTT	.	.	INFRAME_PGEOM=0.95;INFRAME_UP=0.01;INFRAME_DOWN=0.01;OUTFRAME_PGEOM=0.95;OUTFRAME_UP=0.0…
chr16	86352702	D16S539	GATAGATAGATAGATAGATAGATAGATAGATAGATAGATAGATA	GATAGATAGATAGATAGATAGATAGATAGATAGATAGATA	.	.	INFRAME_PGEOM=0.97;INFRAME_UP=0.01;INFRAME_DOWN=0.01;OUTFRAME_PGEOM=0.95;OUTFRAME_UP=0.01;OUTFRAME_DOWN=0.01;START=86352702;END…
chr18	63281667	D18S51	AGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAA	AGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAA,AGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAAAGAA	.	.	INFRAME…
chr19	29926235	D19S433	CCTTCCTTCCTTCCTTCCTTCCTTCCTTCCTTCCTTCCTTCCTTCCTTCCTACCTTCTTTCCTT	CCTTCCTTCCTTCCTTCCTTCCTTCCTTCCTTCCTTCCTTCCTACCTTCTTTCCTT	.	.	INFRAME_PGEOM=0.83;INFRAME_UP=0.01;INFRAME_DOWN=0.01;OUTFRAME_PGEOM=0.95;OUTFRAME_UP=0.01;O…
chr2	1489653	TPOX	AATGAATGAATGAATGAATGAATGAATGAATG	.	.	.	INFRAME_PGEOM=0.95;INFRAME_UP=0.01;INFRAME_DOWN=0.01;OUTFRAME_PGEOM=0.95;OUTFRAME_UP=0.01;OUTFRAME_DOWN=0.01;START=1489653;END=1489684;PERIOD=4;NSKIP=0;NFILT=0;DP=255;DSNP=0;DSTUTTER=…
chr2	68011947	D2S441	TCTATCTATCTATCTATCTATCTATCTATCTATCTATCTATCTATCTA	TCTATCTATCTATCTATCTATCTATCTATCTATCTATCTATCTA,TCTATCTATCTATCTATCTATCTATCTATCTATCTATCTATCTATTTATCTATCTA	.	.	INFRAME_PGEOM=0.95;INFRAME_UP=0.01;INFRAME_DOWN=0.01;OUTFRAME_PG…
```

## Run details

- Source: `https://github.com/tfwillems/HipSTR` @ `12e989be4a8f9ab59f0c4c5da3784b82018cac82`
- Environment: ubuntu-22.04 (`Dockerfile`)
- Generated: 2026-12-16T20:01:51+00:00
- Upstream: The verified commit is 1 commit(s) behind `master`. That is context, not a fault: a pinned release is often meant to sit behind, and the attestation describes the commit it names.
- CI run: https://github.com/Tfronta/strhub-verified-next/actions/runs/49890669859

## Reference sample scope

Reference sample scope: STRhub's standard reference dataset is a bounded genomic slice on GRCh38/hg38 covering a defined subset of STR panel loci rather than a whole-genome alignment. Programs targeting loci outside that slice, or requiring genome-wide background depth distributions, may emit zero calls or unverified content on this sample without implying a software defect.

## Verification matrix

| Leg | Available | Result | Errors reported | Dataset |
|---|---|---|---|---|
| External data | N/A | N/A | — | None |
| Tool's own example | N/A | N/A | — | — |

## Evidence

What this run's configuration rests on, each item at the verified commit. Open any of them to check the claim it supports.
- Install method: [`Makefile`](https://github.com/tfwillems/HipSTR/blob/12e989be4a8f9ab59f0c4c5da3784b82018cac82/Makefile)
- Run command: [`README.md` line 69](https://github.com/tfwillems/HipSTR/blob/12e989be4a8f9ab59f0c4c5da3784b82018cac82/README.md#L69): `./HipSTR --bams          run1.bam,run2.bam,run3.bam,run4.bam`
- Example data: [`test/input/chr1_regions.bed`](https://github.com/tfwillems/HipSTR/blob/12e989be4a8f9ab59f0c4c5da3784b82018cac82/test/input/chr1_regions.bed)
- Example data: [`test/input/chr1_regions_v2.bed`](https://github.com/tfwillems/HipSTR/blob/12e989be4a8f9ab59f0c4c5da3784b82018cac82/test/input/chr1_regions_v2.bed)
- Example data: [`test/input/1kg.chr1.imputed.vcf.gz`](https://github.com/tfwillems/HipSTR/blob/12e989be4a8f9ab59f0c4c5da3784b82018cac82/test/input/1kg.chr1.imputed.vcf.gz)
- Documented input: [`README.md` line 69](https://github.com/tfwillems/HipSTR/blob/12e989be4a8f9ab59f0c4c5da3784b82018cac82/README.md#L69): `./HipSTR --bams          run1.bam,run2.bam,run3.bam,run4.bam`
- Platform advice: [`README.md` line 435](https://github.com/tfwillems/HipSTR/blob/12e989be4a8f9ab59f0c4c5da3784b82018cac82/README.md#L435): `We do not recommend running it on PacBio or Oxford Nanopore data, as the difference in error profiles will be problematic`

## Provenance of this trial (upstream vs. STRhub choices)

### From upstream documentation

- Install (make): `README.md:L49-L59`
- Command: `README.md:L69-L72`
- Input format: `bam` (`README.md:L69`)
- Supported platforms: illumina (`README.md:L36`)
- Reference assembly: not specified in repository documentation
- Regions schema: `bed6_period_copynum` (`README.md:L308-L322`)

### Mechanically derived bindings

- `genome.fa` -> `/data/ref/hg38.fa` (registered reference genome mount)
- `str_regions.bed` -> `/data/in/regions.bed` (registered regions file (bed6_period_copynum))
- Regions layout `bed6_period_copynum` matched `bed6_period_copynum` (`README.md:L308-L322`)

### Selected by STRhub for this trial

- Dataset selected by STRhub: `illumina-bam-hg38` — STRhub selected 'illumina-bam-hg38' as compatible with upstream input 'bam' and platform 'illumina'
- Platform used: `illumina` (single documented platform)
- Assembly chosen by STRhub: `hg38` (upstream unspecified; STRhub staged coherent BAM, FASTA and regions on hg38)
- Regions file mounted: `bed6_period_copynum`
- Base environment supplied by STRhub: `ubuntu:22.04@sha256:b000e69a50ff940390233025e7a337fb8469b509e2334fa4d018ac30f3e18cdb`; added beyond plain Ubuntu: minimal build toolchain: ca-certificates, curl, git, build-essential, python3, python3-pip, python3-venv (no tool-specific libraries)

## What this run needed beyond the repository

The result above describes a run configured as follows. Anyone repeating it needs the same things.

- Test data: no sample from the repository was used, so a public reference sample stood in.
- Base environment and assisted adjustments: STRhub ran the assisted verification on Ubuntu 22.04 with constant baseline ubuntu:22.04@b000e69a50ff, noninteractive apt-get update, ca-certificates, curl, git, build-essential, python3, python3-pip, python3-venv. Unpinned system and package versions can vary over time.
- A target-regions catalog (bed6_period_copynum layout): the documented command reads a locus definition file, and STRhub mounted its shared reference panel catalog matching the documented schema.
- A reference genome (GRCh38 / hg38): the command names one, and STRhub supplied the public reference copy.

## Notes from reading the repository

Recorded automatically from the tool's public files when this run was configured. **Not verified by execution**, and not part of the gates above. Useful for what to check by hand.

- Environment: documented install transcribed unchanged into STRhub's carrier (constant baseline ubuntu:22.04@b000e69a50ff, noninteractive apt-get update, ca-certificates, curl, git, build-essential, python3, python3-pip, python3-venv).
- Input: the README documents BAM (line 69); this plan selects STRhub's illumina-bam-hg38 reference data.
- Regions catalog: STRhub supplied its shared 'bed6_period_copynum' locus catalog (/data/in/regions.*) matching the schema documented by upstream.
- reference_path: genome.fa -> /data/ref/hg38.fa.
- regions_path: str_regions.bed -> /data/in/regions.bed.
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
- Short-read limitations apply (very long STR alleles may not span single short reads)

## Scope (read this)

Assessment of documented execution in the stated environment and output format. Concerns reproducible execution only; no claim of accuracy, casework fitness, or regulatory validation.

This is **not** a claim that the genotypes are correct, nor that the tool is fit for casework or meets any regulatory standard. Concordance against known truth is out of scope.

Verified automatically, in a clean environment, on the tool's public source at the pinned commit. This is a record of what happened, not an endorsement by the tool's author.

