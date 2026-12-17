# STRhub Verified: osiris (osiris)

**Could not be determined.**

## As it is in the repository

**Step 1, the documented run: STRhub could not attempt the documented run.** STRhub holds no reference sample of the kind this procedure reads, and the repository ships no example to run, so nothing was executed. The limitation is ours. Nothing here is a finding about the tool.

**Verdict: Could not be determined.** STRhub holds no reference sample of the kind this procedure reads, and the repository ships no example to run, so nothing was executed.

What stopped it, and what its owner can be asked:

- No way to install the tool was found: no environment file, requirements, setup script, Makefile or CMake, and no install command in the README.
  - The tool's owner: open an issue, "Document how to install the tool".
- No command line invoking the tool was found in the README.
  - The tool's owner: open an issue, "Document the command that runs the tool".
- STRhub has no reference sample of the kind this tool reads, and the repository ships no example to run, so nothing was executed.
  - The tool's owner: open an issue, "Ship a small example dataset".

What the README does not say:

- No build or install instructions were found: no Dockerfile, environment.yml, requirements.txt, setup.py/pyproject.toml, Makefile or CMakeLists.txt, and no install command in the README.
- No command line invoking the tool was found in the README's code blocks.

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
true  # no command found in the README; nothing to run
```

## 2. Automated run with suggested documentation adjustments

- Outcome: **Evaluated automatically (container run not launched)**
- Diagnostic: Automated Run 2 was evaluated, and no public single-sample reference dataset is registered for capillary electrophoresis signal files (.fsa/.hid).

## Run details

- Source: `https://github.com/ncbi/osiris` @ `2807b81af194063852576b220db5e959510de710`
- Environment: ubuntu-22.04 (`Dockerfile`)
- Generated: 2026-12-17T12:32:10+00:00
- Upstream: The verified commit is 6 commit(s) behind `master`. That is context, not a fault: a pinned release is often meant to sit behind, and the attestation describes the commit it names.
- CI run: https://github.com/Tfronta/strhub-verified-next/actions/runs/50053351333

## Verification matrix

| Leg | Available | Result | Errors reported | Dataset |
|---|---|---|---|---|
| External data | N/A | N/A | — | None |
| Tool's own example | N/A | N/A | — | — |

## Evidence

What this run's configuration rests on, each item at the verified commit. Open any of them to check the claim it supports.
- Example data: [`osiris/docs/TestAnalysis/PowerPlex16/STRBasePP16/negative control.fsa`](https://github.com/ncbi/osiris/blob/2807b81af194063852576b220db5e959510de710/osiris/docs/TestAnalysis/PowerPlex16/STRBasePP16/negative control.fsa)
- Example data: [`osiris/docs/TestAnalysis/PowerPlex16/STRBasePP16/positive control.fsa`](https://github.com/ncbi/osiris/blob/2807b81af194063852576b220db5e959510de710/osiris/docs/TestAnalysis/PowerPlex16/STRBasePP16/positive control.fsa)
- Example data: [`osiris/docs/TestAnalysis/PowerPlex16/STRBasePP16/MIX05case1_victim.fsa`](https://github.com/ncbi/osiris/blob/2807b81af194063852576b220db5e959510de710/osiris/docs/TestAnalysis/PowerPlex16/STRBasePP16/MIX05case1_victim.fsa)
- Example data: [`osiris/docs/TestAnalysis/PowerPlex16/STRBasePP16/MIX05case3_victim.fsa`](https://github.com/ncbi/osiris/blob/2807b81af194063852576b220db5e959510de710/osiris/docs/TestAnalysis/PowerPlex16/STRBasePP16/MIX05case3_victim.fsa)
- Example data: [`osiris/docs/TestAnalysis/PowerPlex16/STRBasePP16/MIX05case4_victim.fsa`](https://github.com/ncbi/osiris/blob/2807b81af194063852576b220db5e959510de710/osiris/docs/TestAnalysis/PowerPlex16/STRBasePP16/MIX05case4_victim.fsa)

## Provenance of this trial (upstream vs. STRhub choices)

### From upstream documentation

- Reference assembly: not specified in repository documentation

## Notes from reading the repository

Recorded automatically from the tool's public files when this run was configured. **Not verified by execution**, and not part of the gates above. Useful for what to check by hand.

- Environment: no proven installation profile; STRhub did not manufacture installation steps.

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

