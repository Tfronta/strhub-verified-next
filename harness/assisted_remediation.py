"""Deterministic, tool-agnostic Track 2 ("Runs with adjustments") remediation.

ARCHITECTURAL INVARIANTS (ENFORCED BY `tests/test_no_forcing_guardrails.py`):
  1. ZERO AD-HOC / PER-TOOL LOGIC: Never branch on tool name, slug, author, or
     repository URL. Every rule below triggers solely on generic, observable
     structural facts (compiler/linker/pip diagnostics, standard root packaging
     manifests, `.gitmodules`, or single positional read-file tokens).
  2. ZERO SOURCE CODE MODIFICATION: The upstream checkout is NEVER edited or
     patched, and is mounted strictly read-only (`:/app:ro`) at runtime. Tools
     that require editing source files or custom config templates belong to
     Manual Verification (Level 2).
  3. STRICT TRACK SEPARATION: Track 1's `gates`, `verdict`, and `procedure_review`
     are NEVER mutated. Track 2 runs at most once (`MAX_ASSISTED_ATTEMPTS == 1`)
     in an isolated `work/assisted/` workspace and records its full delta under
     `assisted_run` so reviewers, users, and authors see both what failed
     literally and the exact adjustments that make the commit run.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import datasets as datasets_lib  # noqa: E402
import diagnose_log  # noqa: E402
import documented_install  # noqa: E402
import fidelity  # noqa: E402
import input_provenance  # noqa: E402
from prepare import example_wrapper, unwrap_example  # noqa: E402

SCHEMA = "strhub-assisted-remediation/1"
MAX_ASSISTED_ATTEMPTS = 1
ROOT = pathlib.Path(__file__).resolve().parent.parent

#: Closed generic table mapping missing standard build executables in Ubuntu 22.04
#: to their canonical Debian/Ubuntu apt package names.
_CMD_TO_APT: dict[str, tuple[str, ...]] = {
    "cmake": ("cmake",),
    "autoreconf": ("autoconf", "automake", "libtool", "pkg-config"),
    "aclocal": ("autoconf", "automake", "libtool"),
    "autoconf": ("autoconf", "automake", "libtool"),
    "automake": ("autoconf", "automake", "libtool"),
    "libtoolize": ("libtool",),
    "libtool": ("libtool",),
    "pkg-config": ("pkg-config",),
    "cargo": ("cargo",),
    "rustc": ("cargo",),
}

#: Standard Ubuntu 22.04 C/C++ build toolchain & compression/TLS/unit-test `-dev`
#: headers. Because `make` / `./configure` / `cmake` abort at the FIRST missing
#: executable or header (`autoreconf` -> `zlib.h` -> `bzlib.h` -> `lzma.h` ->
#: `curl/curl.h` -> `cmake` -> `GTest`), a single-pass (`MAX_ASSISTED_ATTEMPTS == 1`)
#: native C/C++ build supplies this standard Debian/Ubuntu C/C++ bundle together.
_STANDARD_NATIVE_CPP_APT: tuple[str, ...] = (
    "cmake",
    "autoconf",
    "automake",
    "libtool",
    "pkg-config",
    "zlib1g-dev",
    "libbz2-dev",
    "liblzma-dev",
    "libdeflate-dev",
    "libcurl4-openssl-dev",
    "libssl-dev",
    "libgtest-dev",
)
_NATIVE_BUILD_CMD_RE = re.compile(r"\b(?:make|cmake|autoreconf|autoconf|configure|g\+\+|gcc|clang\+\+)\b")
_GIT_SSH_LOG_RE = re.compile(
    r"(?:git@github\.com:|Permission denied \(publickey\)|Host key verification failed)",
    re.I,
)

#: Closed generic table mapping missing C/C++ headers, CMake Find modules, or
#: linker flags in `log_build.txt` to standard Ubuntu 22.04 `-dev` packages.
_BUILD_LOG_APT_RULES: tuple[tuple[re.Pattern[str], tuple[str, ...], str], ...] = (
    (re.compile(r"(?:zlib\.h:\s*No such file|Could NOT find ZLIB|cannot find -lz\b)", re.I),
     ("zlib1g-dev",), "zlib development headers (`zlib1g-dev`)"),
    (re.compile(r"(?:bzlib\.h:\s*No such file|Could NOT find BZip2|cannot find -lbz2\b)", re.I),
     ("libbz2-dev",), "bzip2 development headers (`libbz2-dev`)"),
    (re.compile(r"(?:lzma\.h:\s*No such file|Could NOT find LibLZMA|cannot find -llzma\b)", re.I),
     ("liblzma-dev",), "LZMA/xz development headers (`liblzma-dev`)"),
    (re.compile(r"(?:libdeflate\.h:\s*No such file|Could NOT find Deflate|cannot find -ldeflate\b)", re.I),
     ("libdeflate-dev",), "libdeflate development headers (`libdeflate-dev`)"),
    (re.compile(r"(?:curl/curl\.h:\s*No such file|Could NOT find CURL|cannot find -lcurl\b)", re.I),
     ("libcurl4-openssl-dev",), "libcurl development headers (`libcurl4-openssl-dev`)"),
    (re.compile(r"(?:htslib/\w+\.h:\s*No such file|cannot find -lhts\b)", re.I),
     ("libhts-dev",), "HTSlib development headers (`libhts-dev`)"),
    (re.compile(r"(?:openssl/\w+\.h:\s*No such file|Could NOT find OpenSSL|cannot find -l(?:ssl|crypto)\b)", re.I),
     ("libssl-dev",), "OpenSSL development headers (`libssl-dev`)"),
    (re.compile(r"(?:(?:n?curses)\.h:\s*No such file|cannot find -l(?:n?cursesw?)\b)", re.I),
     ("libncurses5-dev",), "ncurses development headers (`libncurses5-dev`)"),
)

_SAFE_REL_SUBDIR = re.compile(r"^[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)*$")
_REMOTE_PIP_DOC_RE = re.compile(
    r"(?:python3?\s+-m\s+)?pip3?\s+install\b[^\n#]*(?:git\+(?:https?|ssh|git)://|git://|"
    r"https?://(?:www\.)?(?:github|gitlab|bitbucket)\.(?:com|org)/[\w.-]+/[\w.-]+/(?:archive|tarball|zipball|-/archive)/)\S+",
    re.I,
)
_VALID_PLATFORM_OVERRIDES = {"short_reads", "long_reads"}


def _normalize_platform_override(raw: str | None) -> str | None:
    val = str(raw or "").strip().lower()
    return val if val in _VALID_PLATFORM_OVERRIDES else None


def _detect_read_kind(proposal: dict | None, manifest: dict | None, raw_run_cmd: str) -> str | None:
    it = ((proposal or {}).get("input_type") or {}) if isinstance(proposal, dict) else {}
    if it.get("unsupported"):
        return None
    stmts_in = ((it.get("statements") or {}).get("inputs") or [])
    for entry in stmts_in:
        if isinstance(entry, dict) and entry.get("kind") in ("bam", "fastq"):
            return str(entry["kind"])
    if raw_run_cmd:
        if re.search(r"\.(?:bam|cram)\b|--?(?:bams?|crams?)\b|\bfrom_bam\b", raw_run_cmd, re.I):
            return "bam"
        if re.search(r"\.f(?:ast)?q(?:\.gz)?\b|--?(?:f(?:ast)?qs?\d?)\b|\bfrom_fastq\b", raw_run_cmd, re.I):
            return "fastq"
    inp_t = str((((manifest or {}).get("inputs") or {}).get("type")) or "")
    if "bam" in inp_t:
        return "bam"
    if "fastq" in inp_t:
        return "fastq"
    sig = it.get("signals") or {}
    if sig.get("bam") or sig.get("fastq"):
        return "bam" if (sig.get("bam") or 0) >= (sig.get("fastq") or 0) else "fastq"
    return None


def _is_platform_undeclared(
    proposal: dict | None,
    manifest: dict | None,
    review: dict | None,
    read_kind: str | None,
) -> bool:
    if read_kind not in ("bam", "fastq"):
        return False
    it = ((proposal or {}).get("input_type") or {}) if isinstance(proposal, dict) else {}
    if it.get("unsupported"):
        return False
    if it.get("platform_how") == "counted":
        return True
    rev = review if isinstance(review, dict) else {}
    if rev.get("blocker") == "input_platform_unproven":
        return True
    if any(isinstance(a, dict) and a.get("code") == "input_platform_unproven" for a in (rev.get("amendments") or [])):
        return True
    inp_t = (((manifest or {}).get("inputs") or {}).get("type")) if isinstance(manifest, dict) else None
    if not inp_t and it.get("platform_how") not in ("stated", "multi_stated"):
        return True
    return False


def _resolve_override_input_type(norm_override: str, read_kind: str) -> str:
    if norm_override == "long_reads":
        return "ont-bam-hg38" if read_kind == "bam" else "ont-fastq"
    return "illumina-bam-hg38" if read_kind == "bam" else "illumina-str-fastq"


def _detect_remote_git_pip_in_docs(proposal: dict | None, inst_info: dict | None) -> str | None:
    if isinstance(inst_info, dict) and isinstance(inst_info.get("remote_git_install"), dict):
        txt = str(inst_info["remote_git_install"].get("text") or "").strip()
        if txt:
            return txt
    if not isinstance(proposal, dict):
        return None
    for doc in proposal.get("source_documents") or []:
        if not isinstance(doc, dict) or doc.get("origin") == "wiki":
            continue
        m = _REMOTE_PIP_DOC_RE.search(str(doc.get("text") or ""))
        if m:
            return " ".join(m.group(0).strip().split())
    m_rd = _REMOTE_PIP_DOC_RE.search(str(proposal.get("readme_text") or ""))
    if m_rd:
        return " ".join(m_rd.group(0).strip().split())
    return None


def _distinct_loci_from_content(ct_doc: dict | None) -> int:
    if not isinstance(ct_doc, dict):
        return 0
    outs = ct_doc.get("outputs") or []
    if not outs or not isinstance(outs[0], dict):
        return 0
    st = outs[0].get("stats") or {}
    return int(st.get("distinct_str_loci") or st.get("distinct_loci") or 0)


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for x in items:
        if x and x not in seen:
            seen.add(x)
            out.append(x)
    return out


def _assisted_rewrite_command(
    raw_cmd: str,
    input_type: str | None,
    regions: str | None,
    *,
    tree_paths: set[str] | None = None,
    repo_url: str = "",
) -> tuple[str, str | None, list[dict]]:
    """Apply generic CLI adjustments (parent-folder prefix resolution, `key=file`
    input/regions/reference bindings, and single- or multi-sample positional read
    collapsing) when the strict profile left inputs unsubstituted."""
    eff_regions = regions
    adjustments: list[dict] = []
    if not input_type or not raw_cmd or raw_cmd.strip().startswith("true"):
        return raw_cmd, eff_regions, adjustments

    ds = datasets_lib.resolve(input_type)
    canonical = (ds or {}).get("canonical_input")
    if not canonical:
        return raw_cmd, eff_regions, adjustments

    working_cmd = raw_cmd

    # Pre-step 1: strip trailing variadic ellipsis marker (`...` or `…`)
    m_ell = re.search(r"\s+(\.\.\.|…)\s*$", working_cmd)
    if m_ell:
        tok_ell = m_ell.group(1)
        working_cmd = working_cmd[:m_ell.start()].rstrip()
        adjustments.append({
            "rule_id": "positional_reads_arg",
            "category": "cli_invocation",
            "what_failed_strict": f"The documented command ends with a variadic ellipsis marker (`{tok_ell}`).",
            "adjustment_applied": f"Removed trailing `{tok_ell}` synopsis marker for single-sample execution.",
            "author_fix": "Provide a concrete copy-pasteable single-sample command without ellipsis markers in README.md.",
        })

    # Pre-step 2: resolve `<repo_dir>/...` parent-directory prefix when `<repo_dir>` is the
    # cloned repository's own folder name and does not exist as a subfolder inside the tree.
    repo_clean = (repo_url or "").rstrip("/")
    repo_dir = repo_clean.rsplit("/", 1)[-1].removesuffix(".git") if "/" in repo_clean else ""
    if repo_dir and tree_paths:
        top_entries = {p.split("/", 1)[0] for p in tree_paths if p}
        if repo_dir not in top_entries:
            try:
                _probe_toks = fidelity.tokens(working_cmd)
            except ValueError:
                _probe_toks = []
            if _probe_toks:
                prefix_changes: list[tuple[int, int, str, str]] = []
                for idx, m in enumerate(fidelity.TOKEN.finditer(working_cmd)):
                    raw_t = m.group()
                    if (m.start() and not working_cmd[m.start() - 1].isspace()) or (
                        m.end() < len(working_cmd) and not working_cmd[m.end()].isspace()
                    ):
                        continue
                    q = raw_t[0] if len(raw_t) > 1 and raw_t[0] == raw_t[-1] and raw_t[0] in "'\"" else ""
                    val = raw_t[1:-1] if q else raw_t
                    if val.startswith(f"{repo_dir}/"):
                        rest = val[len(repo_dir) + 1:]
                        if rest and ".." not in rest.split("/"):
                            new_val = f"./{rest}" if idx == 0 else rest
                            repl = f"{q}{new_val}{q}" if q else new_val
                            prefix_changes.append((m.start(), m.end(), raw_t, repl))
                if prefix_changes:
                    for st_i, en_i, _, repl in reversed(prefix_changes):
                        working_cmd = working_cmd[:st_i] + repl + working_cmd[en_i:]
                    examples_str = ", ".join(f"`{orig}`" for _, _, orig, _ in prefix_changes[:2])
                    adjustments.append({
                        "rule_id": "repo_root_prefix",
                        "category": "cli_invocation",
                        "what_failed_strict": (
                            f"Command paths ({examples_str}) prefix the parent folder `{repo_dir}/`, "
                            "assuming invocation from one directory above `git clone`."
                        ),
                        "adjustment_applied": (
                            f"Resolved `{repo_dir}/...` paths relative to the cloned repository root."
                        ),
                        "author_fix": (
                            f"Write paths relative to the repository root after `cd {repo_dir}` in README.md."
                        ),
                    })

    strict_rw = fidelity.rewrite(
        working_cmd, input_type, regions=eff_regions, one_sample=False, strict_only=True
    )
    if f"/data/in/{canonical}" in strict_rw["command"] and not strict_rw["limitations"]:
        base_cmd = strict_rw["command"]
    else:
        # Case 5a: comma-separated sample list (`--bams a.bam,b.bam`) collapsed via one_sample=True
        one_rw = fidelity.rewrite(
            working_cmd, input_type, regions=eff_regions, one_sample=True, strict_only=True
        )
        if f"/data/in/{canonical}" in one_rw["command"] and not one_rw["limitations"]:
            adjustments.append({
                "rule_id": "positional_reads_arg",
                "category": "cli_invocation",
                "what_failed_strict": "The documented command passes a multi-sample comma-separated input list.",
                "adjustment_applied": f"Collapsed the multi-sample input list to the single reference sample `/data/in/{canonical}`.",
                "author_fix": "Include a single-sample invocation example in README.md alongside multi-sample syntax.",
            })
        base_cmd = one_rw["command"]

    def _read_kind(p: str) -> str:
        if re.search(r"\.f(?:ast)?q(?:\.gz)?$", p, re.I):
            return "fastq"
        if re.search(r"\.cram(?:\.gz)?$", p, re.I):
            return "cram"
        return "bam"

    # Case 5b-equals: `key=file` / `--flag=file` (`=`-joined) read, reference, or regions file parameters
    try:
        _eq_toks = fidelity.tokens(base_cmd)
    except ValueError:
        return base_cmd, eff_regions, adjustments

    eq_changes: list[tuple[int, int, str]] = []
    has_read_bound = f"/data/in/{canonical}" in base_cmd
    has_ref_bound = "/data/ref/" in base_cmd
    has_reg_bound = "/data/in/regions" in base_cmd
    ref_mount = ((ds or {}).get("reference_genome") or {}).get("mount_path")

    for idx, m in enumerate(fidelity.TOKEN.finditer(base_cmd)):
        if idx == 0:
            continue
        raw_tok = m.group()
        if (m.start() and not base_cmd[m.start() - 1].isspace()) or (
            m.end() < len(base_cmd) and not base_cmd[m.end()].isspace()
        ):
            continue
        oq = raw_tok[0] if len(raw_tok) > 1 and raw_tok[0] == raw_tok[-1] and raw_tok[0] in "'\"" else ""
        val = raw_tok[1:-1] if oq else raw_tok
        if "=" not in val:
            continue
        lhs, rhs = val.split("=", 1)
        rq = rhs[0] if len(rhs) > 1 and rhs[0] == rhs[-1] and rhs[0] in "'\"" else ""
        rval = rhs[1:-1] if rq else rhs
        if not lhs or not rval or rval.startswith("/data/") or re.search(r"\bpath/to/", rval, re.I):
            continue
        if re.search(r"(?:^|[-_])out(?:put|dir|_dir|-dir|_prefix|-prefix)?$", lhs, re.I):
            continue

        new_rval: str | None = None
        if (
            not has_read_bound
            and fidelity.READ_PATH.fullmatch(rval)
            and _read_kind(rval) == _read_kind(canonical)
            and rval.endswith(".gz") == canonical.endswith(".gz")
        ):
            new_rval = f"/data/in/{canonical}"
            has_read_bound = True
            adjustments.append({
                "rule_id": "equals_file_arg",
                "category": "cli_invocation",
                "what_failed_strict": f"Parameter `{raw_tok}` uses `=`-joined syntax outside the literal flag table.",
                "adjustment_applied": f"Bound `{lhs}` to reference sample `{new_rval}`.",
                "author_fix": "Include a space-separated CLI flag example or small sample file in README.md.",
            })
        elif (
            not has_ref_bound
            and ref_mount
            and fidelity.REFERENCE_PATH.fullmatch(rval)
            and not (
                (ds or {}).get("reference") == "hg38"
                and re.search(r"(?:hg19|grch37|b37|hs37d5)(?![a-z0-9])", rval, re.I)
            )
        ):
            new_rval = ref_mount
            has_ref_bound = True
            adjustments.append({
                "rule_id": "equals_file_arg",
                "category": "cli_invocation",
                "what_failed_strict": f"Reference parameter `{raw_tok}` uses `=`-joined syntax outside the literal flag table.",
                "adjustment_applied": f"Bound `{lhs}` to the public GRCh38 reference genome.",
                "author_fix": "Document standard reference flags (e.g. `--fasta hg38.fa`) in README.md.",
            })
        elif (
            not has_reg_bound
            and re.fullmatch(r"[\w./-]+\.bed", rval, re.I)
            and rval not in (tree_paths or set())
        ):
            cand_reg = eff_regions or ("bed4" if "bed4" in ((ds or {}).get("regions") or {}) else None)
            reg_src = ((ds or {}).get("regions") or {}).get(cand_reg or "")
            if reg_src and cand_reg:
                new_rval = "/data/in/regions" + pathlib.PurePosixPath(reg_src).suffix
                eff_regions = cand_reg
                has_reg_bound = True
                adjustments.append({
                    "rule_id": "equals_file_arg",
                    "category": "cli_invocation",
                    "what_failed_strict": (
                        f"Parameter `{raw_tok}` references an external `.bed` file `{rval}` not shipped in the commit."
                    ),
                    "adjustment_applied": f"Bound `{lhs}` to STRhub's public reference panel `{new_rval}`.",
                    "author_fix": f"Ship a small example `.bed` file in the repository or document standard `--regions` flags.",
                })

        if new_rval is not None:
            rebuilt = f"{lhs}={rq}{new_rval}{rq}" if rq else f"{lhs}={new_rval}"
            repl = f"{oq}{rebuilt}{oq}" if oq else rebuilt
            eq_changes.append((m.start(), m.end(), repl))

    if eq_changes:
        for st_i, en_i, repl in reversed(eq_changes):
            base_cmd = base_cmd[:st_i] + repl + base_cmd[en_i:]

    if f"/data/in/{canonical}" in base_cmd:
        return base_cmd, eff_regions, adjustments

    # Case 5b-positional: 1 or 2+ homogeneous positional read-file tokens (`tool sample.bam` or `tool s1.bam s2.bam`)
    try:
        toks = fidelity.tokens(base_cmd)
    except ValueError:
        return base_cmd, eff_regions, adjustments

    positional_matches: list[tuple[int, int, str, str, str]] = []
    for idx, m in enumerate(fidelity.TOKEN.finditer(base_cmd)):
        if idx == 0:
            continue
        raw_tok = m.group()
        if (m.start() and not base_cmd[m.start() - 1].isspace()) or (
            m.end() < len(base_cmd) and not base_cmd[m.end()].isspace()
        ):
            continue
        val = raw_tok[1:-1] if len(raw_tok) > 1 and raw_tok[0] == raw_tok[-1] and raw_tok[0] in "'\"" else raw_tok
        prev = toks[idx - 1] if idx else ""
        if prev in fidelity.OUTPUT_FLAGS or val.startswith("/data/"):
            continue
        if fidelity.READ_PATH.fullmatch(val) and _read_kind(val) == _read_kind(canonical) and val.endswith(".gz") == canonical.endswith(".gz"):
            positional_matches.append((m.start(), m.end(), raw_tok, val, prev))

    if len(positional_matches) == 1:
        start, end, orig_tok, _, prev_tok = positional_matches[0]
        target = f"/data/in/{canonical}"
        repl = orig_tok[0] + target + orig_tok[-1] if orig_tok[0] in "'\"" else target
        rewritten = base_cmd[:start] + repl + base_cmd[end:]
        if prev_tok.startswith("-"):
            adjustments.append({
                "rule_id": "positional_reads_arg",
                "category": "cli_invocation",
                "what_failed_strict": (
                    f"Read-file argument `{orig_tok}` passed to tool-specific flag `{prev_tok}` "
                    "is outside the closed literal input-flag table."
                ),
                "adjustment_applied": f"Bound `{prev_tok} {orig_tok}` to `{target}`.",
                "author_fix": (
                    f"Ship a small example file at `{orig_tok}` in the repository so `{prev_tok} {orig_tok}` "
                    "runs verbatim, or document a standard input flag (e.g. `--bam` / `-i`) if supported."
                ),
            })
        else:
            adjustments.append({
                "rule_id": "positional_reads_arg",
                "category": "cli_invocation",
                "what_failed_strict": (
                    f"Positional read-file argument `{orig_tok}` has no explicit input flag, "
                    "so the literal profile refused to guess it."
                ),
                "adjustment_applied": f"Bound positional read-file token `{orig_tok}` to `{target}`.",
                "author_fix": (
                    "Document an explicit input flag (e.g. `--bam` / `-i`) if supported, or ship a small "
                    f"example file at `{orig_tok}` in the repository so the documented command runs verbatim."
                ),
            })
        return rewritten, eff_regions, adjustments

    if len(positional_matches) >= 2:
        is_paired_mates = _read_kind(canonical) == "fastq" and any(
            re.search(r"(?:_R?[12])\.(?:f(?:ast)?q)(?:\.gz)?$", v, re.I)
            for _, _, _, v, _ in positional_matches
        )
        if not is_paired_mates:
            target = f"/data/in/{canonical}"
            rewritten = base_cmd
            for st_i, en_i, _, _, _ in reversed(positional_matches[1:]):
                cut_start = st_i - 1 if st_i > 0 and rewritten[st_i - 1] == " " else st_i
                rewritten = rewritten[:cut_start] + rewritten[en_i:]
            start0, end0, orig0, _, _ = positional_matches[0]
            repl0 = orig0[0] + target + orig0[-1] if orig0[0] in "'\"" else target
            rewritten = rewritten[:start0] + repl0 + rewritten[end0:]
            orig_list = " ".join(t for _, _, t, _, _ in positional_matches)
            adjustments.append({
                "rule_id": "positional_reads_arg",
                "category": "cli_invocation",
                "what_failed_strict": (
                    f"The documented command lists multiple positional sample files (`{orig_list}`), "
                    "which cannot map directly to one single-sample reference slice."
                ),
                "adjustment_applied": (
                    f"Collapsed multi-sample positional arguments (`{orig_list}`) to `{target}`."
                ),
                "author_fix": "Include a single-sample invocation example in README.md alongside multi-sample syntax.",
            })
            return rewritten, eff_regions, adjustments

    return base_cmd, eff_regions, adjustments


def _output_parent_dirs(unwrapped_cmd: str) -> list[str]:
    """Detect relative parent directories written by explicit output flags or
    shell `>` redirection so Track 2 can pre-create them with `mkdir -p`."""
    try:
        toks = fidelity.tokens(unwrapped_cmd)
    except ValueError:
        return []
    dirs: list[str] = []
    for i, raw in enumerate(toks):
        prev = toks[i - 1] if i else ""
        val = raw[1:-1] if len(raw) > 1 and raw[0] == raw[-1] and raw[0] in "'\"" else raw
        if val.startswith(("/", "-", "<")) or ".." in val.split("/"):
            continue
        if prev in ("--out-dir", "--outdir", "--working_path", "--working-path"):
            clean = val.strip("/")
            if clean and _SAFE_REL_SUBDIR.fullmatch(clean):
                dirs.append(clean)
        elif prev in fidelity.OUTPUT_FLAGS or prev == ">":
            parent = str(pathlib.PurePosixPath(val).parent)
            if parent and parent != "." and _SAFE_REL_SUBDIR.fullmatch(parent):
                dirs.append(parent)
    return _dedupe(dirs)


def needs_reference_genome(
    proposal: dict | None,
    manifest: dict | None,
    *,
    platform_override: str = "",
) -> dict | None:
    """Return the dataset's `reference_genome` metadata when a potential Track 2
    assisted command references hg38 / a FASTA mount even though Track 1's
    `procedure_ready` was False (allowing `verify.yml` to cache/stage `work/ref`)."""
    if not isinstance(manifest, dict):
        return None
    raw_cmd, _ = unwrap_example((manifest.get("run") or {}).get("cmd") or "")
    inputs = manifest.get("inputs") or {}
    input_type = inputs.get("type")
    norm_override = _normalize_platform_override(platform_override)
    if not input_type and norm_override:
        rk = _detect_read_kind(proposal, manifest, raw_cmd)
        if rk in ("bam", "fastq"):
            input_type = _resolve_override_input_type(norm_override, rk)
    if not input_type:
        return None
    ds = datasets_lib.resolve(input_type)
    if not ds:
        return None
    tree_paths = set((proposal or {}).get("tree_paths") or [])
    repo_url = (manifest.get("source") or {}).get("repo") or (proposal or {}).get("repo") or ""
    regions = inputs.get("regions") or (fidelity.documented_regions(proposal) if isinstance(proposal, dict) else None)
    candidate_cmd, _, _ = _assisted_rewrite_command(
        raw_cmd, input_type, regions, tree_paths=tree_paths, repo_url=repo_url
    )
    return input_provenance.reference_for(ds, candidate_cmd)


def _detect_missing_apt(build_log_text: str) -> tuple[list[str], list[str]]:
    """Inspect `log_build.txt` for missing standard build tools or `-dev` headers."""
    pkgs: list[str] = []
    reasons: list[str] = []
    issues = diagnose_log.diagnose(build_log_text) if build_log_text else []
    for issue in issues:
        if issue.get("id") == "cmd_not_found":
            for ex in issue.get("examples") or []:
                mapped = _CMD_TO_APT.get(ex.strip().lower())
                if mapped:
                    pkgs.extend(mapped)
                    reasons.append(f"missing command `{ex}`")
    for m_cmd in re.finditer(r"(?:bash:\s*(?:line \d+:\s*)?|/bin/sh:\s*\d*:\s*|make:\s*)([A-Za-z0-9_+-]+):\s*(?:command )?not found", build_log_text):
        cmd_name = m_cmd.group(1).strip().lower()
        if cmd_name in _CMD_TO_APT:
            pkgs.extend(_CMD_TO_APT[cmd_name])
            reasons.append(f"missing command `{cmd_name}`")
    for pattern, rule_pkgs, label in _BUILD_LOG_APT_RULES:
        if pattern.search(build_log_text):
            pkgs.extend(rule_pkgs)
            reasons.append(f"missing {label}")
    return _dedupe(pkgs), _dedupe(reasons)


def _detect_python_floor_upgrade(commands: list[str], build_log_text: str) -> tuple[list[str], dict | None]:
    """If `conda create ... python=3.Y` failed because a dependency declared
    `Requires-Python >=3.X` (X > Y), bump `python=3.Y` to a compatible minor."""
    req_minors = [int(m.group(1)) for m in re.finditer(r"Requires-Python\s*>=\s*3\.(\d+)", build_log_text)]
    if not req_minors:
        return commands, None
    needed_minor = max(10, min(max(req_minors), 11))
    updated: list[str] = []
    changed_from: str | None = None
    for cmd in commands:
        m_py = re.search(r"\bpython=3\.(\d+)\b", cmd)
        if m_py and re.match(r"^(?:conda|mamba)\s+create\b", cmd) and int(m_py.group(1)) < max(req_minors):
            changed_from = f"3.{m_py.group(1)}"
            updated.append(re.sub(r"\bpython=3\.\d+\b", f"python=3.{needed_minor}", cmd, count=1))
        else:
            updated.append(cmd)
    if not changed_from:
        return commands, None
    return updated, {
        "rule_id": "python_floor_conflict",
        "category": "environment",
        "what_failed_strict": (
            f"README specifies `python={changed_from}`, but package metadata on PyPI requires "
            f"`Python >= 3.{min(req_minors)}`."
        ),
        "adjustment_applied": f"Updated Conda environment Python version from `{changed_from}` to `3.{needed_minor}`.",
        "author_fix": f"Update `python={changed_from}` to `python=3.{needed_minor}` in the README installation block.",
    }


def _build_assisted_dockerfile(
    install_commands: list[str],
    *,
    uses_conda: bool,
    conda_env: str | None,
    venv_activate: str | None,
    extra_apt: list[str],
    git_https_rewrite: bool = False,
) -> str:
    lines = ["# Assisted remediation carrier: strhub-assisted-remediation/1 (Track 2 rehearsal)."]
    lines += documented_install.base_lines(uses_conda)
    if extra_apt:
        lines.append(
            "RUN " + json.dumps([
                "bash", "-c",
                "apt-get update && apt-get install -y --no-install-recommends " + " ".join(extra_apt),
            ])
        )
    if git_https_rewrite:
        lines.append(
            "RUN " + json.dumps([
                "git", "config", "--global", "url.https://github.com/.insteadOf", "git@github.com:",
            ])
        )
    lines += ['COPY [".", "/opt/tool"]', "WORKDIR /opt/tool"]
    script = "set -eo pipefail\n" + "\n".join(install_commands) + "\n"
    lines.append("RUN " + json.dumps(["bash", "-lc", script]))
    if conda_env:
        lines.append("RUN " + json.dumps(["bash", "-c", f"echo 'conda activate {conda_env}' > /etc/profile.d/zz-strhub-env.sh"]))
    if venv_activate:
        lines.append("RUN " + json.dumps(["bash", "-c", f"echo 'source {venv_activate}' >> /etc/profile.d/zz-strhub-env.sh"]))
    lines.append('RUN ["bash", "-c", "echo \'export PATH=\\"$PATH:/opt/tool:/opt/tool/bin:/opt/tool/build:/opt/tool/build/bin\\"\' >> /etc/profile.d/zz-strhub-path.sh"]')
    lines.append('ENTRYPOINT ["/bin/bash", "-lc"]')
    return "\n".join(lines) + "\n"


def _build_readme_suggestion(
    repo_url: str,
    init_submodules: bool,
    extra_apt: list[str],
    git_https_rewrite: bool,
    install_commands: list[str],
    mkdir_dirs: list[str],
    display_run_cmd: str,
) -> str:
    clone_flag = "--recursive " if init_submodules else ""
    repo_clean = (repo_url or "https://github.com/owner/tool").rstrip("/")
    repo_dir = repo_clean.rsplit("/", 1)[-1].removesuffix(".git")
    inst_lines: list[str] = []
    if extra_apt:
        inst_lines.append("sudo apt-get update && sudo apt-get install -y " + " ".join(extra_apt))
    if git_https_rewrite:
        inst_lines.append('git config --global url."https://github.com/".insteadOf "git@github.com:"')
    inst_lines.append(f"git clone {clone_flag}{repo_clean}")
    inst_lines.append(f"cd {repo_dir}")
    inst_lines.extend(install_commands)
    usage_lines: list[str] = []
    for d in mkdir_dirs:
        usage_lines.append(f"mkdir -p {d}")
    usage_lines.append(display_run_cmd)
    return (
        "## Installation\n\n```bash\n"
        + "\n".join(inst_lines)
        + "\n```\n\n## Usage\n\n```bash\n"
        + "\n".join(usage_lines)
        + "\n```"
    )


def plan_assisted_run(
    proposal: dict | None,
    manifest: dict | None,
    review: dict | None,
    *,
    installs_passed: bool,
    installs_attempted: bool,
    runs_passed: bool,
    io_passed: bool,
    content_passed: bool = True,
    forensic_zero_loci: bool = False,
    platform_override: str = "",
    build_log_text: str = "",
) -> dict | None:
    """Pure planner: inspect Track 1's outcome and return a deterministic Track 2
    plan if and only if at least one of the closed generic rules applies."""
    if not isinstance(proposal, dict) or not isinstance(manifest, dict) or not isinstance(review, dict):
        return None
    if runs_passed and io_passed and content_passed and not forensic_zero_loci:
        return None

    # Never retry hardware/licensing ceilings in Track 2.
    compat = manifest.get("compatibility") or {}
    if any(compat.values()):
        return None
    if build_log_text:
        log_ids = {i.get("id") for i in diagnose_log.diagnose(build_log_text)}
        if log_ids & diagnose_log.HARNESS_INCOMPATIBLE:
            return None

    tree_paths = set(proposal.get("tree_paths") or [])
    if ".dockerignore" in tree_paths:
        return None

    raw_run_cmd, raw_cwd = unwrap_example((manifest.get("run") or {}).get("cmd") or "")
    cwd = raw_cwd or "."
    if not raw_run_cmd or raw_run_cmd.strip().startswith("true"):
        return None

    inputs = manifest.get("inputs") or {}
    input_type = inputs.get("type")
    regions = inputs.get("regions")
    norm_override = _normalize_platform_override(platform_override)
    read_kind = _detect_read_kind(proposal, manifest, raw_run_cmd)
    platform_undeclared = _is_platform_undeclared(proposal, manifest, review, read_kind)

    adjustments: list[dict] = []
    if platform_undeclared:
        if not norm_override or read_kind not in ("bam", "fastq"):
            return None
        input_type = _resolve_override_input_type(norm_override, read_kind)
        if not regions:
            regions = fidelity.documented_regions(proposal)
        plat_human = "Illumina short reads" if norm_override == "short_reads" else "Oxford Nanopore long reads"
        adjustments.append({
            "rule_id": "explicit_platform_override",
            "category": "cli_invocation",
            "what_failed_strict": (
                f"Repository documentation takes `{read_kind.upper()}` input without declaring the expected "
                "sequencing platform (Illumina, Oxford Nanopore, or PacBio HiFi)."
            ),
            "adjustment_applied": (
                f"Applied explicit user-selected sequencing platform override (`{norm_override}` -> "
                f"{plat_human}, dataset `{input_type}`) for Level 2 evaluation."
            ),
            "author_fix": (
                f"Declare the expected sequencing platform (for example {plat_human}) alongside "
                "the example command in `README.md`."
            ),
        })
    elif norm_override and read_kind in ("bam", "fastq"):
        override_ds = _resolve_override_input_type(norm_override, read_kind)
        if override_ds != input_type:
            input_type = override_ds
            plat_human = "Illumina short reads" if norm_override == "short_reads" else "Oxford Nanopore long reads"
            adjustments.append({
                "rule_id": "explicit_platform_override",
                "category": "cli_invocation",
                "what_failed_strict": "Explicit sequencing platform selection requested for Level 2.",
                "adjustment_applied": (
                    f"Applied explicit user-selected sequencing platform override (`{norm_override}` -> "
                    f"{plat_human}, dataset `{input_type}`)."
                ),
                "author_fix": (
                    f"Declare the expected sequencing platform (for example {plat_human}) alongside "
                    "the example command in `README.md`."
                ),
            })

    if not input_type or not datasets_lib.resolve(input_type):
        return None
    inst_info = review.get("installation") or {}
    base_cond = inst_info.get("base_condition") or {}
    doc_cmds = [c["text"] for c in (inst_info.get("commands") or []) if isinstance(c, dict) and c.get("text")]
    uses_conda = bool(base_cond.get("miniforge"))
    conda_env = inst_info.get("conda_environment")
    init_submodules = bool(base_cond.get("submodules"))
    venv_activate: str | None = None
    for c in doc_cmds:
        m_act = re.fullmatch(r"(?:source|\.) (\S+)/bin/activate", c)
        if m_act:
            venv_activate = f"/opt/tool/{m_act.group(1).strip('./')}/bin/activate"

    install_commands = list(doc_cmds)
    extra_apt: list[str] = []
    git_https_rewrite = False
    ssh_files = [str(f) for f in ((proposal.get("build") or {}).get("ssh_urls_in") or []) if f]

    repo_url = (manifest.get("source") or {}).get("repo") or proposal.get("repo") or ""
    assisted_cmd, effective_regions, cli_adjs = _assisted_rewrite_command(
        raw_run_cmd, input_type, regions, tree_paths=tree_paths, repo_url=repo_url
    )
    try:
        pre_toks = fidelity.tokens(assisted_cmd)
    except ValueError:
        pre_toks = []
    first_exe = pre_toks[0] if pre_toks else ""

    # --- Installation remediation (Rules 1, 2, 3, 4) -------------------------
    if not review.get("install_ready"):
        build_info = (proposal.get("build") or {}) if isinstance(proposal.get("build"), dict) else {}
        proposed_conda_file = (
            str(build_info.get("file"))
            if build_info.get("method") == "conda"
            and isinstance(build_info.get("file"), str)
            and build_info.get("file") in tree_paths
            and str(build_info.get("file")).endswith((".yml", ".yaml"))
            else None
        )
        other_root_manifests = {
            "environment.yml", "environment.yaml", "pyproject.toml",
            "setup.py", "Makefile", "CMakeLists.txt",
        } & tree_paths
        needs_repo_script_build = (
            first_exe.startswith("./")
            and "/" in first_exe[2:]
            and first_exe[2:] not in tree_paths
        )
        # Rule 4: standard root packaging manifest or bootstrap script when README install block is missing/unusable
        if "install.sh" in tree_paths and (not other_root_manifests or needs_repo_script_build):
            install_commands = ["bash install.sh"]
            uses_conda = bool("environment.yml" in tree_paths or "environment.yaml" in tree_paths)
            extra_apt = _dedupe([
                *_STANDARD_NATIVE_CPP_APT,
                "wget", "unzip", "bzip2", "default-jre-headless", "libncurses5-dev",
            ])
            adjustments.append({
                "rule_id": "standard_manifest_in_root",
                "category": "environment",
                "what_failed_strict": "No literally copyable installation code block was admitted from README.md.",
                "adjustment_applied": (
                    "Executed root `install.sh` script shipped in the commit with standard Ubuntu 22.04 build packages."
                ),
                "author_fix": "Add a copyable installation block directly to README.md.",
            })
            if ssh_files:
                git_https_rewrite = True
                adjustments.append({
                    "rule_id": "ssh_git_url_in_build",
                    "category": "environment",
                    "what_failed_strict": (
                        f"Build file(s) (`{', '.join(ssh_files)}`) clone public GitHub dependencies via "
                        "`git@github.com:` SSH URLs, which fail without a configured SSH key."
                    ),
                    "adjustment_applied": (
                        'Configured Git HTTPS URL rewrite (`git config --global url."https://github.com/".insteadOf "git@github.com:"`).'
                    ),
                    "author_fix": (
                        f"Replace `git@github.com:` with `https://github.com/` in `{', '.join(ssh_files)}` "
                        "so clean checkouts build without SSH keys."
                    ),
                })
        elif "environment.yml" in tree_paths or "environment.yaml" in tree_paths or proposed_conda_file:
            env_file = (
                "environment.yml"
                if "environment.yml" in tree_paths
                else "environment.yaml"
                if "environment.yaml" in tree_paths
                else str(proposed_conda_file)
            )
            loc_prefix = "root " if "/" not in env_file else ""
            install_commands = [
                f"conda env create --name strhub_assisted --file={env_file}",
                "conda activate strhub_assisted",
            ]
            uses_conda = True
            conda_env = "strhub_assisted"
            adjustments.append({
                "rule_id": "standard_manifest_in_root",
                "category": "environment",
                "what_failed_strict": "No literally copyable installation code block was admitted from README.md.",
                "adjustment_applied": f"Built Conda environment directly from {loc_prefix}`{env_file}` shipped in the commit.",
                "author_fix": f"Add a copyable installation block to README.md:\n`conda env create -n tool -f {env_file} && conda activate tool`.",
            })
        elif "pyproject.toml" in tree_paths or "setup.py" in tree_paths:
            pkg_file = "pyproject.toml" if "pyproject.toml" in tree_paths else "setup.py"
            remote_git_cmd = _detect_remote_git_pip_in_docs(proposal, inst_info)
            if remote_git_cmd:
                ref_short = str((manifest.get("source") or {}).get("ref") or proposal.get("ref") or "")[:12] or "HEAD"
                install_commands = [
                    "python3 -m venv .strhub-venv",
                    "source .strhub-venv/bin/activate",
                    "python -m pip install --upgrade pip",
                    "python -m pip install .",
                ]
                uses_conda = False
                venv_activate = "/opt/tool/.strhub-venv/bin/activate"
                adjustments.append({
                    "rule_id": "remote_git_pip_to_local",
                    "category": "environment",
                    "what_failed_strict": (
                        f"Documentation installs from a remote Git URL (`{remote_git_cmd}`), which can resolve "
                        f"to code different from the audited commit ({ref_short})."
                    ),
                    "adjustment_applied": (
                        f"Installed the exact pinned commit locally (`python -m pip install .` from `{pkg_file}` "
                        "in an isolated Ubuntu 22.04 virtualenv; 0 source-code files modified, current dependencies "
                        "resolved dynamically)."
                    ),
                    "author_fix": (
                        "Document local installation from a cloned checkout (`python3 -m venv .venv && "
                        "source .venv/bin/activate && pip install .`) and pin critical dependency versions "
                        f"in `{pkg_file}` or `requirements.txt`."
                    ),
                })
            else:
                install_commands = [
                    "python3 -m venv .strhub-venv",
                    "source .strhub-venv/bin/activate",
                    "python -m pip install .",
                ]
                uses_conda = False
                venv_activate = "/opt/tool/.strhub-venv/bin/activate"
                adjustments.append({
                    "rule_id": "standard_manifest_in_root",
                    "category": "environment",
                    "what_failed_strict": "No literally copyable installation code block was admitted from README.md.",
                    "adjustment_applied": f"Installed Python package in a clean virtualenv from root `{pkg_file}`.",
                    "author_fix": "Add a copyable installation block to README.md:\n`python3 -m venv .venv && source .venv/bin/activate && pip install .`.",
                })
        elif "Makefile" in tree_paths and "CMakeLists.txt" not in tree_paths:
            install_commands = ["make"]
            extra_apt = list(_STANDARD_NATIVE_CPP_APT)
            adjustments.append({
                "rule_id": "standard_manifest_in_root",
                "category": "environment",
                "what_failed_strict": "No literally copyable installation code block was admitted from README.md.",
                "adjustment_applied": (
                    "Installed standard Ubuntu 22.04 C/C++ build packages and ran `make` against "
                    "the root `Makefile` shipped in the commit."
                ),
                "author_fix": "Add a copyable `make` installation block (plus required `apt` libraries) to README.md.",
            })
            if ssh_files:
                git_https_rewrite = True
                adjustments.append({
                    "rule_id": "ssh_git_url_in_build",
                    "category": "environment",
                    "what_failed_strict": (
                        f"Build file(s) (`{', '.join(ssh_files)}`) clone public GitHub dependencies via "
                        "`git@github.com:` SSH URLs, which fail without a configured SSH key."
                    ),
                    "adjustment_applied": (
                        'Configured Git HTTPS URL rewrite (`git config --global url."https://github.com/".insteadOf "git@github.com:"`).'
                    ),
                    "author_fix": (
                        f"Replace `git@github.com:` with `https://github.com/` in `{', '.join(ssh_files)}` "
                        "so clean checkouts build without SSH keys."
                    ),
                })
        elif "CMakeLists.txt" in tree_paths:
            install_commands = ["cmake -B build -DCMAKE_BUILD_TYPE=Release", "cmake --build build -j2"]
            extra_apt = list(_STANDARD_NATIVE_CPP_APT)
            adjustments.append({
                "rule_id": "standard_manifest_in_root",
                "category": "environment",
                "what_failed_strict": "No literally copyable installation code block was admitted from README.md.",
                "adjustment_applied": (
                    "Installed standard Ubuntu 22.04 C/C++ build packages and ran CMake against "
                    "the root `CMakeLists.txt` shipped in the commit."
                ),
                "author_fix": "Add a copyable CMake installation block (`cmake -B build && cmake --build build`) to README.md.",
            })
            if ssh_files:
                git_https_rewrite = True
                adjustments.append({
                    "rule_id": "ssh_git_url_in_build",
                    "category": "environment",
                    "what_failed_strict": (
                        f"Build file(s) (`{', '.join(ssh_files)}`) clone public GitHub dependencies via "
                        "`git@github.com:` SSH URLs, which fail without a configured SSH key."
                    ),
                    "adjustment_applied": (
                        'Configured Git HTTPS URL rewrite (`git config --global url."https://github.com/".insteadOf "git@github.com:"`).'
                    ),
                    "author_fix": (
                        f"Replace `git@github.com:` with `https://github.com/` in `{', '.join(ssh_files)}` "
                        "so clean checkouts build without SSH keys."
                    ),
                })
        else:
            return None
    elif installs_attempted and not installs_passed:
        # Rule 1: missing standard Ubuntu build tools or `-dev` libraries.
        # Because `make`/`./configure`/`cmake` abort on the first missing tool or header,
        # a single-pass native C/C++ build supplies the standard Ubuntu C/C++ bundle together.
        apt_pkgs, apt_reasons = _detect_missing_apt(build_log_text)
        is_native_build = any(_NATIVE_BUILD_CMD_RE.search(c) for c in install_commands)
        native_pkg_hit = bool(set(apt_pkgs) & (set(_STANDARD_NATIVE_CPP_APT) | {"libhts-dev", "libncurses5-dev"}))
        if apt_pkgs:
            extra_apt = (
                _dedupe(list(_STANDARD_NATIVE_CPP_APT) + apt_pkgs)
                if (is_native_build or native_pkg_hit)
                else apt_pkgs
            )
            adjustments.append({
                "rule_id": "missing_apt_build_tool",
                "category": "environment",
                "what_failed_strict": "Build failed due to undeclared system packages (" + ", ".join(apt_reasons) + ").",
                "adjustment_applied": "Installed standard Ubuntu 22.04 build packages: `" + " ".join(extra_apt) + "`.",
                "author_fix": "Add `sudo apt-get update && sudo apt-get install -y " + " ".join(extra_apt) + "` to README.md.",
            })
        # Rule 1b: public GitHub `git@github.com:` SSH URLs inside build scripts/submodules
        if ssh_files or _GIT_SSH_LOG_RE.search(build_log_text):
            git_https_rewrite = True
            where_ssh = f" (`{', '.join(ssh_files)}`)" if ssh_files else ""
            target_fix = f"`{', '.join(ssh_files)}`" if ssh_files else "build scripts / `.gitmodules`"
            adjustments.append({
                "rule_id": "ssh_git_url_in_build",
                "category": "environment",
                "what_failed_strict": (
                    f"Build step{where_ssh} clones public GitHub dependencies via `git@github.com:` SSH URLs, "
                    "which fail without a configured SSH key."
                ),
                "adjustment_applied": (
                    'Configured Git HTTPS URL rewrite (`git config --global url."https://github.com/".insteadOf "git@github.com:"`).'
                ),
                "author_fix": (
                    f"Replace `git@github.com:` with `https://github.com/` in {target_fix} "
                    "so clean checkouts build without SSH keys."
                ),
            })
        # Rule 2: uninitialized `.gitmodules`
        if ".gitmodules" in tree_paths and not init_submodules:
            init_submodules = True
            adjustments.append({
                "rule_id": "uninitialized_submodules",
                "category": "environment",
                "what_failed_strict": "Repository contains `.gitmodules`, but README.md did not specify `--recursive`.",
                "adjustment_applied": "Initialized Git submodules (`git submodule update --init --recursive`) before building.",
                "author_fix": "Document `git clone --recursive <repo-url>` in README.md.",
            })
        # Rule 3: Conda Python version floor conflict
        if uses_conda:
            install_commands, py_adj = _detect_python_floor_upgrade(install_commands, build_log_text)
            if py_adj:
                adjustments.append(py_adj)
        if not any(a["category"] == "environment" for a in adjustments):
            # Build failed for a reason none of our generic rules can safely fix.
            return None
    elif not installs_attempted and not installs_passed:
        # When Level 1 paused prior to container build (for example awaiting an explicit
        # sequencing platform selection) and the documented install commands invoke standard
        # build tools outside the constant baseline (`cmake`, `autoreconf`, `pkg-config`, `cargo`)
        # without declaring them in `apt`, supply the corresponding Ubuntu 22.04 build packages.
        declared_apt = " ".join(
            c for c in install_commands if re.search(r"\b(?:apt(?:-get)?|conda|mamba)\s+install\b", c)
        ).lower()
        pre_pkgs: list[str] = []
        pre_reasons: list[str] = []
        for cmd_line in install_commands:
            for tool_cmd, mapped in _CMD_TO_APT.items():
                if (
                    re.search(rf"(?:^|[;&|\s]){re.escape(tool_cmd)}(?:\s|$)", cmd_line)
                    and not re.search(rf"\b{re.escape(tool_cmd)}\b", declared_apt)
                ):
                    pre_pkgs.extend(mapped)
                    pre_reasons.append(f"undeclared `{tool_cmd}`")
        pre_pkgs = _dedupe(pre_pkgs)
        pre_reasons = _dedupe(pre_reasons)
        if pre_pkgs:
            is_native_build = any(_NATIVE_BUILD_CMD_RE.search(c) for c in install_commands)
            extra_apt = (
                _dedupe(list(_STANDARD_NATIVE_CPP_APT) + pre_pkgs)
                if is_native_build
                else pre_pkgs
            )
            adjustments.append({
                "rule_id": "missing_apt_build_tool",
                "category": "environment",
                "what_failed_strict": "Install commands invoke undeclared system build packages (" + ", ".join(pre_reasons) + ").",
                "adjustment_applied": "Installed standard Ubuntu 22.04 build packages: `" + " ".join(extra_apt) + "`.",
                "author_fix": "Add `sudo apt-get update && sudo apt-get install -y " + " ".join(extra_apt) + "` to README.md.",
            })
        if ssh_files:
            git_https_rewrite = True
            adjustments.append({
                "rule_id": "ssh_git_url_in_build",
                "category": "environment",
                "what_failed_strict": (
                    f"Build file(s) (`{', '.join(ssh_files)}`) clone public GitHub dependencies via "
                    "`git@github.com:` SSH URLs, which fail without a configured SSH key."
                ),
                "adjustment_applied": (
                    'Configured Git HTTPS URL rewrite (`git config --global url."https://github.com/".insteadOf "git@github.com:"`).'
                ),
                "author_fix": (
                    f"Replace `git@github.com:` with `https://github.com/` in `{', '.join(ssh_files)}` "
                    "so clean checkouts build without SSH keys."
                ),
            })
        if ".gitmodules" in tree_paths and not init_submodules:
            init_submodules = True
            adjustments.append({
                "rule_id": "uninitialized_submodules",
                "category": "environment",
                "what_failed_strict": "Repository contains `.gitmodules`, but README.md did not specify `--recursive`.",
                "adjustment_applied": "Initialized Git submodules (`git submodule update --init --recursive`) before building.",
                "author_fix": "Document `git clone --recursive <repo-url>` in README.md.",
            })

    # Rule 4b: Conda dependency file (`environment.y*ml`) paired with root `setup.py` /
    # `pyproject.toml` where README omitted `pip install .` (so dependencies installed,
    # but the repository's own CLI script was never placed on `$PATH`).
    if (
        review.get("install_ready")
        and uses_conda
        and ("setup.py" in tree_paths or "pyproject.toml" in tree_paths)
        and not any(
            re.search(r"\b(?:pip\s+install|python3?\s+setup\.py\s+(?:install|develop))", c)
            for c in install_commands
        )
    ):
        pkg_manifest = "pyproject.toml" if "pyproject.toml" in tree_paths else "setup.py"
        install_commands.append("python -m pip install --no-deps .")
        adjustments.append({
            "rule_id": "standard_manifest_in_root",
            "category": "environment",
            "what_failed_strict": (
                f"Conda environment commands installed dependencies without installing the repository's "
                f"root Python package (`{pkg_manifest}`), leaving CLI scripts off `$PATH`."
            ),
            "adjustment_applied": (
                "Installed the verified commit's Python package into the Conda environment "
                "(`python -m pip install --no-deps .`)."
            ),
            "author_fix": (
                "Add `pip install --no-deps .` after `conda activate` in README.md (or prefix `./` when "
                "invoking scripts from the cloned directory)."
            ),
        })

    # --- CLI & Runtime remediation (Rules 5 & 6) -----------------------------
    adjustments.extend(cli_adjs)
    regions = effective_regions

    # Rule 5c: bare `.py` script in repository root invoked without `python` or `./`
    # when no root Python packaging manifest installed it onto `$PATH`.
    try:
        cmd_toks = fidelity.tokens(assisted_cmd)
    except ValueError:
        cmd_toks = []
    if (
        cmd_toks
        and "/" not in cmd_toks[0]
        and cmd_toks[0].endswith(".py")
        and cmd_toks[0] in tree_paths
        and "setup.py" not in tree_paths
        and "pyproject.toml" not in tree_paths
    ):
        orig_exe = cmd_toks[0]
        assisted_cmd = f"python3 ./{orig_exe}" + assisted_cmd[len(orig_exe):]
        adjustments.append({
            "rule_id": "positional_reads_arg",
            "category": "cli_invocation",
            "what_failed_strict": f"Command invokes `{orig_exe}` without `./` or `python3`, and `.` is not on `$PATH`.",
            "adjustment_applied": f"Invoked root script explicitly as `python3 ./{orig_exe}`.",
            "author_fix": f"Prefix `python3 ./{orig_exe}` (or `./{orig_exe}`) in README.md.",
        })

    ds = datasets_lib.resolve(input_type) or {}
    canonical = ds.get("canonical_input") or ""
    if not canonical:
        return None
    # Check remaining unresolvable placeholders or wrong assembly before deciding execution
    if re.search(r"(?:hg19|grch37|b37|hs37d5)(?![a-z0-9])", assisted_cmd, re.I) and ds.get("reference") == "hg38":
        return None
    if re.search(r"(?:^|[\s=/'\"])path/to/", assisted_cmd, re.I) or re.search(r"<[^<>]+>", assisted_cmd):
        return None

    input_bound = f"/data/in/{canonical}" in assisted_cmd
    if not input_bound:
        # Only run an unbound documented command when an environment adjustment was already
        # planned (e.g. building Conda from `setup/environment.yml`) so Step 2 surfaces the
        # real installation or missing-path runtime terminal without modifying repo files.
        if not adjustments:
            return None
        adjustments.append({
            "rule_id": "custom_config_diagnostic_run",
            "category": "cli_invocation",
            "what_failed_strict": (
                "The documented command reads paths from internal configuration files or custom arguments "
                "rather than a standard single-sample CLI flag."
            ),
            "adjustment_applied": (
                "Executed the documented command as written in a read-only checkout to surface the exact "
                "installation or runtime error without modifying repository files."
            ),
            "author_fix": (
                "Accept direct CLI file flags (e.g. `--bam sample.bam --out results/`) or ship working relative "
                "example paths in the repository configuration."
            ),
        })

    mkdir_dirs = _output_parent_dirs(assisted_cmd)
    if mkdir_dirs and (not runs_passed or not io_passed):
        # Only log Rule 6 as a primary adjustment if Track 1 already installed and failed at run/io,
        # or include mkdir defensively alongside other adjustments.
        if installs_passed and review.get("may_say_runs") and not adjustments:
            adjustments.append({
                "rule_id": "missing_output_parent_dir",
                "category": "cli_invocation",
                "what_failed_strict": "The documented command writes into a subdirectory that may not exist in a clean checkout.",
                "adjustment_applied": "Pre-created output parent directory (`mkdir -p " + " ".join(mkdir_dirs) + "`).",
                "author_fix": "Add `mkdir -p " + " ".join(mkdir_dirs) + "` before the command in README.md.",
            })
        elif adjustments:
            adjustments.append({
                "rule_id": "missing_output_parent_dir",
                "category": "cli_invocation",
                "what_failed_strict": "Command targets nested output path(s) `" + ", ".join(mkdir_dirs) + "`.",
                "adjustment_applied": "Pre-created output parent directory (`mkdir -p " + " ".join(mkdir_dirs) + "`).",
                "author_fix": "Ensure README.md includes `mkdir -p " + " ".join(mkdir_dirs) + "` or create output directories automatically.",
            })

    panel_fallback_origin: str | None = None
    if (
        not adjustments
        and installs_passed
        and runs_passed
        and (not io_passed or not content_passed or forensic_zero_loci)
        and input_type
        and not str(input_type).endswith("-med")
        and datasets_lib.resolve(f"{input_type}-med")
    ):
        panel_fallback_origin = str(input_type)
        med_type = f"{input_type}-med"
        input_type = med_type
        ds = datasets_lib.resolve(input_type) or ds
        adjustments.append({
            "rule_id": "medical_panel_fallback",
            "category": "cli_invocation",
            "what_failed_strict": (
                f"Execution on the default forensic STR slice (`{panel_fallback_origin}`) produced 0 recognized "
                "forensic panel loci."
            ),
            "adjustment_applied": (
                f"Retried execution in the same built container (without rebuilding Docker) against the "
                f"matching medical STR reference slice (`{med_type}`)."
            ),
            "author_fix": (
                "Declare the target STR panel or expected locus catalog (for example forensic CODIS vs "
                "disease-associated expansion loci) in `README.md`."
            ),
        })

    if not adjustments:
        return None

    exec_inner = (
        "mkdir -p " + " ".join(mkdir_dirs) + " && " + assisted_cmd
        if mkdir_dirs else assisted_cmd
    )
    wrapped_cmd = example_wrapper(exec_inner, cwd)
    dockerfile = _build_assisted_dockerfile(
        install_commands,
        uses_conda=uses_conda,
        conda_env=conda_env,
        venv_activate=venv_activate,
        extra_apt=extra_apt,
        git_https_rewrite=git_https_rewrite,
    )
    ref_genome = input_provenance.reference_for(ds, assisted_cmd)

    needs_rebuild = bool(not installs_passed or any(a["category"] == "environment" for a in adjustments))

    return {
        "schema": SCHEMA,
        "adjustments": adjustments,
        "needs_rebuild": needs_rebuild,
        "uses_conda": uses_conda,
        "conda_env": conda_env,
        "venv_activate": venv_activate,
        "init_submodules": init_submodules,
        "extra_apt": extra_apt,
        "git_https_rewrite": git_https_rewrite,
        "install_commands": install_commands,
        "dockerfile": dockerfile,
        "unwrapped_run_cmd": assisted_cmd,
        "wrapped_run_cmd": wrapped_cmd,
        "mkdir_dirs": mkdir_dirs,
        "cwd": cwd,
        "input_type": input_type,
        "input_bound": input_bound,
        "regions": regions,
        "needs_reference": bool(ref_genome),
        **({"platform_override": norm_override} if norm_override else {}),
        **({"panel_fallback_origin": panel_fallback_origin} if panel_fallback_origin else {}),
        "readme_suggestion": _build_readme_suggestion(
            repo_url, init_submodules, extra_apt, git_https_rewrite,
            install_commands, mkdir_dirs, raw_run_cmd,
        ),
    }


def explain_unassisted_reason(
    proposal: dict | None,
    manifest: dict | None,
    review: dict | None,
    *,
    installs_passed: bool,
    installs_attempted: bool,
    build_log_text: str = "",
) -> tuple[str, str]:
    """Explain deterministically why Track 2 could not launch an automated container
    without inventing commands, custom configs, or modifying repository files."""
    compat = ((manifest or {}).get("compatibility") or {}) if isinstance(manifest, dict) else {}
    if any(compat.values()):
        return (
            "hardware_or_license",
            "Automated Run 2 was evaluated and skipped because special hardware, a graphical display, "
            "or proprietary licensing is required outside the CPU-only container runner.",
        )
    if build_log_text:
        log_ids = {i.get("id") for i in diagnose_log.diagnose(build_log_text)}
        if log_ids & diagnose_log.HARNESS_INCOMPATIBLE:
            return (
                "hardware_or_license",
                "Automated Run 2 was evaluated and skipped because Run 1 hit a hardware, memory, "
                "or licensing boundary of the automated CPU-only runner.",
            )

    tree_paths = set((proposal or {}).get("tree_paths") or []) if isinstance(proposal, dict) else set()
    raw_run_cmd, _ = unwrap_example(((manifest or {}).get("run") or {}).get("cmd") or "") if isinstance(manifest, dict) else ("", "")
    it_prop = ((proposal or {}).get("input_type") or {}) if isinstance(proposal, dict) else {}

    # Priority 1: Unsupported input modality (for example raw FAST5 signal, cohort, VCF, MAF)
    # takes precedence over secondary container-context checks such as `.dockerignore`.
    if it_prop.get("unsupported"):
        unsup_kinds = list((it_prop.get("unsupported") or {}).get("kinds") or [])
        kind_desc = {
            "signal": "raw nanopore signal data (FAST5/POD5)",
            "cohort": "multi-sample case-control cohort inputs",
            "vcf": "pre-called variant files (VCF)",
            "maf": "multiple-alignment files (MAF)",
        }.get(unsup_kinds[0] if unsup_kinds else "", "the documented input modality")
        return (
            "unsupported_input_type",
            f"Automated Run 2 was evaluated, and no public single-sample reference dataset is registered "
            f"for {kind_desc}.",
        )

    if not raw_run_cmd or raw_run_cmd.strip().startswith("true"):
        return (
            "no_run_command",
            "Automated Run 2 was evaluated, and no concrete command-line invocation was found in "
            "the public documentation to execute without inventing commands.",
        )

    read_kind = _detect_read_kind(proposal, manifest, raw_run_cmd)
    if _is_platform_undeclared(proposal, manifest, review, read_kind):
        rk_lbl = (read_kind or "BAM/FASTQ").upper()
        return (
            "platform_undeclared",
            f"Automated Run 2 was evaluated and paused because the sequencing platform is undeclared "
            f"for the documented {rk_lbl} input (for example Illumina short reads, Oxford Nanopore, or "
            "PacBio HiFi), rather than guessing a platform automatically.",
        )

    inputs = ((manifest or {}).get("inputs") or {}) if isinstance(manifest, dict) else {}
    input_type = inputs.get("type")
    ds = datasets_lib.resolve(input_type) if input_type else None
    if not input_type or not ds:
        return (
            "unsupported_input_type",
            "Automated Run 2 was evaluated, and no public reference sample is registered for the "
            "input format expected by this procedure.",
        )

    if ".dockerignore" in tree_paths:
        return (
            "dockerignore_present",
            "Automated Run 2 was evaluated and skipped because a .dockerignore file in the repository "
            "excludes paths from the container build context.",
        )

    std_manifests = {
        "install.sh", "environment.yml", "environment.yaml",
        "pyproject.toml", "setup.py", "Makefile", "CMakeLists.txt",
    }
    if isinstance(review, dict) and not review.get("install_ready") and not (std_manifests & tree_paths):
        return (
            "no_standard_installer",
            "Automated Run 2 was evaluated, and neither a copyable installation block nor a standard "
            "root build manifest was found to build the environment automatically.",
        )

    if installs_attempted and not installs_passed:
        if build_log_text:
            b_ids = {i.get("id") for i in diagnose_log.diagnose(build_log_text)}
            if "build_download_failed" in b_ids:
                return (
                    "unrecognized_build_failure",
                    "Automated Run 2 inspected the Run 1 build log, and compilation stopped while downloading "
                    "or extracting a remote third-party archive URL declared in the upstream build files.",
                )
        return (
            "unrecognized_build_failure",
            "Automated Run 2 inspected the Run 1 build log, and the compilation failure did not match "
            "a standard system package, submodule, or Python version adjustment.",
        )

    repo_url = (((manifest or {}).get("source") or {}).get("repo") or (proposal or {}).get("repo") or "")
    assisted_cmd, _, _ = _assisted_rewrite_command(
        raw_run_cmd, input_type, inputs.get("regions"), tree_paths=tree_paths, repo_url=repo_url
    )
    if re.search(r"\bpath/to/", assisted_cmd, re.I) or re.search(r"<[^<>]+>", assisted_cmd):
        return (
            "unresolved_placeholders",
            "Automated Run 2 was evaluated, and the documented command contains unresolved template "
            "placeholders (such as `path/to/...` or `<...>`) that cannot be filled without inventing paths.",
        )
    if re.search(r"(?:hg19|grch37|b37|hs37d5)(?![a-z0-9])", assisted_cmd, re.I) and ds.get("reference") == "hg38":
        return (
            "assembly_mismatch",
            "Automated Run 2 was evaluated, and the documented command targets GRCh37/hg19 files "
            "while the staged reference sample is aligned to GRCh38/hg38.",
        )
    canonical = ds.get("canonical_input") or ""
    if not canonical or f"/data/in/{canonical}" not in assisted_cmd:
        return (
            "custom_input_layout",
            "Automated Run 2 was evaluated, and the documented command expects an input directory "
            "or custom configuration file rather than a single sample file.",
        )
    return (
        "no_applicable_adjustment",
        "Automated Run 2 evaluated the repository and Run 1 logs, and no safe documentation-only "
        "adjustment applied without modifying files or inventing parameters.",
    )


def _unassisted_record(code: str, reason: str, *, installs_passed: bool) -> dict:
    return {
        "schema": SCHEMA,
        "attempted": False,
        "evaluated": True,
        "passed": False,
        "level": "installs" if installs_passed else "available",
        "skip_reason_code": code,
        "skip_reason": reason,
        "gates": {
            "available": True,
            "installs": bool(installs_passed),
            "runs": False,
            "io": False,
            "content": False,
        },
        "adjustments": [],
    }


def execute_assisted_run(
    ctx,
    proposal: dict | None,
    manifest: dict | None,
    review: dict | None,
    *,
    available_passed: bool,
    installs_passed: bool,
    installs_attempted: bool,
    runs_passed: bool,
    io_passed: bool,
    content_passed: bool = True,
    forensic_zero_loci: bool = False,
    platform_override: str = "",
) -> dict | None:
    """Execute at most `MAX_ASSISTED_ATTEMPTS` (1) isolated Track 2 pass under
    `work/assisted/` when Track 1 did not reach `runs + io + content`."""
    try:
        from harness.engine import stages
    except ImportError:
        from engine import stages

    if not available_passed or (runs_passed and io_passed and content_passed and not forensic_zero_loci):
        return None

    build_log_path = ctx.work_abs / "log_build.txt"
    build_log_text = build_log_path.read_text(errors="replace") if build_log_path.is_file() else ""
    eff_override = platform_override or str(ctx.plan.get("platform_override") or "")

    plan = plan_assisted_run(
        proposal,
        manifest,
        review,
        installs_passed=installs_passed,
        installs_attempted=installs_attempted,
        runs_passed=runs_passed,
        io_passed=io_passed,
        content_passed=content_passed,
        forensic_zero_loci=forensic_zero_loci,
        platform_override=eff_override,
        build_log_text=build_log_text,
    )
    if plan is None:
        if runs_passed and io_passed:
            return None
        code, reason = explain_unassisted_reason(
            proposal,
            manifest,
            review,
            installs_passed=installs_passed,
            installs_attempted=installs_attempted,
            build_log_text=build_log_text,
        )
        return _unassisted_record(code, reason, installs_passed=installs_passed)

    assisted_rel = ctx.work / "assisted"
    assisted_abs = ctx.work_abs / "assisted"
    shutil.rmtree(assisted_abs, ignore_errors=True)
    assisted_abs.mkdir(parents=True, exist_ok=True)

    repo = ctx.plan["repo"]
    ref = ctx.plan["ref"]
    name = os.path.basename(str(repo).removesuffix(".git"))
    src_rel = assisted_rel / "ctx" / name
    src_abs = assisted_abs / "ctx" / name

    log_build_rel = assisted_rel / "log_build.txt"
    log_build_abs = assisted_abs / "log_build.txt"
    log_build_abs.write_text("")

    reusable_checkout = ctx.work_abs / "ctx" / name
    if installs_passed and not plan["needs_rebuild"] and reusable_checkout.is_dir():
        # Track 1 already built the exact environment image cleanly; reuse it
        # without re-running a multi-minute Conda/C++ build, while keeping `/app:ro`.
        src_abs = reusable_checkout
        assisted_image = ctx.image
        if build_log_path.is_file() and build_log_path.stat().st_size > 0:
            shutil.copy2(build_log_path, log_build_abs)
        term_src = build_log_path.with_suffix(build_log_path.suffix + ".terminal")
        if term_src.is_file() and term_src.stat().st_size > 0:
            shutil.copy2(term_src, log_build_abs.with_suffix(log_build_abs.suffix + ".terminal"))
    else:
        src_abs.parent.mkdir(parents=True, exist_ok=True)
        for argv in (
            ["git", "clone", "-q", "--", repo, str(src_rel)],
            ["git", "-C", str(src_rel), "checkout", "-q", ref],
        ):
            if ctx.exe.run(argv, log=log_build_abs, cwd=ctx.root) != 0:
                return _unassisted_record(
                    "no_applicable_adjustment",
                    "Automated Run 2 could not fetch the pinned commit for isolated execution.",
                    installs_passed=installs_passed,
                )

        if plan["init_submodules"] and (src_abs / ".gitmodules").exists():
            git_cmd = (
                ["git", "-c", "url.https://github.com/.insteadOf=git@github.com:"]
                if plan.get("git_https_rewrite")
                else ["git"]
            )
            argv_sub = [*git_cmd, "-C", str(src_rel), "submodule", "update", "--init", "--recursive"]
            if ctx.exe.run(argv_sub, log=log_build_abs, cwd=ctx.root) != 0:
                return _assemble_record(plan, installs_ok=False, runs_ok=False, io_doc=None, ct_doc=None,
                                        log_build=str(log_build_abs), log_ext="", out_ext="")

        df_abs = assisted_abs / "assisted.Dockerfile"
        df_abs.write_text(plan["dockerfile"], encoding="utf-8")
        assisted_image = f"{ctx.image}-assisted"
        argv_build = [
            "bash", ctx.harness("record_terminal.sh"), str(log_build_rel),
            "docker", "build", *stages.BUILD_LIMITS,
            "-f", str(df_abs), "-t", assisted_image, str(src_rel),
        ]
        rc_build = ctx.exe.run(argv_build, timeout=stages.BUILD_TIMEOUT_MINUTES * 60, cwd=ctx.root)
        if rc_build != 0:
            return _assemble_record(plan, installs_ok=False, runs_ok=False, io_doc=None, ct_doc=None,
                                    log_build=str(log_build_abs), log_ext="", out_ext="")

    # Stage verified dataset into work/assisted/in_external
    in_abs = assisted_abs / "in_external"
    out_rel = assisted_rel / "out_external"
    out_abs = assisted_abs / "out_external"
    out_abs.mkdir(parents=True, exist_ok=True)
    out_abs.chmod(0o777)

    try:
        ds_root = ctx.root if (ctx.root / ".git").exists() and (ctx.root / "datasets").is_dir() else ROOT
        _, dataset, files = input_provenance._plan(ds_root, plan["input_type"], plan["regions"])
        in_abs.mkdir(parents=True, exist_ok=True)
        import gzip as _gzip
        for source, fname, unpack in files:
            opener = _gzip.open if unpack else open
            with opener(source, "rb") as s_fh, (in_abs / fname).open("xb") as d_fh:
                shutil.copyfileobj(s_fh, d_fh)
    except Exception:  # noqa: BLE001
        return _unassisted_record(
            "unsupported_input_type",
            "Automated Run 2 could not stage the reference input files for this procedure.",
            installs_passed=installs_passed,
        )

    ref_dir_abs: pathlib.Path | None = None
    if plan["needs_reference"]:
        cand_ref = ctx.work_abs / "ref"
        genome = (dataset or {}).get("reference_genome") or {}
        if not genome.get("filename") or not (cand_ref / genome["filename"]).is_file():
            return _unassisted_record(
                "no_applicable_adjustment",
                "Automated Run 2 required the GRCh38 reference genome, which was not staged in the workspace.",
                installs_passed=installs_passed,
            )
        ref_dir_abs = cand_ref

    log_ext_rel = assisted_rel / "log_external.txt"
    log_ext_abs = assisted_abs / "log_external.txt"
    mounts = [
        "-v", f"{src_abs}:/app:ro",
        "-v", f"{in_abs}:/data/in:ro",
    ]
    if ref_dir_abs is not None:
        mounts += ["-v", f"{ref_dir_abs}:/data/ref:ro"]
    mounts += ["-v", f"{out_abs}:/data/out"]

    argv_run = [
        "bash", ctx.harness("run_container.sh"),
        f"{ctx.container_prefix}_assisted",
        str(ctx.plan["timeout"]),
        str(log_ext_rel),
        *stages.HARDENING,
        *mounts,
        assisted_image,
        plan["wrapped_run_cmd"],
    ]
    rc_run = ctx.exe.run(argv_run, timeout=int(ctx.plan["step_timeout"]) * 60, cwd=ctx.root)
    runs_ok = rc_run == 0

    io_doc = None
    ct_doc = None
    if runs_ok:
        io_json_abs = assisted_abs / "io_external.json"
        ct_json_abs = assisted_abs / "content_external.json"
        ctx.exe.run(
            [ctx.python, ctx.harness("check_io.py"), ctx.manifest, str(out_rel), "--json", str(io_json_abs)],
            cwd=ctx.root,
        )
        ctx.exe.run(
            [ctx.python, ctx.harness("check_content.py"), ctx.manifest, str(out_rel),
             "--json", str(ct_json_abs), "--panel", dataset.get("supported_loci", "")],
            cwd=ctx.root,
        )
        io_doc = stages._load(io_json_abs)
        ct_doc = stages._load(ct_json_abs)
    effective_dataset = str(plan["input_type"])
    panel_fallback_info: dict | None = None
    if plan.get("panel_fallback_origin"):
        orig_ds = str(plan["panel_fallback_origin"])
        det_loci = _distinct_loci_from_content(ct_doc)
        ct_passed_now = bool(ct_doc and ct_doc.get("passed"))
        if runs_passed and io_passed and not ct_passed_now and det_loci == 0:
            # Track 1 already passed IO on the forensic slice, and the medical slice
            # did not match any STR loci either: keep Track 1's forensic result clean.
            return None
        panel_fallback_info = {
            "from_dataset": orig_ds,
            "to_dataset": effective_dataset,
            "loci_detected": det_loci,
        }
        if det_loci > 0:
            for adj in plan["adjustments"]:
                if adj.get("rule_id") == "medical_panel_fallback":
                    adj["adjustment_applied"] = (
                        f"Retried execution in the same built container (without rebuilding Docker) against "
                        f"the matching medical STR reference slice (`{effective_dataset}`), detecting "
                        f"{det_loci} valid STR {'locus' if det_loci == 1 else 'loci'}."
                    )
    elif (
        runs_ok
        and plan.get("input_bound", True)
        and not effective_dataset.endswith("-med")
        and datasets_lib.resolve(f"{effective_dataset}-med")
        and (
            not io_doc
            or not io_doc.get("passed")
            or not ct_doc
            or not ct_doc.get("passed")
            or _distinct_loci_from_content(ct_doc) == 0
        )
    ):
        med_type = f"{effective_dataset}-med"
        in_med_abs = assisted_abs / "in_external_med"
        out_med_rel = assisted_rel / "out_external_med"
        out_med_abs = assisted_abs / "out_external_med"
        out_med_abs.mkdir(parents=True, exist_ok=True)
        out_med_abs.chmod(0o777)
        try:
            _, med_dataset, med_files = input_provenance._plan(ds_root, med_type, plan["regions"])
            in_med_abs.mkdir(parents=True, exist_ok=True)
            import gzip as _gzip
            for source, fname, unpack in med_files:
                opener = _gzip.open if unpack else open
                with opener(source, "rb") as s_fh, (in_med_abs / fname).open("xb") as d_fh:
                    shutil.copyfileobj(s_fh, d_fh)
            med_log_rel = assisted_rel / "log_external_med.txt"
            med_log_abs = assisted_abs / "log_external_med.txt"
            med_mounts = [
                "-v", f"{src_abs}:/app:ro",
                "-v", f"{in_med_abs}:/data/in:ro",
            ]
            if ref_dir_abs is not None:
                med_mounts += ["-v", f"{ref_dir_abs}:/data/ref:ro"]
            med_mounts += ["-v", f"{out_med_abs}:/data/out"]
            argv_med = [
                "bash", ctx.harness("run_container.sh"),
                f"{ctx.container_prefix}_assisted_med",
                str(ctx.plan["timeout"]),
                str(med_log_rel),
                *stages.HARDENING,
                *med_mounts,
                assisted_image,
                plan["wrapped_run_cmd"],
            ]
            rc_med = ctx.exe.run(argv_med, timeout=int(ctx.plan["step_timeout"]) * 60, cwd=ctx.root)
            if rc_med == 0:
                io_med_abs = assisted_abs / "io_external_med.json"
                ct_med_abs = assisted_abs / "content_external_med.json"
                ctx.exe.run(
                    [ctx.python, ctx.harness("check_io.py"), ctx.manifest, str(out_med_rel), "--json", str(io_med_abs)],
                    cwd=ctx.root,
                )
                ctx.exe.run(
                    [ctx.python, ctx.harness("check_content.py"), ctx.manifest, str(out_med_rel),
                     "--json", str(ct_med_abs), "--panel", med_dataset.get("supported_loci", "")],
                    cwd=ctx.root,
                )
                med_io_doc = stages._load(io_med_abs)
                med_ct_doc = stages._load(ct_med_abs)
                med_loci = _distinct_loci_from_content(med_ct_doc)
                forensic_loci = _distinct_loci_from_content(ct_doc)
                med_io_ok = bool(med_io_doc and med_io_doc.get("passed"))
                orig_io_ok = bool(io_doc and io_doc.get("passed"))
                if (med_ct_doc and med_ct_doc.get("passed")) or med_loci > forensic_loci or (med_io_ok and not orig_io_ok):
                    orig_ds = effective_dataset
                    effective_dataset = med_type
                    io_doc = med_io_doc
                    ct_doc = med_ct_doc
                    log_ext_abs = med_log_abs
                    out_abs = out_med_abs
                    panel_fallback_info = {
                        "from_dataset": orig_ds,
                        "to_dataset": med_type,
                        "loci_detected": med_loci,
                    }
                    loci_clause = (
                        f", detecting {med_loci} valid STR {'locus' if med_loci == 1 else 'loci'}"
                        if med_loci > 0
                        else ""
                    )
                    plan["adjustments"].append({
                        "rule_id": "medical_panel_fallback",
                        "category": "cli_invocation",
                        "what_failed_strict": (
                            f"Execution on the default forensic STR slice (`{orig_ds}`) produced 0 recognized "
                            "forensic panel loci."
                        ),
                        "adjustment_applied": (
                            f"Retried execution in the same built container (without rebuilding Docker) against "
                            f"the matching medical STR reference slice (`{med_type}`){loci_clause}."
                        ),
                        "author_fix": (
                            "Declare the target STR panel or expected locus catalog (for example forensic CODIS vs "
                            "disease-associated expansion loci) in `README.md`."
                        ),
                    })
        except Exception:  # noqa: BLE001
            pass

    return _assemble_record(
        plan,
        installs_ok=True,
        runs_ok=runs_ok,
        io_doc=io_doc,
        ct_doc=ct_doc,
        log_build=str(log_build_abs),
        log_ext=str(log_ext_abs),
        out_ext=str(out_abs),
        dataset_used=effective_dataset,
        panel_fallback=panel_fallback_info,
    )


def _assemble_record(
    plan: dict,
    *,
    installs_ok: bool,
    runs_ok: bool,
    io_doc: dict | None,
    ct_doc: dict | None,
    log_build: str,
    log_ext: str,
    out_ext: str,
    dataset_used: str = "",
    panel_fallback: dict | None = None,
) -> dict:
    ext_runs_ok = bool(runs_ok and plan.get("input_bound", True))
    io_ok = bool(ext_runs_ok and io_doc and io_doc.get("passed"))
    ct_ok = bool(io_ok and ct_doc and ct_doc.get("passed"))
    gates = {
        "available": True,
        "installs": bool(installs_ok),
        "runs": ext_runs_ok,
        "io": io_ok,
        "content": ct_ok,
    }
    ladder = ("available", "installs", "runs", "io", "content")
    level = "none"
    for g in ladder:
        if gates[g]:
            level = g
        else:
            break
    return {
        "schema": SCHEMA,
        "attempted": True,
        "evaluated": True,
        "passed": bool(ext_runs_ok and io_ok),
        "level": level,
        "content_verified": ct_ok,
        "gates": gates,
        "adjustments": plan["adjustments"],
        "verified_commands": {
            "extra_apt": plan["extra_apt"],
            "git_https_rewrite": bool(plan.get("git_https_rewrite")),
            "init_submodules": plan["init_submodules"],
            "install": plan["install_commands"],
            "mkdir_dirs": plan["mkdir_dirs"],
            "run": plan["unwrapped_run_cmd"],
            "dockerfile": plan["dockerfile"],
        },
        "readme_suggestion": plan["readme_suggestion"],
        "dataset_used": dataset_used or str(plan.get("input_type") or ""),
        **({"platform_override": plan["platform_override"]} if plan.get("platform_override") else {}),
        **({"panel_fallback": panel_fallback} if panel_fallback else {}),
        "io_detail": io_doc or {},
        "content_detail": ct_doc or {},
        "paths": {
            "log_build": log_build,
            "log_external": log_ext,
            "out_external": out_ext,
        },
    }
