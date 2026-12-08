"""Automated layout, typography, and natural page-flow guardrails for the
executive summary of `harness/generate_pdf.py`, read back with `pypdf`.

Representative verification outcomes:
  1. Full Level 1 pass on an ONT long-read dataset (output evidence, panel loci,
     the long-read limitation, and no container command or paths).
  2. Level 2 stopped while running, with an approved manual verification on the
     exact same SHA: the badge reports Level 3, the gates keep the automated result,
     and no output evidence is claimed.
  3. Level 2 stopped during installation without manual verification: the suggested
     change prints its shell command whole on a `$ ...` line.
  4. Level 1 pre-container documentation blocker: compact two pages, documentation
     suggestions, no dataset evidence.
  5. Undeclared sequencing platform, and a build broken by a third-party archive.
  6. Installed, then stopped before running a command with a value left to fill in.

Every scenario enforces:
  - Two or three pages, none of them a sparse orphan (< 150 characters).
  - Zero em-dashes (`—`), zero escaped dollar prompts, zero ampersands (`&`)
    outside `$ ...` shell command lines.
  - Automated Levels 1 and 2 (gate by gate) kept apart from the Level 3 record.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

import pytest
import yaml

pypdf = pytest.importorskip("pypdf")
pytest.importorskip("reportlab")

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "harness"))

import generate_pdf  # noqa: E402

DATASETS_INDEX = ROOT / "datasets" / "index.json"


def _strip_code_blocks(text: str) -> str:
    """Remove `$ ...` shell command lines (and their `\\` continuations) from extracted PDF text."""
    kept: list[str] = []
    in_cmd = False
    for raw_line in text.splitlines():
        s = raw_line.strip()
        if in_cmd:
            if not s.endswith("\\"):
                in_cmd = False
            continue
        if s.startswith("$ "):
            if s.endswith("\\"):
                in_cmd = True
            continue
        kept.append(raw_line)
    return "\n".join(kept)


def _render_and_extract(
    tmp_path: pathlib.Path,
    slug: str,
    manifest: dict,
    report: dict,
    *,
    manual_report: dict | None = None,
    terminals: dict[str, str] | None = None,
    dispatch_id: str = "tr_testpdf1_abc123",
) -> tuple[pathlib.Path, list[str], str]:
    work = tmp_path / slug
    reports_dir = work / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    manifest_path = work / "manifest.yml"
    manifest_path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")

    if terminals:
        for fname, content in terminals.items():
            (reports_dir / fname).write_text(content, encoding="utf-8")

    (reports_dir / f"{slug}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    manual_path = ""
    if manual_report is not None:
        mp = work / "manual.json"
        mp.write_text(json.dumps(manual_report, indent=2), encoding="utf-8")
        manual_path = str(mp)

    cfg = generate_pdf.load_config(
        str(manifest_path),
        str(DATASETS_INDEX),
        publishable=False,
        dispatch_id=dispatch_id,
        manual_report_path=manual_path,
    )
    out_pdf = work / f"{slug}.pdf"
    generate_pdf.render_executive_pdf(cfg, out_pdf)
    assert out_pdf.is_file() and out_pdf.read_bytes().startswith(b"%PDF-")

    reader = pypdf.PdfReader(str(out_pdf))
    pages = [(page.extract_text() or "") for page in reader.pages]
    full_text = "\n\n".join(pages)
    return out_pdf, pages, full_text


def _assert_common_pdf_invariants(pages: list[str], full_text: str) -> None:
    assert len(pages) >= 2, f"Expected at least 2 pages, got {len(pages)}"

    # No sparse or orphan trailing page (< 150 characters)
    for idx, page_txt in enumerate(pages, start=1):
        char_count = len(page_txt.strip())
        assert char_count >= 150, (
            f"Page {idx}/{len(pages)} has only {char_count} characters (< 150 minimum):\n{page_txt!r}"
        )

    # Global typography rules
    assert "—" not in full_text, "Em-dash ('—') is prohibited in PDF text"
    assert r"\$" not in full_text, r"Escaped dollar ('\$') is prohibited in PDF text"

    non_code = _strip_code_blocks(full_text)
    offending_amp = [ln for ln in non_code.splitlines() if "&" in ln]
    assert not offending_amp, (
        "Ampersand ('&') is prohibited outside `$ ...` command blocks:\n  "
        + "\n  ".join(offending_amp)
    )

    assert len(pages) <= 3, f"Expected at most 3 pages, got {len(pages)}"

    # Structural separation between the automated levels and the Level 3 record
    flat = re.sub(r"\s+", " ", full_text)
    assert "Verification progression on this commit" in flat
    assert "Gate by gate, on the authors' unmodified code:" in flat
    assert "3. STRhub manual verification (separate record, never changes the gates above)" in flat
    assert "3. STRhub manual review" not in full_text


def test_scenario_1_level1_pass_ont_long_read(tmp_path: pathlib.Path) -> None:
    sha = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
    slug = "ont-demo-caller"
    manifest = {
        "tool": {"name": "OntDemoCaller", "version": "v1.2.0"},
        "report": {"slug": slug},
        "source": {"repo": "https://github.com/example-org/OntDemoCaller", "ref": sha},
        "environment": {"os": ["ubuntu-22.04"], "source": "documented"},
        "inputs": {"type": "ont-bam-hg38", "regions": "bed4"},
        "run": {
            "cmd": r"\$ ./ont_caller --bam /data/in/input.bam --ref /data/ref/hg38.fa --regions /data/in/regions.bed --out calls.vcf",
        },
        "outputs": [{"path": "calls.vcf", "format": "vcf"}],
    }
    report = {
        "schema": "strhub-verified/1",
        "mode": "trial",
        "generated": "2026-12-03T20:00:00+00:00",
        "source": {"repo": "https://github.com/example-org/OntDemoCaller", "ref": sha, "ref_resolved": sha},
        "gates": {"available": True, "installs": True, "runs": True, "io": True, "content": True},
        "level": "content",
        "verdict": {
            "code": "runs",
            "title": "Runs as documented",
            "basis": "gates",
            "reason": "Installed and executed literally from repository documentation on the ONT reference sample.",
        },
        "run": {
            "cmd": r"\$ ./ont_caller --bam /data/in/input.bam --ref /data/ref/hg38.fa --regions /data/in/regions.bed --out calls.vcf",
            "step_outcome": "success",
        },
        "io_detail": {
            "passed": True,
            "outputs": [{
                "path": "calls.vcf",
                "resolved": "calls.vcf",
                "format": "vcf",
                "records": 20,
                "called_records": 20,
                "files": [{"resolved": "calls.vcf", "version": "4.2"}],
                "checks": {
                    "non_empty": True,
                    "parses_as_vcf": True,
                    "has_called_genotypes": True,
                    "confined": True,
                },
            }],
        },
        "content_detail": {
            "passed": True,
            "outputs": [{
                "resolved": "calls.vcf",
                "checks": {"genotypes_called": True, "given_loci_recognised": True},
                "stats": {
                    "rows": 20,
                    "called_genotypes": 20,
                    "distinct_str_loci": 20,
                    "regions_given": 20,
                    "regions_hit": 20,
                    "malformed_rows": 0,
                    "total_reads": 1840,
                    "max_sequence_depth": 112,
                    "depth_source": "FORMAT/DP",
                    "top_loci_by_depth": [["D18S51", 112], ["TH01", 98]],
                    "str_loci": ["CSF1PO", "D18S51", "FGA", "TH01", "TPOX", "vWA"],
                },
            }],
        },
        "provenance": {
            "derived": {
                "command_rewrites": [
                    {"original": "reads.bam", "replacement": "/data/in/input.bam", "basis": "declared dataset mount"},
                    {"original": "hg38.fa", "replacement": "/data/ref/hg38.fa", "basis": "registered reference genome mount"},
                    {"original": "loci.bed", "replacement": "/data/in/regions.bed", "basis": "registered regions file: bed4"},
                ],
            },
        },
        "needed_beyond_repo": [
            "Test data: no sample from the repository was used, so a public reference sample stood in.",
        ],
        "recommendations": [
            {"code": "reference_assembly", "text": "State the expected reference assembly in README.md."},
        ],
    }

    _, pages, full_text = _render_and_extract(tmp_path, slug, manifest, report)
    _assert_common_pdf_invariants(pages, full_text)

    flat_all = re.sub(r"\s+", " ", full_text)
    assert "Runs as documented" in pages[0]
    assert "Reached in Level 1" in pages[0]
    # The container command and its mounts stay in the web report.
    assert "./ont_caller" not in full_text and "/data/in/" not in full_text
    assert "Output evidence and verification data" in full_text
    assert "20/20 reference panel loci hit" in flat_all
    assert "CSF1PO" in full_text and "D18S51" in full_text
    assert "Long-read characteristics apply" in flat_all
    assert "Not needed · Already verified automatically" in flat_all


def test_scenario_2_level2_runtime_fail_with_same_sha_manual_pass(tmp_path: pathlib.Path) -> None:
    sha = "b618e9345ab40f348b504083ae8de2b39abb60fa"
    slug = "amplicon-runner"
    term_name = "amplicon-runner.terminal-assisted-external.txt"
    manifest = {
        "tool": {"name": "AmpliconRunner", "version": "b618e93"},
        "report": {"slug": slug},
        "source": {"repo": "https://github.com/example-org/AmpliconRunner", "ref": sha},
        "environment": {"os": ["ubuntu-22.04"], "source": "documented"},
        "inputs": {"type": "illumina-str-fastq"},
        "run": {"cmd": "amp_bin -c panel_cfg /data/in/sample.fastq > calls.txt"},
        "outputs": [{"path": "calls.txt", "format": "tsv"}],
    }
    report = {
        "schema": "strhub-verified/1",
        "mode": "trial",
        "generated": "2026-12-03T21:25:13+00:00",
        "source": {"repo": "https://github.com/example-org/AmpliconRunner", "ref": sha, "ref_resolved": sha},
        "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
        "level": "available",
        "verdict": {
            "code": "undetermined",
            "title": "Could not be determined",
            "basis": "procedure",
            "reason": "No repository document shows an installation this profile can transcribe literally.",
        },
        "assisted_run": {
            "schema": "strhub-assisted-remediation/1",
            "attempted": True,
            "evaluated": True,
            "passed": False,
            "level": "installs",
            "gates": {"available": True, "installs": True, "runs": False, "io": False, "content": False},
            "adjustments": [{
                "rule_id": "standard_manifest_in_root",
                "category": "environment",
                "what_failed_strict": "No literally copyable installation code block was admitted from README.md.",
                "adjustment_applied": "Installed standard Ubuntu 22.04 C/C++ build packages and ran make against the root Makefile.",
                "author_fix": "Add a copyable make installation block to README.md.",
            }],
            "verified_commands": {
                "install": ["make"],
                "run": "amp_bin -c panel_cfg /data/in/sample.fastq > calls.txt",
            },
            "terminals": {"assisted-external": term_name},
        },
        "recommendations": [
            {"code": "no_example_input", "text": "The repository ships no example input."},
        ],
    }
    manual_report = {
        "schema": "strhub-verified/1",
        "instrument": "curated",
        "generated": "2026-11-23T18:28:17+00:00",
        "tool": {"name": "AmpliconRunner", "version": "v3.0"},
        "source": {"repo": "https://github.com/example-org/AmpliconRunner", "ref": sha, "ref_resolved": sha},
        "level": "content",
        "verdict": {"code": "runs", "title": "Runs in manual verification"},
        "gates": {"available": True, "installs": True, "runs": True, "io": True, "content": True},
    }

    _, pages, full_text = _render_and_extract(
        tmp_path,
        slug,
        manifest,
        report,
        manual_report=manual_report,
        terminals={term_name: "$ amp_bin -c panel_cfg /data/in/sample.fastq > calls.txt\nFailed to open panel_cfg\n[exit 1]\n"},
    )
    _assert_common_pdf_invariants(pages, full_text)

    flat_p1 = re.sub(r"\s+", " ", pages[0])
    flat_all = re.sub(r"\s+", " ", full_text)
    assert "Runs with manual setup" in flat_p1
    assert "Reached in Level 3" in flat_p1
    # The manual record never rewrites the automated gates.
    assert "Runs It executes end-to-end without crashing Not attempted Failed" in flat_all
    assert "Works end-to-end · Step-by-step guide ready · https://strhub.app/verified/ampliconrunner?recipe=curated" in flat_all
    assert "Output file" not in full_text and "Records and coverage" not in full_text
    assert "not a software defect" not in flat_all
    assert "Verification progression on this commit" in pages[1]


def test_scenario_3_level2_install_fail_without_manual_review(tmp_path: pathlib.Path) -> None:
    sha = "c7d8e9f0123456789abcdef0123456789abcdef0"
    slug = "solver-conflict-tool"
    term_name = "solver-conflict-tool.terminal-assisted-build.txt"
    manifest = {
        "tool": {"name": "SolverConflictTool", "version": "v0.4.1"},
        "report": {"slug": slug},
        "source": {"repo": "https://github.com/example-org/SolverConflictTool", "ref": sha},
        "environment": {"os": ["ubuntu-22.04"], "source": "documented"},
        "inputs": {"type": "illumina-bam-hg38"},
        "run": {"cmd": "solver_tool --bam /data/in/input.bam --out out.vcf"},
        "outputs": [{"path": "out.vcf", "format": "vcf"}],
    }
    report = {
        "schema": "strhub-verified/1",
        "mode": "trial",
        "generated": "2026-12-03T21:40:00+00:00",
        "source": {"repo": "https://github.com/example-org/SolverConflictTool", "ref": sha, "ref_resolved": sha},
        "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
        "level": "available",
        "verdict": {
            "code": "fails",
            "title": "Fails during installation",
            "basis": "gates",
            "reason": "The documented Conda environment failed dependency resolution during build.",
        },
        "assisted_run": {
            "schema": "strhub-assisted-remediation/1",
            "attempted": True,
            "evaluated": True,
            "passed": False,
            "level": "available",
            "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
            "adjustments": [{
                "rule_id": "missing_apt_build_tool",
                "category": "environment",
                "what_failed_strict": "Build failed due to undeclared system packages (zlib1g-dev).",
                "adjustment_applied": "Installed standard Ubuntu 22.04 build packages: `cmake zlib1g-dev`.",
                "author_fix": "Add `sudo apt-get update && sudo apt-get install -y cmake zlib1g-dev` to README.md.",
            }],
            "verified_commands": {"install": ["conda env create -f environment.yml"]},
            "terminals": {"assisted-build": term_name},
        },
    }
    term_log = (
        "$ conda env create -f environment.yml\n"
        "LibMambaUnsatisfiableError: Encountered problems while solving:\n"
        "  - package pysam-0.15.0 requires python >=3.6,<3.7\n"
        "[exit 1]\n"
    )

    _, pages, full_text = _render_and_extract(
        tmp_path,
        slug,
        manifest,
        report,
        terminals={term_name: term_log},
    )
    _assert_common_pdf_invariants(pages, full_text)

    flat_all = re.sub(r"\s+", " ", full_text)
    assert "Stopped during setup" in re.sub(r"\s+", " ", pages[0])
    assert "Runs with manual setup" not in full_text
    assert "Not performed yet · Available on request" in flat_all
    assert "Output file" not in full_text
    assert "Documentation / invocation adjustments tried" in flat_all
    assert "Pin mutually compatible package versions" in flat_all
    # A chained shell command prints whole on its own line, never as prose.
    assert "Suggested repository change: Add the following command to README.md:" in flat_all
    assert "$ sudo apt-get update && sudo apt-get install -y cmake zlib1g-dev" in full_text
    assert "and and" not in flat_all


def test_scenario_4_level1_pre_container_doc_blocker(tmp_path: pathlib.Path) -> None:
    sha = "d9e8f7a6b5c4d3e2f10987654321fedcba987654"
    slug = "doc-blocked-tool"
    manifest = {
        "tool": {"name": "DocBlockedTool", "version": "d9e8f7a"},
        "report": {"slug": slug},
        "source": {"repo": "https://github.com/example-org/DocBlockedTool", "ref": sha},
        "environment": {"os": ["ubuntu-22.04"], "source": "generated"},
        "inputs": {},
        "run": {"cmd": "true # no command found in the README; nothing to run"},
        "outputs": [],
    }
    report = {
        "schema": "strhub-verified/1",
        "mode": "trial",
        "generated": "2026-12-03T21:55:00+00:00",
        "source": {"repo": "https://github.com/example-org/DocBlockedTool", "ref": sha, "ref_resolved": sha},
        "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
        "level": "available",
        "verdict": {
            "code": "undetermined",
            "title": "Could not be determined",
            "basis": "procedure",
            "reason": "No copyable installation procedure or runnable command block was found in README.md.",
            "blockers": [
                {"code": "no_install_procedure", "side": "commit"},
                {"code": "no_command", "side": "commit"},
            ],
        },
        "run": {"cmd": "true # no command found in the README; nothing to run", "step_outcome": "skipped"},
        "assisted_run": {
            "schema": "strhub-assisted-remediation/1",
            "attempted": False,
            "evaluated": True,
            "passed": False,
            "skip_reason_code": "no_command",
            "skip_reason": "Automated Level 2 could not launch because no runnable CLI invocation is documented.",
        },
    }

    _, pages, full_text = _render_and_extract(tmp_path, slug, manifest, report)
    _assert_common_pdf_invariants(pages, full_text)

    flat_all = re.sub(r"\s+", " ", full_text)
    flat_p0 = re.sub(r"\s+", " ", pages[0])
    assert len(pages) == 2, f"Expected compact 2-page report for pre-container blocker, got {len(pages)}"
    assert "Could not start (missing steps)" in flat_p0
    assert "No reference dataset assigned" in flat_p0
    assert "ubuntu-22.04 · STR" not in flat_p0
    assert "Could not start · Missing copyable steps in documentation" in flat_all
    assert "Output evidence and verification data" not in full_text
    assert "What this run needed beyond the repository" not in full_text
    assert "copyable installation code block in README.md" in flat_all
    assert "runnable command-line invocation in a code block in README.md" in flat_all


def test_scenario_5_undeclared_platform_modality_and_tarball_diagnostics_in_pdf(tmp_path: pathlib.Path) -> None:
    sha = "1234567890abcdef1234567890abcdef12345678"
    # 5a. Undeclared sequencing platform pre-container pause: explicit dataset label + neutral SKIPPED pill
    slug_plat = "undeclared-plat-tool"
    manifest_plat = {
        "tool": {"name": "UndeclaredPlatTool", "version": "1.0"},
        "report": {"slug": slug_plat},
        "source": {"repo": "https://github.com/example-org/UndeclaredPlatTool", "ref": sha},
        "environment": {"os": ["ubuntu-22.04"], "source": "documented"},
        "inputs": {},
        "run": {"cmd": "./caller --bam sample.bam --out calls.vcf"},
        "outputs": [{"path": "calls.vcf", "format": "vcf"}],
    }
    report_plat = {
        "schema": "strhub-verified/1",
        "mode": "trial",
        "generated": "2026-12-06T20:00:00+00:00",
        "source": {"repo": "https://github.com/example-org/UndeclaredPlatTool", "ref": sha, "ref_resolved": sha},
        "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
        "level": "available",
        "procedure_review": {"blocker": "input_platform_unproven"},
        "verdict": {
            "code": "undetermined",
            "title": "Could not be determined",
            "basis": "recipe",
            "reason": "Sequencing platform is undeclared in the documentation; no reference dataset was assigned automatically.",
        },
        "assisted_run": {
            "schema": "strhub-assisted-remediation/1",
            "attempted": False,
            "evaluated": True,
            "passed": False,
            "skip_reason_code": "platform_undeclared",
            "skip_reason": "Automated Run 2 was evaluated and paused because the sequencing platform is undeclared for the documented BAM input.",
        },
    }
    _, pages_plat, full_plat = _render_and_extract(tmp_path / "plat", slug_plat, manifest_plat, report_plat)
    _assert_common_pdf_invariants(pages_plat, full_plat)
    flat_plat_p0 = re.sub(r"\s+", " ", pages_plat[0])
    assert "No reference dataset assigned (platform undeclared)" in flat_plat_p0
    assert "Could not start (missing steps)" in flat_plat_p0
    assert "Output evidence and verification data" not in full_plat
    assert "Declare the expected sequencing platform" in re.sub(r"\s+", " ", full_plat)

    # 5b. Build failure on corrupted third-party tarball with Level 2 apt adjustment deduplicating diagnostics
    slug_tar = "tarball-fail-tool"
    term_name = f"{slug_tar}.terminal-assisted-build.txt"
    manifest_tar = {
        "tool": {"name": "TarballFailTool", "version": "5.0.0"},
        "report": {"slug": slug_tar},
        "source": {"repo": "https://github.com/example-org/TarballFailTool", "ref": sha},
        "environment": {"os": ["ubuntu-22.04"], "source": "documented"},
        "inputs": {"type": "illumina-bam-hg38"},
        "run": {"cmd": "TarballFailTool --reads /data/in/input.bam --out out.vcf"},
        "outputs": [{"path": "out.vcf", "format": "vcf"}],
    }
    report_tar = {
        "schema": "strhub-verified/1",
        "mode": "trial",
        "generated": "2026-12-06T20:10:00+00:00",
        "source": {"repo": "https://github.com/example-org/TarballFailTool", "ref": sha, "ref_resolved": sha},
        "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
        "level": "available",
        "verdict": {"code": "fails", "title": "Does not run as documented", "basis": "gates", "reason": "Build failed."},
        "install_detail": {
            "passed": False,
            "diagnostics": [
                {
                    "id": "cmake_package_missing",
                    "severity": "error",
                    "title": "CMake could not find a required system library: ZLIB",
                    "suggestion": "Observed: CMake reported missing 'ZLIB' development components.",
                },
                {
                    "id": "build_download_failed",
                    "severity": "error",
                    "title": "A download or archive extraction in the build failed: boost_1_73_0.tar.bz2",
                    "suggestion": "Observed: during compilation, extracting external dependency archive 'boost_1_73_0.tar.bz2' failed.",
                },
            ],
        },
        "assisted_run": {
            "schema": "strhub-assisted-remediation/1",
            "attempted": True,
            "evaluated": True,
            "passed": False,
            "level": "available",
            "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
            "adjustments": [{
                "rule_id": "missing_apt_build_tool",
                "category": "environment",
                "what_failed_strict": "Build failed due to undeclared system packages (zlib1g-dev).",
                "adjustment_applied": "Installed standard Ubuntu 22.04 build packages: `cmake zlib1g-dev`.",
                "author_fix": "Add `sudo apt-get update && sudo apt-get install -y cmake zlib1g-dev` to README.md.",
            }],
            "terminals": {"assisted-build": term_name},
        },
    }
    tar_log = (
        "$ cmake --build build -j2\n"
        "bzip2: (stdin) is not a bzip2 file.\n"
        "CMake Error at extract-boost.cmake:42: error: extract of '/opt/tool/build/boost_1_73_0.tar.bz2' failed\n"
        "[exit 2]\n"
    )
    _, pages_tar, full_tar = _render_and_extract(
        tmp_path / "tar", slug_tar, manifest_tar, report_tar, terminals={term_name: tar_log},
    )
    _assert_common_pdf_invariants(pages_tar, full_tar)
    flat_tar = re.sub(r"\s+", " ", full_tar)
    assert "Stopped during setup" in re.sub(r"\s+", " ", pages_tar[0])
    assert "Update retired or broken third-party archive download URLs" in flat_tar
    assert "$ sudo apt-get update && sudo apt-get install -y cmake zlib1g-dev" in full_tar
    # `cmake_package_missing` verbose paragraph is deduplicated because Level 2 already gave the apt-get command
    assert "CMake reported missing 'ZLIB' development components" not in flat_tar


def test_scenario_6_installed_then_stopped_before_running(tmp_path: pathlib.Path) -> None:
    """Installs PASS and the documented command was never run (a value left to
    fill in): Level 1, the gates, the dataset and the conclusion say it was
    installed and not run, never that it failed or that setup is missing."""
    sha = "abcdefabcdefabcdefabcdefabcdefabcdefabcd"
    slug = "installed-unrun-tool"
    manifest = {
        "tool": {"name": "PanelTally", "version": "2.1"},
        "report": {"slug": slug},
        "source": {"repo": "https://github.com/example-org/PanelTally", "ref": sha},
        "environment": {"os": ["ubuntu-22.04"], "source": "documented"},
        "inputs": {"type": "illumina-str-fastq"},
        "run": {"cmd": "paneltally -k markerSheet /data/in/sample.fastq > alleles.txt"},
        "outputs": [{"path": "alleles.txt", "format": "tsv"}],
    }
    report = {
        "schema": "strhub-verified/1",
        "mode": "trial",
        "generated": "2026-12-07T10:00:00+00:00",
        "source": {"repo": manifest["source"]["repo"], "ref": sha, "ref_resolved": sha},
        "gates": {"available": True, "installs": True, "runs": False, "io": False, "content": False},
        "level": "installs",
        "verdict": {
            "code": "undetermined",
            "title": "Could not be determined",
            "basis": "recipe",
            "reason": "STRhub could not complete a way to run this tool: the documented command reads a "
                      "file that neither the repository nor STRhub holds.",
            "failure_phase": "pre_execution",
            "blockers": [{"code": "documented_file_missing", "side": "commit"}],
        },
        "run": {"cmd": "paneltally -k markerSheet /data/in/sample.fastq > alleles.txt", "step_outcome": "skipped"},
        "procedure_review": {"may_say_runs": False, "install_ready": True, "blocker": "documented_file_missing"},
        "procedure_validation": {"schema": "strhub-procedure-validation/1", "valid": True},
        "assisted_run": {
            "schema": "strhub-assisted-remediation/1",
            "attempted": False,
            "evaluated": True,
            "passed": False,
            "skip_reason_code": "unresolved_placeholders",
            "skip_reason": "Automated Run 2 was evaluated, and the documented command still carries values to "
                           "fill in (`markerSheet`) that cannot be supplied without inventing them, so it was not run.",
        },
    }
    _, pages, full_text = _render_and_extract(tmp_path, slug, manifest, report)
    _assert_common_pdf_invariants(pages, full_text)
    flat_p0 = re.sub(r"\s+", " ", pages[0])
    flat_all = re.sub(r"\s+", " ", full_text)
    # The badge is the web's (unifiedReportBadge); the levels say what happened.
    assert "Could not start (missing steps)" in flat_p0
    assert "Stopped during setup" not in flat_all
    assert "Installed · Could not start execution (incomplete command)" in flat_all
    assert "Installs The environment builds from source Completed" in flat_all
    assert "Runs It executes end-to-end without crashing Not attempted" in flat_all
    assert "Runs It executes end-to-end without crashing Failed" not in flat_all
    assert "executed literally" not in flat_all
    assert "Output evidence and verification data" in full_text
    assert "(selected, not executed)" in flat_all
    assert "The software installed properly, but the documented command was not run" in flat_all
    assert "basic setup steps are missing" not in flat_all
    assert "No biological samples were processed" in flat_all
    # With nothing to list, the section promises no list.
    assert "Each item below" not in flat_all
