# STRhub Verified: STRique (strique)

**Could not be determined.**

## As it is in the repository

**Step 1, the documented run: STRhub could not attempt the documented run.** The repository ships a .dockerignore, which would change what the evaluator's carrier copies. A Dockerfile shipped in the repository is not built. STRhub could not identify a declared input file format in the evaluated documentation, and no runnable CLI example was detected, so automatic staging stopped without guessing. Automatic verification stopped at this scope boundary without executing or faulting the software. The limitation is ours. Nothing here is a finding about the tool.

**Verdict: Could not be determined.** The repository ships a .dockerignore, which would change what the evaluator's carrier copies. A Dockerfile shipped in the repository is not built. STRhub could not identify a declared input file format in the evaluated documentation, and no runnable CLI example was detected, so automatic staging stopped without guessing. Automatic verification stopped at this scope boundary without executing or faulting the software.

What the README does not say:

- The README does not say what kind of data the tool takes (FASTQ or BAM; Illumina or nanopore; reference build).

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
cd '.' && touch /tmp/.strhub_mark && ( set -o pipefail; cat /host/my_data.hg19.sam | python3 scripts/STRique.py count /host/my_data/reads.fofn models/r9_4_450bps.model configs/repeat_config.tsv > /host/my_data.hg19.strique.tsv ); rc=$?; find . -xdev -type f -newer /tmp/.strhub_mark -size +0 ! -path './.git/*' ! -path './proc/*' ! -path './sys/*' ! -path './dev/*' ! -path './data/*' ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name '*.pyo' 2>/dev/null | head -500 | while IFS= read -r f; do mkdir -p "/data/out/$(dirname "$f")" && cp "$f" "/data/out/$f"; done; exit $rc
```

## 2. Automated run with suggested documentation adjustments

- Outcome: **Evaluated automatically (container run not launched)**
- Diagnostic: Automated Run 2 was evaluated and skipped because a .dockerignore file in the repository excludes paths from the container build context.

## Run details

- Source: `https://github.com/giesselmann/STRique` @ `ade4589ecb2bf6672c839e31b80b7cc0c0d7b084`
- Environment: ubuntu-22.04 (`Dockerfile`)
- Generated: 2026-12-16T18:19:48+00:00
- Upstream: The verified commit is 12 commit(s) behind `master`. That is context, not a fault: a pinned release is often meant to sit behind, and the attestation describes the commit it names.
- CI run: https://github.com/Tfronta/strhub-verified-next/actions/runs/49870087196

## Verification matrix

| Leg | Available | Result | Errors reported | Dataset |
|---|---|---|---|---|
| External data | N/A | N/A | — | None |
| Tool's own example | N/A | N/A | — | — |

## Evidence

What this run's configuration rests on, each item at the verified commit. Open any of them to check the claim it supports.
- Install method: [`Dockerfile`](https://github.com/giesselmann/STRique/blob/ade4589ecb2bf6672c839e31b80b7cc0c0d7b084/Dockerfile)
- Fallback environment: [`README.md` line 4](https://github.com/giesselmann/STRique/blob/ade4589ecb2bf6672c839e31b80b7cc0c0d7b084/README.md#L4): `[![Docker Cloud Build Status](https://img.shields.io/docker/cloud/build/giesselmann/strique.svg)](https://hub.docker.com/r/giesselmann/strique/)`
- Run command: [`docs/examples/intro.md` line 86](https://github.com/giesselmann/STRique/blob/ade4589ecb2bf6672c839e31b80b7cc0c0d7b084/docs/examples/intro.md#L86): `cat /host/my_data.hg19.sam | python3 scripts/STRique.py count \`
- Example data: [`data/c9orf72.fa`](https://github.com/giesselmann/STRique/blob/ade4589ecb2bf6672c839e31b80b7cc0c0d7b084/data/c9orf72.fa)
- Example data: [`data/c9orf72.sam`](https://github.com/giesselmann/STRique/blob/ade4589ecb2bf6672c839e31b80b7cc0c0d7b084/data/c9orf72.sam)
- Example data: [`data/c9orf72.fast5`](https://github.com/giesselmann/STRique/blob/ade4589ecb2bf6672c839e31b80b7cc0c0d7b084/data/c9orf72.fast5)

## Provenance of this trial (upstream vs. STRhub choices)

### From upstream documentation

- Install (dockerfile): `repo_file:Dockerfile`
- Command: `docs/examples/intro.md:L86`
- Supported platforms: ont (`README.md:L9`)
- Reference assembly: `hg19_only` (`docs/examples/intro.md:L42`)

## Notes from reading the repository

Recorded automatically from the tool's public files when this run was configured. **Not verified by execution**, and not part of the gates above. Useful for what to check by hand.

- Environment: no proven installation profile; STRhub did not manufacture installation steps. STRhub does not build a Dockerfile shipped in a repository.
- Run command: the one documented in docs/examples/intro.md (line 86), unchanged (no mount substitutions applied); the capture wrapper is planned only if the procedure review passes.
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

