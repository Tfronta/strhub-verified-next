"""Architectural guardrails enforcing the Non-Forcing Principle across the automatic engine.

These checks run in CI (`verify.yml` -> `Harness tests`) BEFORE any repository is
evaluated. They make it structurally impossible to introduce:
  1. Tool-specific or author-specific heuristics/conditionals (`if slug == "hipstr"`, etc.)
     in any automatic evaluation or assisted-remediation module.
  2. Imports of legacy hand-crafted `preparations/` modules from automatic workflows.
  3. Writable mounts of `/app` (the upstream repository checkout at runtime must stay `:ro`).
  4. More than a single deterministic assisted retry (`MAX_ASSISTED_ATTEMPTS == 1`).
"""
from __future__ import annotations

import ast
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
HARNESS = ROOT / "harness"

#: Modules that execute on automatic / URL-submitted trials (Track 1 + Track 2).
#: None of these may branch on a tool's name, repository owner, or hand-written recipe.
AUTOMATIC_MODULES = (
    "harness/propose_manifest.py",
    "harness/detect_recipe.py",
    "harness/documented_install.py",
    "harness/source_install.py",
    "harness/procedure.py",
    "harness/fidelity.py",
    "harness/execution_contract.py",
    "harness/authorization.py",
    "harness/verdict.py",
    "harness/diagnose_log.py",
    "harness/report.py",
    "harness/certificate_text.py",
    "harness/content_auto.py",
    "harness/assisted_remediation.py",
    "harness/pip_targets.py",
    "harness/prepare.py",
    "harness/generate_pdf.py",
    "harness/engine/runner.py",
    "harness/engine/stages.py",
)

#: Known STR tool names / slugs that must NEVER appear in executable code of
#: automatic modules (docstrings and comments are excluded via AST inspection).
FORBIDDEN_TOOL_TOKENS = frozenset({
    "hipstr",
    "straglr",
    "nanorepeat",
    "repeathmm",
    "longtr",
    "expansionhunter",
    "expansionhunterdenovo",
    "eh_catalog",
    "strspy",
    "straitrazor",
    "str8rzr",
    "fdstools",
    "lobstr",
    "lusstr",
    "mpsproto",
    "stretch",
    "strique",
    "strkit",
    "strling",
    "strsearch",
    "toastr",
    "trgt",
    "trtools",
    "vamos",
    "mahi-mahi",
    "mahi_mahi",
    "gangstr",
    "tandem-genotypes",
    "popstr",
    "ensembletr",
    "strsensor",
    "constrain",
    "abacus",
    "advntr",
    "tredparse",
    "exstra",
    "danbing-tk",
    "danbing_tk",
    "str-analysis",
    "str_analysis",
    "strmie-hd",
    "strmie_hd",
    "strmie",
    "baitstr",
    "osiris",
})

#: Ad-hoc tokens, CLI flags, and literal README phrases copied from individual tools
#: that must never be hardcoded into the generic automatic engine.
FORBIDDEN_ADHOC_PATTERNS = (
    "configFile",
    "fastqfile",
    "--bam-samps",
    "bam-samps",
    "--bam-libs",
    "bam-libs",
    "--samp-sex",
    "samp-sex",
    "bam-(?:samps|libs)",
    "inferEvidence",
    "downstream of genotyping",
    "STRs are not genotyped",
    "--incorporate-snvs",
    "incorporate-snvs",
    # Option names of individual tools: an option's role is read from its name
    # or from the repository's own documentation (fidelity.flag_role).
    "--str-vcf",
    "str-vcf",
    "--tr-vcf",
    "tr-vcf",
    "--variant-catalog",
    "--variant_catalog",
    "--ref_bed",
    "ref_bed",
    "--working_path",
    "working_path",
    "--fasta-ref",
    "rmsk",
    "microsat",
    "RepBAM",
    # Verbatim tool-specific README table/prose phrases must never be hardcoded:
    "STR sequence structure",
    "motif as last column",
    "Motifs of the locus",
    "repeat_unit_sequence",
    "read dir",
    # Subcommands of individual tools: a subcommand names its reads by its parts.
    "from_bam",
    "from_fastq",
    # A word list of one language deciding what a placeholder is.
    "tu|tus",
    "mi|mis",
    "archivos?",
    "muestras?",
    "archivo|salida",
    # A STRhub panel read from a dataset slug's suffix instead of the registry's `panel`.
    "-med",
)


def _docstring_node_ids(tree: ast.AST) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if (
                node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and isinstance(node.body[0].value.value, str)
            ):
                ids.add(id(node.body[0].value))
    return ids


def _expand_regex_evasions(s: str) -> set[str]:
    """Expand simple character-class separator (`[-_]`), prefix-alternation
    (`from_(?:bam|fastq)`), and factored CLI flag (`--?(?:...|foo|...)`) patterns
    so forbidden tokens cannot hide behind regex factoring."""
    variants = {s}
    for sep in ("-", "_"):
        variants.add(re.sub(r"\[[-_/\\\s]+\]", sep, s))
    expanded: set[str] = set()
    alt_rx = re.compile(r"([a-z0-9_-]+)\(\?:([a-z0-9_-]+(?:\|[a-z0-9_-]+)+)\)")
    flag_rx = re.compile(r"--\?\(\?:([a-z0-9_-]+(?:\|[a-z0-9_-]+)+)\)")
    for v in variants:
        expanded.add(v)
        if alt_rx.search(v):
            expanded.add(
                alt_rx.sub(
                    lambda m: " ".join(m.group(1) + part for part in m.group(2).split("|")),
                    v,
                )
            )
        if flag_rx.search(v):
            expanded.add(
                flag_rx.sub(
                    lambda m: " ".join("--" + part for part in m.group(1).split("|")),
                    v,
                )
            )
    return expanded


def test_no_tool_specific_identifiers_in_automatic_engine_ast():
    violations: list[str] = []
    for rel in AUTOMATIC_MODULES:
        path = ROOT / rel
        assert path.is_file(), f"Expected automatic engine module is missing: {rel}"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
        doc_ids = _docstring_node_ids(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in doc_ids:
                # Strip regex word-boundary escapes (\b, \B) before boundary-matching
                # so patterns like r"\bdownstream of genotyping\b" do not glue 'b' onto the word.
                lowered = re.sub(r"\\[bB]", " ", node.value).lower()
                candidates = _expand_regex_evasions(lowered)
                for token in sorted(FORBIDDEN_TOOL_TOKENS):
                    if any(re.search(rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9])", cand) for cand in candidates):
                        violations.append(f"{rel}:{node.lineno} contains tool-specific literal '{token}' in {node.value!r}")
                for pat in FORBIDDEN_ADHOC_PATTERNS:
                    p_low = pat.lower()
                    if any(re.search(rf"(?<![a-z0-9]){re.escape(p_low)}(?![a-z0-9])", cand) for cand in candidates):
                        violations.append(f"{rel}:{node.lineno} contains ad-hoc tool pattern '{pat}' in {node.value!r}")
            elif isinstance(node, ast.Name):
                lowered = node.id.lower()
                for token in sorted(FORBIDDEN_TOOL_TOKENS):
                    norm = token.replace("-", "_")
                    if norm in lowered:
                        violations.append(f"{rel}:{node.lineno} contains tool-specific identifier '{node.id}'")
    assert not violations, (
        "Tool-specific heuristics are strictly prohibited in automatic/assisted modules:\n  - "
        + "\n  - ".join(violations)
    )


def test_no_legacy_preparations_imported_in_automatic_engine():
    # Note: `fidelity.py` is the shared boundary validator that also verifies
    # standalone `strhub-prepared-environment/1` manual runs when `environment.source == "prepared"`,
    # whereas its `literal_profiles()` and every automatic discovery/remediation/runner module
    # must NEVER import `preparation` or `preparations`.
    non_manual_modules = tuple(m for m in AUTOMATIC_MODULES if m != "harness/fidelity.py")
    violations: list[str] = []
    for rel in non_manual_modules:
        path = ROOT / rel
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name in ("preparation", "preparations") or alias.name.startswith("preparations."):
                        violations.append(f"{rel}:{node.lineno} imports {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if mod in ("preparation", "preparations") or mod.startswith("preparations."):
                    violations.append(f"{rel}:{node.lineno} imports from {mod}")
    assert not violations, (
        "Automatic/assisted engine modules must never import hand-written preparations:\n  - "
        + "\n  - ".join(violations)
    )

    import sys
    if str(HARNESS) not in sys.path:
        sys.path.insert(0, str(HARNESS))
    import fidelity
    literal_names = {m.__name__ for m in fidelity.literal_profiles()}
    assert literal_names == {"source_install", "documented_install"}, (
        f"fidelity.literal_profiles() must never include manual preparations: {literal_names}"
    )


def test_upstream_checkout_mount_is_always_read_only_and_bounded():
    import sys
    sys.path.insert(0, str(HARNESS))
    import assisted_remediation

    assert assisted_remediation.MAX_ASSISTED_ATTEMPTS == 1, (
        "Assisted remediation must execute at most 1 deterministic pass per workflow run."
    )

    for rel in ("harness/engine/stages.py", "harness/assisted_remediation.py"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        # Every :/app mount must explicitly carry :ro
        mounts = re.findall(r":/app(?::[a-z]+)?", text)
        assert mounts, f"Expected explicit :/app:ro mount in {rel}"
        bad = [m for m in mounts if m != ":/app:ro"]
        assert not bad, f"Writable /app mount detected in {rel}: {bad}"


def test_a_brandless_read_modality_is_routed_only_by_the_dataset_registry(monkeypatch):
    """A documentation that states short or long reads and names no brand runs on
    the dataset the registry declares for that modality (`read_modality_defaults`):
    no automatic module maps a modality to a brand in code, and swapping the
    registry's long-read default moves the run with no code change."""
    brands, modalities = {"illumina", "ont", "pacbio"}, {"short", "long"}
    violations: list[str] = []
    for rel in AUTOMATIC_MODULES:
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"), filename=rel)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Dict):
                continue
            for k, v in zip(node.keys, node.values):
                if isinstance(k, ast.Constant) and isinstance(v, ast.Constant):
                    if (k.value in brands and v.value in modalities) or (k.value in modalities and v.value in brands):
                        violations.append(f"{rel}:{node.lineno} maps {k.value!r} -> {v.value!r} in code")
    assert not violations, "Read modality and brand are related only through datasets/index.json:\n  - " + \
        "\n  - ".join(violations)

    import assisted_remediation as ar
    import datasets as datasets_lib
    import detect_recipe as dr

    real = datasets_lib.load_index

    def long_reads_default_to_hifi() -> dict:
        index = real()
        index["read_modality_defaults"]["long"] = {"bam": "pacbio-hifi-bam-hg38"}
        return index

    monkeypatch.setattr(datasets_lib, "load_index", long_reads_default_to_hifi)
    r = dr.detect_input_type("# Tool\n\nDesigned for long reads.\n", [], command="tool --bam s.bam -o out.vcf")
    assert r["best"] == "pacbio-hifi-bam-hg38" and r["platform"] == "pacbio"
    assert r["platform_basis"] == "modality" and r["modality"] == "long"
    assert ar._modality_alternates({"input_type": r}, r["best"]) == ["ont-bam-hg38"]
