"""Promote a completed trial artifact to a publishable attestation set without
re-running Docker.

Validates the trial report against `publish_gate.decide(..., require_domain=True)`,
marks `mode="publish"` on the attestation JSON, and re-renders the executive PDF
with `--publishable true` so the archived PDF carries the permanent catalogue
permalink (`https://strhub.app/verified/<slug>`) instead of the 30-day trial note.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import publish_gate  # noqa: E402
from execution_contract import presentation_errors  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SAFE_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*\Z")
TRIAL_ID_RE = re.compile(r"^tr_[a-z0-9]+_[a-z0-9]+\Z")


def _find_report_and_recipe(reports_dir: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path | None]:
    candidates = sorted(
        p for p in reports_dir.glob("*.json")
        if not p.name.endswith((".badge.json", ".recipe.json"))
    )
    if not candidates:
        raise FileNotFoundError(f"no attestation JSON found in {reports_dir}")
    report_path = candidates[0]
    slug = report_path.stem
    recipe_candidates = sorted(reports_dir.glob("*.recipe.json"))
    exact_recipe = reports_dir / f"{slug}.recipe.json"
    recipe_path = exact_recipe if exact_recipe.is_file() else (recipe_candidates[0] if recipe_candidates else None)
    return report_path, recipe_path


def promote_artifact(
    artifact_dir: pathlib.Path,
    *,
    index: dict | None,
    trial_id: str = "",
    regenerate_pdf: bool = True,
) -> tuple[bool, str, str]:
    """Validate and prepare `artifact_dir/reports/<slug>.*` for `publish_layout.py`.
    Returns `(ok, slug, reason)`."""
    if trial_id and not TRIAL_ID_RE.match(trial_id):
        return False, "", "invalid trial identifier format"

    artifact_dir = artifact_dir.resolve()
    reports_dir = artifact_dir / "reports"
    if not reports_dir.is_dir():
        return False, "", f"missing reports directory in {artifact_dir}"

    try:
        report_path, recipe_path = _find_report_and_recipe(reports_dir)
    except FileNotFoundError as exc:
        return False, "", str(exc)

    slug = report_path.stem
    if not SAFE_SLUG_RE.match(slug):
        return False, slug, "report slug is not a safe catalogue identifier"

    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return False, slug, f"unreadable report JSON: {exc}"

    recipe: dict = {}
    if recipe_path and recipe_path.is_file():
        try:
            recipe = json.loads(recipe_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            recipe = {}
    proposal = recipe.get("proposal") if isinstance(recipe.get("proposal"), dict) else None

    ok, why = publish_gate.decide(
        report,
        slug=slug,
        publish_requested=True,
        index=index,
        proposal=proposal,
        require_domain=True,
    )
    if not ok:
        return False, slug, why

    contract_errs = presentation_errors(report)
    if contract_errs:
        return False, slug, "inconsistent execution evidence: " + "; ".join(contract_errs)

    report["mode"] = "publish"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    manifest_yml = str(recipe.get("manifest_yml") or "").strip()
    if regenerate_pdf and manifest_yml:
        manifest_path = artifact_dir / "manifest.yml"
        manifest_path.write_text(manifest_yml + "\n", encoding="utf-8")
        pdf_script = ROOT / "harness" / "generate_pdf.py"
        datasets_json = ROOT / "datasets" / "index.json"
        out_pdf = reports_dir / f"{slug}.pdf"
        cmd = [
            sys.executable,
            str(pdf_script),
            "--manifest",
            str(manifest_path),
            "--datasets",
            str(datasets_json),
            "--publishable",
            "true",
            "--out",
            str(out_pdf),
        ]
        if trial_id:
            cmd.extend(["--dispatch-id", trial_id])
        proc = subprocess.run(cmd, cwd=str(artifact_dir), capture_output=True, text=True)
        if proc.returncode != 0:
            return False, slug, f"failed to render permanent PDF: {proc.stderr.strip() or proc.stdout.strip()}"

    return True, slug, "published"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--artifact-dir", required=True, help="Unpacked trial artifact root containing reports/")
    ap.add_argument("--index", required=True, help="Path to current gh-pages index.json")
    ap.add_argument("--trial-id", default="", help="Trial dispatch id (tr_...)")
    ap.add_argument("--no-pdf", action="store_true", help="Skip PDF re-render (for unit tests without reportlab)")
    ap.add_argument("--github-output", default="", help="Optional GITHUB_OUTPUT file path")
    args = ap.parse_args(argv)

    index_path = pathlib.Path(args.index)
    index = None
    if index_path.is_file():
        try:
            index = json.loads(index_path.read_text(encoding="utf-8"))
        except ValueError:
            index = None

    ok, slug, reason = promote_artifact(
        pathlib.Path(args.artifact_dir),
        index=index,
        trial_id=args.trial_id,
        regenerate_pdf=not args.no_pdf,
    )
    clean_reason = " ".join(reason.split())
    lines = [
        f"publishable={'true' if ok else 'false'}",
        f"slug={slug}",
        f"publish_reason={clean_reason}",
    ]
    for line in lines:
        print(line)
    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as fh:
            for line in lines:
                fh.write(line + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
