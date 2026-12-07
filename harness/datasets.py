"""Resolve a typed external reference dataset for a given input type.

The verify workflow's external matrix leg calls this to find a dataset
compatible with the manifest's `inputs.type`. If nothing matches, the external
leg is N/A (never a failure) — STRhub does not penalise a tool just because no
shared dataset exists yet for its assay.

Usage:
  python harness/datasets.py <type>            # prints the data path or '' (N/A)
  python harness/datasets.py <type> --json     # prints the full dataset record
"""
from __future__ import annotations
import argparse
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
INDEX = ROOT / "datasets" / "index.json"

#: Read-only backwards-compatibility aliases mapping legacy tool-named region
#: identifiers (from historical manifests/reports) to neutral structural names.
LEGACY_REGION_LAYOUT_ALIASES: dict[str, str] = {
    "hipstr": "bed6_period_copynum",
    "gangstr": "bed5_period_motif",
    "strsearch": "tsv11_flanking",
    "eh_catalog": "json_variant_catalog",
    "trgt": "bed4_repeat_def",
}
CANONICAL_TO_LEGACY_REGION_LAYOUT: dict[str, str] = {
    v: k for k, v in LEGACY_REGION_LAYOUT_ALIASES.items()
}
CANONICAL_REGION_FORMATS: dict[str, str] = {
    "bed6_period_copynum": "6/7-column BED: chrom start end period ref_copies [name] [motif]",
    "bed5_period_motif": "5-column BED: chrom start end period motif",
    "tsv11_flanking": "11-column TSV with flanking sequences and repeat structure",
    "bed4": "4-column BED: chrom start end name",
    "motif": "4-column motif BED: chrom start end motif",
    "json_variant_catalog": "JSON variant catalog (LocusId, ReferenceRegion, LocusStructure)",
    "bed4_repeat_def": "0-based repeat-definition BED: chrom start end ID=...;MOTIFS=...;STRUC=...",
}


def normalize_region_layout(name: str | None) -> str | None:
    """Normalize a region layout identifier to its canonical structural name."""
    if not name:
        return None
    return LEGACY_REGION_LAYOUT_ALIASES.get(name, name)


def resolve_region_source(regions_map: dict | None, layout: str | None) -> str | None:
    """Resolve `layout` (canonical or historical alias) against a dataset `regions` map."""
    if not regions_map or not layout:
        return None
    if layout in regions_map:
        return regions_map[layout]
    canon = normalize_region_layout(layout)
    if canon and canon in regions_map:
        return regions_map[canon]
    legacy = CANONICAL_TO_LEGACY_REGION_LAYOUT.get(canon or "")
    if legacy and legacy in regions_map:
        return regions_map[legacy]
    return None


def load_index() -> dict:
    if not INDEX.exists():
        return {"datasets": {}}
    raw = json.loads(INDEX.read_text())
    datasets = {}
    for slug, entry in (raw.get("datasets") or {}).items():
        item = dict(entry)
        if item.get("regions"):
            item["regions"] = {
                normalize_region_layout(k) or k: v
                for k, v in item["regions"].items()
            }
        datasets[slug] = item
    raw["datasets"] = datasets
    if "regions_formats" in raw:
        raw["regions_formats"] = dict(CANONICAL_REGION_FORMATS)
    return raw


def resolve(input_type: str | None) -> dict | None:
    """Return the dataset record for input_type, or None if no match (N/A)."""
    if not input_type:
        return None
    entry = load_index().get("datasets", {}).get(input_type)
    if not entry:
        return None
    data = entry.get("data")
    if data and not (ROOT / data).exists():
        return None  # indexed but the file is missing → treat as N/A
    bam_index = entry.get("bam_index")
    if bam_index and not (ROOT / bam_index).exists():
        return None
    return entry


def slice_alternates(input_type: str | None) -> list[str]:
    """The other slices of the same reads that `input_type`'s registry entry
    declares it may be retried on (`slice_alternates`, e.g. its medical STR
    panel slice), in declared order. Only alternates that resolve, and that
    share the platform, read container, canonical input name and reference of
    `input_type`, are returned: an alternate is the same sample's reads over
    other loci, never another kind of data."""
    if not input_type:
        return []
    datasets = load_index().get("datasets", {})
    base = datasets.get(input_type)
    if not base:
        return []
    same = ("platform", "format", "canonical_input", "reference")
    out: list[str] = []
    for alt in base.get("slice_alternates") or []:
        entry = datasets.get(alt)
        if not entry or alt == input_type or alt in out:
            continue
        if any(entry.get(k) != base.get(k) for k in same):
            continue
        if resolve(alt) is None:
            continue
        out.append(alt)
    return out


def panel_of(input_type: str | None) -> str | None:
    """The STR panel a dataset slice covers (`forensic`, `medical`, `y_str`)."""
    entry = load_index().get("datasets", {}).get(input_type or "")
    return (entry or {}).get("panel")


def platform_label(input_type: str | None) -> str | None:
    """The sequencing platform a dataset was produced on, as a reader names it."""
    entry = load_index().get("datasets", {}).get(input_type or "")
    return (entry or {}).get("platform_label")


def modality_default(modality: str | None, read_kind: str | None) -> str | None:
    """The dataset a read modality (`short` / `long`) runs on for a read
    container (`bam` / `fastq`) when no platform is named: an explicit user
    selection, or documentation that states the modality and names no brand.
    As the registry declares it (`read_modality_defaults`)."""
    defaults = load_index().get("read_modality_defaults") or {}
    return ((defaults.get(modality or "") or {}).get(read_kind or "")) or None


def modality_platform(modality: str | None) -> str | None:
    """The platform of the datasets the registry declares as a read
    modality's defaults (`read_modality_defaults`), when they agree: what a
    documentation that states that modality and names no brand runs on."""
    index = load_index()
    defaults = (index.get("read_modality_defaults") or {}).get(modality or "") or {}
    datasets = index.get("datasets", {})
    plats = {(datasets.get(ds) or {}).get("platform") for ds in defaults.values() if isinstance(ds, str)}
    plats.discard(None)
    return plats.pop() if len(plats) == 1 else None


def platform_modality(platform: str | None) -> str | None:
    """The read modality the registry's datasets of `platform` hold (`short`
    for Illumina, `long` for nanopore and PacBio), when they agree."""
    mods = {e.get("read_modality") for e in load_index().get("datasets", {}).values()
            if platform and e.get("platform") == platform}
    mods.discard(None)
    return mods.pop() if len(mods) == 1 else None


def modality_alternates(input_type: str | None) -> list[str]:
    """The other registered datasets of `input_type`'s read modality made on
    ANOTHER platform, with the same read container, canonical input name,
    reference and STR panel, in registry order: what a run on a modality
    default may be retried on when the documentation states the modality and
    names no brand (long reads name no single platform). Only datasets that
    resolve are returned."""
    if not input_type:
        return []
    datasets = load_index().get("datasets", {})
    base = datasets.get(input_type)
    if not base or not base.get("read_modality") or not base.get("platform"):
        return []
    same = ("read_modality", "format", "canonical_input", "reference", "panel")
    out: list[str] = []
    for slug, entry in datasets.items():
        if slug == input_type or entry.get("platform") == base.get("platform"):
            continue
        if any(entry.get(k) != base.get(k) for k in same):
            continue
        if resolve(slug) is None:
            continue
        out.append(slug)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("type", nargs="?", default="")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    rec = resolve(args.type)
    if args.json:
        print(json.dumps(rec or {}, indent=2))
    else:
        print(rec.get("data", "") if rec else "")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
