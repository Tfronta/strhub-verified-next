# STRhub Verified: TRGT (trgt-hifi)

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

### Author-documented warnings and limitations

Quoted from the repository's README at the verified commit. STRhub did not establish any of this by running the tool; it is the author's own note about their own software.

**Active development warning** (README line 18)

> Please note that TRGT is still under active development. We anticipate some
> changes to the input and output file formats of TRGT.

### Planned command

The run step was skipped. This command was not executed by that step.

```
cd '.' && touch /tmp/.strhub_mark && ( set -o pipefail; ./trgt genotype --genome /data/ref/hg38.fa --repeats example/repeat.bed --reads /data/in/input.bam --output-prefix sample ); rc=$?; find . -xdev -type f -newer /tmp/.strhub_mark -size +0 ! -path './.git/*' ! -path './proc/*' ! -path './sys/*' ! -path './dev/*' ! -path './data/*' ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name '*.pyo' 2>/dev/null | head -500 | while IFS= read -r f; do mkdir -p "/data/out/$(dirname "$f")" && cp "$f" "/data/out/$f"; done; exit $rc
```

## 2. Automated run with suggested documentation adjustments

- Outcome: **Evaluated automatically (container run not launched)**
- Diagnostic: Automated Run 2 was evaluated, and neither a copyable installation block nor a standard root build manifest was found to build the environment automatically.

## Run details

- Source: `https://github.com/PacificBiosciences/trgt` @ `b21c6217eeaef9a080205932fe29f730dc00e31f`
- Environment: ubuntu-22.04 (`Dockerfile`)
- Generated: 2026-12-16T18:20:15+00:00
- Upstream: The verified commit is 1 commit(s) behind `main`. That is context, not a fault: a pinned release is often meant to sit behind, and the attestation describes the commit it names.
- CI run: https://github.com/Tfronta/strhub-verified-next/actions/runs/49870159915

## Reference sample scope

Reference sample scope: STRhub's standard reference dataset is a bounded genomic slice on GRCh38/hg38 covering a defined subset of STR panel loci rather than a whole-genome alignment. Programs targeting loci outside that slice, or requiring genome-wide background depth distributions, may emit zero calls or unverified content on this sample without implying a software defect.

## Verification matrix

| Leg | Available | Result | Errors reported | Dataset |
|---|---|---|---|---|
| External data | N/A | N/A | — | None |
| Tool's own example | N/A | N/A | — | — |

## Evidence

What this run's configuration rests on, each item at the verified commit. Open any of them to check the claim it supports.
- Run command: [`docs/tutorial.md` line 39](https://github.com/PacificBiosciences/trgt/blob/b21c6217eeaef9a080205932fe29f730dc00e31f/docs/tutorial.md#L39): `./trgt genotype --genome example/reference.fasta \`
- Example data: [`example/repeat.bed`](https://github.com/PacificBiosciences/trgt/blob/b21c6217eeaef9a080205932fe29f730dc00e31f/example/repeat.bed)
- Example data: [`example/reference.fasta`](https://github.com/PacificBiosciences/trgt/blob/b21c6217eeaef9a080205932fe29f730dc00e31f/example/reference.fasta)
- Example data: [`example/sample.bam`](https://github.com/PacificBiosciences/trgt/blob/b21c6217eeaef9a080205932fe29f730dc00e31f/example/sample.bam)
- Example data: [`repeats/pathogenic_repeats.hg38.bed`](https://github.com/PacificBiosciences/trgt/blob/b21c6217eeaef9a080205932fe29f730dc00e31f/repeats/pathogenic_repeats.hg38.bed)
- Example data: [`repeats/repeat_catalog.hg38.bed`](https://github.com/PacificBiosciences/trgt/blob/b21c6217eeaef9a080205932fe29f730dc00e31f/repeats/repeat_catalog.hg38.bed)
- Known issue: [`README.md` line 18](https://github.com/PacificBiosciences/trgt/blob/b21c6217eeaef9a080205932fe29f730dc00e31f/README.md#L18): `Active development warning`
- Documented input: [`README.md` line 41](https://github.com/PacificBiosciences/trgt/blob/b21c6217eeaef9a080205932fe29f730dc00e31f/README.md#L41): `--reads example/sample.bam \`

## Provenance of this trial (upstream vs. STRhub choices)

### From upstream documentation

- Install (release_binary): `release_asset:trgt-v5.1.0-x86_64-unknown-linux-gnu.tar.gz`
- Command: `docs/tutorial.md:L39`
- Input format: `bam` (`docs/tutorial.md:L41`)
- Supported platforms: pacbio (`README.md:L5`)
- Reference assembly: `hg38` (`README.md:L36`)
- Regions schema: `bed4_repeat_def` (`docs/tutorial.md:L28`)

### Mechanically derived bindings

- `example/reference.fasta` -> `/data/ref/hg38.fa` (registered reference genome mount)
- `example/sample.bam` -> `/data/in/input.bam` (declared dataset mount)

### Selected by STRhub for this trial

- Dataset selected by STRhub: `pacbio-hifi-bam-hg38` — STRhub selected 'pacbio-hifi-bam-hg38' as compatible with upstream input 'bam' and platform 'pacbio'
- Platform used: `pacbio` (single documented platform)

## Notes from reading the repository

Recorded automatically from the tool's public files when this run was configured. **Not verified by execution**, and not part of the gates above. Useful for what to check by hand.

- Environment: no proven installation profile; STRhub did not manufacture installation steps.
- Input: the README documents BAM (line 41); this plan selects STRhub's pacbio-hifi-bam-hg38 reference data.
- reference_path: example/reference.fasta -> /data/ref/hg38.fa.
- read_path: example/sample.bam -> /data/in/input.bam.
- Run command: the one documented in docs/tutorial.md (line 39), rewritten to STRhub's mounts; the capture wrapper is planned only if the procedure review passes.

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

