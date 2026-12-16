# STRhub Verified: straitrazor (straitrazor)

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

**known issues** (README line 114)

> There's been one computer architecture (windows 7 + Xeon processor) that's caused some issues with the str8rzr.exe executable. In this case, str8rzr would occassionally crash, and I had to recompile it for that computer (and since then it's been fine). Please let me know if you experience problems-- especially crashes-- it'll let me further diagnose the exact problems therein.
> str8rzr is written in C/C++ with multithreading support using the pthreads library. This new release couples a new search strategy (see algorithm) coupled with a complete redesign of the code-base used to identify short…

### What the README or repository could add

Read off the repository at the verified commit. None of these changes the result above; each would make the tool easier for a new user, and for STRhub, to run as documented.

- The repository ships no example input. A small example the documented command can read, with the output it should produce, would let any user reproduce the run without outside data.

### Planned command

The run step was skipped. This command was not executed by that step.

```
cd '.' && touch /tmp/.strhub_mark && ( set -o pipefail; str8rzr -c configFile /data/in/sample.fastq > allsequences.txt ); rc=$?; find . -xdev -type f -newer /tmp/.strhub_mark -size +0 ! -path './.git/*' ! -path './proc/*' ! -path './sys/*' ! -path './dev/*' ! -path './data/*' ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name '*.pyo' 2>/dev/null | head -500 | while IFS= read -r f; do mkdir -p "/data/out/$(dirname "$f")" && cp "$f" "/data/out/$f"; done; exit $rc
```

## 2. Automated run with suggested documentation adjustments

- Outcome: **Evaluated automatically (container run not launched)**
- Diagnostic: Automated Run 2 was evaluated, and the documented command still carries values to fill in (`configFile`) that cannot be supplied without inventing them, so it was not run.

## Run details

- Source: `https://github.com/Ahhgust/STRaitRazor` @ `b618e9345ab40f348b504083ae8de2b39abb60fa`
- Environment: ubuntu-22.04 (`Dockerfile`)
- Generated: 2026-12-16T18:19:43+00:00
- Upstream: The verified commit is the head of `master`.
- CI run: https://github.com/Tfronta/strhub-verified-next/actions/runs/49870059288

## Reference sample scope

Reference sample scope: STRhub's standard reference dataset is a bounded genomic slice on GRCh38/hg38 covering a defined subset of STR panel loci rather than a whole-genome alignment. Programs targeting loci outside that slice, or requiring genome-wide background depth distributions, may emit zero calls or unverified content on this sample without implying a software defect.

## Verification matrix

| Leg | Available | Result | Errors reported | Dataset |
|---|---|---|---|---|
| External data | N/A | N/A | — | None |
| Tool's own example | N/A | N/A | — | — |

## Evidence

What this run's configuration rests on, each item at the verified commit. Open any of them to check the claim it supports.
- Install method: [`Makefile`](https://github.com/Ahhgust/STRaitRazor/blob/b618e9345ab40f348b504083ae8de2b39abb60fa/Makefile)
- Run command: [`README.md` line 123](https://github.com/Ahhgust/STRaitRazor/blob/b618e9345ab40f348b504083ae8de2b39abb60fa/README.md#L123): `str8rzr -c configFile fastqfile > allsequences.txt`
- Known issue: [`README.md` line 114](https://github.com/Ahhgust/STRaitRazor/blob/b618e9345ab40f348b504083ae8de2b39abb60fa/README.md#L114): `known issues`
- Documented input: [`README.md` line 187](https://github.com/Ahhgust/STRaitRazor/blob/b618e9345ab40f348b504083ae8de2b39abb60fa/README.md#L187): `It uses the anchors, and searches each read from the fastq file for the locations of anchors (previously called flanks), and their orientation and strand, as well as the location of all sequence motif`

## Provenance of this trial (upstream vs. STRhub choices)

### From upstream documentation

- Install (make): `repo_file:Makefile`
- Command: `README.md:L123`
- Input format: `fastq` (`README.md:L187`)
- Supported platforms: illumina (`README.md:L8`)
- Reference assembly: `hg38` (`README.md:L211`)

### Mechanically derived bindings

- `fastqfile` -> `/data/in/sample.fastq` (declared dataset mount)

### Selected by STRhub for this trial

- Dataset selected by STRhub: `illumina-str-fastq` — STRhub selected 'illumina-str-fastq' as compatible with upstream input 'fastq' and platform 'illumina'
- Platform used: `illumina` (single documented platform)

## Notes from reading the repository

Recorded automatically from the tool's public files when this run was configured. **Not verified by execution**, and not part of the gates above. Useful for what to check by hand.

- Environment: no proven installation profile; STRhub did not manufacture installation steps.
- Input: the README documents FASTQ (line 187); this plan selects STRhub's illumina-str-fastq reference data.
- read_path: fastqfile -> /data/in/sample.fastq.
- Evaluator limitation: unresolved placeholder; no value was invented.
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
- No sequencing data were processed because execution did not complete

## Scope (read this)

Assessment of documented execution in the stated environment and output format. Concerns reproducible execution only; no claim of accuracy, casework fitness, or regulatory validation.

This is **not** a claim that the genotypes are correct, nor that the tool is fit for casework or meets any regulatory standard. Concordance against known truth is out of scope.

Verified automatically, in a clean environment, on the tool's public source at the pinned commit. This is a record of what happened, not an endorsement by the tool's author.

