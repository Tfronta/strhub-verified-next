"""Unit and integration tests for Track 2 (`assisted_remediation.py`), canonical
report/index/PDF fields, and strict Track 1 non-mutation invariants."""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "harness"))

import assisted_remediation as ar  # noqa: E402
import authorization  # noqa: E402
import datasets as datasets_lib  # noqa: E402
import build_index  # noqa: E402
import certificate_text as ct  # noqa: E402
import detect_recipe as dr  # noqa: E402
import propose_manifest as pm  # noqa: E402
import publish_gate  # noqa: E402
from engine import runner, stages  # noqa: E402


def _eval_snapshot(name: str) -> tuple[dict, dict, dict]:
    snap = ROOT / "harness" / "testdata" / "benchmark" / name
    src = dr.load_snapshot(snap)
    slug = dr.repo_slug(src["tree_resp"]["repo"])
    ref = src["tree_resp"]["ref"]
    proposal = dr.detect(slug, ref, src["tree_resp"], src["readme"], src["readme_name"], extras=src)
    built = pm.build(proposal, f"trial-{name}", submitted_by="third_party", ref_label=src.get("tag", ""))
    proposal["limitations"] = built["limitations"]
    review = authorization.prepare_review(
        proposal,
        built["manifest"],
        built["limitations"],
        (built["manifest"].get("caveats") or {}).get("items") or [],
    )
    return proposal, built["manifest"], review


def test_straglr_positional_bam_triggers_rule5_and_stages_reference_genome():
    proposal, manifest, review = _eval_snapshot("straglr")
    # The README says "long-read alignments" and names no sequencing platform: the
    # stated modality runs on the dataset registry's long-read default, and the review
    # records that the registry, not the repository, chose it and what it may retry on.
    it = proposal["input_type"]
    assert it["modality"] == "long" and it["platform_basis"] == "modality"
    assert it["platform"] == "ont" and it["platform_how"] == "stated" and it["best"] == "ont-bam-hg38"
    assert review["install_ready"] is True
    assert review["may_say_runs"] is True
    rewrites = review["provenance"]["derived"]["command_rewrites"]
    assert any(r["original"] == "sample.mm2.bam" and r["replacement"] == "/data/in/input.bam" for r in rewrites)
    choice = review["provenance"]["harness_choices"]["platform"]
    assert choice["basis"] == "registry_modality_default" and choice["modality"] == "long"
    assert choice["dataset"] == "ont-bam-hg38" and choice["registered_alternates"] == ["pacbio-hifi-bam-hg38"]

    # Direct raw-command probe on `_assisted_rewrite_command` still records `positional_reads_arg`
    raw_rw, _, raw_adjs = ar._assisted_rewrite_command(
        "straglr.py sample.mm2.bam hg38.fa batch0001",
        input_type="ont-bam-hg38",
        regions=None,
        tree_paths=proposal["tree_paths"],
        repo_url=proposal["repo"],
    )
    assert "/data/in/input.bam" in raw_rw
    assert any(a["rule_id"] == "positional_reads_arg" for a in raw_adjs)

    # prepare.py's helper detects that the rewritten command needs hg38.fa
    ref = ar.needs_reference_genome(proposal, manifest)
    assert ref is not None and ref.get("filename") == "hg38.fa"

    # When Track 1 fails at runtime (`straglr.py` off `$PATH`), Track 2 installs root `setup.py`
    # (`python -m pip install --no-deps .`) so `straglr.py` is placed on the Conda env's `$PATH`,
    # on the same registry default: no user platform selection is needed.
    plan = ar.plan_assisted_run(
        proposal,
        manifest,
        review,
        installs_passed=True,
        installs_attempted=True,
        runs_passed=False,
        io_passed=False,
    )
    assert plan is not None
    assert plan["input_type"] == "ont-bam-hg38"
    assert not any(a["rule_id"] == "explicit_platform_override" for a in plan["adjustments"])
    assert plan["needs_rebuild"] is True
    assert "python -m pip install --no-deps ." in plan["install_commands"]
    assert plan["needs_reference"] is True
    assert "/data/in/input.bam" in plan["unwrapped_run_cmd"]
    assert "/data/ref/hg38.fa" in plan["unwrapped_run_cmd"]
    rule_ids = [a["rule_id"] for a in plan["adjustments"]]
    assert "standard_manifest_in_root" in rule_ids


def test_longtr_build_failure_triggers_missing_apt_and_submodules():
    proposal, manifest, review = _eval_snapshot("longtr")
    assert review["install_ready"] is True
    # Even when Track 1 stopped on the very first command (`autoreconf: not found`) before
    # `./configure`, `cmake`, or `git clone git@github.com:` ran, Track 2 supplies the
    # complete native C/C++ build toolchain AND the HTTPS rewrite for `ssh_urls_in`!
    build_log = "/bin/sh: 1: autoreconf: not found\n"
    plan = ar.plan_assisted_run(
        proposal,
        manifest,
        review,
        installs_passed=False,
        installs_attempted=True,
        runs_passed=False,
        io_passed=False,
        build_log_text=build_log,
    )
    assert plan is not None
    assert plan["needs_rebuild"] is True
    assert {
        "cmake", "autoconf", "automake", "libtool", "pkg-config",
        "zlib1g-dev", "libbz2-dev", "liblzma-dev", "libcurl4-openssl-dev",
        "libssl-dev", "libgtest-dev",
    } <= set(plan["extra_apt"])
    assert plan["git_https_rewrite"] is True
    assert "url.https://github.com/.insteadOf" in plan["dockerfile"]
    assert {"missing_apt_build_tool", "ssh_git_url_in_build"} <= {a["rule_id"] for a in plan["adjustments"]}

    # 2. When a repository tree also carries `.gitmodules` and README omitted `--recursive`,
    #    Rule 2 (`uninitialized_submodules`) triggers automatically alongside Rule 1.
    proposal_with_sub = {**proposal, "tree_paths": [*(proposal.get("tree_paths") or []), ".gitmodules"]}
    plan_sub = ar.plan_assisted_run(
        proposal_with_sub,
        manifest,
        review,
        installs_passed=False,
        installs_attempted=True,
        runs_passed=False,
        io_passed=False,
        build_log_text=build_log,
    )
    assert plan_sub is not None
    assert plan_sub["init_submodules"] is True
    assert {"missing_apt_build_tool", "uninitialized_submodules"} <= {a["rule_id"] for a in plan_sub["adjustments"]}


def test_expansionhunter_cmake_and_dev_headers_remediated_generically():
    proposal, manifest, review = _eval_snapshot("expansionhunter")
    build_log = (
        "bash: line 2: cmake: command not found\n"
        "CMake Error: Could NOT find ZLIB (missing: ZLIB_LIBRARY ZLIB_INCLUDE_DIR)\n"
        "CMake Error: Could NOT find BZip2 (missing: BZIP2_LIBRARIES)\n"
        "fatal error: curl/curl.h: No such file or directory\n"
    )
    plan = ar.plan_assisted_run(
        proposal,
        manifest,
        review,
        installs_passed=False,
        installs_attempted=True,
        runs_passed=False,
        io_passed=False,
        build_log_text=build_log,
    )
    assert plan is not None
    assert {"cmake", "zlib1g-dev", "libbz2-dev", "libcurl4-openssl-dev"} <= set(plan["extra_apt"])
    assert "apt-get install -y --no-install-recommends" in plan["dockerfile"]


def test_python_floor_upgrade_and_refusal_on_unresolved_placeholders():
    # 1. Pure helper upgrades python=3.8 -> python=3.10 when PyPI metadata requires >=3.9
    cmds = ["conda create -n demo python=3.8 -y", "conda activate demo", "pip install ."]
    log = "ERROR: Package 'pyminimap2' requires a different Python: 3.8.20 not in '>=3.9'\nRequires-Python >=3.9\n"
    upgraded, adj = ar._detect_python_floor_upgrade(cmds, log)
    assert adj is not None and adj["rule_id"] == "python_floor_conflict"
    assert upgraded[0] == "conda create -n demo python=3.10 -y"

    # 2. Real NanoRepeat snapshot still has unbound `path/to/...` placeholders in its synopsis,
    #    so plan_assisted_run refuses to guess/force an invented command!
    proposal, manifest, review = _eval_snapshot("nanorepeat")
    assert ar.plan_assisted_run(
        proposal,
        manifest,
        review,
        installs_passed=False,
        installs_attempted=True,
        runs_passed=False,
        io_passed=False,
        build_log_text=log,
    ) is None


def test_fdstools_root_packaging_manifest_and_strspy_manual_routing():
    # FDSTools has setup.py in root when README has no literal install block
    proposal_fds, manifest_fds, review_fds = _eval_snapshot("fdstools")
    if not review_fds["install_ready"]:
        plan_fds = ar.plan_assisted_run(
            proposal_fds,
            manifest_fds,
            review_fds,
            installs_passed=False,
            installs_attempted=False,
            runs_passed=False,
            io_passed=False,
        )
        # If its command also binds to a dataset, standard_manifest_in_root triggers;
        # otherwise it cleanly abstains without forcing.
        if plan_fds is not None:
            assert any(a["rule_id"] == "standard_manifest_in_root" for a in plan_fds["adjustments"])

    # STRspy has Conda in `setup/STRspy_2.0_env.yml` and a config-driven command ->
    # Track 2 builds the Conda env and runs the documented command read-only (`input_bound=False`)
    # to capture the real missing-path / directory error in the terminal, while NEVER marking `passed=True`!
    proposal_spy, manifest_spy, review_spy = _eval_snapshot("strspy")
    plan_spy = ar.plan_assisted_run(
        proposal_spy,
        manifest_spy,
        review_spy,
        installs_passed=False,
        installs_attempted=False,
        runs_passed=False,
        io_passed=False,
    )
    assert plan_spy is not None
    assert plan_spy["uses_conda"] is True
    assert "setup/STRspy_2.0_env.yml" in plan_spy["install_commands"][0]
    assert plan_spy["input_bound"] is False
    rec_spy = ar._assemble_record(
        plan_spy, installs_ok=True, runs_ok=True, io_doc={"passed": True}, ct_doc={"passed": True},
        log_build="b.log", log_ext="e.log", out_ext="out",
    )
    assert rec_spy["gates"]["installs"] is True
    assert rec_spy["gates"]["runs"] is False
    assert rec_spy["passed"] is False


def test_end_to_end_assisted_report_preserves_authorization_and_renders_pdf(tmp_path, monkeypatch):
    """When Track 1 `fails` (like straglr) and Track 2 passes `runs + io + content`:
      - Root `gates` and `verdict` remain Track 1's (`fails`), so `authorization.report_validation`
        and `publish_gate.decide` pass 100% unchanged!
      - `headline(report)` and `index.json` emit `'Runs with adjustments'` (`yellow` / `assisted_runs: True`).
      - `report.py` and `generate_pdf.py` embed the full `assisted_run` adjustments, commands, and output preview.
    """
    proposal, manifest, review = _eval_snapshot("straglr")
    manifest["report"] = {"slug": "trial-straglr-e2e"}

    work = tmp_path / "work"
    prop_dir = work / "proposal"
    prop_dir.mkdir(parents=True)
    mf_path = prop_dir / "manifest.yml"
    df_path = prop_dir / "Dockerfile"
    mf_path.write_text(yaml.safe_dump(manifest, sort_keys=False))
    df_path.write_text("# carrier\n")

    prop_json = tmp_path / "recipe_proposal.json"
    prop_json.write_text(json.dumps(proposal, indent=2))

    # Run prepare.py: universal input binding makes external_ready=1 AND reference_ready=1.
    # The README states long reads and names no platform: Track 1 runs on the dataset
    # registry's long-read default, with no user selection.
    prep = subprocess.run(
        [sys.executable, str(ROOT / "harness" / "prepare.py"), "trial-straglr-e2e",
         "--work", str(work), "--proposal", str(prop_json), "--plan-out", str(work / "plan.json")],
        cwd=str(ROOT), capture_output=True, text=True, check=True,
    )
    kv = dict(ln.split("=", 1) for ln in prep.stdout.splitlines() if "=" in ln)
    assert kv["procedure_ready"] == "1"
    assert kv["external_ready"] == "1"
    assert kv["reference_ready"] == "1"
    assert kv["ref_genome_filename"] == "hg38.fa"

    # Stage dummy hg38.fa in work/ref so execute_assisted_run sees it
    ref_dir = work / "ref"
    ref_dir.mkdir(parents=True, exist_ok=True)
    (ref_dir / "hg38.fa").write_text(">chr1\nACGT\n")

    # Symlink datasets and harness into tmp_path so runner.run executes hermetically
    (tmp_path / "datasets").symlink_to(ROOT / "datasets")
    (tmp_path / "harness").symlink_to(ROOT / "harness")

    class AssistedFake:
        def __init__(self):
            self.calls = []

        def run(self, argv, *, log=None, timeout=None, cwd=None, env=None):
            self.calls.append(list(argv))
            if argv[0] == "git" and "clone" in argv:
                dst = pathlib.Path(cwd) / argv[-1]
                dst.mkdir(parents=True, exist_ok=True)
            elif argv[0] == "bash" and argv[1].endswith("run_container.sh"):
                joined = " ".join(argv)
                assert ":/app:ro" in joined
                assert "/data/in/input.bam" in argv[-1]
                log_p = pathlib.Path(cwd) / argv[4]
                log_p.parent.mkdir(parents=True, exist_ok=True)
                if "/assisted/" not in joined and not argv[2].endswith("_assisted"):
                    # Track 1 literal Conda image: `straglr.py` is not on `$PATH` without `pip install .`
                    log_p.write_text("bash: straglr.py: command not found\n")
                    return 127
                # Assisted container run!
                log_p.write_text("straglr assisted run completed\n")
                out_dir = work / "assisted" / "out_external"
                out_dir.mkdir(parents=True, exist_ok=True)
                (out_dir / "output_prefix.tsv").write_text(
                    "#chrom\tstart\tend\tlocus\trepeat_unit\tcopy_number\n"
                    "chr4\t3074876\t3074933\tHTT\tCAG\t19.0\n"
                )
            elif len(argv) >= 2 and argv[1].endswith("check_io.py") and "/assisted/" in " ".join(argv):
                j_out = pathlib.Path(argv[argv.index("--json") + 1])
                j_out.parent.mkdir(parents=True, exist_ok=True)
                j_out.write_text(json.dumps({
                    "passed": True,
                    "outputs": [{"path": "*.tsv", "format": "tsv", "resolved": "output_prefix.tsv",
                                 "checks": {"exists": True, "non_empty": True, "confined": True}}],
                }))
            elif len(argv) >= 2 and argv[1].endswith("check_content.py") and "/assisted/" in " ".join(argv):
                j_out = pathlib.Path(argv[argv.index("--json") + 1])
                j_out.parent.mkdir(parents=True, exist_ok=True)
                j_out.write_text(json.dumps({
                    "passed": True,
                    "outputs": [{"resolved": "output_prefix.tsv", "stats": {
                        "rows": 1, "malformed_rows": 0, "distinct_str_loci": 1,
                        "str_loci": ["HTT"], "total_reads": 25, "max_sequence_depth": 25,
                        "top_loci_by_depth": [["HTT", 25]],
                    }}],
                }))
            if log:
                pathlib.Path(log).parent.mkdir(parents=True, exist_ok=True)
                with open(log, "a") as fh:
                    fh.write(f"$ {' '.join(argv)}\n")
            return 0

        def output(self, argv, cwd=None):
            self.calls.append(list(argv))
            if argv[0] == "git" and "rev-parse" in argv:
                return 0, manifest["source"]["ref"] + "\n"
            return 0, ""

    plan_doc = json.loads((work / "plan.json").read_text())
    # Make manifest & proposal paths relative to tmp_path for runner
    plan_doc["manifest"] = str(mf_path)
    plan_doc["proposal"] = str(prop_json)

    fake = AssistedFake()
    # Skip fidelity.py subprocess check on dummy empty git clone by returning 0 in Fake (already returns 0!)
    rec = runner.run(plan_doc, pathlib.Path("work"), tmp_path, exe=fake, results=tmp_path / "results")
    assert "assisted" in rec
    assert rec["assisted"]["attempted"] is True
    assert rec["assisted"]["passed"] is True
    assert rec["assisted"]["level"] == "content"
    # Track 1 built literal image, Track 2 built assisted image adding `pip install --no-deps .`
    docker_builds = [c for c in fake.calls if c[0] == "bash" and c[1].endswith("record_terminal.sh")]
    assert len(docker_builds) == 2

    rec_path = tmp_path / "run_record.json"
    rec_path.write_text(json.dumps(rec, indent=2))

    # Run report.py
    rep_cmd = [
        sys.executable, str(ROOT / "harness" / "report.py"),
        "--manifest", str(mf_path),
        "--engine-record", str(rec_path),
        "--procedure-review", str(work / "procedure_review.json"),
        "--matrix", str(tmp_path / "results" / "matrix.json"),
        "--example", str(tmp_path / "results" / "example.json"),
        "--log-build", str(work / "log_build.txt"),
        "--recipe-proposal", str(prop_json),
        "--ref", manifest["source"]["ref"],
        "--mode", "trial",
    ]
    subprocess.run(rep_cmd, cwd=str(ROOT), check=True, capture_output=True, text=True)

    reports_dir = ROOT / "reports"
    try:
        written = json.loads((reports_dir / "trial-straglr-e2e.json").read_text())
        badge = json.loads((reports_dir / "trial-straglr-e2e.badge.json").read_text())
        md = (reports_dir / "trial-straglr-e2e.summary.md").read_text()
        html = (reports_dir / "trial-straglr-e2e.html").read_text()

        # 1. Track 1 verdict (`fails` at literal runtime) & cryptographic procedure validation remain 100% intact
        assert written["verdict"]["code"] == "fails"
        val = authorization.report_validation(written)
        assert val.valid, val.reason
        pub_ok, pub_why = publish_gate.decide(
            written, slug="trial-straglr-e2e", publish_requested=True, index={"tools": []},
        )
        assert pub_ok is True, pub_why

        # 2. Headline, badge, summary, HTML, and index all carry "Runs with adjustments"
        assert ct.headline(written) == ("Runs with adjustments", "yellow")
        assert badge["message"] == "Runs with adjustments" and badge["color"] == "yellow"
        assert written["assisted_run"]["passed"] is True
        assert written["assisted_run"]["output_preview"]["file"] == "output_prefix.tsv"
        assert "HTT" in "\n".join(written["assisted_run"]["output_preview"]["lines"])
        assert "Automated run with suggested documentation adjustments" in md
        assert "Automated run with suggested documentation adjustments" in html
        assert "/app:ro" not in md and "/app:ro" not in html
        needed_joined = " ".join(written.get("needed_beyond_repo") or [])
        assert "no sample from the repository was used, so a public reference sample stood in" in needed_joined
        assert "Base environment and assisted adjustments:" in needed_joined
        assert "A reference genome (" in needed_joined and "/data/ref/hg38.fa" not in needed_joined

        # 3. build_index surfaces assisted_runs & assisted_level
        site_tmp = tmp_path / "site"
        site_tmp.mkdir()
        (site_tmp / "trial-straglr-e2e.json").write_text(json.dumps(written))
        cat = build_index.build_catalogue(site_tmp)
        entry = cat["tools"][0]
        assert entry["label"] == "Runs with adjustments"
        assert entry["assisted_runs"] is True
        assert entry["assisted_level"] == "content"

        # 4. PDF renders cleanly with ReportLab when installed and carries Run 2 stats + Technical Annex
        pytest.importorskip("reportlab")
        import generate_pdf
        pdf_cfg = generate_pdf.load_config(
            str(mf_path), str(ROOT / "datasets" / "index.json"), publishable=False, dispatch_id="tr_mwxpxk5x_qesyod",
        )
        assert pdf_cfg["trial_url"] == "https://strhub.app/verified/trial/tr_mwxpxk5x_qesyod"
        assert pdf_cfg["web_url"] == "https://strhub.app/verified/trial/tr_mwxpxk5x_qesyod"
        # Error-aware terminal extractor preserves early error lines when followed by long trailing output
        long_err_log = "\n".join(
            [f"info line {i}" for i in range(10)]
            + ["Traceback (most recent call last):", "  File 'run.py', line 4", "ValueError: invalid BED column"]
            + [f"cleanup line {i}" for i in range(60)]
            + ["[exit 1]"]
        )
        extracted = generate_pdf._clean_terminal_lines(long_err_log, limit=34)
        assert any("Traceback" in ln or "ValueError" in ln for ln in extracted)
        assert any("[exit 1]" in ln for ln in extracted)
        assert pdf_cfg["effective_stats"].get("distinct_str_loci", 0) >= 1
        assert pdf_cfg["loci_with_depth"], "Expected loci_with_depth populated from assisted_run"
        exec_els = generate_pdf.build_executive_summary_pdf(pdf_cfg)
        assert exec_els, "Expected non-empty Executive Summary story in PDF"
        annex_els = generate_pdf.build_technical_annex(pdf_cfg)
        assert annex_els, "Expected non-empty Technical Annex in PDF"
        manual_json = tmp_path / "manual_companion.json"
        manual_json.write_text(json.dumps({
            "level": "content",
            "verdict": {"code": "runs"},
            "content_detail": {"outputs": [{"stats": {"distinct_str_loci": 24}}]},
        }))
        pdf_out = tmp_path / "report.pdf"
        subprocess.run(
            [sys.executable, str(ROOT / "harness" / "generate_pdf.py"),
             "--manifest", str(mf_path), "--datasets", str(ROOT / "datasets" / "index.json"),
             "--publishable", "false", "--dispatch-id", "tr_mwxpxk5x_qesyod",
             "--manual-report", str(manual_json), "--out", str(pdf_out)],
            cwd=str(ROOT), check=True, capture_output=True, text=True,
        )
        pdf_bytes = pdf_out.read_bytes()
        assert pdf_out.is_file() and pdf_bytes.startswith(b"%PDF-")
        import re as _re
        assert 2 <= len(_re.findall(rb"/Type\s*/Page\b", pdf_bytes)) <= 3, "Executive PDF must remain a compact 2-3 page report"
        pdf_full = tmp_path / "report_full.pdf"
        subprocess.run(
            [sys.executable, str(ROOT / "harness" / "generate_pdf.py"),
             "--manifest", str(mf_path), "--datasets", str(ROOT / "datasets" / "index.json"),
             "--publishable", "false", "--full-annex", "--out", str(pdf_full)],
            cwd=str(ROOT), check=True, capture_output=True, text=True,
        )
        assert pdf_full.is_file() and pdf_full.read_bytes().startswith(b"%PDF-")
    finally:
        for f in reports_dir.glob("trial-straglr-e2e*"):
            f.unlink(missing_ok=True)


def test_generic_multi_sample_equals_bed_repo_prefix_and_install_sh_plan():
    """Verify generic handling of:
      1) `<RepoDir>/...` parent-folder prefix when `<RepoDir>` matches repo URL and is not in `tree_paths`
      2) `key=file.bed` `=`-joined external regions parameter -> `/data/in/regions.bed` (`bed4`)
      3) Multiple space-separated positional BAMs (`sample1.bam sample2.bam`) -> `/data/in/input.bam`
      4) Root `install.sh` selected when executable `./tools/bin/runner` is built by `install.sh`
    """
    proposal = {
        "repo": "https://github.com/example-org/PipelineTool",
        "ref": "a" * 40,
        "tree_paths": [
            "README.md",
            "install.sh",
            "environment.yml",
            "pipelines/wgs_bam_pipeline.groovy",
        ],
        "build": {"file": "install.sh", "ssh_urls_in": []},
        "commands": [],
        "source_documents": [],
    }
    manifest = {
        "source": {"repo": "https://github.com/example-org/PipelineTool", "ref": "a" * 40},
        "inputs": {"type": "illumina-bam-hg38", "regions": None},
        "run": {
            "cmd": (
                "PipelineTool/tools/bin/runner run -p input_regions=all_STRs_in_genome.bed "
                "PipelineTool/pipelines/wgs_bam_pipeline.groovy sample1.bam sample2.bam"
            ),
            "cwd": ".",
        },
        "outputs": [{"path": "*.tsv", "format": "tsv"}],
    }
    review = {"install_ready": False, "may_say_runs": False, "blocker": "install_not_copyable"}

    plan = ar.plan_assisted_run(
        proposal,
        manifest,
        review,
        installs_passed=False,
        installs_attempted=False,
        runs_passed=False,
        io_passed=False,
    )
    assert plan is not None
    assert plan["install_commands"] == ["bash install.sh"]
    assert plan["uses_conda"] is True
    assert plan["regions"] == "bed4"
    assert plan["unwrapped_run_cmd"] == (
        "./tools/bin/runner run -p input_regions=/data/in/regions.bed "
        "pipelines/wgs_bam_pipeline.groovy /data/in/input.bam"
    )
    rule_ids = {a["rule_id"] for a in plan["adjustments"]}
    assert {"standard_manifest_in_root", "repo_root_prefix", "equals_file_arg", "positional_reads_arg"} <= rule_ids


def test_unassisted_evaluation_emits_diagnostic_record_and_fixes_pdf_conclusion():
    """When `plan_assisted_run` returns `None`, `explain_unassisted_reason` and `_unassisted_record`
    emit `attempted=False, evaluated=True` with a concrete `skip_reason_code`, and `plain_conclusion_items_for`
    classifies `cannot_tell` / `undetermined` as missing public instructions rather than `ours`."""
    proposal_nr, manifest_nr, review_nr = _eval_snapshot("nanorepeat")
    code_nr, reason_nr = ar.explain_unassisted_reason(
        proposal_nr,
        manifest_nr,
        review_nr,
        installs_passed=True,
        installs_attempted=True,
    )
    # The documentation names GRCh38 too, so the example's GRCh37 reads,
    # genome and regions are replaced together; what stops the plan is the
    # two program paths left to fill in, and that is the reason given.
    assert code_nr == "unresolved_placeholders"
    assert "GRCh37" not in reason_nr

    proposal_spy, manifest_spy, review_spy = _eval_snapshot("strspy")
    code_spy, _ = ar.explain_unassisted_reason(
        proposal_spy,
        manifest_spy,
        review_spy,
        installs_passed=False,
        installs_attempted=False,
    )
    assert code_spy in ("custom_input_layout", "no_standard_installer")

    rec_unassisted = ar._unassisted_record(code_nr, reason_nr, installs_passed=True)
    assert rec_unassisted["attempted"] is False
    assert rec_unassisted["evaluated"] is True
    assert rec_unassisted["skip_reason_code"] == "unresolved_placeholders"

    # PDF plain_conclusion_items_for must NOT misclassify `cannot_tell` (`execution_finding_established=False`)
    # as `ours` ("technical boundary of our test system")!
    cfg_undetermined = {
        "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
        "verdict": {
            "code": "undetermined",
            "basis": "documentation",
            "reason": "No repository document shows an installation this profile can transcribe literally.",
        },
        "step1": {"code": "cannot_tell", "missing": ["install", "command"], "missing_text": ["Installation, copyable", "One command"]},
        "execution_finding_established": False,
        "assisted_run": rec_unassisted,
    }
    items = ct.plain_conclusion_items_for(cfg_undetermined)
    assert "basic setup steps are missing from the public instructions" in items[0][1]
    assert "Essential steps are missing" in items[1][1]

    no_exec_interp = ct.interpret_result_items_for(cfg_undetermined)
    assert no_exec_interp[0][0] == "Absence of execution terminal transcript"
    assert "manually edit paths inside scripts" not in no_exec_interp[0][1]
    assert "No repository document shows an installation" in no_exec_interp[0][1]

    pytest.importorskip("reportlab")
    import generate_pdf
    sugs = generate_pdf._author_suggestions_for_pdf(cfg_undetermined)
    assert len(sugs) >= 2
    assert any("installation code block" in s for s in sugs)
    assert any("command" in s.lower() for s in sugs)


def test_tool_specific_flag_wording_and_conda_conflict_interpretation():
    """Verify `--Onebamfile XXX.bam` is described as a tool-specific flag rather than a bare
    positional argument, and Conda `LibMambaUnsatisfiableError` gets a clear plain-language cause."""
    rewritten, _, adjs = ar._assisted_rewrite_command(
        "python repeatHMM.py BAMinput --Onebamfile XXX.bam --repeatName HTT;",
        input_type="ont-bam-hg38",
        regions=None,
        tree_paths=["README.md", "repeatHMM.py", "environment.yml"],
        repo_url="https://github.com/WGLab/RepeatHMM",
    )
    assert "/data/in/input.bam" in rewritten
    assert len(adjs) == 1
    assert "--Onebamfile" in adjs[0]["what_failed_strict"]
    assert "Positional" not in adjs[0]["what_failed_strict"]
    assert "--Onebamfile XXX.bam" in adjs[0]["adjustment_applied"]

    cfg_conda_fail = {
        "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
        "verdict": {"code": "undetermined", "basis": "documentation"},
        "step1": {"code": "cannot_tell"},
        "assisted_run": {
            "attempted": True,
            "evaluated": True,
            "passed": False,
            "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
        },
    }
    interp = ct.interpret_result_items_for(
        cfg_conda_fail,
        [
            "#7 [4/6] RUN conda env create -n tool -f environment.yml",
            "LibMambaUnsatisfiableError: Encountered problems while solving:",
            "  - nothing provides openssl >=1.1.1,<1.1.2.0a0",
            "[exit 1]",
        ],
    )
    assert "`[exit 1]`" in interp[0][0]
    assert "environment.yml" in interp[1][1]
    assert "UnsatisfiableError" in interp[1][1]
    # The environment file is named by the path the log shows, never assumed.
    elsewhere = ct.interpret_result_items_for(
        cfg_conda_fail,
        ["RUN mamba env create --file setup/STRspy_2.0.yml",
         "LibMambaUnsatisfiableError: Encountered problems while solving:", "[exit 1]"],
    )
    assert "`setup/STRspy_2.0.yml`" in elsewhere[1][1] and "environment.yml" not in elsewhere[1][1]
    unnamed = ct.interpret_result_items_for(
        cfg_conda_fail, ["LibMambaUnsatisfiableError: Encountered problems while solving:", "[exit 1]"],
    )
    assert "UnsatisfiableError" in unnamed[1][1] and "environment.yml" not in unnamed[1][1]


def test_remote_git_pip_replaced_by_local_pip_install_in_level2():
    readme = (
        "# PyRepeatCaller\n\nThe input is an Oxford Nanopore BAM alignment file.\n\n"
        "## Installation\n\n```bash\npip install git+https://github.com/example-org/PyRepeatCaller.git@v0.4.0\n```\n\n"
        "## Usage\n\n```bash\npyrepeatcaller --bam sample.bam --out calls.vcf\n```\n"
    )
    tree = {
        "repo": "https://github.com/example-org/PyRepeatCaller",
        "ref": "b" * 40,
        "tree": [
            {"path": "README.md", "type": "blob", "size": len(readme)},
            {"path": "pyproject.toml", "type": "blob", "size": 200},
            {"path": "pyrepeatcaller/__init__.py", "type": "blob", "size": 20},
        ],
        "truncated": False,
    }
    prop = dr.detect(
        "example-org/PyRepeatCaller",
        "b" * 40,
        tree,
        readme,
        "README.md",
        extras={"files": {"pyproject.toml": '[project]\nname = "pyrepeatcaller"\n[project.scripts]\npyrepeatcaller = "pyrepeatcaller:main"\n'}},
    )
    built = pm.build(prop, "trial-pyrepeatcaller")
    rev = authorization.prepare_review(prop, built["manifest"], built["limitations"], built["manifest"].get("caveats", {}).get("items", []))
    assert rev["install_ready"] is False
    assert "SHA fidelity" in rev["installation"]["reason"]

    plan = ar.plan_assisted_run(
        prop,
        built["manifest"],
        rev,
        installs_passed=False,
        installs_attempted=False,
        runs_passed=False,
        io_passed=False,
    )
    assert plan is not None
    assert "python -m pip install ." in plan["install_commands"]
    adj = next(a for a in plan["adjustments"] if a["rule_id"] == "remote_git_pip_to_local")
    assert "0 source-code files modified" in adj["adjustment_applied"]
    assert "resolved dynamically" in adj["adjustment_applied"]
    assert "pip install ." in adj["author_fix"] and "pin" in adj["author_fix"].lower()


def test_undeclared_platform_pauses_level2_and_accepts_explicit_override():
    readme = (
        "# PlatformAgnosticCaller\n\nThe input is an aligned BAM file.\n\n"
        "## Installation\n\n```bash\nmake\n```\n\n"
        "## Usage\n\n```bash\n./caller --bam sample.bam --out calls.vcf\n```\n"
    )
    tree = {
        "repo": "https://github.com/example-org/PlatformAgnosticCaller",
        "ref": "c" * 40,
        "tree": [
            {"path": "README.md", "type": "blob", "size": len(readme)},
            {"path": "Makefile", "type": "blob", "size": 50},
        ],
        "truncated": False,
    }
    prop = dr.detect("example-org/PlatformAgnosticCaller", "c" * 40, tree, readme, "README.md")
    built = pm.build(prop, "trial-plat-agnostic")
    assert built["manifest"]["inputs"] == {}
    rev = built["procedure"]
    assert rev["blocker"] == "input_platform_unproven"

    # Without explicit override, Level 2 refuses to guess Illumina vs ONT and reports `platform_undeclared`
    assert ar.plan_assisted_run(
        prop, built["manifest"], rev,
        installs_passed=False, installs_attempted=False, runs_passed=False, io_passed=False,
    ) is None
    code, reason = ar.explain_unassisted_reason(
        prop, built["manifest"], rev,
        installs_passed=False, installs_attempted=False,
    )
    assert code == "platform_undeclared"
    assert "sequencing platform is undeclared" in reason
    assert "no public reference sample is registered" not in reason

    # With explicit override (`short_reads` or `long_reads`), Level 2 builds a deterministic plan
    plan_sr = ar.plan_assisted_run(
        prop, built["manifest"], rev,
        installs_passed=False, installs_attempted=False, runs_passed=False, io_passed=False,
        platform_override="short_reads",
    )
    assert plan_sr is not None
    assert plan_sr["input_type"] == "illumina-bam-hg38"
    assert plan_sr["platform_override"] == "short_reads"
    assert any(a["rule_id"] == "explicit_platform_override" for a in plan_sr["adjustments"])

    plan_lr = ar.plan_assisted_run(
        prop, built["manifest"], rev,
        installs_passed=False, installs_attempted=False, runs_passed=False, io_passed=False,
        platform_override="long_reads",
    )
    assert plan_lr is not None
    assert plan_lr["input_type"] == "ont-bam-hg38"
    assert plan_lr["platform_override"] == "long_reads"


def test_modality_boundary_takes_priority_over_dockerignore_and_interprets_cause():
    proposal_st, manifest_st, review_st = _eval_snapshot("strique")
    assert ".dockerignore" in set(proposal_st.get("tree_paths") or [])
    code_st, reason_st = ar.explain_unassisted_reason(
        proposal_st, manifest_st, review_st,
        installs_passed=False, installs_attempted=False,
    )
    assert code_st == "unsupported_input_type"
    assert "FAST5/POD5" in reason_st

    cfg_ours = {
        "gates": {"available": True, "installs": False, "runs": False, "io": False, "content": False},
        "verdict": {"code": "undetermined", "basis": "recipe", "reason": review_st.get("reason", "")},
        "step1": {"code": "ours"},
        "procedure_review": review_st,
        "assisted_run": ar._unassisted_record(code_st, reason_st, installs_passed=False),
    }
    interp_ours = ct.interpret_result_items_for(cfg_ours)
    assert "FAST5/POD5" in interp_ours[0][1]
    assert "GPU hardware, a graphical interface, a proprietary license" not in interp_ours[0][1]

    # Secondary `.dockerignore` message (when modality/command/platform ARE supported) has clean spacing
    prop_di, mf_di, rev_di = _eval_snapshot("hipstr")
    prop_di = {**prop_di, "tree_paths": [*(prop_di.get("tree_paths") or []), ".dockerignore"]}
    code_di, reason_di = ar.explain_unassisted_reason(
        prop_di, mf_di, rev_di, installs_passed=False, installs_attempted=False,
    )
    assert code_di == "dockerignore_present"
    assert "because.dockerignore" not in reason_di


def test_automatic_forensic_to_medical_slice_fallback_without_docker_rebuild(tmp_path):
    proposal, manifest, _ = _eval_snapshot("hipstr")
    manifest = {**manifest, "report": {"slug": "trial-med-fallback"}}
    work = tmp_path / "work"
    prop_dir = work / "proposal"
    prop_dir.mkdir(parents=True)
    mf_path = prop_dir / "manifest.yml"
    df_path = prop_dir / "Dockerfile"
    mf_path.write_text(yaml.safe_dump(manifest, sort_keys=False))
    df_path.write_text("# carrier\n")
    prop_json = tmp_path / "recipe_proposal.json"
    prop_json.write_text(json.dumps(proposal, indent=2))

    subprocess.run(
        [sys.executable, str(ROOT / "harness" / "prepare.py"), "trial-med-fallback",
         "--work", str(work), "--proposal", str(prop_json), "--plan-out", str(work / "plan.json")],
        cwd=str(ROOT), capture_output=True, text=True, check=True,
    )
    ref_dir = work / "ref"
    ref_dir.mkdir(parents=True, exist_ok=True)
    (ref_dir / "hg38.fa").write_text(">chr4\nACGT\n")
    (tmp_path / "datasets").symlink_to(ROOT / "datasets")
    (tmp_path / "harness").symlink_to(ROOT / "harness")

    class MedicalFallbackFake:
        def __init__(self):
            self.calls = []

        def run(self, argv, *, log=None, timeout=None, cwd=None, env=None):
            self.calls.append(list(argv))
            if argv[0] == "git" and "clone" in argv:
                dst = pathlib.Path(cwd) / argv[-1]
                dst.mkdir(parents=True, exist_ok=True)
                for p in proposal.get("tree_paths") or []:
                    fp = dst / p
                    fp.parent.mkdir(parents=True, exist_ok=True)
                    fp.write_text(proposal["readme_text"] if p == "README.md" else "x\n")
            elif len(argv) >= 2 and pathlib.Path(argv[1]).stem == "fidelity":
                si_idx = argv.index("--source-install-dockerfile")
                pathlib.Path(cwd, argv[si_idx + 1]).write_text("# carrier\n")
            elif argv[0] == "bash" and argv[1].endswith("run_container.sh"):
                joined = " ".join(argv)
                assert ":/app:ro" in joined
                log_p = pathlib.Path(cwd) / argv[4]
                log_p.parent.mkdir(parents=True, exist_ok=True)
                log_p.write_text("container run ok\n")
            elif len(argv) >= 2 and argv[1].endswith("check_io.py"):
                j_out = pathlib.Path(argv[argv.index("--json") + 1])
                if not j_out.is_absolute():
                    j_out = pathlib.Path(cwd) / j_out
                j_out.parent.mkdir(parents=True, exist_ok=True)
                is_assisted = "/assisted/" in " ".join(argv)
                j_out.write_text(json.dumps({
                    "passed": True,
                    "outputs": [{"path": "*.vcf*", "format": "vcf", "resolved": "calls.vcf.gz",
                                 "called_records": 5 if is_assisted else 0,
                                 "checks": {"exists": True, "non_empty": True, "confined": True, "parses_as_vcf": True}}],
                }))
            elif len(argv) >= 2 and argv[1].endswith("check_content.py"):
                j_out = pathlib.Path(argv[argv.index("--json") + 1])
                if not j_out.is_absolute():
                    j_out = pathlib.Path(cwd) / j_out
                j_out.parent.mkdir(parents=True, exist_ok=True)
                panel_arg = argv[argv.index("--panel") + 1]
                if "illumina-bam-hg38-med" in panel_arg:
                    j_out.write_text(json.dumps({
                        "passed": True,
                        "outputs": [{"resolved": "calls.vcf.gz", "stats": {
                            "rows": 5, "malformed_rows": 0, "distinct_str_loci": 5,
                            "str_loci": ["HTT", "FMR1", "DMPK", "ATXN1", "FXN"],
                            "total_reads": 150, "max_sequence_depth": 40,
                            "top_loci_by_depth": [["HTT", 40]],
                        }}],
                    }))
                else:
                    # Forensic slice produced 0 recognized STR loci!
                    j_out.write_text(json.dumps({
                        "passed": False,
                        "outputs": [{"resolved": "calls.vcf.gz", "stats": {
                            "rows": 0, "malformed_rows": 0, "distinct_str_loci": 0, "str_loci": [],
                        }}],
                    }))
            if log:
                pathlib.Path(log).parent.mkdir(parents=True, exist_ok=True)
                with open(log, "a") as fh:
                    fh.write(f"$ {' '.join(argv)}\n")
            return 0

        def output(self, argv, cwd=None):
            self.calls.append(list(argv))
            if argv[0] == "git" and "rev-parse" in argv:
                return 0, manifest["source"]["ref"] + "\n"
            return 0, ""

    plan_doc = json.loads((work / "plan.json").read_text())
    plan_doc["manifest"] = str(mf_path)
    plan_doc["proposal"] = str(prop_json)
    fake = MedicalFallbackFake()
    rec = runner.run(plan_doc, pathlib.Path("work"), tmp_path, exe=fake, results=tmp_path / "results")

    # ZERO Docker rebuild: only Track 1's single `docker build` ran!
    docker_builds = [c for c in fake.calls if c[0] == "bash" and c[1].endswith("record_terminal.sh")]
    assert len(docker_builds) == 1
    assert rec["assisted"]["attempted"] is True
    assert rec["assisted"]["passed"] is True
    assert rec["assisted"]["dataset_used"] == "illumina-bam-hg38-med"
    # Exact counts on BOTH slices: 0 recognized forensic loci, 5 medical loci.
    assert rec["assisted"]["panel_fallback"] == {
        "from_dataset": "illumina-bam-hg38",
        "to_dataset": "illumina-bam-hg38-med",
        "loci_detected": 5,
        "from_loci_detected": 0,
    }
    adj = next(a for a in rec["assisted"]["adjustments"] if a["rule_id"] == "alternate_slice_fallback")
    assert "recognized 0 loci of that panel" in adj["what_failed_strict"]
    assert "recognized 5 loci of that panel, against 0 loci on `illumina-bam-hg38`" in adj["adjustment_applied"]




@pytest.mark.parametrize("scenario", ["zero_loci", "exits_with_error"])
def test_brandless_long_reads_retry_on_the_registered_other_long_read_platform(tmp_path, scenario):
    """Straglr's README states long reads and names no platform: Track 1 runs on the
    registry's long-read default (`ont-bam-hg38`). When that run recognizes 0 panel
    loci, or exits with an error, the built image is run again on the registry's other
    long-read dataset of the same panel (`pacbio-hifi-bam-hg38`), never on another
    modality, and the record names every dataset tried and the counts on both."""
    proposal, manifest, _ = _eval_snapshot("straglr")
    assert proposal["input_type"]["best"] == "ont-bam-hg38"
    manifest = {**manifest, "report": {"slug": f"trial-long-{scenario}"}}
    work = tmp_path / "work"
    prop_dir = work / "proposal"
    prop_dir.mkdir(parents=True)
    mf_path = prop_dir / "manifest.yml"
    mf_path.write_text(yaml.safe_dump(manifest, sort_keys=False))
    (prop_dir / "Dockerfile").write_text("# carrier\n")
    prop_json = tmp_path / "recipe_proposal.json"
    prop_json.write_text(json.dumps(proposal, indent=2))
    subprocess.run(
        [sys.executable, str(ROOT / "harness" / "prepare.py"), f"trial-long-{scenario}",
         "--work", str(work), "--proposal", str(prop_json), "--plan-out", str(work / "plan.json")],
        cwd=str(ROOT), capture_output=True, text=True, check=True,
    )
    ref_dir = work / "ref"
    ref_dir.mkdir(parents=True, exist_ok=True)
    (ref_dir / "hg38.fa").write_text(">chr4\nACGT\n")
    (tmp_path / "datasets").symlink_to(ROOT / "datasets")
    (tmp_path / "harness").symlink_to(ROOT / "harness")

    class LongReadFake:
        def __init__(self):
            self.calls = []

        def run(self, argv, *, log=None, timeout=None, cwd=None, env=None):
            self.calls.append(list(argv))
            if argv[0] == "git" and "clone" in argv:
                dst = pathlib.Path(cwd) / argv[-1]
                dst.mkdir(parents=True, exist_ok=True)
                for p in proposal.get("tree_paths") or []:
                    fp = dst / p
                    fp.parent.mkdir(parents=True, exist_ok=True)
                    fp.write_text(proposal["readme_text"] if p == "README.md" else "x\n")
            elif len(argv) >= 2 and pathlib.Path(argv[1]).stem == "fidelity":
                si_idx = argv.index("--source-install-dockerfile")
                pathlib.Path(cwd, argv[si_idx + 1]).write_text("# carrier\n")
            elif argv[0] == "bash" and argv[1].endswith("run_container.sh"):
                assert ":/app:ro" in " ".join(argv)
                log_p = pathlib.Path(cwd) / argv[4]
                log_p.parent.mkdir(parents=True, exist_ok=True)
                on_pacbio = argv[2].endswith("_pacbio-hifi-bam-hg38")
                if scenario == "exits_with_error" and not on_pacbio:
                    log_p.write_text("Traceback: unexpected read tag\n")
                    return 1
                log_p.write_text("container run ok\n")
            elif len(argv) >= 2 and argv[1].endswith("check_io.py"):
                j_out = pathlib.Path(argv[argv.index("--json") + 1])
                if not j_out.is_absolute():
                    j_out = pathlib.Path(cwd) / j_out
                j_out.parent.mkdir(parents=True, exist_ok=True)
                j_out.write_text(json.dumps({"passed": True, "outputs": [
                    {"path": "*.tsv", "format": "tsv", "resolved": "calls.tsv",
                     "checks": {"exists": True, "non_empty": True, "confined": True}}]}))
            elif len(argv) >= 2 and argv[1].endswith("check_content.py"):
                j_out = pathlib.Path(argv[argv.index("--json") + 1])
                if not j_out.is_absolute():
                    j_out = pathlib.Path(cwd) / j_out
                j_out.parent.mkdir(parents=True, exist_ok=True)
                if "pacbio-hifi-bam-hg38" in argv[argv.index("--panel") + 1]:
                    j_out.write_text(json.dumps({"passed": True, "outputs": [{"resolved": "calls.tsv", "stats": {
                        "rows": 5, "malformed_rows": 0, "distinct_str_loci": 5,
                        "str_loci": ["D13S317", "D16S539", "D18S51", "D21S11", "D3S1358"]}}]}))
                else:
                    j_out.write_text(json.dumps({"passed": False, "outputs": [{"resolved": "calls.tsv", "stats": {
                        "rows": 0, "malformed_rows": 0, "distinct_str_loci": 0, "str_loci": []}}]}))
            if log:
                pathlib.Path(log).parent.mkdir(parents=True, exist_ok=True)
                with open(log, "a") as fh:
                    fh.write(f"$ {' '.join(argv)}\n")
            return 0

        def output(self, argv, cwd=None):
            self.calls.append(list(argv))
            if argv[0] == "git" and "rev-parse" in argv:
                return 0, manifest["source"]["ref"] + "\n"
            return 0, ""

    plan_doc = json.loads((work / "plan.json").read_text())
    plan_doc["manifest"] = str(mf_path)
    plan_doc["proposal"] = str(prop_json)
    assert plan_doc["input_type"] == "ont-bam-hg38"
    rec = runner.run(plan_doc, pathlib.Path("work"), tmp_path, exe=LongReadFake(), results=tmp_path / "results")

    assisted = rec["assisted"]
    assert assisted["passed"] is True
    assert assisted["dataset_used"] == "pacbio-hifi-bam-hg38"
    assert assisted["panel_fallback"]["from_dataset"] == "ont-bam-hg38"
    assert assisted["panel_fallback"]["to_dataset"] == "pacbio-hifi-bam-hg38"
    assert assisted["panel_fallback"]["loci_detected"] == 5
    tried = [a["dataset"] for a in assisted["panel_fallback_attempts"]]
    assert tried[0] == "pacbio-hifi-bam-hg38"
    assert all(datasets_lib.load_index()["datasets"][d]["read_modality"] == "long" for d in tried)
    adopted = [a for a in assisted["panel_fallback_attempts"] if a["adopted"]]
    assert [a["dataset"] for a in adopted] == ["pacbio-hifi-bam-hg38"] and adopted[0]["platform"] == "pacbio"
    adj = next(a for a in assisted["adjustments"] if a["rule_id"] == "alternate_platform_fallback")
    assert "states long reads and names no sequencing platform" in adj["what_failed_strict"]
    assert "`ont-bam-hg38`, Oxford Nanopore" in adj["what_failed_strict"]
    assert ("exited with an error" in adj["what_failed_strict"]) == (scenario == "exits_with_error")
    assert "(`pacbio-hifi-bam-hg38`, PacBio HiFi), same STR panel; it recognized 5 loci" in adj["adjustment_applied"]
    assert "PacBio HiFi" in adj["author_fix"] and "Oxford Nanopore" in adj["author_fix"]


def test_a_retry_that_shows_nothing_moves_on_to_the_next_registered_alternate(tmp_path):
    """Brandless long reads: Track 1 on the long-read default recognizes 0 loci, the
    other long-read platform recognizes 0 as well, and the medical slice of the same
    reads recognizes 5. Every dataset tried is recorded in order; only the one adopted
    carries an adjustment, with the exact counts."""
    proposal, _, _ = _eval_snapshot("hipstr")
    proposal["input_type"].update({"platform": "ont", "platform_how": "stated", "platform_basis": "modality",
                                   "modality": "long", "best": "ont-bam-hg38", "candidates": ["ont-bam-hg38"]})
    built = pm.build(proposal, "trial-long-queue", submitted_by="third_party")
    manifest = {**built["manifest"], "report": {"slug": "trial-long-queue"}}
    assert manifest["inputs"]["type"] == "ont-bam-hg38"
    work = tmp_path / "work"
    prop_dir = work / "proposal"
    prop_dir.mkdir(parents=True)
    mf_path = prop_dir / "manifest.yml"
    mf_path.write_text(yaml.safe_dump(manifest, sort_keys=False))
    (prop_dir / "Dockerfile").write_text("# carrier\n")
    prop_json = tmp_path / "recipe_proposal.json"
    prop_json.write_text(json.dumps(proposal, indent=2))
    subprocess.run(
        [sys.executable, str(ROOT / "harness" / "prepare.py"), "trial-long-queue",
         "--work", str(work), "--proposal", str(prop_json), "--plan-out", str(work / "plan.json")],
        cwd=str(ROOT), capture_output=True, text=True, check=True,
    )
    ref_dir = work / "ref"
    ref_dir.mkdir(parents=True, exist_ok=True)
    (ref_dir / "hg38.fa").write_text(">chr4\nACGT\n")
    (tmp_path / "datasets").symlink_to(ROOT / "datasets")
    (tmp_path / "harness").symlink_to(ROOT / "harness")

    class QueueFake:
        def __init__(self):
            self.calls = []

        def run(self, argv, *, log=None, timeout=None, cwd=None, env=None):
            self.calls.append(list(argv))
            if argv[0] == "git" and "clone" in argv:
                dst = pathlib.Path(cwd) / argv[-1]
                dst.mkdir(parents=True, exist_ok=True)
                for p in proposal.get("tree_paths") or []:
                    fp = dst / p
                    fp.parent.mkdir(parents=True, exist_ok=True)
                    fp.write_text(proposal["readme_text"] if p == "README.md" else "x\n")
            elif len(argv) >= 2 and pathlib.Path(argv[1]).stem == "fidelity":
                si_idx = argv.index("--source-install-dockerfile")
                pathlib.Path(cwd, argv[si_idx + 1]).write_text("# carrier\n")
            elif argv[0] == "bash" and argv[1].endswith("run_container.sh"):
                log_p = pathlib.Path(cwd) / argv[4]
                log_p.parent.mkdir(parents=True, exist_ok=True)
                log_p.write_text("container run ok\n")
            elif len(argv) >= 2 and argv[1].endswith(("check_io.py", "check_content.py")):
                j_out = pathlib.Path(argv[argv.index("--json") + 1])
                if not j_out.is_absolute():
                    j_out = pathlib.Path(cwd) / j_out
                j_out.parent.mkdir(parents=True, exist_ok=True)
                if argv[1].endswith("check_io.py"):
                    j_out.write_text(json.dumps({"passed": True, "outputs": [{"resolved": "calls.vcf.gz"}]}))
                elif "ont-bam-hg38-med" in argv[argv.index("--panel") + 1]:
                    j_out.write_text(json.dumps({"passed": True, "outputs": [{"resolved": "calls.vcf.gz", "stats": {
                        "rows": 5, "distinct_str_loci": 5, "str_loci": ["HTT", "FMR1", "DMPK", "ATXN1", "FXN"]}}]}))
                else:
                    j_out.write_text(json.dumps({"passed": False, "outputs": [{"resolved": "calls.vcf.gz", "stats": {
                        "rows": 0, "distinct_str_loci": 0, "str_loci": []}}]}))
            if log:
                pathlib.Path(log).parent.mkdir(parents=True, exist_ok=True)
                with open(log, "a") as fh:
                    fh.write(f"$ {' '.join(argv)}\n")
            return 0

        def output(self, argv, cwd=None):
            self.calls.append(list(argv))
            if argv[0] == "git" and "rev-parse" in argv:
                return 0, manifest["source"]["ref"] + "\n"
            return 0, ""

    plan_doc = json.loads((work / "plan.json").read_text())
    plan_doc["manifest"] = str(mf_path)
    plan_doc["proposal"] = str(prop_json)
    rec = runner.run(plan_doc, pathlib.Path("work"), tmp_path, exe=QueueFake(), results=tmp_path / "results")

    assisted = rec["assisted"]
    assert assisted["passed"] is True and assisted["dataset_used"] == "ont-bam-hg38-med"
    attempts = assisted["panel_fallback_attempts"]
    assert [(a["dataset"], a["adopted"]) for a in attempts] == [
        ("pacbio-hifi-bam-hg38", False), ("ont-bam-hg38-med", True)]
    assert attempts[0]["loci_detected"] == 0 and attempts[1]["loci_detected"] == 5
    assert assisted["panel_fallback"] == {"from_dataset": "ont-bam-hg38", "to_dataset": "ont-bam-hg38-med",
                                          "loci_detected": 5, "from_loci_detected": 0}
    retries = [a for a in assisted["adjustments"] if a["rule_id"].startswith("alternate_")]
    assert [a["rule_id"] for a in retries] == ["alternate_slice_fallback"]
    assert "recognized 5 loci of that panel, against 0 loci on `ont-bam-hg38`" in retries[0]["adjustment_applied"]
