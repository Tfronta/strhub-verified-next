"""Paraphrase tests for commands that must not run, and for what a report says
about a command that did not.

Every repository, option letter, file name and sentence here is invented: none
is copied from the case that motivated a rule, so each rule is shown to hold
for tools the engine has never seen.

Covers:
  1. One placeholder criterion for Levels 1 and 2: a command that still carries
     a value to fill in (`<...>`, `path/to/...`, a symbolic name, a value after
     a configuration option that names no file) is never launched, and the
     reason names the values.
  2. A short option with no stated role gets one from the extension of the
     file it is given (`.bed` -> regions, `.fa`/`.fasta`/`.fna` -> reference),
     and an option definition written as a prose sentence is read.
  3. A command stopped before it ran neither "failed" nor "timed out": the
     verdict's blockers, the conclusion and the dataset wording say it was
     installed and not run.
  4. "could not open <file> for reading" is one diagnosis whatever program
     printed it, and is not confused with a shared library or a display.
"""
from __future__ import annotations

import pytest

import assisted_remediation as ar
import authorization
import certificate_text as ct
import detect_recipe as dr
import diagnose_log
import fidelity
import propose_manifest as pm
import verdict
from procedure_context import decide


# --- 1. one placeholder criterion for every level -------------------------------------

@pytest.mark.parametrize("command, expected", [
    ("strtally --cfg myConf --in reads.bam", ["myConf"]),
    ("strtally -p settingsFile -o out.txt", ["settingsFile"]),
    ("strtally -i inputPath -o out", ["inputPath"]),
    ("strtally --config profile -o out", ["profile"]),
    ("strtally <sample.bam> -o out", ["<sample.bam>"]),
    ("strtally --reads path/to/run1.fq --out x", ["path/to/run1.fq"]),
])
def test_values_left_to_fill_in_are_named(command, expected):
    assert fidelity.unresolved_placeholders(command) == expected


@pytest.mark.parametrize("command", [
    "strtally -c settings.yaml -o out",
    "strtally --threads 4 -o out",
    "strtally -c run.cfg --mode fast",
    "strtally /data/in/input.bam --out calls.vcf",
])
def test_concrete_values_are_not_placeholders(command):
    assert fidelity.unresolved_placeholders(command) == []


def test_a_config_value_the_commit_ships_is_not_a_placeholder():
    assert fidelity.unresolved_placeholders("strtally --config profile -o out",
                                            tree_paths=["profile", "README.md"]) == []


def _level2(name: str, intro: str, usage: str, *, installs_passed: bool = False):
    """Detect, propose and review an invented repository whose README has no
    copyable installation block (so Level 1 stops before installing and
    Level 2 is what would install and run it)."""
    readme = (f"# {name}\n\n{intro}\n\n## Installation\n\nBuild it with the bundled Makefile.\n\n"
              f"## Usage\n\n```bash\n{usage}\n```\n")
    tree = {"repo": f"https://github.com/example-org/{name}", "ref": "e" * 40,
            "tree": [{"path": "README.md", "type": "blob", "size": len(readme)},
                     {"path": "Makefile", "type": "blob", "size": 40},
                     {"path": "src/main.c", "type": "blob", "size": 400}],
            "truncated": False}
    prop = dr.detect(f"example-org/{name}", "e" * 40, tree, readme, "README.md")
    built = pm.build(prop, f"trial-{name.lower()}")
    prop["limitations"] = built["limitations"]
    rev = authorization.prepare_review(prop, built["manifest"], built["limitations"],
                                       (built["manifest"].get("caveats") or {}).get("items") or [])
    plan = ar.plan_assisted_run(prop, built["manifest"], rev, installs_passed=installs_passed,
                                installs_attempted=installs_passed, runs_passed=False, io_passed=False)
    code, reason = ar.explain_unassisted_reason(prop, built["manifest"], rev,
                                                installs_passed=installs_passed,
                                                installs_attempted=installs_passed)
    return plan, code, reason


@pytest.mark.parametrize("name, intro, usage, token", [
    ("LociTally", "Genotypes forensic STR markers from Illumina single-end reads in FASTQ format.",
     "locitally -k panelFile reads.fastq > alleles.txt", "panelFile"),
    ("AmpliCount", "Counts STR amplicon alleles from Illumina FASTQ reads.",
     "amplicount -s settingsPath sample.fastq > counts.tsv", "settingsPath"),
    ("RepeatSieve", "Calls tandem repeats from Oxford Nanopore long-read alignments (BAM).",
     "repeatsieve --cfg myConf sample.bam > calls.txt", "myConf"),
])
def test_level2_never_launches_a_command_that_still_has_a_value_to_fill_in(name, intro, usage, token):
    # Before Level 2 shared Level 1's criterion it launched each of these with
    # the symbolic value as a literal argument, and reported the tool failing.
    plan, code, reason = _level2(name, intro, usage)
    assert plan is None
    assert code == "unresolved_placeholders"
    assert f"`{token}`" in reason


def test_the_reason_given_is_the_check_that_stopped_the_plan_first():
    # A command naming another assembly is refused before its placeholders are
    # looked at (the rewrite stops there), so that is the reason reported.
    plan, code, reason = _level2(
        "ExpanSense", "Sizes repeat expansions from Oxford Nanopore long-read alignments (BAM).",
        "expansense -m path/to/reads.bam -y path/to/hg19.fa -o out.vcf", installs_passed=True)
    assert plan is None
    assert code == "assembly_mismatch"


# --- 2. option roles from extensions and prose definitions --------------------------

@pytest.mark.parametrize("flag, value, role", [
    ("-x", "loci/targets.bed", "regions"),
    ("-k", "panel.bed.gz", "regions"),
    ("-x", "'sites.bed'", "regions"),
    ("-b", "<regions.bed>", "regions"),
    ("-y", "assembly/genome.fna", "reference"),
    ("-q", "REF.FASTA.GZ", "reference"),
    ("-w", "chr21.fa", "reference"),
])
def test_a_short_option_with_no_stated_role_takes_its_file_extension_role(flag, value, role):
    assert fidelity.value_role(flag, value) == role


@pytest.mark.parametrize("flag, value", [
    ("-i", "reads.fasta"),      # an input option in any format: FASTA reads are reads
    ("--input", "reads.fa"),
    ("-b", "sample.bam"),
    ("-z", "notes.txt"),
    ("sample.bam", "x.bed"),    # not an option at all
])
def test_reads_and_other_files_take_no_role_from_their_extension(flag, value):
    assert fidelity.value_role(flag, value) is None


def test_a_role_the_documentation_states_wins_over_the_extension():
    assert fidelity.value_role("-x", "sites.bed", {"-x": "output"}) == "output"


def test_a_bed_after_a_read_option_is_not_bound_as_reads():
    rw = fidelity.rewrite("strtally -i reads.bam -b targets.bed -y genome.fna -o out.vcf",
                          "illumina-bam-hg38")
    assert rw["command"].startswith("strtally -i /data/in/input.bam -b targets.bed ")
    assert "-y /data/ref/hg38.fa" in rw["command"]
    assert [b["original"] for b in rw["read_bindings"]] == ["reads.bam"]


@pytest.mark.parametrize("line, flag, role", [
    ("`-y` points to the genome FASTA file used for alignment", "-y", "reference"),
    ("* __-w__ gives the reference genome file in FASTA format", "-w", "reference"),
    ("1. `--sink DIR` is the destination folder for results", "--sink", "output"),
    ("- **-k** names the target loci BED file", "-k", "regions"),
])
def test_an_option_defined_in_a_prose_sentence(line, flag, role):
    found = [(name, r) for _, name, r, _ in dr._option_definitions(line)]
    assert found == [(flag, role)]


@pytest.mark.parametrize("line", [
    "- `-t` sets the number of threads",
    "`-m`, `--min-depth` minimum read depth threshold",
    "Use `-q` to be quiet.",
])
def test_a_prose_sentence_about_a_setting_gives_no_role(line):
    assert list(dr._option_definitions(line)) == []


# --- 3. a command stopped before it ran ----------------------------------------------

G_INSTALLED = {"available": True, "installs": True, "runs": False, "io": False, "content": False}
PROPOSAL_OK = {"schema": "strhub-verified/recipe-proposal/1", "readme": {"gaps": [], "sufficient_to_attempt": True}}


@pytest.mark.parametrize("limitation", ["documented_file_missing", "input_type_guessed"])
def test_a_command_stopped_before_running_has_no_run_failure_blocker(limitation):
    v = decide(G_INSTALLED, recipe_proposal={**PROPOSAL_OK, "limitations": [limitation]})
    assert v["code"] == "undetermined" and v["failure_phase"] == "pre_execution"
    codes = [b["code"] for b in v["blockers"]]
    assert not {"run_failed", "run_stopped", "no_output"} & set(codes)


def test_a_proposed_command_the_tool_rejected_did_run_and_says_so():
    # Undetermined too, but after a run: its log is in the report.
    v = decide(G_INSTALLED, {"external": [{"id": "bad_option"}]}, recipe_proposal=PROPOSAL_OK)
    assert v["code"] == "undetermined"
    assert "run_failed" in [b["code"] for b in v["blockers"]]


def test_blockers_for_says_nothing_about_a_run_that_did_not_happen():
    assert verdict.blockers_for(G_INSTALLED, [], [], {"run_timeout"}, executed=False) == []
    ran = verdict.blockers_for(G_INSTALLED, [], [], {"run_timeout"}, executed=True)
    assert [b["code"] for b in ran] == ["run_stopped"]


def _hybrid_cfg(**over):
    cfg = {
        "tool_name": "PanelTally",
        "gates": dict(G_INSTALLED),
        "verdict": {"code": "undetermined", "basis": "recipe"},
        "run_step_outcome": "skipped",
        "assisted_run": {"attempted": False, "evaluated": True, "passed": False},
        "execution_finding_established": False,
    }
    cfg.update(over)
    return cfg


def test_installed_and_not_run_is_said_as_such_not_as_missing_setup():
    cfg = _hybrid_cfg()
    assert ct.documented_run_executed(cfg) is False
    assert ct.any_run_executed(cfg) is False
    items = dict(ct.plain_conclusion_items_for(cfg))
    works = items["Does the software work?"]
    assert "installed properly" in works and "was not run" in works
    assert "could not establish a complete executable procedure" not in works
    assert "stopped with an error" not in works
    assert items["What data was it tested on?"].startswith("No biological samples were processed")


def test_the_dataset_is_selected_not_supplied_when_the_command_did_not_run():
    label, text = ct.test_data_item(_hybrid_cfg(), "an invented reference slice")
    assert label == "Reference dataset selected (not executed)"
    assert "not processed" in text and "stopped before running" in text


@pytest.mark.parametrize("over", [
    {"run_step_outcome": None, "verdict": {"code": "fails", "basis": "gates"}},
    {"run_step_outcome": None, "diagnostics": {"external": [{"id": "bad_option"}]}},
    {"run_step_outcome": "failure", "verdict": {"code": "fails", "basis": "gates"}},
    {"run_step_outcome": "fail"},   # the step ran, though no review established the finding
    {"assisted_run": {"attempted": True, "passed": False, "gates": {"installs": True},
                      "execution_trace": {"run": {"executed": True, "exit_code": 17, "passed": False}}}},
])
def test_a_command_that_did_run_is_still_reported_as_run(over):
    cfg = _hybrid_cfg(**over)
    assert ct.any_run_executed(cfg) is True
    label, _ = ct.test_data_item(cfg, "an invented reference slice")
    assert "not executed" not in label


def test_not_installed_keeps_its_own_wording():
    cfg = _hybrid_cfg(gates={"available": True, "installs": False, "runs": False, "io": False, "content": False})
    works = dict(ct.plain_conclusion_items_for(cfg))["Does the software work?"]
    assert "could not establish a complete executable procedure" in works


# --- 4. a file the program could not open ------------------------------------------

@pytest.mark.parametrize("line, name", [
    ("Failed to open sample_reads for reading", "sample_reads"),
    ("ERROR: can't open regions.txt: No such file or directory", "regions.txt"),
    ("[E::open_input] Failed to open file \"genome.fa\" : No such file or directory", "genome.fa"),
    ("fatal: could not open data/panel.json for writing", "data/panel.json"),
    ("Unable to open input file markerSheet for reading", "markerSheet"),
])
def test_a_file_the_program_could_not_open_is_named(line, name):
    issues = diagnose_log.diagnose(line)
    assert [i["id"] for i in issues] == ["cannot_open"]
    assert name in issues[0]["title"]


@pytest.mark.parametrize("line", [
    "error while loading shared libraries: libfoo.so.2: cannot open shared object file: No such file or directory",
    "Error: cannot open display: :0",
    "opening the file now for reading",
])
def test_other_open_failures_are_not_a_missing_input(line):
    assert "cannot_open" not in [i["id"] for i in diagnose_log.diagnose(line)]


def test_the_certificate_limitations_say_no_data_was_processed_when_nothing_ran():
    report = {"gates": dict(G_INSTALLED), "level": "installs",
              "verdict": {"code": "undetermined", "basis": "recipe", "title": "Could not be determined",
                          "reason": "An invented reason."},
              "run": {"step_outcome": "skipped"},
              "assisted_run": {"attempted": False, "evaluated": True, "passed": False}}
    cfg = {**_hybrid_cfg(), "tool_display": "PanelTally 2.1", "stats": {}, "declared_format": "TSV",
           "dataset": {"name": "an invented reference slice"}, "repo_test_data": {}}
    cert = ct.certificate_for(report, cfg)
    assert any("No sequencing data were processed" in item for item in cert["limitations"])
    ran = ct.certificate_for({**report, "verdict": {**report["verdict"], "code": "fails", "basis": "gates"},
                              "run": {"step_outcome": "failure"}},
                             {**cfg, "run_step_outcome": "failure",
                              "verdict": {"code": "fails", "basis": "gates"}})
    assert not any("No sequencing data were processed" in item for item in ran["limitations"])


@pytest.mark.parametrize("repo_name, conda_file, script_name, usage_cmd", [
    ("MotifPulse", "conda_deps.yaml", "motifpulse.py",
     "python motifpulse.py call --bam <sample.bam> --kit <kit.cfg> --out calls.tsv"),
    ("RepeatGauge", "deps_env.yml", "repeatgauge.py",
     "python repeatgauge.py scan --reads path/to/reads.bam --panel path/to/panel.cfg --out calls.tsv"),
])
def test_nondefault_conda_yaml_reports_command_blocker_not_missing_installer(
        repo_name, conda_file, script_name, usage_cmd):
    readme = (
        f"# {repo_name}\n\n"
        "Profiles tandem repeats from Oxford Nanopore long-read alignments (BAM).\n\n"
        f"Dependencies are listed in `{conda_file}`.\n\n"
        "## Usage\n\n"
        f"```bash\n{usage_cmd}\n```\n"
    )
    paths = ("README.md", conda_file, script_name)
    tree = {
        "repo": f"https://github.com/example-org/{repo_name}",
        "ref": "b" * 40,
        "tree": [{"path": p, "type": "blob", "size": 120} for p in paths],
        "truncated": False,
    }
    extras = {"upstream_files": {conda_file: "name: pulse_env\ndependencies:\n  - python=3.10\n  - pysam\n"}}
    prop = dr.detect(f"example-org/{repo_name}", "b" * 40, tree, readme, "README.md", extras=extras)
    built = pm.build(prop, f"trial-{repo_name.lower()}")
    prop["limitations"] = built["limitations"]
    rev = authorization.prepare_review(
        prop, built["manifest"], built["limitations"],
        (built["manifest"].get("caveats") or {}).get("items") or [],
    )
    assert not rev.get("install_ready")
    assert ar._proposed_conda_file(prop, set(paths)) == conda_file
    plan = ar.plan_assisted_run(
        prop, built["manifest"], rev,
        installs_passed=False, installs_attempted=False, runs_passed=False, io_passed=False,
    )
    assert plan is None
    code, reason = ar.explain_unassisted_reason(
        prop, built["manifest"], rev,
        installs_passed=False, installs_attempted=False,
    )
    assert code == "unresolved_placeholders"
    assert code != "no_standard_installer"
    assert "still carries values to fill in" in reason


def test_preferred_output_files_prioritizes_verified_content_table_over_auxiliary_glob_match(tmp_path):
    import report as report_mod

    out_dir = tmp_path / "out_ext"
    aux_dir = out_dir / "run_out" / "details" / "chr19"
    aux_dir.mkdir(parents=True)
    aux_file = aux_dir / "chr19_100_200.phased_reads.txt"
    aux_file.write_text("read_id\tallele\nr1\t12\n")
    summary_file = out_dir / "run_out" / "sample.summary_calls.tsv"
    summary_file.write_text("#locus\tallele1\tallele2\nCSF1PO\t10\t12\nTH01\t6\t9\n")

    io_detail = {"outputs": [{"path": "**/*.t[sx][vt]", "resolved": "run_out/details/chr19/chr19_100_200.phased_reads.txt"}]}
    content_detail = {
        "outputs": [{
            "resolved": "run_out/sample.summary_calls.tsv",
            "passed": True,
            "stats": {"rows": 2, "distinct_str_loci": 2},
        }],
    }
    pref = report_mod._preferred_output_files(content_detail, io_detail)
    assert pref[0] == "run_out/sample.summary_calls.tsv"
    prev = report_mod.build_output_preview(out_dir, pref, leg="assisted")
    assert prev is not None
    assert prev["file"] == "run_out/sample.summary_calls.tsv"
    assert "CSF1PO" in "\n".join(prev["lines"])


@pytest.mark.parametrize("readme_body, expected_line", [
    (
        "# LocusCaller\n\n"
        "## Options\n"
        "- `-i BAM`: aligned reads in BAM format.\n"
        "- `-b BED`: target repeat coordinates, a tab-delimited text file in BED format.\n"
        "- `-o PREFIX`: output prefix.\n\n"
        "## Output\n"
        "Writes `<PREFIX>.calls.tsv`, a tab-delimited summary table of repeat alleles.\n",
        9,
    ),
    (
        "# RepeatMeasure\n\n"
        "### Arguments\n"
        "`--regions FILE`  A tab-separated file in BED format listing repeat intervals.\n"
        "`--out-prefix P`  Writes tab-separated genotype summary table (`P.tsv`).\n",
        5,
    ),
])
def test_detect_output_does_not_cite_bed_input_option_as_tsv_output_evidence(readme_body, expected_line):
    cmds = [{"cmd": "python3 caller.py -i sample.bam -b loci.bed -o out/sample", "line": 20, "file": "README.md"}]
    res = dr.detect_output(readme_body, cmds, docs=[], readme_name="README.md")
    assert res["format"] == "tsv"
    assert res["evidence_source"] == f"README.md:L{expected_line}"


@pytest.mark.parametrize("fetch_cmd, run_cmd", [
    (
        "wget https://example.org/downloads/demo_bundle_v1.tar.gz\ntar -xzf demo_bundle_v1.tar.gz",
        "python3 repeat_tool.py -i path/to/demo_bundle_v1/reads.bam -r path/to/demo_bundle_v1/GRCh37.fa -b path/to/demo_bundle_v1/loci.bed -o out_dir/sample",
    ),
    (
        "curl -L -O https://zenodo.org/records/99999/files/quickstart_pack.tgz\ntar -xzf quickstart_pack.tgz",
        "python3 repeat_tool.py -i quickstart_pack/ont.bam -r quickstart_pack/hg19.fasta -b quickstart_pack/repeats.bed -o results_sub/test1",
    ),
])
def test_external_download_blocker_step1_installed_and_stage2_clean_readme_snippet(fetch_cmd, run_cmd):
    readme = (
        "# RepeatTool\n\n"
        "Quantifies tandem repeats from Oxford Nanopore long-read BAM alignments. "
        "Works with GRCh38/hg38 or any user-supplied reference genome FASTA.\n\n"
        "## Installation\n\n"
        "```bash\n"
        "conda env create -f environment.yml\n"
        "conda activate rtool\n"
        "```\n\n"
        "## Options\n"
        "- `-i`: input BAM file.\n"
        "- `-r`: reference genome FASTA.\n"
        "- `-b`: repeat regions BED file.\n"
        "- `-o`: output prefix.\n\n"
        "### Repeat regions BED format\n"
        "| Col | Field |\n"
        "| --- | --- |\n"
        "| 1 | chromosome |\n"
        "| 2 | start coordinate (0-based) |\n"
        "| 3 | end coordinate |\n"
        "| 4 | repeat unit motif |\n\n"
        "## Quick start example\n\n"
        f"```bash\n{fetch_cmd}\n{run_cmd}\n```\n\n"
        "## Output\n"
        "Writes `<prefix>.summary.tsv` with repeat counts.\n"
    )
    paths = ("README.md", "environment.yml", "repeat_tool.py")
    tree = {
        "repo": "https://github.com/example-org/RepeatTool",
        "ref": "c" * 40,
        "tree": [{"path": p, "type": "blob", "size": 200} for p in paths],
        "truncated": False,
    }
    extras = {"upstream_files": {"environment.yml": "name: rtool\ndependencies:\n  - python=3.10\n  - pysam\n"}}
    prop = dr.detect("example-org/RepeatTool", "c" * 40, tree, readme, "README.md", extras=extras)
    built = pm.build(prop, "trial-repeattool")
    prop["limitations"] = built["limitations"]
    rev = authorization.prepare_review(
        prop, built["manifest"], built["limitations"],
        (built["manifest"].get("caveats") or {}).get("items") or [],
    )
    v = verdict.decide(G_INSTALLED, recipe_proposal=prop, procedure=rev, manifest=built["manifest"])
    assert v["code"] == "undetermined"
    blocker_codes = [b["code"] for b in v["blockers"]]
    assert "documented_external_download" in blocker_codes
    assert "documented_file_missing" not in blocker_codes

    s1 = ct.step1_says({"gates": dict(G_INSTALLED), "verdict": v, "procedure_review": rev})
    assert s1["code"] == "cannot_tell"
    assert "Nothing was executed" not in s1["body"]
    assert "installation" in s1["headline"].lower()

    plan = ar.plan_assisted_run(
        prop, built["manifest"], rev,
        installs_passed=True, installs_attempted=True, runs_passed=False, io_passed=False,
    )
    assert plan is not None
    rule_ids = [a["rule_id"] for a in plan["adjustments"]]
    assert "example_on_another_assembly" in rule_ids
    assert "missing_output_parent_dir" not in rule_ids
    assert plan["mkdir_dirs"] == []
    assert "GRCh37" not in plan["readme_suggestion"]
    assert "hg19" not in plan["readme_suggestion"]
    assert "sample.bam" in plan["readme_suggestion"]
    assert "hg38.fa" in plan["readme_suggestion"]
    assert "regions.bed" in plan["readme_suggestion"]


def test_install_wget_does_not_masquerade_as_external_example_download():
    readme = (
        "# NativeCaller\n\n"
        "Calls tandem repeats from Illumina short-read BAM files.\n\n"
        "## Installation\n\n"
        "```bash\n"
        "wget https://example.org/releases/htslib-1.19.tar.bz2\n"
        "make\n"
        "```\n\n"
        "## Usage\n\n"
        "```bash\n"
        "./native_caller --bam sample.bam --ref hg38.fa --catalog custom_panel.json --out calls.vcf\n"
        "```\n"
    )
    tree = {
        "repo": "https://github.com/example-org/NativeCaller",
        "ref": "d" * 40,
        "tree": [{"path": "README.md", "type": "blob", "size": 200}, {"path": "Makefile", "type": "blob", "size": 80}],
        "truncated": False,
    }
    prop = dr.detect("example-org/NativeCaller", "d" * 40, tree, readme, "README.md")
    assert verdict._documents_external_data_download(prop) is False


def test_shell_redirection_into_untracked_subdir_still_precreates_parent_dir():
    dirs = ar._shell_redirect_parent_dirs("./caller --bam /data/in/input.bam > nested_results/calls.vcf")
    assert dirs == ["nested_results"]


@pytest.mark.parametrize("native_manifest, install_doc", [
    ("kmercall.nimble", "curl https://example.org/nim-init.sh -sSf > init.sh && sh init.sh\nnimble install"),
    ("Cargo.toml", "curl https://sh.rustup.rs -sSf | sh\ncargo install --path ."),
])
def test_scratch_cd_command_ranking_and_undocumented_helper_conda_env_abstention(
    native_manifest, install_doc,
):
    readme = (
        "# KmerCall\n\n"
        "Detects tandem repeat expansions from Illumina short-read sequencing BAM data.\n"
        "See `docs/install.md`, `docs/run.md`, and `docs/test.md`.\n"
    )
    doc_install = f"# Install\n\n```bash\n{install_doc}\n```\n"
    doc_run = (
        "# Run\n\n"
        "```bash\n"
        "kmercall call --output-prefix results/$sample -f $ref_fa /path/to/$sample.bam $sample.bin\n"
        "```\n\n"
        "Writes `<prefix>-genotype.txt`.\n"
    )
    doc_test = (
        "# End-to-end tests\n\n"
        "```bash\n"
        "mkdir -p scratch_tests\n"
        "cd scratch_tests\n"
        "../kmercall call -o single/demo demo.bam single/demo.bin\n"
        "```\n"
    )
    helper_env = "name: kmercall_helpers\ndependencies:\n  - python=3.10\n  - pandas\n  - scipy\n"
    paths = ("README.md", native_manifest, "environment.yml", "docs/install.md", "docs/run.md", "docs/test.md")
    tree = {
        "repo": "https://github.com/example-org/KmerCall",
        "ref": "e" * 40,
        "tree": [{"path": p, "type": "blob", "size": 180} for p in paths],
        "truncated": False,
    }
    extras = {
        "docs": [
            {"path": "docs/install.md", "text": doc_install, "origin": "doc"},
            {"path": "docs/run.md", "text": doc_run, "origin": "doc"},
            {"path": "docs/test.md", "text": doc_test, "origin": "doc"},
        ],
        "files": {
            "environment.yml": helper_env,
            native_manifest: 'version = "0.1.0"\n',
        },
    }
    prop = dr.detect("example-org/KmerCall", "e" * 40, tree, readme, "README.md", extras=extras)
    assert prop["commands"], "expected detected commands"
    assert prop["commands"][0]["file"] == "docs/run.md"
    assert not prop["commands"][0]["cmd"].startswith("../")

    built = pm.build(prop, "trial-kmercall")
    prop["limitations"] = built["limitations"]
    rev = authorization.prepare_review(
        prop, built["manifest"], built["limitations"],
        (built["manifest"].get("caveats") or {}).get("items") or [],
    )
    plan = ar.plan_assisted_run(
        prop, built["manifest"], rev,
        installs_passed=False, installs_attempted=False, runs_passed=False, io_passed=False,
    )
    assert plan is None
    code, reason = ar.explain_unassisted_reason(
        prop, built["manifest"], rev,
        installs_passed=False, installs_attempted=False,
    )
    assert code == "no_standard_installer"
    assert native_manifest in reason


def test_assemble_record_exit_127_updates_conda_manifest_author_fix():
    plan = {
        "adjustments": [
            {
                "rule_id": "standard_manifest_in_root",
                "category": "environment",
                "what_failed_strict": "No literally copyable installation code block was admitted from README.md.",
                "adjustment_applied": "Built Conda environment directly from root `environment.yml` shipped in the commit.",
                "author_fix": "Add a copyable installation block to README.md:\n`conda env create -n tool -f environment.yml && conda activate tool`.",
            }
        ],
        "install_commands": ["conda env create --name strhub_assisted --file=environment.yml"],
        "extra_apt": [],
        "init_submodules": False,
        "git_https_rewrite": False,
        "mkdir_dirs": [],
        "unwrapped_run_cmd": "kmercall --bam /data/in/input.bam --out out.tsv",
        "dockerfile": "FROM ubuntu:22.04\n",
        "readme_suggestion": "",
        "input_bound": True,
    }
    rec = ar._assemble_record(
        plan,
        installs_ok=True,
        runs_ok=False,
        io_doc=None,
        ct_doc=None,
        log_build="b.log",
        log_ext="e.log",
        out_ext="out",
        run_executed=True,
        run_exit_code=127,
    )
    adj0 = rec["adjustments"][0]
    assert "exit 127" in adj0["adjustment_applied"]
    assert "compilation step" in adj0["author_fix"]


@pytest.mark.parametrize("db_dir, bed_file, cfg_file", [
    ("catalog/markers_v2", "catalog/loci.bed", "etc/defaults.cfg"),
    ("resources/panels-fixed", "resources/panel.sort.bed", "config/runtime.txt"),
])
def test_shipped_repo_directory_on_minus_b_is_not_bound_as_second_bam_read_input(db_dir, bed_file, cfg_file):
    readme = (
        "# FlankCall\n\n"
        "Calls tandem repeat alleles from Oxford Nanopore (ONT) long-read BAM alignments (GRCh38/hg38).\n\n"
        "## Installation\n\n"
        "```bash\n"
        "conda env create -f environment.yml\n"
        "conda activate flankcall\n"
        "```\n\n"
        "## Usage\n\n"
        "```bash\n"
        f"bash scripts/run_caller.sh -i sample.bam -r yes -t ont -f {db_dir} -b {db_dir} -l {bed_file} -o Results -c {cfg_file}\n"
        "```\n\n"
        "## Output\n"
        "Writes tab-separated allele summaries (`*.tsv`) under `Results/`.\n"
    )
    paths = (
        "README.md",
        "environment.yml",
        "scripts/run_caller.sh",
        f"{db_dir}/MARKER1.bed",
        f"{db_dir}/MARKER1.fa",
        bed_file,
        cfg_file,
    )
    tree = {
        "repo": "https://github.com/example-org/FlankCall",
        "ref": "c" * 40,
        "tree": [{"path": p, "type": "blob", "size": 120} for p in paths],
        "truncated": False,
    }
    extras = {
        "files": {
            "environment.yml": "name: flankcall\ndependencies:\n  - python=3.10\n  - samtools\n",
        }
    }
    prop = dr.detect("example-org/FlankCall", "c" * 40, tree, readme, "README.md", extras=extras)
    assert prop["commands"], "expected command candidate"
    top_cmd = prop["commands"][0]
    assert top_cmd["single_sample_reads"] is True
    assert top_cmd["multi_sample_reads"] is False

    built = pm.build(prop, "trial-flankcall")
    assert not built["limitations"]
    rev = built["procedure"]
    assert rev["may_say_runs"] is True
    assert rev["install_ready"] is True
    eff_cmd = built["manifest"]["run"]["cmd"]
    assert "-i /data/in/input.bam" in eff_cmd
    assert f"-b {db_dir}" in eff_cmd
    assert f"-f {db_dir}" in eff_cmd


def test_minus_b_disambiguation_preserves_fastq_and_still_rejects_two_bams():
    import fidelity

    assert dr.kind_from_command("repeat_scan -b fast -i sample_reads.fastq.gz -o calls.vcf") == "fastq"
    cmd_fastq = "repeat_scan -b fast -i sample_reads.fastq -o calls.vcf"
    assert dr.kind_from_command(cmd_fastq) == "fastq"
    assert dr.read_sample_count(cmd_fastq) == 1
    rw_fq = fidelity.rewrite(cmd_fastq, "illumina-str-fastq")
    assert not rw_fq["limitations"]
    assert len(rw_fq["read_bindings"]) == 1
    assert "-b fast -i /data/in/sample.fastq" in rw_fq["command"]

    for two_bam_cmd in (
        "repeat_pair -i normal.bam -b tumor.bam -o calls.vcf",
        "repeat_pair -i normal.bam -b <tumor_bam> -o calls.vcf",
    ):
        assert dr.read_sample_count(two_bam_cmd) == 2
        rw_two = fidelity.rewrite(two_bam_cmd, "illumina-bam-hg38")
        assert any("multiple read inputs" in lim for lim in rw_two["limitations"])


def test_non_shell_r_library_package_never_reports_platform_undeclared():
    readme = (
        "# RepeatScoreR\n\n"
        "An R package for scoring repeat expansions in aligned BAM files.\n\n"
        "See `vignettes/scoring.Rmd` for usage inside R.\n"
    )
    rmd = (
        "---\ntitle: Scoring\n---\n\n"
        "Load aligned BAM files in R:\n\n"
        "```r\n"
        "scores <- compute_repeat_scores(\n"
        "  bam_meta = meta_df\n"
        ")\n"
        "```\n"
    )
    paths = ("README.md", "DESCRIPTION", "NAMESPACE", "R/compute_repeat_scores.R", "vignettes/scoring.Rmd")
    tree = {
        "repo": "https://github.com/example-org/RepeatScoreR",
        "ref": "d" * 40,
        "tree": [{"path": p, "type": "blob", "size": 120} for p in paths],
        "truncated": False,
    }
    extras = {
        "docs": [{"path": "vignettes/scoring.Rmd", "text": rmd, "origin": "doc"}],
        "files": {"DESCRIPTION": "Package: RepeatScoreR\nVersion: 0.2.0\n"},
    }
    prop = dr.detect("example-org/RepeatScoreR", "d" * 40, tree, readme, "README.md", extras=extras)
    assert prop["commands"] and prop["commands"][0].get("non_shell_api") is True
    built = pm.build(prop, "trial-repeatscorer")
    assert built["procedure"]["blocker"] == "non_shell_api"
    assert built["procedure"]["basis"] == "scope"
    code, reason = ar.explain_unassisted_reason(
        prop,
        built["manifest"],
        built["procedure"],
        installs_passed=False,
        installs_attempted=False,
    )
    assert code == "non_cli_library"
    assert code != "platform_undeclared"
    assert "outside the automated MPS/NGS CLI scope" in reason

    import certificate_text as ct
    import generate_pdf as gp
    import verdict as vd

    gates = {"available": True, "installs": False, "runs": False, "io": False, "content": False}
    v_r = vd.decide(gates, recipe_proposal=prop, procedure=built["procedure"], manifest=built["manifest"])
    s1_r = ct.step1_says({"verdict": v_r, "procedure_review": built["procedure"], "gates": gates})
    assert s1_r["code"] == "ours"
    assert gp.compute_unified_badge(
        {"gates": gates, "verdict": v_r, "step1": s1_r, "procedure_review": built["procedure"], "assisted_run": {"attempted": False, "skip_reason_code": code}}
    ) == ("Outside automated scope", "grey")


def test_capillary_electrophoresis_fsa_repo_is_outside_automated_scope():
    import certificate_text as ct
    import generate_pdf as gp
    import verdict as vd

    readme = (
        "# CapillarySizer\n\n"
        "Evaluates multiplex STR profiles from capillary electrophoresis `.fsa` and `.hid` files.\n"
    )
    paths = ("README.md", "samples/control_ladder.fsa", "samples/donor1.hid", "src/sizer.cpp")
    tree = {
        "repo": "https://github.com/example-org/CapillarySizer",
        "ref": "9" * 40,
        "tree": [{"path": p, "type": "blob", "size": 120} for p in paths],
        "truncated": False,
    }
    prop = dr.detect("example-org/CapillarySizer", "9" * 40, tree, readme, "README.md")
    assert prop["input_type"]["unsupported"] == {"kinds": ["fsa"], "platform": "ce"}
    built = pm.build(prop, "trial-capillarysizer")
    rev = built["procedure"]
    assert rev["blocker"] == "missing_input"
    gates = {"available": True, "installs": False, "runs": False, "io": False, "content": False}
    v = vd.decide(gates, recipe_proposal=prop, procedure=rev, manifest=built["manifest"])
    s1 = ct.step1_says({"verdict": v, "procedure_review": rev, "gates": gates})
    assert s1["code"] == "ours"
    code, reason = ar.explain_unassisted_reason(
        prop, built["manifest"], rev, installs_passed=False, installs_attempted=False
    )
    assert code == "unsupported_input_type"
    assert "capillary electrophoresis" in reason
    cfg = {"gates": gates, "verdict": v, "step1": s1, "procedure_review": rev, "assisted_run": {"attempted": False, "skip_reason_code": code, "skip_reason": reason}}
    assert gp.compute_unified_badge(cfg) == ("Outside automated scope", "grey")


def test_html_comments_in_readme_never_push_missing_install_into_outside_scope():
    import certificate_text as ct
    import documented_install as di
    import generate_pdf as gp
    import verdict as vd

    gates = {"available": True, "installs": False, "runs": False, "io": False, "content": False}

    # 1) README with an HTML comment and no copyable source build -> cannot_tell (install), NOT ours/scope
    readme_no_install = (
        "<!-- markdownlint-disable MD033 -->\n"
        "# MotifSeeker\n\n"
        "Profiles tandem repeats from Illumina short-read BAM alignments (GRCh38/hg38).\n\n"
        "## Installation\n\n"
        "Available via `conda install bioconda::motifseeker`.\n\n"
        "## Usage\n\n"
        "```bash\n"
        "motifseeker --bam sample.bam --ref hg38.fa --out calls.vcf\n"
        "```\n"
    )
    paths = ("README.md", "CMakeLists.txt", "src/main.cpp")
    tree = {
        "repo": "https://github.com/example-org/MotifSeeker",
        "ref": "e" * 40,
        "tree": [{"path": p, "type": "blob", "size": 100} for p in paths],
        "truncated": False,
    }
    prop = dr.detect("example-org/MotifSeeker", "e" * 40, tree, readme_no_install, "README.md")
    built = pm.build(prop, "trial-motifseeker")
    rev = built["procedure"]
    assert rev["blocker"] == "install_not_copyable"
    assert rev["basis"] == "recipe"
    v = vd.decide(gates, recipe_proposal=prop, procedure=rev, manifest=built["manifest"])
    s1 = ct.step1_says({"verdict": v, "procedure_review": rev, "gates": gates})
    assert s1["code"] == "cannot_tell"
    assert s1["missing"] == ["install"]
    badge_lbl, badge_tone = gp.compute_unified_badge(
        {"gates": gates, "verdict": v, "step1": s1, "procedure_review": rev, "assisted_run": {"attempted": False}}
    )
    assert badge_lbl != "Outside automated scope"
    assert badge_tone == "red"

    # 2) README with an HTML comment AND a valid copyable install block -> ready=True with exact line number
    readme_with_install = (
        "<!-- header comment\nspanning two lines -->\n"
        "# MotifSeeker\n\n"
        "## Installation\n\n"
        "```bash\n"
        "make\n"
        "```\n"
    )
    prop_ok = dr.detect(
        "example-org/MotifSeeker",
        "e" * 40,
        {
            "repo": "https://github.com/example-org/MotifSeeker",
            "ref": "e" * 40,
            "tree": [{"path": p, "type": "blob", "size": 100} for p in ("README.md", "Makefile")],
            "truncated": False,
        },
        readme_with_install,
        "README.md",
    )
    plan_ok = di.discover(prop_ok)
    assert plan_ok["ready"] is True
    assert plan_ok["commands"][0]["line"] == 8


def test_synopsis_placeholder_is_cannot_tell_while_concrete_ambiguous_cli_is_mapping_pause():
    import certificate_text as ct
    import generate_pdf as gp
    import verdict as vd

    gates_pre = {"available": True, "installs": False, "runs": False, "io": False, "content": False}
    gates_inst = {"available": True, "installs": True, "runs": False, "io": False, "content": False}

    # Case 1: Synopsis with `<command>` and `[options]` -> cannot_tell (missing command), NOT Outside automated scope
    readme_syn = (
        "# TwistCall\n\n"
        "Takes Oxford Nanopore long-read BAM files as input.\n\n"
        "## Installation\n\n"
        "```bash\nmake\n```\n\n"
        "## Usage\n\n"
        "```bash\n"
        "./twistcall [global options] <command> [command options]\n"
        "```\n\n"
        "Writes `.vcf` output.\n"
    )
    tree_syn = {
        "repo": "https://github.com/example-org/TwistCall",
        "ref": "f" * 40,
        "tree": [{"path": p, "type": "blob", "size": 100} for p in ("README.md", "Makefile", "src/twistcall.cpp")],
        "truncated": False,
    }
    prop_syn = dr.detect("example-org/TwistCall", "f" * 40, tree_syn, readme_syn, "README.md")
    built_syn = pm.build(prop_syn, "trial-twistcall")
    rev_syn = built_syn["procedure"]
    assert rev_syn["blocker"] == "synopsis_trimmed"
    assert rev_syn["basis"] == "recipe"
    v_syn = vd.decide(gates_inst, recipe_proposal=prop_syn, procedure=rev_syn, manifest=built_syn["manifest"])
    s1_syn = ct.step1_says({"verdict": v_syn, "procedure_review": rev_syn, "gates": gates_inst})
    assert s1_syn["code"] == "cannot_tell"
    assert s1_syn["missing"] == ["command"]
    cfg_syn = {"gates": gates_inst, "verdict": v_syn, "step1": s1_syn, "procedure_review": rev_syn, "assisted_run": {"attempted": False}}
    assert ct.is_cli_mapping_pause(cfg_syn) is False
    assert gp.compute_unified_badge(cfg_syn)[0] != "Outside automated scope"

    # Case 2: Concrete non-placeholder CLI whose flags collide on single-sample mapping -> Automated CLI mapping paused
    cfg_cli = {
        "gates": gates_inst,
        "verdict": {
            "code": "undetermined",
            "basis": "scope",
            "status_code": "FAILED_AMBIGUOUS_CLI",
            "reason": "Multiple read inputs cannot be mapped to a single shared sample.",
        },
        "step1": {"code": "ours", "headline": "Stopped.", "body": "The limitation is ours."},
        "procedure_review": {
            "blocker": "command_profile_unsupported",
            "basis": "scope",
            "status_code": "FAILED_AMBIGUOUS_CLI",
        },
        "assisted_run": {"attempted": False, "evaluated": True, "passed": False, "skip_reason_code": "multi_sample_reduction_unproven"},
    }
    assert ct.is_cli_mapping_pause(cfg_cli) is True
    assert gp.compute_unified_badge(cfg_cli) == ("Automated CLI mapping paused", "grey")
    interp_cli = ct.interpret_result_items_for(cfg_cli)
    assert "input-mapping boundary" in interp_cli[0][1]
    assert "GPU" not in interp_cli[0][1]
    concl_cli = ct.plain_conclusion_items_for(cfg_cli)
    assert "automated mapping boundary" in concl_cli[0][1]
    assert "special hardware" not in concl_cli[0][1]

    # Case 3: Genuine scope boundary (unsupported FAST5 signal modality) -> Outside automated scope
    cfg_fast5 = {
        "gates": gates_pre,
        "verdict": {
            "code": "undetermined",
            "basis": "recipe",
            "reason": "STRhub holds no reference sample of the kind this procedure reads.",
        },
        "step1": {"code": "ours", "headline": "Scope.", "body": "The limitation is ours."},
        "procedure_review": {
            "blocker": "missing_input",
            "evidence": {"proposal": {"input_type": {"best": None, "unsupported": {"kinds": ["signal"]}}}},
        },
        "assisted_run": {"attempted": False, "evaluated": True, "passed": False, "skip_reason_code": "unsupported_input_type"},
    }
    assert ct.is_cli_mapping_pause(cfg_fast5) is False
    assert gp.compute_unified_badge(cfg_fast5) == ("Outside automated scope", "grey")
