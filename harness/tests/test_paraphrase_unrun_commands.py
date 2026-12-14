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
