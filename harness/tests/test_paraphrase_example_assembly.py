"""Paraphrase tests: a documented example on another reference assembly, at Level 2.

Every repository, option, file name and sentence here is invented: none is
copied from the case that motivated the rule, so the rule is shown to hold for
tools the engine has never seen.

The rule. Level 1 runs the documented command with the registered sample in
place of the example's reads, and refuses a command that names an assembly
other than the hg38 the registry's samples are aligned to. At Level 2, when
the documentation itself also names hg38/GRCh38 (and nowhere says it is not
supported), the files the example names for the other assembly are the
example's own data: reads, reference genome and regions file are replaced
together from the registry, and the replacement is a recorded adjustment.
It is still refused when anything that is not a read file keeps naming the
other assembly (an option value such as a build name) or when an example
genome or regions file would be left in the command, because reads, genome
and regions must all come from one assembly.
"""
from __future__ import annotations

import pytest

import assisted_remediation as ar
import authorization
import detect_recipe as dr
import fidelity
import propose_manifest as pm

LOCI_TABLE = "The loci file has one locus per line:\n\n| CHROM | START | END | MOTIF |\n|---|---|---|---|\n| chr4 | 100 | 160 | CAG |\n"


def _repo(name: str, intro: str, usage: str, notes: str, extra_tree: tuple[str, ...] = ()):
    readme = (f"# {name}\n\n{intro}\n\n## Installation\n\n```bash\npip install .\n```\n\n"
              f"## Usage\n\n```bash\n{usage}\n```\n\n{notes}\n")
    paths = ("README.md", "pyproject.toml", f"src/{name.lower()}/__init__.py", *extra_tree)
    tree = {"repo": f"https://github.com/example-org/{name}", "ref": "a" * 40,
            "tree": [{"path": p, "type": "blob", "size": 100} for p in paths], "truncated": False}
    prop = dr.detect(f"example-org/{name}", "a" * 40, tree, readme, "README.md")
    built = pm.build(prop, f"trial-{name.lower()}")
    prop["limitations"] = built["limitations"]
    rev = authorization.prepare_review(prop, built["manifest"], built["limitations"],
                                       (built["manifest"].get("caveats") or {}).get("items") or [])
    return prop, built["manifest"], rev


def _level2(prop, manifest, rev):
    plan = ar.plan_assisted_run(prop, manifest, rev, installs_passed=True, installs_attempted=True,
                                runs_passed=False, io_passed=False)
    code, reason = ar.explain_unassisted_reason(prop, manifest, rev, installs_passed=True,
                                                installs_attempted=True)
    return plan, code, reason


# --- the example's files are replaced together --------------------------------------

STATES_BOTH = [
    ("LoopScan",
     "Sizes tandem repeats in Oxford Nanopore long-read alignments (BAM).",
     "loopscan --bam path/to/demo/trio_child.hg19.bam --ref path/to/demo/hg19_chr4.fa "
     "--loci path/to/demo/hg19_targets.bed --out-dir scan_out",
     LOCI_TABLE + "\nAny human build works: the demo files are on hg19, and GRCh38 alignments are handled the same way.\n",
     "ont-bam-hg38"),
    ("TideCount",
     "Counts repeat units from PacBio HiFi reads aligned to a reference (BAM).",
     "tidecount -a path/to/bundle/sampleA.b37.bam -g path/to/bundle/human_b37.fasta "
     "-x path/to/bundle/repeats_b37.bed -o tide_calls.tsv",
     LOCI_TABLE + "\nWe ship a b37 bundle for the demo; hg38 inputs are supported as well.\n",
     "pacbio-hifi-bam-hg38"),
]


@pytest.mark.parametrize("name, intro, usage, notes, dataset", STATES_BOTH)
def test_an_example_on_another_assembly_runs_on_the_registry_data_when_hg38_is_stated(
        name, intro, usage, notes, dataset):
    prop, manifest, rev = _repo(name, intro, usage, notes)
    assert ar._hg38_stated(prop) is not None
    plan, _, _ = _level2(prop, manifest, rev)
    assert plan is not None and plan["input_type"] == dataset
    cmd = plan["unwrapped_run_cmd"]
    assert "/data/in/input.bam" in cmd and "/data/ref/hg38.fa" in cmd and "/data/in/regions.bed" in cmd
    assert not fidelity.OTHER_ASSEMBLY.search(cmd) and "path/to/" not in cmd
    assert plan["regions"] == "motif"
    (adj,) = [a for a in plan["adjustments"] if a["rule_id"] == "example_on_another_assembly"]
    assert "another reference assembly" in adj["what_failed_strict"]
    assert "README.md:L" in adj["adjustment_applied"]
    assert "reference genome (`/data/ref/hg38.fa`)" in adj["adjustment_applied"]
    assert "GRCh38/hg38" in adj["author_fix"]
    # The run stages the genome the rewritten command reads.
    assert (ar.needs_reference_genome(prop, manifest) or {}).get("mount_path") == "/data/ref/hg38.fa"


@pytest.mark.parametrize("name, intro, usage, notes, dataset", STATES_BOTH)
def test_level1_still_refuses_the_example_on_another_assembly(name, intro, usage, notes, dataset):
    prop, manifest, _ = _repo(name, intro, usage, notes)
    # Run 1 keeps the documented command: no file is replaced.
    assert "path/to/" in manifest["run"]["cmd"] and "/data/ref/" not in manifest["run"]["cmd"]
    assert fidelity.ASSEMBLY_LIMITATION in fidelity.rewrite(usage, dataset)["limitations"]


# --- what still stops it ----------------------------------------------------------------

def test_documentation_that_names_only_the_other_assembly_is_not_enough():
    prop, manifest, rev = _repo(
        "RepeatLens", "Measures repeat expansions in Oxford Nanopore long-read alignments (BAM).",
        "repeatlens --bam path/to/demo/x.hg19.bam --ref path/to/demo/hg19.fa --loci path/to/demo/hg19_loci.bed -o out.tsv",
        LOCI_TABLE + "\nAll demo files use hg19 coordinates.\n")
    assert ar._hg38_stated(prop) is None
    plan, code, _ = _level2(prop, manifest, rev)
    assert plan is None and code == "assembly_mismatch"


def test_documentation_that_says_hg38_is_not_supported_stops_it():
    prop, manifest, rev = _repo(
        "MotifMeter", "Genotypes STRs from Oxford Nanopore long-read alignments (BAM).",
        "motifmeter --bam path/to/demo/x.b37.bam --ref path/to/demo/b37.fa --loci path/to/demo/b37.bed -o out.tsv",
        LOCI_TABLE + "\nGRCh38 is not supported yet; use b37.\n")
    assert ar._hg38_stated(prop) is None
    plan, code, _ = _level2(prop, manifest, rev)
    assert plan is None and code == "assembly_mismatch"


def test_an_option_value_that_names_the_other_assembly_stops_it():
    # The build is a setting, not a file the registry can replace.
    prop, manifest, rev = _repo(
        "StutterFix", "Calls STR alleles in Oxford Nanopore long-read alignments (BAM).",
        "stutterfix --bam path/to/demo/x.hg19.bam --ref path/to/demo/hg19.fa --loci path/to/demo/hg19.bed "
        "--build hg19 -o out.tsv",
        LOCI_TABLE + "\nBoth hg19 and hg38 are accepted via --build.\n")
    plan, code, _ = _level2(prop, manifest, rev)
    assert plan is None and code == "assembly_mismatch"


def test_an_example_genome_strhub_cannot_mount_stops_it_even_unnamed():
    # The genome is the other assembly's whatever it is called; reads and
    # regions alone from the registry would not match it.
    prop, manifest, rev = _repo(
        "PeriodPeek", "Estimates repeat lengths from Oxford Nanopore long-read alignments (BAM).",
        "periodpeek --bam path/to/demo/x.hg19.bam --ref path/to/demo/genome.2bit --loci path/to/demo/hg19_sites.bed -o out.tsv",
        LOCI_TABLE + "\nThe demo is on hg19; GRCh38 data work too.\n")
    plan, code, _ = _level2(prop, manifest, rev)
    assert plan is None and code == "assembly_mismatch"


def test_without_a_documented_regions_layout_the_example_bed_cannot_be_replaced():
    prop, manifest, rev = _repo(
        "LociLoop", "Genotypes tandem repeats in Oxford Nanopore long-read alignments (BAM).",
        "lociloop --bam path/to/demo/x.hg19.bam --ref path/to/demo/hg19.fa --loci path/to/demo/hg19.bed -o out.tsv",
        "The demo is on hg19; GRCh38 data work too.\n")
    plan, code, _ = _level2(prop, manifest, rev)
    assert plan is None and code == "assembly_mismatch"


@pytest.mark.parametrize("command", [
    "tool --reads x.hg19.bam --fasta hg19.fa --catalog sites.bed -o out.vcf",
    "tool --reads x.bam --fasta genome.fa --sites b37_sites.bed --assembly GRCh37 -o out.vcf",
])
def test_the_relaxed_rewrite_refuses_when_example_data_or_a_name_is_left(command):
    r = fidelity.rewrite(command, "illumina-bam-hg38", example_assembly=True)
    assert fidelity.ASSEMBLY_LIMITATION in r["limitations"]
    assert r["command"] == command and not r["substitutions"]


def test_the_relaxed_rewrite_replaces_reads_genome_and_regions_together():
    r = fidelity.rewrite("tool --reads x.hg19.bam --fasta hg19.fa --catalog sites_hg19.bed -o out.vcf",
                         "illumina-bam-hg38", regions="bed4", example_assembly=True)
    assert r["command"] == ("tool --reads /data/in/input.bam --fasta /data/ref/hg38.fa "
                            "--catalog /data/in/regions.bed -o out.vcf")
    assert {s["role"] for s in r["substitutions"]} == {"read_path", "reference_path", "regions_path"}
