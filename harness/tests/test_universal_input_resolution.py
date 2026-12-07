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


def test_no_forcing_guardrails_remain_intact():
    from tests import test_no_forcing_guardrails as guardrails

    guardrails.test_no_tool_specific_identifiers_in_automatic_engine_ast()
    guardrails.test_no_legacy_preparations_imported_in_automatic_engine()
    guardrails.test_upstream_checkout_mount_is_always_read_only_and_bounded()
