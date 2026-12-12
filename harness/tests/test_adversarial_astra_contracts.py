"""End-to-end adversarial contract tests covering methodological integrity invariants.

All fixtures use unseen fictional tool names, synthetic repositories, and varied
documentation paraphrases so no rule is coupled to known catalog tools. Every file
write stays strictly inside pytest's isolated `tmp_path`.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
HARNESS = ROOT / "harness"
if str(HARNESS) not in sys.path:
    sys.path.insert(0, str(HARNESS))

import assisted_remediation as ar
import authorization
import detect_recipe as dr
import fidelity
import generate_pdf
import procedure
import propose_manifest as pm
from engine import stages


def _flowables_plain_text(flowables) -> str:
    """Recursively extract visible text from ReportLab flowables without rendering."""
    chunks: list[str] = []
    for el in flowables or []:
        txt = getattr(el, "text", None)
        if isinstance(txt, str):
            chunks.append(txt)
        content = getattr(el, "_cellvalues", None)
        if isinstance(content, list):
            for row in content:
                if isinstance(row, list):
                    chunks.append(_flowables_plain_text(row))
                else:
                    chunks.append(_flowables_plain_text([row]))
        sub = getattr(el, "_content", None)
        if isinstance(sub, list):
            chunks.append(_flowables_plain_text(sub))
    return "\n".join(c for c in chunks if c)


def _detect_fictional(repo_slug: str, ref: str, readme: str, tree_paths: list[str], extras: dict[str, str]):
    tree_resp = {"tree": [{"path": p, "type": "blob"} for p in tree_paths]}
    proposal = dr.detect(repo_slug, ref, tree_resp, readme, "README.md", extras=extras)
    built = pm.build(proposal, f"trial-{repo_slug.split('/')[-1]}", submitted_by="third_party")
    proposal["limitations"] = built["limitations"]
    manifest = built["manifest"]
    rev = authorization.prepare_review(
        proposal,
        manifest,
        built["limitations"],
        (manifest.get("caveats") or {}).get("items") or [],
    )
    return proposal, manifest, rev


# ── Condition 1 (H1 & H2): Semantic Preservation of Documented Inputs ─────────


@pytest.mark.parametrize(
    "cardinality_sentence,cmd",
    [
        (
            "A comma-separated list of BAM files; at least two samples are required.",
            "novel --bams case.bam,control.bam -o calls.tsv",
        ),
        (
            "Pass comma-delimited Illumina BAM paths (`--bams`); requires two or more samples.",
            "quasar --bams sample1.bam,sample2.bam -o calls.vcf",
        ),
        (
            "`--reads`: comma-separated BAM list (minimum of 2 alignments per cohort run).",
            "cohortcaller --reads a.bam,b.bam --out cohort.vcf",
        ),
    ],
)
def test_h1_min_cardinality_comma_list_never_collapses_to_single_sample(
    cardinality_sentence: str, cmd: str
):
    prog = cmd.split()[0]
    readme = f"""# {prog}

Illumina short-read cohort repeat caller.

## Installation
```bash
pip install .
```

## Usage
`--bams` / `--reads`: {cardinality_sentence}

```bash
{cmd}
```
"""
    tree = ["README.md", "pyproject.toml", f"{prog}/__init__.py"]
    files = {
        "pyproject.toml": f'[project]\nname = "{prog}"\nversion = "0.1.0"\n',
    }

    ss = dr.detect_single_sample_bams(readme, [], "README.md", cmd)
    assert ss["allowed"] is False
    assert ss.get("multi_sample_required") is True

    proposal, manifest, rev = _detect_fictional(
        f"fictional-lab/{prog}", "a" * 40, readme, tree, files
    )
    assert rev["may_say_runs"] is False
    assert rev["blocker"] != "ready"

    plan = ar.plan_assisted_run(
        proposal,
        manifest,
        rev,
        installs_passed=False,
        installs_attempted=False,
        runs_passed=False,
        io_passed=False,
    )
    assert plan is None
    skip_code, skip_reason = ar.explain_unassisted_reason(
        proposal,
        manifest,
        rev,
        installs_passed=False,
        installs_attempted=False,
    )
    assert skip_code == "unsupported_input_type"
    assert "multiple distinct samples" in skip_reason or "comparative" in skip_reason


def test_h1_multi_sample_tool_uses_bundled_example_when_repo_ships_all_samples():
    readme = """# duocaller

Illumina BAM repeat comparator.
`--bams`: A comma-separated list of BAM files; at least two samples are required.

## Install
```bash
pip install .
```

## Quickstart
```bash
duocaller --bams examples/s1.bam,examples/s2.bam -o calls.vcf
```
"""
    tree = [
        "README.md",
        "pyproject.toml",
        "examples/s1.bam",
        "examples/s2.bam",
    ]
    proposal, manifest, rev = _detect_fictional(
        "fictional-lab/duocaller",
        "b" * 40,
        readme,
        tree,
        {"pyproject.toml": '[project]\nname = "duocaller"\nversion = "0.1.0"\n'},
    )
    plan = ar.plan_assisted_run(
        proposal,
        manifest,
        rev,
        installs_passed=False,
        installs_attempted=False,
        runs_passed=False,
        io_passed=False,
    )
    assert plan is not None
    assert plan["execution_basis"] == "example"
    assert "/data/in/input.bam" not in plan["unwrapped_run_cmd"]
    assert "examples/s1.bam,examples/s2.bam" in plan["unwrapped_run_cmd"]


def test_h2_comparative_and_distinct_roles_never_collapse_or_strip_flag_values():
    # 1. Positional comparative subcommand: `novel compare case.bam control.bam -o calls.tsv`
    cmd_compare = "novel compare case.bam control.bam -o calls.tsv"
    assert fidelity.has_comparative_structure(cmd_compare) is True
    rewritten_cmp, _, adjs_cmp = ar._assisted_rewrite_command(
        cmd_compare,
        "illumina-bam-hg38",
        None,
        tree_paths={"README.md", "pyproject.toml"},
    )
    assert adjs_cmp == []
    assert rewritten_cmp == cmd_compare

    # 2. Flagged distinct roles: `novel --case case.bam --control control.bam -o calls.tsv`
    cmd_flags = "novel --case case.bam --control control.bam -o calls.tsv"
    assert fidelity.has_comparative_structure(cmd_flags) is True
    rewritten_flg, _, _ = ar._assisted_rewrite_command(
        cmd_flags,
        "illumina-bam-hg38",
        None,
        tree_paths={"README.md", "pyproject.toml"},
    )
    # `--control` must NEVER be left without its argument value
    tokens = rewritten_flg.split()
    ctrl_idx = tokens.index("--control")
    assert ctrl_idx + 1 < len(tokens)
    assert not tokens[ctrl_idx + 1].startswith("-")


def test_h2_exclusion_bed_never_replaced_with_target_regions_panel():
    cmd_eq = "novel reads=sample.bam blacklist=excluded.bed -o calls.tsv"
    assert fidelity.value_role("blacklist", "excluded.bed") is None
    assert fidelity.value_role("--exclude-regions", "mask.bed") is None

    rewritten, eff_regions, _ = ar._assisted_rewrite_command(
        cmd_eq,
        "illumina-bam-hg38",
        None,
        tree_paths={"README.md", "pyproject.toml"},
    )
    assert eff_regions is None
    assert "blacklist=excluded.bed" in rewritten
    assert "/data/regions" not in rewritten and "regions.bed" not in rewritten

    # Full planner refuses because `excluded.bed` is neither shipped nor a target regions slot
    readme = """# novel

Illumina BAM repeat caller.

```bash
pip install .
novel reads=sample.bam blacklist=excluded.bed -o calls.tsv
```
"""
    proposal, manifest, rev = _detect_fictional(
        "fictional-lab/novel",
        "c" * 40,
        readme,
        ["README.md", "pyproject.toml"],
        {"pyproject.toml": '[project]\nname = "novel"\nversion = "0.1.0"\n'},
    )
    plan = ar.plan_assisted_run(
        proposal,
        manifest,
        rev,
        installs_passed=False,
        installs_attempted=False,
        runs_passed=False,
        io_passed=False,
    )
    assert plan is None


# ── Conditions 2, 3 & 4 (H3, H4, H5): Stage 2 Traceability & Validation ──────


def test_h3_non_adopted_multi_panel_exploration_is_preserved_with_full_attempt_logs(tmp_path):
    """When Stage 1 passed runs+io with 0 loci and alternate panels also detect 0 loci,
    Stage 2 MUST NOT return None: every container attempt, exit code, command, and log
    file is preserved under `selection_mode = 'multi_panel_exploration'`."""
    work_dir = tmp_path / "work"
    reusable_checkout = work_dir / "ctx" / "xenostr"
    reusable_checkout.mkdir(parents=True)
    (reusable_checkout / "README.md").write_text("# xenostr\n")
    (reusable_checkout / "xenostr.py").write_text("print('ok')\n")

    manifest = {
        "schema": "strhub-verified/manifest/1",
        "tool": {"name": "xenostr", "version": "0.1.0"},
        "source": {"repo": "https://github.com/fictional-lab/xenostr", "ref": "d" * 40},
        "environment": {"os": ["ubuntu-22.04"], "source": "documented"},
        "inputs": {"type": "illumina-bam-hg38"},
        "run": {"cmd": "python3 xenostr.py --bam /data/in/input.bam --out calls.vcf"},
        "outputs": [{"id": "calls", "path": "calls.vcf", "format": "vcf"}],
        "report": {"slug": "trial-xenostr"},
    }
    mf_path = tmp_path / "manifest.yml"
    mf_path.write_text(yaml.safe_dump(manifest))
    proposal = {
        "repo": "https://github.com/fictional-lab/xenostr",
        "tree_paths": ["README.md", "xenostr.py"],
        "input_type": {"best": "illumina-bam-hg38", "platform": "illumina", "platform_basis": "explicit"},
    }
    rev = {"may_say_runs": True, "install_ready": True, "blocker": "ready", "input_type": "illumina-bam-hg38"}

    class ZeroLociExe:
        def run(self, argv, cwd=None, timeout=None, log=None, env=None):
            base = pathlib.Path(cwd) if cwd else tmp_path
            if argv[0] == "bash" and argv[1].endswith("run_container.sh"):
                log_rel = pathlib.Path(argv[4])
                log_p = log_rel if log_rel.is_absolute() else base / log_rel
                log_p.parent.mkdir(parents=True, exist_ok=True)
                log_p.write_text("$ python3 xenostr.py\ncompleted 0 loci\n")
                log_p.with_suffix(log_p.suffix + ".terminal").write_text("$ python3 xenostr.py\ncompleted 0 loci\n")
                return 0
            if len(argv) >= 2 and argv[1].endswith("check_io.py"):
                out_p = pathlib.Path(argv[argv.index("--json") + 1])
                if not out_p.is_absolute():
                    out_p = base / out_p
                out_p.parent.mkdir(parents=True, exist_ok=True)
                out_p.write_text(json.dumps({
                    "passed": True,
                    "outputs": [{"id": "calls", "format": "vcf", "passed": True, "resolved": "calls.vcf"}],
                }))
                return 0
            if len(argv) >= 2 and argv[1].endswith("check_content.py"):
                out_p = pathlib.Path(argv[argv.index("--json") + 1])
                if not out_p.is_absolute():
                    out_p = base / out_p
                out_p.parent.mkdir(parents=True, exist_ok=True)
                out_p.write_text(json.dumps({
                    "passed": False,
                    "outputs": [{"stats": {"distinct_str_loci": 0, "rows": 0}}],
                }))
                return 1
            return 0

    ctx = stages.Ctx(
        plan={
            "repo": "https://github.com/fictional-lab/xenostr",
            "ref": "d" * 40,
            "manifest": str(mf_path),
            "timeout": 120,
            "step_timeout": 5,
        },
        work=pathlib.Path("work"),
        root=tmp_path,
        exe=ZeroLociExe(),
        results=tmp_path / "results",
    )
    res = ar.execute_assisted_run(
        ctx,
        proposal,
        manifest,
        rev,
        available_passed=True,
        installs_passed=True,
        installs_attempted=True,
        runs_passed=True,
        io_passed=True,
        content_passed=False,
        forensic_zero_loci=True,
        track1_loci=0,
    )
    assert res is not None, "Non-adopted multi-panel exploration must never return None"
    assert res["attempted"] is True
    assert res["passed"] is False
    assert res["selection_mode"] == "multi_panel_exploration"
    assert res["exploration_retained_stage1"] is True
    assert res["source_integrity"]["checkout_unmodified"] is True
    assert res["source_integrity"]["tree_sha256_before"] == res["source_integrity"]["tree_sha256_after"]

    attempts = res["execution_trace"]["run"]["attempts"]
    assert len(attempts) >= 1
    for att in attempts:
        assert att["adopted"] is False
        assert att["exit_code"] == 0
        assert "xenostr.py" in att["command"]
        assert pathlib.Path(att["log_path"]).is_file()


def test_h4_report_validation_rejects_inconsistent_assisted_and_skipped_strict_records():
    import prepare
    from procedure_context import context

    _, cited_manifest, reviewed = context()
    unwrapped_cmd, unwrapped_cwd = prepare.unwrap_example(cited_manifest["run"]["cmd"])

    # 1. Assisted passed=True with gates False -> INVALID
    bad_assisted_report = {
        "instrument": "documented",
        "tool": cited_manifest["tool"],
        "source": {**cited_manifest["source"], "ref_resolved": cited_manifest["source"]["ref"]},
        "environment": cited_manifest["environment"],
        "verdict": {"code": "fails", "content_verified": False},
        "gates": {"available": True, "installs": True, "runs": False, "io": False, "content": False},
        "procedure_review": reviewed,
        "input_contract": cited_manifest.get("inputs", {}),
        "run": {"cmd": unwrapped_cmd, "effective_cmd": cited_manifest["run"]["cmd"], "cwd": unwrapped_cwd, "step_outcome": "failure"},
        "assisted_run": {
            "attempted": True,
            "passed": True,
            "content_verified": False,
            "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
        },
    }
    v1 = authorization.report_validation(bad_assisted_report)
    assert v1.valid is False
    assert "assisted" in v1.reason.lower()

    # 2. Strict report with positive gates and run.step_outcome == "skipped" -> INVALID
    skipped_strict_report = {
        "instrument": "documented",
        "tool": cited_manifest["tool"],
        "source": {**cited_manifest["source"], "ref_resolved": cited_manifest["source"]["ref"]},
        "environment": cited_manifest["environment"],
        "verdict": {"code": "runs", "basis": "documented", "content_verified": False},
        "gates": {"available": True, "installs": True, "runs": True, "io": True, "content": False},
        "procedure_review": reviewed,
        "input_contract": cited_manifest.get("inputs", {}),
        "run": {"cmd": unwrapped_cmd, "effective_cmd": cited_manifest["run"]["cmd"], "cwd": unwrapped_cwd, "step_outcome": "skipped"},
    }
    v2 = authorization.report_validation(skipped_strict_report)
    assert v2.valid is False
    assert "skipped" in v2.reason.lower()

    # 3. Assisted execution_trace.run.executed == False with gates.runs == True -> INVALID
    unexecuted_run_report = {
        **bad_assisted_report,
        "assisted_run": {
            "attempted": True,
            "passed": True,
            "content_verified": False,
            "gates": {"available": True, "installs": True, "runs": True, "io": True, "content": False},
            "execution_trace": {"run": {"planned": True, "executed": False, "passed": False}},
        },
    }
    v3 = authorization.report_validation(unexecuted_run_report)
    assert v3.valid is False
    assert "executed" in v3.reason.lower()


def test_h5_bundled_example_preserves_failed_format_io_and_serializes_execution_basis(tmp_path):
    """1) check_example file creation NEVER overwrites a failed check_io format check.
    2) When a bundled example genuinely passes, report.py preserves execution_basis='example'
       and generate_pdf.load_config attributes zero external STRhub dataset to it."""
    readme = """# bundletest

Custom signal repeat analyzer.

## Quickstart
```bash
python3 bundletest.py --signal examples/demo.fast5 --out calls.vcf
```
"""
    tree = ["README.md", "pyproject.toml", "bundletest.py", "examples/demo.fast5"]
    proposal, manifest, rev = _detect_fictional(
        "fictional-lab/bundletest",
        "e" * 40,
        readme,
        tree,
        {"pyproject.toml": '[project]\nname = "bundletest"\nversion = "0.1.0"\n'},
    )
    manifest["outputs"] = [{"path": "calls.vcf", "format": "vcf"}]
    manifest["report"] = {"slug": "trial-bundletest"}
    mf_path = tmp_path / "manifest.yml"
    mf_path.write_text(yaml.safe_dump(manifest))

    class InvalidVcfExampleExe:
        def run(self, argv, cwd=None, timeout=None, log=None, env=None):
            base = pathlib.Path(cwd) if cwd else tmp_path
            if argv[0] == "git" and "clone" in argv:
                dest = pathlib.Path(argv[-1])
                if not dest.is_absolute():
                    dest = base / dest
                dest.mkdir(parents=True, exist_ok=True)
                (dest / "bundletest.py").write_text("print('ok')\n")
                return 0
            if argv[0] == "bash" and (argv[1].endswith("record_terminal.sh") or argv[1].endswith("run_container.sh")):
                idx = 2 if argv[1].endswith("record_terminal.sh") else 4
                log_rel = pathlib.Path(argv[idx])
                log_p = log_rel if log_rel.is_absolute() else base / log_rel
                log_p.parent.mkdir(parents=True, exist_ok=True)
                log_p.write_text("ok\n")
                log_p.with_suffix(log_p.suffix + ".terminal").write_text("ok\n")
                return 0
            if len(argv) >= 2 and argv[1].endswith("check_example.py"):
                out_p = pathlib.Path(argv[argv.index("--json") + 1])
                if not out_p.is_absolute():
                    out_p = base / out_p
                out_p.parent.mkdir(parents=True, exist_ok=True)
                out_p.write_text(json.dumps({"passed": True, "files": [{"path": "calls.vcf", "bytes": 4}]}))
                return 0
            if len(argv) >= 2 and argv[1].endswith("check_io.py"):
                out_p = pathlib.Path(argv[argv.index("--json") + 1])
                if not out_p.is_absolute():
                    out_p = base / out_p
                out_p.parent.mkdir(parents=True, exist_ok=True)
                # Format validation ran on declared VCF output and FAILED (malformed file)
                out_p.write_text(json.dumps({
                    "passed": False,
                    "outputs": [{"id": "calls", "format": "vcf", "passed": False, "parse_error": "not VCF"}],
                }))
                return 1
            return 0

    ctx_fail = stages.Ctx(
        plan={
            "repo": "https://github.com/fictional-lab/bundletest",
            "ref": "e" * 40,
            "manifest": str(mf_path),
            "timeout": 120,
            "step_timeout": 5,
        },
        work=pathlib.Path("work_fail"),
        root=tmp_path,
        exe=InvalidVcfExampleExe(),
        results=tmp_path / "results_fail",
    )
    res_fail = ar.execute_assisted_run(
        ctx_fail,
        proposal,
        manifest,
        rev,
        available_passed=True,
        installs_passed=False,
        installs_attempted=False,
        runs_passed=False,
        io_passed=False,
    )
    assert res_fail is not None
    assert res_fail["execution_basis"] == "example"
    assert res_fail["gates"]["runs"] is True
    assert res_fail["gates"]["io"] is False
    assert res_fail["passed"] is False

    # Now verify passing bundled example preserves execution_basis through report.py into generate_pdf.py
    class ValidExampleExe(InvalidVcfExampleExe):
        def run(self, argv, cwd=None, timeout=None, log=None, env=None):
            base = pathlib.Path(cwd) if cwd else tmp_path
            if len(argv) >= 2 and argv[1].endswith("check_io.py"):
                out_p = pathlib.Path(argv[argv.index("--json") + 1])
                if not out_p.is_absolute():
                    out_p = base / out_p
                out_p.parent.mkdir(parents=True, exist_ok=True)
                out_p.write_text(json.dumps({
                    "passed": True,
                    "outputs": [{"id": "calls", "format": "vcf", "passed": True, "resolved": "calls.vcf"}],
                }))
                return 0
            return super().run(argv, cwd=cwd, timeout=timeout, log=log, env=env)

    mf_ok_path = tmp_path / "manifest_ok.yml"
    mf_ok_path.write_text(yaml.safe_dump(manifest))
    ctx_ok = stages.Ctx(
        plan={
            "repo": "https://github.com/fictional-lab/bundletest",
            "ref": "e" * 40,
            "manifest": str(mf_ok_path),
            "timeout": 120,
            "step_timeout": 5,
        },
        work=pathlib.Path("work_ok"),
        root=tmp_path,
        exe=ValidExampleExe(),
        results=tmp_path / "results_ok",
    )
    res_ok = ar.execute_assisted_run(
        ctx_ok,
        proposal,
        manifest,
        rev,
        available_passed=True,
        installs_passed=False,
        installs_attempted=False,
        runs_passed=False,
        io_passed=False,
    )
    assert res_ok is not None and res_ok["passed"] is True
    assert res_ok["execution_basis"] == "example"

    # Serialize via report.main() in isolated tmp_path (zero writes to ROOT/reports)
    import report as report_module

    run_env = tmp_path / "isolated_repo"
    run_env.mkdir()
    (run_env / "datasets").symlink_to(ROOT / "datasets")
    mf_iso = run_env / "manifest.yml"
    mf_iso.write_text(yaml.safe_dump(manifest))
    rec_path = run_env / "engine_record.json"
    rec_path.write_text(json.dumps({
        "build": {"outcome": "skipped"},
        "external": {"outcome": "skipped"},
        "own": {"outcome": "skipped"},
        "example": {"outcome": "skipped"},
        "assisted": res_ok,
    }))
    rev_path = run_env / "procedure_review.json"
    rev_path.write_text(json.dumps(rev))
    prop_path = run_env / "proposal.json"
    prop_path.write_text(json.dumps(proposal))

    old_root = report_module.ROOT
    old_argv = sys.argv[:]
    try:
        report_module.ROOT = run_env
        sys.argv = [
            "report.py",
            "--manifest", str(mf_iso),
            "--engine-record", str(rec_path),
            "--procedure-review", str(rev_path),
            "--recipe-proposal", str(prop_path),
            "--ref", "e" * 40,
            "--mode", "trial",
        ]
        assert report_module.main() == 0
    finally:
        report_module.ROOT = old_root
        sys.argv = old_argv

    rep_json = json.loads((run_env / "reports" / "trial-bundletest.json").read_text())
    assert rep_json["assisted_run"]["execution_basis"] == "example"
    needed_text = " ".join(rep_json.get("needed_beyond_repo") or [])
    assert "no sample from the repository was used" not in needed_text

    cfg = generate_pdf.load_config(
        str(mf_iso),
        datasets_path=str(ROOT / "datasets" / "index.json"),
        publishable=False,
    )
    assert cfg["input_type"] == ""
    assert cfg["dataset"] == {}
    body_txt = _flowables_plain_text(generate_pdf.build_body(cfg))
    assert "bundled example data" in body_txt
    assert "STRhub ran the verification using the public reference dataset listed below." not in body_txt


# ── Conditions 5 & 6 (H6, H7, H8): PDF Verdict, Provenance & Diagnostics ─────


@pytest.mark.parametrize("bad_verdict", ["undetermined", "fails", "out_of_scope"])
def test_h6_pdf_never_converts_negative_verdict_to_runs_as_documented(bad_verdict: str):
    cfg = {
        "verdict": {"code": bad_verdict, "reason": "Synthetic adversarial check."},
        "gates": {"available": True, "installs": True, "runs": True, "io": True, "content": False},
        "step1": {"code": "ours" if bad_verdict == "out_of_scope" else "cannot_tell"},
        "assisted_run": {"attempted": False, "passed": False},
        "diagnostics": {},
        "execution_finding_established": bad_verdict == "fails",
    }
    label, tone = generate_pdf.compute_unified_badge(cfg)
    assert "Runs as documented" not in label
    assert tone != "green"
    stages_out = generate_pdf.describe_stage_outcomes(cfg)
    assert "Runs end-to-end" not in stages_out[0]["status"]


def test_h7_pdf_binds_fallback_dataset_stage2_stats_and_install_only_honesty(tmp_path):
    # 1. Fallback dataset + Stage 2 stats never mix with Stage 1 manifest dataset or Stage 1 stats
    mf = {
        "tool": {"name": "mednovel", "version": "1.0.0"},
        "source": {"repo": "https://github.com/fictional-lab/mednovel", "ref": "f" * 40},
        "environment": {"os": ["ubuntu-22.04"]},
        "inputs": {"type": "illumina-bam-hg38"},
        "run": {"cmd": "mednovel --bam /data/in/input.bam --out out.vcf"},
        "outputs": [{"id": "calls", "path": "out.vcf", "format": "vcf"}],
        "report": {"slug": "trial-mednovel"},
    }
    rep = {
        "generated": "2026-12-12T18:00:00Z",
        "mode": "trial",
        "level": "installs",
        "verdict": {"code": "fails", "reason": "Stage 1 failed."},
        "gates": {"available": True, "installs": True, "runs": False, "io": False, "content": False},
        # Synthetic stale Stage 1 stats that MUST NOT leak into Stage 2 output table
        "content_detail": {"outputs": [{"resolved": "stale_s1.vcf", "stats": {"distinct_str_loci": 99, "rows": 99, "str_loci": ["CSF1PO"]}}]},
        "assisted_run": {
            "attempted": True,
            "passed": True,
            "level": "content",
            "dataset_used": "illumina-bam-hg38-med",
            "panel_fallback": {
                "from_dataset": "illumina-bam-hg38",
                "to_dataset": "illumina-bam-hg38-med",
                "loci_detected": 3,
            },
            "gates": {"available": True, "installs": True, "runs": True, "io": True, "content": True},
            "adjustments": [{"rule_id": "alternate_panel_fallback", "adjustment_applied": "Switched to medical STR slice."}],
            "io_detail": {"passed": True, "outputs": [{"format": "vcf", "passed": True, "resolved": "s2_med.vcf"}]},
            "content_detail": {"outputs": [{"resolved": "s2_med.vcf", "stats": {"distinct_str_loci": 3, "rows": 3, "str_loci": ["HTT", "FMR1", "DMPK"]}}]},
        },
    }
    mf_path = tmp_path / "manifest.yml"
    mf_path.write_text(yaml.safe_dump(mf))
    (tmp_path / "trial-mednovel.json").write_text(json.dumps(rep))

    cfg = generate_pdf.load_config(
        str(mf_path),
        datasets_path=str(ROOT / "datasets" / "index.json"),
        publishable=False,
    )
    assert cfg["use_stage2_provenance"] is True
    assert cfg["input_type"] == "illumina-bam-hg38-med"
    assert "medical" in (cfg["dataset"].get("name") or "").lower()
    assert cfg["effective_stats"]["distinct_str_loci"] == 3
    assert cfg["effective_stats"]["output_file"] == "s2_med.vcf"
    assert "CSF1PO" not in cfg["loci_list"]

    # 2. Install-only (installs=True, runs=False) MUST NOT say STRhub ran the verification on the dataset
    rep_install_only = {
        "generated": "2026-12-12T18:00:00Z",
        "mode": "trial",
        "level": "installs",
        "verdict": {"code": "undetermined", "reason": "No command."},
        "gates": {"available": True, "installs": True, "runs": False, "io": False, "content": False},
        "assisted_run": {"attempted": False, "evaluated": True, "passed": False, "gates": {"available": True, "installs": True, "runs": False}},
    }
    (tmp_path / "trial-mednovel.json").write_text(json.dumps(rep_install_only))
    cfg_inst = generate_pdf.load_config(
        str(mf_path),
        datasets_path=str(ROOT / "datasets" / "index.json"),
        publishable=False,
    )
    body_inst = _flowables_plain_text(generate_pdf.build_body(cfg_inst))
    assert "STRhub ran the verification using the public reference dataset listed below." not in body_inst
    assert "was not processed because execution stopped earlier" in body_inst


def test_h8_pdf_never_infers_cli_flag_validation_from_segmentation_fault():
    findings = generate_pdf._reviewer_log_findings(
        install_passed=True,
        vc={"install": ["make"], "run": "python3 novel.py --config settings.yaml"},
        adjustments=[{"rule_id": "custom_config_diagnostic_run", "adjustment_applied": "Diagnostic run"}],
        build_log="make: done\n",
        run_log="Segmentation fault\n",
    )
    assert findings == []
