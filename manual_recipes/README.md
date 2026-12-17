# Reproducible Ubuntu 22.04 Manual Verification Recipes (Stage 3)

Each YAML file in this directory defines an audited, reproducible **Stage 3 (Manual Verification)** environment recipe executed inside a clean **`Ubuntu 22.04 LTS (linux/amd64)`** container against an unmodified git checkout of the official upstream repository at an immutable 40-character commit SHA.

## Methodological principles

1. **Homogeneous baseline across all 3 stages:** Stages 1, 2, and 3 share the exact same operating system (`Ubuntu 22.04 LTS`, `x86_64`) and registered open-access reference slices (`datasets/*/dataset.yml`), eliminating host OS or CPU architecture differences as confounding variables.
2. **Unmodified upstream source code:** `harness/manual_record.py` verifies `git remote get-url origin`, full 40-character `HEAD` commit SHA, and `git status --porcelain` before and after execution. No source patches are applied; if an unmodified upstream commit still fails after preparing its documented dependencies and configuration files, that failure (`Manual · Fails`) is recorded verbatim.
3. **Mechanical output validation:** Every run's stdout/stderr, exit code, and output files are validated mechanically by `harness/vcf_structure.py` (`Expected IO`) and `harness/content_auto.py` (`Plausible Output`), and checked for zero personal path or hostname tokens by `harness/publish_manual.py`.

## Reproducing any recipe locally or in CI

```bash
# Locally with Docker (linux/amd64):
python3 harness/run_manual_recipe.py \
  --slug expansionhunter \
  --out-dir /tmp/bundle-expansionhunter \
  --ref-fasta /path/to/hg38.fa

# On GitHub Actions (native ubuntu-22.04 runners):
gh workflow run verify_manual.yml -f slugs=all -f publish=false
```
