"""Paraphrase tests for option roles, placeholders, installation and logs:
equivalent wordings, option names and repositories the engine has never seen
must reach the SAME decision as the case a rule was first written for.

Covers:
  1. What an option is for is read from its name, or from the repository's
     own option-definition line (verified), never from a list of tools'
     options.
  2. A read placeholder is recognized by its structure, in any language; a
     word where a subcommand goes is a read slot only when nothing else in the
     command reads.
  3. A pip-style installation is classified by the FORM of what it installs,
     for any installer, any quoting and any host, including the requirements
     it reads from a file.
  4. A failed download or an archive that will not unpack is one diagnosis,
     whatever printed it, and every report section reads it from there.
  5. What an install script needs is read from what it runs.
  6. Names and panels come from the repository and the registry: the README
     as it is called, the environment file the log shows, the panel and read
     modality the registry declares.
"""
from __future__ import annotations

import pytest

import assisted_remediation as ar
import certificate_text as ct
import datasets as datasets_lib
import detect_recipe as dr
import diagnose_log
import documented_install as di
import fidelity
import pip_targets


# --- 1. option roles ---------------------------------------------------------------

@pytest.mark.parametrize("flag", ["--out", "-o", "--output", "--out-vcf", "--vcf-out", "--output_vcf",
                                  "--outVcf", "--output-prefix", "--prefix", "--outdir", "--out-dir",
                                  "--working_path", "--workdir", "--tmp-dir"])
def test_output_options_by_name(flag):
    assert fidelity.flag_role(flag) == "output"


@pytest.mark.parametrize("flag", ["--regions", "--region", "--loci", "--repeats", "--bed", "--ref_bed",
                                  "--variant-catalog", "--catalog-json", "--regions-file", "--target-intervals",
                                  "--str-loci", "-l"])
def test_regions_options_by_name(flag):
    assert fidelity.flag_role(flag) == "regions"


@pytest.mark.parametrize("flag", ["--ref", "--reference", "--fasta", "--genome", "--ref-genome", "--fasta-file",
                                  "--reference_fasta", "--fasta-ref", "-R", "-r"])
def test_reference_options_by_name(flag):
    assert fidelity.flag_role(flag) == "reference"


@pytest.mark.parametrize("flag", ["--exclude-regions", "--min-repeats", "--output-format", "--genome-build",
                                  "--max-loci", "--bams", "--reads", "--input-prefix", "--threads"])
def test_settings_and_inputs_have_no_file_role(flag):
    assert fidelity.flag_role(flag) is None


@pytest.mark.parametrize("line,flag", [
    ("* **calls-vcf** : The output path for the genotype calls", "--calls-vcf"),
    ("* **--calls-vcf**: Path to write the VCF of calls", "--calls-vcf"),
    ("* `--calls-vcf [path]`: Destination file for the calls", "--calls-vcf"),
    ("| --calls-vcf | str | none | (required) Where the output VCF file is saved |", "--calls-vcf"),
    ("  --calls-vcf FILE      Output VCF file", "--calls-vcf"),
    ("tool --calls-vcf <Output VCF path for the calls>", "--calls-vcf"),
])
def test_an_option_documented_as_output_in_any_definition_format(line, flag):
    text = f"# Tool\n\n```\ntool --bam x.bam --calls-vcf out.vcf\n```\n\n{line}\n"
    entries = dr.detect_option_roles([{"file": "README.md", "origin": "readme", "text": text}])
    assert [(e["flag"], e["role"]) for e in entries] == [(flag, "output")]
    assert entries[0]["evidence_source"] == "README.md:L7"


@pytest.mark.parametrize("line", [
    "* **snp-vcf** : Input VCF containing phased SNP genotypes",          # an input
    "* **stutter-model** : For each locus, use a fixed stutter model",   # prose, no file
    "  --avg-loci N   The number of repeat regions per job",             # a setting
    "* **zoom** : Region around prefix and suffix to plot",              # no file named
    "* **fastq** : The file name for fasta sequences",                   # a read input stays one
])
def test_no_role_without_a_file_the_option_names(line):
    text = f"# Tool\n\ntool --snp-vcf a --stutter-model --avg-loci 3 --zoom 5 --fastq r.fq\n\n{line}\n"
    assert dr.detect_option_roles([{"file": "README.md", "origin": "readme", "text": text}]) == []


def _proposal_with_definition(definition: str) -> dict:
    text = f"# Tool\n\n{definition}\n"
    return {"source_documents": [{"file": "README.md", "origin": "readme", "text": text}],
            "option_roles": dr.detect_option_roles([{"file": "README.md", "origin": "readme", "text": text}])}


def test_a_documented_output_is_used_only_with_its_citation_verified():
    prop = _proposal_with_definition("* **calls-vcf** : The output path for the calls\n\ntool --calls-vcf x")
    assert fidelity.documented_option_roles(prop) == {"--calls-vcf": "output"}
    tampered = {**prop, "option_roles": [{**prop["option_roles"][0], "evidence_source": "README.md:L1"}]}
    assert fidelity.documented_option_roles(tampered) == {}


def test_a_documented_output_is_never_read_as_input_however_it_is_named():
    cmd = "./caller --bam sample.bam --calls-vcf <calls> --fasta hg38.fa"
    undocumented = fidelity.rewrite(cmd, "illumina-bam-hg38")
    documented = fidelity.rewrite(cmd, "illumina-bam-hg38", option_roles={"--calls-vcf": "output"})
    assert "unresolved placeholder; no value was invented" in undocumented["limitations"]
    assert not documented["limitations"]
    assert "--calls-vcf sample" in documented["command"]
    wf_text = "* **calls-vcf** : The output path\n\n```\ncaller --bam a.bam --calls-vcf calls.vcf\n```\n"
    assert "calls.vcf" in dr.documented_workflow([wf_text])["outputs"]


@pytest.mark.parametrize("flag,expected_dir", [
    ("--outdir", "results"), ("--out-dir", "results"), ("--working_path", "results"),
    ("--tmp-dir", "results"), ("-o", None), ("--output-prefix", None),
])
def test_mkdir_follows_whether_the_output_names_a_directory(flag, expected_dir):
    dirs = ar._output_parent_dirs(f"./tool --bam /data/in/input.bam {flag} results/run1")
    assert dirs == (["results/run1"] if expected_dir else ["results"])


# --- 2. placeholders and subcommands --------------------------------------------------

@pytest.mark.parametrize("token", ["your_reads", "my_sample", "tu_bam", "mon_fichier_bam", "meine_reads",
                                   "bam1", "sample-1", "input_file", "bamfile", "<muestra_bam>",
                                   "<BAM/CRAM file with aligned reads>"])
def test_read_placeholders_by_structure_in_any_language(token):
    rw = fidelity.rewrite(f"./caller {token} -o out.vcf", "illumina-bam-hg38", tree_paths=["caller"])
    assert "/data/in/input.bam" in rw["command"], rw


@pytest.mark.parametrize("token", ["tu_muestra", "results_dir", "genome_ref", "out_prefix", "built-in"])
def test_a_name_without_reads_is_not_bound_whatever_its_language(token):
    rw = fidelity.rewrite(f"./caller {token} -o out.vcf", "illumina-bam-hg38", tree_paths=["caller"])
    assert "/data/in/input.bam" not in rw["command"]


@pytest.mark.parametrize("sub", ["from_bam", "bam_mode", "reads-bam", "fastq_in"])
def test_a_subcommand_naming_reads_is_not_a_second_read_input(sub):
    rw = fidelity.rewrite(f"python3 pipeline.py {sub} --bam data/x.bam --out res.tsv", "illumina-bam-hg38",
                          tree_paths=["pipeline.py"])
    assert rw["command"].startswith(f"python3 pipeline.py {sub} --bam /data/in/input.bam")
    assert not rw["limitations"], rw


@pytest.mark.parametrize("sub,kind", [("from_bam", "bam"), ("bam-mode", "bam"), ("BAMinput", "bam"),
                                      ("from_fastq", "fastq"), ("fq_mode", "fastq"), ("call", None)])
def test_the_read_format_a_subcommand_names(sub, kind):
    assert ar._subcommand_read_kind(f"python3 pipeline.py {sub} --x y") == kind
    assert dr._subcommand_reads(sub) == (kind is not None)


# --- 3. pip-style installations ------------------------------------------------------

REMOTE_SELF = [
    'pip install "git+https://github.com/owner/tool.git@v1"',
    "pip install git+https://github.com/owner/tool.git@v1",
    "pip3.11 install git+https://github.com/owner/tool",
    "python3.10 -m pip install 'git+https://codeberg.org/owner/tool'",
    "uv pip install tool @ https://codeberg.org/owner/tool/archive/v1.tar.gz",
    "pipx install git+ssh://git@gitlab.example.org/owner/tool.git",
    "pip install https://git.example.org/owner/tool/-/archive/main/tool-main.zip",
]


@pytest.mark.parametrize("command", REMOTE_SELF)
def test_a_remote_install_of_this_project_is_one_kind_for_any_installer_quoting_or_host(command):
    assert di._kind(command, "owner/tool", "a" * 40) == "remote_git_self"


@pytest.mark.parametrize("command", [
    "pip install git+https://github.com/other/dep.git",
    "python3 -m pip install dep @ https://files.example.org/dep-1.0.tar.gz",
])
def test_a_remote_dependency_is_remote_other(command):
    assert di._kind(command, "owner/tool", "a" * 40) == "remote_git_other"


@pytest.mark.parametrize("command", ["pip install tool", "pip3 install -U Tool", "python3.12 -m pip install tool==1.2",
                                     "uv pip install 'tool[extra]>=1'", "conda install -y -c bioconda tool"])
def test_an_index_copy_of_this_project_is_published(command):
    assert di._kind(command, "owner/tool", "a" * 40) == "published"


@pytest.mark.parametrize("path,text,line", [
    ("requirements.txt", "numpy==1.26\ngit+https://github.com/owner/tool@main\n", 2),
    ("requirements-dev.txt", "-e git+https://github.com/owner/tool.git#egg=tool\n", 1),
    ("envs/conda.yml", "dependencies:\n  - python=3.10\n  - pip\n  - pip:\n    - tool @ https://x.org/tool.zip\n", 5),
])
def test_the_requirements_a_file_lists_are_read_like_a_command(path, text, line):
    remotes = pip_targets.remote_requirements(path, text)
    assert [r["line"] for r in remotes] == [line]
    reqs = {path: remotes}
    install = f"pip install -r {path}" if path.endswith(".txt") else f"conda env create -f {path}"
    assert di._kind(install, "owner/tool", "a" * 40, reqs) == "remote_git_self"
    assert di._kind(install, "owner/tool", "a" * 40, {}) != "remote_git_self"


def test_documents_name_the_remote_install_step_whatever_its_installer():
    text = "## Install\n\n    $ cd x && python3.11 -m pip install 'git+https://example.org/o/t.git'\n"
    assert pip_targets.find_remote_install(text) == "python3.11 -m pip install git+https://example.org/o/t.git" \
        or pip_targets.find_remote_install(text) == "python3.11 -m pip install 'git+https://example.org/o/t.git'"


# --- 4. download and unpacking failures ----------------------------------------------

@pytest.mark.parametrize("log", [
    "curl: (22) The requested URL returned error: 404",
    "curl: (6) Could not resolve host: files.example.org",
    "2026-01-02 10:00:00 ERROR 404: Not Found.",
    "wget: unable to resolve host address 'mirror.example.org'",
    'process "/bin/sh -c wget https://x.org/a.tgz" did not complete successfully: exit code: 8',
    "CMake Error: Problem extracting tar: /build/dep.tar.gz",
    "file DOWNLOAD HASH mismatch",
    "gzip: stdin: not in gzip format",
    "bzip2: (stdin) is not a bzip2 file.",
    "xz: (stdin): File format not recognized",
    "zstd: /*stdin*\\: unknown header",
    "  End-of-central-directory signature not found.",
    "tar: This does not look like a tar archive",
    "× git clone --filter=blob:none --quiet https://github.com/o/gone /tmp/pip-req-build-1 did not run successfully.",
])
def test_every_download_or_unpack_failure_is_one_diagnosis(log):
    assert diagnose_log.has_download_failure(log)


def test_a_failed_vcs_requirement_clone_is_not_reported_as_the_checkout_failing():
    log = ("fatal: repository 'https://github.com/o/gone/' not found\n"
           "× git clone --quiet https://github.com/o/gone /tmp/pip-req-build-1 did not run successfully.\n")
    ids = [i["id"] for i in diagnose_log.diagnose(log)]
    assert "build_download_failed" in ids and "checkout_failed" not in ids


@pytest.mark.parametrize("line,interp", [
    ("/usr/bin/env: 'python': No such file or directory", "python"),
    ("/usr/bin/env: ‘python’: No such file or directory", "python"),
    ("/usr/bin/env: 'perl5': No such file or directory", "perl5"),
])
def test_a_missing_interpreter_is_named(line, interp):
    issue = next(i for i in diagnose_log.diagnose(line) if i["id"] == "interpreter_missing")
    assert issue["examples"] == [interp]
    assert diagnose_log.fault_of("interpreter_missing") == "author"


def test_report_sections_read_download_failures_from_diagnose_log():
    import ast
    import pathlib
    for mod in ("certificate_text.py", "generate_pdf.py"):
        src = (pathlib.Path(dr.__file__).parent / mod).read_text()
        consts = [n.value for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
        assert not any("not in gzip format" in c or "Problem extracting tar" in c for c in consts), mod


# --- 5. install scripts ---------------------------------------------------------------

@pytest.mark.parametrize("script,expected,absent", [
    ("wget https://x.org/a.tar.bz2\ntar -xjf a.tar.bz2\nmake -C a\n",
     {"wget", "bzip2", "cmake", "libncurses5-dev"}, {"default-jre-headless"}),
    ("curl -LO https://x.org/a.tar.bz2 && tar xf a.tar.bz2\ncd a && make\n",
     {"bzip2", "cmake"}, {"wget", "default-jre-headless"}),
    ("curl -L -o lib/tool.jar https://x.org/tool.jar\nunzip data.zip\n",
     {"default-jre-headless", "unzip"}, {"cmake", "wget"}),
    ("wget https://x.org/a.tar.xz\ntar -xJf a.tar.xz\n", {"wget", "xz-utils"}, {"cmake", "bzip2"}),
])
def test_install_script_packages_follow_what_the_script_runs(script, expected, absent):
    pkgs = set(ar._script_prerequisites(dr.script_commands(script)))
    assert expected <= pkgs and not (absent & pkgs)


@pytest.mark.parametrize("floor", [9, 11, 12, 13])
def test_the_python_floor_is_the_declared_one_not_a_cap(floor):
    cmds, adj = ar._detect_python_floor_upgrade(["conda create -n t python=3.8 -y"], f"Requires-Python >=3.{floor}")
    assert cmds[0] == f"conda create -n t python=3.{max(10, floor)} -y" and adj


# --- 6. names and panels from the repository and the registry ------------------------

@pytest.mark.parametrize("readme", ["README.md", "README.rst", "readme.markdown", "docs/README.txt"])
def test_author_fixes_name_the_readme_as_it_is_called(readme):
    adjs = [{"rule_id": "x", "author_fix": "Add a copyable installation block to README.md."}]
    ar._name_readme(adjs, {"source_documents": [{"file": readme, "origin": "readme", "text": ""}]})
    assert adjs[0]["author_fix"] == f"Add a copyable installation block to {readme}."


@pytest.mark.parametrize("env_line,shown", [
    ("RUN conda env create -f environment.yml", "`environment.yml`"),
    ("RUN mamba env create --file setup/tool_2.0.yaml", "`setup/tool_2.0.yaml`"),
    ("$ micromamba env update -f=envs/dev.yml", "`envs/dev.yml`"),
])
def test_the_conda_file_is_the_one_the_log_shows(env_line, shown):
    cfg = {"gates": {"available": True, "installs": False}, "verdict": {"code": "fails"},
           "assisted_run": {"attempted": True, "passed": False}}
    items = ct.interpret_result_items_for(cfg, [env_line, "LibMambaUnsatisfiableError: problems", "[exit 1]"])
    assert shown in items[1][1]


@pytest.mark.parametrize("input_type", sorted(datasets_lib.load_index()["datasets"]))
def test_every_registered_dataset_declares_its_panel_label_and_modality(input_type):
    entry = datasets_lib.resolve(input_type)
    assert entry.get("panel_label") and entry.get("read_modality") in ("short", "long")


@pytest.mark.parametrize("n_executables", [1, 3, 11])
def test_a_vcf_only_toolkit_has_no_read_command_however_many_programs_it_ships(n_executables):
    readme = "# Kit\n\n```\nfilterkit --vcf calls.vcf --out filtered.vcf\nstatkit --vcf calls.vcf\n```\n"
    exes = ["filterkit", "statkit"] + [f"x{i}" for i in range(n_executables)]
    assert dr.detect_commands(readme, ["kit"], executables=exes, readme_name="README.md") == []
    with_reads = readme.replace("```\n", "```\nfilterkit genotype --bam s.bam --out calls.vcf\n", 1)
    assert dr.detect_commands(with_reads, ["kit"], executables=exes, readme_name="README.md")
