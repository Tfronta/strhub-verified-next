# STRhub Verified engine

This is the engine behind [STRhub Verified](https://strhub.app/verified). It
checks whether a public short tandem repeat (STR) tool can be installed and
run from start to finish, on a clean Ubuntu 22.04 LTS (x86_64) machine, at one
exact commit.

You do not need this repository to use the service: paste a public GitHub URL
at [strhub.app/verified/submit](https://strhub.app/verified/submit). The code
is here so that anyone can see how a result was produced and repeat it.

## What a result means

A result says that the tool installed, ran and wrote output with the expected
structure, once, at that commit and with that sample. It does **not** measure
genotype accuracy, concordance, code quality or fitness for casework.

When a run stops, the report shows the command and the exact error. A stop is
a result too, and it often means that a step is missing from the
documentation, not that the software is wrong.

## Three stages

| Stage | Who prepares it | What happens |
|---|---|---|
| 1. As documented | Automated | Runs the installation and usage commands exactly as the repository documents them |
| 2. Standard setup additions | Automated | One extra attempt, using only a fixed list of general additions such as system build packages |
| 3. Manual recipe | Specialist | A versioned recipe in [`manual_recipes/`](manual_recipes) prepares the environment for one specific tool |

The source code of the tool is never edited in any stage. The automated
engine contains no rules written for a particular tool. When a tool needs a
decision of its own, the automated run stops and the case goes to Stage 3.

## Five gates

Each gate is checked in order, and a run stops at the first one that fails.

1. **Available**: the repository and the commit exist.
2. **Installs**: the build or environment setup finishes without errors.
3. **Runs**: the command finishes with exit code 0.
4. **Expected IO**: the output files exist, are not empty and have a valid
   structure. VCF rules are in [`docs/VCF-STRUCTURE.md`](docs/VCF-STRUCTURE.md).
5. **Plausible Output**: the output contains recognizable STR data.

## Run it yourself

You need Python 3.11 or later, git and Docker.

```bash
git clone https://github.com/Tfronta/strhub-verified-next.git
cd strhub-verified-next
pip install pyyaml jsonschema pytest reportlab pillow pypdf
```

**Automated stages**, for any public GitHub repository:

```bash
python harness/local_trial.py --repo https://github.com/owner/tool --out-dir my-trial --docker
```

The report is written to `my-trial/` as JSON, HTML and PDF. Without
`--docker`, the engine only reads the documentation and shows what it would
run.

**A manual recipe**, for example ExpansionHunter:

```bash
python harness/run_manual_recipe.py --slug expansionhunter --out-dir my-recipe --ref-fasta /path/to/hg38.fa
```

**The tests**:

```bash
python -m pytest harness/tests -q
```

The full sequence that GitHub Actions follows, command by command, is in
[`docs/CORRER-PASO-A-PASO.md`](docs/CORRER-PASO-A-PASO.md) (in Spanish).

## What is in this repository

| Path | Content |
|---|---|
| `harness/` | The engine: reads the documentation, prepares the run, checks the gates and writes the report |
| `manual_recipes/` | The Stage 3 recipes, one YAML file per tool |
| `datasets/` | Description, source and terms of each reference sample |
| `illumina_slices/`, `ont_slices/`, `pacbio_slices/` | The reference samples (small GRCh38 slices) |
| `docs/` | The rules that the engine follows |
| `.github/workflows/` | `verify.yml` (Stages 1 and 2), `verify_manual.yml` (Stage 3) and `promote_trial.yml` (publishes a finished trial) |
| [`gh-pages` branch](https://github.com/Tfronta/strhub-verified-next/tree/gh-pages) | The published reports, with their logs |

## Rules for contributors

1. The automated engine never forces a run. It does not guess options, retry
   with other data or include fixes for a particular tool.
2. The website ([strhub-web](https://github.com/Tfronta/strhub-web)) depends
   only on what [`docs/WEB-CONTRACT.md`](docs/WEB-CONTRACT.md) describes. A
   change to one must update the other.
3. Code that nothing uses is removed.

Is a report about your tool wrong or out of date? Please
[open an issue](https://github.com/Tfronta/strhub-verified-next/issues).

## License

The code, recipes and documentation are licensed under the
[GNU Affero General Public License v3.0](LICENSE) (AGPL-3.0-only), the same
license as the STRhub website.

Copyright (C) 2026 Tamara Soledad Frontanilla.

This license does not cover third-party material. The reference samples come
from NIST, Genome in a Bottle, the 1000 Genomes Project and the Human
Pangenome Reference Consortium, and keep the terms of their providers (see
[`datasets/README.md`](datasets/README.md)). The evaluated tools, and any
excerpt of their documentation kept here for testing, belong to their authors.
