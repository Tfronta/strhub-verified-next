"""Paraphrase tests: equivalent wordings, and repositories the engine has never
seen, must reach the SAME decision as the wording a rule was first written
for. Each rule below is structural (what a command reads, writes and repeats;
what a sentence states), so renaming a subcommand, rephrasing a README line or
changing a file-naming convention must not change the outcome.

Covers:
  1. Paired-end mates are never collapsed; multi-sample lists are reduced only
     with documentary backing (and only identifier lists ride along).
  2. Cohort vs single-sample steps are told apart by structure, not names.
  3. Read modality (short/long) is read apart from platform brand; a stated
     modality with no brand runs on the dataset registry's default for it
     (short and long alike), retried on the registry's other datasets of that
     modality; only a repository that states neither stays undeclared.
  4. A number or a reference FASTA is never taken for a BAM.
  5. Alternate reference slices come from the dataset registry, are ordered by
     the repository's own catalog, and every count reported is the real one.
"""
from __future__ import annotations

import ast
import pathlib

import pytest

import assisted_remediation as ar
import datasets as datasets_lib
import detect_recipe as dr
import fidelity

ROOT = pathlib.Path(__file__).resolve().parents[2]
SHORT_BAM_CMD = "tool --bam sample.bam --ref ref.fa -o out.vcf"


def _input_type(sentence: str, command: str = SHORT_BAM_CMD) -> dict:
    return dr.detect_input_type(f"# Tool\n\n{sentence}\n", [], command=command)


# --- 1. paired-end mates and multi-sample lists ---------------------------------

@pytest.mark.parametrize("first,second", [
    ("x_R1_001.fastq.gz", "x_R2_001.fastq.gz"),   # Illumina bcl2fastq naming
    ("x_1.fq", "x_2.fq"),
    ("x.1.fastq", "x.2.fastq"),
    ("x_read1.fq.gz", "x_read2.fq.gz"),
    ("sample-R1.fastq", "sample-R2.fastq"),
    ("<reads1>", "<reads2>"),
])
def test_every_mate_naming_convention_is_a_pair(first, second):
    assert fidelity.has_paired_mates([first, second])


@pytest.mark.parametrize("first,second", [
    ("s11.fq", "s12.fq"),        # the index is part of a longer number
    ("s1.bam", "s2.bam"),        # a BAM holds both mates: two samples
    ("a_R1.fq", "b_R2.fq"),      # different stems
])
def test_two_samples_are_not_mistaken_for_mates(first, second):
    assert not fidelity.has_paired_mates([first, second])


@pytest.mark.parametrize("command", [
    "tool --fastqs x_R1_001.fastq,x_R2_001.fastq -o out",
    "tool --fastq x_1.fastq x_2.fastq -o out",
    "tool --in=x.1.fastq,x.2.fastq -o out",
])
def test_mates_are_never_collapsed_even_when_reduction_is_allowed(command):
    rw = fidelity.rewrite(command, "illumina-str-fastq", one_sample=True)
    assert "/data/in/sample.fastq" not in rw["command"]
    assert fidelity.MATES_LIMITATION in rw["limitations"]


def test_assisted_track_never_collapses_positional_mates_either():
    out, _, adjustments = ar._assisted_rewrite_command(
        "tool x_R1_001.fastq x_R2_001.fastq -o out", "illumina-str-fastq", None)
    assert "/data/in/sample.fastq" not in out
    assert not any(a["rule_id"] == "positional_reads_arg" for a in adjustments)
    # Two different samples are still a (declared) Track 2 reduction.
    out2, _, adjustments2 = ar._assisted_rewrite_command(
        "tool s1.fastq s3.fastq -o out", "illumina-str-fastq", None, allow_multi_collapse=True)
    assert "/data/in/sample.fastq" in out2
    assert any(a["rule_id"] == "positional_reads_arg" for a in adjustments2)


MULTI_CMD = "tool call --bams a.bam,b.bam,c.bam --ref ref.fa -o out.vcf"


@pytest.mark.parametrize("doc_line", [
    "--bams  One or more BAM/CRAM files, separated by commas.",
    "`--bams`: one or several alignment files, comma separated",
    "--bams FILE[,FILE...]  BAM files to genotype",
    "--bams <bam>[,...]  input alignments",
    "Usage: tool call --bams BAM [BAM ...]",
])
def test_every_wording_of_a_documented_read_list_backs_the_reduction(doc_line):
    hit = dr.detect_single_sample_bams(f"# T\n\n{doc_line}\n", command=MULTI_CMD)
    assert hit["allowed"] is True and hit["evidence_source"] == "README.md:L3"


@pytest.mark.parametrize("doc_line", [
    "--bams  the input BAM file",                         # one file, not a list
    "--ref  comma-separated list of reference FASTA files",  # a list, of something else
    "--ref FILE[,FILE...]  reference",
    "- `--bams`: comma-separated list of BAM files.",
    "`--bams` accepts multiple BAM files (comma-delimited).",
    "**--bams** Comma separated list of input BAM files",
    "This tool is fast.",
])
def test_lines_that_do_not_document_a_read_list_back_nothing(doc_line):
    assert dr.detect_single_sample_bams(f"# T\n\n{doc_line}\n", command=MULTI_CMD)["allowed"] is False


@pytest.mark.parametrize("doc_line", [
    "--samples  comma-separated list of sample IDs, in the same order as the BAM files",
    "--samples  comma-separated sample names, one per BAM file",
    "`--samples`: list of sample identifiers corresponding to each input BAM",
    "--samples  comma separated sample labels matching the order of --bams",
])
def test_every_wording_of_an_aligned_identifier_list_is_a_sample_list(doc_line):
    assert dr._paired_flag_doc_match("--samples", doc_line) == "sample_list"


@pytest.mark.parametrize("doc_line", [
    "--samples  comma-separated list of sexes, one per BAM file",
    "--samples  comma-separated list of coverages, in the same order as the BAM files",
    "--samples  sample names",                       # no alignment stated
])
def test_attribute_lists_and_unaligned_lists_never_ride_along(doc_line):
    assert dr._paired_flag_doc_match("--samples", doc_line) is None


def test_an_undocumented_multi_sample_list_is_never_reduced_silently():
    proposal = {"single_sample_bams": {"allowed": False}}
    rw = fidelity.rewrite(MULTI_CMD, "illumina-bam-hg38")
    assert "/data/in/input.bam" not in rw["command"]
    assert any("cardinality" in lim for lim in rw["limitations"])
    assert fidelity.documented_single_sample(proposal, MULTI_CMD) is False


# --- 2. cohort vs single-sample, by structure ----------------------------------

def _ranked(readme: str, prog: str) -> list[dict]:
    return dr.detect_commands(readme, [prog], executables=[prog])


@pytest.mark.parametrize("readme,prog,per_sample", [
    # A file-of-filenames aggregation listed before the per-sample step.
    ("# popcaller\n\n```bash\npopcaller aggregate --samples cohort.fofn --ref ref.fa -o cohort.tsv\n"
     "popcaller genotype --bam sample.bam --ref ref.fa -o sample.json\n```\n",
     "popcaller", "popcaller genotype"),
    # A joint step that consumes what the per-sample step writes (`--output-prefix calls/s1`).
    ("# reptool\n\n```bash\nreptool joint --profiles calls/s1.profile.json,calls/s2.profile.json --out joint.vcf\n"
     "reptool profile --reads s1.cram --reference ref.fa --output-prefix calls/s1\n```\n",
     "reptool", "reptool profile"),
    # A manifest-driven merge, named nothing like "merge".
    ("# combo\n\n```bash\ncombo combine --manifest samples.tsv --reference ref.fa --output-prefix all\n"
     "combo scan --reads sample.bam --reference ref.fa --output-prefix sample\n```\n",
     "combo", "combo scan"),
])
def test_unseen_repositories_rank_the_per_sample_read_step_first(readme, prog, per_sample):
    cmds = _ranked(readme, prog)
    assert cmds[0]["cmd"].startswith(per_sample)
    assert cmds[0]["cohort_cmd"] is False
    assert any(c["cohort_cmd"] for c in cmds[1:])


def test_a_single_sample_step_whose_name_sounds_like_a_cohort_step_is_not_one():
    # "outlier" was a fixed cohort word; the step reads one BAM, so it is per-sample.
    cmds = _ranked("# outliertool\n\n```bash\noutliertool outlier --bam sample.bam --ref ref.fa -o out.vcf\n```\n",
                   "outliertool")
    assert cmds[0]["cohort_cmd"] is False and cmds[0]["single_sample_reads"] is True


def test_one_read_slot_is_preferred_over_several_samples_in_one_invocation():
    readme = ("# multitool\n\n```bash\nmultitool call --bams a.bam,b.bam,c.bam --ref ref.fa -o out.vcf\n"
              "multitool call --bams sample.bam --ref ref.fa -o out.vcf\n```\n")
    assert _ranked(readme, "multitool")[0]["cmd"] == "multitool call --bams sample.bam --ref ref.fa -o out.vcf"
    # With no single-sample form documented, the multi-sample step is still the read step.
    only_multi = "# multitool\n\n```bash\nmultitool call --bams a.bam,b.bam,c.bam --ref ref.fa -o out.vcf\n```\n"
    assert _ranked(only_multi, "multitool")[0]["cmd"].startswith("multitool call --bams a.bam")


@pytest.mark.parametrize("command,count", [
    ("t -1 x_R1_001.fastq.gz -2 x_R2_001.fastq.gz -o o", 1),   # mates: one sample
    ("t --fastq a.fq,b.fq -o o", 2),
    ("t --bam s1.bam s2.bam -o o", 2),                          # BAM: no mates
    ("t --bam sample.bam -o o", 1),
])
def test_read_sample_count_counts_mates_once(command, count):
    assert dr.read_sample_count(command) == count


@pytest.mark.parametrize("intro", [
    "A suite for analyzing a collection of BAM files in case-control and outlier workflows.",
    "Finds novel repeat expansions across many genomes.",
    "Compares repeat profiles between groups of samples.",
])
def test_a_downstream_aggregation_command_is_cohort_however_the_readme_is_worded(intro):
    readme = (f"# DenovoLike\n\n{intro}\n\n```bash\n"
              "denovolike profile --reads sample.bam --reference ref.fa --output-prefix sample\n"
              "denovolike merge --reference ref.fa --manifest manifest.tsv --output-prefix dataset\n"
              "python3 scripts/compare.py --manifest manifest.tsv "
              "--multisample-profile dataset.multisample_profile.json --output out.tsv\n```\n")
    for cmd in ("denovolike merge --reference ref.fa --manifest manifest.tsv --output-prefix dataset",
                "python3 scripts/compare.py --manifest manifest.tsv "
                "--multisample-profile dataset.multisample_profile.json --output out.tsv"):
        r = dr.detect_input_type(readme, [], command=cmd)
        assert r["unsupported"] == {"kinds": ["cohort"], "platform": None}
    per_sample = dr.detect_input_type(
        readme, [], command="denovolike profile --reads sample.bam --reference ref.fa --output-prefix sample")
    assert per_sample["unsupported"] is None


@pytest.mark.parametrize("command,workflow", [
    ("tool --bam s.bam --genes refGene.txt -o out.vcf", {"outputs": set(), "read_step": True}),
    ("tool build --motifs motifs.txt --ref hg38.fa -o catalog.bed", {"outputs": set(), "read_step": False}),
    ("tandemtool -g refGene.txt microsat.txt alignments.maf", {"outputs": set(), "read_step": True}),
    ("cat x.sam | caller count reads.fofn model.cfg > out.tsv", {"outputs": set(), "read_step": True}),
])
def test_tables_beside_reads_or_alignments_are_not_cohort_manifests(command, workflow):
    assert dr._is_cohort_command(command, workflow) is False


# --- 3. read modality apart from brand ------------------------------------------

@pytest.mark.parametrize("sentence", [
    "Genotypes STRs from short (~150bp) reads.",
    "Input: aligned short (2x150bp) reads.",
    "Designed for reads of 100-250 bp.",
    "Works on 150 bp paired-end reads.",
    "Read length: 100-250 bp.",
    "Designed for short-read sequencing data.",
    "Built for short read WGS.",
])
def test_every_short_read_wording_selects_the_short_read_dataset_by_modality(sentence):
    r = _input_type(sentence)
    assert r["best"] == "illumina-bam-hg38"
    assert r["platform_how"] == "stated"
    assert r["platform_basis"] == "modality" and r["modality"] == "short"
    assert r["modality_evidence_source"] == "README.md:L3"


@pytest.mark.parametrize("sentence", [
    "Requires Illumina WGS BAM files.",
    "Runs on Illumina data.",
    "Expects Illumina reads aligned to hg38.",
    "Compatible with Illumina sequencing.",
])
def test_requirement_verbs_state_the_platform_brand(sentence):
    r = _input_type(sentence)
    assert r["best"] == "illumina-bam-hg38"
    assert r["platform_how"] == "stated" and r["platform_basis"] == "brand"


@pytest.mark.parametrize("sentence", [
    "Genotypes tandem repeats from long reads.",
    "Designed for long-read sequencing data.",
    "Works with long-read BAMs.",
])
def test_long_reads_without_a_platform_run_on_the_registry_long_read_default(sentence):
    r = _input_type(sentence)
    assert r["modality"] == "long" and r["platform_basis"] == "modality"
    assert r["platform_how"] == "stated"
    assert r["best"] == datasets_lib.modality_default("long", "bam") == "ont-bam-hg38"
    assert r["platform"] == datasets_lib.modality_platform("long")


@pytest.mark.parametrize("sentence,command,best", [
    ("Genotypes tandem repeats from long reads.", "tool --fastq reads.fq -o out.vcf", "ont-fastq"),
    ("Works on short (~150bp) reads.", "tool --fastq reads.fq -o out.vcf", "illumina-str-fastq"),
    ("Designed for long-read sequencing data.", SHORT_BAM_CMD, "ont-bam-hg38"),
    ("Designed for short-read sequencing data.", SHORT_BAM_CMD, "illumina-bam-hg38"),
])
def test_short_and_long_are_routed_symmetrically_by_the_registry(sentence, command, best):
    r = _input_type(sentence, command)
    assert r["best"] == best and r["platform_basis"] == "modality"
    kind = "fastq" if "fastq" in command else "bam"
    assert r["best"] == datasets_lib.modality_default(r["modality"], kind)


@pytest.mark.parametrize("sentence", [
    "Calls repeats from BAM files.",
    "Takes an aligned, indexed BAM.",
    "Profiles short tandem repeats in aligned reads.",
])
def test_neither_brand_nor_modality_stays_undeclared(sentence):
    r = _input_type(sentence)
    assert r["modality"] is None and r["platform"] is None and r["platform_how"] == "counted"
    proposal = {"input_type": r}
    assert ar._is_platform_undeclared(proposal, {"inputs": {}}, {}, "bam") is True


@pytest.mark.parametrize("readme_line,modality,best", [
    ("Annotates repeats from mapped long-read BAMs.", "long", "ont-bam-hg38"),
    ("A tool for genotyping repeats in long-read alignments.", "long", "ont-bam-hg38"),
    ("Built for paired-end short-read data.", "short", "illumina-bam-hg38"),
])
def test_the_readme_modality_stands_when_a_linked_doc_describes_the_input(readme_line, modality, best):
    # The README states what the tool is FOR; the input sentences live in a
    # linked document. The README's modality must not be lost with the switch.
    readme = f"# Tool\n\n{readme_line}\n\n```\ntool run -b sample.bam -o out.vcf\n```\n"
    docs = [{"path": "docs/usage.md", "origin": "linked",
             "text": "# Usage\n\nThe input is a coordinate-sorted BAM file.\n"}]
    r = dr.detect_input_type(readme, [], docs, "tool run -b sample.bam -o out.vcf", "README.md")
    assert r["modality"] == modality and r["platform_basis"] == "modality" and r["best"] == best
    assert r["statements_file"] == "docs/usage.md"
    assert any(p["evidence_source"] == "README.md:L3" for p in r["supported_platforms"])


def test_registered_long_read_alternates_are_the_other_platform_of_the_same_panel():
    brandless = {"input_type": {"platform_basis": "modality", "modality": "long"}}
    assert ar.retry_alternates(brandless, "ont-bam-hg38")[0] == "pacbio-hifi-bam-hg38"
    assert ar.retry_alternates(brandless, "ont-bam-hg38")[1:] == ["ont-bam-hg38-med"]
    assert ar._modality_alternates(brandless, "ont-bam-hg38-med") == ["pacbio-hifi-bam-hg38-med"]
    # FASTQ: no other registered long-read FASTQ, so nothing to retry on.
    assert ar._modality_alternates(brandless, "ont-fastq") == []
    # A brand the documentation names is never swapped for another platform.
    named = {"input_type": {"platform_basis": "brand", "modality": None}}
    assert ar._modality_alternates(named, "ont-bam-hg38") == []
    assert ar.retry_alternates(named, "ont-bam-hg38") == ["ont-bam-hg38-med"]
    # Short reads: the registry holds no short-read dataset of another platform.
    short = {"input_type": {"platform_basis": "modality", "modality": "short"}}
    assert ar._modality_alternates(short, "illumina-bam-hg38") == []


@pytest.mark.parametrize("sentence,platform,best", [
    ("Genotypes repeats from long reads (Oxford Nanopore).", "ont", "ont-bam-hg38"),
    ("Designed for PacBio HiFi long reads.", "pacbio", "pacbio-hifi-bam-hg38"),
])
def test_long_reads_with_a_named_platform_use_that_platform(sentence, platform, best):
    r = _input_type(sentence)
    assert r["platform"] == platform and r["best"] == best and r["platform_basis"] == "brand"


@pytest.mark.parametrize("sentence", [
    "Calls short tandem repeats from BAM files.",
    "Profiles short tandem repeats in aligned reads.",
])
def test_short_tandem_repeats_is_not_a_read_modality(sentence):
    r = _input_type(sentence)
    assert r["modality"] is None and r["platform"] is None


def test_a_current_long_read_statement_drops_a_historical_short_read_brand():
    readme = ("# Tool\n\nThe original method was initially designed for Illumina data.\n"
              "This version is tailored for long reads.\n")
    r = dr.detect_input_type(readme, [], command=SHORT_BAM_CMD)
    assert r["modality"] == "long" and r["platform_basis"] == "modality"
    assert r["platform"] == "ont" and r["best"] == "ont-bam-hg38"


def test_platform_undeclared_long_reads_need_an_explicit_user_selection_in_track_2():
    proposal = {"input_type": {"platform_how": "counted", "statements": {"inputs": [{"kind": "bam"}]}}}
    assert ar._is_platform_undeclared(proposal, {"inputs": {}}, {}, "bam") is True
    assert ar._resolve_override_input_type("long_reads", "bam") == "ont-bam-hg38"
    assert ar._resolve_override_input_type("short_reads", "fastq") == "illumina-str-fastq"
    fix = ar._platform_fix_text("long_reads")
    assert "Oxford Nanopore" in fix and "PacBio HiFi" in fix


# --- 4. what a command reads -----------------------------------------------------

@pytest.mark.parametrize("command,kind", [
    ("tool -b 32 -i x.fastq.gz -o out", "fastq"),           # -b is a batch size here
    ("tool --threads 8 -b 1000 --fastq s.fq", "fastq"),
    ("tool -i input.fq.gz -o aligned.bam", "fastq"),         # the BAM is written, not read
    ("aligner reads.fq > aligned.bam", "fastq"),
    ("tool --reads reads.fasta --reference ref.fa --output-prefix o", None),   # FASTA reads
    ("tool -b regions.bed --fastq x.fq", "fastq"),
    ("tool --batch-size 32 --bam sample.bam", "bam"),
    ("tool -b sample.bam -r loci.bed", "bam"),
    ("tool --reads sample --reference ref.fa", "bam"),       # reads next to the reference they align to
    ("tool --bams bam1,bam2 --samples S1,S2", "bam"),
])
def test_numbers_outputs_and_fasta_reads_are_never_taken_for_bam(command, kind):
    assert dr.kind_from_command(command) == kind


def test_the_assisted_track_reads_the_command_the_same_way():
    assert ar._detect_read_kind({}, {}, "tool -b 32 -i x.fastq.gz -o out") == "fastq"
    assert ar._detect_read_kind({}, {}, "tool --reads reads.fasta --reference ref.fa") is None


# --- 5. registry-declared alternate slices, honest counts ----------------------

def test_alternate_slices_come_from_the_dataset_registry():
    for base in ("illumina-bam-hg38", "ont-bam-hg38", "pacbio-hifi-bam-hg38"):
        alts = datasets_lib.slice_alternates(base)
        assert alts and all(datasets_lib.panel_of(a) == "medical" for a in alts)
    assert datasets_lib.slice_alternates("illumina-bam-hg38-med") == []
    assert datasets_lib.slice_alternates("illumina-bam-hg38-y") == []


def test_an_alternate_of_another_platform_or_format_is_refused(monkeypatch):
    index = datasets_lib.load_index()
    base = dict(index["datasets"]["illumina-bam-hg38"], slice_alternates=["ont-bam-hg38", "illumina-str-fastq"])
    patched = {**index, "datasets": {**index["datasets"], "illumina-bam-hg38": base}}
    monkeypatch.setattr(datasets_lib, "load_index", lambda: patched)
    assert datasets_lib.slice_alternates("illumina-bam-hg38") == []


def test_alternates_are_tried_in_order_of_the_repository_catalog_overlap(monkeypatch):
    monkeypatch.setattr(datasets_lib, "slice_alternates", lambda t: ["slice-a", "slice-b"])
    proposal = {"input_type": {"slice_overlaps": {"catalog_file": "data/loci.bed",
                                                   "overlaps": {"base": 0, "slice-a": 1, "slice-b": 12}}}}
    assert ar._ordered_slice_alternates(proposal, "base") == ["slice-b", "slice-a"]
    assert ar._ordered_slice_alternates({}, "base") == ["slice-a", "slice-b"]   # registry order
    assert "covers 12 loci" in ar._slice_choice_clause(proposal, "slice-b")


@pytest.mark.parametrize("io_passed,content_passed,loci,expected", [
    (True, False, 2, "recognized 2 loci of that panel; its output did not pass the content check"),
    (True, False, 0, "recognized 0 loci of that panel; its output did not pass the content check"),
    (False, False, None, "ran; its output did not pass the I/O check"),
    (True, True, 1, "recognized 1 locus of that panel."),
])
def test_the_fallback_states_what_the_default_slice_actually_showed(io_passed, content_passed, loci, expected):
    text = ar._slice_failure_text("illumina-bam-hg38", io_passed=io_passed, content_passed=content_passed, loci=loci)
    assert text.startswith("Execution on the forensic STR reference slice (`illumina-bam-hg38`)")
    assert expected in text
    if loci:
        assert "0 recognized" not in text and "recognized 0" not in text


def test_content_failure_never_plans_a_fallback():
    snap = ROOT / "harness" / "testdata" / "benchmark" / "hipstr"
    import authorization
    import propose_manifest as pm
    src = dr.load_snapshot(snap)
    proposal = dr.detect(dr.repo_slug(src["tree_resp"]["repo"]), src["tree_resp"]["ref"], src["tree_resp"],
                         src["readme"], src["readme_name"], extras=src)
    built = pm.build(proposal, "trial-hipstr-paraphrase", submitted_by="third_party")
    review = authorization.prepare_review(proposal, built["manifest"], built["limitations"],
                                          (built["manifest"].get("caveats") or {}).get("items") or [])
    plan = ar.plan_assisted_run(proposal, built["manifest"], review, installs_passed=True,
                                installs_attempted=True, runs_passed=True, io_passed=True,
                                content_passed=False, track1_loci=3)
    assert plan is None  # Content counts never trigger a second dataset.


def test_no_fallback_error_is_swallowed_silently():
    for rel in ("harness/assisted_remediation.py", "harness/engine/runner.py"):
        tree = ast.parse((ROOT / rel).read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler):
                broad = node.type is None or (isinstance(node.type, ast.Name) and node.type.id == "Exception")
                silent = all(isinstance(stmt, ast.Pass) for stmt in node.body)
                assert not (broad and silent), f"{rel}:{node.lineno} swallows every exception"


def test_the_runner_asks_the_registry_not_a_name_suffix():
    src = (ROOT / "harness" / "engine" / "runner.py").read_text()
    assert 'endswith("-med")' not in src
    src_ar = (ROOT / "harness" / "assisted_remediation.py").read_text()
    assert 'f"{input_type}-med"' not in src_ar and 'f"{effective_dataset}-med"' not in src_ar


# --- 6. repository documentation discovery and Setext headings -------------------

@pytest.mark.parametrize("readme_pointer,install_doc,usage_doc", [
    ("See INSTALL for build steps.", "INSTALL", "examples/README.md"),
    ("Please refer to BUILDING.txt before running.", "BUILDING.txt", "tutorial/quickstart.md"),
    ("Consult docs/setup.txt for compilation.", "docs/setup.txt", "Example/README.md"),
    ("Build details live in the repository tree.", "INSTALL.rst", "tutorials/usage.txt"),
    ("No hyperlink in this README.", "QUICKSTART", "guides/running.md"),
])
def test_standard_repo_docs_are_discovered_without_reading_vendor_or_data_tables(
    readme_pointer, install_doc, usage_doc
):
    paths = {
        "README.md",
        "Makefile",
        "requirements.txt",
        "CMakeLists.txt",
        "LICENSE",
        "CHANGELOG.md",
        install_doc,
        usage_doc,
        # Vendored dependency docs and tabular data files must never be read as tool docs:
        "htslib/INSTALL",
        "htslib/test/fastqs_README.txt",
        "third_party/libfoo-1.2.3/README.md",
        "vendor/helper/USAGE.md",
        "examples/materials/sample_list.txt",
        "Example/Materials/LocusTable.txt",
        "results/summary.md",
    }
    readme = f"FictionalCaller\n===============\nShort-read Illumina STR caller. {readme_pointer}\n"
    found, wiki = dr.linked_docs(readme, "fictional-org/fictionalcaller", paths)
    assert wiki == []
    assert install_doc in found
    assert usage_doc in found
    assert "README.md" not in found
    for excluded in (
        "Makefile",
        "requirements.txt",
        "CMakeLists.txt",
        "LICENSE",
        "CHANGELOG.md",
        "htslib/INSTALL",
        "htslib/test/fastqs_README.txt",
        "third_party/libfoo-1.2.3/README.md",
        "vendor/helper/USAGE.md",
        "examples/materials/sample_list.txt",
        "Example/Materials/LocusTable.txt",
        "results/summary.md",
    ):
        assert excluded not in found


@pytest.mark.parametrize("heading_block", [
    "Building\n========\n",
    "Installation\n------------\n",
    "**Compilation**\n",
    "## Setup\n",
])
def test_setext_and_indented_multi_file_docs_establish_procedure_without_forcing(heading_block):
    import authorization
    import documented_install as di
    import propose_manifest as pm

    slug = "fictional-org/ tandemc".replace(" ", "")
    ref = "a" * 40
    readme = (
        "tandemc\n"
        "=======\n"
        "Profiles repeats from Illumina BAM alignments on hg38.\n\n"
        "Building\n"
        "========\n"
        "See INSTALL for details.\n"
    )
    install_txt = (
        f"{heading_block}\n"
        "1) Compile bundled codec:\n\n"
        "    cd codec\n"
        "    make\n\n"
        "2) Compile main binary:\n\n"
        "    cd ..\n"
        "    make\n"
    )
    example_readme = (
        "Usage Guide\n"
        "===========\n\n"
        "Run the genotyper:\n\n"
        "    ./tandemc-1.x\n"
        "        --bam sample.bam\n"
        "        --fasta hg38.fa\n"
        "        --out calls.vcf\n"
    )
    file_map = {
        "README.md": readme,
        "INSTALL": install_txt,
        "Example/README.md": example_readme,
        "Makefile": "all:\n\tcc main.c -o tandemc\n",
        "codec/Makefile": "all:\n\tcc codec.c -c\n",
    }
    tree_paths = list(file_map.keys())
    doc_paths, _ = dr.linked_docs(readme, slug, set(tree_paths))
    assert doc_paths == ["INSTALL", "Example/README.md"]

    docs = [{"path": p, "origin": "repo", "text": file_map[p]} for p in doc_paths]
    tree_resp = {"tree": [{"path": p, "type": "blob"} for p in tree_paths]}
    proposal = dr.detect(
        slug, ref, tree_resp, readme, "README.md",
        extras={"docs": docs, "files": {"Makefile": file_map["Makefile"]}},
    )
    inst = di.discover(proposal)
    assert inst["ready"] is True
    assert [c["text"] for c in inst["commands"]] == ["cd codec", "make", "cd ..", "make"]
    assert all(c["file"] == "INSTALL" for c in inst["commands"])

    built = pm.build(proposal, "trial-tandemc", submitted_by="third_party")
    assert proposal["commands"] and proposal["commands"][0]["file"] == "Example/README.md"
    assert proposal["input_type"]["best"] == "illumina-bam-hg38"
    review = authorization.prepare_review(
        proposal, built["manifest"], built["limitations"],
        (built["manifest"].get("caveats") or {}).get("items") or [],
    )
    assert review["install_ready"] is True

    # Honest non-forcing check: if INSTALL instead writes `cd tandemc/codec` (assuming
    # parent of clone) without that directory existing inside the checkout, it stops
    # and cites INSTALL's exact line rather than claiming no install doc exists.
    broken_install = install_txt.replace("    cd codec\n", "    cd tandemc/codec\n")
    broken_proposal = dr.detect(
        slug, ref, tree_resp, readme, "README.md",
        extras={
            "docs": [{"path": "INSTALL", "origin": "repo", "text": broken_install}, docs[1]],
            "files": {"Makefile": file_map["Makefile"]},
        },
    )
    broken_inst = di.discover(broken_proposal)
    assert broken_inst["ready"] is False
    assert "INSTALL" in broken_inst["reason"] and "tandemc/codec" in broken_inst["reason"]

    # If both README.md and INSTALL document `make` in root, README.md wins without
    # concatenating INSTALL as a false duplicate; whereas two `make` blocks in the
    # same document and same directory are still refused as ambiguous alternatives.
    readme_with_make = "# tandemc\n## Build\n```sh\nmake\n```\n"
    both_proposal = dr.detect(
        slug, ref, tree_resp, readme_with_make, "README.md",
        extras={
            "docs": [{"path": "INSTALL", "origin": "repo", "text": "Building\n========\n\n    make\n"}],
            "files": {"Makefile": file_map["Makefile"]},
        },
    )
    both_inst = di.discover(both_proposal)
    assert both_inst["ready"] is True
    assert [c["text"] for c in both_inst["commands"]] == ["make"]

    ambig_readme = "# tandemc\n## Option A: Build\n```sh\nmake\n```\n## Option B: Install\n```sh\nmake\n```\n"
    ambig_proposal = dr.detect(
        slug, ref, tree_resp, ambig_readme, "README.md",
        extras={"docs": [], "files": {"Makefile": file_map["Makefile"]}},
    )
    ambig_inst = di.discover(ambig_proposal)
    assert ambig_inst["ready"] is False
    assert "More than one installation" in ambig_inst["reason"]
