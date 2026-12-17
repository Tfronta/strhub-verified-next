"""Tests for opt-in trial promotion (`promote_trial.py`) and domain anti-spam
eligibility (`publish_gate.py --require-domain`), ensuring zero publication bias
(failures, missing-steps, and scope-boundary STR tools publish; unrelated spam
and cross-owner card hijacks do not)."""
from __future__ import annotations

import json
import pathlib

import yaml

from procedure_context import report as bound_report
from test_adversarial_astra_contracts import _detect_fictional
import certificate_text
import prepare
import promote_trial
import publish_gate
import verdict


def _report_from_fictional(repo_slug: str, readme: str, tree: list[str], files: dict | None = None) -> tuple[dict, dict]:
    sha = "b" * 40
    proposal, manifest, reviewed = _detect_fictional(repo_slug, sha, readme, tree, files or {})
    gates = {"available": True, "installs": False, "runs": False, "io": False, "content": False}
    inner, cwd = prepare.unwrap_example(manifest["run"]["cmd"])
    rep = {
        "schema": "strhub-verified/1",
        "mode": "trial",
        "tool": manifest["tool"],
        "source": {**manifest["source"], "ref_resolved": sha},
        "environment": manifest["environment"],
        "input_contract": manifest.get("inputs") or {},
        "gates": gates,
        "level": "available",
        "instrument": certificate_text.INSTRUMENT,
        "recipe": {"origin": "proposed"},
        "procedure_review": reviewed,
        "run": {"cmd": inner, "effective_cmd": manifest["run"]["cmd"], "cwd": cwd, "step_outcome": "skipped"},
        "verdict": verdict.decide(gates, procedure=reviewed, manifest=manifest, recipe_proposal=proposal),
    }
    return rep, proposal


def test_domain_gate_admits_passing_failing_missing_steps_and_capillary_tools():
    index = {"tools": []}

    # 1) Passing STR tool (5/5) -> allowed
    r_pass = bound_report("runs", repo="https://github.com/fictional-lab/repeat-caller")
    ok, why = publish_gate.decide(
        r_pass, slug="repeat-caller", publish_requested=True, index=index, require_domain=True,
    )
    assert ok and why == "published"

    # 2) Failing STR tool (runtime/setup failure) -> allowed (no publication bias)
    r_fail = bound_report("fails", repo="https://github.com/fictional-lab/broken-str")
    ok_f, _ = publish_gate.decide(
        r_fail, slug="broken-str", publish_requested=True, index=index, require_domain=True,
    )
    assert ok_f

    # 3) Missing-steps / undetermined STR tool with only README domain prose -> allowed
    r_undet, prop_str = _report_from_fictional(
        "fictional-lab/plain-tool",
        "# PlainTool\nProfiles forensic short tandem repeat loci from sequencing data.\n",
        ["README.md", "src/main.c"],
    )
    ok_u, _ = publish_gate.decide(
        r_undet,
        slug="plain-tool",
        publish_requested=True,
        index=index,
        proposal=prop_str,
        require_domain=True,
    )
    assert ok_u

    # 4) Capillary electrophoresis (.fsa/.hid) out-of-scope forensic tool -> allowed
    r_ce, prop_ce = _report_from_fictional(
        "fictional-lab/ce-reader",
        "# CEReader\nCapillary electrophoresis fragment analysis for .fsa and .hid files.\n",
        ["README.md", "demo/sample.fsa"],
    )
    ok_ce, _ = publish_gate.decide(
        r_ce,
        slug="ce-reader",
        publish_requested=True,
        index=index,
        proposal=prop_ce,
        require_domain=True,
    )
    assert ok_ce


def test_domain_gate_rejects_unrelated_non_bioinformatics_repos_and_fork_hijacks():
    # Unrelated web app / hello-world repository -> rejected
    r_spam, prop_spam = _report_from_fictional(
        "random-user/todo-webapp",
        "# Todo WebApp\nA React and Express task manager with PostgreSQL.\n",
        ["README.md", "package.json", "src/App.tsx"],
    )
    ok_s, why_s = publish_gate.decide(
        r_spam,
        slug="todo-webapp",
        publish_requested=True,
        index={"tools": []},
        proposal=prop_spam,
        require_domain=True,
    )
    assert not ok_s
    assert "domain evidence" in why_s

    # Fork trying to overwrite an existing owner's card -> rejected
    r_fork = bound_report("runs", repo="https://github.com/third-party/repeat-caller")
    index_owned = {
        "tools": [{"slug": "repeat-caller", "source_repo": "https://github.com/original-lab/repeat-caller"}]
    }
    ok_fk, why_fk = publish_gate.decide(
        r_fork,
        slug="repeat-caller",
        publish_requested=True,
        index=index_owned,
        require_domain=True,
    )
    assert not ok_fk
    assert "belongs to" in why_fk


def test_promote_artifact_switches_mode_and_validates_end_to_end(tmp_path: pathlib.Path, monkeypatch):
    art = tmp_path / "artifact"
    reports_dir = art / "reports"
    reports_dir.mkdir(parents=True)

    rep = bound_report("runs", repo="https://github.com/fictional-lab/repeat-caller")
    rep["schema"] = "strhub-verified/1"
    rep["mode"] = "trial"
    rep["level"] = "content"
    rep["gates"] = {"available": True, "installs": True, "runs": True, "io": True, "content": True}
    (reports_dir / "repeat-caller.json").write_text(json.dumps(rep), encoding="utf-8")

    manifest = {
        "tool": {"name": "RepeatCaller", "version": "v1.0", "contact": "https://github.com/fictional-lab/repeat-caller/issues"},
        "submission": {"by": "third_party"},
        "source": {"repo": "https://github.com/fictional-lab/repeat-caller", "ref": rep["source"]["ref_resolved"]},
        "recipe": {"origin": "proposed"},
        "report": {"slug": "repeat-caller"},
        "environment": {"dockerfile": "Dockerfile", "os": ["ubuntu-22.04"], "source": "documented"},
        "run": {"cmd": "repeat-caller --bam /data/in/input.bam --out calls.vcf", "timeout_minutes": 20},
        "inputs": {"type": "illumina-bam-hg38"},
        "outputs": [{"path": "**/*.vcf", "format": "vcf", "min_records": 1}],
    }
    recipe = {
        "schema": "strhub-verified/recipe/1",
        "slug": "repeat-caller",
        "manifest_yml": yaml.safe_dump(manifest),
        "dockerfile": "FROM ubuntu:22.04\n",
        "proposal": {
            "readme_text": "# RepeatCaller\nShort tandem repeat genotyping on Illumina BAM alignments.\n",
            "tree_paths": ["README.md", "Makefile"],
        },
    }
    (reports_dir / "repeat-caller.recipe.json").write_text(json.dumps(recipe), encoding="utf-8")

    # Pass a relative `artifact` path (matching CI `--artifact-dir artifact`)
    monkeypatch.chdir(tmp_path)
    ok, slug, reason = promote_trial.promote_artifact(
        pathlib.Path("artifact"),
        index={"tools": []},
        trial_id="tr_mxtest01_abc123",
        regenerate_pdf=True,
    )
    assert ok and slug == "repeat-caller" and reason == "published"
    promoted = json.loads((reports_dir / "repeat-caller.json").read_text(encoding="utf-8"))
    assert promoted["mode"] == "publish"
    assert (reports_dir / "repeat-caller.pdf").is_file()
    assert (reports_dir / "repeat-caller.pdf").stat().st_size > 1000

    # Invalid trial_id format is rejected cleanly
    bad_ok, _, bad_why = promote_trial.promote_artifact(
        art,
        index={"tools": []},
        trial_id="../../evil",
        regenerate_pdf=False,
    )
    assert not bad_ok and "invalid trial identifier" in bad_why
