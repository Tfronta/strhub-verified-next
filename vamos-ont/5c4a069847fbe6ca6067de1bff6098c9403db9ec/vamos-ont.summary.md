# STRhub Verified: vamos (vamos-ont)

**Could not be determined.**

## As it is in the repository

**Step 1, the documented run: As documented, a third party cannot tell how to run it.** An installation step is outside this profile (README.md, line 32: `cd vamos*/src/ && make`); STRhub does not interpret, complete or skip it. Nothing was executed. That does not mean the tool does not work: what the guide asks for is missing from the repository documentation (README, linked docs, and build files) at this commit. We suggest adding it so you can try the link again on the new commit.

Missing from the commit, by the blocks docs/GUIA-PASO-1.md asks for:

- Installation, copyable

**Verdict: Could not be determined.** An installation step is outside this profile (README.md, line 32: `cd vamos*/src/ && make`); STRhub does not interpret, complete or skip it.

What stopped it, and what its owner can be asked:

- An installation step is outside this profile (README.md, line 32: `cd vamos*/src/ && make`); STRhub does not interpret, complete or skip it.
  - The tool's owner: open an issue, "Write the installation as commands that can be copied and run".
- The documented example fetches external test files over the network before running; STRhub's offline verification container runs strictly from the pinned commit without downloading external archives.
  - The tool's owner: open an issue, "Include a small self-contained test slice in the repository for offline verification".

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
cd '.' && touch /tmp/.strhub_mark && ( set -o pipefail; vamos --read -b /data/in/input.bam -r vamos.effMotifs-0.1.GRCh38.tsv -s NA24385_CCS_h1 -o reads.vcf -t 8 ); rc=$?; find . -xdev -type f -newer /tmp/.strhub_mark -size +0 ! -path './.git/*' ! -path './proc/*' ! -path './sys/*' ! -path './dev/*' ! -path './data/*' ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name '*.pyo' 2>/dev/null | head -500 | while IFS= read -r f; do mkdir -p "/data/out/$(dirname "$f")" && cp "$f" "/data/out/$f"; done; exit $rc
```

## 2. Automated run with suggested documentation adjustments

- Outcome: **Evaluated automatically (container run not launched)**
- Diagnostic: Automated Run 2 was evaluated, and neither a copyable installation block nor a standard root build manifest was found to build the environment automatically.

## Run details

- Source: `https://github.com/ChaissonLab/vamos` @ `5c4a069847fbe6ca6067de1bff6098c9403db9ec`
- Environment: ubuntu-22.04 (`Dockerfile`)
- Generated: 2026-12-16T18:20:21+00:00
- Upstream: The verified commit is 3 commit(s) behind `master`. That is context, not a fault: a pinned release is often meant to sit behind, and the attestation describes the commit it names.
- CI run: https://github.com/Tfronta/strhub-verified-next/actions/runs/49870186412

## Reference sample scope

Reference sample scope: STRhub's standard reference dataset is a bounded genomic slice on GRCh38/hg38 covering a defined subset of STR panel loci rather than a whole-genome alignment. Programs targeting loci outside that slice, or requiring genome-wide background depth distributions, may emit zero calls or unverified content on this sample without implying a software defect.

## Verification matrix

| Leg | Available | Result | Errors reported | Dataset |
|---|---|---|---|---|
| External data | N/A | N/A | — | None |
| Tool's own example | N/A | N/A | — | — |

## Evidence

What this run's configuration rests on, each item at the verified commit. Open any of them to check the claim it supports.
- Install method: [`requirements.txt`](https://github.com/ChaissonLab/vamos/blob/5c4a069847fbe6ca6067de1bff6098c9403db9ec/requirements.txt)
- Run command: [`README.md` line 69](https://github.com/ChaissonLab/vamos/blob/5c4a069847fbe6ca6067de1bff6098c9403db9ec/README.md#L69): `vamos --read -b ../example/demo.aln.bam -r vamos.effMotifs-0.1.GRCh38.tsv -s NA24385_CCS_h1 -o reads.vcf -t 8`
- Example data: [`tryvamos/example/loci_for_waterfall.bed`](https://github.com/ChaissonLab/vamos/blob/5c4a069847fbe6ca6067de1bff6098c9403db9ec/tryvamos/example/loci_for_waterfall.bed)
- Example data: [`example/one_region_motif.bed`](https://github.com/ChaissonLab/vamos/blob/5c4a069847fbe6ca6067de1bff6098c9403db9ec/example/one_region_motif.bed)
- Example data: [`tryvamos/example/HPRC_HG005_h2.contig.vcf`](https://github.com/ChaissonLab/vamos/blob/5c4a069847fbe6ca6067de1bff6098c9403db9ec/tryvamos/example/HPRC_HG005_h2.contig.vcf)
- Example data: [`tryvamos/example/HPRC_HG002_h2.contig.vcf`](https://github.com/ChaissonLab/vamos/blob/5c4a069847fbe6ca6067de1bff6098c9403db9ec/tryvamos/example/HPRC_HG002_h2.contig.vcf)
- Example data: [`tryvamos/example/HPRC_HG005_h1.contig.vcf`](https://github.com/ChaissonLab/vamos/blob/5c4a069847fbe6ca6067de1bff6098c9403db9ec/tryvamos/example/HPRC_HG005_h1.contig.vcf)
- Documented input: [`README.md` line 69](https://github.com/ChaissonLab/vamos/blob/5c4a069847fbe6ca6067de1bff6098c9403db9ec/README.md#L69): `vamos --read -b ../example/demo.aln.bam -r vamos.effMotifs-0.1.GRCh38.tsv -s NA24385_CCS_h1 -o reads.vcf -t 8`

## Provenance of this trial (upstream vs. STRhub choices)

### From upstream documentation

- Install (conda): `repo_file:requirements.txt`
- Command: `README.md:L69`
- Input format: `bam` (`README.md:L69`)
- Supported platforms: ont (`README.md:L5`)
- Reference assembly: `hg38` (`README.md:L52`)

### Mechanically derived bindings

- `../example/demo.aln.bam` -> `/data/in/input.bam` (declared dataset mount)

### Selected by STRhub for this trial

- Dataset selected by STRhub: `ont-bam-hg38` — STRhub selected 'ont-bam-hg38' as compatible with upstream input 'bam' and platform 'ont'
- Platform used: `ont` (the documentation states long reads and names no platform; STRhub selected the dataset registry's long-read default `ont-bam-hg38`; other registered long-read dataset(s) available on explicit selection (no automatic dataset retry): `pacbio-hifi-bam-hg38`)

## Notes from reading the repository

Recorded automatically from the tool's public files when this run was configured. **Not verified by execution**, and not part of the gates above. Useful for what to check by hand.

- Environment: no proven installation profile; STRhub did not manufacture installation steps.
- Input: the README documents BAM (line 69); this plan selects STRhub's ont-bam-hg38 reference data. The documentation states long reads and names no sequencing platform; ont-bam-hg38 is the dataset registry's long-read default.
- read_path: ../example/demo.aln.bam -> /data/in/input.bam.
- Run command: the README's own command, rewritten to STRhub's mounts; the capture wrapper is planned only if the procedure review passes.
- File: the documented command reads vamos.effMotifs-0.1.GRCh38.tsv (after -r), which is neither in the repository nor among STRhub's data.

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

