# STRhub Verified: straglr (straglr-ont)

**Runs with adjustments.**

## As it is in the repository

**Step 1, the documented run: The documented installation succeeded; the example command could not run unamended.** The proposed way of running this tool did not work (cmd_not_found). That may be STRhub's reading of the README rather than the tool. The documented installation completed cleanly in an isolated container, and the runtime command was not executed. That does not mean the tool does not work: running the documented command unamended requires inputs or details not bundled in the repository checkout at this commit. We suggest adding it so you can try the link again on the new commit.

**Verdict: Could not be determined.** The proposed way of running this tool did not work (cmd_not_found). That may be STRhub's reading of the README rather than the tool.

What stopped it, and what its owner can be asked:

- The tool was installed but exited with an error when run.
  - The tool's owner: open an issue, "Documented command fails on a public reference sample".

Reached **Installs**: the environment builds from source.

### Gates

| Gate | Status | Meaning |
|---|---|---|
| Available | PASS | the pinned public source exists |
| Installs | PASS | the environment builds from source |
| Runs | — | it executes end-to-end without crashing |
| Runs + Expected IO | — | it produces a non-empty file in the declared format |
| Runs + Plausible output | — | its output looks like plausible genotype-bearing data (declared columns, DNA sequences, integer read counts, and enough recognisable forensic loci) |

### Errors reported during the run

The tool reported errors on 1 item(s) during the run.
This does not assess whether the results produced are correct.

| What happened | Times | Affected |
|---|---|---|
| Command not found | 1 | straglr.py |

Structural errors, such as a file that will not open, an unrecognized command-line flag, or an incomplete build, do not depend on the sample: a coverage-limited slice yields fewer reads, but it cannot cause them. These are not attributable to STRhub's reference sample.

A small test file in the tool's own repository lets a new user run it on their first day and see it working before trusting it with their own data, and it lets a verification run against the author's sample as well as STRhub's slice. Publishing the output that file should produce helps just as much: it shows what the results are meant to look like, which is what a reader needs to tell a correct run from one that merely finished.

These rows describe the configuration this run used, not the software: a result that stops for one of them says less about the tool than about the setup. Re-verifying after it changes is free. Each row above says what the log establishes.

### Command submitted to runner

The run step reported failure. This is the configured command submitted to that step; a failed step alone does not prove the program started.

```
cd '.' && touch /tmp/.strhub_mark && ( set -o pipefail; straglr.py /data/in/input.bam /data/ref/hg38.fa batch0001 --genotype_in_size --min_support 2 --loci /data/in/regions.bed --max_str_len 100 --max_num_clusters 2 --nprocs 32 ); rc=$?; find . -xdev -type f -newer /tmp/.strhub_mark -size +0 ! -path './.git/*' ! -path './proc/*' ! -path './sys/*' ! -path './dev/*' ! -path './data/*' ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name '*.pyo' 2>/dev/null | head -500 | while IFS= read -r f; do mkdir -p "/data/out/$(dirname "$f")" && cp "$f" "/data/out/$f"; done; exit $rc
```
- Log (external): [`straglr-ont.log-external.txt`](straglr-ont.log-external.txt)
- Log (build): [`straglr-ont.log-build.txt`](straglr-ont.log-build.txt)
- Log (assisted-build): [`straglr-ont.log-assisted-build.txt`](straglr-ont.log-assisted-build.txt)

## 2. Automated run with suggested documentation adjustments

- Outcome: **PASS: Runs with adjustments** (`content`)
- Source code modified: **No** (the verified commit was executed read-only without modifying any source files).

### Adjustments applied

| What stopped literal run | Adjustment applied | Suggested repository change |
|---|---|---|
| Conda environment commands installed dependencies without installing the repository's root Python package (`setup.py`), leaving CLI scripts off `$PATH`. | Installed the verified commit's Python package into the Conda environment (`python -m pip install --no-deps .`). | Add `pip install --no-deps .` after `conda activate` in README.md (or prefix `./` when invoking scripts from the cloned directory). |
| Positional read-file argument `sample.mm2.bam` has no explicit input flag, so the literal profile refused to guess it. | Bound positional read-file token `sample.mm2.bam` to `/data/in/input.bam`. | Document an explicit input flag (e.g. `--bam` / `-i`) if supported, or ship a small example file at `sample.mm2.bam` in the repository so the documented command runs verbatim. |

### Verified commands (reproducible today)

```bash
conda env create --name straglr --file=environment.yaml
conda activate straglr
python -m pip install --no-deps .
straglr.py /data/in/input.bam /data/ref/hg38.fa batch0001 --genotype_in_size --min_support 2 --loci /data/in/regions.bed --max_str_len 100 --max_num_clusters 2 --nprocs 32
```

### Suggested README.md block

## Installation

```bash
git clone https://github.com/bcgsc/straglr
cd straglr
conda env create --name straglr --file=environment.yaml
conda activate straglr
python -m pip install --no-deps .
```

## Usage

```bash
straglr.py sample.bam hg38.fa batch0001 --genotype_in_size --min_support 2 --loci regions.bed --max_str_len 100 --max_num_clusters 2 --nprocs 32
```

### Assisted output preview (`batch0001.tsv`, 93457 bytes)

```text
#2026-12-17_12:35:47 /opt/conda/envs/straglr/bin/straglr.py /data/in/input.bam /data/ref/hg38.fa batch0001 --genotype_in_size --min_support 2 --loci /data/in/regions.bed --max_str_len 100 --max_num_clusters 2 --nprocs 32
#chrom	start	end	target_repeat	locus	coverage	genotype	read_name	actual_repeat	copy_number	size	read_start	strand	allele	read_status
chr1	230769616	230769683	CTAT	chr1:230769616-230769683	31	48.0(29)	dbfa9ea3-9d40-4208-bc27-361e2f5fad9a	CTAT	14.0	56	32380	+	48.0	full
chr1	230769616	230769683	CTAT	chr1:230769616-230769683	31	48.0(29)	972a9dde-1b34-4e5b-b316-f53cfdfef3b7	CTAT	14.0	56	5633	-	48.0	full
chr1	230769616	230769683	CTAT	chr1:230769616-230769683	31	48.0(29)	ccadfb55-70f7-4558-a986-f9452943936b	CTAT	13.0	52	53149	+	48.0	full
chr1	230769616	230769683	CTAT	chr1:230769616-230769683	31	48.0(29)	65f8dbba-e139-4aae-965a-c1842bb01f24	CTAT	13.0	52	5319	-	48.0	full
chr1	230769616	230769683	CTAT	chr1:230769616-230769683	31	48.0(29)	abaea58b-feed-4179-b04a-3ba14f3f57c9	CTAT	13.0	52	48224	+	48.0	full
chr1	230769616	230769683	CTAT	chr1:230769616-230769683	31	48.0(29)	e65bcb5d-215d-496e-8ab2-b140e7f3c93f	CTAT	13.0	52	46542	-	48.0	full
chr1	230769616	230769683	CTAT	chr1:230769616-230769683	31	48.0(29)	68817558-0b2e-43ac-aceb-1b6264bfbe40	CTAT	13.0	52	20306	+	48.0	full
chr1	230769616	230769683	CTAT	chr1:230769616-230769683	31	48.0(29)	7a13a285-a5bd-4d06-8ae6-eb55d4e01ab7	CTAT	13.0	52	6231	+	48.0	full
chr1	230769616	230769683	CTAT	chr1:230769616-230769683	31	48.0(29)	c66dac53-6953-4a97-8258-8d66ddbbaae5	CTAT	13.0	52	5763	+	48.0	full
chr1	230769616	230769683	CTAT	chr1:230769616-230769683	31	48.0(29)	a6c908b9-d011-4786-8384-0d1d81cf7a62	CTAT	13.0	52	16263	-	48.0	full
chr1	230769616	230769683	CTAT	chr1:230769616-230769683	31	48.0(29)	acd65e7c-51f5-4719-be55-5ee0a4b366e0	CTAT	13.0	52	764	-	48.0	full
chr1	230769616	230769683	CTAT	chr1:230769616-230769683	31	48.0(29)	0e088d17-8a30-4321-a5e0-eb650aa3bf41	CTAT	13.0	52	1538	+	48.0	full
chr1	230769616	230769683	CTAT	chr1:230769616-230769683	31	48.0(29)	cdc3e3f9-3e0f-42b3-a6b3-278fb1f74d2d	CTAT	13.0	52	1123	+	48.0	full
chr1	230769616	230769683	CTAT	chr1:230769616-230769683	31	48.0(29)	a1650ccd-4aaa-4e3c-bb64-bf101ade6274	CTAT	12.0	48	18865	-	48.0	full
chr1	230769616	230769683	CTAT	chr1:230769616-230769683	31	48.0(29)	9500e763-5bd6-405a-b30f-6d58a0c76300	CTAT	12.0	48	4027	-	48.0	full
chr1	230769616	230769683	CTAT	chr1:230769616-230769683	31	48.0(29)	3d6a172a-9a64-4d9c-9886-1a70e7e38f70	CTAT	11.0	44	1101	-	48.0	full
```

## Run details

- Source: `https://github.com/bcgsc/straglr` @ `edfa209c79290475fbeb2d74edb2a68f0df8c99d`
- Environment: ubuntu-22.04 (`Dockerfile`)
- Generated: 2026-12-17T12:35:49+00:00
- Upstream: The verified commit is 1 commit(s) behind `master`. That is context, not a fault: a pinned release is often meant to sit behind, and the attestation describes the commit it names.
- CI run: https://github.com/Tfronta/strhub-verified-next/actions/runs/50053341625

## Reference sample scope

Reference sample scope: STRhub's standard reference dataset is a bounded genomic slice on GRCh38/hg38 covering a defined subset of STR panel loci rather than a whole-genome alignment. Programs targeting loci outside that slice, or requiring genome-wide background depth distributions, may emit zero calls or unverified content on this sample without implying a software defect.

## Verification matrix

| Leg | Available | Result | Errors reported | Dataset |
|---|---|---|---|---|
| External data | yes | — | yes | 1000 Genomes ONT, hg38 CODIS slice (R10 SUP) |
| Tool's own example | N/A | N/A | — | — |

## Evidence

What this run's configuration rests on, each item at the verified commit. Open any of them to check the claim it supports.
- Install method: [`environment.yaml`](https://github.com/bcgsc/straglr/blob/edfa209c79290475fbeb2d74edb2a68f0df8c99d/environment.yaml)
- Run command: [`README.md` line 88](https://github.com/bcgsc/straglr/blob/edfa209c79290475fbeb2d74edb2a68f0df8c99d/README.md#L88): `straglr.py sample.mm2.bam hg38.fa batch0001 --genotype_in_size --min_support 2 --loci batch0001.bed --max_str_len 100 --max_num_clusters 2 --nprocs 32`
- Example data: [`test/test.bed`](https://github.com/bcgsc/straglr/blob/edfa209c79290475fbeb2d74edb2a68f0df8c99d/test/test.bed)
- Example data: [`test/genome_scan.bed`](https://github.com/bcgsc/straglr/blob/edfa209c79290475fbeb2d74edb2a68f0df8c99d/test/genome_scan.bed)
- Example data: [`test/genotype.bed`](https://github.com/bcgsc/straglr/blob/edfa209c79290475fbeb2d74edb2a68f0df8c99d/test/genotype.bed)
- Example data: [`test/genotype.vcf`](https://github.com/bcgsc/straglr/blob/edfa209c79290475fbeb2d74edb2a68f0df8c99d/test/genotype.vcf)
- Example data: [`test/genome_scan.vcf`](https://github.com/bcgsc/straglr/blob/edfa209c79290475fbeb2d74edb2a68f0df8c99d/test/genome_scan.vcf)
- Documented input: [`README.md` line 25](https://github.com/bcgsc/straglr/blob/edfa209c79290475fbeb2d74edb2a68f0df8c99d/README.md#L25): `Long read alignments sorted by genomic coordinates in BAM format against the reference genome.`

## Provenance of this trial (upstream vs. STRhub choices)

### From upstream documentation

- Install (conda): `README.md:L12-L20`
- Command: `README.md:L88`
- Input format: `bam` (`README.md:L25`)
- Supported platforms: ont (`README.md:L3`)
- Reference assembly: `hg38` (`README.md:L69`)
- Regions schema: `motif` (`README.md:L34`)

### Mechanically derived bindings

- `sample.mm2.bam` -> `/data/in/input.bam` (declared dataset mount)
- `hg38.fa` -> `/data/ref/hg38.fa` (registered reference genome mount)
- `batch0001.bed` -> `/data/in/regions.bed` (registered regions file (motif))
- Regions layout `motif` matched `motif` (`README.md:L34`)

### Selected by STRhub for this trial

- Dataset selected by STRhub: `ont-bam-hg38` — STRhub selected 'ont-bam-hg38' as compatible with upstream input 'bam' and platform 'ont'
- Platform used: `ont` (the documentation states long reads and names no platform; STRhub selected the dataset registry's long-read default `ont-bam-hg38`; other registered long-read dataset(s) available on explicit selection (no automatic dataset retry): `pacbio-hifi-bam-hg38`)
- Regions file mounted: `motif`
- Base environment supplied by STRhub: `ubuntu:22.04@sha256:b000e69a50ff940390233025e7a337fb8469b509e2334fa4d018ac30f3e18cdb`; added beyond plain Ubuntu: Miniforge (conda, python, pip); minimal build toolchain: ca-certificates, curl, git, build-essential, python3, python3-pip, python3-venv (no tool-specific libraries)

## What this run needed beyond the repository

The result above describes a run configured as follows. Anyone repeating it needs the same things.

- Test data: no sample from the repository was used, so a public reference sample stood in.
- Base environment and assisted adjustments: STRhub ran the assisted verification on Ubuntu 22.04 with Python package installation in the active environment. Unpinned system and package versions can vary over time.
- A reference genome (GRCh38 / hg38): the command names one, and STRhub supplied the public reference copy.
- A target-regions catalog (motif layout): the documented command reads a locus definition file, and STRhub mounted its shared reference panel catalog matching the documented schema.

## Notes from reading the repository

Recorded automatically from the tool's public files when this run was configured. **Not verified by execution**, and not part of the gates above. Useful for what to check by hand.

- Environment: documented install transcribed unchanged into STRhub's carrier (constant baseline ubuntu:22.04@b000e69a50ff, noninteractive apt-get update, ca-certificates, curl, git, build-essential, python3, python3-pip, python3-venv; Miniforge 26.9.4-2 (bbaf16b3897d)).
- Input: the README documents BAM (line 25); this plan selects STRhub's ont-bam-hg38 reference data. The documentation states long reads and names no sequencing platform; ont-bam-hg38 is the dataset registry's long-read default.
- Regions catalog: STRhub supplied its shared 'motif' locus catalog (/data/in/regions.*) matching the schema documented by upstream.
- read_path: sample.mm2.bam -> /data/in/input.bam.
- reference_path: hg38.fa -> /data/ref/hg38.fa.
- regions_path: batch0001.bed -> /data/in/regions.bed.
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
- Long-read sequencing characteristics apply (basecalling accuracy, homopolymers, unphased reads, or extreme repeat expansions can affect allele resolution)

## Scope (read this)

Assessment of documented execution in the stated environment and output format. Concerns reproducible execution only; no claim of accuracy, casework fitness, or regulatory validation.

This is **not** a claim that the genotypes are correct, nor that the tool is fit for casework or meets any regulatory standard. Concordance against known truth is out of scope.

Verified automatically, in a clean environment, on the tool's public source at the pinned commit. This is a record of what happened, not an endorsement by the tool's author.

