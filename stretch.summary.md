# STRhub Verified: STRetch (stretch)

**Could not be determined.**

## As it is in the repository

**Step 1, the documented run: As documented, a third party cannot tell how to run it.** No repository document shows an installation this profile can transcribe literally; no missing step, dependency or choice was supplied by STRhub. Nothing was executed. That does not mean the tool does not work: what the guide asks for is missing from the repository documentation (README, linked docs, and build files) at this commit. We suggest adding it so you can try the link again on the new commit.

Missing from the commit, by the blocks docs/GUIA-PASO-1.md asks for:

- Installation, copyable

**Verdict: Could not be determined.** No repository document shows an installation this profile can transcribe literally; no missing step, dependency or choice was supplied by STRhub.

What stopped it, and what its owner can be asked:

- No repository document shows an installation this profile can transcribe literally; no missing step, dependency or choice was supplied by STRhub.
  - The tool's owner: open an issue, "Write the installation as commands that can be copied and run".
- The documented command reads a file that is not in the repository at this commit and that STRhub does not hold, so the command cannot run as written.
  - The tool's owner: open an issue, "Ship, or link from the README, the file the documented command reads".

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
cd '.' && touch /tmp/.strhub_mark && ( set -o pipefail; STRetch/tools/bin/bpipe run -p input_regions=all_STRs_in_genome.bed STRetch/pipelines/STRetch_wgs_bam_pipeline.groovy sample1.bam sample2.bam ); rc=$?; find . -xdev -type f -newer /tmp/.strhub_mark -size +0 ! -path './.git/*' ! -path './proc/*' ! -path './sys/*' ! -path './dev/*' ! -path './data/*' ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name '*.pyo' 2>/dev/null | head -500 | while IFS= read -r f; do mkdir -p "/data/out/$(dirname "$f")" && cp "$f" "/data/out/$f"; done; exit $rc
```

## 2. Automated run with suggested documentation adjustments

- Outcome: **Evaluated automatically (container run not launched)**
- Diagnostic: Automated Run 2 was evaluated, and the documented command passes multiple input samples while the documentation does not state that a single sample is valid (for example `one or more BAM files` or a single-sample invocation example), so STRhub did not collapse the sample list automatically.

## Run details

- Source: `https://github.com/Oshlack/STRetch` @ `ce74895ad7b469a43972c9571009fea8cb1fe39c`
- Environment: ubuntu-22.04 (`Dockerfile`)
- Generated: 2026-12-16T18:19:30+00:00
- Upstream: The verified commit is 19 commit(s) behind `master`. That is context, not a fault: a pinned release is often meant to sit behind, and the attestation describes the commit it names.
- CI run: https://github.com/Tfronta/strhub-verified-next/actions/runs/49870073258

## Reference sample scope

Reference sample scope: STRhub's standard reference dataset is a bounded genomic slice on GRCh38/hg38 covering a defined subset of STR panel loci rather than a whole-genome alignment. Programs targeting loci outside that slice, or requiring genome-wide background depth distributions, may emit zero calls or unverified content on this sample without implying a software defect.

## Verification matrix

| Leg | Available | Result | Errors reported | Dataset |
|---|---|---|---|---|
| External data | N/A | N/A | — | None |
| Tool's own example | N/A | N/A | — | — |

## Evidence

What this run's configuration rests on, each item at the verified commit. Open any of them to check the claim it supports.
- Install method: [`install.sh`](https://github.com/Oshlack/STRetch/blob/ce74895ad7b469a43972c9571009fea8cb1fe39c/install.sh)
- Run command: [`wiki/Running-STRetch` line 36](https://github.com/Oshlack/STRetch/wiki/Running-STRetch): ``STRetch/tools/bin/bpipe run -p input_regions=all_STRs_in_genome.bed STRetch/pipelines/STRetch_wgs_bam_pipeline.groovy sample1.bam sample2.bam``
- Example data: [`scripts/tests/test_data/49_L001_R1.STRdecoy.bam`](https://github.com/Oshlack/STRetch/blob/ce74895ad7b469a43972c9571009fea8cb1fe39c/scripts/tests/test_data/49_L001_R1.STRdecoy.bam)
- Example data: [`scripts/tests/test_data/11_L001_R1.STRdecoy.bam`](https://github.com/Oshlack/STRetch/blob/ce74895ad7b469a43972c9571009fea8cb1fe39c/scripts/tests/test_data/11_L001_R1.STRdecoy.bam)
- Example data: [`scripts/tests/test_data/49_tests.STRdecoy.sam`](https://github.com/Oshlack/STRetch/blob/ce74895ad7b469a43972c9571009fea8cb1fe39c/scripts/tests/test_data/49_tests.STRdecoy.sam)
- Documented input: [`README.md` line 34](https://github.com/Oshlack/STRetch/blob/ce74895ad7b469a43972c9571009fea8cb1fe39c/README.md#L34): `This pipeline takes a position sorted mapped bam file and extracts reads from it likely to contain STR sequence.`

## Provenance of this trial (upstream vs. STRhub choices)

### From upstream documentation

- Install (script): `repo_file:install.sh`
- Command: `wiki/Running-STRetch:L36`
- Input format: `bam` (`wiki/Running-STRetch:L34`)
- Supported platforms: illumina (`README.md:L15`)
- Reference assembly: not specified in repository documentation

### Mechanically derived bindings

- `sample1.bam` -> `/data/in/input.bam` (declared dataset mount)
- `sample2.bam` -> `/data/in/input.bam` (declared dataset mount)

### Selected by STRhub for this trial

- Dataset selected by STRhub: `illumina-bam-hg38` — STRhub selected 'illumina-bam-hg38' as compatible with upstream input 'bam' and platform 'illumina'
- Platform used: `illumina` (the documentation states short reads and names no platform; STRhub selected the dataset registry's short-read default `illumina-bam-hg38`)
- Assembly chosen by STRhub: `hg38` (upstream unspecified; STRhub staged coherent BAM, FASTA and regions on hg38)

## Notes from reading the repository

Recorded automatically from the tool's public files when this run was configured. **Not verified by execution**, and not part of the gates above. Useful for what to check by hand.

- Environment: no proven installation profile; STRhub did not manufacture installation steps.
- Input: the README documents BAM (line 34); this plan selects STRhub's illumina-bam-hg38 reference data. The documentation states short reads and names no sequencing platform; illumina-bam-hg38 is the dataset registry's short-read default.
- read_path: sample1.bam -> /data/in/input.bam.
- read_path: sample2.bam -> /data/in/input.bam.
- Evaluator limitation: multiple read inputs cannot be mapped to a single shared sample.
- Run command: the one documented on the wiki (wiki/Running-STRetch, line 36), unchanged (no mount substitutions applied); the capture wrapper is planned only if the procedure review passes. A wiki is not versioned with the code: it was read as it is today.
- File: the documented command reads all_STRs_in_genome.bed (in input_regions=all_STRs_in_genome.bed), which is neither in the repository nor among STRhub's data.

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

