"""Unit tests for the compact 3-stage PDF generator using 100% fictional tools and flags."""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

import pytest
import yaml

import assisted_remediation as ar
import generate_pdf as gp

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _write_fictional_case(
    tmp_path: pathlib.Path,
    *,
    slug: str = "repeat-probe",
    tool_name: str = "RepeatProbe",
    repo: str = "https://github.com/synth-lab/repeat-probe",
    sha: str = "1234567890abcdef1234567890abcdef12345678",
    run_cmd: str = "repeat-probe --reads-in /data/in/input.bam --out-dir results/calls.tsv",
    report_overrides: dict | None = None,
    extra_files: dict[str, str] | None = None,
) -> pathlib.Path:
    reports_dir = tmp_path / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    manifest = {
        "tool": {"name": tool_name, "version": sha[:7]},
        "report": {"slug": slug},
        "source": {"repo": repo, "ref": sha},
        "environment": {"os": ["ubuntu-22.04"]},
        "inputs": {"type": "illumina-bam-hg38"},
        "run": {"cmd": run_cmd},
        "outputs": [{"path": "results/calls.tsv", "format": "tsv"}],
    }
    mpath = tmp_path / "manifest.yml"
    mpath.write_text(yaml.safe_dump(manifest, sort_keys=False))

    wrapped_cmd = ar.example_wrapper(run_cmd, ".")
    report = {
        "schema": "strhub-verified/report/1",
        "instrument": "documented",
        "mode": "trial",
        "generated": "2026-12-09T18:00:00Z",
        "tool": {"name": tool_name, "version": sha[:7]},
        "source": {"repo": repo, "ref": sha, "ref_resolved": sha},
        "environment": {"os": ["ubuntu-22.04"]},
        "level": "content",
        "gates": {"available": True, "installs": True, "runs": True, "io": True, "content": True},
        "verdict": {"code": "runs", "title": "Runs", "reason": "Installed and produced declared output."},
        "step1": {
            "code": "runs",
            "headline": "As documented, it runs.",
            "body": "Installed and executed from documented steps.",
            "missing": [],
            "missing_text": [],
        },
        "run": {"cmd": run_cmd, "effective_cmd": wrapped_cmd, "step_outcome": "success"},
        "content_detail": {
            "outputs": [
                {
                    "resolved": "results/calls.tsv",
                    "checks": {"given_loci_recognised": True, "genotypes_called": True},
                    "stats": {"rows": 12, "distinct_str_loci": 12, "str_loci": ["LOC1", "LOC2"]},
                }
            ]
        },
        "io_detail": {
            "outputs": [
                {
                    "resolved": "results/calls.tsv",
                    "format": "tsv",
                    "passed": True,
                    "records": 12,
                    "checks": {"exists": True, "non_empty": True, "parses_as_tsv": True},
                }
            ]
        },
    }
    if report_overrides:
        report.update(report_overrides)

    (reports_dir / f"{slug}.json").write_text(json.dumps(report))
    for fname, content in (extra_files or {}).items():
        (reports_dir / fname).write_text(content)
    return mpath


def _page_count(pdf_path: pathlib.Path) -> int:
    return len(re.findall(rb"/Type\s*/Page\b", pdf_path.read_bytes()))


def test_clean_stage1_pass_unwraps_capture_wrapper_and_renders_compact_pdf(tmp_path, monkeypatch):
    pytest.importorskip("reportlab")
    monkeypatch.chdir(tmp_path)
    mpath = _write_fictional_case(
        tmp_path,
        report_overrides={
            "recommendations": [
                {"code": "reference_assembly", "text": "State the expected reference genome assembly explicitly."}
            ]
        },
    )
    cfg = gp.load_config(str(mpath), str(ROOT / "datasets" / "index.json"), publishable=False, dispatch_id="tr_synth_01")

    assert cfg["unified_badge"] == ("Runs as documented", "green")
    assert "find . -xdev" not in " ".join(cfg["cmd_lines"])
    assert "repeat-probe" in " ".join(cfg["cmd_lines"])
    assert cfg["constructive"]["tone"] == "positive"
    assert len(cfg["constructive"]["items"]) == 1

    stages = gp.describe_stage_outcomes(cfg)
    assert stages[0]["status"] == "Runs end-to-end and produces valid output"
    assert "Not needed" in stages[1]["status"]
    assert "Not needed" in stages[2]["status"]

    pdf_out = tmp_path / "out.pdf"
    res = subprocess.run(
        [
            sys.executable,
            str(ROOT / "harness" / "generate_pdf.py"),
            "--manifest",
            str(mpath),
            "--datasets",
            str(ROOT / "datasets" / "index.json"),
            "--publishable",
            "false",
            "--dispatch-id",
            "tr_synth_01",
            "--out",
            str(pdf_out),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert res.returncode == 0
    assert pdf_out.is_file() and pdf_out.read_bytes().startswith(b"%PDF-")
    assert 2 <= _page_count(pdf_out) <= 3


def test_stage2_pass_surfaces_assisted_output_evidence_and_constructive_upgrades(tmp_path, monkeypatch):
    pytest.importorskip("reportlab")
    monkeypatch.chdir(tmp_path)
    mpath = _write_fictional_case(
        tmp_path,
        slug="tandem-caller",
        tool_name="TandemCaller",
        repo="https://github.com/acme-bio/tandem-caller",
        report_overrides={
            "level": "installs",
            "gates": {"available": True, "installs": True, "runs": False, "io": False, "content": False},
            "verdict": {"code": "undetermined", "title": "Could not be determined", "reason": "Missing sample path."},
            "step1": {"code": "cannot_tell", "headline": "Cannot tell.", "body": "Stopped prior to run.", "missing": ["input"], "missing_text": ["The declared input"]},
            "content_detail": {},
            "io_detail": {},
            "assisted_run": {
                "evaluated": True,
                "attempted": True,
                "passed": True,
                "level": "content",
                "gates": {"available": True, "installs": True, "runs": True, "io": True, "content": True},
                "adjustments": [
                    {
                        "rule_id": "missing_output_parent_dir",
                        "what_failed_strict": "Command writes into uncreated folder `nested_out`.",
                        "adjustment_applied": "Pre-created `nested_out` via `mkdir -p nested_out`.",
                        "author_fix": "Document `mkdir -p nested_out` before running `tandem-caller`.",
                    }
                ],
                "verified_commands": {
                    "extra_apt": [],
                    "install": ["pip install ."],
                    "mkdir_dirs": ["nested_out"],
                    "run": "tandem-caller --reads-in /data/in/input.bam --out nested_out/calls.tsv",
                },
                "io_detail": {
                    "outputs": [
                        {
                            "resolved": "nested_out/calls.tsv",
                            "format": "tsv",
                            "passed": True,
                            "records": 18,
                            "checks": {"exists": True, "non_empty": True, "parses_as_tsv": True},
                        }
                    ]
                },
                "content_detail": {
                    "outputs": [
                        {
                            "resolved": "nested_out/calls.tsv",
                            "checks": {"given_loci_recognised": True},
                            "stats": {"rows": 18, "distinct_str_loci": 18, "str_loci": ["LOC_A", "LOC_B"]},
                        }
                    ]
                },
            },
        },
    )
    cfg = gp.load_config(str(mpath), str(ROOT / "datasets" / "index.json"), publishable=False)

    assert cfg["unified_badge"] == ("Runs with standard adjustments", "amber")
    assert cfg["effective_stats"]["distinct_str_loci"] == 18
    assert cfg["effective_stats"]["output_file"] == "nested_out/calls.tsv"
    assert cfg["constructive"]["tone"] == "constructive"
    assert any("mkdir -p nested_out" in it["suggestion"] for it in cfg["constructive"]["items"])


def test_stage2_runtime_exit127_slash_executable_and_terminal_stripping(tmp_path, monkeypatch):
    pytest.importorskip("reportlab")
    monkeypatch.chdir(tmp_path)
    raw_terminal = (
        "$ timeout --kill-after=20 1200 docker run --network none toolimg:ci-assisted ../bin/repeat-probe --reads-in /data/in/input.bam\n"
        "/bin/bash: line 1: ../bin/repeat-probe: No such file or directory\n"
        "\n"
        "[exit 127]\n"
    )
    mpath = _write_fictional_case(
        tmp_path,
        report_overrides={
            "level": "available",
            "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
            "verdict": {"code": "undetermined", "title": "Could not be determined", "reason": "No copyable install block."},
            "content_detail": {},
            "io_detail": {},
            "logs": {"assisted-external": "repeat-probe.terminal-assisted-external.txt"},
            "assisted_run": {
                "evaluated": True,
                "attempted": True,
                "passed": False,
                "level": "installs",
                "gates": {"available": True, "installs": True, "runs": False, "io": False, "content": False},
                "adjustments": [
                    {
                        "rule_id": "standard_manifest_in_root",
                        "what_failed_strict": "No copyable installation block admitted.",
                        "adjustment_applied": "Built Conda environment from root `environment.yml`.",
                        "author_fix": "Add `conda env create -f environment.yml` to `README.md`.",
                    }
                ],
                "verified_commands": {
                    "install": ["conda env create -f environment.yml"],
                    "run": "../bin/repeat-probe --reads-in /data/in/input.bam",
                },
                "terminals": {"external": "repeat-probe.terminal-assisted-external.txt"},
            },
        },
        extra_files={"repeat-probe.terminal-assisted-external.txt": raw_terminal},
    )
    cfg = gp.load_config(str(mpath), str(ROOT / "datasets" / "index.json"), publishable=False)

    assert cfg["unified_badge"] == ("Stopped while running", "red")
    assert "docker run" not in cfg["active_terminal_excerpt"]
    assert "../bin/repeat-probe: No such file or directory" in cfg["active_terminal_excerpt"]
    assert "[exit 127]" in cfg["active_terminal_excerpt"]

    fb_ids = [it["id"] for it in cfg["constructive"]["items"]]
    assert "adj_standard_manifest_in_root" in fb_ids
    assert "rev_missing_invoked_executable" in fb_ids
    assert not cfg["constructive"]["honest_note"]


def test_pre_execution_placeholder_pause_and_scope_boundary_and_honest_fallback(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    # 1. Pre-execution unresolved placeholder with candidate Makefile in evidence
    m1 = _write_fictional_case(
        tmp_path / "case_ph",
        slug="placeholder-caller",
        tool_name="PlaceholderCaller",
        repo="https://github.com/synth-lab/placeholder-caller",
        run_cmd="placeholder-caller --panel-spec custom.template /data/in/input.fastq",
        report_overrides={
            "level": "available",
            "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
            "verdict": {"code": "undetermined", "title": "Could not be determined", "reason": "Missing install steps."},
            "step1": {"code": "cannot_tell", "headline": "Cannot tell.", "body": "Nothing ran.", "missing": ["install"], "missing_text": ["Installation, copyable"]},
            "evidence": [{"claim": "install_method", "path": "Makefile"}],
            "content_detail": {},
            "io_detail": {},
            "assisted_run": {
                "evaluated": True,
                "attempted": False,
                "passed": False,
                "level": "available",
                "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
                "skip_reason_code": "unresolved_placeholders",
                "skip_reason": "Evaluated command and paused on unresolved token (`custom.template`).",
            },
        },
    )
    cfg_ph = gp.load_config(str(m1), str(ROOT / "datasets" / "index.json"), publishable=False)
    assert cfg_ph["unified_badge"] == ("Could not start (missing steps)", "red")
    assert any("`custom.template`" in it["observed"] for it in cfg_ph["constructive"]["items"])
    assert gp._detect_evaluated_manifest(cfg_ph["evidence"]) == "Makefile"

    # 2. Unsupported input modality scope boundary -> zero defect, zero changes suggested
    m2 = _write_fictional_case(
        tmp_path / "case_scope",
        slug="signal-walker",
        tool_name="SignalWalker",
        repo="https://github.com/fictional-org/signal-walker",
        report_overrides={
            "level": "available",
            "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
            "verdict": {"code": "undetermined", "basis": "scope", "reason": "Raw signal dataset unavailable."},
            "step1": {"code": "ours", "headline": "Scope limit.", "body": "Not a finding about the software."},
            "content_detail": {},
            "io_detail": {},
            "assisted_run": {
                "evaluated": True,
                "attempted": False,
                "passed": False,
                "level": "available",
                "gates": {"available": True},
                "skip_reason_code": "unsupported_input_type",
                "skip_reason": "No public single-sample dataset registered for raw signal archives.",
            },
        },
    )
    cfg_sc = gp.load_config(str(m2), str(ROOT / "datasets" / "index.json"), publishable=False)
    assert cfg_sc["unified_badge"] == ("Outside automated scope", "grey")
    assert cfg_sc["constructive"]["tone"] == "scope"
    assert cfg_sc["constructive"]["items"] == []

    # 3. Opaque failure log -> emits honest boundary note instead of inventing a suggestion
    m3 = _write_fictional_case(
        tmp_path / "case_opaque",
        slug="opaque-caller",
        tool_name="OpaqueCaller",
        repo="https://github.com/synth-lab/opaque-caller",
        report_overrides={
            "level": "installs",
            "gates": {"available": True, "installs": True, "runs": False, "io": False, "content": False},
            "verdict": {"code": "fails", "title": "Fails", "reason": "Exited non-zero."},
            "content_detail": {},
            "io_detail": {},
            "logs": {"external": "opaque.log.txt"},
        },
        extra_files={"opaque.log.txt": "internal solver assertion 42 triggered\n[exit 3]\n"},
    )
    cfg_op = gp.load_config(str(m3), str(ROOT / "datasets" / "index.json"), publishable=False)
    assert cfg_op["unified_badge"] == ("Stopped while running", "red")
    assert cfg_op["constructive"]["items"] == []
    assert "without exposing a single dependency pin" in cfg_op["constructive"]["honest_note"]
