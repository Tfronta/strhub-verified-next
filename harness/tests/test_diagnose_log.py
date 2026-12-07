"""Diagnostic rules: the real failures still fire, the look-alikes no longer do.

A false positive here is not cosmetic: any `severity: error` turns the badge
yellow with "(errors reported)" on a run whose gates all passed.
"""
import diagnose_log as d


def ids(text):
    return {e["id"]: e for e in d.diagnose(text)}


def test_real_cannot_open_is_counted_per_locus():
    log = "\n".join(
        f"[E::hts_open] cannot open /data/out/{locus}_input.bam: No such file"
        for locus in ("vWA", "TPOX", "FGA")
    )
    got = ids(log)
    assert got["cannot_open"]["severity"] == "error"
    assert got["cannot_open"]["count"] == 3
    assert len(got["cannot_open"]["examples"]) == 3


def test_shell_command_not_found_fires():
    got = ids("bash: line 1: str8rzr: command not found")
    assert got["cmd_not_found"]["examples"] == ["str8rzr"]


def test_dash_sh_command_not_found_fires():
    got = ids("sh: 1: YOUR: not found\n/bin/sh: 2: bwa: not found")
    assert got["cmd_not_found"]["examples"] == ["YOUR", "bwa"]


def test_docker_exec_not_found_fires():
    got = ids('exec: "GangSTR": executable file not found in $PATH')
    assert got["cmd_not_found"]["examples"] == ["GangSTR"]


def test_not_found_inside_prose_or_usage_does_not_fire():
    assert "cmd_not_found" not in ids("Processing complete: not found any errors")
    assert "cmd_not_found" not in ids("usage: HipSTR --bams: not found means the file list is empty")


def test_help_text_does_not_report_bad_option():
    log = "usage: tool [options]\n  --min-reads N   An invalid option --x will be rejected\n"
    assert "bad_option" not in ids(log)


def test_real_bad_option_fires():
    got = ids("tool: error: unrecognized option '--min-reads'")
    assert got["bad_option"]["examples"] == ["min-reads"]


def test_warning_line_is_a_warning_not_an_error():
    got = ids("WARNING: file /data/in/optional.txt does not exist (optional)")
    assert got["file_not_found"]["severity"] == "warning"


def test_error_among_warnings_stays_an_error():
    log = (
        "WARNING: file /data/in/optional.txt does not exist (optional)\n"
        "ERROR: file /data/in/input.bam does not exist\n"
    )
    assert ids(log)["file_not_found"]["severity"] == "error"


def test_fault_sets_are_disjoint():
    assert not (d.AUTHOR_FIXABLE & d.HARNESS_INCOMPATIBLE)


def test_apt_installing_libsigsegv_is_not_a_crash():
    # A toolchain install lists this package seven times in a build log; it is
    # not a segfault, and read as one it hid the real cause of a failed build.
    log = ("#6 6.855   librhash0 librtmp1 libsasl2-2 libsigsegv2 libssh-4\n"
           "#6 17.02 Unpacking libsigsegv2:amd64 (2.13-1ubuntu3) ...\n"
           "#6 20.56 Setting up libsigsegv2:amd64 (2.13-1ubuntu3) ...\n")
    assert "segfault" not in ids(log)
    assert ids("Program received signal SIGSEGV, Segmentation fault.")["segfault"]["count"] == 1
    assert "segfault" in ids("./GangSTR: Segmentation fault (core dumped)")


def test_autotools_missing_aux_files_is_named_with_the_file():
    log = ("#10 31.91 configure.ac: error: required file 'config.sub' not found\n"
           "#10 31.91 configure.ac: error: required file 'config.guess' not found\n"
           "make[2]: *** [CMakeFiles/htslib.dir/build.make:124: htslib-update] Error 1\n")
    got = ids(log)
    assert got["autotools_aux_missing"]["count"] == 2
    assert got["autotools_aux_missing"]["examples"] == ["config.sub", "config.guess"]
    assert "autoreconf" in got["autotools_aux_missing"]["suggestion"]


def test_a_build_that_runs_autoconf_without_install_is_the_repositorys_to_fix():
    # GangSTR's CMakeLists runs plain `autoreconf` on htslib 1.11, which needs
    # `autoreconf -i`; the step is the repository's own and the fix is one flag.
    # Unclassified, the report said "the cause could not be classified", which
    # told the maintainer nothing.
    log = ("#10 33.43 configure.ac: error: required file 'config.sub' not found\n"
           "#10 33.44 configure.ac: error: required file 'config.guess' not found\n"
           "#10 33.44 configure.ac:   try running autoreconf --install\n")
    assert "autotools_aux_missing" in ids(log)
    assert d.fault_of("autotools_aux_missing") == "author"
    assert "Re-verifying after updating the repository is free" in d.install_fault_sentence(["author"])


def test_a_file_the_build_reads_but_the_commit_lacks_is_named_and_is_the_repositorys():
    # The first history check: a hand-written STRspy recipe unzipped the database the
    # author added six weeks after v2.0. At the first v2.0 commit the build
    # stopped there and the report said the cause could not be classified.
    log = ("#11 [7/8] RUN unzip -oq db-v2/STRspy2.0-DB.zip -d db\n"
           "#11 0.139 unzip:  cannot find or open db-v2/STRspy2.0-DB.zip, db-v2/STRspy2.0-DB.zip.zip or db-v2/STRspy2.0-DB.zip.ZIP.\n")
    found = ids(log)
    assert "repo_file_missing" in found
    assert found["repo_file_missing"]["examples"] == ["db-v2/STRspy2.0-DB.zip"]
    assert d.fault_of("repo_file_missing") == "author"


def test_the_image_the_build_was_meant_to_produce_is_not_a_base_image_we_failed_to_pull():
    # After a failed build, `docker run toolimg:ci` printed "pull access denied
    # for toolimg", which read as a base image STRhub could not pull — ours to
    # fix, on a run that never happened. The run legs no longer run without an
    # image; the rule must not misread the line either.
    assert "base_image_missing" not in ids(
        "docker: Error response from daemon: pull access denied for toolimg, repository does not exist\n")
    assert "base_image_missing" in ids(
        "docker: Error response from daemon: pull access denied for ghcr.io/x/y, repository does not exist\n")


def test_a_download_that_fails_in_the_build_is_named_with_its_address():
    """STRsearch's Dockerfile fetches USEARCH with a licence link from 2019;
    the build stopped with no explanation in the report."""
    log = ('#14 ERROR: process "/bin/sh -c wget --quiet https://drive5.com/cgi-bin/upload3.py?license=2019110501245926689 '
           '-O /usr/bin/usearch  && chmod +x /usr/bin/usearch" did not complete successfully: exit code: 8\n')
    issues = d.diagnose(log)
    ids = [i["id"] for i in issues]
    assert "build_download_failed" in ids
    hit = next(i for i in issues if i["id"] == "build_download_failed")
    assert "drive5.com" in (hit.get("title") or "") + " ".join(map(str, hit.get("matches") or hit.get("examples") or []))
    assert d.fault_of("build_download_failed") is None


def test_a_python_exception_the_tool_raised_is_named():
    """NanoRepeat died on a numpy TypeError and the report said only that the
    time limit was reached."""
    log = ("  File \"/usr/local/lib/python3.11/site-packages/NanoRepeat/split_alleles.py\", line 184\n"
           "TypeError: only 0-dimensional arrays can be converted to Python scalars\n")
    ids = {i["id"]: i for i in d.diagnose(log)}
    assert "python_exception" in ids
    assert "TypeError: only 0-dimensional" in ids["python_exception"]["title"]
    assert d.fault_of("python_exception") is None
    # Covered by their own rules, not double-counted as generic exceptions.
    ids = {i["id"] for i in d.diagnose("ModuleNotFoundError: No module named 'distutils'\n")}
    assert ids == {"missing_module"}
    # "Error: ..." alone is how many tools print, not a Python exception.
    assert "python_exception" not in {i["id"] for i in d.diagnose("Error: could not open file x\n")}


def test_cmake_missing_package_bintray_download_and_linker_missing_library():
    # ExpansionHunter: CMake FindZLIB fails when zlib1g-dev is missing.
    eh_log = (
        "#11 0.448 CMake Error at /usr/share/cmake-3.22/Modules/FindPackageHandleStandardArgs.cmake:230 (message):\n"
        "#11 0.448   Could NOT find ZLIB (missing: ZLIB_LIBRARY ZLIB_INCLUDE_DIR)\n"
    )
    eh_got = ids(eh_log)
    assert "cmake_package_missing" in eh_got
    assert eh_got["cmake_package_missing"]["examples"] == ["ZLIB"]
    assert "zlib1g-dev" in eh_got["cmake_package_missing"]["suggestion"]
    assert d.fault_of("cmake_package_missing") == "author"

    # ExpansionHunterDenovo: CMake download from retired dl.bintray.com fails.
    ehdn_log = (
        "#11 2.360 -- Downloading Boost from https://dl.bintray.com/boostorg/release/1.67.0/source/boost_1_67_0.tar.bz2\n"
        "#11 2.512   file DOWNLOAD HASH mismatch\n"
        "#11 2.512   Download failed.  Status: 22 \"HTTP response code said error\"\n"
    )
    ehdn_got = ids(ehdn_log)
    assert "build_download_failed" in ehdn_got
    assert "https://dl.bintray.com/boostorg/release/1.67.0/source/boost_1_67_0.tar.bz2" in ehdn_got["build_download_failed"]["examples"]
    assert "dl.bintray.com" in ehdn_got["build_download_failed"]["suggestion"]

    # Linker missing -lhts / -lz.
    ld_log = "/usr/bin/ld: cannot find -lhts: No such file or directory\ncollect2: error: ld returned 1 exit status\n"
    ld_got = ids(ld_log)
    assert "missing_library" in ld_got
    assert ld_got["missing_library"]["examples"] == ["hts"]
    assert d.fault_of("missing_library") == "author"


def test_broken_tarball_extract_and_clean_path_messages():
    ext_log = (
        "-- Downloading...\n"
        "-- Using src='https://boostorg.jfrog.io/artifactory/main/release/1.73.0/source/boost_1_73_0.tar.bz2'\n"
        "bzip2: (stdin) is not a bzip2 file.\n"
        "CMake Error at extract-boost.cmake:42 (message): error: extract of '/opt/tool/build/boost_1_73_0.tar.bz2' failed\n"
    )
    got_ext = ids(ext_log)
    assert "build_download_failed" in got_ext
    assert any("boost_1_73_0.tar.bz2" in ex for ex in got_ext["build_download_failed"]["examples"])

    gz_log = "gzip: stdin: not in gzip format\ntar: This does not look like a tar archive\n"
    assert "build_download_failed" in ids(gz_log)

    for sample_log, rule_id in (
        ("bash: line 1: mybin: command not found\n", "cmd_not_found"),
        ("ModuleNotFoundError: No module named 'pysam'\n", "missing_module"),
        ("ImportError: cannot import name 'foo' from 'bar'\n", "import_error"),
        ("docker: Error response from daemon: pull access denied for ghcr.io/x/y\n", "base_image_missing"),
    ):
        diag = ids(sample_log)[rule_id]
        sug = diag.get("suggestion", "")
        assert "nothing was added to it" not in sug
        assert "Dockerfile" not in sug
