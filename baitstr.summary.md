# STRhub Verified: BaitSTR (baitstr)

**Could not be determined.**

## As it is in the repository

**Step 1, the documented run: As documented, a third party cannot tell how to run it.** No repository document shows an installation this profile can transcribe literally; no missing step, dependency or choice was supplied by STRhub. Nothing was executed. That does not mean the tool does not work: what the guide asks for is missing from the repository documentation (README, linked docs, and build files) at this commit. We suggest adding it so you can try the link again on the new commit.

Missing from the commit, by the blocks docs/GUIA-PASO-1.md asks for:

- Installation, copyable

**Verdict: Could not be determined.** No repository document shows an installation this profile can transcribe literally; no missing step, dependency or choice was supplied by STRhub.

What stopped it, and what its owner can be asked:

- No repository document shows an installation this profile can transcribe literally; no missing step, dependency or choice was supplied by STRhub.
  - The tool's owner: open an issue, "Write the installation as commands that can be copied and run".

What the README does not say:

- The README does not describe the output file or its format.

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
cd '.' && touch /tmp/.strhub_mark && ( set -o pipefail; ../bin/select_STR_reads -i -n 3 -f 29  Illumina_100_500_1.fq Illumina_100_500_2.fq > reads.str.fq ); rc=$?; find . -xdev -type f -newer /tmp/.strhub_mark -size +0 ! -path './.git/*' ! -path './proc/*' ! -path './sys/*' ! -path './dev/*' ! -path './data/*' ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name '*.pyo' 2>/dev/null | head -500 | while IFS= read -r f; do mkdir -p "/data/out/$(dirname "$f")" && cp "$f" "/data/out/$f"; done; exit $rc
```
- Log (assisted-build): [`baitstr.log-assisted-build.txt`](baitstr.log-assisted-build.txt)

## 2. Automated run with suggested documentation adjustments

- Outcome: **Stopped at Available** (`available`)
- Source code modified: **No** (the verified commit was executed read-only without modifying any source files).

### Adjustments attempted

| What stopped literal run | Adjustment applied | Suggested repository change |
|---|---|---|
| No literally copyable installation code block was admitted from README.md. | Installed standard Ubuntu 22.04 C/C++ build packages and ran `make` against the root `Makefile` shipped in the commit. | Add a copyable `make` installation block (plus required `apt` libraries) to README.md. |
| Repository contains `.gitmodules`, but README.md did not specify `--recursive`. | Initialized Git submodules (`git submodule update --init --recursive`) before building. | Document `git clone --recursive <repo-url>` in README.md. |
| The documented command reads paths from internal configuration files or custom arguments rather than a standard single-sample CLI flag. | Executed the documented command as written in a read-only checkout to surface the exact installation or runtime error without modifying repository files. | Accept direct CLI file flags (e.g. `--bam sample.bam --out results/`) or ship working relative example paths in the repository configuration. |

## Run details

- Source: `https://github.com/ratan-lab/BaitSTR` @ `e0c75d4f3554c69c4099048fdc13a775daeb1522`
- Environment: ubuntu-22.04 (`Dockerfile`)
- Generated: 2026-12-17T20:42:57+00:00
- Upstream: The verified commit is the head of `master`.
- CI run: https://github.com/Tfronta/strhub-verified-next/actions/runs/50152545661

## Reference sample scope

Reference sample scope: STRhub's standard reference dataset is a bounded genomic slice on GRCh38/hg38 covering a defined subset of STR panel loci rather than a whole-genome alignment. Programs targeting loci outside that slice, or requiring genome-wide background depth distributions, may emit zero calls or unverified content on this sample without implying a software defect.

## Verification matrix

| Leg | Available | Result | Errors reported | Dataset |
|---|---|---|---|---|
| External data | N/A | N/A | — | None |
| Tool's own example | N/A | N/A | — | — |

## Evidence

What this run's configuration rests on, each item at the verified commit. Open any of them to check the claim it supports.
- Install method: [`Makefile`](https://github.com/ratan-lab/BaitSTR/blob/e0c75d4f3554c69c4099048fdc13a775daeb1522/Makefile)
- Run command: [`README.md` line 249](https://github.com/ratan-lab/BaitSTR/blob/e0c75d4f3554c69c4099048fdc13a775daeb1522/README.md#L249): `../bin/select_STR_reads -i -n 3 -f 29  Illumina_100_500_1.fq Illumina_100_500_2.fq > reads.str.fq`
- Example data: [`test_data/Illumina_100_500_1.fq`](https://github.com/ratan-lab/BaitSTR/blob/e0c75d4f3554c69c4099048fdc13a775daeb1522/test_data/Illumina_100_500_1.fq)
- Example data: [`test_data/Illumina_100_500_2.fq`](https://github.com/ratan-lab/BaitSTR/blob/e0c75d4f3554c69c4099048fdc13a775daeb1522/test_data/Illumina_100_500_2.fq)
- Documented input: [`README.md` line 149](https://github.com/ratan-lab/BaitSTR/blob/e0c75d4f3554c69c4099048fdc13a775daeb1522/README.md#L149): `- reads.str.fq refers to the fastq file with reads that have STR's (in most`

## Provenance of this trial (upstream vs. STRhub choices)

### From upstream documentation

- Install (make): `repo_file:Makefile`
- Command: `README.md:L249`
- Input format: `fastq` (`README.md:L149`)
- Supported platforms: illumina (`README.md:L4`)
- Reference assembly: not specified in repository documentation

### Mechanically derived bindings

- `Illumina_100_500_1.fq` -> `/data/in/sample.fastq` (declared dataset mount)
- `Illumina_100_500_2.fq` -> `/data/in/sample.fastq` (declared dataset mount)

### Selected by STRhub for this trial

- Dataset selected by STRhub: `illumina-str-fastq` — STRhub selected 'illumina-str-fastq' as compatible with upstream input 'fastq' and platform 'illumina'
- Platform used: `illumina` (single documented platform)

## Notes from reading the repository

Recorded automatically from the tool's public files when this run was configured. **Not verified by execution**, and not part of the gates above. Useful for what to check by hand.

- Environment: no proven installation profile; STRhub did not manufacture installation steps.
- Input: the README documents FASTQ (line 149); this plan selects STRhub's illumina-str-fastq reference data.
- read_path: Illumina_100_500_1.fq -> /data/in/sample.fastq.
- read_path: Illumina_100_500_2.fq -> /data/in/sample.fastq.
- Evaluator limitation: a read-file argument is outside the closed input substitution table.
- Evaluator limitation: paired-end mate files of one sample (read 1 / read 2) cannot be mapped to the single registered sample; mates are never collapsed.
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

