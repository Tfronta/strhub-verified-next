"""Build a navigable index.html (and a machine-readable index.json) from every
<slug>.json in a reports directory.

Scans the directory for attestation JSONs (skipping *.badge.json) and renders:
  - index.html : a human landing page (cards + badges, links to <slug>.html)
  - index.json : a compact catalogue (one summary entry per tool) that external
                 consumers — e.g. the STRhub web dashboard — read to list the
                 verified tools without fetching every full report. Each entry
                 is the tool at its newest verified commit (the root alias),
                 and carries `versions`: every commit verified, newest first,
                 from `<slug>/<sha>/` (see publish_layout.py).

Usage:
  python harness/build_index.py reports --out reports/index.html
"""
from __future__ import annotations
import argparse
import datetime as dt
import html
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import publish_layout  # noqa: E402
from certificate_text import (  # noqa: E402
    COLOR_HEX,
    headline,
    is_cli_mapping_pause,
    is_genuine_scope_boundary,
)
from execution_contract import presentation_errors  # noqa: E402

LABELS = {"none": "not run", "available": "Available", "installs": "Installs",
          "runs": "Runs", "io": "Runs + Expected IO",
          "content": "Runs + Plausible output"}
COLOR = {"content": "#16a34a", "io": "#22a722", "runs": "#22a722",
         "installs": "#d4a017", "available": "#d4a017", "none": "#c33"}


def _load(reports: pathlib.Path) -> list[tuple[str, dict]]:
    items = []
    for p in sorted(reports.glob("*.json")):
        if p.name.endswith(".badge.json") or p.name == "index.json":
            continue
        try:
            r = json.loads(p.read_text())
        except Exception:
            continue
        # Only attestation reports (strhub-verified/1), not catalogues, datasets
        # or recipes. Whether a report belongs on gh-pages at all is decided by
        # the workflow's deploy gate on the run's verdict, not by how the run
        # was triggered: a rehearsal that came back "runs" or "fails" is the
        # same fact as a scheduled re-verification, and lists the same.
        if r.get("schema") == "strhub-verified/1":
            items.append((p.stem, r))
    return items


def _discover_entries(reports: pathlib.Path) -> list[tuple[str, dict, str]]:
    """Discover every tool card: root `<slug>.json` aliases first, plus any
    `<slug>/` directory that holds only `*-curated` or `<sha>/` runs without a
    root alias (preventing HTTP 404 on manual-only verifications)."""
    out: list[tuple[str, dict, str]] = []
    seen: set[str] = set()
    for slug, r in _load(reports):
        seen.add(slug)
        out.append((slug, r, ""))
    if not reports.is_dir():
        return out
    for sub in sorted(d for d in reports.iterdir() if d.is_dir() and not d.name.startswith(".")):
        slug = sub.name
        if slug in seen:
            continue
        doc_runs = publish_layout.scan(reports, slug)
        manual_runs = _scan_manual(reports, slug)
        active_doc = [(sha, r) for sha, r in doc_runs if not r.get("retired")]
        active_man = [(folder, sha, r) for folder, sha, r in manual_runs if not r.get("retired")]
        if active_doc:
            sha, r = active_doc[0]
            out.append((slug, r, f"{slug}/{sha}/"))
            seen.add(slug)
        elif active_man:
            folder, _, r = active_man[0]
            out.append((slug, r, f"{slug}/{folder}/"))
            seen.add(slug)
        elif doc_runs:
            sha, r = doc_runs[0]
            out.append((slug, r, f"{slug}/{sha}/"))
            seen.add(slug)
        elif manual_runs:
            folder, _, r = manual_runs[0]
            out.append((slug, r, f"{slug}/{folder}/"))
            seen.add(slug)
    out.sort(key=lambda item: item[0])
    return out


def _stats(r: dict) -> dict | None:
    outs = (r.get("content_detail") or {}).get("outputs", [])
    if outs and isinstance(outs[0], dict):
        return outs[0].get("stats")
    return None


def _leg_state(datasets: list, leg: str) -> str | None:
    """Compact state for a matrix leg: 'pass' | 'fail' | 'na' | None (absent)."""
    for d in datasets or []:
        if d.get("leg") == leg:
            if not d.get("available", True):
                return "na"
            return "pass" if d.get("passed") else "fail"
    return None


def _dataset_types(datasets: list) -> list[str]:
    """Unique dataset input types across all legs, preserving first-seen order."""
    seen: set[str] = set()
    out: list[str] = []
    for d in datasets or []:
        t = d.get("type")
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out


def _summary_entry(slug: str, r: dict, prefix: str = "") -> dict:
    """Compact, stable summary for index.json — what the web dashboard lists."""
    contract_issues = presentation_errors(r)
    tool = r.get("tool", {})
    ref = r.get("source", {}).get("ref_resolved")
    datasets = r.get("datasets") or []
    if contract_issues:
        return {
            "slug": slug,
            "name": tool.get("name", slug),
            "version": tool.get("version"),
            "variant": tool.get("variant"),
            "sha": ref,
            "committed": r.get("source", {}).get("committed"),
            "instrument": r.get("instrument"),
            "contract_valid": False,
            "contract_issues": contract_issues,
            "level": "none",
            "label": "Inconsistent execution evidence",
            "verdict": "undetermined",
            "verdict_basis": "strhub_infra",
            "assisted_runs": False,
            "assisted_level": None,
            "content_verified": False,
            "errors_reported": False,
            "generated": r.get("generated"),
            "source_repo": r.get("source", {}).get("repo"),
            "source_ref": ref,
            "ci_run": r.get("ci_run"),
            "distinct_str_loci": None,
            "distinct_snp_markers": None,
            "total_reads": None,
            "external_state": None,
            "dataset_types": _dataset_types(datasets),
            "report": f"{prefix}{slug}.json",
            "page": f"{prefix}{slug}.html",
        }
    level = r.get("level", "none")
    stats = _stats(r) or {}
    datasets = r.get("datasets") or []
    # Whether the run reported errors, so the catalogue card can qualify a green
    # level the same way the detail page and badge do. Without this the list shows
    # a clean green for a run that failed on some loci.
    errors_reported = any(
        i.get("severity") == "error"
        for issues in (r.get("diagnostics") or {}).values()
        for i in issues
    )
    tool = r.get("tool", {})
    ref = r.get("source", {}).get("ref_resolved")
    verdict_obj = r.get("verdict") or {}
    gates_obj = r.get("gates") or {}
    assisted_obj = r.get("assisted_run") or {}
    assisted_attempted = bool(assisted_obj.get("attempted"))
    assisted_runs = bool(assisted_obj.get("passed"))
    assisted_level = assisted_obj.get("level") if assisted_attempted else None
    is_curated_entry = r.get("instrument") == "curated"
    out_of_scope = False if is_curated_entry else bool(is_genuine_scope_boundary(r))
    cli_mapping_paused = False if is_curated_entry else bool(is_cli_mapping_pause(r))
    content_verified = bool(
        verdict_obj["content_verified"]
        if "content_verified" in verdict_obj
        else gates_obj.get("content", False)
    ) or bool(assisted_obj.get("content_verified") and assisted_runs)
    return {
        "slug": slug,
        "name": tool.get("name", slug),
        # What a person cites (a tag, a release) and the exact commit behind
        # it. The slug is a stable identity per tool and variant; the version
        # is what THIS entry was verified at, and moves as releases do.
        "version": tool.get("version"),
        "variant": tool.get("variant"),
        "sha": ref,
        # When that commit was made: the clock a tool's history runs on, as
        # distinct from `generated`, which is when it was verified. Absent on
        # reports from before it was recorded.
        "committed": r.get("source", {}).get("committed"),
        # As the report states it. This engine writes `documented` only; a
        # report already on gh-pages that says anything else is listed as it
        # is, and its label reads "Not verified as documented".
        "instrument": r.get("instrument"),
        "level": level,
        # The result in words — what happens as it is in the repository — the
        # same the badge and the certificate print (certificate_text.headline).
        "label": headline(r)[0],
        # One of runs / fails / undetermined / out_of_scope. The first three
        # deploy (out_of_scope never does); carried so the catalogue can lead
        # an undetermined entry with the verdict rather than a level, without
        # re-deriving it from the gates.
        "verdict": verdict_obj.get("code"),
        "verdict_basis": verdict_obj.get("basis"),
        "assisted_attempted": assisted_attempted,
        "assisted_runs": assisted_runs,
        "assisted_level": assisted_level,
        "out_of_scope": out_of_scope,
        "cli_mapping_paused": cli_mapping_paused,
        "content_verified": content_verified,
        "errors_reported": errors_reported,
        "generated": r.get("generated"),
        "source_repo": r.get("source", {}).get("repo"),
        "source_ref": ref,
        "ci_run": r.get("ci_run"),
        "distinct_str_loci": stats.get("distinct_str_loci", stats.get("distinct_loci")),
        "distinct_snp_markers": stats.get("distinct_snp_markers"),
        "total_reads": stats.get("total_reads"),
        "external_state": _leg_state(datasets, "external"),
        "dataset_types": _dataset_types(datasets),
        "report": f"{prefix}{slug}.json",
        "page": f"{prefix}{slug}.html",
    }


def _version_entry(slug: str, sha: str | None, r: dict, prefix: str, reports: pathlib.Path | None = None) -> dict:
    """One row of a tool's history: the commit, the instrument, both dates,
    the result, and where its files are. `prefix` is the directory the set
    lives in, or "" for a set that only exists at the root (published before
    the layout)."""
    e = _summary_entry(slug, r, prefix)
    pdf_rel = f"{prefix}{slug}.pdf"
    has_pdf = True if reports is None else (reports / pdf_rel).is_file()
    return {
        "sha": sha,
        "instrument": e["instrument"],
        "version": e["version"],
        "variant": e["variant"],
        "committed": e["committed"],
        "generated": e["generated"],
        "level": e["level"],
        "label": e["label"],
        "verdict": e["verdict"],
        "verdict_basis": e["verdict_basis"],
        "assisted_attempted": e.get("assisted_attempted", False),
        "assisted_runs": e["assisted_runs"],
        "assisted_level": e["assisted_level"],
        "out_of_scope": e.get("out_of_scope", False),
        "cli_mapping_paused": e.get("cli_mapping_paused", False),
        "content_verified": e["content_verified"],
        "errors_reported": e["errors_reported"],
        "ci_run": e["ci_run"],
        "report": f"{prefix}{slug}.json",
        "page": f"{prefix}{slug}.html",
        **({"contract_valid": False, "contract_issues": e["contract_issues"]} if e.get("contract_valid") is False else {}),
        **({"pdf": pdf_rel} if has_pdf else {}),
        # A tombstone (publish_layout.retire): the run is still here and its
        # page still opens, but it is no longer a result — the web keeps it
        # out of the history's rows and says why on its page.
        **({"retired": r["retired"]} if r.get("retired") else {}),
    }


def _scan_manual(reports: pathlib.Path, slug: str) -> list[tuple[str, str | None, dict]]:
    """Manual verification runs placed alongside documented runs under
    `<slug>/*-curated/<slug>.json`. Preserved in index.json's `versions` list
    on every rebuild, while never eligible for `publish_layout.alias_source`."""
    found: list[tuple[str, str | None, dict]] = []
    base = reports / slug
    if not base.is_dir():
        return found
    for d in sorted(base.iterdir()):
        if not d.is_dir() or not d.name.endswith("-curated"):
            continue
        r = publish_layout._read(d / f"{slug}.json")
        if r and r.get("instrument") == "curated":
            sha = publish_layout.sha_of(r)
            found.append((d.name, sha, publish_layout._with_tombstone(d, r)))
    found.sort(key=lambda item: publish_layout.rank(item[2]), reverse=True)
    return found


def versions_of(reports: pathlib.Path, slug: str, root: dict) -> list[dict]:
    """Every commit verified for `slug`, newest commit first. A slug with no
    directory yet is its own single version, at the root."""
    found = publish_layout.scan(reports, slug)
    has_root = (reports / f"{slug}.json").is_file()
    if found:
        entries = [_version_entry(slug, sha, r, f"{slug}/{sha}/", reports) for sha, r in found]
    elif has_root:
        entries = [_version_entry(slug, root.get("source", {}).get("ref_resolved"), root, "", reports)]
    else:
        entries = []
    for folder_name, sha, r in _scan_manual(reports, slug):
        entries.append(_version_entry(slug, sha, r, f"{slug}/{folder_name}/", reports))
    return entries


def build_catalogue(reports: pathlib.Path) -> dict:
    """The index.json payload: a versioned list of tool summaries."""
    items = _discover_entries(reports)
    tools = []
    for slug, r, prefix in items:
        entry = _summary_entry(slug, r, prefix)
        entry["versions"] = versions_of(reports, slug, r)
        tools.append(entry)
    return {
        # /3: entries carry `committed` and `versions` (every commit verified,
        # newest commit first). /2 carried version, variant, sha and verdict.
        "schema": "strhub-verified/index/3",
        "generated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "count": len(items),
        "tools": tools,
    }


def _card(slug: str, r: dict, prefix: str = "") -> str:
    tool = r.get("tool", {})
    contract_issues = presentation_errors(r)
    if contract_issues:
        label = "Inconsistent execution evidence"
        color = "#6b7280"
        stats = None
    else:
        label, shade = headline(r)
        color = COLOR_HEX.get(shade, "#c33")
        stats = _stats(r)
    extra = ""
    if stats:
        n_str = stats.get("distinct_str_loci", stats.get("distinct_loci", 0))
        n_snp = stats.get("distinct_snp_markers", 0)
        markers = f"{n_str} STR loci"
        if n_snp:
            markers += f" + {n_snp} SNPs"
        extra = (f'<p class="stat">{markers} · '
                 f'{stats.get("total_reads", 0)} reads</p>')
    return f"""
  <a class="card" href="{html.escape(prefix + slug)}.html">
    <span class="badge" style="background:{color}">{html.escape(label)}</span>
    <h2>{html.escape(tool.get('name', slug))}</h2>
    <p class="slug">{html.escape(slug)}</p>
    {extra}
    <p class="src">{html.escape(r.get('source', {}).get('repo', ''))}</p>
  </a>"""


def render(reports: pathlib.Path) -> str:
    items = _discover_entries(reports)
    cards = "".join(_card(slug, r, prefix) for slug, r, prefix in items) or \
        "<p>No attestations yet.</p>"
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>STRhub Verified</title>
<style>
  body {{ font: 16px/1.6 system-ui, sans-serif; max-width: 960px; margin: 2rem auto;
          padding: 0 1rem; background:#ffffff; color:#1a1a1a; }}
  header p {{ color:#666; }}
  .grid {{ display:grid; gap:1rem; grid-template-columns:repeat(auto-fill,minmax(260px,1fr)); }}
  .card {{ display:block; text-decoration:none; color:inherit; border:1px solid #ddd;
           border-radius:12px; padding:1rem 1.1rem; transition:.15s; }}
  .card:hover {{ border-color:#2563eb; transform:translateY(-2px); }}
  .card h2 {{ margin:.4rem 0 .1rem; font-size:1.15rem; }}
  .badge {{ display:inline-block; padding:.2rem .6rem; border-radius:999px; color:#fff; font-size:.8rem; font-weight:600; }}
  .slug {{ color:#666; font-family:ui-monospace,monospace; font-size:.85rem; margin:.1rem 0; }}
  .stat {{ font-size:.9rem; margin:.3rem 0 0; }}
  .src {{ color:#999; font-size:.78rem; margin:.4rem 0 0; word-break:break-all; }}
  footer {{ color:#999; font-size:.82rem; margin-top:2rem; }}
  @media (prefers-color-scheme: dark) {{
    body {{ background:#0d1117; color:#e6edf3; }}
    header p {{ color:#9da7b3; }}
    .card {{ border-color:#30363d; }}
    .slug {{ color:#9da7b3; }}
  }}
</style></head><body>
<header>
  <h1>STRhub Verified</h1>
  <p>Reproducible-execution attestations for forensic STR genotyping tools.
     Each card reports the highest verification gate cleared — not a claim of
     genotype accuracy or casework fitness.</p>
</header>
<main class="grid">{cards}</main>
<footer>Generated {html.escape(now)} · {len(items)} tool(s)</footer>
</body></html>
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("reports", help="directory containing <slug>.json reports")
    ap.add_argument("--out", default=None, help="output html path (default: <reports>/index.html)")
    args = ap.parse_args()
    reports = pathlib.Path(args.reports)
    out = pathlib.Path(args.out) if args.out else reports / "index.html"
    out.write_text(render(reports))
    print(f"wrote {out}")

    # Machine-readable catalogue for external consumers (STRhub web dashboard).
    index_json = out.parent / "index.json"
    index_json.write_text(json.dumps(build_catalogue(reports), indent=2))
    print(f"wrote {index_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
