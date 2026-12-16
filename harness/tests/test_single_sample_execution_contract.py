"""Generic policy regressions: no repository identity determines admission."""
import copy
import json
import pathlib

import pytest
import yaml

import assisted_remediation as ar
import authorization
import certificate_text as ct
import detect_recipe as dr
import fidelity
import generate_pdf
from test_adversarial_astra_contracts import _detect_fictional
from test_engine import Fake, base_plan, go, stage


@pytest.mark.parametrize("flag", ["--bams", "--reads", "--input"])
@pytest.mark.parametrize("text,requires_multi", [
    ("comma-separated list of BAM files.", False),
    ("accepts multiple alignment files.", False),
    ("list of BAM files. A single sample is insufficient.", True),
    ("list of BAM files; minimum sample count is 2.", True),
    ("list of BAM files; needs five samples.", True),
    ("list of BAM files. Requires at least\n two samples.", True),
])
def test_list_syntax_never_proves_a_single_sample(flag, text, requires_multi):
    command = f"reader {flag} alpha.bam,beta.bam --out calls.vcf"
    readme = ("# Fictional reader\nOxford Nanopore sequencing data.\n"
              "## Installation\n```sh\nmake\n```\n"
              f"## Usage\n```sh\n{command}\n```\n{flag}: {text}\n")
    proposal, manifest, review = _detect_fictional(
        "unseen-lab/reader", "e" * 40, readme, ["README.md", "Makefile"],
        {"Makefile": "all:\n\tcc main.c -o reader\n"})
    assert not proposal["single_sample_bams"]["allowed"]
    assert not review["may_say_runs"]
    assert "alpha.bam,beta.bam" in manifest["run"]["cmd"]
    plan = ar.plan_assisted_run(
        proposal, manifest, review,
        installs_passed=True, installs_attempted=True, runs_passed=False, io_passed=False,
    )
    if requires_multi:
        assert plan is None
    else:
        assert plan is not None
        assert "/data/in/input.bam" in plan["unwrapped_run_cmd"]
        assert "alpha.bam" not in plan["unwrapped_run_cmd"]
        assert any(a["rule_id"] == "positional_reads_arg" for a in plan["adjustments"])


@pytest.mark.parametrize("phrase", [
    "one or more BAM files, separated by commas",
    "one or several alignment files",
    "BAM files (one or more)",
    "BAM [BAM ...]",
])
def test_positive_cardinality_is_cited_and_revalidated(phrase):
    text = f"--reads: {phrase}"
    command = "reader --reads alpha.bam,beta.bam -o calls.vcf"
    ss = dr.detect_single_sample_bams(text, command=command)
    proposal = {"single_sample_bams": ss,
                "source_documents": [{"file": "README.md", "text": text}]}
    assert fidelity.documented_single_sample(proposal, command)
    proposal["source_documents"][0]["text"] = "--reads: a list of BAM files"
    proposal["single_sample_bams"]["text"] = proposal["source_documents"][0]["text"]
    assert not fidelity.documented_single_sample(proposal, command)


def passing_assisted():
    return {"attempted": True, "passed": True, "content_verified": False,
            "gates": {"available": True, "installs": True, "runs": True, "io": True, "content": False},
            "execution_trace": {
                "build": {"executed": False, "exit_code": None, "passed": True, "reused_stage1_image": True},
                "run": {"executed": True, "exit_code": 0, "passed": True},
                "io_verified": True, "content_verified": False}}


@pytest.mark.parametrize("rc", [1, 17, 137, None, True, "0"])
def test_positive_gate_requires_successful_run_receipt(rc):
    assisted = passing_assisted()
    assert authorization.assisted_validation({"assisted_run": assisted}).valid
    assisted["execution_trace"]["run"]["exit_code"] = rc
    assert not authorization.assisted_validation({"assisted_run": assisted}).valid


def test_legacy_receipts_and_installed_but_unexecuted_are_distinct():
    assisted = passing_assisted()
    del assisted["execution_trace"]
    assert authorization.assisted_validation({"assisted_run": assisted}).valid
    assisted.update(passed=False, gates={"available": True, "installs": True, "runs": False, "io": False, "content": False})
    assert not ct.any_run_executed({"assisted_run": assisted})
    assisted["execution_trace"] = {"run": {"executed": True, "exit_code": 17, "passed": False}}
    assert ct.any_run_executed({"assisted_run": assisted})
    assert authorization.assisted_validation({"assisted_run": assisted}).valid


def test_build_reuse_cannot_hide_a_failed_build_receipt():
    assisted = passing_assisted()
    assisted["execution_trace"]["build"].update(executed=True, exit_code=137)
    assert not authorization.assisted_validation({"assisted_run": assisted}).valid


@pytest.mark.parametrize("code", ["undetermined", "fails", "out_of_scope"])
def test_negative_verdict_never_becomes_success_in_conclusions(code):
    cfg = {"verdict": {"code": code, "reason": "synthetic"},
           "gates": dict.fromkeys(["available", "installs", "runs", "io"], True)}
    assert not ct.plain_conclusion_items_for(cfg)[0][1].startswith("Yes")
    assert not ct.interpret_result_items_for(cfg)[0][1].startswith("Yes")


def test_pdf_refuses_contradictory_assisted_record(tmp_path, monkeypatch):
    manifest = {"tool": {"name": "Reader", "version": "test"}, "report": {"slug": "fixture"}}
    path = tmp_path / "manifest.yml"
    path.write_text(yaml.safe_dump(manifest))
    assisted = passing_assisted()
    assisted["execution_trace"]["run"]["exit_code"] = 137
    (tmp_path / "fixture.json").write_text(json.dumps({"assisted_run": assisted}))
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match="Inconsistent execution evidence"):
        generate_pdf.load_config(str(path))


@pytest.mark.parametrize("example_rc,external_rc", [(0, 17), (17, 0)])
def test_example_and_external_observations_remain_independent(tmp_path, example_rc, external_rc):
    fake = Fake(tmp_path, run_example=example_rc, run_external=external_rc)
    rec = go(tmp_path, base_plan(example_ready="1", example_cmd="reader example.bam"), fake)
    assert stage(rec, "runs_example")["exit_code"] == example_rc
    assert stage(rec, "runs_external")["exit_code"] == external_rc
    assert fake.kinds().count("run_example") == fake.kinds().count("run_external") == 1
    assert rec["ladder"]["runs"] == ("success" if external_rc == 0 else "failure")


def test_documented_version_conflict_is_not_an_automatic_pin_change():
    commands = [{"text": "conda create -n demo python=3.8 -y"}]
    review = {"installation": {"commands": commands}}
    original = copy.deepcopy(review)
    code, _ = ar.explain_unassisted_reason({}, {}, review, installs_passed=False,
        installs_attempted=True, build_log_text="Requires-Python >=3.9")
    assert code == "documented_version_conflict"
    assert review == original


@pytest.mark.parametrize("requirement", [
    "A single sample is insufficient.", "minimum sample count is 2.",
    "Requires at least\n two samples.", "Requires five samples.",
])
def test_conflicting_minimum_overrides_positive_list_syntax(requirement):
    doc = "--reads: one or more BAM files.\n" + requirement
    assert not dr.detect_single_sample_bams(doc, command="reader --reads a.bam,b.bam")["allowed"]


def test_bundled_example_does_not_require_an_external_platform_guess():
    readme = ("# Reader\nReads BAM files.\n## Install\n```sh\npip install .\n```\n"
              "## Example\n```sh\nreader --bam examples/demo.bam -o calls.vcf\n```\n")
    proposal, manifest, review = _detect_fictional("fictional-lab/reader", "e" * 40, readme,
        ["README.md", "pyproject.toml", "examples/demo.bam"],
        {"pyproject.toml": '[project]\nname = "reader"\nversion = "0.1.0"\n'})
    plan = ar.plan_assisted_run(proposal, manifest, review, installs_passed=False,
        installs_attempted=False, runs_passed=False, io_passed=False)
    assert plan is not None and plan["execution_basis"] == "example"
    assert "examples/demo.bam" in plan["unwrapped_run_cmd"]
    assert "/data/in/input.bam" not in plan["unwrapped_run_cmd"]


@pytest.mark.parametrize("bad_doc", [
    "Requires one or more spanning reads at each locus.",
    "Requires one or more supporting alignments per repeat allele.",
    "Processes one or more BAM files during batch post-processing.",
    "Usage: reader --bams <list> --region REGION [REGION ...]",
])
def test_h3_unrelated_prose_or_other_option_synopsis_never_licenses_reduction(bad_doc):
    cmd = "reader --bams alpha.bam,beta.bam -o calls.vcf"
    ss = dr.detect_single_sample_bams(f"# Reader\n\n{bad_doc}\n", command=cmd)
    assert ss["allowed"] is False


def test_h4_extensionless_read_lists_and_undocumented_aux_comma_flags_block_reduction():
    assert dr.read_sample_count("reader --reads s1,s2,s3 --ref hg38.fa -o out.vcf") == 3
    assert dr.read_sample_count("reader -i s1,s2 --ref hg38.fa -o out.vcf") == 2
    assert dr.read_sample_count("reader --input alpha,beta -o out.vcf") == 2

    cmd = "reader --bams a.bam,b.bam --groups g1,g2 -o out.vcf"
    doc = "--bams: one or more BAM files, separated by commas."
    proposal = {
        "single_sample_bams": {
            "allowed": True,
            "file": "README.md",
            "line": 1,
            "text": doc,
            "evidence_source": "README.md:L1",
            "paired_flags": [],
        },
        "source_documents": [{"file": "README.md", "text": doc}],
    }
    assert fidelity.documented_single_sample(proposal, cmd) is False
    rewritten, _, adjs = ar._assisted_rewrite_command(
        cmd,
        "illumina-bam-hg38",
        None,
        allow_multi_collapse=True,
        paired_roles=fidelity.documented_parallel_roles(proposal),
    )
    assert "/data/in/input.bam" not in rewritten
    assert not any(a["rule_id"] == "positional_reads_arg" for a in adjs)


def test_h1_stage1_bundled_example_pass_validates_in_json_index_and_pdf(tmp_path, monkeypatch):
    import build_index
    import execution_contract as ec
    import report as report_mod

    readme = (
        "# MultiDemo\n"
        "Profiles Illumina BAM alignments.\n"
        "## Installation\n```bash\npip install .\n```\n"
        "## Quickstart\n```bash\npython3 multidemo.py --bams examples/a.bam,examples/b.bam --out calls.vcf\n```\n"
    )
    tree = ["README.md", "pyproject.toml", "multidemo.py", "examples/a.bam", "examples/b.bam"]
    files = {"pyproject.toml": '[project]\nname = "multidemo"\nversion = "0.1.0"\n'}
    proposal, manifest, review = _detect_fictional("fictional-lab/multidemo", "d" * 40, readme, tree, files)
    assert review["install_ready"] is True and review["example_ready"] is True and review["may_say_runs"] is False

    # H5b: Stage 2 does not re-execute an already-run Stage 1 bundled example when no adjustments apply
    assert ar.plan_assisted_run(
        proposal, manifest, review,
        installs_passed=True, installs_attempted=True, runs_passed=False, io_passed=False,
    ) is None

    run_env = tmp_path / "env"
    run_env.mkdir()
    (run_env / "datasets").symlink_to(pathlib.Path(__file__).resolve().parents[2] / "datasets")
    mf_path = run_env / "manifest.yml"
    mf_path.write_text(yaml.safe_dump(manifest))
    ex_json = run_env / "example.json"
    ex_json.write_text(json.dumps({"applicable": True, "passed": True, "files": ["calls.vcf"]}))
    rec_json = run_env / "run_record.json"
    rec_json.write_text(json.dumps({
        "outcomes": {"available": "success", "installs": "success", "runs_example": "success", "runs_external": "skipped"},
        "ladder": {"runs": "skipped"},
        "environment_built": "primary",
    }))
    rev_json = run_env / "review.json"
    rev_json.write_text(json.dumps(review))
    prop_json = run_env / "proposal.json"
    prop_json.write_text(json.dumps(proposal))

    monkeypatch.setattr(report_mod, "ROOT", run_env)
    monkeypatch.setattr(
        "sys.argv",
        [
            "report.py",
            "--manifest", str(mf_path),
            "--engine-record", str(rec_json),
            "--example", str(ex_json),
            "--procedure-review", str(rev_json),
            "--recipe-proposal", str(prop_json),
            "--ref", "d" * 40,
            "--mode", "trial",
        ],
    )
    assert report_mod.main() == 0
    slug = manifest["report"]["slug"]
    rep = json.loads((run_env / "reports" / f"{slug}.json").read_text())
    assert rep["verdict"]["code"] == "runs" and rep["verdict"]["basis"] == "example"
    assert ec.presentation_errors(rep) == []
    assert ct.documented_run_executed(rep) is True

    cat = build_index.build_catalogue(run_env / "reports")
    assert cat["tools"][0]["verdict"] == "runs"
    assert cat["tools"][0].get("contract_valid") is not False

    monkeypatch.chdir(run_env)
    cfg = generate_pdf.load_config(str(mf_path), publishable=False)
    assert cfg["input_type"] == ""
    assert cfg["dataset"] == {}


def test_h2_contradictory_records_fail_report_and_pdf_and_degrade_index(tmp_path, monkeypatch):
    import build_index
    import execution_contract as ec

    base_rep = {
        "schema": "strhub-verified/1",
        "tool": {"name": "BrokenRecord", "version": "0.1"},
        "source": {"repo": "https://github.com/fictional/broken", "ref_resolved": "f" * 40},
        "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
        "level": "available",
        "verdict": {"code": "undetermined", "title": "Undetermined", "reason": "none"},
        "assisted_run": passing_assisted(),
    }
    # Stage 1 installs=False vs Stage 2 reused_stage1_image=True
    assert any("reused build contradicts unbuilt Stage 1" in e for e in ec.presentation_errors(base_rep))

    # Stage 1 available=False vs Stage 2 available=True
    unavail_rep = copy.deepcopy(base_rep)
    unavail_rep["gates"]["available"] = False
    unavail_rep["level"] = "none"
    unavail_rep["assisted_run"]["execution_trace"]["build"] = {
        "executed": True, "exit_code": 0, "passed": True, "reused_stage1_image": False,
    }
    assert any("available contradicts Stage 1" in e for e in ec.presentation_errors(unavail_rep))

    # Executed run with zero container_invocations or empty attempts
    zero_inv = copy.deepcopy(base_rep)
    zero_inv["gates"]["installs"] = True
    zero_inv["assisted_run"]["execution_trace"]["run"].update(container_invocations=0, attempts=[])
    assert ec.presentation_errors(zero_inv)

    # Index degrades historical/corrupt JSON instead of advertising green/amber
    reports_dir = tmp_path / "reports"
    reports_dir.mkdir()
    (reports_dir / "broken.json").write_text(json.dumps(zero_inv))
    cat = build_index.build_catalogue(reports_dir)
    entry = cat["tools"][0]
    assert entry["contract_valid"] is False
    assert entry["level"] == "none"
    assert entry["assisted_runs"] is False
    assert entry["label"] == "Inconsistent execution evidence"
    html = build_index.render(reports_dir)
    assert "Inconsistent execution evidence" in html


def test_h6a_unproven_multi_sample_reports_specific_reason_and_structural_regions_stay_strict():
    import pathlib as _pl
    # Homogeneous multi-sample list without >=2 requirement runs in Stage 2 on the single reference sample
    readme_hom = (
        "# HomogeneousMulti\n"
        "Takes Illumina BAM files for short tandem repeat genotyping.\n"
        "## Install\n```bash\nmake\n```\n"
        "## Usage\n```bash\n./unproven --bams s1.bam,s2.bam -o out.vcf\n```\n"
    )
    prop_hom, mf_hom, rev_hom = _detect_fictional(
        "fictional-lab/homogeneous", "c" * 40, readme_hom, ["README.md", "Makefile"],
        {"Makefile": "all:\n\tcc main.c -o unproven\n"},
    )
    plan_hom = ar.plan_assisted_run(
        prop_hom, mf_hom, rev_hom, installs_passed=True, installs_attempted=True, runs_passed=False, io_passed=False,
    )
    assert plan_hom is not None
    assert "/data/in/input.bam" in plan_hom["unwrapped_run_cmd"]
    assert any(a["rule_id"] == "positional_reads_arg" for a in plan_hom["adjustments"])

    # Undocumented parallel per-sample list (`--samps A,B`) blocks unsafe reduction in Stage 2
    readme = (
        "# UnprovenMulti\n"
        "Takes Illumina BAM files for short tandem repeat genotyping.\n"
        "## Install\n```bash\nmake\n```\n"
        "## Usage\n```bash\n./unproven --bams s1.bam,s2.bam --samps A,B -o out.vcf\n```\n"
    )
    proposal, manifest, review = _detect_fictional(
        "fictional-lab/unproven", "c" * 40, readme, ["README.md", "Makefile"],
        {"Makefile": "all:\n\tcc main.c -o unproven\n"},
    )
    assert ar.plan_assisted_run(
        proposal, manifest, review, installs_passed=True, installs_attempted=True, runs_passed=False, io_passed=False,
    ) is None
    code, reason = ar.explain_unassisted_reason(
        proposal, manifest, review, installs_passed=True, installs_attempted=True,
    )
    assert code == "multi_sample_reduction_unproven"
    assert "multiple input samples" in reason

    # Structural regions parser rejects informal parenthetical prose and incompatible 9-col tables
    assert dr.detect_regions_format("# T\n--loci x.bed # 4-col, with motif as last column\n")["format"] is None
    amb = dr.detect_regions_format(
        "# T\n| CHROM | START | END | MOTIF |\n| CHROM | START | END | MOTIF_LEN | NUM_COPIES |\n"
    )
    assert amb["format"] is None and amb["ambiguous"] is True

    # Y-STR scope requires an explicit Y-STR scope declaration without autosomal scope
    r_table_only = dr.detect_input_type(
        "# AutoTool\nTakes Illumina BAM files.\n| DYS389I | DYS389II | DYS390 | DYS391 |\n",
        [],
        command="autotool --bam s.bam -o out.vcf",
    )
    assert r_table_only["best"] == "illumina-bam-hg38"
    r_ystr = dr.detect_input_type(
        "# MaleTool: genotyping Y-STRs from Illumina BAM alignments\nTakes Illumina BAM files.\n",
        [],
        command="maletool --bam s.bam -o out.tsv",
    )
    assert r_ystr["best"] == "illumina-bam-hg38-y"


def test_build_catalogue_exports_out_of_scope_and_stage2_attempt_flags(tmp_path):
    import build_index

    reports_dir = tmp_path / "reports"
    reports_dir.mkdir()
    gates_avail = {"available": True, "installs": False, "runs": False, "io": False, "content": False}

    # 1) Interactive R library -> out_of_scope=True
    (reports_dir / "rlib.json").write_text(json.dumps({
        "schema": "strhub-verified/1",
        "instrument": "documented",
        "tool": {"name": "RLib", "version": "0.1"},
        "source": {"repo": "https://github.com/fictional/rlib", "ref_resolved": "1" * 40},
        "level": "available",
        "gates": gates_avail,
        "verdict": {"code": "undetermined", "basis": "scope", "reason": "interactive library function call"},
        "step1": {"code": "ours", "headline": "h", "body": "b", "missing": [], "guide": "g"},
        "assisted_run": {"attempted": False, "passed": False, "level": "available", "skip_reason_code": "non_cli_library"},
    }))

    # 2) Missing docs steps -> out_of_scope=False
    (reports_dir / "missingdocs.json").write_text(json.dumps({
        "schema": "strhub-verified/1",
        "instrument": "documented",
        "tool": {"name": "MissingDocs", "version": "0.1"},
        "source": {"repo": "https://github.com/fictional/missingdocs", "ref_resolved": "2" * 40},
        "level": "available",
        "gates": gates_avail,
        "verdict": {"code": "undetermined", "basis": "readme", "reason": "No command found."},
        "step1": {"code": "cannot_tell", "headline": "h", "body": "b", "missing": ["command"], "guide": "g"},
        "assisted_run": {"attempted": False, "passed": False, "level": "available", "skip_reason_code": "no_run_command"},
    }))

    # 3) Stage 1 undetermined + Stage 2 attempted runtime failure -> assisted_attempted=True, assisted_level="installs"
    (reports_dir / "s2runtimefail.json").write_text(json.dumps({
        "schema": "strhub-verified/1",
        "instrument": "documented",
        "tool": {"name": "S2RuntimeFail", "version": "0.1"},
        "source": {"repo": "https://github.com/fictional/s2fail", "ref_resolved": "3" * 40},
        "level": "available",
        "gates": gates_avail,
        "verdict": {"code": "undetermined", "basis": "recipe", "reason": "install outside profile"},
        "step1": {"code": "cannot_tell", "headline": "h", "body": "b", "missing": ["install"], "guide": "g"},
        "assisted_run": {
            "attempted": True,
            "passed": False,
            "level": "installs",
            "gates": {"available": True, "installs": True, "runs": False, "io": False, "content": False},
            "execution_trace": {
                "build": {"executed": True, "exit_code": 0, "passed": True, "reused_stage1_image": False},
                "run": {"executed": True, "exit_code": 1, "passed": False, "container_invocations": 1, "attempts": [{"dataset": "ont-bam-hg38", "adopted": True, "exit_code": 1}]},
                "io_verified": False,
                "content_verified": False,
            },
        },
    }))

    cat = build_index.build_catalogue(reports_dir)
    by_slug = {e["slug"]: e for e in cat["tools"]}
    assert by_slug["rlib"]["out_of_scope"] is True
    assert by_slug["rlib"]["assisted_attempted"] is False
    assert by_slug["missingdocs"]["out_of_scope"] is False
    assert by_slug["missingdocs"]["assisted_attempted"] is False
    assert by_slug["s2runtimefail"]["out_of_scope"] is False
    assert by_slug["s2runtimefail"]["assisted_attempted"] is True
    assert by_slug["s2runtimefail"]["assisted_level"] == "installs"
