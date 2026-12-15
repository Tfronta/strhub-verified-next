"""The installation a README writes, transcribed literally. Never a recipe.

Profile `strhub-documented-install/1` admits the install commands a repository
document shows in its own code blocks, when every one of them is a plain,
whole command of a closed list: apt, conda/mamba, pip, setup.py, make, cmake,
configure, cargo, git submodule, mkdir and cd. They are executed in the order
written, in a constant base environment the evaluator declares upfront, and
nothing adaptive is added to them: no inferred package, option, compiler flag,
environment variable or second attempt.

What the evaluator provides as its constant baseline, and declares in full:

  - pinned Ubuntu 22.04 (`ubuntu:22.04@sha256:...`) with `DEBIAN_FRONTEND=noninteractive`,
    `APT::Get::Assume-Yes "true"`, `apt-get update`, and the fixed baseline
    packages `ca-certificates`, `curl`, `git`, `build-essential`, `python3`,
    `python3-pip`, `python3-venv` (no `cmake`, `pkg-config`, `python-is-python3`,
    `cargo`, `autoconf`, `automake`, `libtool` or tool-specific libraries);
  - pinned Miniforge (`Miniforge3-Linux-x86_64.sh` at a fixed version and
    verified SHA-256) added only when a documented command invokes conda/mamba;
  - git submodules are initialized ONLY when the documented procedure
    explicitly declares `git clone --recursive`/`--recurse-submodules` or
    `git submodule update`;
  - non-Debian/Ubuntu package managers (`yum`, `dnf`, `brew`) block automatic
    execution unless an explicit `apt`/`apt-get install` equivalent is
    documented alongside them;
  - a leading `sudo` is dropped (the build runs as root), and so are the
    `git clone` of this very repository and the `cd` into it: the build
    already stands in a checkout of the pinned commit;
  - the conda environment or virtualenv the block activates last stays active
    for the documented command.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re

import pip_targets

PROFILE = "strhub-documented-install/1"
BASE_IMAGE = "ubuntu:22.04@sha256:b000e69a50ff940390233025e7a337fb8469b509e2334fa4d018ac30f3e18cdb"
MINIFORGE_VERSION = "26.9.4-2"
MINIFORGE_SHA256 = "bbaf16b3897da24c4be50315934ba74848f617b4495982841d6a0a60e0edbbdf"
MINIFORGE_URL = (
    f"https://github.com/conda-forge/miniforge/releases/download/"
    f"{MINIFORGE_VERSION}/Miniforge3-Linux-x86_64.sh"
)
BASELINE_PACKAGES = (
    "ca-certificates",
    "curl",
    "git",
    "build-essential",
    "python3",
    "python3-pip",
    "python3-venv",
)
ENVIRONMENT = {"source": "documented", "dockerfile": "Dockerfile", "os": ["ubuntu-22.04"]}
_IMG_SHORT = f"{BASE_IMAGE.split('@')[0]}@{BASE_IMAGE.split(':', 2)[2][:12]}"
BASE_PLAIN = (
    f"constant baseline {_IMG_SHORT}, noninteractive apt-get update, "
    + ", ".join(BASELINE_PACKAGES)
)
BASE_CONDA = BASE_PLAIN + f"; Miniforge {MINIFORGE_VERSION} ({MINIFORGE_SHA256[:12]})"

#: Headings under which a code block is read as installation.
SECTION = re.compile(r"install|build|compil|set ?up|requirement|prerequisite|dependenc|getting started|quick ?start|environment\b", re.I)
#: Headings that mention "install" but describe post-install checks, notes or removal.
_NON_INSTALL_HEADING = re.compile(r"\b(?:verif(?:y|ying|ication)|test(?:ing)?|uninstall|remov(?:e|ing)|troubleshoot|notes?|faq)\b", re.I)
#: A code line that is an installation step of some kind, admitted or not.
LOOKS_LIKE_INSTALL = re.compile(
    r"(?:^|[\s;&|=])(?:apt|apt-get|yum|dnf|brew|conda|mamba|pip3?|python3? -m pip|python3? -m venv|python3? setup\.py|make|cmake|\./configure|autoreconf|cargo|"
    r"wget|curl|tar|unzip|docker|git clone|git submodule|bash|sh|Rscript|nimble|go|source activate|(?:source|\.) \S+/bin/activate)(?:\s|$)")
#: Indented (non-fenced) blocks must start with an install command so tab-indented
#: prose paragraphs mentioning `apt-get` or `make` are not misread as shell blocks.
_LEADING_INSTALL = re.compile(
    r"^(?:apt|apt-get|yum|dnf|brew|conda|mamba|pip3?|python3? -m pip|python3? -m venv|python3? setup\.py|make|cmake|\./configure|autoreconf|cargo|"
    r"wget|curl|tar|unzip|docker|git clone|git submodule|bash|sh|Rscript|nimble|go|source activate|(?:source|\.) \S+/bin/activate)(?:\s|$)")
#: Documents whose filename identifies them as the repository's main or
#: installation documentation (checked before auxiliary docs like example or annotation guides).
_PRIMARY_INSTALL_DOC = re.compile(
    r"^(?:readme(?:\.[^/]+)?|(?!examples?/|tutorials?/)(?:.+/)?\d*[-_ ]*(?:install(?:ation)?|build(?:ing)?|compiling|setup|getting[-_ ]?started|quick[-_ ]?start)[^/]*)$",
    re.I,
)
TOK = r"[\w./=:+,-]+"
#: A package, a channel, a path or a name: never an option. The options a
#: step may carry are the ones spelled out in its pattern, so nothing like
#: `--force-yes`, `--allow-unauthenticated` or `--fix-broken` gets through.
WORD = r"[A-Za-z0-9][\w./=:+,~-]*"
PATTERNS = [
    r"apt(?:-get)? update",
    rf"apt(?:-get)? install(?: (?:-y|--yes|--no-install-recommends))*(?: {WORD})+",
    rf"(?:conda|mamba) create(?: -y)? (?:-n|--name)[ =]{WORD}(?: (?:-y|-c {WORD}|{WORD}))*",
    rf"(?:conda|mamba) env create(?: (?:-n|--name|-f|--file)[ =]{WORD})+",
    rf"(?:conda|mamba) install(?: -y)?(?: (?:-c {WORD}|{WORD}))*(?: --file[ =]{WORD})?",
    rf"(?:conda|source) activate {WORD}",
    rf"python3? -m venv {WORD}",
    rf"(?:source|\.) {WORD}/bin/activate",
    r"(?:python3? -m )?pip3? install (?:--upgrade|-U) pip",
    r"(?:python3? -m )?pip3? --version",
    r"python3? --version",
    r"(?:python3? -m )?pip3? install(?: -e)? \.",
    rf"(?:python3? -m )?pip3? install -r {WORD}",
    r"python3? setup\.py install",
    r"make(?: -j ?\d+)?(?: install)?",
    rf"cmake(?: (?:-D{WORD}|\.\.?|\.\./{WORD}|{WORD}))+",
    rf"mkdir(?: -p)? {WORD}",
    rf"cd (?:\.\.|{WORD})",
    r"autoreconf(?: -[a-zA-Z]+)*",
    rf"\./configure(?: --{WORD})*",
    r"cargo build(?: --release)?(?: --locked)?",
    r"cargo install(?: --locked)? --path \.",
    rf"git submodule init(?: {WORD})*",
    rf"git submodule sync(?: --recursive)?(?: {WORD})*",
    rf"git submodule update(?: (?:--init|--recursive|-N|--depth \d+))*(?: --)?(?: {WORD})*",
]
ADMITTED = re.compile("|".join(f"(?:{p})" for p in PATTERNS))
USES_CONDA = re.compile(r"^(?:conda|mamba|source activate)\b")
_NON_UBUNTU_INSTALL = re.compile(rf"(?:yum|dnf|brew) install(?: (?:-y|--yes))*(?: {WORD})+")
#: A file a command reads, by the option that names it.
FILE_OPTION = re.compile(r"(?:^| )(?:-f|--file|-r)[ =](\S+)")


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


_STANDALONE_BACKTICK = re.compile(r"^(?:(?:[*+-]|\d+[.)])\s+)?`{1,3}([^`\s][^`]*\s[^`]*)`{1,3}$")


_SETEXT_UNDERLINE = re.compile(r"^\s*(?:={3,}|-{3,}|~{3,})\s*$")
_STANDALONE_BOLD_HEADING = re.compile(r"^(?:\*\*|__)([A-Za-z][^*\n_]{1,60})(?:\*\*|__)\s*:?\s*$")


def _blocks(text: str) -> list[dict]:
    """Every code block of a document (fenced, indented, or standalone inline-code
    command lines), with the ATX, Setext, or standalone bold heading it sits under
    and the line of each of its rows."""
    out, heading, current, fence = [], "", None, None
    lines = text.splitlines()
    idx = 0
    while idx < len(lines):
        number = idx + 1
        row = lines[idx]
        marker = re.match(r"^\s*(`{3,}|~{3,})([^`]*)$", row)
        if fence:
            # Closed only by a fence of the same character, at least as long,
            # with nothing after it: a document quoted inside a longer fence
            # is one block of text, not a README of its own.
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= fence[1] and not marker[2].strip():
                fence, current = None, None
            else:
                current["rows"].append((number, row))
            idx += 1
            continue
        m_bt = _STANDALONE_BACKTICK.match(row.strip())
        if m_bt:
            # Standalone inline-code line (`pip install -e .` or `- `apt install ...``):
            # treat as a code block row separate from surrounding indented list items.
            if current is None or current.get("indented"):
                current = {"heading": heading, "rows": [], "indented": False}
                out.append(current)
            current["rows"].append((number, m_bt.group(1).strip()))
            idx += 1
            continue
        # Setext underline (`Heading\n====` or `Heading\n----`) takes precedence over
        # `~~~` fence opening when immediately preceded by a non-indented heading title.
        if (
            idx + 1 < len(lines)
            and row.strip()
            and not row.startswith(("    ", "\t"))
            and not marker
            and not re.match(r"^#{1,6}\s", row)
            and not re.match(r"^\s*(?:[*+-]|\d+[.)])\s", row)
            and _SETEXT_UNDERLINE.match(lines[idx + 1])
        ):
            heading, current = row.strip(), None
            idx += 2
            continue
        if marker:
            fence = (marker[1][0], len(marker[1]))
            current = {"heading": heading, "rows": [], "indented": False}
            out.append(current)
            idx += 1
            continue
        if re.match(r"^#{1,6}\s", row):
            heading, current = row.strip(), None
            idx += 1
            continue
        m_bold = (
            _STANDALONE_BOLD_HEADING.match(row.strip())
            if not row.startswith(("    ", "\t"))
            else None
        )
        if m_bold:
            heading, current = m_bold.group(1).strip(), None
            idx += 1
            continue
        if row.startswith("    ") or row.startswith("\t"):
            if current is None or not current.get("indented"):
                current = {"heading": heading, "rows": [], "indented": True}
                out.append(current)
            current["rows"].append((number, row))
        elif row.strip():
            current = None
        idx += 1
    return out


def _plain(row: str) -> str:
    """The command as typed: no prompt, no `sudo`, single spaces."""
    text = re.sub(r"^\$\s+", "", row.strip())
    text = re.sub(r"^sudo\s+", "", text)
    return " ".join(text.split())


_GITHUB_URL_RE = re.compile(
    r"^(?:https?://(?:www\.)?github\.com/|git@github\.com:)[\w.-]+/([\w.-]+?)(?:\.git)?/?$"
)
_GITHUB_SELF_ARCHIVE_RE = re.compile(
    r"^https?://(?:www\.)?github\.com/[\w.-]+/([\w.-]+?)/(?:archive|zipball|tarball)/([\w./-]+)$"
)
_GIT_CHECKOUT_RE = re.compile(r"^git (?:checkout|switch)(?: (?:-q|--quiet|-d|--detach))* (\S+)$")
_TOK_RE = re.compile(rf"^{TOK}$")


def _self_archive_saved_name(command: str, name: str) -> str | None:
    """Return the downloaded archive filename when `command` fetches this
    repository's own GitHub source snapshot (`archive/`, `zipball/`, `tarball/`),
    or `None` otherwise."""
    tokens = command.split()
    if not tokens or tokens[0] not in ("wget", "curl"):
        return None
    prog = tokens[0]
    out_name: str | None = None
    urls: list[str] = []
    i = 1
    while i < len(tokens):
        tok = tokens[i]
        if prog == "wget":
            if tok in ("-q", "--quiet", "-nv", "--no-verbose", "-c", "--continue"):
                i += 1
            elif tok in ("-O", "--output-document"):
                if i + 1 >= len(tokens) or not _TOK_RE.fullmatch(tokens[i + 1]):
                    return None
                out_name = pathlib.PurePosixPath(tokens[i + 1]).name
                i += 2
            elif tok.startswith("-O") and len(tok) > 2 and _TOK_RE.fullmatch(tok[2:]):
                out_name = pathlib.PurePosixPath(tok[2:]).name
                i += 1
            elif tok.startswith("-"):
                return None
            else:
                urls.append(tok)
                i += 1
        else:
            if tok in ("-L", "-O", "-J", "-s", "-S", "-f", "--location", "--remote-name", "--silent", "--show-error", "--fail") or re.fullmatch(r"-[LOJsSf]+", tok):
                i += 1
            elif tok in ("-o", "--output"):
                if i + 1 >= len(tokens) or not _TOK_RE.fullmatch(tokens[i + 1]):
                    return None
                out_name = pathlib.PurePosixPath(tokens[i + 1]).name
                i += 2
            elif tok.startswith("-"):
                return None
            else:
                urls.append(tok)
                i += 1
    if len(urls) != 1:
        return None
    m = _GITHUB_SELF_ARCHIVE_RE.fullmatch(urls[0])
    if not m or m.group(1).lower() != name:
        return None
    return out_name or pathlib.PurePosixPath(m.group(2)).name


def _classify_git_clone(command: str, name: str) -> str | None:
    """Classify a `git clone` command with closed safe flags.

    Returns `"given_submodules"` when cloning this repository with
    `--recursive` or `--recurse-submodules`, `"given"` when cloning it
    without submodule flags, `"outside"` when cloning another repository or
    using unsupported options, or `None` when `command` is not `git clone`.
    """
    tokens = command.split()
    if tokens[:2] != ["git", "clone"]:
        return None
    recursive = False
    positional: list[str] = []
    i = 2
    while i < len(tokens):
        tok = tokens[i]
        if tok in ("--recursive", "--recurse-submodules"):
            recursive = True
            i += 1
        elif tok in ("--shallow-submodules", "--single-branch", "-q", "--quiet"):
            i += 1
        elif tok in ("--branch", "-b"):
            if i + 1 >= len(tokens) or not _TOK_RE.fullmatch(tokens[i + 1]):
                return "outside"
            i += 2
        elif tok.startswith("--branch="):
            if not _TOK_RE.fullmatch(tok.split("=", 1)[1]):
                return "outside"
            i += 1
        elif tok == "--depth":
            if i + 1 >= len(tokens) or not tokens[i + 1].isdigit():
                return "outside"
            i += 2
        elif tok.startswith("--depth="):
            if not tok.split("=", 1)[1].isdigit():
                return "outside"
            i += 1
        elif tok.startswith("-"):
            return "outside"
        else:
            positional.append(tok)
            i += 1
    if not (1 <= len(positional) <= 2):
        return "outside"
    if len(positional) == 2 and not _TOK_RE.fullmatch(positional[1]):
        return "outside"
    m = _GITHUB_URL_RE.fullmatch(positional[0])
    if not m or m.group(1).lower() != name:
        return "outside"
    return "given_submodules" if recursive else "given"


def _norm_path(path: str) -> str:
    return str(pathlib.PurePosixPath(path.strip("'\"").lstrip("./") or "."))


def _conda_env_files(command: str) -> list[str]:
    """The environment files a `conda`/`mamba` `env create`/`env update` reads."""
    m = re.match(r"(?:conda|mamba|micromamba) env (?:create|update)\b(.*)$", command)
    if not m:
        return []
    return re.findall(r"(?:-f|--file)(?:\s+|=)(\S+)", m.group(1))


def _kind(command: str, repo_slug: str, ref: str = "",
          requirement_remotes: dict[str, list[dict]] | None = None) -> str:
    """`step` (admitted), `given` / `given_submodules` (already true of the
    checkout), `non_ubuntu_pkg` (`yum`/`dnf`/`brew` install requiring an
    explicit Debian/Ubuntu `apt` equivalent), `published` (installs a released
    copy, not this commit), `remote_git_self` / `remote_git_other` / `git_ref_mismatch`
    (remote Git URL or tag/branch distinct from the audited SHA, read from the
    command or from the requirements file it installs, `requirement_remotes`),
    or `outside`."""
    owner, name = repo_slug.lower().split("/")
    lowered = command.lower()
    # Cloning this project, over HTTPS or SSH, from wherever it lives today
    # (repositories move between owners and keep their name): the build
    # already stands in a checkout of the pinned commit.
    clone_kind = _classify_git_clone(command, name)
    if clone_kind is not None:
        return clone_kind
    m_co = _GIT_CHECKOUT_RE.fullmatch(command)
    if m_co:
        target_ref = m_co.group(1)
        if ref and (target_ref.lower() == ref.lower() or (len(target_ref) >= 7 and ref.lower().startswith(target_ref.lower()) and re.fullmatch(r"[0-9a-fA-F]+", target_ref))):
            return "given"
        return "git_ref_mismatch"
    if _self_archive_saved_name(command, name) is not None:
        return "given"
    if re.fullmatch(rf"cd {re.escape(name)}/?", lowered):
        return "given"
    # Non-Ubuntu OS package managers (CentOS yum/dnf, macOS brew) are never
    # silently discarded as "given": they block unless the document explicitly
    # provides an `apt` / `apt-get install` equivalent alongside them.
    if _NON_UBUNTU_INSTALL.fullmatch(command):
        return "non_ubuntu_pkg"
    # A bare self-invocation of the tool's own binary/script (with no args or
    # --help/--version) inside an install block is a usage check, not a build step.
    if re.fullmatch(
        rf"(?:python3? )?(?:\./)?{re.escape(name)}(?:\.py)?(?: (?:-h|--help|-v|--version))?",
        lowered,
    ):
        return "given"
    if re.match(r"docker (?:pull|run|build)\b", command):
        return "published"
    # A pip-style install (any installer, any quoting) that fetches code from
    # a URL, or installs from a file of requirements that does, builds code
    # other than this commit; one naming this project from an index installs
    # a published copy (pip_targets reads both the way pip does).
    remote = pip_targets.remote_targets(command)
    for req_file in pip_targets.requirement_files(command) + _conda_env_files(command):
        remote += [(r["kind"], r["target"]) for r in (requirement_remotes or {}).get(_norm_path(req_file), [])]
    if remote:
        is_self = any(pip_targets.names_repository(where, owner, name) for _, where in remote)
        return "remote_git_self" if is_self else "remote_git_other"
    project = re.sub(r"[-_.]+", "-", name)
    pip_specs = pip_targets.install_targets(command)
    if pip_specs is not None:
        for spec in pip_specs:
            kind, where = pip_targets.classify_target(spec)
            base = where.rsplit("/", 1)[-1].lower()
            if (kind == "index" and pip_targets.normalized_name(spec) == project) or (
                    kind == "local" and base.endswith(".whl")
                    and re.sub(r"[-_.]+", "-", base.split("-", 1)[0]) == project):
                return "published"
    package = re.fullmatch(rf"(?:conda|mamba) install(?: -y)?(?: -c {TOK})* (\S+)", command)
    if package:
        pkg = package[1].lower()
        if (re.sub(r"[-_.]+", "-", pkg.split("=")[0].split("[")[0]) == project
                or f"{owner}/{name}" in pkg):
            return "published"
    return "step" if ADMITTED.fullmatch(command) else "outside"


def _steps(row: str) -> list[str]:
    """The commands of one line. `a && b` is two steps run in order, the
    second only if the first succeeded, which is what the transcript does
    with two lines; any other operator leaves the line whole, to be refused."""
    command = _plain(row)
    parts = [part.strip() for part in command.split(" && ")]
    return parts if len(parts) > 1 and all(part and not re.search(r"[;&|<>$`*?(){}\\]", part) for part in parts) else [command]


def _mask_html_comments(text: str) -> str:
    """Blank out `<!-- ... -->` spans while preserving exact newline counts so
    commented-out blocks are ignored without discarding the whole document."""
    masked = re.sub(r"<!--[\s\S]*?-->", lambda m: "\n" * m.group(0).count("\n"), text)
    return re.sub(r"<!--[\s\S]*", lambda m: "\n" * m.group(0).count("\n"), masked)


def _documents(proposal: dict) -> list[dict]:
    # A wiki is not versioned with the code; HTML comments inside repository
    # documents are masked during scanning so line numbers and raw hashes stay intact.
    return [d for d in proposal.get("source_documents") or []
            if d.get("origin") != "wiki" and isinstance(d.get("text"), str) and d.get("file")]


def _remote_git_reason(file_path: str, line_no: int, cmd_text: str, ref: str, *, checkout_mismatch: bool = False) -> str:
    short_ref = ref[:12] if ref else "HEAD"
    if checkout_mismatch:
        return (
            f"Documented installation checks out a tag or branch ({file_path}, line {line_no}: `{cmd_text}`) "
            f"that can differ from the audited commit ({short_ref}); Level 1 stops to preserve exact commit SHA fidelity."
        )
    return (
        f"Documented installation installs from a remote Git URL or ref ({file_path}, line {line_no}: `{cmd_text}`) "
        f"that can resolve to code different from the audited commit ({short_ref}); "
        "Level 1 stops to preserve exact commit SHA fidelity."
    )


def _scan_raw_remote_git_in_docs(docs: list[dict], slug: str, ref: str,
                                 requirement_remotes: dict[str, list[dict]] | None = None) -> dict | None:
    """Fallback scan for indented or Setext-headed `pip install git+...` / `git checkout` lines
    when `_scan_docs` found no ATX-headed installation commands."""
    for doc in docs:
        in_fence = False
        for line_no, raw in enumerate(_mask_html_comments(doc["text"]).splitlines(), 1):
            if re.match(r"^\s*(`{3,}|~{3,})", raw):
                in_fence = not in_fence
                continue
            is_code = in_fence or raw.startswith("    ") or raw.startswith("\t")
            if not is_code:
                continue
            for step in _steps(raw):
                if not step or step.startswith("#"):
                    continue
                k = _kind(step, slug, ref, requirement_remotes)
                if k in ("remote_git_self", "remote_git_other", "git_ref_mismatch"):
                    return {
                        "file": doc["file"],
                        "line": line_no,
                        "text": step,
                        "kind": k,
                    }
    return None


def _scan_docs(
    docs: list[dict], slug: str, ref: str = "",
    requirement_remotes: dict[str, list[dict]] | None = None,
) -> tuple[list[dict], list[dict], list[dict], bool, str | None, dict | None]:
    """Scan a group of documents for installation blocks."""
    commands, published, scanned = [], [], []
    remote_self_alternatives: list[dict] = []
    clone_submodules = False
    for doc in docs:
        scanned.append({"path": doc["file"], "sha256": digest(doc["text"])})
        doc_commands: list[dict] = []
        doc_non_ubuntu: list[tuple[int, str]] = []
        for block in _blocks(_mask_html_comments(doc["text"])):
            if not SECTION.search(block["heading"]) or _NON_INSTALL_HEADING.search(block["heading"]):
                continue
            # An indented list (`* Python 2.7`) is prose, not a code block.
            if any(re.match(r"\s*(?:[*+-]|\d+[.)])\s", r) for _, r in block["rows"]):
                continue
            rows = [(n, step) for n, r in block["rows"] for step in _steps(r) if step and not step.startswith("#")]
            matcher = _LEADING_INSTALL.match if block.get("indented") else LOOKS_LIKE_INSTALL.search
            if not any(matcher(c) for _, c in rows):
                continue
            kinds: list[str] = []
            self_archives: set[str] = set()
            for _, c in rows:
                saved_arc = _self_archive_saved_name(c, slug.lower().split("/")[1])
                if saved_arc is not None:
                    self_archives.add(saved_arc.lower())
                    kinds.append("given")
                    continue
                if self_archives:
                    repo_name = slug.lower().split("/")[1]
                    m_unpack = re.fullmatch(
                        r"(?:unzip(?: -q)?|tar (?:-[xzvf]+|--extract[\w -]*)) (\S+)",
                        c,
                    )
                    if m_unpack and pathlib.PurePosixPath(m_unpack.group(1)).name.lower() in self_archives:
                        kinds.append("given")
                        continue
                    if re.fullmatch(rf"cd {re.escape(repo_name)}-[\w.-]+/?", c.lower()):
                        kinds.append("given")
                        continue
                kinds.append(_kind(c, slug, ref, requirement_remotes))
            if "git_ref_mismatch" in kinds:
                n, c = next((row for row, k in zip(rows, kinds) if k == "git_ref_mismatch"))
                meta = {"file": doc["file"], "line": n, "text": c, "kind": "git_ref_mismatch"}
                return commands, published, scanned, clone_submodules, _remote_git_reason(
                    doc["file"], n, c, ref, checkout_mismatch=True
                ), meta
            if "remote_git_other" in kinds:
                n, c = next((row for row, k in zip(rows, kinds) if k == "remote_git_other"))
                meta = {"file": doc["file"], "line": n, "text": c, "kind": "remote_git_other"}
                return commands, published, scanned, clone_submodules, _remote_git_reason(
                    doc["file"], n, c, ref
                ), meta
            if "remote_git_self" in kinds:
                # If mixed with local build steps in the same block, refuse immediately;
                # if standalone (like an optional `pip install git+...@tag` block alongside
                # a local `conda env create` block), defer until we see whether local commands exist.
                non_remote = [k for k in kinds if k not in ("remote_git_self", "given", "given_submodules")]
                if non_remote:
                    n, c = next((row for row, k in zip(rows, kinds) if k == "remote_git_self"))
                    meta = {"file": doc["file"], "line": n, "text": c, "kind": "remote_git_self"}
                    return commands, published, scanned, clone_submodules, _remote_git_reason(
                        doc["file"], n, c, ref
                    ), meta
                for (n, c), k in zip(rows, kinds):
                    if k == "remote_git_self":
                        entry = {"file": doc["file"], "line": n, "text": c}
                        published.append(entry)
                        remote_self_alternatives.append({**entry, "kind": "remote_git_self"})
                continue
            if "published" in kinds:
                # An alternative to building this commit: named, never run.
                published += [{"file": doc["file"], "line": n, "text": c}
                              for (n, c), k in zip(rows, kinds) if k == "published"]
                continue
            if "outside" in kinds:
                n, c = next((row for row, k in zip(rows, kinds) if k == "outside"))
                return commands, published, scanned, clone_submodules, (
                    f"An installation step is outside this profile ({doc['file']}, line {n}: `{c}`); "
                    "STRhub does not interpret, complete or skip it."
                ), None
            if "given_submodules" in kinds:
                clone_submodules = True
            doc_non_ubuntu += [(n, c) for (n, c), k in zip(rows, kinds) if k == "non_ubuntu_pkg"]
            doc_commands += [{"file": doc["file"], "line": n, "text": c, "argv": c.split()}
                             for (n, c), k in zip(rows, kinds) if k == "step"]
        if doc_non_ubuntu and not any(re.match(r"apt(?:-get)? install\b", c["text"]) for c in doc_commands):
            n, c = doc_non_ubuntu[0]
            return commands, published, scanned, clone_submodules, (
                f"An installation step uses a non-Debian/Ubuntu package manager with no documented apt equivalent "
                f"({doc['file']}, line {n}: `{c}`); STRhub does not translate or skip it."
            ), None
        if doc_commands:
            commands += doc_commands
            break
    remote_only = remote_self_alternatives[0] if (not commands and remote_self_alternatives) else None
    return commands, published, scanned, clone_submodules, None, remote_only


def discover(proposal: dict) -> dict:
    result = {"profile": PROFILE, "ready": False, "method": (proposal.get("build") or {}).get("method", "unknown"),
              "reason": "No repository document shows an installation this profile can transcribe literally; "
                        "no missing step, dependency or choice was supplied by STRhub.",
              # Whose the gap is when the plan is not ready: `commit` when the
              # documentation is what falls short of the guide (the author can
              # close it), `strhub` when it is a limit of this profile.
              "gap": "commit"}
    repo, ref = proposal.get("repo"), str(proposal.get("ref") or "")
    match = re.fullmatch(r"https://github\.com/([\w.-]+/[\w.-]+?)(?:\.git)?/?", str(repo or ""))
    if not match or not re.fullmatch(r"[0-9a-f]{40}", ref) or proposal.get("tree_truncated"):
        result["gap"] = "strhub"
        return result
    slug = match[1]
    files = set(proposal.get("tree_paths") or [])
    if ".dockerignore" in files:
        # The carrier copies the checkout whole; a .dockerignore would decide what it copies.
        result["reason"] = "The repository ships a .dockerignore, which would change what the evaluator's carrier copies."
        result["gap"] = "strhub"
        return result
    directories = {str(parent) for f in files for parent in pathlib.PurePosixPath(f).parents if str(parent) != "."}

    all_docs = _documents(proposal)
    if not all_docs:
        # Nothing was read: that is this evaluator's lack of evidence, not a gap in the documentation.
        result["gap"] = "strhub"
        return result
    primary_docs = [d for d in all_docs if _PRIMARY_INSTALL_DOC.search(d["file"])]
    other_docs = [d for d in all_docs if not _PRIMARY_INSTALL_DOC.search(d["file"])]

    requirement_remotes = proposal.get("remote_requirements") or {}
    commands, published, documents, clone_submodules, err, remote_meta = _scan_docs(
        primary_docs, slug, ref, requirement_remotes)
    if err:
        result["reason"] = err
        if remote_meta:
            result["remote_git_install"] = remote_meta
        return result
    if not commands and not published and other_docs:
        commands, published, other_scanned, clone_submodules, err, remote_meta = _scan_docs(
            other_docs, slug, ref, requirement_remotes)
        documents += other_scanned
        if err:
            result["reason"] = err
            if remote_meta:
                result["remote_git_install"] = remote_meta
            return result
    if not commands:
        fallback_remote = remote_meta or _scan_raw_remote_git_in_docs(all_docs, slug, ref, requirement_remotes)
        if fallback_remote:
            result["reason"] = _remote_git_reason(
                fallback_remote["file"],
                fallback_remote["line"],
                fallback_remote["text"],
                ref,
                checkout_mismatch=(fallback_remote.get("kind") == "git_ref_mismatch"),
            )
            result["remote_git_install"] = fallback_remote
        return result
    # Every file and directory a step names is in the commit, from where the step stands.
    here, made = pathlib.PurePosixPath("."), set()
    venv_activate: str | None = None
    builders: list[tuple[str, str]] = []
    _non_builder_re = re.compile(
        r"(?:cd|mkdir|conda activate|source activate|(?:source|\.) \S+/bin/activate|"
        r"(?:python3? -m )?pip3? --version|python3? --version|git submodule (?:init|sync|update))\b"
    )
    for c in commands:
        text = c["text"]
        named = [m[1] for m in FILE_OPTION.finditer(text)]
        step = re.fullmatch(r"(cd|mkdir(?: -p)?) (\S+)", text)
        if step:
            target = _resolve(here, step[2])
            if target is None:
                result["reason"] = f"An installation step leaves the repository ({c['file']}, line {c['line']}: `{text}`)."
                return result
            if step[1] == "cd":
                if str(target) != "." and str(target) not in directories and str(target) not in made:
                    result["reason"] = (f"An installation step enters a directory the commit does not hold "
                                        f"({c['file']}, line {c['line']}: `{text}`).")
                    return result
                here = target
            else:
                made.add(str(target))
            continue
        m_venv = re.fullmatch(r"python3? -m venv (\S+)", text)
        if m_venv:
            target = _resolve(here, m_venv[1])
            if target is None:
                result["reason"] = f"An installation step leaves the repository ({c['file']}, line {c['line']}: `{text}`)."
                return result
            made.add(str(target))
            continue
        m_act = re.fullmatch(r"(?:source|\.) (\S+)/bin/activate", text)
        if m_act:
            target = _resolve(here, m_act[1])
            if target is None:
                result["reason"] = f"An installation step leaves the repository ({c['file']}, line {c['line']}: `{text}`)."
                return result
            if str(target) != "." and str(target) not in directories and str(target) not in made:
                result["reason"] = (f"An installation step enters a directory the commit does not hold "
                                    f"({c['file']}, line {c['line']}: `{text}`).")
                return result
            venv_activate = f"/opt/tool/{target}/bin/activate"
            continue
        for name in named:
            target = _resolve(here, name)
            if target is None or str(target) not in files:
                result["reason"] = (f"An installation step reads a file the commit does not hold "
                                    f"({c['file']}, line {c['line']}: `{text}`).")
                return result
        if not _non_builder_re.match(text):
            builders.append((str(here), text))

    if len(set(builders)) != len(builders):
        result["reason"] = ("More than one installation is documented with the same steps; "
                            "STRhub does not choose between them.")
        return result

    uses_conda = any(USES_CONDA.match(c["text"]) for c in commands)
    submodules_documented = bool(
        clone_submodules or any(re.match(r"git submodule update\b", c["text"]) for c in commands)
    )
    activated = [c["argv"][-1] for c in commands if re.match(r"(?:conda|source) activate\b", c["text"])]
    environment = activated[-1] if activated else None
    dockerfile = carrier(commands, uses_conda, environment, venv_activate)
    base_desc = BASE_CONDA if uses_conda else BASE_PLAIN
    if submodules_documented:
        base_desc += "; git submodules"
    first = commands[0]
    result.pop("gap")
    result.update(
        ready=True, repo=repo, ref=ref, documents=documents, commands=commands,
        published_alternatives=published, conda_environment=environment,
        base_condition={
            "image": BASE_IMAGE,
            "description": base_desc,
            "role": "constant evaluator baseline",
            "baseline": {
                "env": {"DEBIAN_FRONTEND": "noninteractive"},
                "apt_assume_yes": True,
                "apt_update": True,
                "packages": list(BASELINE_PACKAGES),
                "miniforge": (
                    {"version": MINIFORGE_VERSION, "url": MINIFORGE_URL, "sha256": MINIFORGE_SHA256}
                    if uses_conda else None
                ),
            },
            "added_packages": list(BASELINE_PACKAGES),
            "miniforge": uses_conda,
            "submodules": submodules_documented,
        },
        citation={"repo": repo, "ref": ref, "path": first["file"], "line": first["line"],
                  "end_line": commands[-1]["line"], "verified": True,
                  "document_sha256": next(d["sha256"] for d in documents if d["path"] == first["file"])},
        carrier_dockerfile=dockerfile, carrier_sha256=digest(dockerfile),
        reason="Transcribe the installation commands the repository documents, unchanged and in order, "
               "into a constant evaluator baseline carrier; no adaptive step, dependency, option or choice was added.")
    return result


def _resolve(here: pathlib.PurePosixPath, name: str) -> pathlib.PurePosixPath | None:
    """`name` from `here`, inside the repository; None when it leaves it."""
    if name.startswith(("/", "~")):
        return None
    parts: list[str] = []
    for part in (here / name).parts:
        if part == "..":
            if not parts:
                return None
            parts.pop()
        elif part != ".":
            parts.append(part)
    return pathlib.PurePosixPath(*parts) if parts else pathlib.PurePosixPath(".")


def carrier(commands: list[dict], uses_conda: bool, environment: str | None,
            venv_activate: str | None = None) -> str:
    """The evaluator's envelope around the literal commands. Everything that
    is not one of them is the upfront-declared constant baseline."""
    lines = ["# Evaluator carrier: strhub-documented-install/1; not an upstream Dockerfile."]
    lines += base_lines(uses_conda)
    lines += ['COPY [".", "/opt/tool"]', "WORKDIR /opt/tool"]
    # One shell, so `cd`, `conda activate` and `source .../bin/activate` carry
    # from one documented line to the next as they would in the reader's
    # terminal; the first failure stops it.
    script = "set -eo pipefail\n" + "\n".join(c["text"] for c in commands) + "\n"
    lines.append("RUN " + json.dumps(["bash", "-lc", script]))
    if environment:
        lines.append("RUN " + json.dumps(["bash", "-c", f"echo 'conda activate {environment}' > /etc/profile.d/zz-strhub-env.sh"]))
    if venv_activate:
        lines.append("RUN " + json.dumps(["bash", "-c", f"echo 'source {venv_activate}' >> /etc/profile.d/zz-strhub-env.sh"]))
    lines.append('ENTRYPOINT ["/bin/bash", "-lc"]')
    return "\n".join(lines) + "\n"


def base_lines(uses_conda: bool) -> list[str]:
    """The constant, upfront-declared base environment every carrier starts from."""
    lines = [
        "FROM " + BASE_IMAGE,
        "ENV DEBIAN_FRONTEND=noninteractive",
        "RUN " + json.dumps([
            "bash", "-c",
            "echo 'APT::Get::Assume-Yes \"true\";' > /etc/apt/apt.conf.d/90strhub "
            "&& apt-get update "
            "&& apt-get install --no-install-recommends " + " ".join(BASELINE_PACKAGES),
        ]),
    ]
    if uses_conda:
        lines += [
            "RUN " + json.dumps([
                "bash", "-c",
                f"curl -fsSL {MINIFORGE_URL} -o /tmp/miniforge.sh && "
                f"echo '{MINIFORGE_SHA256}  /tmp/miniforge.sh' | sha256sum -c - && "
                "bash /tmp/miniforge.sh -b -p /opt/conda && rm /tmp/miniforge.sh && "
                # A login shell may reset PATH; conda stays on it either way.
                "echo 'export PATH=/opt/conda/bin:$PATH' > /etc/profile.d/00-strhub-conda.sh && "
                "ln -s /opt/conda/etc/profile.d/conda.sh /etc/profile.d/conda.sh",
            ]),
            "ENV PATH=/opt/conda/bin:$PATH",
        ]
    return lines


def installation(proposal: dict, manifest: dict) -> dict:
    result = discover(proposal)
    if manifest.get("environment") != ENVIRONMENT or manifest.get("source") != {
            "repo": proposal.get("repo"), "ref": proposal.get("ref")}:
        return {"profile": PROFILE, "ready": False, "method": result.get("method", "unknown"),
                "reason": "The effective manifest does not match the documented installation plan."}
    return result


def verify_checkout(root, install: dict) -> None:
    """Re-derive the plan from the actual source bytes, not a saved ready flag."""
    import _paths
    if not install.get("ready") or install.get("profile") != PROFILE:
        raise ValueError("no proven documented installation")
    root = pathlib.Path(root)
    documents = []
    for doc in install.get("documents") or []:
        path = _paths.confined(root, doc.get("path"))
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != doc.get("sha256"):
            raise ValueError(f"upstream evidence differs at pinned checkout: {doc.get('path')}")
        documents.append({"file": doc["path"], "origin": "repo", "text": raw.decode("utf-8")})
    tree = sorted(p.relative_to(root).as_posix() for p in root.rglob("*")
                  if ".git" not in p.relative_to(root).parts and (p.is_file() or p.is_symlink()))
    proposal = {"repo": install.get("repo"), "ref": install.get("ref"),
                "build": {"method": install.get("method")}, "tree_paths": tree, "source_documents": documents}
    if discover(proposal) != install:
        raise ValueError("documented installation plan does not match its upstream evidence")


def materialise(root, install: dict, destination) -> None:
    verify_checkout(root, install)
    with destination.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(install["carrier_dockerfile"])
    if hashlib.sha256(destination.read_bytes()).hexdigest() != install["carrier_sha256"]:
        raise ValueError("documented installation carrier digest mismatch")
