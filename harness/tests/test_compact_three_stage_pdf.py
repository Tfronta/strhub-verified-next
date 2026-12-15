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


def test_undetermined_input_vs_declared_unsupported_modality_no_contradiction(tmp_path):
    """A repo that never declares what input files it takes (`best: None`,
    `unsupported: None`) must be classified as a documentation/CLI gap — never
    as STRhub's scope boundary ('Outside automated scope') — and must never
    emit a false `build_failed` blocker when no build ran."""
    import certificate_text as ct
    import detect_recipe as dr
    import propose_manifest as pm
    import verdict as vd

    # Case A: Fictional interactive statistical package without declared input format
    tree_a = {
        "tree": [
            {"path": "DESCRIPTION", "type": "blob", "size": 50},
            {"path": "R/fitSynthDeconv.R", "type": "blob", "size": 80},
            {"path": "README.md", "type": "blob", "size": 200},
            {"path": "doc/vignette.Rmd", "type": "blob", "size": 200},
        ],
        "truncated": False,
    }
    readme_a = (
        "# SynthMixPkg\n\nStatistical mixture deconvolution module.\n\n"
        "## Installation\n\ninstall_github('synth-lab/synthmixpkg')\n"
    )
    vignette_a = "```{r}\nobj = fitSynthDeconv(obj)\nwrite.csv(obj, 'out.csv')\n```\n"
    prop_a = dr.detect(
        "synth-lab/synthmixpkg",
        "1" * 40,
        tree_a,
        readme_a,
        "README.md",
        extras={"docs": [{"path": "doc/vignette.Rmd", "origin": "repo", "text": vignette_a}]},
    )
    assert prop_a["input_type"]["best"] is None
    assert prop_a["input_type"]["unsupported"] is None

    built_a = pm.build(prop_a, "synthmixpkg-trial")
    assert "no_reference_dataset" not in built_a["limitations"]
    assert "input_undetermined" in built_a["limitations"]

    rev_a = built_a["procedure"]
    assert rev_a["install_ready"] is False
    assert rev_a["blocker"] == "non_shell_api"
    s1_a = ct.step1_says({"verdict": {"code": "undetermined", "reason": rev_a["reason"], "readme_gaps": built_a["readme_gaps"]}, "procedure_review": rev_a})
    assert s1_a["code"] == "ours"

    v_a = vd.decide(
        {"available": True, "installs": False, "runs": False, "io": False, "content": False},
        recipe_proposal=prop_a,
        procedure=rev_a,
        manifest=built_a["manifest"],
    )
    assert all(b["code"] != "build_failed" for b in v_a["blockers"])
    assert all(b["code"] != "no_reference_dataset" for b in v_a["blockers"])

    code_a, _ = ar.explain_unassisted_reason(
        prop_a, built_a["manifest"], rev_a, installs_passed=False, installs_attempted=False
    )
    assert code_a == "non_cli_library"

    # Case A2: Fictional CLI with a standard Makefile installer + copyable install,
    # where input file format is completely undeclared (`best: None`, `unsupported: None`)
    tree_a2 = {
        "tree": [
            {"path": "Makefile", "type": "blob", "size": 50},
            {"path": "README.md", "type": "blob", "size": 200},
        ],
        "truncated": False,
    }
    readme_a2 = (
        "# MysteryTool\n\n## Installation\n\n```bash\nmake\n```\n\n"
        "## Usage\n\n```bash\n./mysterytool --compute --out summary.tsv\n```\n"
    )
    prop_a2 = dr.detect(
        "synth-lab/mysterytool",
        "2" * 40,
        tree_a2,
        readme_a2,
        "README.md",
        extras={"files": {"Makefile": "all:\n\tcc main.c -o mysterytool\n"}},
    )
    built_a2 = pm.build(prop_a2, "mysterytool-trial")
    assert "input_undetermined" in built_a2["limitations"]
    assert built_a2["procedure"]["blocker"] == "input_undetermined"
    code_a2, _ = ar.explain_unassisted_reason(
        prop_a2, built_a2["manifest"], built_a2["procedure"], installs_passed=False, installs_attempted=False
    )
    assert code_a2 == "input_undetermined"

    # Case A3: Pre-fix historical JSON shape (where `step1.code == "ours"` was saved
    # alongside `best: None` and `unsupported: None`) is also normalized in PDF
    m_hist = _write_fictional_case(
        tmp_path / "case_hist_undetermined",
        slug="synthmixpkg",
        tool_name="SynthMixPkg",
        repo="https://github.com/synth-lab/synthmixpkg",
        report_overrides={
            "level": "available",
            "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
            "input_contract": {},
            "verdict": {
                "code": "undetermined",
                "basis": "recipe",
                "reason": "Pre-execution stop.",
                "readme_gaps": [{"item": "input", "text": "Input format not stated."}],
            },
            "step1": {"code": "ours", "headline": "Old headline", "body": "Old body"},
            "procedure_review": {
                "blocker": "missing_input",
                "install_ready": False,
                "evidence": {"proposal": {"input_type": {"best": None, "unsupported": None}}},
            },
            "assisted_run": {
                "evaluated": True,
                "attempted": False,
                "passed": False,
                "skip_reason_code": "unsupported_input_type",
                "skip_reason": "Old skip reason",
            },
        },
    )
    m_hist_data = yaml.safe_load(m_hist.read_text())
    m_hist_data["inputs"] = {}
    m_hist.write_text(yaml.safe_dump(m_hist_data, sort_keys=False))
    cfg_hist = gp.load_config(str(m_hist), str(ROOT / "datasets" / "index.json"), publishable=False)
    assert cfg_hist["unified_badge"] == ("Could not start (missing steps)", "red")
    assert cfg_hist["constructive"]["tone"] == "constructive"
    assert any(it["id"] == "doc_input_undetermined" for it in cfg_hist["constructive"]["items"])
    assert gp._build_tool_scope_line(cfg_hist) == ""

    # Scope subtitle distinguishes long/short reads and forensic/medical STR slices from evidence
    scope_long_for = gp._build_tool_scope_line({
        "input_type": "ont-bam-hg38",
        "dataset": {"read_modality": "long"},
        "procedure_review": {
            "evidence": {
                "proposal": {
                    "input_type": {
                        "modality": "long",
                        "platform_basis": "modality",
                        "supported_platforms": [],
                    }
                }
            }
        },
    })
    assert "Long-read sequencing" in scope_long_for
    assert "Forensic Autosomal STR slice" in scope_long_for

    scope_short_med = gp._build_tool_scope_line({
        "input_type": "illumina-bam-hg38-med",
        "dataset": {"read_modality": "short"},
        "procedure_review": {
            "evidence": {
                "proposal": {
                    "input_type": {
                        "modality": "short",
                        "panel_match": {"panel": "medical"},
                        "supported_platforms": [{"platform": "illumina", "basis": "brand"}],
                    }
                }
            }
        },
    })
    assert "Short-read sequencing (Illumina)" in scope_short_med
    assert "Medical STR catalog" in scope_short_med

    # Web report link helper points explicitly to published permalink or private trial URL
    assert gp._web_report_info({"permalink": "https://strhub.app/verified/repeat-probe"})[0] == (
        "https://strhub.app/verified/repeat-probe"
    )
    assert gp._web_report_info({"permalink": "", "dispatch_id": "tr_abc123_demo"})[0] == (
        "https://strhub.app/verified/trial/tr_abc123_demo"
    )


def test_pdf_cli_wrapping_neutral_blocked_pill_no_spanish_guide_leak_and_coord_loci(tmp_path, monkeypatch):
    pytest.importorskip("reportlab")
    pypdf = pytest.importorskip("pypdf")
    monkeypatch.chdir(tmp_path)

    # 1. Pure CLI wrapping helper keeps flags paired with values, indents continuations,
    #    and breaks deep paths after `/` instead of slicing mid-filename.
    long_flag_cmd = (
        "$ repeat_caller.py -i /data/in/input.bam -t bam -d long_q20 "
        "-r /data/ref/hg38.fa -b /data/in/regions.bed -c 4 -o ./out_dir/SAMPLE01"
    )
    wrapped_cmd = gp._wrap_mono_text(long_flag_cmd, width=88)
    w_lines = wrapped_cmd.splitlines()
    assert len(w_lines) == 2
    assert not w_lines[0].endswith(" -b")
    assert w_lines[1].startswith("    -b /data/in/regions.bed")

    deep_path_line = (
        "    -i path/to/Synthetic_v1_demo_archive/SAMPLE01/"
        "sample01_long_reads_3flowcells.build37.example_regions.bam \\"
    )
    wrapped_path = gp._wrap_mono_text(deep_path_line, width=88).splitlines()
    assert len(wrapped_path) == 2
    assert wrapped_path[0].endswith("/")
    assert wrapped_path[1].startswith("    sample01_long_reads_3flowcells.build37.example_regions.bam \\")

    # 2. `Blocked` gate badge uses neutral grey pill background rather than institutional teal.
    blocked_pill = gp.pass_badge("blocked")
    assert blocked_pill.bg == gp.NEUTRAL_PILL_BG
    assert blocked_pill.bg != gp.TEAL

    # 3. End-to-end rendered PDF checks: no Spanish internal `docs/GUIA-PASO-1.md` path,
    #    installed-not-run Stage 1 refreshes old "Nothing was executed." copy, coordinate
    #    loci retain `:`, and redundant `(Limitation L...)` heading is cleaned.
    mpath = _write_fictional_case(
        tmp_path,
        slug="coord-probe",
        tool_name="CoordProbe",
        repo="https://github.com/synth-lab/coord-probe",
        run_cmd=(
            "coord_probe.py -i path/to/demo_bundle/SAMPLE01/sample01_demo_reads.build37.example_regions.bam "
            "-r path/to/demo_bundle/SAMPLE01/build37_chr1.fasta "
            "-b path/to/demo_bundle/SAMPLE01/demo_regions.bed -o ./probe_out/SAMPLE01"
        ),
        report_overrides={
            "level": "installs",
            "gates": {"available": True, "installs": True, "runs": False, "io": False, "content": False},
            "verdict": {
                "code": "undetermined",
                "title": "Could not be determined",
                "reason": "The documented command reads a file not present in the checkout.",
            },
            "step1": {
                "code": "cannot_tell",
                "headline": "As documented, a third party cannot tell how to run it.",
                "body": "Nothing was executed. That does not mean the tool does not work.",
                "missing": ["input"],
                "missing_text": ["The declared input"],
                "guide": "docs/GUIA-PASO-1.md",
            },
            "run": {"step_outcome": "skipped"},
            "content_detail": {},
            "io_detail": {},
            "author_known_issues": [
                {
                    "heading": "Limitation",
                    "line": 287,
                    "text": "CoordProbe quantifies simple motifs; mixed motifs are not supported.",
                }
            ],
            "assisted_run": {
                "evaluated": True,
                "attempted": True,
                "passed": True,
                "level": "content",
                "dataset_used": "ont-bam-hg38",
                "gates": {"available": True, "installs": True, "runs": True, "io": True, "content": True},
                "adjustments": [
                    {
                        "rule_id": "example_on_another_assembly",
                        "what_failed_strict": "Example names another reference assembly.",
                        "adjustment_applied": "Substituted staged GRCh38/hg38 sample, reference, and regions.",
                        "author_fix": "Add a GRCh38/hg38 example command to README.md.",
                    }
                ],
                "verified_commands": {
                    "install": ["pip install ."],
                    "mkdir_dirs": [],
                    "run": (
                        "coord_probe.py -i /data/in/input.bam -r /data/ref/hg38.fa "
                        "-b /data/in/regions.bed -c 4 -o ./probe_out/SAMPLE01"
                    ),
                },
                "io_detail": {
                    "outputs": [
                        {
                            "resolved": "probe_out/SAMPLE01.summary.tsv",
                            "format": "tsv",
                            "passed": True,
                            "records": 3,
                            "checks": {"exists": True, "non_empty": True, "parses_as_tsv": True},
                        }
                    ]
                },
                "content_detail": {
                    "outputs": [
                        {
                            "resolved": "probe_out/SAMPLE01.summary.tsv",
                            "checks": {"given_loci_recognised": True},
                            "stats": {
                                "rows": 3,
                                "distinct_str_loci": 3,
                                "str_loci": [
                                    "chr10:129294244-129294295",
                                    "chr21:19181973-19182099",
                                    "chr4:154587736-154587823",
                                ],
                            },
                        }
                    ]
                },
            },
        },
    )
    pdf_out = tmp_path / "coord-probe.pdf"
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "harness" / "generate_pdf.py"),
            "--manifest",
            str(mpath),
            "--datasets",
            str(ROOT / "datasets" / "index.json"),
            "--out",
            str(pdf_out),
            "--publishable",
            "false",
            "--dispatch-id",
            "tr_synth_coord01",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert proc.returncode == 0 and pdf_out.is_file()
    reader = pypdf.PdfReader(str(pdf_out))
    full_text = "\n".join(p.extract_text() or "" for p in reader.pages)

    assert "GUIA-PASO-1.md" not in full_text
    assert "Nothing was executed." not in full_text
    assert "Needed for unamended Stage 1 execution:" in full_text
    assert "declared input files reachable in a clean checkout" in full_text
    assert "$ pip install ." in full_text
    assert "chr10:129294244-129294295" in full_text
    assert "chr4:154587736-154587823" in full_text
    assert "Author-noted limitation (README, line 287):" in full_text
    assert "Limitation L287" not in full_text


def test_pdf_renders_outside_scope_for_cached_and_new_r_library_and_capillary_fsa(tmp_path: pathlib.Path) -> None:
    """Both cached pre-fix and new R library / capillary (.fsa/.hid) trials must
    render Outside automated scope (grey) in the PDF without stale missing-steps claims."""
    import pypdf

    # 1) Cached pre-fix R library JSON shape (DESCRIPTION: r + R assignment command)
    m_r = _write_fictional_case(
        tmp_path / "case_cached_r_lib",
        slug="synthscorepkg",
        tool_name="SynthScorePkg",
        repo="https://github.com/synth-lab/synthscorepkg",
        report_overrides={
            "level": "available",
            "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
            "input_contract": {},
            "verdict": {
                "code": "undetermined",
                "basis": "recipe",
                "reason": "No repository document shows an installation this profile can transcribe literally.",
                "readme_gaps": [{"item": "input", "text": "Input format not stated."}],
            },
            "step1": {
                "code": "cannot_tell",
                "headline": "As documented, a third party cannot tell how to run it.",
                "body": "Nothing was executed.",
                "missing": ["install"],
                "missing_text": ["Installation, copyable"],
            },
            "procedure_review": {
                "blocker": "install_not_copyable",
                "install_ready": False,
            },
            "assisted_run": {
                "evaluated": True,
                "attempted": False,
                "passed": False,
                "skip_reason_code": "no_standard_installer",
                "skip_reason": "Neither a copyable installation block nor a standard root build manifest was found.",
            },
            "evidence": [
                {"claim": "install_method", "path": "DESCRIPTION", "text": "r"},
                {"claim": "run_command", "path": "doc/vignette.Rmd", "text": "score_obj <- read_score ("},
            ],
        },
    )
    m_r_data = yaml.safe_load(m_r.read_text())
    m_r_data["inputs"] = {}
    m_r_data["run"] = {"cmd": "score_obj <- read_score ("}
    m_r.write_text(yaml.safe_dump(m_r_data, sort_keys=False))

    pdf_r = tmp_path / "cached_r_lib.pdf"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "harness" / "generate_pdf.py"),
            "--manifest",
            str(m_r),
            "--datasets",
            str(ROOT / "datasets" / "index.json"),
            "--out",
            str(pdf_r),
            "--publishable",
            "false",
            "--dispatch-id",
            "tr_synth_rlib01",
        ],
        check=True,
    )
    txt_r = "\n".join(p.extract_text() or "" for p in pypdf.PdfReader(str(pdf_r)).pages)
    assert "Outside automated scope" in txt_r
    assert "Could not start (missing steps)" not in txt_r
    assert "Needed for unamended Stage 1 execution" not in txt_r
    assert "$ score_obj <- read_score" not in txt_r
    assert "interactive analysis environment" in txt_r

    # 2) Cached pre-fix capillary (.fsa/.hid) JSON shape (example_data .fsa files)
    m_fsa = _write_fictional_case(
        tmp_path / "case_cached_fsa",
        slug="synthcapillary",
        tool_name="SynthCapillary",
        repo="https://github.com/synth-lab/synthcapillary",
        report_overrides={
            "level": "available",
            "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
            "input_contract": {},
            "verdict": {
                "code": "undetermined",
                "basis": "readme",
                "reason": "No command line invoking the tool was found.",
            },
            "step1": {
                "code": "cannot_tell",
                "headline": "As documented, a third party cannot tell how to run it.",
                "body": "Nothing was executed.",
                "missing": ["command"],
                "missing_text": ["One command"],
            },
            "assisted_run": {
                "evaluated": True,
                "attempted": False,
                "passed": False,
                "skip_reason_code": "no_run_command",
                "skip_reason": "No concrete command-line invocation was found.",
            },
            "evidence": [
                {"claim": "example_data", "path": "samples/positive_control.fsa", "text": "fsa"},
            ],
        },
    )
    m_fsa_data = yaml.safe_load(m_fsa.read_text())
    m_fsa_data["inputs"] = {}
    m_fsa.write_text(yaml.safe_dump(m_fsa_data, sort_keys=False))

    pdf_fsa = tmp_path / "cached_fsa.pdf"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "harness" / "generate_pdf.py"),
            "--manifest",
            str(m_fsa),
            "--datasets",
            str(ROOT / "datasets" / "index.json"),
            "--out",
            str(pdf_fsa),
            "--publishable",
            "false",
            "--dispatch-id",
            "tr_synth_fsa01",
        ],
        check=True,
    )
    txt_fsa = "\n".join(p.extract_text() or "" for p in pypdf.PdfReader(str(pdf_fsa)).pages)
    assert "Outside automated scope" in txt_fsa
    assert "Could not start (missing steps)" not in txt_fsa
    assert "Needed for unamended Stage 1 execution" not in txt_fsa
    assert "capillary electrophoresis" in txt_fsa.lower()
    assert "No comparative benchmarking" in txt_fsa
    assert "No truth-set comparison" in txt_fsa
    assert "No forensic casework suitability" in txt_fsa
    assert "No sequencing data were processed because execution did not complete" in txt_fsa

