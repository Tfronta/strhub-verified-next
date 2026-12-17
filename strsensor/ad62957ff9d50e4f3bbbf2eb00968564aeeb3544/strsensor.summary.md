# STRhub Verified: STRsensor (strsensor)

**Could not be determined.**

## As it is in the repository

**Step 1, the documented run: STRhub could not attempt the documented run.** STRhub holds no reference sample of the kind this procedure reads, and the repository ships no example to run, so nothing was executed. The limitation is ours. Nothing here is a finding about the tool.

**Verdict: Could not be determined.** STRhub holds no reference sample of the kind this procedure reads, and the repository ships no example to run, so nothing was executed.

What stopped it, and what its owner can be asked:

- STRhub has no reference sample of the kind this tool reads, and the repository ships no example to run, so nothing was executed.
  - The tool's owner: open an issue, "Ship a small example dataset".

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
cd '.' && touch /tmp/.strhub_mark && ( set -o pipefail; ../STRsensor-1.X -i Materials/BamList.txt -r Materials/STRLocus.txt -f Downloads/Reference/GRCh37.p13.genome.fa -o Result -s Materials/InStutter.txt -q Materials/InFreq.txt ); rc=$?; find . -xdev -type f -newer /tmp/.strhub_mark -size +0 ! -path './.git/*' ! -path './proc/*' ! -path './sys/*' ! -path './dev/*' ! -path './data/*' ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name '*.pyo' 2>/dev/null | head -500 | while IFS= read -r f; do mkdir -p "/data/out/$(dirname "$f")" && cp "$f" "/data/out/$f"; done; exit $rc
```

## 2. Automated run with suggested documentation adjustments

- Outcome: **Evaluated automatically (container run not launched)**
- Diagnostic: Automated Run 2 was evaluated, and no public single-sample reference dataset is registered for multi-sample case-control cohort inputs.

## Run details

- Source: `https://github.com/ChenHuaLab/STRsensor` @ `ad62957ff9d50e4f3bbbf2eb00968564aeeb3544`
- Environment: ubuntu-22.04 (`Dockerfile`)
- Generated: 2026-12-17T12:32:01+00:00
- Upstream: The verified commit is the head of `main`.
- CI run: https://github.com/Tfronta/strhub-verified-next/actions/runs/50053325833

## Verification matrix

| Leg | Available | Result | Errors reported | Dataset |
|---|---|---|---|---|
| External data | N/A | N/A | — | None |
| Tool's own example | N/A | N/A | — | — |

## Evidence

What this run's configuration rests on, each item at the verified commit. Open any of them to check the claim it supports.
- Install method: [`makefile`](https://github.com/ChenHuaLab/STRsensor/blob/ad62957ff9d50e4f3bbbf2eb00968564aeeb3544/makefile)
- Run command: [`Example/README.md` line 65](https://github.com/ChenHuaLab/STRsensor/blob/ad62957ff9d50e4f3bbbf2eb00968564aeeb3544/Example/README.md#L65): `../STRsensor-1.X`
- Example data: [`Example/Data/Fastq/P4_R1.fq.gz`](https://github.com/ChenHuaLab/STRsensor/blob/ad62957ff9d50e4f3bbbf2eb00968564aeeb3544/Example/Data/Fastq/P4_R1.fq.gz)
- Example data: [`Example/Data/Fastq/P66_R1.fq.gz`](https://github.com/ChenHuaLab/STRsensor/blob/ad62957ff9d50e4f3bbbf2eb00968564aeeb3544/Example/Data/Fastq/P66_R1.fq.gz)
- Example data: [`Example/Data/Fastq/P2_R1.fq.gz`](https://github.com/ChenHuaLab/STRsensor/blob/ad62957ff9d50e4f3bbbf2eb00968564aeeb3544/Example/Data/Fastq/P2_R1.fq.gz)
- Example data: [`Example/Data/Fastq/P74_R1.fq.gz`](https://github.com/ChenHuaLab/STRsensor/blob/ad62957ff9d50e4f3bbbf2eb00968564aeeb3544/Example/Data/Fastq/P74_R1.fq.gz)
- Example data: [`Example/Data/Fastq/P11_R1.fq.gz`](https://github.com/ChenHuaLab/STRsensor/blob/ad62957ff9d50e4f3bbbf2eb00968564aeeb3544/Example/Data/Fastq/P11_R1.fq.gz)
- Documented input: [`README.md` line 23](https://github.com/ChenHuaLab/STRsensor/blob/ad62957ff9d50e4f3bbbf2eb00968564aeeb3544/README.md#L23): `│   ├── BamList.txt     // the BAM file path of each sample`

## Provenance of this trial (upstream vs. STRhub choices)

### From upstream documentation

- Install (make): `repo_file:makefile`
- Command: `Example/README.md:L65-L71`
- Input format: `bam` (not explicitly stated)
- Reference assembly: `hg19_only` (`Example/README.md:L5`)

## Notes from reading the repository

Recorded automatically from the tool's public files when this run was configured. **Not verified by execution**, and not part of the gates above. Useful for what to check by hand.

- Environment: no proven installation profile; STRhub did not manufacture installation steps.
- Run command: the one documented in Example/README.md (line 65), unchanged (no mount substitutions applied); the capture wrapper is planned only if the procedure review passes.
- Documentation mentions hg19/GRCh37 only; STRhub reference BAMs are hg38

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

