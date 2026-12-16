# STRhub Verified: STRling (strling-med)

**Could not be determined.**

## As it is in the repository

**Step 1, the documented run: As documented, a third party cannot tell how to run it.** An installation step is outside this profile (docs/source/install.rst, line 36: `curl https://nim-lang.org/choosenim/init.sh -sSf > init.sh && sh init.sh`); STRhub does not interpret, complete or skip it. Nothing was executed. That does not mean the tool does not work: what the guide asks for is missing from the repository documentation (README, linked docs, and build files) at this commit. We suggest adding it so you can try the link again on the new commit.

Missing from the commit, by the blocks docs/GUIA-PASO-1.md asks for:

- Installation, copyable

**Verdict: Could not be determined.** An installation step is outside this profile (docs/source/install.rst, line 36: `curl https://nim-lang.org/choosenim/init.sh -sSf > init.sh && sh init.sh`); STRhub does not interpret, complete or skip it.

What stopped it, and what its owner can be asked:

- An installation step is outside this profile (docs/source/install.rst, line 36: `curl https://nim-lang.org/choosenim/init.sh -sSf > init.sh && sh init.sh`); STRhub does not interpret, complete or skip it.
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
cd '.' && touch /tmp/.strhub_mark && ( set -o pipefail; strling call --output-prefix str-results/$sample -f $reference_fasta /path/to/$sample.cram $sample.bin ); rc=$?; find . -xdev -type f -newer /tmp/.strhub_mark -size +0 ! -path './.git/*' ! -path './proc/*' ! -path './sys/*' ! -path './dev/*' ! -path './data/*' ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name '*.pyo' 2>/dev/null | head -500 | while IFS= read -r f; do mkdir -p "/data/out/$(dirname "$f")" && cp "$f" "/data/out/$f"; done; exit $rc
```

## 2. Automated run with suggested documentation adjustments

- Outcome: **Evaluated automatically (container run not launched)**
- Diagnostic: Automated Run 2 was evaluated, and the documented command still carries values to fill in (`path/to/$sample.cram`) that cannot be supplied without inventing them, so it was not run.

## Run details

- Source: `https://github.com/quinlan-lab/STRling` @ `35c542d8046e6e6489f3bed4e85f7ceeb22e95ba`
- Environment: ubuntu-22.04 (`Dockerfile`)
- Generated: 2026-12-16T18:19:28+00:00
- Upstream: The verified commit is the head of `master`.
- CI run: https://github.com/Tfronta/strhub-verified-next/actions/runs/49870109863

## Reference sample scope

Reference sample scope: STRhub's standard reference dataset is a bounded genomic slice on GRCh38/hg38 covering a defined subset of STR panel loci rather than a whole-genome alignment. Programs targeting loci outside that slice, or requiring genome-wide background depth distributions, may emit zero calls or unverified content on this sample without implying a software defect.

## Verification matrix

| Leg | Available | Result | Errors reported | Dataset |
|---|---|---|---|---|
| External data | N/A | N/A | — | None |
| Tool's own example | N/A | N/A | — | — |

## Evidence

What this run's configuration rests on, each item at the verified commit. Open any of them to check the claim it supports.
- Run command: [`docs/source/run.rst` line 33](https://github.com/quinlan-lab/STRling/blob/35c542d8046e6e6489f3bed4e85f7ceeb22e95ba/docs/source/run.rst#L33): `strling call --output-prefix str-results/$sample -f $reference_fasta /path/to/$sample.cram $sample.bin`
- Example data: [`data/hg38.STR_disease_loci.bed`](https://github.com/quinlan-lab/STRling/blob/35c542d8046e6e6489f3bed4e85f7ceeb22e95ba/data/hg38.STR_disease_loci.bed)
- Example data: [`sim/htt_locus.bed`](https://github.com/quinlan-lab/STRling/blob/35c542d8046e6e6489f3bed4e85f7ceeb22e95ba/sim/htt_locus.bed)
- Example data: [`sim/disease_loci_sims_minpath.bed`](https://github.com/quinlan-lab/STRling/blob/35c542d8046e6e6489f3bed4e85f7ceeb22e95ba/sim/disease_loci_sims_minpath.bed)

## Provenance of this trial (upstream vs. STRhub choices)

### From upstream documentation

- Install (release_binary): `release_asset:strling`
- Command: `docs/source/run.rst:L33`
- Input format: `bam` (`docs/source/run.rst:L33`)
- Supported platforms: illumina (`README.md:L9`)
- Reference assembly: `hg38` (`docs/source/test.rst:L29`)

### Selected by STRhub for this trial

- Dataset selected by STRhub: `illumina-bam-hg38-med` — STRhub selected 'illumina-bam-hg38-med' as compatible with upstream input 'bam' and platform 'illumina'; shipped catalog 'data/hg38.STR_disease_loci.bed' overlaps 31 medical panel loci and 0 forensic loci
- Platform used: `illumina` (the documentation states short reads and names no platform; STRhub selected the dataset registry's short-read default `illumina-bam-hg38-med`)

## Notes from reading the repository

Recorded automatically from the tool's public files when this run was configured. **Not verified by execution**, and not part of the gates above. Useful for what to check by hand.

- Environment: no proven installation profile; STRhub did not manufacture installation steps.
- Input: the documented command takes BAM (docs/source/run.rst, line 33); the input format was inferred from this invocation. This plan selects STRhub's illumina-bam-hg38-med reference data. The documentation states short reads and names no sequencing platform; the platform is that of the dataset regi
- Panel: the shipped loci catalog (data/hg38.STR_disease_loci.bed) overlaps 31 loci in STRhub's medical STR slice and 0 in the forensic slice; this plan selects STRhub's illumina-bam-hg38-med reference data.
- Evaluator limitation: shell expansion or synopsis is outside the substitution profile.
- Evaluator limitation: a possible prerequisite was discovered but was not automatically chained.
- Run command: the one documented in docs/source/run.rst (line 33), unchanged (no mount substitutions applied); the capture wrapper is planned only if the procedure review passes.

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

