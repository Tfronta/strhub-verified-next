"""What a pip-style installation installs, read the way pip reads it.

One reading shared by every module that asks whether a documented
installation builds THIS commit or fetches code from elsewhere:

  - the command is split into words by shell rules (`shlex`), so a quoted
    URL is the same target as an unquoted one;
  - any front-end that takes pip's arguments is an installer: `pip`,
    `pip3`, `pip3.11`, `python -m pip`, `python3.10 -m pip`, `uv pip`,
    `pipx`;
  - each target is classified by its FORM (PEP 508 / pip's own rules), never
    by its host: a VCS URL (`git+<scheme>://`, `hg+`, `svn+`, `bzr+`,
    `git://`), an archive or any other URL (`name @ https://...`,
    `https://host/x/archive/v1.tar.gz`), a local path, or a name resolved
    from a package index;
  - the same reading applies to the requirements a command installs from a
    file: a requirements file's lines and the `pip:` list of a conda
    environment file.
"""
from __future__ import annotations

import re
import shlex

#: pip options that take a value as the next word.
_OPTS_WITH_VALUE = {
    "-r", "--requirement", "-c", "--constraint", "-i", "--index-url", "--extra-index-url",
    "-f", "--find-links", "-t", "--target", "--prefix", "--root", "--src", "--python",
    "--platform", "--python-version", "--implementation", "--abi", "--upgrade-strategy",
    "--progress-bar", "--global-option", "--config-settings", "-C", "--trusted-host",
    "--proxy", "--cache-dir", "--log", "--timeout", "--retries", "--exists-action",
    "--cert", "--client-cert", "--spec", "--pip-args", "--index", "--python-preference",
}
_VCS_URL = re.compile(r"^(?:(?:git|hg|svn|bzr)\+[a-z][a-z0-9+.-]*://|git://)", re.I)
_ANY_URL = re.compile(r"^[a-z][a-z0-9+.-]*://", re.I)
_NAME_AT_URL = re.compile(r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]*\])?\s*@\s*(?P<url>\S+)")
_REQ_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*")
#: Where a document says to install from: one shell step of a line.
_STEP_SPLIT = re.compile(r"\s*(?:&&|\|\||;)\s*")

REMOTE = ("vcs", "url")


def _words(command: str) -> list[str] | None:
    try:
        return shlex.split(command, comments=True)
    except ValueError:
        return None


def install_args(command: str) -> list[str] | None:
    """The arguments after `install` when `command` is a pip-style install,
    else None. Leading `VAR=value` assignments and `sudo` are skipped."""
    words = _words(command or "")
    if not words:
        return None
    i = 0
    while i < len(words) and (re.fullmatch(r"[A-Za-z_]\w*=\S*", words[i]) or words[i] == "sudo"):
        i += 1
    rest = words[i:]
    if not rest:
        return None
    exe = rest[0].rsplit("/", 1)[-1]
    if re.fullmatch(r"pip\d*(?:\.\d+)*", exe):
        rest = rest[1:]
    elif re.fullmatch(r"python\d*(?:\.\d+)*", exe) and rest[1:3] == ["-m", "pip"]:
        rest = rest[3:]
    elif exe == "uv" and rest[1:2] == ["pip"]:
        rest = rest[2:]
    elif exe == "pipx":
        rest = rest[1:]
    else:
        return None
    while rest and rest[0].startswith("-") and rest[0] != "install":
        rest = rest[2:] if rest[0] in _OPTS_WITH_VALUE else rest[1:]
    if not rest or rest[0] != "install":
        return None
    return rest[1:]


def _split_args(args: list[str]) -> tuple[list[str], list[str]]:
    targets: list[str] = []
    req_files: list[str] = []
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-e", "--editable") and i + 1 < len(args):
            targets.append(args[i + 1])
            i += 2
            continue
        if a in ("-r", "--requirement") and i + 1 < len(args):
            req_files.append(args[i + 1])
            i += 2
            continue
        if a.startswith("--requirement="):
            req_files.append(a.split("=", 1)[1])
            i += 1
            continue
        if a.startswith("-r") and len(a) > 2:
            req_files.append(a[2:])
            i += 1
            continue
        if a.startswith("-"):
            i += 2 if (a in _OPTS_WITH_VALUE and "=" not in a) else 1
            continue
        if i + 2 < len(args) and args[i + 1] == "@":   # `name @ url`, unquoted
            targets.append(f"{a} @ {args[i + 2]}")
            i += 3
            continue
        targets.append(a)
        i += 1
    return targets, req_files


def install_targets(command: str) -> list[str] | None:
    """The requirement specifiers a pip-style install names, in order, or
    None when `command` is not one."""
    args = install_args(command)
    return None if args is None else _split_args(args)[0]


def requirement_files(command: str) -> list[str]:
    """The requirements files (`-r FILE`) a pip-style install reads."""
    args = install_args(command)
    return [] if args is None else _split_args(args)[1]


def classify_target(target: str) -> tuple[str, str]:
    """(`vcs` | `url` | `local` | `index`, location) for one requirement
    specifier: `vcs` for a version-control URL, `url` for any other URL (an
    archive or a wheel on any host), `local` for a path, `index` for a name
    a package index resolves."""
    spec = (target or "").strip()
    m = _NAME_AT_URL.match(spec)
    where = m.group("url") if m else spec
    if _VCS_URL.match(where):
        return "vcs", where
    if _ANY_URL.match(where):
        return "url", where
    if where.startswith((".", "/", "~")) or "/" in where or where.endswith((".whl", ".tar.gz", ".zip")):
        return "local", where
    return "index", where


def remote_targets(command: str) -> list[tuple[str, str]]:
    """(kind, specifier) for each target of a pip-style install that fetches
    code from a URL rather than the checkout or a package index."""
    out = []
    for t in install_targets(command) or []:
        kind, _ = classify_target(t)
        if kind in REMOTE:
            out.append((kind, t))
    return out


def normalized_name(spec: str) -> str | None:
    """The PEP 503 normalized project name a specifier installs (`STR_kit[x]>=1`
    -> `str-kit`), or None for a URL or a path."""
    m = _NAME_AT_URL.match(spec or "")
    if m:
        return re.sub(r"[-_.]+", "-", m.group("name")).lower()
    if classify_target(spec)[0] != "index":
        return None
    m = _REQ_NAME.match(spec)
    return re.sub(r"[-_.]+", "-", m.group(0)).lower() if m else None


def names_repository(location: str, owner: str, name: str) -> bool:
    """Whether a URL or specifier points at the repository `owner/name`, on
    any host: `.../owner/name(.git)`, a path ending in `/name`, `#egg=name`,
    or a PEP 508 `name @ url` whose name is the project's."""
    if normalized_name(location) == re.sub(r"[-_.]+", "-", name.lower()) and _NAME_AT_URL.match(location or ""):
        return True
    low = (location or "").lower()
    owner, name = owner.lower(), name.lower()
    if f"{owner}/{name}" in low or re.search(rf"/{re.escape(name)}(?:\.git|/|@|#|$)", low):
        return True
    egg = re.search(r"egg=([\w.-]+)", low)
    return bool(egg) and re.sub(r"[-_.]+", "-", egg.group(1)) == re.sub(r"[-_.]+", "-", name)


def requirements_in_file(path: str, text: str) -> list[tuple[int, str]]:
    """(line_no, specifier) for each requirement a requirements file or the
    `pip:` list of a conda environment file declares."""
    out: list[tuple[int, str]] = []
    lines = (text or "").splitlines()
    if re.search(r"\.ya?ml$", path or "", re.I):
        pip_indent: int | None = None
        for n, raw in enumerate(lines, 1):
            m = re.match(r"^(\s*)-\s*pip\s*:\s*$", raw)
            if m:
                pip_indent = len(m.group(1))
                continue
            if pip_indent is None:
                continue
            item = re.match(r"^(\s*)-\s*(.+?)\s*$", raw)
            if item and len(item.group(1)) > pip_indent:
                spec = item.group(2).strip("'\"")
                if not spec.startswith("#"):
                    out.append((n, spec))
            elif raw.strip() and len(raw) - len(raw.lstrip()) <= pip_indent:
                pip_indent = None
        return out
    for n, raw in enumerate(lines, 1):
        line = re.sub(r"(?:^|\s)#.*$", "", raw).strip()
        if not line or line.startswith("-") and not line.startswith(("-e ", "--editable ")):
            continue
        out.append((n, re.sub(r"^(?:-e|--editable)\s+", "", line)))
    return out


def remote_requirements(path: str, text: str) -> list[dict]:
    """The requirements of a requirements file or conda environment file that
    fetch code from a URL: [{"line", "target", "kind", "location"}]."""
    out = []
    for n, spec in requirements_in_file(path, text):
        kind, where = classify_target(spec)
        if kind in REMOTE:
            out.append({"line": n, "target": spec, "kind": kind, "location": where})
    return out


def find_remote_install(text: str) -> str | None:
    """The first shell step in `text` that pip-installs from a URL, with its
    whitespace collapsed."""
    for raw in (text or "").splitlines():
        line = re.sub(r"^\s*(?:[$>]\s+)?", "", raw).strip().strip("`")
        if "install" not in line:
            continue
        for step in _STEP_SPLIT.split(line):
            if remote_targets(step):
                return " ".join(step.split())
    return None
