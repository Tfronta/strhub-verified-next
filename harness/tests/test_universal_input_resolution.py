"""Universal input-slot grammar and multi-sample cardinality collapse tests.

Verifies that generic user placeholders in documented CLI commands (localized or
custom input flags like `--tu_bam`, positional read placeholders like `reads.fq`,
bracketed/angled metavariables, and comma- or space-separated multi-sample lists
with parallel metadata lists of matching length N) bind transparently to the
mounted reference dataset without requiring explanatory README prose, record full
provenance traceability (including N -> 1 cardinality metadata) in the JSON
report, and resolve to a verified `runs` verdict when gates pass.
"""
from __future__ import annotations

import json
import sys
import pytest
import yaml

import detect_recipe as dr
import fidelity
import propose_manifest as pm
import report as report_module
import verdict


GATES_ALL_PASS = {
    "available": True,
    "installs": True,
    "runs": True,
    "io": True,
    "content": True,
}


def _repo_proposal(readme: str, extra_tree_paths: list[str] | None = None) -> dict:
    files = ["README.md", "Makefile", *(extra_tree_paths or [])]
    tree = {
        "tree": [{"path": p, "type": "blob", "size": 64} for p in files],
        "truncated": False,
    }
    return dr.detect("example-org/genotyper", "a" * 40, tree, readme, "README.md")


def test_localized_custom_input_flag_and_bracketed_placeholder_without_readme_prose():
    # Minimal README: platform named in title, zero prose explaining inputs or `--tu_bam`.
    readme = (
        "# Genotyper (Illumina)\n\n"
        "## Install\n\n```bash\nmake\n```\n\n"
        "## Run\n\n```bash\n./genotyper --tu_bam [tu_muestra] --fasta hg38.fa --out calls.vcf\n```\n"
    )
    prop = _repo_proposal(readme)
    assert prop["input_type"]["statements"]["determined"] is False
    assert prop["input_type"]["how"] == "command"
    assert prop["input_type"]["best"] == "illumina-bam-hg38"

    built = pm.build(prop, "custom-flag-trial")
    review = built["procedure"]
    assert review["install_ready"] is True
    assert review["may_say_runs"] is True, review.get("amendments")
    assert "./genotyper --tu_bam /data/in/input.bam --fasta /data/ref/hg38.fa --out calls.vcf" in review["command_review"]["executed"]

    rewrites = review["provenance"]["derived"]["command_rewrites"]
    read_rw = next(r for r in rewrites if r["role"] == "read_path")
    assert read_rw["original"] == "[tu_muestra]"
    assert read_rw["replacement"] == "/data/in/input.bam"
    assert read_rw["dataset"] == "illumina-bam-hg38"

    v = verdict.decide(GATES_ALL_PASS, procedure=review, manifest=built["manifest"])
    assert v["code"] == "runs"


def test_positional_fastq_placeholder_without_readme_prose_preserves_shipped_files():
    # Positional `reads.fq` alongside a shipped script `run_caller.py` in `tree_paths`,
    # with no prose describing inputs in README.
    readme = (
        "# AmpliconCaller — Illumina MiSeq STR\n\n"
        "## Install\n\n```bash\nmake\n```\n\n"
        "## Usage\n\n```bash\npython3 run_caller.py reads.fq -o profiles.tsv\n```\n"
    )
    prop = _repo_proposal(readme, extra_tree_paths=["run_caller.py"])
    assert prop["input_type"]["statements"]["determined"] is False
    assert prop["input_type"]["best"] == "illumina-str-fastq"

    built = pm.build(prop, "positional-fq-trial")
    review = built["procedure"]
    assert review["may_say_runs"] is True, review.get("amendments")
    assert "python3 run_caller.py /data/in/sample.fastq -o profiles.tsv" in review["command_review"]["executed"]

    rewrites = review["provenance"]["derived"]["command_rewrites"]
    assert len(rewrites) == 1
    assert rewrites[0]["original"] == "reads.fq"
    assert rewrites[0]["replacement"] == "/data/in/sample.fastq"
    assert rewrites[0]["dataset"] == "illumina-str-fastq"

    v = verdict.decide(GATES_ALL_PASS, procedure=review, manifest=built["manifest"])
    assert v["code"] == "runs"


def test_comma_separated_multi_bam_list_without_documentary_backing_is_not_reduced():
    # `bam1,bam2` + parallel `--samples` / `--sex`, with zero README prose: nothing
    # says one sample is a valid instance of the list, so it is never silently
    # reduced to the single registered sample.
    readme = (
        "# CohortCaller (Oxford Nanopore)\n\n"
        "## Install\n\n```bash\nmake\n```\n\n"
        "## Run\n\n```bash\n./caller --bams bam1,bam2 --samples S1,S2 --sex M,F --out calls.vcf\n```\n"
    )
    prop = _repo_proposal(readme)
    built = pm.build(prop, "comma-no-backing-trial")
    review = built["procedure"]
    assert review["may_say_runs"] is False
    ssa = review["provenance"]["derived"].get("single_sample_adaptation")
    assert not (ssa or {}).get("applied")


def test_documented_comma_separated_bam_list_collapses_and_records_cardinality(tmp_path, monkeypatch, capsys):
    # The README documents the list and the 1-to-1 sample-ID alignment: the N -> 1
    # reduction is backed and traced.
    readme = (
        "# CohortCaller (Oxford Nanopore)\n\n"
        "## Install\n\n```bash\nmake\n```\n\n"
        "## Run\n\n```bash\n./caller --bams bam1,bam2 --samples S1,S2 --out calls.vcf\n```\n\n"
        "## Options\n\n"
        "- `--bams`: comma-separated list of BAM files (one or more).\n"
        "- `--samples`: comma-separated list of sample IDs, in the same order as the BAM files.\n"
    )
    prop = _repo_proposal(readme)
    built = pm.build(prop, "comma-collapse-trial")
    review = built["procedure"]
    assert review["may_say_runs"] is True, review.get("amendments")
    exec_cmd = review["command_review"]["executed"]
    assert "./caller --bams /data/in/input.bam --samples S1 --out calls.vcf" in exec_cmd

    ssa = review["provenance"]["derived"]["single_sample_adaptation"]
    assert ssa is not None and ssa["applied"] is True
    assert ssa["original"] == "bam1,bam2"
    assert ssa["replacement"] == "/data/in/input.bam"
    assert ssa["cardinality"] == {"from": 2, "to": 1}
    assert len(ssa["paired_substitutions"]) == 1

    # End-to-end JSON report carries full provenance traceability & verified `runs` verdict.
    mf_path = tmp_path / "manifest.yml"
    rev_path = tmp_path / "review.json"
    io_path = tmp_path / "io.json"
    ct_path = tmp_path / "content.json"
    mf_path.write_text(built["manifest_yml"])
    rev_path.write_text(json.dumps(review))
    io_path.write_text('{"passed": true}')
    ct_path.write_text('{"passed": true}')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(report_module, "ROOT", tmp_path)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "report.py",
            "--manifest", str(mf_path),
            "--available", "pass",
            "--installs", "pass",
            "--runs", "pass",
            "--io", str(io_path),
            "--content", str(ct_path),
            "--procedure-review", str(rev_path),
            "--mode", "trial",
        ],
    )
    assert report_module.main() == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["verdict"]["code"] == "runs"
    rep_rewrites = rep["provenance"]["derived"]["command_rewrites"]
    read_sub = next(r for r in rep_rewrites if r["role"] == "read_path")
    assert read_sub["original"] == "bam1,bam2"
    assert read_sub["replacement"] == "/data/in/input.bam"
    assert read_sub["cardinality"] == {"from": 2, "to": 1}


def test_documented_bam_list_with_a_per_sample_attribute_list_is_not_reduced():
    # `--sex M,F` is a per-sample attribute, not an identifier: reducing it would
    # change what the run claims about the sample, so the reduction is refused.
    readme = (
        "# CohortCaller\n\n"
        "## Install\n\n```bash\nmake\n```\n\n"
        "## Run\n\n```bash\n./caller --bams bam1,bam2 --samples S1,S2 --sex M,F --out calls.vcf\n```\n\n"
        "- `--bams`: comma-separated list of BAM files.\n"
        "- `--samples`: comma-separated list of sample IDs, in the same order as the BAM files.\n"
        "- `--sex`: comma-separated list of sexes, in the same order as the BAM files.\n"
    )
    review = pm.build(_repo_proposal(readme), "comma-attr-trial")["procedure"]
    assert review["may_say_runs"] is False


def test_space_separated_multi_bam_without_documentary_backing_is_not_reduced():
    readme = (
        "# MultiPositional (Illumina)\n\n"
        "## Install\n\n```bash\nmake\n```\n\n"
        "## Run\n\n```bash\n./caller s1.bam s2.bam s3.bam --labels A,B,C -o out.vcf\n```\n"
    )
    review = pm.build(_repo_proposal(readme), "space-no-backing-trial")["procedure"]
    assert review["may_say_runs"] is False


def test_documented_space_separated_multi_bam_and_label_list_collapse_to_single_sample():
    readme = (
        "# MultiPositional (Illumina)\n\n"
        "## Install\n\n```bash\nmake\n```\n\n"
        "## Run\n\n```bash\n./caller s1.bam s2.bam s3.bam --labels A,B,C -o out.vcf\n```\n\n"
        "Usage: `caller BAM [BAM ...]` takes one or more BAM files.\n\n"
        "`--labels`: comma-separated sample labels, one per BAM file.\n"
    )
    prop = _repo_proposal(readme)
    built = pm.build(prop, "space-collapse-trial")
    review = built["procedure"]
    assert review["may_say_runs"] is True, review.get("amendments")
    exec_cmd = review["command_review"]["executed"]
    assert "./caller /data/in/input.bam --labels A -o out.vcf" in exec_cmd

    ssa = review["provenance"]["derived"]["single_sample_adaptation"]
    assert ssa is not None and ssa["applied"] is True
    assert ssa["original"] == "s1.bam s2.bam s3.bam"
    assert ssa["replacement"] == "/data/in/input.bam"
    assert ssa["cardinality"] == {"from": 3, "to": 1}
    assert ssa["paired_substitutions"] == [
        {"role": "sample_list", "original": "A,B,C", "replacement": "A"},
    ]

    v = verdict.decide(GATES_ALL_PASS, procedure=review, manifest=built["manifest"])
    assert v["code"] == "runs"


def test_mismatched_parallel_list_cardinality_still_blocks_cleanly():
    rw = fidelity.rewrite(
        "./caller --bams s1.bam,s2.bam --samples A,B,C --out out.vcf",
        "illumina-bam-hg38",
    )
    assert rw["limitations"]
    assert any("cardinality" in item for item in rw["limitations"])


@pytest.mark.parametrize(
    "cmd,input_type,expected_orig,expected_target",
    [
        ("./caller your_reads -o out.vcf", "illumina-bam-hg38", "your_reads", "/data/in/input.bam"),
        ("./caller my_sample -o out.tsv", "illumina-str-fastq", "my_sample", "/data/in/sample.fastq"),
        ("./caller <input_bam> -o out.vcf", "ont-bam-hg38", "<input_bam>", "/data/in/input.bam"),
        ("./caller --input=example_data -o out.vcf", "illumina-bam-hg38", "example_data", "/data/in/input.bam"),
    ],
)
def test_generic_prefixes_and_metavariables_bind_without_extensions(
    cmd, input_type, expected_orig, expected_target
):
    rw = fidelity.rewrite(cmd, input_type, tree_paths=["README.md", "caller"])
    assert not rw["limitations"], rw
    assert expected_target in rw["command"]
    assert rw["substitutions"][0]["original"] == expected_orig
    assert rw["substitutions"][0]["replacement"] == expected_target


def test_word_count_mentions_never_assign_dataset_or_fake_scope_boundary():
    import assisted_remediation as ar
    import certificate_text as ct

    # Fictional FASTQ tool that mentions "SNP" 7 times in biological prose without declaring platform:
    # must NEVER be stamped with an unregistered dataset or classified as `ours` (Outside automated scope).
    readme = (
        "# SynthForensicFastq\n\n"
        "Processes FASTQ files containing flanking SNP markers. "
        "Each SNP haplotype, SNP allele, SNP flanking site, SNP locus, SNP variant, and SNP read is logged.\n\n"
        "## Usage\n\n```bash\nsynthfq --fastq reads.fastq --out calls.tsv\n```\n"
    )
    tree = {
        "tree": [
            {"path": "README.md", "type": "blob", "size": len(readme)},
            {"path": "pyproject.toml", "type": "blob", "size": 120},
        ],
        "truncated": False,
    }
    prop = dr.detect("example-org/SynthForensicFastq", "b" * 40, tree, readme, "README.md")
    assert prop["input_type"]["best"] is None
    assert prop["input_type"]["candidates"] == []

    built = pm.build(prop, "trial-synth-fq")
    assert built["manifest"]["inputs"] == {}
    assert "no_reference_dataset" not in built["limitations"]
    s1 = ct.step1_says(
        {"verdict": verdict.decide({"available": True, "installs": False, "runs": False, "io": False, "content": False},
                                   procedure=built["procedure"], manifest=built["manifest"], recipe_proposal=prop),
         "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
         "procedure_review": built["procedure"],
         "input_contract": built["manifest"]["inputs"]},
    )
    assert s1["code"] != "ours"

    code, reason = ar.explain_unassisted_reason(
        prop, built["manifest"], built["procedure"],
        installs_passed=False, installs_attempted=False,
    )
    assert code == "platform_undeclared"
    assert "sequencing platform is undeclared" in reason


def test_explicit_registered_dataset_override_stages_in_stage2_and_refuses_format_mismatch():
    import assisted_remediation as ar

    readme = (
        "# SynthForensicFastq\n\n"
        "Takes input FASTQ reads and writes STR profiles.\n\n"
        "## Usage\n\n```bash\nsynthfq --fastq reads.fastq --out calls.tsv\n```\n"
    )
    tree = {
        "tree": [
            {"path": "README.md", "type": "blob", "size": len(readme)},
            {"path": "pyproject.toml", "type": "blob", "size": 120},
        ],
        "truncated": False,
    }
    prop = dr.detect("example-org/SynthForensicFastq", "c" * 40, tree, readme, "README.md")
    built = pm.build(prop, "trial-synth-fq-override")

    # Matching registered FASTQ dataset override plans Stage 2 cleanly.
    plan_ok = ar.plan_assisted_run(
        prop, built["manifest"], built["procedure"],
        installs_passed=False, installs_attempted=False, runs_passed=False, io_passed=False,
        platform_override="illumina-str-fastq",
    )
    assert plan_ok is not None
    assert plan_ok["input_type"] == "illumina-str-fastq"
    assert any(a["rule_id"] == "explicit_platform_override" for a in plan_ok["adjustments"])

    # Mismatched BAM dataset override is refused (never forced into a FASTQ command).
    plan_mismatch = ar.plan_assisted_run(
        prop, built["manifest"], built["procedure"],
        installs_passed=False, installs_attempted=False, runs_passed=False, io_passed=False,
        platform_override="illumina-bam-hg38",
    )
    assert plan_mismatch is None
    code_mm, reason_mm = ar.explain_unassisted_reason(
        prop, built["manifest"], built["procedure"],
        installs_passed=False, installs_attempted=False,
        platform_override="illumina-bam-hg38",
    )
    assert code_mm == "platform_undeclared"
    assert "FASTQ" in reason_mm and "BAM" in reason_mm


def test_stage2_uses_bundled_examples_without_guessing_external_input_platforms():
    import assisted_remediation as ar

    # 1. Fictional MAF alignment caller (outside STRhub's BAM/FASTQ datasets) shipping a working bundled example
    # and a root pyproject.toml without a copyable README install block -> Stage 2 plans bundled example!
    readme_maf = (
        "# FictionalMafCaller\n\n"
        "Genotypes tandem repeats from multiple alignment files (MAF).\n\n"
        "## Quickstart\n\n```bash\nmafcaller examples/demo_repeats.txt examples/demo_align.maf > out/calls.tsv\n```\n"
    )
    tree_maf = {
        "tree": [
            {"path": "README.md", "type": "blob", "size": len(readme_maf)},
            {"path": "pyproject.toml", "type": "blob", "size": 120},
            {"path": "examples/demo_repeats.txt", "type": "blob", "size": 80},
            {"path": "examples/demo_align.maf", "type": "blob", "size": 240},
        ],
        "truncated": False,
    }
    prop_maf = dr.detect("example-org/FictionalMafCaller", "d" * 40, tree_maf, readme_maf, "README.md",
                         extras={"files": {"pyproject.toml": '[project]\nname = "mafcaller"\n[project.scripts]\nmafcaller = "mafcaller:main"\n'}})
    assert prop_maf["example"] is not None
    assert "examples/demo_align.maf" in prop_maf["example"]["inputs_in_repo"]
    built_maf = pm.build(prop_maf, "trial-maf-bundled")
    plan_maf = ar.plan_assisted_run(
        prop_maf, built_maf["manifest"], built_maf["procedure"],
        installs_passed=False, installs_attempted=False, runs_passed=False, io_passed=False,
    )
    assert plan_maf is not None
    assert plan_maf.get("execution_basis") == "example"
    assert plan_maf["input_type"] == ""
    assert "examples/demo_align.maf" in plan_maf["unwrapped_run_cmd"]

    # 2. If a relative data file named by the command is missing from the tree, propose_example refuses it.
    tree_missing = {
        "tree": [
            {"path": "README.md", "type": "blob", "size": len(readme_maf)},
            {"path": "pyproject.toml", "type": "blob", "size": 120},
            {"path": "examples/demo_align.maf", "type": "blob", "size": 240},
        ],
        "truncated": False,
    }
    prop_missing = dr.detect("example-org/FictionalMafCaller", "e" * 40, tree_missing, readme_maf, "README.md")
    assert prop_missing["example"] is None

    # 3. A bundled BAM example is its own evidence. It does not establish
    # compatibility with an external STRhub sample or require a platform guess.
    readme_bam_toy = (
        "# FictionalBamCaller\n\n"
        "Calls STRs from aligned BAM reads.\n\n"
        "## Quickstart\n\n```bash\nbamcaller --bam examples/toy.bam --out calls.vcf\n```\n"
    )
    tree_bam_toy = {
        "tree": [
            {"path": "README.md", "type": "blob", "size": len(readme_bam_toy)},
            {"path": "pyproject.toml", "type": "blob", "size": 120},
            {"path": "examples/toy.bam", "type": "blob", "size": 512},
        ],
        "truncated": False,
    }
    prop_bam = dr.detect("example-org/FictionalBamCaller", "f" * 40, tree_bam_toy, readme_bam_toy, "README.md",
                         extras={"files": {"pyproject.toml": '[project]\nname = "bamcaller"\n[project.scripts]\nbamcaller = "bamcaller:main"\n'}})
    built_bam = pm.build(prop_bam, "trial-bam-antibias")
    plan_bam = ar.plan_assisted_run(
        prop_bam, built_bam["manifest"], built_bam["procedure"],
        installs_passed=False, installs_attempted=False, runs_passed=False, io_passed=False,
    )
    assert plan_bam is not None and plan_bam["execution_basis"] == "example"
    assert plan_bam["input_type"] == ""
    assert "examples/toy.bam" in plan_bam["unwrapped_run_cmd"]
    assert "/data/in/input.bam" not in plan_bam["unwrapped_run_cmd"]


def test_stage2_supplies_python3_dev_for_c_extension_pip_builds():
    import assisted_remediation as ar

    # 1. Stage 2 root `pyproject.toml` / `setup.py` virtualenv builds supply `python3-dev`
    # so any PyPI C-extension dependency compiles cleanly on Ubuntu 22.04.
    readme_root_pkg = (
        "# FictionalPyCaller (Illumina)\n\n"
        "Takes aligned Illumina BAM reads.\n\n"
        "## Usage\n\n```bash\npycaller --bam sample.bam --out calls.tsv\n```\n"
    )
    tree_pkg = {
        "tree": [
            {"path": "README.md", "type": "blob", "size": len(readme_root_pkg)},
            {"path": "pyproject.toml", "type": "blob", "size": 120},
        ],
        "truncated": False,
    }
    prop_pkg = dr.detect("example-org/FictionalPyCaller", "1" * 40, tree_pkg, readme_root_pkg, "README.md")
    built_pkg = pm.build(prop_pkg, "trial-pycaller-pkg")
    plan_pkg = ar.plan_assisted_run(
        prop_pkg, built_pkg["manifest"], built_pkg["procedure"],
        installs_passed=False, installs_attempted=False, runs_passed=False, io_passed=False,
    )
    assert plan_pkg is not None
    assert "python3-dev" in plan_pkg["extra_apt"]
    assert "python3-dev" in plan_pkg["dockerfile"]

    # 2. When Stage 1 attempted a documented `pip install .` build and failed on missing `Python.h`,
    # Stage 2 detects `Python.h: No such file` in `log_build.txt` and installs `python3-dev`.
    readme_doc_pip = (
        "# FictionalCExtCaller (Illumina)\n\n"
        "## Install\n\n```bash\npip install .\n```\n\n"
        "## Usage\n\n```bash\ncextcaller --bam sample.bam --out calls.tsv\n```\n"
    )
    prop_cext = dr.detect("example-org/FictionalCExtCaller", "2" * 40, tree_pkg, readme_doc_pip, "README.md")
    built_cext = pm.build(prop_cext, "trial-cext-pip")
    plan_cext = ar.plan_assisted_run(
        prop_cext, built_cext["manifest"], built_cext["procedure"],
        installs_passed=False, installs_attempted=True, runs_passed=False, io_passed=False,
        build_log_text="src/ext.c:12:10: fatal error: Python.h: No such file or directory\ncompilation terminated.\n",
    )
    assert plan_cext is not None
    assert "python3-dev" in plan_cext["extra_apt"]
    assert any(a["rule_id"] == "missing_apt_build_tool" for a in plan_cext["adjustments"])


def test_example_wrapper_propagates_failing_upstream_exit_code_across_posix_pipes(tmp_path):
    import subprocess
    import prepare

    inner = "nonexistent_fictional_caller_xyz --bam sample.bam | grep '^#CHROM' -A 1 | cut -f 1,2,4"
    wrapped = prepare.example_wrapper(inner, str(tmp_path))
    assert prepare.unwrap_example(wrapped) == (inner, str(tmp_path))

    # Backward compatibility with historical manifests recorded before `set -o pipefail;`
    legacy = wrapped.replace("( set -o pipefail; ", "( ", 1)
    assert prepare.unwrap_example(legacy) == (inner, str(tmp_path))

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    proc = subprocess.run(["/bin/bash", "-c", wrapped.replace("/data/out", str(out_dir))], capture_output=True, text=True)
    assert proc.returncode != 0


def test_stage2_root_manifest_initializes_git_submodules_when_gitmodules_present():
    import assisted_remediation as ar

    readme = (
        "# FictionalSubmodCaller (Illumina)\n\n"
        "Calls repeats from Illumina FASTQ reads.\n\n"
        "## Usage\n\n```bash\n./bin/submod_caller reads_1.fq reads_2.fq > calls.tsv\n```\n"
    )
    tree = {
        "tree": [
            {"path": "README.md", "type": "blob", "size": len(readme)},
            {"path": "Makefile", "type": "blob", "size": 120},
            {"path": ".gitmodules", "type": "blob", "size": 95},
        ],
        "truncated": False,
    }
    prop = dr.detect("example-org/FictionalSubmodCaller", "3" * 40, tree, readme, "README.md")
    built = pm.build(prop, "trial-submod-root")
    plan = ar.plan_assisted_run(
        prop, built["manifest"], built["procedure"],
        installs_passed=False, installs_attempted=False, runs_passed=False, io_passed=False,
    )
    assert plan is not None
    assert plan["init_submodules"] is True
    rule_ids = [a["rule_id"] for a in plan["adjustments"]]
    assert "standard_manifest_in_root" in rule_ids
    assert "uninitialized_submodules" in rule_ids


def test_constructive_feedback_distinguishes_build_vs_runtime_diagnostics_and_install_reasons():
    import diagnose_log
    import generate_pdf

    # 1. Build timeout is recognized by diagnose_log and surfaced in PDF constructive feedback
    bto_log = "Solving environment: ...working... STRhub: the build was stopped at the time limit of 20 minutes.\n"
    diags = diagnose_log.diagnose(bto_log)
    assert any(d["id"] == "build_timeout" and d["examples"] == ["20"] for d in diags)

    fb_timeout = generate_pdf.build_constructive_feedback({
        "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
        "verdict": {"code": "fails", "reason": "The environment did not build from the declared install steps."},
        "install_detail": {"passed": False, "diagnostics": diags},
        "build_log_text": bto_log,
        "run_log_text": "",
    })
    assert any("20-minute automated runner time limit" in it["observed"] for it in fb_timeout["items"])
    assert fb_timeout["honest_note"] == ""

    # 2. Build-phase missing Python module and build-phase missing `./configure` never claim setup completed
    fb_build_diags = generate_pdf.build_constructive_feedback({
        "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
        "verdict": {"code": "undetermined", "reason": "No copyable install block."},
        "assisted_run": {
            "attempted": True,
            "passed": False,
            "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
            "adjustments": [],
            "diagnostics": {
                "build": [
                    {"id": "missing_module", "severity": "error", "examples": ["zyx_build_ext"]},
                    {"id": "cmd_not_found", "severity": "error", "examples": ["./vendor_sub/configure"]},
                ],
            },
        },
        "build_log_text": "",
        "run_log_text": "",
    })
    ids = [it["id"] for it in fb_build_diags["items"]]
    assert "diag_missing_module_build" in ids
    assert "diag_cmd_not_found_build" in ids
    for it in fb_build_diags["items"]:
        assert "After setup completed" not in it["observed"]
    mod_it = next(it for it in fb_build_diags["items"] if it["id"] == "diag_missing_module_build")
    assert "`zyx_build_ext`" in mod_it["observed"] and "pyproject.toml" in mod_it["suggestion"]
    cmd_it = next(it for it in fb_build_diags["items"] if it["id"] == "diag_cmd_not_found_build")
    assert "`./vendor_sub/configure`" in cmd_it["observed"] and "--recursive" in cmd_it["suggestion"]

    # 3. Pre-execution install suggestions match remote-Git URL vs out-of-profile step
    fb_remote_git = generate_pdf.build_constructive_feedback({
        "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
        "verdict": {
            "code": "undetermined",
            "reason": "Documented installation installs from a remote Git URL or ref (README.md, line 12: `pip install git+https://example.org/synth.git`); Level 1 stops.",
            "blockers": [{"code": "install_not_copyable"}],
        },
        "procedure_review": {
            "install_ready": False,
            "installation": {
                "gap": "commit",
                "reason": "Documented installation installs from a remote Git URL or ref (README.md, line 12: `pip install git+https://example.org/synth.git`).",
            },
        },
        "assisted_run": {"attempted": False, "passed": False, "skip_reason_code": "platform_undeclared"},
    })
    inst_remote = next(it for it in fb_remote_git["items"] if it["id"] == "doc_missing_install")
    assert "pip install ." in inst_remote["suggestion"]

    fb_out_profile = generate_pdf.build_constructive_feedback({
        "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
        "verdict": {
            "code": "undetermined",
            "reason": "An installation step is outside this profile (README.md, line 19: `conda create -n $CUSTOM_ENV`); STRhub does not interpret, complete or skip it.",
            "blockers": [{"code": "install_not_copyable"}],
        },
        "procedure_review": {
            "install_ready": False,
            "installation": {
                "gap": "commit",
                "reason": "An installation step is outside this profile (README.md, line 19: `conda create -n $CUSTOM_ENV`).",
            },
        },
        "assisted_run": {"attempted": False, "passed": False, "skip_reason_code": "platform_undeclared"},
    })
    inst_out = next(it for it in fb_out_profile["items"] if it["id"] == "doc_missing_install")
    assert "self-contained commands from the repository root" in inst_out["suggestion"]


def test_no_forcing_guardrails_remain_intact():
    from tests import test_no_forcing_guardrails as guardrails

    guardrails.test_no_tool_specific_identifiers_in_automatic_engine_ast()
    guardrails.test_no_legacy_preparations_imported_in_automatic_engine()
    guardrails.test_upstream_checkout_mount_is_always_read_only_and_bounded()
