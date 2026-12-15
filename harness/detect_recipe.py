"""Propose a verification recipe from a public repository, deterministically.

This is the first step of a trial: what a careful stranger would work out from
the repository alone, before running anything. It reads the file tree and the
README at the pinned ref and answers, with the evidence for each answer:

  build        how the tool is installed (Dockerfile in the repo, conda env,
               pip, make/cmake, cargo, go, or "unknown")
  example_data test inputs shipped in the repository, by kind
  commands     command lines quoted in the README that invoke the tool
  input_type   which STRhub reference dataset the tool most likely takes
  output       the output format the README describes
  readme.gaps  what the README does NOT say, of the things a stranger needs

Nothing here is a judgement about the tool. A gap is a fact about the
documentation, reported so the trial can say "could not determine how to run
this" with the list of what was missing, instead of failing silently. The
strict procedure review blocks what this reader cannot establish; no agent
fills the gaps. This is testable offline against snapshots in testdata/repos/.

Beyond the README it reads, at the same ref: the documents and wiki pages the
README links, the build and packaging files, the loci files the repository
ships, what Bioconda holds and the release's assets (gather()). A snapshot
written by snapshot_repo.py freezes all of it for offline tests.

Usage:
  python harness/detect_recipe.py <repo-url> <ref> [--tag v1.2] [--json out.json]
  python harness/detect_recipe.py --offline harness/testdata/benchmark/longtr
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fidelity  # noqa: E402
import pip_targets  # noqa: E402
import datasets as datasets_lib  # noqa: E402

RAW = "https://raw.githubusercontent.com"
API = "https://api.github.com"

README_NAMES = ["README.md", "readme.md", "README.MD", "Readme.md", "README.rst",
                "README.txt", "README"]

# --- build detection ---------------------------------------------------------
# (path, method). First match wins within a tier; tiers are ordered so a
# repository that ships a Dockerfile is built with it, and one that ships a
# conda environment gets conda before pip is considered.
BUILD_FILES = [
    ("Dockerfile", "dockerfile"),
    ("docker/Dockerfile", "dockerfile"),
    ("environment.yml", "conda"),
    ("environment.yaml", "conda"),
    ("pyproject.toml", "pip"),
    ("setup.py", "pip"),
    ("requirements.txt", "pip"),
    ("CMakeLists.txt", "cmake"),
    ("Makefile", "make"),
    ("makefile", "make"),
    ("Cargo.toml", "cargo"),
    ("go.mod", "go"),
    ("package.json", "node"),
]

# --- example data ------------------------------------------------------------
DATA_EXT = {
    "fastq": (".fastq", ".fq", ".fastq.gz", ".fq.gz"),
    "bam": (".bam", ".cram"),
    "sam": (".sam",),
    "signal": (".fast5", ".pod5"),
    "maf": (".maf", ".maf.gz"),
    "vcf": (".vcf", ".vcf.gz"),
    "fasta": (".fa", ".fasta", ".fa.gz", ".fasta.gz"),
    "bed": (".bed",),
    "fsa": (".fsa", ".hid"),
}
DATA_DIRS = re.compile(r"(^|/)(examples?|tests?|testdata|test_data|data|demo|samples?|tutorial|toy)(/|$)",
                       re.IGNORECASE)
# Vendored code is not the tool: htslib's test fasta files are not HipSTR's
# example data, and its scripts are not HipSTR's entry points.
VENDOR_DIRS = re.compile(r"(^|/)(lib|libs|third[_-]?party|vendor|external|deps|node_modules|"
                         r"htslib|submodules?|unused|\.github"
                         # A copy of somebody else's release, named with its
                         # version: vamos ships abPOA-1.4.1/ and spoa-4.1.5/.
                         r"|[A-Za-z][\w]*[-_]v?\d+(?:\.\d+)+)(/|$)", re.IGNORECASE)
OUTPUT_DIRS = re.compile(r"output|result", re.IGNORECASE)
#: Tests, examples and documentation carry build files of their own (a
#: test/CMakeLists.txt) that do not build the tool.
TEST_DIRS = re.compile(r"(^|/)(tests?|testing|examples?|docs?|benchmarks?|test_?data|testdata|demo)(/|$)",
                       re.IGNORECASE)
CONDA_ENV_FILE = re.compile(r"(^|/)[^/]*(env|environment|conda)[^/]*\.ya?ml$", re.IGNORECASE)

# --- README signals ----------------------------------------------------------
INSTALL_RE = re.compile(
    r"\b(pip3? install|conda (?:install|env create|create)|mamba (?:install|create)|"
    r"micromamba|make\b|cmake\b|cargo (?:build|install)|go (?:build|install)|"
    r"docker (?:build|pull|run)|apt(?:-get)? install|npm install|Rscript|"
    r"install\.packages|python setup\.py install|\./configure)",
    re.IGNORECASE,
)
INPUT_SIGNALS = {
    "bam": re.compile(r"\.bam\b|--bams?\b|\bbam files?\b|\baligned reads\b|\bsamtools\b", re.I),
    "fastq": re.compile(r"\.f(?:ast)?q(?:\.gz)?\b|\bfastq\b|--fastq\b|\braw reads\b", re.I),
    # Brand: who made the sequencer (a count of these names a platform).
    "ont": re.compile(r"\bnanopore\b|\bont\b|\bR9\.4|\bR10\b|\bguppy\b|\bdorado\b", re.I),
    "pacbio": re.compile(r"\bpacbio\b|\bpacific biosciences\b|\bhifi\b", re.I),
    "illumina": re.compile(r"\billumina\b|\bmiseq\b|\bnextseq\b|\bforenseq\b|\bpowerseq\b", re.I),
    # Modality: how long the reads are, whoever made them. Long reads come
    # from more than one platform, so they never name one.
    "short": re.compile(r"\bshort[- ]?reads?\b|\bamplicon\b|\bpaired[- ]end\b", re.I),
    "long": re.compile(r"\blong[- ]?reads?\b|\bminimap2\b", re.I),
    "hg38": re.compile(r"\bhg38\b|\bgrch38\b", re.I),
    "hg19": re.compile(r"\bhg19\b|\bgrch37\b|\bb37\b|\bhs37d5\b|\bncbi37\b", re.I),
    "ystr": re.compile(r"\by-?strs?\b|\bDYS\d{3}", re.I),
    "snp": re.compile(r"\bsnps?\b|\bisnp\b|\bphenotypic\b|\bancestry\b", re.I),
    "ce": re.compile(r"\.fsa\b|\.hid\b|\bcapillary\b|\belectropherogram\b", re.I),
}
OUTPUT_SIGNALS = [
    ("vcf", re.compile(r"\.vcf(?:\.gz)?\b|\bvcf\b", re.I)),
    ("tsv", re.compile(r"\.tsv\b|\btab[- ]?(?:delimited|separated)\b|\.txt\b", re.I)),
    ("csv", re.compile(r"\.csv\b|\bcomma[- ]separated\b", re.I)),
    ("json", re.compile(r"\.json\b", re.I)),
]
# Words that mean "tell me how to use it" and are not the tool itself.
SHELL_NOISE = {"cd", "ls", "cat", "wget", "curl", "git", "unzip", "tar", "gunzip", "gzip",
               "echo", "export", "source", "sudo", "pip", "pip3", "conda", "mamba",
               "micromamba", "make", "cmake", "docker", "apt", "apt-get", "python", "python3",
               "perl", "Rscript", "bash", "sh", "chmod", "mkdir", "cp", "mv", "rm", "samtools",
               "bwa", "minimap2", "bcftools", "bgzip", "tabix", "zcat", "7z", "head", "tail",
               "awk", "sed", "grep", "sort", "cut", "tee", "xargs", "time"}


def _get(url: str, token: str | None = None, binary: bool = False) -> bytes | str | None:
    req = urllib.request.Request(url, headers={"User-Agent": "strhub-verified/detect_recipe"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 (fixed public hosts)
            data = r.read()
    except urllib.error.HTTPError as e:
        if token and e.code in (401, 403):
            return _get(url, token=None, binary=binary)
        if e.code == 404:
            return None
        raise
    return data if binary else data.decode("utf-8", "replace")


def repo_slug(repo_url: str) -> str:
    m = re.match(r"^https://github\.com/([A-Za-z0-9._-]+)/([A-Za-z0-9._-]+?)(?:\.git)?/?$", repo_url.strip())
    if not m:
        raise SystemExit(f"::error::not a public GitHub repository URL: {repo_url}")
    return f"{m.group(1)}/{m.group(2)}"


def fetch_tree(slug: str, ref: str, token: str | None) -> dict:
    if ".." in ref.split("/") or ref.startswith("/"):
        raise SystemExit(f"::error::refusing ref {ref!r}")
    raw = _get(f"{API}/repos/{slug}/git/trees/{ref}?recursive=1", token)
    if raw is None:
        raise SystemExit(f"::error::{slug}@{ref}: repository or ref not found")
    t = json.loads(raw)
    return {"tree": [{"path": e["path"], "type": e["type"], "size": e.get("size", 0)} for e in t["tree"]],
            "truncated": bool(t.get("truncated"))}


def fetch_readme(slug: str, ref: str) -> tuple[str, str | None]:
    for name in README_NAMES:
        text = _get(f"{RAW}/{slug}/{ref}/{name}")
        if text is not None:
            return text, name
    return "", None


def load_offline(d: pathlib.Path) -> tuple[dict, str, str]:
    t = json.loads((d / "tree.json").read_text())
    readme = (d / "README.md").read_text() if (d / "README.md").exists() else ""
    return t, readme, t.get("repo", "")


# --- beyond the README ----------------------------------------------------------
# On 24 September 2026, ten of eighteen STR tools the engine had never seen kept
# their usage outside the README: a docs/ folder, the wiki, a Read the Docs
# site. Everything read here is still the repository's own word (or its
# author's, on the wiki and a registry), and each piece says where it came from.

#: Build and packaging files whose CONTENTS say how the tool is built and what
#: its executables are called: console scripts, add_executable, [[bin]].
BUILD_CONTENT_NAMES = {"Makefile", "makefile", "CMakeLists.txt", "setup.py", "setup.cfg",
                       "pyproject.toml", "Cargo.toml", "DESCRIPTION", "configure.ac",
                       "install.sh", "INSTALL.sh", "requirements.txt", "go.mod", "Dockerfile"}
MAX_FILE_BYTES = 200_000
MAX_DOCS = 12
MAX_WIKI = 6

#: Where usage is written when it is not in the README. A link or explicit
#: filename reference from the README inside the repository is followed, along
#: with standard root and subfolder documentation files outside vendored trees.
DOC_EXT = (".md", ".markdown", ".rst", ".txt", ".rmd")
MD_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)|href=[\"']([^\"']+)[\"']|<(https?://[^>\s]+)>|`([^`]+)`_")
_ROOT_README_RE = re.compile(r"^readme(?:\.[^/]+)?$", re.I)
_ROOT_PLAIN_DOC_RE = re.compile(
    r"^(?:install(?:ation)?|building|build|compiling|setup|usage|quickstart|quick[-_]start|"
    r"getting[-_]started|tutorial|manual|guide|howto|how[-_]to)$",
    re.I,
)
_DOC_STEM_RE = re.compile(
    r"^(?:readme|\d*[-_ ]*(?:install(?:ation)?|building|build|compiling|setup|usage|quick[-_]?start|"
    r"getting[-_]?started|tutorial|manual|guide|examples?|running|howto|how[-_]to|intro(?:duction)?))"
    r"(?:[-_ .][\w.-]+)?$",
    re.I,
)
_ADMIN_DOC_RE = re.compile(
    r"(?:^|/)(?:changelog|changes|news|history|authors?|credits|contributors?|contributing|"
    r"code[_-]of[_-]conduct|licen[cs]e|copying|notice|patents?|security|release[_-]?notes?|todo)"
    r"(?:\.[^/]+)?$",
    re.I,
)
_DOC_SUBDIR_RE = re.compile(
    r"^(?:docs?|documentation|manual|wiki|vignettes?|guides?|examples?|tutorials?)/(?:[^/]+/)?[^/]+$",
    re.I,
)
_PLAIN_DOC_REF_RE = re.compile(
    r"\b(?:see|refer\s+to|read|check|consult|follow)\s+(?:the\s+)?[`\"']?([A-Za-z0-9_./-]+)[`\"']?",
    re.I,
)


def _is_repo_doc_candidate(path: str, *, allow_any_linked_txt: bool = False) -> bool:
    """True when `path` is a human-facing repository documentation file (not a
    build manifest, vendored dependency doc, data table, or root README)."""
    if not path or _ROOT_README_RE.match(path) or VENDOR_DIRS.search(path) or _ADMIN_DOC_RE.search(path):
        return False
    pp = pathlib.PurePosixPath(path)
    if pp.name in BUILD_CONTENT_NAMES or CONDA_ENV_FILE.search(path):
        return False
    low_name = pp.name.lower()
    if len(pp.parts) == 1:
        if _ROOT_PLAIN_DOC_RE.match(pp.name):
            return True
        if low_name.endswith(DOC_EXT):
            return allow_any_linked_txt or bool(_DOC_STEM_RE.match(pp.stem))
        return False
    if OUTPUT_DIRS.search(path):
        return False
    if low_name.endswith((".md", ".markdown", ".rst", ".rmd")):
        return True
    if low_name.endswith(".txt"):
        return allow_any_linked_txt or bool(_DOC_STEM_RE.match(pp.stem))
    return False


def build_content_paths(paths: list[str]) -> list[str]:
    """The build and packaging files worth reading, at most two levels down and
    never under vendored code or tests."""
    out = []
    for p in paths:
        pp = pathlib.PurePosixPath(p)
        if len(pp.parts) > 3 or VENDOR_DIRS.search(p) or TEST_DIRS.search(p):
            continue
        if pp.name in BUILD_CONTENT_NAMES or pp.suffix in (".nimble",) \
                or CONDA_ENV_FILE.search(p):
            out.append(p)
    # Shallow first: the root's Makefile is the one the README means.
    out.sort(key=lambda p: (p.count("/"), p))
    return out[:14]


_NON_HG38_CATALOG_RE = re.compile(
    r"(?:^|[/_.-])(?:hg19|grch37|b37|hs37d5|hs37|hg18|grch36|t2t|chm13|mm10|mm39|dm6|ce11)(?:$|[/_.-])",
    re.I,
)
_HG38_CATALOG_RE = re.compile(r"(?:^|[/_.-])(?:hg38|grch38)(?:$|[/_.-])", re.I)
_JSON_CATALOG_NAME_RE = re.compile(r"(?:catalog|loci|repeat|region|panel|str)", re.I)


def catalog_content_paths(tree: list[dict], max_bytes: int = 250_000) -> list[str]:
    """Small repository-shipped hg38 loci catalog files (.bed / catalog .json)
    outside vendor/test/output directories, used to check coordinate overlap
    against STRhub's forensic vs medical reference panels."""
    out: list[str] = []
    for e in tree:
        if e.get("type") != "blob":
            continue
        size = e.get("size")
        if size is not None and (size <= 0 or size > max_bytes):
            continue
        p = e["path"]
        if VENDOR_DIRS.search(p) or TEST_DIRS.search(p) or OUTPUT_DIRS.search(p):
            continue
        low = p.lower()
        if _NON_HG38_CATALOG_RE.search(low):
            continue
        if low.endswith(".bed") or (low.endswith(".json") and _JSON_CATALOG_NAME_RE.search(pathlib.PurePosixPath(low).name)):
            out.append(p)
    out.sort(key=lambda p: (0 if _HG38_CATALOG_RE.search(p) else 1, p.count("/"), p))
    return out[:6]


def linked_docs(readme: str, slug: str, paths: set[str]) -> tuple[list[str], list[str]]:
    """In-repository documents and wiki pages the README links or refers to,
    followed by standard unlinked repository documentation files:
    ([repo paths], [wiki page names])."""
    owner_repo = slug.lower()
    repo_docs: list[str] = []
    wiki: list[str] = []
    non_vendor_by_lower: dict[str, str] = {}
    for p in sorted(paths):
        if not VENDOR_DIRS.search(p):
            non_vendor_by_lower.setdefault(p.lower(), p)

    def _add_doc(candidate: str, *, linked: bool = False) -> None:
        clean = candidate.strip().lstrip("./")
        if not clean:
            return
        resolved = clean if clean in paths else non_vendor_by_lower.get(clean.lower())
        if resolved and _is_repo_doc_candidate(resolved, allow_any_linked_txt=linked):
            if resolved not in repo_docs:
                repo_docs.append(resolved)
            return
        base_dir = clean.rstrip("/")
        for rname in README_NAMES:
            sub_readme = f"{base_dir}/{rname}"
            hit = sub_readme if sub_readme in paths else non_vendor_by_lower.get(sub_readme.lower())
            if hit and _is_repo_doc_candidate(hit, allow_any_linked_txt=True):
                if hit not in repo_docs:
                    repo_docs.append(hit)
                return

    for m in MD_LINK.finditer(readme):
        target = next(g for g in m.groups() if g)
        target = target.split("#")[0].strip()
        if not target:
            continue
        low = target.lower()
        w = re.match(rf"https?://github\.com/{re.escape(owner_repo)}/wiki/?([^?#]*)", low)
        if w:
            page = target.split("/wiki", 1)[1].strip("/") or "Home"
            if page not in wiki:
                wiki.append(page)
            continue
        b = re.match(rf"https?://github\.com/{re.escape(owner_repo)}/(?:blob|tree)/[^/]+/(.+)", target, re.I)
        path = b.group(1) if b else (None if re.match(r"^[a-z]+:", target) else target.lstrip("./"))
        if path:
            _add_doc(path, linked=True)

    # Plain-text prose pointers ("See INSTALL for details", "refer to Example/README.md")
    # are followed when they name an actual documentation file in the commit tree.
    for m_ref in _PLAIN_DOC_REF_RE.finditer(readme):
        ref_target = m_ref.group(1).rstrip(".,;:)")
        if ref_target:
            _add_doc(ref_target, linked=False)

    # Unlinked standard documentation in the root (`INSTALL`, `USAGE.md`, etc.)
    # and in `docs/`, `documentation/`, `manual/`, `vignettes/`, `examples/`,
    # or `tutorials/` folders (up to two levels down, never inside vendored trees).
    usage = re.compile(r"usage|tutorial|example|quick|getting|start|run|install|build|manual|guide|intro", re.I)
    example_top = re.compile(r"^(?:examples?|tutorials?)/", re.I)
    auto = [
        p for p in sorted(paths)
        if p not in repo_docs
        and (p.count("/") == 0 or _DOC_SUBDIR_RE.match(p))
        and _is_repo_doc_candidate(p, allow_any_linked_txt=False)
    ]
    auto.sort(
        key=lambda p: (
            0 if p.count("/") == 0 else (2 if example_top.match(p) else 1),
            not usage.search(p),
            p.count("/"),
            p.lower(),
        )
    )
    repo_docs += auto
    return repo_docs[:MAX_DOCS], wiki[:MAX_WIKI]


def fetch_file(slug: str, ref: str, path: str) -> str | None:
    """An optional read: a file that cannot be fetched is a file not read,
    never a failed proposal (the tree and the README are the required ones)."""
    try:
        text = _get(f"{RAW}/{slug}/{ref}/{urllib.parse.quote(path, safe='/')}")
    except Exception:  # noqa: BLE001
        return None
    return text[:MAX_FILE_BYTES] if isinstance(text, str) else None


def fetch_wiki_page(slug: str, page: str) -> str | None:
    """A wiki page, as Markdown. Wikis are not versioned with the code: the
    page is read as it is today, and the proposal says so."""
    for name in (page, page.replace(" ", "-")):
        try:
            text = _get(f"{RAW}/wiki/{slug}/{urllib.parse.quote(name, safe='/')}.md")
        except Exception:  # noqa: BLE001
            return None
        if isinstance(text, str):
            return text[:MAX_FILE_BYTES]
    return None


def packaging(files: dict[str, str]) -> dict:
    """What the packaging declares: {"packages": [...], "executables": [...]}.

    The executables (console scripts, scripts=, add_executable, [[bin]],
    nimble bin) are what a user types, written down more reliably here than
    anywhere else; the package names are what a registry knows the tool by."""
    packages: list[str] = []
    exes: list[str] = []

    def add(lst: list[str], n: str) -> None:
        n = n.strip().strip("'\"")
        if n and n not in lst and PROGRAM_RE.match(n):
            lst.append(n)

    for path, text in files.items():
        base = pathlib.PurePosixPath(path).name
        if base == "setup.py":
            m = re.search(r"console_scripts['\"]?\s*[:=]\s*\[([^\]]*)\]", text)
            if m:
                for entry in re.findall(r"['\"]\s*([\w.+-]+)\s*=", m.group(1)):
                    add(exes, entry)
            m = re.search(r"\bscripts\s*=\s*\[([^\]]*)\]", text)
            if m:
                for sc in re.findall(r"['\"]([^'\"]+)['\"]", m.group(1)):
                    add(exes, pathlib.PurePosixPath(sc).name)
            m = re.search(r"\bname\s*=\s*['\"]([\w.-]+)['\"]", text)
            if m:
                add(packages, m.group(1))
        elif base == "setup.cfg":
            m = re.search(r"console_scripts\s*=\s*\n((?:[ \t]+.*\n?)+)", text)
            if m:
                for entry in re.findall(r"^\s*([\w.+-]+)\s*=", m.group(1), re.M):
                    add(exes, entry)
            m = re.search(r"^\[metadata\][^\[]*?^name\s*=\s*([\w.-]+)", text, re.M | re.S)
            if m:
                add(packages, m.group(1))
        elif base == "pyproject.toml":
            for sect in re.finditer(r"^\[(?:project\.scripts|tool\.poetry\.scripts)\]\s*\n((?:(?!\[).*\n?)*)", text, re.M):
                for entry in re.findall(r"^\s*['\"]?([\w.+-]+)['\"]?\s*=", sect.group(1), re.M):
                    add(exes, entry)
            m = re.search(r"^\[(?:project|tool\.poetry)\][^\[]*?^name\s*=\s*['\"]([\w.-]+)['\"]", text, re.M | re.S)
            if m:
                add(packages, m.group(1))
        elif base == "Cargo.toml":
            for m in re.finditer(r"^\[\[bin\]\][^\[]*?^name\s*=\s*['\"]([\w.-]+)['\"]", text, re.M | re.S):
                add(exes, m.group(1))
            m = re.search(r"^\[package\][^\[]*?^name\s*=\s*['\"]([\w.-]+)['\"]", text, re.M | re.S)
            if m:
                add(packages, m.group(1))
        elif base == "CMakeLists.txt":
            for m in re.finditer(r"add_executable\s*\(\s*([A-Za-z][\w.+-]*)", text):
                if not re.search(r"test|bench|example", m.group(1), re.I):
                    add(exes, m.group(1))
        elif base == "DESCRIPTION":
            m = re.search(r"^Package:\s*([\w.]+)", text, re.M)
            if m:
                add(packages, m.group(1))
        elif path.endswith(".nimble"):
            add(packages, pathlib.PurePosixPath(path).stem)
            m = re.search(r"^bin\s*=\s*@\[([^\]]*)\]", text, re.M)
            if m:
                for b in re.findall(r"['\"]([^'\"]+)['\"]", m.group(1)):
                    add(exes, pathlib.PurePosixPath(b).name)
    return {"packages": packages, "executables": exes}


def bioconda_versions(package: str) -> list[str] | None:
    """The versions of a Bioconda package, or None when there is no such
    package (or the registry could not be asked: never a reason to fail)."""
    if not re.match(r"^[a-z0-9][a-z0-9._-]*$", package):
        return None
    try:
        raw = _get(f"https://api.anaconda.org/package/bioconda/{package}")
    except Exception:  # noqa: BLE001 — a registry outage is not the tool's
        return None
    if not isinstance(raw, str):
        return None
    try:
        return list(json.loads(raw).get("versions") or [])
    except ValueError:
        return None


def release_assets(slug: str, tag: str, token: str | None, ref: str = "") -> dict | None:
    """The assets attached to the release for `tag`, or None."""
    if not tag and ref:
        try:
            raw_latest = _get(f"{API}/repos/{slug}/releases/latest", token)
            latest = json.loads(raw_latest) if isinstance(raw_latest, str) else {}
            cand_tag = latest.get("tag_name") or ""
            if cand_tag:
                raw_commit = _get(f"{API}/repos/{slug}/commits/{urllib.parse.quote(cand_tag)}", token)
                commit_sha = (json.loads(raw_commit) if isinstance(raw_commit, str) else {}).get("sha", "")
                if commit_sha and (commit_sha == ref or commit_sha.startswith(ref) or ref.startswith(commit_sha)):
                    tag = cand_tag
        except Exception:  # noqa: BLE001
            pass
    if not tag:
        return None
    try:
        raw = _get(f"{API}/repos/{slug}/releases/tags/{tag}", token)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(raw, str):
        return None
    try:
        r = json.loads(raw)
    except ValueError:
        return None
    return {"tag": tag, "assets": [{"name": a["name"], "size": a.get("size", 0),
                                    "url": a["browser_download_url"],
                                    **({"digest": a["digest"]} if a.get("digest") else {})}
                                   for a in r.get("assets") or []]}


def gather(slug: str, ref: str, tag: str = "", token: str | None = None) -> dict:
    """Everything detect() reads about a repository, fetched at `ref`."""
    tree_resp = fetch_tree(slug, ref, token)
    readme, readme_name = fetch_readme(slug, ref)
    paths = [e["path"] for e in tree_resp["tree"]]
    files = {}
    for p in build_content_paths(paths) + catalog_content_paths(tree_resp["tree"]):
        if p in files:
            continue
        text = fetch_file(slug, ref, p)
        if text is not None:
            files[p] = text
    repo_docs, wiki_pages = linked_docs(readme, slug, set(paths))
    docs = []
    for p in repo_docs:
        text = fetch_file(slug, ref, p)
        if text is not None:
            docs.append({"path": p, "origin": "repo", "text": text})
    # The wiki's own navigation: STRetch's README links the wiki's Home, and
    # the install and run pages hang off its sidebar.
    queue = list(wiki_pages)
    if queue and "_Sidebar" not in queue:
        queue.append("_Sidebar")
    seen_pages: set[str] = set()
    while queue and len(seen_pages) < MAX_WIKI:
        page = queue.pop(0)
        if page in seen_pages:
            continue
        seen_pages.add(page)
        text = fetch_wiki_page(slug, page)
        if text is None:
            continue
        docs.append({"path": f"wiki/{page}", "origin": "wiki", "text": text})
        for m in re.finditer(rf"(?:https?://github\.com/{re.escape(slug)}/wiki/|\]\()([A-Za-z0-9][\w%.-]*)\)?", text):
            target = urllib.parse.unquote(m.group(1)).split("#")[0]
            if target and "." not in target and target not in seen_pages and target not in queue:
                queue.append(target)
    bioconda = {}
    for name in bioconda_candidates(slug, files):
        bioconda[name] = bioconda_versions(name)
    rel = release_assets(slug, tag, token, ref=ref)
    if not tag and rel and rel.get("tag"):
        tag = rel["tag"]
    return {"tree_resp": tree_resp, "readme": readme, "readme_name": readme_name,
            "files": files, "docs": docs,
            "published": {"bioconda": bioconda, "release": rel},
            "tag": tag}


def bioconda_candidates(slug: str, files: dict[str, str]) -> list[str]:
    """Package names to ask Bioconda about: the repository's name and the
    name its packaging declares, lower-cased. At most three questions."""
    names = [slug.split("/")[-1].lower()]
    for n in packaging(files)["packages"][:2]:
        if n.lower() not in names:
            names.append(n.lower())
    return [re.sub(r"[^a-z0-9._-]", "-", n) for n in names][:3]


def registry_facts(published: dict, tag: str, build: dict) -> dict:
    """{"bioconda": {package: {"versions": n, "latest": v, "has_tag_version": bool}},
    "documented": which of them the docs name}."""
    want = tag.lstrip("vV") if tag else ""
    out = {}
    for pkg, versions in (published.get("bioconda") or {}).items():
        if versions:
            out[pkg] = {"latest": versions[-1], "versions": len(versions),
                        "has_tag_version": bool(want) and want in versions}
    documented = sorted({f.get("package") for f in build.get("candidates", [])
                         if f.get("method") == "bioconda" and f.get("package")})
    return {"bioconda": out, "documented": documented}


def load_snapshot(d: pathlib.Path) -> dict:
    """A snapshot written by snapshot_repo.py, as gather() returns it. Older
    snapshots (testdata/repos/) have only tree.json and README.md."""
    t, readme, _ = load_offline(d)
    files = {}
    fdir = d / "files"
    if fdir.is_dir():
        for p in sorted(fdir.rglob("*")):
            if p.is_file():
                files[p.relative_to(fdir).as_posix()] = p.read_text(errors="replace")
    docs = []
    for sub, origin in (("docs", "repo"), ("wiki", "wiki")):
        ddir = d / sub
        if ddir.is_dir():
            for p in sorted(ddir.rglob("*")):
                if p.is_file():
                    rel = p.relative_to(ddir).as_posix()
                    docs.append({"path": rel if origin == "repo" else f"wiki/{rel.removesuffix('.md')}",
                                 "origin": origin, "text": p.read_text(errors="replace")})
    # Keep the order the README linked them in, when the snapshot recorded it.
    order = t.get("docs_order") or []
    if order:
        docs.sort(key=lambda x: order.index(x["path"]) if x["path"] in order else len(order))
    pub = json.loads((d / "published.json").read_text()) if (d / "published.json").exists() else {}
    return {"tree_resp": t, "readme": readme,
            "readme_name": t.get("readme_name") or ("README.md" if readme else None),
            "files": files, "docs": docs,
            "published": {"bioconda": pub.get("bioconda") or {}, "release": pub.get("release")},
            "tag": t.get("tag", "")}


# --- analysis ----------------------------------------------------------------

BIOCONDA_RE = re.compile(r"(?:conda|mamba|micromamba)\s+install\b[^\n]*?-c\s+bioconda[^\n]*?\s([a-z0-9][a-z0-9._-]*)\s*$", re.I)
#: The other ways a README says "install me from Bioconda": the channel
#: before the package, `bioconda::pkg`, or the anaconda.org badge and link.
BIOCONDA_OTHER = re.compile(r"(?:conda|mamba|micromamba)\s+install\b[^\n]*?\bbioconda::([a-z0-9][a-z0-9._-]*)"
                            r"|(?:conda|mamba|micromamba)\s+install\s+(?:-y\s+)?([a-z0-9][a-z0-9._-]*)\s+(?:-c\s+\S+\s+)*-c\s+bioconda\b"
                            r"|anaconda\.org/bioconda/([a-z0-9][a-z0-9._-]*)"
                            r"|`([a-z0-9][a-z0-9._-]*)`\s+from\s+\[?bioconda\b", re.I)


def bioconda_package(readme: str) -> str | None:
    """The package a README installs from Bioconda, if it says so. The last
    token of the install line is the package in every README seen so far
    (`conda install -c bioconda -c conda-forge gangstr`)."""
    found = bioconda_package_with_line(readme)
    return found[0] if found else None


def bioconda_package_with_line(readme: str) -> tuple[str, int] | None:
    """(package, README line) — the line is the cite."""
    for line_no, ln in _code_lines_numbered(readme):
        # `--file requirements.txt` installs a list, not a package called
        # requirements.txt (vamos).
        if "--file" in ln:
            continue
        m = BIOCONDA_RE.search(ln.strip())
        if m and m.group(1) not in ("bioconda", "conda-forge"):
            return m.group(1), line_no
    for line_no, ln in enumerate(readme.splitlines(), 1):
        if "--file" in ln:
            continue
        m = BIOCONDA_OTHER.search(ln)
        if m:
            pkg = next(g for g in m.groups() if g)
            if pkg.lower() not in ("bioconda", "conda-forge", "recipes", "badges"):
                return pkg.lower(), line_no
    return None


DOCKER_IMAGE_RE = re.compile(
    r"docker\s+(?:pull|run)\s+(?:--?\S+\s+)*([a-z0-9][a-z0-9._/-]*(?::[\w.-]+)?)\b"
    r"|hub\.docker\.com/r/([a-z0-9][a-z0-9._-]*/[a-z0-9][a-z0-9._-]*)", re.I)


def docker_image(readme: str) -> str | None:
    """A Docker image the README tells users to pull. The author's own
    environment, published: as trustworthy as a Dockerfile in the tree."""
    found = docker_image_with_line(readme)
    return found[0] if found else None


def docker_image_with_line(readme: str) -> tuple[str, int] | None:
    """(image, README line) — the line is the cite."""
    for m in DOCKER_IMAGE_RE.finditer(readme):
        img = m.group(1) or m.group(2)
        if img and "/" in img and not img.startswith(("http", "docker.")):
            return img, readme.count("\n", 0, m.start()) + 1
    return None


#: Environments somebody else already built: a Docker image on a registry, a
#: Bioconda package. Whatever runs from one is whatever its publisher last
#: pushed, which need not be the pinned commit the report names.
PUBLISHED_METHODS = ("docker_image", "bioconda")


#: Build files one directory down, when the root has none of the kind:
#: ExpansionHunterDenovo builds from source/, vamos from src/.
SUBDIR_BUILD = re.compile(r"^(?:source|src|cpp|c\+\+|code)/(CMakeLists\.txt|Makefile|makefile)$", re.I)
CONDA_SPEC_LINE = re.compile(r"^[A-Za-z0-9_.-]+=[^=\s]")    # conda's name=version, not pip's name==version
RELEASE_DOC = re.compile(r"/releases\b|\breleases? page\b|\b(?:pre-?built|compiled|static)\s+binar(?:y|ies)\b"
                         r"|\bbinar(?:y|ies)\b[^\n]{0,60}\b(?:release|download)", re.I)
LINUX_ASSET = re.compile(r"linux|x86[_-]64|amd64|x64", re.I)
NOT_LINUX_ASSET = re.compile(r"mac|darwin|osx|windows|win64|\.exe$|\.dmg$|arm64|aarch64|\bsource\b|-src\b|debug", re.I)


def release_binary(release: dict | None, docs_text: str, repo_name: str) -> dict | None:
    """The Linux x86-64 binary the author attached to the release the ref was
    resolved from, when the documentation tells users to download one.
    ExpansionHunter's docs: "A compiled binary ... can be downloaded"."""
    if not release or not RELEASE_DOC.search(docs_text):
        return None
    assets = [a for a in release.get("assets") or [] if not NOT_LINUX_ASSET.search(a["name"])]
    linux = [a for a in assets if LINUX_ASSET.search(a["name"])]
    # A bare binary named for the tool (STRling's `strling`) counts too.
    bare = [a for a in assets if a["name"].lower() == repo_name.lower()]
    pick = (linux or bare or [None])[0]
    if not pick:
        return None
    return {"method": "release_binary", "file": None, "asset": pick["name"], "url": pick["url"],
            "digest": pick.get("digest"), "tag": release.get("tag")}


def detect_build(paths: list[str], readme: str, files: dict[str, str] | None = None,
                 docs_text: str = "", release: dict | None = None, slug: str = "") -> dict:
    files = files or {}
    found = []
    img = docker_image_with_line(readme)
    if img:
        found.append({"method": "docker_image", "file": None, "image": img[0], "readme_line": img[1]})
    pkg = bioconda_package_with_line(readme)
    if pkg:
        found.append({"method": "bioconda", "file": None, "package": pkg[0], "readme_line": pkg[1]})
    pathset = set(paths)
    repo_name = slug.split("/")[-1] if slug else ""
    for path, method in BUILD_FILES:
        if path in pathset:
            # A Dockerfile that copies `./<repo_name>` expects the build context
            # above the clone (STRsearch's `COPY ./STRsearch /STRsearch`) and
            # cannot be built from the repository root.
            if method == "dockerfile" and repo_name and re.search(
                    rf"^\s*(?:COPY|ADD)\s+(?:\./)?{re.escape(repo_name)}(?:/|\s)",
                    files.get(path, ""), re.M | re.I):
                continue
            found.append({"method": method, "file": path})
    # A setup.py that neither the README nor the docs mention, in a repository
    # whose README tells users to run the scripts as-is or install from Bioconda
    # (tandem-genotypes), is packaging metadata rather than the documented build.
    if (any(f["method"] == "bioconda" for f in found)
            and not any(f["method"] not in ("pip", "bioconda") for f in found)
            and not re.search(r"\bpip3?\b|setup\.py", readme + "\n" + docs_text, re.I)):
        found = [f for f in found if not (f["method"] == "pip" and f.get("file") == "setup.py")]
    # Autotools: a configure script, or the configure.ac that makes one.
    if "configure.ac" in pathset or "configure" in pathset:
        found.append({"method": "autotools", "file": "configure" if "configure" in pathset else "configure.ac"})
    # One directory down, only when the root has nothing of the kind.
    for p in sorted(paths):
        m = SUBDIR_BUILD.match(p)
        if not m:
            continue
        kind = "cmake" if m.group(1).lower() == "cmakelists.txt" else "make"
        if not any(f["method"] == kind for f in found):
            found.append({"method": kind, "file": p, "dir": p.rsplit("/", 1)[0]})
    if "DESCRIPTION" in pathset and re.search(r"^Package:", files.get("DESCRIPTION", "Package:"), re.M):
        found.append({"method": "r", "file": "DESCRIPTION"})
    nimble = next((p for p in paths if p.endswith(".nimble") and "/" not in p), None)
    if nimble:
        found.append({"method": "nim", "file": nimble})
    for script in ("install.sh", "INSTALL.sh", "setup.sh"):
        if script in pathset:
            found.append({"method": "script", "file": script})
    # A conda environment file under another name or one directory down
    # (setup/STRspy_2.0.yml) still says how the tool is installed.
    if not any(f["method"] == "conda" for f in found):
        for path in paths:
            if path.count("/") <= 1 and CONDA_ENV_FILE.search(path) and not VENDOR_DIRS.search(path) \
                    and not re.search(r"(?:^|[/_.-])(?:dev|devel|test|tests|docs?|ci|build|rtd)(?:[_.-]|$)",
                                      path.rsplit("/", 1)[-1], re.I):
                found.append({"method": "conda", "file": path})
                break
    # requirements.txt written for conda (`htslib=1.17`) and installed with
    # `conda install --file requirements.txt`, as vamos documents: a conda
    # environment, not pip.
    req = files.get("requirements.txt", "")
    req_lines = [ln.strip() for ln in req.splitlines() if ln.strip() and not ln.startswith("#")]
    if req_lines and (sum(1 for ln in req_lines if CONDA_SPEC_LINE.match(ln)) > len(req_lines) / 2
                      or re.search(r"conda\s+install[^\n]*--file\s+requirements\.txt", readme + docs_text)):
        found = [f for f in found if not (f["method"] == "pip" and f["file"] == "requirements.txt")]
        if not any(f["method"] == "conda" for f in found):
            # First among the source builds: it is the environment the make
            # (or pip) step below it builds in, as vamos documents them.
            found.insert(0, {"method": "conda", "file": "requirements.txt", "spec_list": True})
    # A script the documentation says to run to install (STRetch's wiki:
    # `./install.sh`) is the documented install, ahead of an environment file.
    for f in list(found):
        if f["method"] == "script" and re.search(rf"(?:^|\s|\./|bash\s+|sh\s+){re.escape(f['file'])}\b",
                                                  "\n".join(_code_lines(readme + "\n" + docs_text))):
            found.remove(f)
            found.insert(0, {**f, "documented": True})
    rb = release_binary(release, readme + "\n" + docs_text, slug.split("/")[-1])
    if rb:
        found.append(rb)
    # The repository's own Dockerfile wins outright: the author's own statement
    # of the environment, at the pinned ref. Then the binary the author built
    # for this very release, when the documentation says to download it: it
    # IS the pinned commit, compiled by its author. Then anything that BUILDS
    # the pinned commit (conda, pip, cmake, make, ...), in tier order: what the
    # report names is what ran. A published image or Bioconda package comes
    # after: it is the author's environment too, but holds whatever version was
    # last pushed to it. A published one is kept under `also_published` as EVIDENCE
    # of what the README points at (cited in the report); the engine never
    # builds it in the commit's place.
    # Source builds keep the order they were found in (BUILD_FILES first:
    # an environment.yml at the root before pyproject before CMake before
    # make), so a stray environment file one level down does not outrank the
    # packaging the README documents.
    rank = {"dockerfile": 0, "release_binary": 1, "docker_image": 3, "bioconda": 4}
    found.sort(key=lambda f: rank.get(f["method"], 2))
    chosen = found[0] if found else None
    install_lines = [ln.strip() for ln in _code_lines(readme) if INSTALL_RE.search(ln)]
    method = chosen["method"] if chosen else ("readme" if install_lines else "unknown")
    # The repository's own Dockerfile gets one too: STRsearch ships a Dockerfile
    # AND tells readers to `docker pull` its image. When the Dockerfile does not
    # build, the image the README documents is still the author's word.
    also_published = None
    if chosen and method not in PUBLISHED_METHODS:
        also_published = next((f for f in found if f["method"] in PUBLISHED_METHODS), None)
    # What a source build needs from the environment that no file says: a
    # Makefile that clones its dependencies over SSH (LongTR's spoa) needs a
    # GitHub key nobody has in a fresh environment.
    ssh = sorted(p for p, t in files.items() if re.search(r"git@github\.com:", t))
    # conda plus a build of the tool itself: an environment of dependencies is
    # not the tool (STRling's, STRetch's), and vamos documents `make` in src/.
    then = []
    if chosen and method == "conda":
        m = re.search(r"cd\s+[\w*./-]*?/?(src|source)/?\s*&&\s*make\b", readme + docs_text)
        sub = next((f for f in found if f["method"] == "make" and f.get("dir")), None)
        if m or sub:
            then.append(f"make -C {(sub or {}).get('dir') or m.group(1)}")
        elif any(f["method"] == "pip" for f in found) and re.search(
                r"pip3?\s+install\s+(?:-e\s+)?\.(?:\s|$)|setup\.py\s+install", readme + docs_text):
            # Only when the docs install the package into the environment:
            # straglr's README creates the environment and runs straglr.py
            # from the clone, and a `pip install .` STRhub added failed there.
            then.append("python -m pip install --no-cache-dir .")
        elif any(f["method"] == "make" for f in found):
            then.append("make")
    return {
        "method": method,
        "file": chosen["file"] if chosen else None,
        "dir": chosen.get("dir") if chosen else None,
        "package": chosen.get("package") if chosen else None,
        "image": chosen.get("image") if chosen else None,
        "asset": chosen.get("asset") if chosen else None,
        "url": chosen.get("url") if chosen else None,
        "digest": chosen.get("digest") if chosen else None,
        "tag": chosen.get("tag") if chosen else None,
        "spec_list": bool(chosen.get("spec_list")) if chosen else False,
        "then": then,
        "ssh_urls_in": ssh,
        "readme_line": chosen.get("readme_line") if chosen else None,
        "also_published": also_published,
        "candidates": found,
        "readme_install_lines": install_lines[:12],
    }


def detect_example_data(tree: list[dict]) -> list[dict]:
    out = []
    for e in tree:
        if e["type"] != "blob" or VENDOR_DIRS.search(e["path"]):
            continue
        p = e["path"]
        low = p.lower()
        for kind, exts in DATA_EXT.items():
            if low.endswith(exts):
                out.append({"path": p, "kind": kind, "size": e.get("size", 0),
                            "in_example_dir": bool(DATA_DIRS.search(p)),
                            # A file under an output/results directory is what the
                            # tool PRODUCES on its example, not what it takes.
                            "looks_like_output": bool(OUTPUT_DIRS.search(p))})
                break
    # Inputs in example-ish directories first, then the rest by size.
    out.sort(key=lambda x: (x["looks_like_output"], not x["in_example_dir"], x["size"]))
    return out[:40]


def _code_lines(readme: str) -> list[str]:
    """Lines inside fenced or indented code blocks of a Markdown/RST README."""
    return [text for _, text in _code_lines_numbered(readme)]


def _code_lines_numbered(readme: str) -> list[tuple[int, str]]:
    """(README line, text) for each command-shaped line in a code block.

    The line is where the command STARTS in the README (1-based), kept through
    the joining below so a report can cite it — a reader who is told "the
    README's own command" must be able to open the README at that command.

    Markdown fences and indented blocks, and reStructuredText literal blocks
    (a paragraph ending in `::`, or `.. code-block::`), which TRTools' README
    and every Sphinx site use and which the Markdown rules missed.
    """
    lines: list[tuple[int, str]] = []
    fenced = False
    rst_block = False       # inside an RST literal block
    rst_open = False        # the previous paragraph opened one
    html_comment = False
    for no, ln in enumerate(readme.splitlines(), 1):
        s = ln.rstrip()
        stripped = s.strip()
        if not fenced:
            if "<!--" in stripped:
                if "-->" not in stripped.split("<!--", 1)[1]:
                    html_comment = True
                continue
            if html_comment:
                if "-->" in stripped:
                    html_comment = False
                continue
        # A fence is a line of backticks (and an info string), not a line
        # that opens AND closes inline code with them: lusSTR's README starts
        # lines with ```lusstr``` in prose, and each one flipped every block
        # after it inside out.
        if re.match(r"^(?:`{3,}|~{3,})[^`]*$", stripped):
            fenced = not fenced
            continue
        if fenced:
            lines.append((no, s))
            continue
        # A standalone line wrapped in backticks (`STRetch/tools/bin/bpipe run ...`)
        # is a single-line code block when it contains arguments.
        m_bt = re.match(r"^`{1,3}([^`\s][^`]*\s[^`]*)`{1,3}$", stripped)
        if m_bt:
            lines.append((no, m_bt.group(1).strip()))
            continue
        if rst_block:
            if not stripped:
                continue
            if s[:1] in (" ", "\t"):
                lines.append((no, stripped))
                continue
            rst_block = False
        if rst_open and not stripped:
            rst_block, rst_open = True, False
            continue
        if re.match(r"^\.\.\s+(?:code-block|code|sourcecode|prompt)::", stripped) \
                or (stripped.endswith("::") and not stripped.startswith("..")):
            rst_open = True
            continue
        rst_open = False
        if s.startswith(("    ", "\t")) and stripped:
            lines.append((no, stripped))
    # Shell prompts, then continuations joined into one command: a trailing
    # backslash, or a following line that starts with a flag. READMEs lay a
    # long invocation out one option per line without any backslash (HipSTR,
    # GangSTR), and reading only the first line loses --regions and --out.
    cleaned: list[tuple[int, str]] = []
    for no, ln in lines:
        ln = re.sub(r"^\s*[$>%]\s+", "", ln)
        # `--flag value \  # what it does`: the comment hides the backslash
        # that joins the next line (strkit's `strkit call` example was lost
        # this way). Only an unquoted # after whitespace is a comment.
        m = re.search(r"\s#(?![!/{])", ln)
        if m and ln[:m.start()].count("'") % 2 == 0 and ln[:m.start()].count('"') % 2 == 0:
            ln = ln[:m.start()].rstrip()
        stripped = ln.strip()
        if cleaned and cleaned[-1][1].endswith("\\"):
            cleaned[-1] = (cleaned[-1][0], cleaned[-1][1][:-1].rstrip() + " " + stripped)
        elif cleaned and stripped.startswith("-") and not stripped.startswith("---") \
                and cleaned[-1][1].strip() and not cleaned[-1][1].strip().startswith(("#", "-")) \
                and not cleaned[-1][1].rstrip().endswith(":"):
            # A line ending in a colon ("where:", "Options:") heads an option
            # listing, not a command; joining the flags onto it made STRspy's
            # help text the best "command" in its README.
            cleaned[-1] = (cleaned[-1][0], cleaned[-1][1].rstrip() + " " + stripped)
        else:
            cleaned.append((no, ln))
    return cleaned


def tool_names(slug: str, tree: list[dict]) -> list[str]:
    """Plausible names of the executable: repo name, plus scripts and binaries in
    the tree that are not obviously helpers."""
    names = set()
    repo = slug.split("/")[-1]
    names.add(repo)
    names.add(repo.lower())
    for e in tree:
        if e["type"] != "blob" or VENDOR_DIRS.search(e["path"]):
            continue
        p = pathlib.PurePosixPath(e["path"])
        if len(p.parts) > 3:
            continue
        stem, suf = p.stem, p.suffix.lower()
        if suf in (".py", ".sh", ".pl", ".R", ".jl") and not stem.startswith(("test", "setup", "__")):
            names.add(p.name)
            names.add(stem)
        if p.parts[0] in ("bin", "scripts") and suf in ("", ".py", ".sh"):
            names.add(p.name)
        # A committed binary at the root (str8rzr): no extension, not a doc.
        if len(p.parts) == 1 and suf == "" and e.get("size", 0) > 20_000:
            names.add(p.name)
    return sorted(n for n in names if len(n) >= 3 and n not in SHELL_NOISE)


#: What may precede the tool's name on a command line and still be "running it".
RUNNERS = {"python", "python3", "python2", "bash", "sh", "perl", "Rscript", "julia", "java", "-jar"}


PROGRAM_RE = re.compile(r"^[A-Za-z0-9_][\w.+-]*$")


def _first_program(line: str) -> str | None:
    """Basename of the program a shell line runs, skipping VAR=x prefixes and
    interpreters (`python3 tool.py` runs tool.py)."""
    toks = line.strip().split()
    while toks and re.match(r"^\w+=", toks[0]):
        toks.pop(0)
    while toks and toks[0].split("/")[-1] in RUNNERS:
        toks.pop(0)
    if not toks:
        return None
    return toks[0].split("/")[-1]


#: Words that follow a program's name in a sentence, not on a command line:
#: "lusSTR is a tool that ..." was taken for an invocation of lusSTR.
PROSE_NEXT = {"is", "are", "was", "were", "can", "could", "will", "would", "should", "must",
              "may", "uses", "use", "allows", "provides", "the", "a", "an", "to", "of", "and",
              "has", "have", "does", "requires", "needs", "takes", "supports", "for", "in",
              "on", "with", "also", "then", "now", "generates", "produces", "outputs",
              "reads", "writes", "accepts", "expects"}
STOPWORDS = {"a", "an", "the", "with", "as", "for", "of", "to", "from", "in", "and", "or",
             "is", "are", "this", "that", "it", "be", "by", "on", "your", "you"}
#: Subcommands that are not the analysis: asking for help, installing,
#: drawing, converting between formats, merging finished results.
HELPER_VERBS = {"help", "gui", "install", "update", "download", "setup", "version",
                "plot", "view", "visualize", "visualise", "viz", "deepdive", "browse",
                "convert", "merge", "join", "compare", "mi", "stats", "summary", "report",
                "format", "sort", "annotate", "filter", "concat"}
#: Subcommands that are the analysis itself.
MAIN_VERBS = {"call", "genotype", "genotyping", "run", "analyze", "analyse", "predict",
              "detect", "profile", "count", "type", "search", "scan", "quantify"}
#: A subcommand whose name says which reads it takes (`from_bam`, `fastq-mode`,
#: `BAMinput`) is the analysis on those reads, in whatever words it is named.
_READ_FORMAT_PART = re.compile(r"(?P<bam>bam|cram)s?(?:input|in|mode)?|(?P<fastq>f(?:ast)?q)s?(?:input|in|mode)?",
                               re.I)


def subcommand_read_kind(sub: str | None) -> str | None:
    """`bam` or `fastq` when a subcommand's name says which reads it takes
    (`from_bam`, `BAMinput`, `fq-mode`), else None."""
    kinds = {m.lastgroup for p in fidelity._name_parts(sub or "") if (m := _READ_FORMAT_PART.fullmatch(p))}
    return kinds.pop() if len(kinds) == 1 else None


def _subcommand_reads(sub: str | None) -> bool:
    return subcommand_read_kind(sub) is not None
HELP_ONLY = re.compile(r"^\S+(?:\s+\S+)?\s+(?:-h|--help|-help|help|--version|-v|-V|version)(?:\s+\S+)?\s*$", re.I)
#: An argparse usage line: `tool [-h] {BAMinput,FASTQinput,Scan} ...`. It says
#: which subcommands exist, not how to run one.
SYNOPSIS_CHOICES = re.compile(r"\{[\w-]+(?:,[\w-]+)+\}|\s\.\.\.\s*$|\[-h\]")
#: A script that installs rather than runs: STRetch's wiki opens with `./install.sh`.
INSTALLER = re.compile(r"^(?:install|setup|configure|build|bootstrap|get[-_]deps)(?:\.(?:sh|py|pl))?$", re.I)
#: A program whose NAME says it is a helper (`tandem-genotypes-merge`).
HELPER_NAME = re.compile(r"[-_](?:merge|join|plot|convert|compare|view|viz|stats|summary|install|setup|test)(?:\.\w+)?$", re.I)
IN_FLAG = re.compile(
    r"--?(?:[\w-]*[-_])?(?:bams?|crams?|f(?:ast)?qs?\d?|inputs?|in|reads?\d?)"
    r"(?:[-_](?:files?|paths?|dirs?|bams?|f(?:ast)?q|\d+))?(?![\w-])"
    r"|--?(?:i|b)(?![\w-])"
    r"|\.(?:bam|cram|f(?:ast)?q)(?:\.gz)?\b"
    r"|(?<![\w-])[<\[]?\w*(?:fastq|fq|bam|cram|reads?|inputs?|samples?)\w*[>\]]?(?![\w-])",
    re.I,
)


# --- Option roles a repository's documentation states ------------------------
# A definition line names an option and says what it is: a Markdown bullet
# (`* **str-vcf** : The output path for the STR genotypes`), a table row
# (`| --working_path | str | null | The working path |`), a help listing
# (`  --out-dir DIR    Directory for output files`) or a synopsis metavar
# (`--output-prefix <Prefix for the output files>`) or a prose sentence that
# opens with the option (`` `-r` specifies the reference genome file``). The role is read from the
# description's first role word, in whatever wording: an input, an output, the
# reference genome or the regions. It is used where the option's name does not
# show it (fidelity.flag_role).
_OPT_DEF_MARKED = re.compile(
    r"^\s*(?:[*+-]\s+|\d+[.)]\s+)?(?:\*\*|__|`)(?P<name>-{0,2}[A-Za-z][\w-]*)"
    r"(?:[ =](?:<[^<>`*]+>|\[[^\[\]`*]+\]|[A-Z#][A-Z0-9_#]*))?(?:\*\*|__|`)"
    r"(?:\s*(?:,|/|\bor\b)\s*(?:\*\*|__|`)[^`*]+(?:\*\*|__|`))*"   # aliases: `--snv [path]`
    r"\s*(?::|\s[-–—]\s)\s*(?P<desc>\S.*)$")
_OPT_DEF_HELP = re.compile(
    r"^\s*(?:[*+-]\s+)?(?:-[A-Za-z],\s*)?(?P<name>--?[A-Za-z][\w-]*)"
    r"(?:[ =](?:<[^<>]+>|\[[^\[\]]+\]|[A-Z][A-Z0-9_]*))?"
    r"(?:\s{2,}|\s*:\s+|\s+[-–—]\s+)(?P<desc>[^\s|].*)$")
#: A sentence that opens with the option in code or bold and goes straight on
#: to say what it is (`` `-r` specifies the reference genome file``,
#: `**--catalog** names the loci to genotype`), with no colon or dash between.
_OPT_DEF_PROSE = re.compile(
    r"^\s*(?:[*+-]\s+|\d+[.)]\s+)?(?:\*\*|__|`)(?P<name>--?[A-Za-z][\w-]*)"
    r"(?:[ =](?:<[^<>`*]+>|[A-Z#][A-Z0-9_#]*))?(?:\*\*|__|`)"
    r"(?:\s*(?:,|/|\bor\b)\s*(?:\*\*|__|`)[^`*]+(?:\*\*|__|`))*"
    r"\s+(?P<desc>[A-Za-z].*)$")
_OPT_DEF_ROW = re.compile(
    r"^\s*\|\s*(?:\*\*|`)?(?P<name>-{0,2}[A-Za-z][\w-]*)(?:\*\*|`)?[^|]*\|(?P<cells>.*?)\|?\s*$")
_OPT_DEF_METAVAR = re.compile(r"(?<![\w-])(?P<name>--?[A-Za-z][\w-]*)[ =]<(?P<desc>[^<>]*\s[^<>]*)>")
_DESC_LEAD = re.compile(r"^(?:\((?:must|required|optional|mandatory)\)|(?:required|optional|mandatory)\b[.:]?)\s*", re.I)
#: The first of these in an option's description says its role; `input`
#: settles that it is none of the three.
_ROLE_CUES = re.compile(
    r"\b(?P<input>inputs?)\b"
    r"|\b(?P<output>outputs?|write|writes|written|writing|save|saves|saved|destination)\b"
    r"|\b(?P<reference>reference|fasta|genome)\b"
    r"|\b(?P<regions>regions?|loci|locus|catalog(?:ue)?|intervals?)\b", re.I)
#: The option names a file: its description speaks of one.
_FILE_NOUN = re.compile(r"\b(?:files?|paths?|director(?:y|ies)|dir|folder|location|"
                        r"vcf|bed|json|fasta|tsv|csv|bam|cram)\b", re.I)
#: The option is a setting about something, not the file itself.
_SETTING_NOUN = re.compile(r"\b(?:number|level|amount|count|size|length|minimum|maximum|threshold|"
                           r"fraction|percentage|whether|enable|disable)\b", re.I)
#: How many words into a description its role is looked for.
_ROLE_CUE_WORDS = 6


def _description_lead(desc: str) -> str:
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", desc or "")   # Markdown link text
    text = re.sub(r"[*_`]", "", text).strip()
    text = _DESC_LEAD.sub("", text)
    return " ".join(text.split()[:_ROLE_CUE_WORDS])


def _description_role(desc: str) -> str | None:
    """The role an option's description states for the FILE the option
    names: its lead speaks of a file or path and of no setting. A switch
    ("Write why calls were filtered"), a count ("The number of repeat
    regions") or prose ("Region around prefix and suffix to plot") has none."""
    lead = _description_lead(desc)
    if not _FILE_NOUN.search(lead) or _SETTING_NOUN.search(lead):
        return None
    m = _ROLE_CUES.search(lead)
    if not m or m.lastgroup == "input":
        return None
    return m.lastgroup


def _option_definitions(text: str):
    """(line_no, name, role, line) for each option-definition line of `text`
    whose description states a role; `name` as written (`str-vcf`, `--out`)."""
    for n, line in enumerate((text or "").splitlines(), 1):
        found: list[tuple[str, str]] = []
        m = _OPT_DEF_MARKED.match(line) or _OPT_DEF_HELP.match(line) or _OPT_DEF_PROSE.match(line)
        if m:
            found.append((m.group("name"), m.group("desc")))
        elif (row := _OPT_DEF_ROW.match(line)):
            cells = [c.strip() for c in row.group("cells").split("|") if c.strip()]
            if cells and not re.fullmatch(r"[-:\s]+", cells[-1]):
                found.append((row.group("name"), cells[-1]))
        for mv in _OPT_DEF_METAVAR.finditer(line):
            found.append((mv.group("name"), mv.group("desc")))
        for name, desc in found:
            role = _description_role(desc)
            if role:
                yield n, name, role, line


def _option_flag(name: str, all_text: str) -> str | None:
    """The option a definition names: as written when it starts with a dash,
    else the dashed form the documentation uses somewhere (`str-vcf` ->
    `--str-vcf`). A bare word the documentation never passes as an option is
    not one."""
    if name.startswith("-"):
        return name
    for dashed in (f"--{name}", f"-{name}"):
        if re.search(rf"(?<![\w-]){re.escape(dashed)}(?![\w-])", all_text):
            return dashed
    return None


def detect_option_roles(sources: list[dict]) -> list[dict]:
    """The options whose role (`output`, `reference`, `regions`) the
    repository's own documentation states, each with the line it is stated on:
    [{"flag", "role", "evidence_source", "text"}]. An option documented with
    two different roles has none, and a setting (`--min-reads`) has none
    whatever its description says."""
    readable = [src for src in sources or [] if src.get("origin") != "wiki"]
    all_text = "\n".join(src.get("text") or "" for src in readable)
    entries: dict[str, dict] = {}
    conflicting: set[str] = set()
    for src in readable:
        for n, name, role, line in _option_definitions(src.get("text") or ""):
            flag = _option_flag(name, all_text)
            # A setting (`--min-reads`) names no file, and a name that says
            # reads (`--fastq`, `--bams`) is a read input whatever its
            # description calls the sequences.
            if (not flag or set(fidelity.flag_words(flag)) & fidelity._NOT_THE_FILE
                    or fidelity._input_flag_kind(flag) is not None):
                continue
            key = flag.lower()
            if key in entries and entries[key]["role"] != role:
                conflicting.add(key)
            entries.setdefault(key, {"flag": flag, "role": role,
                                     "evidence_source": f"{src['file']}:L{n}", "text": line.strip()})
    return [e for k, e in entries.items() if k not in conflicting]


def option_role_map(texts: list[str]) -> dict[str, str]:
    """`{option: role}` the documentation states, from its texts alone (no
    citation): what detection reads commands against."""
    entries = detect_option_roles([{"file": f"doc{i}", "origin": "doc", "text": t}
                                   for i, t in enumerate(texts) if t])
    return {e["flag"].lower(): e["role"] for e in entries}


def _writes(opt: str | None, option_roles: dict[str, str] | None = None) -> bool:
    """Whether `opt` (an option, or a shell redirection) names what a command
    WRITES."""
    if not opt:
        return False
    if opt in (">", ">>", "2>", "&>"):
        return True
    return fidelity.flag_role(opt, option_roles) == "output"


def _has_output(text: str, option_roles: dict[str, str] | None = None) -> bool:
    return any(_writes(t.split("=", 1)[0], option_roles) for t in text.split())


def _written_values(cmd: str, option_roles: dict[str, str] | None = None) -> list[tuple[str, str]]:
    """(option, value) for every value `cmd` WRITES: after an output option or
    a redirection, `--out=x` split."""
    toks = cmd.split()
    out: list[tuple[str, str]] = []
    for i, t in enumerate(toks):
        opt, _, val = t.partition("=")
        if val and _writes(opt, option_roles):
            out.append((opt, val))
        elif _writes(t, option_roles) and i + 1 < len(toks) and not toks[i + 1].startswith("-"):
            out.append((t, toks[i + 1]))
        elif t.startswith(">") and t.lstrip(">"):
            out.append((">", t.lstrip(">")))
    return out


def command_sources(readme: str, readme_name: str | None, docs: list[dict] | None) -> list[dict]:
    """Where commands are read from, in the order a stranger reads them: the
    README, then the in-repository documents it links, then the wiki."""
    out = [{"file": readme_name or "README.md", "origin": "readme", "text": readme}]
    for d in docs or []:
        out.append({"file": d["path"], "origin": d["origin"], "text": d["text"]})
    return out


def _subcommand(text: str, prog: str) -> str | None:
    after = text.split(prog, 1)[-1].split()
    return after[0] if after and re.match(r"^[a-z][a-z0-9_-]*$", after[0]) else None


#: Shell words that open or close a construct rather than run a program.
_SHELL_KEYWORDS = {"if", "then", "else", "elif", "fi", "for", "while", "until", "do", "done", "case", "esac",
                   "function", "in", "select", "time", "!", "{", "}", "[", "[[", "]]", "return", "exit",
                   "export", "local", "declare", "readonly", "set", "unset", "shift", "sudo", "exec", "eval",
                   "echo", "printf", "cd", "pushd", "popd", "source", ".", "true", "false", "test"}


def script_commands(text: str) -> dict:
    """What a shell script runs, read from its text: the programs its
    commands start with (`wget`, `make`, `java`), and what the files it
    handles need (`bzip2` for a `.tar.bz2` or `tar -j`, `xz` for `.tar.xz` or
    `tar -J`, `jar` for a Java archive it fetches or links). Facts about the
    script, not about any tool: assisted_remediation maps them to packages."""
    programs: set[str] = set()
    needs: set[str] = set()
    for raw in (text or "").splitlines():
        line = re.sub(r"(?:^|\s)#.*$", "", raw).strip()
        if not line:
            continue
        for seg in re.split(r"\s*(?:&&|\|\||;|\||\$\(|`|\))\s*", line):
            words = seg.split()
            while words and (re.fullmatch(r"[A-Za-z_]\w*=\S*", words[0]) or words[0] in _SHELL_KEYWORDS):
                words = words[1:]
            if not words:
                continue
            prog = words[0].rsplit("/", 1)[-1]
            if re.fullmatch(r"[A-Za-z][\w.+-]*", prog) and not prog.endswith(("()", ".sh")):
                programs.add(prog)
            if prog == "tar":
                flags = " ".join(w for w in words[1:] if w.startswith("-") or re.fullmatch(r"[a-zA-Z]+", w))
                if re.search(r"(?:^|\s)-?[a-zA-Z]*j|--bzip2", flags):
                    needs.add("bzip2")
                if re.search(r"(?:^|\s)-?[a-zA-Z]*J|--xz", flags):
                    needs.add("xz")
        if re.search(r"\.(?:tar\.bz2|tbz2?)\b", line, re.I):
            needs.add("bzip2")
        if re.search(r"\.(?:tar\.xz|txz)\b", line, re.I):
            needs.add("xz")
        if re.search(r"\.jar\b", line, re.I):
            needs.add("jar")
    return {"programs": sorted(programs), "needs": sorted(needs)}


#: Repository scripts that install or build, whose contents travel with the
#: proposal as what they run (`script_commands`).
_INSTALL_SCRIPT = re.compile(r"(?:^|/)(?:install|setup|build|bootstrap)[\w.-]*\.sh$", re.I)


def _standard_file_flag(flag: str, option_roles: dict[str, str] | None = None) -> bool:
    """An option of the standard families, read from its name or the role its
    documentation states: the reads, an output, the reference genome or the
    regions (fidelity.flag_role)."""
    return _is_read_input_flag(flag) or fidelity.flag_role(flag, option_roles) in ("output", "reference", "regions")


def _needs_external_aux_file(cmd: str, tree_paths: set[str] | None = None,
                             option_roles: dict[str, str] | None = None) -> bool:
    """True when `cmd` passes an unshipped auxiliary data file (.vcf/.bcf/.bed/.tsv/.json)
    to an option outside the standard read/output/reference/regions flag families."""
    tree_set = tree_paths or set()
    toks = cmd.split()
    i = 0
    while i < len(toks):
        tok = toks[i]
        flag, val = None, None
        if tok.startswith("-") and "=" in tok:
            flag, val = tok.split("=", 1)
        elif tok.startswith("-") and i + 1 < len(toks) and not toks[i + 1].startswith("-"):
            flag, val = tok, toks[i + 1]
            i += 1
        if flag and val and not _standard_file_flag(flag, option_roles):
            clean = val.strip("'\"").lstrip("./")
            if clean not in tree_set and re.search(r"\.(?:vcf|bcf|bed|tsv|json)(?:\.gz)?$", clean, re.I):
                return True
        i += 1
    return False


def detect_commands(readme: str, names: list[str], docs: list[dict] | None = None,
                    readme_name: str | None = None, executables: list[str] | None = None,
                    tree_paths: set[str] | None = None) -> list[dict]:
    """Command lines that invoke the tool, best first, each with the file and
    line it was read on."""
    cands = []
    tree_set = set(tree_paths or ())
    workflow = documented_workflow([src["text"] for src in command_sources(readme, readme_name, docs)])
    lower_names = {n.lower() for n in names}
    lower_exes = {e.lower() for e in executables or []}
    for rank, src in enumerate(command_sources(readme, readme_name, docs)):
        rst = src["file"].lower().endswith(".rst")
        prev_code_line = -99
        cwd_stack: list[str] = []
        for line_no, ln in _code_lines_numbered(src["text"]):
            if line_no - prev_code_line > 3:
                cwd_stack.clear()
            prev_code_line = line_no
            text = ln.strip()
            if not text or text.startswith("#"):
                continue
            m_cd = re.match(r"^cd\s+([^\s;|&]+)\s*$", text)
            if m_cd:
                cd_arg = m_cd.group(1).strip("'\"")
                if cd_arg == "..":
                    if cwd_stack:
                        cwd_stack.pop()
                elif cd_arg not in (".", "-") and not cd_arg.startswith(("/", "$", "~", "<")):
                    for part in cd_arg.strip("/").split("/"):
                        if part == "..":
                            if cwd_stack:
                                cwd_stack.pop()
                        elif part and part != ".":
                            cwd_stack.append(part)
                continue
            # "Usage: tool [-h] ..." blocks quote the synopsis, which is still the
            # best statement of how the tool is invoked when nothing else is shown.
            text = re.sub(r"^usage:\s*", "", text, flags=re.I)
            if INSTALL_RE.search(text) and not IN_FLAG.search(text):
                continue
            # In a pipeline (`zcat x.fq.gz | str8rzr -c cfg > out`) the tool is the
            # segment named in the tree, or failing that the last one; zcat is not it.
            segments = [seg for seg in re.split(r"\s\|\s", text) if seg.strip()]
            progs = [_first_program(seg) for seg in segments]

            def _named(pr):
                if pr is None:
                    return False
                low = pr.lower()
                stem_no_ver = re.sub(r"[-_]v?\d+(?:\.(?:\d+|x))*\Z", "", low, flags=re.I)
                if (low in lower_names or low in lower_exes
                        or low.removesuffix(".py").removesuffix(".sh") in lower_names
                        or (stem_no_ver != low and (stem_no_ver in lower_names or stem_no_ver in lower_exes))):
                    return True
                return any(w.split("/")[-1] == pr and "/" in w and w.split("/")[0].lower() in lower_names
                           for w in text.split())
            prog = next((pr for pr in progs if _named(pr)), None)
            if prog is None:
                prog = next((pr for pr in reversed(progs) if pr and pr not in SHELL_NOISE), None)
            # A program is a word: "where:" heads a help listing and "-s" is an
            # option, and neither runs anything.
            if prog is None or not PROGRAM_RE.match(prog):
                continue
            words = text.split()
            idx = next((i for i, w in enumerate(words) if w.split("/")[-1] == prog), 0)
            nxt = words[idx + 1].lower().strip(",.:;") if idx + 1 < len(words) else ""
            if nxt in PROSE_NEXT and not re.search(r"(?:^|\s)--?\w", text):
                continue
            # A sentence in a list, not a command: "repeatHMM.py BAMinput: with
            # a BAM file as input". Commands do not carry three little words
            # and no option.
            small = sum(1 for w in words if w.lower() in STOPWORDS)
            if small >= 3 and not re.search(r"(?:^|\s)--?\w", text):
                continue
            named = _named(prog)
            has_in, has_out = bool(IN_FLAG.search(text)), _has_output(text, workflow["option_roles"])
            # Either the program is one of the repository's own, or the line plainly
            # takes an input and writes an output (a binary the tree did not name).
            if not named and not (has_in and has_out):
                continue
            sub = _subcommand(" ".join(words[idx:]), prog)
            is_cohort_cmd = _is_cohort_command(text, workflow)
            cwd_rel = "/".join(cwd_stack)
            in_tracked_dir = bool(cwd_rel) and any(p.startswith(cwd_rel + "/") for p in tree_set)
            scratch_cwd = bool(cwd_stack) and not in_tracked_dir and words[idx].startswith("../")
            cands.append({
                "cmd": text,
                # Where it was read: the cite for "the documented command", and
                # what a reader opens to check the rewrite against.
                "file": src["file"],
                "origin": src["origin"],
                "line": line_no,
                "invokes": prog,
                "subcommand": sub,
                "named_in_tree": named,
                "entry_point": prog.lower() in lower_exes,
                "has_input_flag": has_in,
                "has_output_flag": has_out,
                "scratch_cwd": scratch_cwd,
                "help_only": (bool(HELP_ONLY.match(" ".join(words[idx:]))) or (sub in HELPER_VERBS)
                              or bool(SYNOPSIS_CHOICES.search(text)) or bool(HELPER_NAME.search(prog))
                              or bool(INSTALLER.match(prog))),
                "cohort_cmd": is_cohort_cmd,
                # One read slot (the two mates of a pair count once), not a
                # list of several samples' reads.
                "single_sample_reads": (not is_cohort_cmd) and kind_from_command(text, tree_set) in ("bam", "fastq")
                                       and read_sample_count(text, workflow["option_roles"], tree_set) == 1,
                # Several samples' reads in one invocation (`--bams a,b,c`):
                # the same step for one sample, when documented, comes first.
                "multi_sample_reads": read_sample_count(text, workflow["option_roles"], tree_set) >= 2,
                "main_verb": sub in MAIN_VERBS or _subcommand_reads(sub),
                # A usage synopsis (`tool <in> [--opt1 X] [--opt2 Y] ...`) is not
                # a worked example command: when the documentation also shows a
                # concrete invocation without optional-argument brackets, that
                # worked example comes first.
                "synopsis": bool(re.search(r"\[\s*--?\w", text)),
                # `zcat x.fq.gz | tool ...` documents a compressed-input variant;
                # the plain invocation is the one to rewrite for STRhub's data.
                "piped": len(segments) > 1,
                # An example command that requires an external file not in the
                # repository or STRhub's mounts (e.g. a dbSNP VCF or a genome-scan
                # exclusion list) is ranked below an equally valid example that
                # runs on reads, reference and loci alone.
                "needs_external_aux": _needs_external_aux_file(text, tree_set, workflow["option_roles"]),
                "source_rank": rank,
                "rst": rst,
            })
    # A post-processing toolkit: every documented command operates on variant
    # calls (.vcf/.bcf) and none on sequencing reads. However many entry points
    # it packages, it has no read-genotyping command to propose.
    non_help = [c for c in cands if not c["help_only"]]
    if non_help and all(kind_from_command(c["cmd"], tree_set) == "vcf" for c in non_help):
        return []
    # Best first: the tool's own program; not a help, drawing or conversion
    # command; the analysis verb when the tool has subcommands; a concrete
    # command before a bracketed usage synopsis; an invocation that names an
    # input and an output; direct rather than behind a pipe; self-contained
    # before needing external auxiliary files; and the README before the
    # documents it links. Ties keep document order.
    # Input and output used to come first, and straglr got a bedtools pipeline
    # and tandem-genotypes its merge helper.
    # A multi-sample invocation yields only to a documented single-sample one;
    # with none, it is still the tool's read step.
    single_documented = any(c["single_sample_reads"] for c in cands)
    cands.sort(key=lambda c: (not (c["named_in_tree"] or c["entry_point"]), c["help_only"],
                              c["cohort_cmd"], c["multi_sample_reads"] and single_documented,
                              not c["main_verb"] and not c["single_sample_reads"],
                              not c["main_verb"],
                              # STRhub verifies STR genotyping: a tool's STR
                              # mode before its SNP mode (lusSTR strs / snps).
                              bool(re.search(r"snps?", c.get("subcommand") or "", re.I)),
                              c["synopsis"],
                              c["scratch_cwd"],
                              bool(re.search(r",\.\.\.|…|\bpath/to/", c["cmd"], re.I)),
                              not (c["has_input_flag"] and c["has_output_flag"]),
                              not c["has_input_flag"], c["piped"],
                              c["needs_external_aux"], c["source_rank"]))
    seen, uniq = set(), []
    for c in cands:
        if c["cmd"] not in seen:
            seen.add(c["cmd"]); uniq.append(c)
    # Only `tool --help` documented is no command at all: running it proves
    # the program starts, not that it does anything (FDSTools' README).
    if uniq and all(c["help_only"] for c in uniq):
        uniq = []
    # An R package with `DESCRIPTION` and `R/*.R` files that documents no shell
    # CLI entry point is recorded as a non-shell API call (`non_shell_api: True`)
    # so input/install gaps are reported honestly without executing R expressions in bash.
    if not uniq and "DESCRIPTION" in tree_set:
        r_funcs = {
            pathlib.PurePosixPath(p).stem
            for p in tree_set
            if re.match(r"^R/[A-Za-z][\w.]*\.[rR]$", p)
            and not re.search(r"plot|gui|print|summary|table|help", pathlib.PurePosixPath(p).stem, re.I)
        }
        if r_funcs:
            for rank, src in enumerate(command_sources(readme, readme_name, docs)):
                for line_no, ln in _code_lines_numbered(src["text"]):
                    m_r = re.match(r"^(?:[\w.]+\s*(?:<-|=)\s*)?([A-Za-z][\w.]*)\s*\(", ln.strip())
                    if m_r and m_r.group(1) in r_funcs:
                        uniq.append({
                            "cmd": ln.strip(), "file": src["file"], "origin": src["origin"],
                            "line": line_no, "invokes": "R", "subcommand": m_r.group(1),
                            "named_in_tree": True, "entry_point": False,
                            "has_input_flag": False, "has_output_flag": False,
                            "help_only": False, "main_verb": True, "synopsis": False,
                            "piped": False, "needs_external_aux": False,
                            "non_shell_api": True,
                            "source_rank": rank, "rst": False,
                        })
    return uniq[:10]


def attach_prerequisite(commands: list[dict], tree_paths: set[str] | None = None) -> list[dict]:
    """The documented step the chosen command depends on, when there is one.

    STRling's `strling call ... $sample.bin` reads the file its `strling
    extract ... $sample.bin` writes, two lines up in the same document. A file
    the command reads that no input rule covers, named by an earlier command
    of the same program in the same document, is an intermediate: that earlier
    command runs first."""
    if not commands:
        return commands
    top = commands[0]
    reads_ext = re.compile(r"\.(?:bam|cram|sam|f(?:ast)?q|fa|fasta|fna|fai|bed|vcf|json|ini|conf|cfg|config)(?:\.gz)?$", re.I)
    toks = [t.strip("'\"") for t in top["cmd"].split()]
    tree = tree_paths or set()
    # Not the program itself (`pipeline.py`) and not a file the repository
    # ships: an intermediate is something a step WRITES.
    inter = [t for t in toks if re.search(r"\.[A-Za-z0-9]{2,6}$", t) and not reads_ext.search(t)
             and not t.startswith("-") and "/" not in t.strip("./")
             and t.split("/")[-1] != top["invokes"] and t.lstrip("./") not in tree
             and not re.search(r"\.(?:py|sh|pl|r|jl|jar)$", t, re.I)]
    for t in inter:
        for c in commands[1:]:
            if (c["file"] == top["file"] and c["line"] < top["line"] and c["invokes"] == top["invokes"]
                    and c.get("subcommand") != top.get("subcommand") and t in c["cmd"].split()):
                top = {**top, "prerequisite": {"cmd": c["cmd"], "file": c["file"], "line": c["line"],
                                               "subcommand": c.get("subcommand"), "writes": t}}
                return [top] + commands[1:]
    return commands


def prefer_input_kind(commands: list[dict], kind: str | None) -> list[dict]:
    """Among equally good commands, the one that reads the kind of data the
    run will be given: STRsearch documents `from_fastq` and `from_bam`, and a
    BAM went into `--fq1` because from_fastq came first."""
    if not kind or not commands:
        return commands
    # A word part names the format (`--bams`, `x.bam`, a `from_bam` subcommand).
    bam_rx = re.compile(r"(?<![A-Za-z0-9])(?:bams?|crams?)(?![A-Za-z0-9])", re.I)
    fastq_rx = re.compile(r"(?<![A-Za-z0-9])(?:f(?:ast)?qs?|fq\d)(?![A-Za-z0-9])", re.I)
    want = {"bam": bam_rx, "fastq": fastq_rx}.get(kind)
    other = {"bam": fastq_rx, "fastq": bam_rx}.get(kind)
    if want is None:
        return commands
    def mismatch(c):
        t = c["cmd"]
        return bool(other.search(t)) and not want.search(t)
    head = commands[0]
    peers = [c for c in commands if (c["named_in_tree"] or c["entry_point"]) == (head["named_in_tree"] or head["entry_point"])
             and c["help_only"] == head["help_only"]]
    # A tool with a reads mode and an assembly mode (vamos --read / --contig):
    # STRhub hands it reads.
    def assembly(c):
        return bool(re.search(r"--?(?:contigs?|assembly|asm)\b|\bassembl", c["cmd"], re.I)) \
            and not re.search(r"--?reads?\b", c["cmd"], re.I)
    if mismatch(head) or assembly(head):
        better = next((c for c in peers if not mismatch(c) and not assembly(c)), None)
        if better:
            return [better] + [c for c in commands if c is not better]
    return commands


# --- reading, not counting -----------------------------------------------------
# What the README STATES about input, as opposed to how often it mentions
# things. "The README suggests ont-fastq first" came out of INPUT_SIGNALS: 7
# mentions of fastq against 4 of bam, in a README that documents both and
# recommends BAM outright. A count is evidence about STRhub's guess; a
# sentence is evidence about the tool, and it carries its line.
#
# Word edges are (?<![A-Za-z0-9]) rather than \b so that `from_fastq`,
# `--bam` and `.fastq` all count as the kind they name.
_W = r"(?<![A-Za-z0-9])(?:{})(?![A-Za-z0-9])"
KIND_WORDS = {
    "bam": re.compile(_W.format(r"bams?|crams?|aligned reads|pre-aligned"), re.I),
    "fastq": re.compile(_W.format(r"fastqs?|fqs?|raw reads"), re.I),
    "fsa": re.compile(_W.format(r"fsa|hid|electropherograms?"), re.I),
    # Inputs STRhub holds no sample of: genotype calls to post-process, and
    # raw nanopore signal. Read so the proposal can say so, not guess a BAM.
    "vcf": re.compile(_W.format(r"vcfs?|vcf files?"), re.I),
    "signal": re.compile(_W.format(r"fast5|pod5|raw signal|squiggles?"), re.I),
}
#: A sentence that is about what the tool TAKES. Cues, not mentions: "input",
#: "takes", "accepts", "-s input read dir", `--bam <file>`, `from_bam`, a line
#: under an "Input(s)" heading.
INPUT_CUE = re.compile(
    r"\binputs?\b|\btakes?\b|\baccepts?\b"
    r"|--(?:bams?|crams?|fastqs?|reads?|in|vcfs?|fast5|pod5)\b"
    r"|\bthe (?:bam|cram|fastq)[- ]files?\b", re.I)
INPUT_HEADING = re.compile(r"^#{1,4}\s*inputs?\b", re.I)
RECOMMEND_CUE = re.compile(r"\btips?:|\brecommend|\bgood practice\b|\bwe suggest\b|\bprefer|"
                           r"\bbest (?:results|practice)\b|\bfaster\b|\bquicker\b", re.I)
AGAINST_CUE = re.compile(r"\b(?:do not|don'?t|not) recommend|\bnot (?:supported|intended|designed) for\b"
                         r"|\bavoid\b|\bshould not be (?:used|run)\b", re.I)
_URL_RE = re.compile(r"https?://\S+|\b(?:www\.)?github\.com/[\w.-]+/[\w.-]+\S*", re.I)

#: Sequencing platforms by BRAND (or its instruments). A read modality
#: ("short reads", "long reads") is not a brand: see MODALITY_WORDS.
PLATFORM_WORDS = {
    "ont": re.compile(r"\b(?:oxford )?nanopore\b|\bont\b|\bminion\b|\bgridion\b|\bpromethion\b", re.I),
    "pacbio": re.compile(r"\bpacbio\b|\bpacific biosciences\b|\bhifi\b", re.I),
    "illumina": re.compile(
        r"\billumina\b|\bmiseq\b|\bnextseq\b|\bhiseq\b|\bnovaseq\b|\bforenseq\b|\bpowerseq\b",
        re.I,
    ),
    "ce": re.compile(r"\bcapillary electrophoresis\b|\bgenemapper\b", re.I),
}
#: A read length in base pairs, written loosely: `~150bp`, `2x150 bp`,
#: `100-250 bp`, `100 to 200 nt`.
_BP_LEN = r"[~≈]?\s*(?:\d\s*[x×]\s*)?\d{2,3}\s*(?:(?:[-–]|to)\s*\d{2,3}\s*)?(?:bp|nt|bases)\b"
#: Read MODALITY, independent of brand. A stated modality with no brand runs on
#: the dataset the registry declares for it (`read_modality_defaults`); it
#: never becomes a brand statement.
MODALITY_WORDS = {
    "short": re.compile(
        r"\bshort[- ]?reads?\b"
        rf"|\bshort\s*\(\s*{_BP_LEN}\s*\)"
        r"|\bpaired[- ]end\b"
        r"|\bpcr[- ]free\s+(?:wgs|whole[- ]genome)\b"
        rf"|\bread[- ]lengths?\s*(?:of|:|=|around|about|is|up\s+to)?\s*{_BP_LEN}"
        rf"|\breads?\s+(?:of|with\s+(?:a\s+)?length\s+of|of\s+length)\s+{_BP_LEN}"
        rf"|{_BP_LEN}\s+(?:(?:paired|single)[- ]end\s+)?reads?\b",
        re.I,
    ),
    "long": re.compile(
        r"\b(?:ultra[- ])?long[- ]?reads?\b"
        r"|\breads?\s+(?:of|longer\s+than|over)\s+[~≈]?\s*\d+(?:\.\d+)?\s*kb\b",
        re.I,
    ),
}
_READ_MODALITY_CUE = (
    r"\b(?:short|long)[- ]?read\s+(?:alignments?|sequencing|aligners?|data|wgs|bams?|crams?|fastqs?|samples?|technolog\w+|platforms?)\b"
    r"|\b(?:paired[- ]end|single[- ]end)\s+short[- ]reads?\b"
    r"|\b(?:short|long)[- ]?reads?\s+(?:alignments?|sequencing|aligners?|data|wgs|bams?|crams?|fastqs?)\b"
    rf"|\bshort\s*\(\s*{_BP_LEN}\s*\)"
    r"|\balignments?\s+of\s+(?:short|long)[- ]?reads?\b"
    r"|\b(?:bams?|crams?|fastqs?)(?:/(?:bams?|crams?|fastqs?))?\s+(?:files?\s+)?(?:containing|with|of)\s+(?:alignments?\s+of\s+)?(?:short|long)[- ]?reads?\b"
    r"|\baligned\s+(?:with|by|using)\b[^\n]{0,40}\b(?:short|long)[- ]?read\b"
    rf"|\bread[- ]lengths?\b|{_BP_LEN}\s+(?:(?:paired|single)[- ]end\s+)?reads?\b"
)
#: A sentence that states what the tool is FOR — not one that merely mentions
#: a platform (an author list saying who ran the Illumina sequencing does).
PLATFORM_CUE = re.compile(r"^#\s+\S|\bdesigned\b|\bintended\b|\btakes?\b|\binputs?\b|\baccepts?\b"
                          r"|\btechnology\b|\bplatforms?\b|\bsequencing data\b|\btailored\b"
                          r"|\bspecifically\b|\boptimi[sz]ed\b|\bbuilt for\b|\bworks (?:with|on)\b"
                          r"|\bsupports?\b|\bfrom\s+(?:[\w-]+\s+){0,4}(?:data|reads|samples?|sequencing|alignments?|bams?|crams?|fastqs?)\b|\bgenotyping\b"
                          # What the tool needs or runs on: "Requires Illumina WGS
                          # BAM files", "Runs on nanopore data", "expects HiFi reads".
                          r"|\brequire[sd]?\b|\brequiring\b|\bneeds?\b|\bexpects?\b|\bruns?\s+(?:on|with)\b"
                          r"|\boperates?\s+on\b|\bcompatible\s+with\b|\bonly\s+(?:for|with|on)\b"
                          r"|\bfor\s+(?:[\w-]+\s+){0,4}(?:data|reads|samples?|sequencing|alignments?|bams?|crams?|fastqs?)\b"
                          r"|" + _READ_MODALITY_CUE, re.I)
#: A sentence about where the tool CAME from, not what it is for now:
#: LongTR's README says HipSTR "was initially designed for ... Illumina" and
#: then that LongTR is "tailored ... for long reads". The first read won.
HISTORICAL = re.compile(r"\binitially\b|\boriginally\b|\bpreviously\b|\bwas (?:first )?designed\b"
                        r"|\bmodified version of\b|\bbased on\b|\bderived from\b", re.I)
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z*(\[])")


def _sentences(readme: str):
    """(line number, sentence) for every sentence, code blocks included: a
    usage listing says what the tool takes as plainly as prose does. A line
    that packs "designed for Illumina. We do not recommend Nanopore" holds
    two statements, and they must not be read as one."""
    for no, ln in enumerate(readme.splitlines(), 1):
        t = ln.strip()
        if not t or t.startswith(("```", "~~~")):
            continue
        for sent in _SENTENCE.split(t):
            if sent.strip():
                yield no, sent.strip()


def read_input_statements(readme: str) -> dict:
    """What the README says the tool takes, recommends and runs on — each
    with the line it was read on, and nothing ranked.

    Returns {"inputs": [{kind, line, text}], "recommendation": {kind, line,
    text} | None, "platform": [{platform, line, text}], "against":
    [{platform, line, text}], "determined": bool}. `determined` is False when
    no sentence about input was found at all; the caller must then say so
    rather than fall back on a count and present the count as a reading.
    """
    inputs: dict[str, dict] = {}
    recommendation = None
    platform: list[dict] = []
    against: list[dict] = []
    modality: list[dict] = []
    modality_against: set[str] = set()
    raw_lines = readme.splitlines()
    setext_headings = {
        idx + 1
        for idx in range(len(raw_lines) - 1)
        if raw_lines[idx].strip()
        and not raw_lines[idx].startswith(("    ", "\t", "```", "~~~"))
        and re.match(r"^(?:={3,}|-{3,})\s*$", raw_lines[idx + 1].strip())
    }
    under_input_heading = False
    for no, text in _sentences(readme):
        if re.match(r"^(?:={3,}|-{3,})$", text):
            continue
        is_setext_heading = no in setext_headings
        if re.match(r"^#{1,4}\s", text) or is_setext_heading:
            under_input_heading = bool(
                INPUT_HEADING.match(text)
                or (is_setext_heading and re.match(r"^inputs?\b", text, re.I))
            )
        shown = text[:200]
        # Never infer sequencing platform from GitHub owner/org URLs or external links.
        text_no_urls = _URL_RE.sub(" ", text)
        kinds = [k for k, rx in KIND_WORDS.items() if rx.search(text)]
        if kinds and (INPUT_CUE.search(text) or under_input_heading):
            for k in kinds:
                inputs.setdefault(k, {"kind": k, "line": no, "text": shown})
        if AGAINST_CUE.search(text_no_urls):
            for pl, rx in PLATFORM_WORDS.items():
                if rx.search(text_no_urls) and not any(a["platform"] == pl for a in against):
                    against.append({"platform": pl, "line": no, "text": shown})
            modality_against.update(m for m, rx in MODALITY_WORDS.items() if rx.search(text_no_urls))
            continue  # "do not recommend X" is not a recommendation of X
        if kinds and RECOMMEND_CUE.search(text) and recommendation is None:
            recommendation = {"kind": kinds[0], "line": no, "text": shown}
        if is_setext_heading or PLATFORM_CUE.search(text_no_urls):
            historical = bool(HISTORICAL.search(text_no_urls))
            for pl, rx in PLATFORM_WORDS.items():
                if not rx.search(text_no_urls):
                    continue
                prior = next((p for p in platform if p["platform"] == pl), None)
                if prior is None:
                    platform.append({"platform": pl, "line": no, "text": shown, "historical": historical})
                elif prior["historical"] and not historical:
                    prior.update({"line": no, "text": shown, "historical": False})
            for md, rx in MODALITY_WORDS.items():
                if not rx.search(text_no_urls):
                    continue
                prior = next((m for m in modality if m["modality"] == md), None)
                if prior is None:
                    modality.append({"modality": md, "line": no, "text": shown, "historical": historical})
                elif prior["historical"] and not historical:
                    prior.update({"line": no, "text": shown, "historical": False})
    # A platform the author advises against is not one the tool is for, even
    # if some other sentence names it.
    bad = {a["platform"] for a in against}
    platform = [p for p in platform if p["platform"] not in bad]
    modality = [m for m in modality if m["modality"] not in modality_against]
    # Calls to post-process and raw signal are what the tool reads only when
    # it reads no reads: HipSTR takes an optional phased-SNP VCF beside its BAMs.
    if any(k in inputs for k in ("bam", "fastq", "fsa")):
        for aux in ("vcf", "signal"):
            inputs.pop(aux, None)
        if recommendation and recommendation["kind"] in ("vcf", "signal"):
            recommendation = None
    return {"inputs": list(inputs.values()), "recommendation": recommendation,
            "platform": platform, "against": against, "modality": modality,
            "determined": bool(inputs)}


def _kind_of_type(input_type: str | None) -> str | None:
    """The read container a STRhub input type hands the tool."""
    if not input_type:
        return None
    return "bam" if "bam" in input_type else ("fastq" if "fastq" in input_type else None)


def _type_for(kind: str, platform: str, ystr: bool) -> str | None:
    if kind in ("vcf", "signal"):
        # STRhub holds no genotype calls to post-process and no raw signal. A
        # type that names what the tool reads, so the proposal can say that,
        # instead of handing it Illumina reads.
        return None
    if platform == "pacbio":
        # STRhub's HiFi reads are aligned, in a BAM; there are no unaligned
        # HiFi reads to hand a tool that takes FASTQ.
        return "pacbio-hifi-bam-hg38" if kind == "bam" else None
    if kind == "fsa":
        return "ce-fsa"
    if platform is None:
        return None
    if kind == "bam":
        if platform == "ont":
            return "ont-bam-hg38"
        return "illumina-bam-hg38-y" if ystr else "illumina-bam-hg38"
    if kind == "fastq":
        return "ont-fastq" if platform == "ont" else "illumina-str-fastq"
    return None


def _brand_modality(platform: str | None) -> str | None:
    """The read modality a brand sequences, as the dataset registry holds
    it: a stated modality is checked against a brand, never turned into one."""
    return datasets_lib.platform_modality(platform)


def _stated_modality(statements: dict) -> dict | None:
    """The read modality (`short` / `long`) the documentation states, current
    before historical; None when no sentence states one, or when the current
    statements name both."""
    mods = statements.get("modality") or []
    current = [m for m in mods if not m.get("historical")]
    pool = current or mods
    kinds = {m["modality"] for m in pool}
    if len(kinds) != 1:
        return None
    return pool[0]


def _supported_platforms(statements: dict, statements_file: str | None = None,
                         readme_name: str | None = None) -> list[dict]:
    """Return all explicitly supported sequencing platforms from statements,
    each with its documentary citation (`evidence_source`) and its `basis`:
    `brand` (the sentence names the platform) or `modality` (the sentence
    states short or long reads and names no brand: the run uses the dataset
    the registry declares for that modality, `read_modality_defaults`, and the
    report says it was the registry's choice, not the repository's). A stated
    modality drops a historical brand it contradicts ("initially designed for
    Illumina" ... "tailored for long reads")."""
    rn = readme_name or "README.md"
    pf = statements["platform_file"] or rn if "platform_file" in statements else (statements_file or rn)
    mf = statements.get("modality_file") or pf
    stated_mod = _stated_modality(statements)
    plats = [p for p in (statements.get("platform") or []) if p["platform"] in ("ont", "pacbio", "illumina")]
    current = [p for p in plats if not p.get("historical")]
    if not current and stated_mod and not stated_mod.get("historical"):
        plats = [p for p in plats if _brand_modality(p["platform"]) == stated_mod["modality"]]
    pool = current or plats
    seen: set[str] = set()
    out: list[dict] = []
    for p in pool:
        pl = p["platform"]
        if pl in seen:
            continue
        seen.add(pl)
        out.append({
            "platform": pl,
            "line": p.get("line"),
            "text": p.get("text", ""),
            "historical": bool(p.get("historical")),
            "evidence_source": f"{pf}:L{p['line']}" if p.get("line") else None,
            "basis": "brand",
        })
    modality_platform = datasets_lib.modality_platform(stated_mod["modality"]) if stated_mod else None
    if not out and modality_platform:
        out.append({
            "platform": modality_platform,
            "line": stated_mod.get("line"),
            "text": stated_mod.get("text", ""),
            "historical": bool(stated_mod.get("historical")),
            "evidence_source": f"{mf}:L{stated_mod['line']}" if stated_mod.get("line") else None,
            "basis": "modality",
            "modality": stated_mod["modality"],
        })
    return out


def _select_platform(supported: list[dict], kinds: list[str], ystr: bool) -> str | None:
    """Deterministically choose one platform from `supported` that has a
    compatible STRhub dataset for `kinds`, keeping nanopore > pacbio > illumina."""
    names = [p["platform"] for p in supported]
    ordered = [pl for pl in ("ont", "pacbio", "illumina") if pl in names]
    if not ordered:
        return None
    for pl in ordered:
        if any(_type_for(k, pl, ystr) for k in kinds):
            return pl
    return ordered[0]


def _stated_platform(statements: dict) -> str | None:
    """The platform the documentation says the tool is FOR now. A current
    statement beats a historical one; long reads beat Illumina. When a tool
    states both nanopore and PacBio, either dataset is a faithful reading and
    nanopore is kept first, so a tool already verified on nanopore reads is
    not moved to another dataset by this."""
    plats = [p for p in statements["platform"] if p["platform"] in ("ont", "pacbio", "illumina")]
    current = [p["platform"] for p in plats if not p.get("historical")]
    pool = current or [p["platform"] for p in plats]
    for pl in ("ont", "pacbio", "illumina"):
        if pl in pool:
            return pl
    return None


_ASSEMBLY_AGAINST_RE = re.compile(
    r"\b(?:do not|don'?t|not)\s+(?:recommend|use|support)|\bnot\s+(?:supported|compatible)\b"
    r"|\bunavailable\b|\bunsupported\b|\bavoid\b|\bonly\s+(?:supports?|for|works\s+on)\s+(?:hg19|grch37|b37|hs37d5)\b",
    re.I,
)


def detect_assembly(readme: str, docs: list[dict] | None = None,
                    readme_name: str | None = None) -> dict:
    """Scan README and secondary non-wiki repository docs for assembly mentions
    (hg38/GRCh38 vs hg19/GRCh37/b37/hs37d5/ncbi37) and explicit incompatibilities."""
    rn = readme_name or "README.md"
    sources: list[tuple[str, str]] = [(rn, readme)]
    for d in docs or []:
        if d.get("origin") != "wiki" and d.get("path") and d.get("text"):
            sources.append((d["path"], d["text"]))
    hg38_hits = 0
    hg19_hits = 0
    hg38_cite = None
    hg19_cite = None
    hg38_against = None
    for file_path, text in sources:
        for idx, line in enumerate(text.splitlines(), 1):
            m38 = INPUT_SIGNALS["hg38"].findall(line)
            if m38:
                hg38_hits += len(m38)
                if hg38_cite is None:
                    hg38_cite = {"evidence_source": f"{file_path}:L{idx}", "text": line.strip()[:200]}
                if _ASSEMBLY_AGAINST_RE.search(line) and hg38_against is None:
                    hg38_against = {"evidence_source": f"{file_path}:L{idx}", "text": line.strip()[:200]}
            m19 = INPUT_SIGNALS["hg19"].findall(line)
            if m19:
                hg19_hits += len(m19)
                if hg19_cite is None:
                    hg19_cite = {"evidence_source": f"{file_path}:L{idx}", "text": line.strip()[:200]}
    if hg38_against:
        declared = "incompatible_with_hg38"
        incompatible = True
        es = hg38_against["evidence_source"]
    elif hg19_hits and hg38_hits:
        declared = "both"
        incompatible = False
        es = (hg38_cite or {}).get("evidence_source")
    elif hg38_hits:
        declared = "hg38"
        incompatible = False
        es = (hg38_cite or {}).get("evidence_source")
    elif hg19_hits:
        declared = "hg19_only"
        incompatible = True
        es = (hg19_cite or {}).get("evidence_source")
    else:
        declared = None
        incompatible = False
        es = None
    return {
        "declared": declared,
        "incompatible_with_hg38": incompatible,
        "hg38_hits": hg38_hits,
        "hg19_hits": hg19_hits,
        "evidence_source": es,
        "hg38_evidence_source": (hg38_cite or {}).get("evidence_source"),
        "hg19_evidence_source": (hg19_cite or {}).get("evidence_source"),
        "against_hg38": hg38_against,
    }


#: A read file by its extension: aligned (BAM/CRAM), FASTQ, or reads kept as FASTA.
_READ_FILE_EXT = (("bam", re.compile(r"\.(?:bam|cram)$", re.I)),
                  ("fastq", re.compile(r"\.f(?:ast)?q(?:\.gz)?$", re.I)))
_FASTA_EXT = re.compile(r"\.(?:f(?:ast)?a|fna)(?:\.gz)?$", re.I)
#: A symbolic read placeholder: `bam1`, `bam_file`, `<BAM>`, `[crams]`, `fq1`, `fastq_path`.
_BAM_PLACEHOLDER = re.compile(r"(?:bam|cram)(?:s?\d+|s|[_-]?(?:file|path)s?)?", re.I)
_FASTQ_PLACEHOLDER = re.compile(r"f(?:ast)?q(?:s?\d+|s|[_-]?(?:file|path)s?)?", re.I)
_BAM_FLAG = re.compile(r"--?(?:[\w-]*[-_])?(?:bams?|crams?)(?:[-_]?(?:files?|paths?|inputs?|lists?|\d+))?", re.I)
_FASTQ_FLAG = re.compile(r"--?(?:[\w-]*[-_])?(?:fastqs?|fq[12]?|reads[12]|r[12])(?:[-_]?(?:files?|paths?|inputs?|\d+))?"
                         r"|-[12]", re.I)
_GENERIC_READ_FLAG = re.compile(r"--?(?:[\w-]*[-_])?(?:reads?|inputs?|in|alignments?)(?:[-_]?(?:files?|paths?|\d+))?|-i", re.I)
_REFERENCE_FLAG = re.compile(r"--?(?:reference|ref|fasta|genome)(?:[-_]?(?:fasta|file|path))?", re.I)
#: A manifest or file-of-filenames: a list of samples or inputs kept in a file.
_LIST_FILE_EXT = re.compile(r"\.(?:list|fofn)$", re.I)
#: Read-level data a step consumes besides BAM/CRAM/FASTQ: alignments (SAM,
#: LAST's MAF) and raw signal. A step that reads them is a per-sample step.
_READ_LEVEL_EXT = re.compile(r"\.(?:sam|maf|fast5|pod5|blow5|slow5)(?:\.gz)?$", re.I)
_TABLE_FILE_EXT = re.compile(r"\.(?:txt|tsv|csv)$", re.I)
_FILE_ARG = re.compile(r"[\w./${}<>\[\]*-]+\.[A-Za-z][\w.]*")


def _bare(value: str) -> str:
    return value.strip("'\"").strip("<>[]")


def _command_args(cmd: str, option_roles: dict[str, str] | None = None) -> list[tuple[str | None, str]]:
    """(option, value) for every value the command passes, `None` for a
    positional one; `--opt=value` is split. The values an option writes
    (`-o out.vcf`, `> log`, an option documented as an output) are left out:
    what a command writes is not what it reads."""
    pairs: list[tuple[str | None, str]] = []
    toks = cmd.split()
    pending: str | None = None
    for i, t in enumerate(toks):
        if i == 0 or t == "|":
            pending = None
            continue
        if t.startswith("-") and len(t) > 1 and not re.fullmatch(r"-\d+(?:\.\d+)?", t):
            if "=" in t:
                opt, val = t.split("=", 1)
                pairs.append((opt, val))
                pending = None
            else:
                pending = t
            continue
        if t in (">", ">>", "2>", "&>"):
            pending = ">"
            continue
        pairs.append((pending, t))
        pending = None
    return [(o, v) for o, v in pairs if not _writes(o, option_roles)]


def command_read_items(cmd: str, option_roles: dict[str, str] | None = None,
                       tree_paths: set[str] | None = None) -> list[tuple[str, str]]:
    """The sequencing-read files a documented command reads, as (kind, item):
    `bam` (BAM/CRAM), `fastq`, or `fasta` (reads kept as FASTA, given to a
    read option). Read from the command's structure: a file's extension first,
    then the option it is given to or a symbolic placeholder (`bam1`, `<fq>`).
    A number is never a file (`-b 32` is a batch size, not a BAM), and a
    reference FASTA (`--ref hg38.fa`) is not reads."""
    out: list[tuple[str, str]] = []
    args = _command_args(cmd, option_roles)
    tree_set = {p.lstrip("./") for p in (tree_paths or ())}
    has_explicit_reads = any(
        any(rx.search(_bare(x)) for _, rx in _READ_FILE_EXT)
        for _, v in args for x in v.split(",") if x
    )
    for opt, value in args:
        for item in (x for x in value.split(",") if x):
            bare = _bare(item)
            if not bare or re.fullmatch(r"[\d.]+[kKmMgG]?", bare):
                continue
            kind = next((k for k, rx in _READ_FILE_EXT if rx.search(bare)), None)
            if kind is None and _FASTA_EXT.search(bare):
                if opt and _GENERIC_READ_FLAG.fullmatch(opt) and not _REFERENCE_FLAG.fullmatch(opt):
                    kind = "fasta"
                else:
                    continue
            if kind is None and re.search(r"\.[A-Za-z]\w*$", bare):
                continue   # another file format (.bed, .json, .txt, .vcf ...)
            if kind is None and opt:
                if _BAM_FLAG.fullmatch(opt):
                    kind = "bam"
                elif opt == "-b" and not bare.startswith("-"):
                    is_bam_placeholder = bool(
                        _BAM_PLACEHOLDER.fullmatch(bare)
                        or any(_BAM_PLACEHOLDER.fullmatch(p) for p in fidelity._name_parts(bare))
                    )
                    if not fidelity._in_tree(bare, tree_set) and (not has_explicit_reads or is_bam_placeholder):
                        kind = "bam"
                elif _FASTQ_FLAG.fullmatch(opt):
                    kind = "fastq"
            if kind is None and (not opt or _is_read_input_flag(opt)):
                if _BAM_PLACEHOLDER.fullmatch(bare):
                    kind = "bam"
                elif _FASTQ_PLACEHOLDER.fullmatch(bare):
                    kind = "fastq"
            if kind:
                out.append((kind, bare))
    # `--reads X` / `-i a,b` / `--input a,b`, naming no format extension: aligned
    # reads next to the reference they were aligned against, raw reads without one.
    if not out:
        args = _command_args(cmd, option_roles)
        kind = "bam" if any(o and _REFERENCE_FLAG.fullmatch(o) for o, _ in args) else "fastq"
        extless_read_opt = re.compile(
            r"--?(?:(?:input[-_]?)?(?:reads?|alignments?)|inputs?|in)(?:[-_]?(?:files?|paths?|lists?|\d+))?|-i",
            re.I,
        )
        fmt_keywords = {
            "bam", "cram", "sam", "fastq", "fq", "fasta", "fa",
            "vcf", "bed", "tsv", "csv", "json",
        }
        roles = option_roles or {}
        for o, v in args:
            if not o or not extless_read_opt.fullmatch(o) or _REFERENCE_FLAG.fullmatch(o):
                continue
            if roles.get(o.lower()) in ("regions", "reference", "output", "config"):
                continue
            for part in (x for x in v.split(",") if x):
                b = _bare(part)
                if (
                    b
                    and not re.search(r"\.\w+$", b)
                    and not re.fullmatch(r"[\d.]+[kKmMgG]?", b)
                    and b.lower() not in fmt_keywords
                ):
                    out.append((kind, b))
    return out


def read_sample_count(cmd: str, option_roles: dict[str, str] | None = None,
                      tree_paths: set[str] | None = None) -> int:
    """How many samples' reads the command takes: its read files, with the two
    mate files of one paired-end sample (`x_R1_001.fastq.gz` / `x_R2_001...`)
    counted once. A BAM/CRAM holds both mates, so `s1.bam s2.bam` are two
    samples."""
    pool = list(command_read_items(cmd, option_roles, tree_paths))
    count = 0
    while pool:
        kind, first = pool.pop(0)
        mate = next((x for x in pool if kind != "bam" and x[0] == kind
                     and fidelity.are_paired_mates(first, x[1])), None)
        if mate is not None:
            pool.remove(mate)
        count += 1
    return count


def kind_from_command(cmd: str, tree_paths: set[str] | None = None) -> str | None:
    """What a documented command visibly takes: reads (BAM/CRAM or FASTQ, by
    file extension first, then by the option or placeholder that names them)
    or, failing those, alignments or calls it reads rather than writes (.maf,
    .vcf). Reads kept as FASTA are neither BAM nor FASTQ: None."""
    kinds = [k for k, _ in command_read_items(cmd, tree_paths=tree_paths)]
    if "bam" in kinds:
        return "bam"
    if "fastq" in kinds:
        return "fastq"
    if "fasta" in kinds:
        return None
    for opt, value in _command_args(cmd):
        t = _bare(value)
        if re.search(r"\.maf(?:\.gz)?$", t, re.I):
            return "maf"
        if re.search(r"\.vcf(?:\.gz)?$", t, re.I) or any(
                re.search(r"\.vcf(?:\.gz)?$", x, re.I) for x in t.split(",")):
            return "vcf"
    return None


def documented_workflow(texts: list[str]) -> dict:
    """What the documented code lines of a repository write and whether any of
    them reads sequencing reads: the context a later step is read against,
    with the option roles the documentation states."""
    roles = option_role_map(texts)
    outputs: set[str] = set()
    read_step = False
    for text in texts:
        for _, ln in _code_lines_numbered(text):
            toks = ln.strip().split()
            for i, t in enumerate(toks[:-1]):
                if _writes(t.split("=", 1)[0], roles):
                    val = t.split("=", 1)[1] if "=" in t else toks[i + 1]
                    if val and not val.startswith("-"):
                        outputs.add(pathlib.PurePosixPath(_bare(val)).name)
            if command_read_items(ln, roles):
                read_step = True
    outputs.discard("")
    return {"outputs": outputs, "read_step": read_step, "option_roles": roles}


def _consumes_output(value: str, outputs: set[str]) -> bool:
    name = pathlib.PurePosixPath(_bare(value)).name
    if not name:
        return False
    return any(name == o or (name.startswith(o) and name[len(o)] in "._-") for o in outputs)


def _is_cohort_command(cmd: str, workflow: dict | None = None) -> bool:
    """A step that aggregates or compares several samples DOWNSTREAM of the
    per-sample read step, read from the command's structure rather than its
    name: it reads no sequencing reads itself, and either consumes a file an
    earlier documented step writes (`--output-prefix cohort` ... `cohort.json`),
    or takes a file-of-filenames (`.list`, `.fofn`), or takes a manifest table
    (`.txt`/`.tsv`/`.csv` given to an option) in a workflow whose documentation
    also has the read step it follows. A step that reads alignments or raw
    signal itself (`cat x.sam | tool ...`, `tool ... alignments.maf`) is a
    per-sample step, whatever else it takes."""
    wf = workflow or {"outputs": set(), "read_step": False}
    roles = wf.get("option_roles")
    if command_read_items(cmd, roles):
        return False
    args = _command_args(cmd, roles)
    if any(_READ_LEVEL_EXT.search(_bare(x)) for _, v in args for x in v.split(",")):
        return False
    own_outputs = set()
    toks = cmd.split()
    for i, t in enumerate(toks[:-1]):
        if _writes(t.split("=", 1)[0], roles) and not toks[i + 1].startswith("-"):
            own_outputs.add(pathlib.PurePosixPath(_bare(t.split("=", 1)[1] if "=" in t else toks[i + 1])).name)
    others = wf["outputs"] - own_outputs
    for opt, value in args:
        for item in value.split(","):
            bare = _bare(item)
            if not _FILE_ARG.fullmatch(bare) and not _consumes_output(bare, others):
                continue
            if _consumes_output(bare, others):
                return True
            if wf["read_step"] and (_LIST_FILE_EXT.search(bare)
                                    or (opt and _TABLE_FILE_EXT.search(bare))):
                return True
    return False


def detect_input_type(readme: str, examples: list[dict], docs: list[dict] | None = None,
                      command: str | None = None, readme_name: str | None = None) -> dict:
    """Which of STRhub's input types the tool can be run as, by READING what
    the README states (read_input_statements) and only failing that by
    counting mentions — and saying which of the two it was.

    The candidates are ordered for STRhub's own use (what to try first), not
    as a claim about the author: the author's recommendation goes first when
    there is one, cited, and the rest in the order the README documents them.
    """
    readme_no_urls = _URL_RE.sub(" ", readme)
    hits = {
        k: len(rx.findall(readme_no_urls if k in ("illumina", "ont", "pacbio") else readme))
        for k, rx in INPUT_SIGNALS.items()
    }
    assembly = detect_assembly(readme, docs, readme_name)
    hits["hg38"] = assembly["hg38_hits"]
    hits["hg19"] = assembly["hg19_hits"]
    kinds = {e["kind"] for e in examples}
    statements = read_input_statements(readme)
    statements_file = None
    if not statements["determined"]:
        # The README says nothing about input; the documents it links may.
        # Each statement then cites that document, not the README. What the
        # README says the tool is FOR still stands, brand and read modality
        # alike: TRGT's README opens with "from PacBio HiFi data" and its
        # tutorial never says it again; vamos's says "mapped long-read BAMs".
        for d in docs or []:
            st = read_input_statements(d["text"])
            if st["determined"]:
                readme_platform = statements["platform"]
                readme_modality = statements.get("modality")
                statements, statements_file = st, d["path"]
                if readme_platform:
                    statements = {**statements, "platform": readme_platform, "platform_file": None}
                if readme_modality and not st.get("modality"):
                    statements = {**statements, "modality": readme_modality,
                                  "modality_file": readme_name or "README.md"}
                break
    non_wiki_docs = [d for d in (docs or []) if d.get("origin") != "wiki"]
    wiki_docs = [d for d in (docs or []) if d.get("origin") == "wiki"]
    if not statements["platform"]:
        for d in non_wiki_docs + wiki_docs:
            st = read_input_statements(d["text"])
            if st["platform"]:
                statements = {**statements, "platform": st["platform"], "platform_file": d["path"]}
                break
    if not statements.get("modality"):
        for d in non_wiki_docs + wiki_docs:
            st = read_input_statements(d["text"])
            if st.get("modality"):
                statements = {**statements, "modality": st["modality"], "modality_file": d["path"]}
                break
    corpus_non_wiki = [readme] + [d["text"] for d in non_wiki_docs if d.get("text")]
    full_non_wiki = "\n".join(corpus_non_wiki)
    ystr_scope_rx = re.compile(
        r"(?:^#{1,4}\s+[^\n]*\b(?:y[- ]?strs?|y[- ]chromosom(?:e|al)\s+strs?)\b"
        r"|\b(?:for|profiles?|genotyp(?:e|es|ing)|call(?:s|ing)?|analyz(?:e|es|ing)|dedicated\s+to|specific(?:ally)?\s+(?:for|to))\s+"
        r"(?:human\s+|male\s+|forensic\s+)?(?:y[- ]?strs?|y[- ]chromosom(?:e|al)\s+(?:strs?|short\s+tandem\s+repeats?))\b)",
        re.I | re.M,
    )
    ystr = bool(ystr_scope_rx.search(full_non_wiki) and not re.search(r"\bautosom\w*\b", full_non_wiki, re.I))
    warnings: list[str] = []
    if assembly["incompatible_with_hg38"]:
        if assembly.get("against_hg38"):
            warnings.append("Documentation declares incompatibility with hg38/GRCh38")
        else:
            warnings.append("Documentation mentions hg19/GRCh37 only; STRhub reference BAMs are hg38")

    # What the documented command itself takes, when no sentence names reads:
    # vamos's README only says that its helper, tryvamos, reads VCFs, and
    # vamos's own command takes `-b reads.bam`.
    cmd_kind = kind_from_command(command or "")
    only_aux = statements["determined"] and all(i["kind"] in ("vcf", "signal", "fsa") for i in statements["inputs"])
    not_reads = cmd_kind in ("maf", "vcf")
    # The documented command is a step downstream of the per-sample read step
    # (it aggregates samples through a manifest or the files earlier steps
    # write): STRhub holds reads, not a cohort.
    cohort_only = bool(command) and _is_cohort_command(
        command, documented_workflow([readme] + [d["text"] for d in docs or [] if d.get("text")]))
    supported_platforms = _supported_platforms(statements, statements_file, readme_name)
    stated_modality = _stated_modality(statements)
    # A modality the documentation states with no brand runs on the dataset
    # the registry declares for that modality and read container.
    modality_basis = next((sp.get("modality") for sp in supported_platforms if sp.get("basis") == "modality"), None)

    def _dataset_for(kind: str, platform: str | None) -> str | None:
        if modality_basis and not ystr and platform == datasets_lib.modality_platform(modality_basis):
            return datasets_lib.modality_default(modality_basis, kind) or _type_for(kind, platform, ystr)
        return _type_for(kind, platform, ystr)
    def _counted_platform() -> str | None:
        # Brand names first. Without any, short-read mentions point at the registry's
        # short-read datasets; long-read mentions name no platform at all. A
        # count never overrides a stated modality ("initially designed for
        # Illumina" ... "tailored for long reads" counts no Illumina).
        brand_hits = {b: hits.get(b, 0) for b in ("ont", "pacbio", "illumina") if hits.get(b, 0) > 0}
        if not brand_hits:
            counted = datasets_lib.modality_platform("short") if hits["short"] and not hits["long"] else None
        else:
            counted = max(brand_hits, key=lambda b: brand_hits[b])
        if counted and stated_modality and not stated_modality.get("historical") \
                and _brand_modality(counted) != stated_modality["modality"]:
            return None
        return counted

    if cohort_only:
        stated = _select_platform(supported_platforms, [], ystr)
        platform = stated
        platform_how = ("multi_stated" if len(supported_platforms) > 1 else "stated") if stated else "counted"
        ranked = []
        how = "read"
    elif not_reads:
        # The command reads alignments or calls, whatever the README says
        # about the reads upstream of it: tandem-genotypes reads LAST's MAF,
        # and its README's "the read sequences (in fastq or fasta)" is the
        # input of the lastal step before it. Handing it reads would stage a
        # file its command never opens.
        stated = _select_platform(supported_platforms, [], ystr)
        platform = stated
        platform_how = ("multi_stated" if len(supported_platforms) > 1 else "stated") if stated else "counted"
        ranked = []
        how = "command"
    elif cmd_kind and (not statements["determined"] or only_aux):
        stated = _select_platform(supported_platforms, [cmd_kind], ystr)
        platform = stated
        platform_how = ("multi_stated" if len(supported_platforms) > 1 else "stated") if stated else "counted"
        ranked = [t for t in [_dataset_for(cmd_kind, platform)] if t] if stated else []
        how = "command"
    elif statements["determined"]:
        # The platform or read modality the documentation states the tool is for;
        # counting platform mentions never assigns a dataset.
        documented = [i["kind"] for i in statements["inputs"]]
        rec = statements["recommendation"]
        order = ([rec["kind"]] if rec and rec["kind"] in documented else []) + \
                [k for k in documented if not (rec and k == rec["kind"])]
        stated = _select_platform(supported_platforms, order, ystr)
        if stated:
            platform = stated
            platform_how = "multi_stated" if len(supported_platforms) > 1 else "stated"
            ranked = [t for t in (_dataset_for(k, platform) for k in order) if t]
        else:
            platform, platform_how = None, "counted"
            ranked = []
        how = "read"
    else:
        # No sentence about input anywhere and no read argument in the command:
        # never assign a dataset from word counts alone.
        platform, platform_how = None, "counted"
        ranked = []
        how = "counted"
    ranked = list(dict.fromkeys(ranked))
    # What the documentation says the tool reads when STRhub holds nothing of
    # the kind: the reason a trial cannot run, in the tool's own terms.
    unsupported = None
    if cohort_only:
        unsupported = {"kinds": ["cohort"], "platform": platform}
    elif not_reads:
        unsupported = {"kinds": [cmd_kind], "platform": platform}
    elif (
        statements["determined"]
        and not ranked
        and how != "command"
        and not (
            platform is None
            and any(i["kind"] in ("bam", "fastq") for i in statements["inputs"])
        )
    ):
        unsupported = {"kinds": [i["kind"] for i in statements["inputs"]], "platform": platform}
    elif (
        not ranked
        and cmd_kind is None
        and not any(i["kind"] in ("bam", "fastq") for i in statements["inputs"])
        and hits.get("bam", 0) == 0
        and hits.get("fastq", 0) == 0
        and ("fsa" in kinds or hits.get("ce", 0) > 0)
    ):
        unsupported = {"kinds": ["fsa"], "platform": "ce"}
    return {"best": ranked[0] if ranked else None, "candidates": ranked, "signals": hits,
            "warnings": warnings, "unsupported": unsupported, "statements_file": statements_file,
            # How the answer was reached, and the sentences it rests on, so a
            # report can cite them — or say that nothing was there to cite.
            "how": how, "platform": platform, "platform_how": platform_how,
            # Brand and read modality are separate readings: `platform_basis`
            # says whether the platform was NAMED (`brand`) or follows from a
            # stated short-read modality (`modality`).
            "platform_basis": next((sp.get("basis") for sp in supported_platforms
                                    if sp["platform"] == platform), None)
            if platform_how in ("stated", "multi_stated") else None,
            "modality": (stated_modality or {}).get("modality"),
            "modality_evidence_source": (
                f"{statements.get('modality_file') or statements_file or readme_name or 'README.md'}"
                f":L{stated_modality['line']}" if stated_modality else None),
            "supported_platforms": supported_platforms, "assembly": assembly,
            "statements": statements}


def _norm_chrom(chrom: str) -> str:
    c = chrom.strip().lower()
    return c[3:] if c.startswith("chr") else c


def _parse_catalog_intervals(text: str) -> list[tuple[str, int, int]]:
    """Parse (norm_chrom, start, end) intervals from a BED or ExpansionHunter-style JSON catalog."""
    stripped = text.lstrip()
    if stripped.startswith("["):
        try:
            entries = json.loads(stripped)
        except ValueError:
            return []
        out: list[tuple[str, int, int]] = []
        for entry in entries if isinstance(entries, list) else []:
            if not isinstance(entry, dict):
                continue
            regs = entry.get("ReferenceRegion")
            for reg in (regs if isinstance(regs, list) else [regs]):
                m = re.match(r"^([^:\s]+):(\d+)-(\d+)$", str(reg or "").strip())
                if m:
                    s, e = int(m.group(2)), int(m.group(3))
                    if s <= e:
                        out.append((_norm_chrom(m.group(1)), s, e))
        return out
    out = []
    for ln in text.splitlines():
        s = ln.strip()
        if not s or s.startswith(("#", "track", "browser")):
            continue
        fields = s.split("\t") if "\t" in s else s.split()
        if len(fields) >= 3 and fields[1].isdigit() and fields[2].isdigit():
            start, end = int(fields[1]), int(fields[2])
            if start <= end:
                out.append((_norm_chrom(fields[0]), start, end))
    return out


def _read_panel_windows(panel_path: pathlib.Path) -> list[tuple[str, int, int, str]]:
    if not panel_path.is_file():
        return []
    out: list[tuple[str, int, int, str]] = []
    for ln in panel_path.read_text(errors="replace").splitlines():
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        fields = s.split("\t") if "\t" in s else s.split()
        if len(fields) >= 3 and fields[1].isdigit() and fields[2].isdigit():
            name = fields[3] if len(fields) > 3 else f"{fields[0]}:{fields[1]}"
            out.append((_norm_chrom(fields[0]), int(fields[1]), int(fields[2]), name))
    return out


def _count_panel_overlaps(intervals: list[tuple[str, int, int]], panel_path: pathlib.Path) -> int:
    by_chrom: dict[str, list[tuple[int, int]]] = {}
    for chrom, start, end in intervals:
        by_chrom.setdefault(chrom, []).append((start, end))
    hit_loci: set[str] = set()
    for pc, ps, pe, name in _read_panel_windows(panel_path):
        for s, e in by_chrom.get(pc, ()):
            if s <= pe and e >= ps:
                hit_loci.add(name)
                break
    return len(hit_loci)


def _command_regions_info(command: str | None, tree_paths: set[str]) -> tuple[bool, list[str]]:
    """Inspect whether the command passes an external regions file placeholder
    (which STRhub substitutes with /data/in/regions.*) or an explicit repo file."""
    if not command:
        return False, []
    try:
        import fidelity
        toks = fidelity.tokens(command)
    except Exception:
        return False, []
    takes_external_placeholder = False
    explicit_repo_files: list[str] = []
    for i in range(1, len(toks)):
        prev = toks[i - 1]
        raw = toks[i]
        val = raw[1:-1] if len(raw) > 1 and raw[0] == raw[-1] and raw[0] in "'\"" else raw
        clean = val.lstrip("./")
        if clean in tree_paths and clean.lower().endswith((".bed", ".json")):
            explicit_repo_files.append(clean)
            continue
        if fidelity.flag_role(prev) == "regions":
            angle = val.startswith("<") and val.endswith(">")
            if (fidelity.REGION_PATH.fullmatch(val) or angle) and not val.startswith("/data/"):
                takes_external_placeholder = True
    return takes_external_placeholder, explicit_repo_files


def slice_catalog_overlaps(base_type: str | None, files: dict[str, str],
                           command: str | None, tree_paths: set[str]) -> dict | None:
    """How many loci of each registered slice of the same reads (`base_type`
    and the `slice_alternates` its registry entry declares) the repository's
    own hg38 catalog files cover: {"catalog_file", "overlaps": {dataset: n}}
    for the catalog that covers the most loci of any slice, or None when the
    repository ships no usable catalog, the command takes an external regions
    placeholder STRhub supplies itself, or no alternate slice is registered."""
    import datasets as datasets_lib
    alternates = datasets_lib.slice_alternates(base_type)
    if not base_type or not alternates or not datasets_lib.resolve(base_type):
        return None
    panels: dict[str, pathlib.Path] = {}
    for slug in [base_type, *alternates]:
        rel = (datasets_lib.resolve(slug) or {}).get("supported_loci")
        if not rel or not (datasets_lib.ROOT / rel).is_file():
            return None
        panels[slug] = datasets_lib.ROOT / rel

    takes_ext_placeholder, explicit_repo_files = _command_regions_info(command, tree_paths)
    if takes_ext_placeholder and not explicit_repo_files:
        return None

    if explicit_repo_files:
        candidates = [(p, files[p]) for p in explicit_repo_files if p in files]
    else:
        candidates = []
        for p, text in sorted(files.items()):
            low = p.lower()
            if VENDOR_DIRS.search(p) or TEST_DIRS.search(p) or OUTPUT_DIRS.search(p):
                continue
            if _NON_HG38_CATALOG_RE.search(low):
                continue
            if low.endswith(".bed") or (low.endswith(".json") and _JSON_CATALOG_NAME_RE.search(pathlib.PurePosixPath(low).name)):
                candidates.append((p, text))
    best: dict | None = None
    for p, text in candidates:
        intervals = _parse_catalog_intervals(text)
        if len(intervals) < 3:
            continue
        overlaps = {slug: _count_panel_overlaps(intervals, panel) for slug, panel in panels.items()}
        if best is None or max(overlaps.values()) > max(best["overlaps"].values()):
            best = {"catalog_file": p, "overlaps": overlaps}
        if overlaps[base_type] > 0:
            # An active catalog covers the default slice: that is the one to run on.
            return {"catalog_file": p, "overlaps": overlaps}
    return best


def detect_panel_from_catalogs(base_type: str | None, files: dict[str, str],
                               command: str | None, tree_paths: set[str]) -> dict | None:
    """Coordinate-based selection among the registered slices of the same
    reads (a forensic slice and the alternates its registry entry declares,
    e.g. the medical panel slice).

    Applies only when the command does not take an external regions placeholder
    that STRhub itself supplies, and a repository-shipped hg38 catalog file
    overlaps 0 loci of the default slice's panel and >= 3 loci of an
    alternate's (the alternate covering the most loci wins)."""
    import datasets as datasets_lib
    ov = slice_catalog_overlaps(base_type, files, command, tree_paths)
    if not ov or ov["overlaps"].get(base_type, 0) > 0:
        return None
    alts = [(n, slug) for slug, n in ov["overlaps"].items() if slug != base_type]
    if not alts:
        return None
    best_n, best_slug = max(alts, key=lambda x: x[0])
    if best_n < 3:
        return None
    return {
        "panel": datasets_lib.panel_of(best_slug) or "alternate",
        "dataset": best_slug,
        "catalog_file": ov["catalog_file"],
        "evidence_source": f"repo_file:{ov['catalog_file']}",
        "forensic_overlap": 0,
        "medical_overlap": best_n,
        "overlaps": ov["overlaps"],
    }


#: Files a README names that are never what the tool writes.
NOT_OUTPUT_FILES = re.compile(r"\b(?:requirements|CMakeLists|LICENSE|README|CHANGELOG|NEWS|INSTALL|"
                              r"MANIFEST|environment|setup|package|tsconfig|version)\.(?:txt|json|csv|tsv)\b", re.I)
#: Order among equals: the format the Content gate reads best first.
OUTPUT_PRIORITY = {"vcf": 0, "tsv": 1, "csv": 2, "json": 3}

REGION_SECTION_HEADING = re.compile(
    r"^(?:#{1,4}\s+.*\b(?:bed|regions?|loci|catalog|repeat)\b|\*{1,2}Format\s+of\b[^\n]*\bBED\b)", re.I)


def _clean_region_column_cell(raw: str) -> tuple[str, bool]:
    txt = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", raw)
    txt = re.sub(r"[*`]+", "", txt).strip()
    optional = bool(re.search(r"\(\s*optional\b|\boptional\s*\)", txt, re.I))
    txt = re.sub(r"\([^)]*\)", " ", txt)
    txt = re.sub(r"[/_-]+", " ", txt)
    txt = " ".join(txt.split())
    return txt, optional


def _classify_region_column(raw: str) -> tuple[str, bool]:
    """Classify one documented column name/description into a semantic locus-schema role."""
    txt, optional = _clean_region_column_cell(raw)
    low = txt.lower()
    if re.match(r"^(?:chrom(?:osome)?|chr|contig|ref(?:erence)?\s+chrom(?:osome)?)\b", low):
        return "chrom", optional
    if re.match(r"^(?:start(?:\s+pos(?:ition)?|\s+coord(?:inate)?)?|chromstart|begin)\b", low):
        return "start", optional
    if re.match(r"^(?:end(?:\s+pos(?:ition)?|\s+coord(?:inate)?)?|chromend|stop)\b", low):
        return "end", optional
    if re.match(r"^(?:motif\s+len(?:gth)?|period(?:\s+size|\s+len(?:gth)?)?|unit\s+len(?:gth)?|repeat\s+unit\s+len(?:gth)?)\b", low):
        return "period", optional
    if re.match(r"^(?:num(?:ber)?(?:\s+of)?\s+copies|copy\s*(?:num(?:ber)?|count)|ref(?:erence)?\s+copies|copies)\b", low):
        return "copy_num", optional
    if re.search(r"(?:5'?|upstream|left|3'?|downstream|right)\s*flank|\bflank(?:ing)?\s+seq(?:uence)?\b", low):
        return "flank", optional
    if re.match(r"^(?:motifs?|repeat\s+units?(?:\s+seq(?:uence)?)?|repeat\s+seq(?:uence)?|repeat|ru)\b", low):
        return "motif", optional
    if re.match(r"^(?:name|id|locus(?:\s+id|\s+name)?|marker(?:\s+name)?|region(?:\s+name|\s+id)?|trid)\b", low):
        return "id", optional
    return "other", optional


def _schema_from_region_columns(cols: list[tuple[str, bool]]) -> str | None:
    """Map an ordered list of `(semantic_role, is_optional)` columns to a registered
    STRhub regions layout when and only when the required columns match a layout."""
    req = list(cols)
    while len(req) > 4 and req[-1][1]:
        req.pop()
    roles = tuple(r for r, _ in req)
    if len(roles) < 4 or roles[:3] != ("chrom", "start", "end"):
        return None
    if roles == ("chrom", "start", "end", "id"):
        return "bed4"
    if roles in (("chrom", "start", "end", "motif"), ("chrom", "start", "end", "motif", "id")):
        return "motif"
    if roles in (("chrom", "start", "end", "period", "motif"), ("chrom", "start", "end", "period", "motif", "id")):
        return "bed5_period_motif"
    if roles in (("chrom", "start", "end", "period", "copy_num"), ("chrom", "start", "end", "period", "copy_num", "id")):
        return "bed6_period_copynum"
    if len(roles) == 11 and roles[3] == "period" and roles[-2:] == ("flank", "flank"):
        return "tsv11_flanking"
    return None

#: A read-file noun: BAM/CRAM/FASTQ (alone or slash-joined), reads, alignments
#: or input files. Matched on a line with Markdown links and emphasis removed.
_READ_FMT = r"(?:bam|cram|sam|f(?:ast)?q)s?(?:\s*/\s*(?:bam|cram|sam|f(?:ast)?q)s?)*"
_READ_FILE_NOUN = (
    rf"(?:(?:{_READ_FMT}|reads?|alignments?|input|sequencing)"
    r"(?:\s+(?:alignment|read|input|sequence|sequencing|data))?\s+files?\b"
    rf"|{_READ_FMT}\b)"
)
#: Positive lower-bound evidence. A list's delimiter alone says nothing about
#: its minimum cardinality. Optional repeated slots are handled below.
READ_LIST_DOC_RE = re.compile(
    r"\bone\s+or\s+(?:more|several|many)\s+(?:\S+\s+){0,2}?" + _READ_FILE_NOUN
    + r"|" + _READ_FILE_NOUN + r"\s*\(\s*one\s+or\s+(?:more|several|many)\s*\)",
    re.I,
)
#: A usage synopsis that repeats a read slot (`BAM [BAM ...]`, `<bam> [<bam> ...]`,
#: argparse's `nargs='+'` rendering).
#: A usage synopsis that repeats a slot: `BAM [BAM ...]`, `FILE[,FILE...]`,
#: `<bam>[,...]`.
READ_LIST_SYNOPSIS_RE = re.compile(
    r"(?<![\w<-])(<?[A-Za-z][\w-]*>?)(?:\s+\[\s*\1\s*(?:\.\.\.|…)\s*\]"
    r"|\s*\[\s*,\s*(?:\1\s*)?(?:\.\.\.|…)\s*\])", re.I)
_READ_SLOT_NAME = re.compile(r"bam|cram|f(?:ast)?q|reads?|alignments?|inputs?", re.I)
_DOC_FLAG = re.compile(r"(?<![\w-])(--?[A-Za-z][\w-]*)")
#: The tail that aligns a parallel list 1-to-1 with the read inputs.
_SAMPLE_ORDER_DOC_TAIL = (
    r"[^\n]*(?:\b(?:in\s+(?:the\s+)?same\s+order\s+as|one\s+(?:per|for\s+each)|for\s+each|corresponding\s+to"
    r"|matching(?:\s+the\s+order\s+of)?|aligned\s+with|respectively\s+for)\s+(?:the\s+)?(?:\S+\s+){0,2}?"
    r"(?:--?)?(?:BAM|CRAM|FASTQ|read|input|alignment|sample)s?\b|\bfor\s+--?\w+\b|\brespectively\b)"
)

#: Documentary minimum-cardinality (>= 2) or multi-role constraints indicating
#: that one sample is NOT a valid instance of the input list.
_SAMPLE_COUNT_NOUN = r"(?:samples?|files?|bams?|crams?|sams?|f(?:ast)?qs?|individuals?|subjects?|replicates?|alignments?|inputs?|genomes?)"
MULTI_SAMPLE_MIN_CARDINALITY_RE = re.compile(
    rf"\bat\s+least\s+(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|[2-9]|\d{{2,}})\s+(?:[\w-]+\s+){{0,2}}?{_SAMPLE_COUNT_NOUN}\b"
    rf"|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|[2-9])\s+or\s+more\s+(?:[\w-]+\s+){{0,2}}?{_SAMPLE_COUNT_NOUN}\b"
    rf"|\b(?:minimum|min\.?)\s+(?:of\s+)?(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|[2-9]|\d{{2,}})\s+(?:[\w-]+\s+){{0,2}}?{_SAMPLE_COUNT_NOUN}\b"
    rf"|(?:>=?\s*[2-9]|>\s*1)\s*{_SAMPLE_COUNT_NOUN}\b"
    rf"|\b(?:requires?|must\s+(?:provide|supply|have|pass|specify|include|contain)|needs?)\s+(?:at\s+least\s+)?"
    rf"(?:a\s+pair\s+of|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|[2-9]|multiple\s+{_SAMPLE_COUNT_NOUN}|case[-/\s]+(?:and\s+)?control|tumor[-/\s]+(?:and\s+)?normal|a\s+trio)\b"
    r"|\bcannot\s+(?:be\s+)?run\s+on\s+a\s+single\s+sample\b"
    rf"|\b(?:minimum|min\.?)\s+{_SAMPLE_COUNT_NOUN}\s+(?:count\s+)?(?:is\s*|[:=]\s*)?(?:two|three|four|five|six|seven|eight|nine|ten|[2-9]|\d{{2,}})\b"
    rf"|\b(?:a\s+)?single[- ]{_SAMPLE_COUNT_NOUN}\s+(?:is\s+)?(?:insufficient|unsupported|not\s+(?:enough|sufficient|supported|valid))\b"
    r"|\bsingle[- ]sample\s+(?:mode\s+|analysis\s+|execution\s+)?is\s+not\s+supported\b",
    re.I,
)


def detect_regions_format(readme: str, docs: list[dict] | None = None,
                          readme_name: str | None = None) -> dict:
    """Detect the regions/catalog format when the repository's own documentation
    explicitly specifies a unique column or JSON/attribute schema via structured
    tables, column declarations, or schema definitions. Returns the format and
    its exact documentary citation (`evidence_source`), marks `ambiguous: True`
    when two incompatible schemas match, or returns None when undocumented."""
    rn = readme_name or "README.md"
    sources: list[tuple[str, str]] = [(rn, readme)]
    for d in docs or []:
        if d.get("origin") != "wiki" and d.get("path") and d.get("text"):
            sources.append((d["path"], d["text"]))
    found: dict[str, dict] = {}

    def _record(fmt: str, file_path: str, lines: list[str], idx_start: int, idx_end: int, line_text: str) -> None:
        if fmt in found:
            return
        start_line = idx_start + 1
        for back in range(idx_start - 1, max(-1, idx_start - 20), -1):
            if REGION_SECTION_HEADING.search(lines[back].strip()):
                start_line = back + 1
                break
        end_line = idx_end + 1
        cite = f"{file_path}:L{start_line}-L{end_line}" if start_line != end_line else f"{file_path}:L{end_line}"
        found[fmt] = {
            "format": fmt,
            "file": file_path,
            "line": start_line,
            "end_line": end_line,
            "text": line_text.strip()[:300],
            "evidence_source": cite,
        }

    numbered_row_rx = re.compile(r"^\|\s*(\d{1,2})\s*\|\s*([^|]+)\|")
    inline_cols_rx = re.compile(
        r"(?:\b(?:four|five|six|\d+)\s+(?:required\s+)?columns?\s*:\s*"
        r"|\b(?:4|5|6)[- ]?col(?:umn)?s?\s+(?:bed|tsv|tab[- ]delimited)?\s*(?:format|file)?\s*[:(]\s*)"
        r"([^\n.]+)",
        re.I,
    )
    kv_attr_rx = re.compile(r"\b(?:ID|MOTIFS|STRUC)=[^;\s]+(?:;(?:ID|MOTIFS|STRUC)=[^;\s]+){2,}", re.I)

    for file_path, text in sources:
        lines = text.splitlines()
        num_seq: list[tuple[int, int, int, list[tuple[str, bool]], str]] = []
        for idx, line in enumerate(lines):
            if re.search(r'"LocusStructure"\s*:', line):
                window = "\n".join(lines[max(0, idx - 15):min(len(lines), idx + 16)])
                if re.search(r'"ReferenceRegion"\s*:', window):
                    _record("json_variant_catalog", file_path, lines, idx, idx, line)
            m_kv = kv_attr_rx.search(line)
            if m_kv:
                keys = {part.split("=", 1)[0].upper() for part in m_kv.group(0).split(";") if "=" in part}
                if {"ID", "MOTIFS", "STRUC"} <= keys:
                    _record("bed4_repeat_def", file_path, lines, idx, idx, line)
            if "|" in line:
                raw_cells = [c.strip() for c in line.strip().strip("|").split("|")]
                if len(raw_cells) >= 4 and not all(re.fullmatch(r"[:\-\s]+", c or "-") for c in raw_cells):
                    classified = [_classify_region_column(c) for c in raw_cells]
                    fmt = _schema_from_region_columns(classified)
                    if fmt:
                        _record(fmt, file_path, lines, idx, idx, line)
            m_in = inline_cols_rx.search(line)
            if m_in:
                seg = m_in.group(1).strip().rstrip(")")
                tokens = [t.strip() for t in (seg.split(",") if "," in seg else seg.split()) if t.strip()]
                if len(tokens) >= 4:
                    classified = [_classify_region_column(t) for t in tokens]
                    fmt = _schema_from_region_columns(classified)
                    if fmt:
                        _record(fmt, file_path, lines, idx, idx, line)
            stripped = line.strip()
            if stripped and re.fullmatch(r"\|[\s:\-|]+\|?", stripped):
                continue
            m_num = numbered_row_rx.match(stripped)
            if m_num:
                n = int(m_num.group(1))
                col_desc = m_num.group(2)
                if n == 1:
                    num_seq = [(1, idx, idx, [_classify_region_column(col_desc)], line)]
                elif num_seq and n == num_seq[-1][0] + 1:
                    _, st_i, _, prev_cols, _ = num_seq[-1]
                    num_seq = [(n, st_i, idx, prev_cols + [_classify_region_column(col_desc)], line)]
                else:
                    num_seq = []
            elif stripped and num_seq:
                _, st_i, last_i, seq_cols, last_ln = num_seq[-1]
                fmt = _schema_from_region_columns(seq_cols)
                if fmt:
                    _record(fmt, file_path, lines, st_i, last_i, last_ln)
                num_seq = []
        if num_seq:
            _, st_i, last_i, seq_cols, last_ln = num_seq[-1]
            fmt = _schema_from_region_columns(seq_cols)
            if fmt:
                _record(fmt, file_path, lines, st_i, last_i, last_ln)

    if len(found) == 1:
        only = next(iter(found.values()))
        return {**only, "ambiguous": False, "candidates": [only]}
    if len(found) > 1:
        return {
            "format": None, "file": None, "line": None, "end_line": None,
            "text": None, "evidence_source": None,
            "ambiguous": True, "candidates": list(found.values()),
        }
    return {"format": None, "file": None, "line": None, "end_line": None,
            "text": None, "evidence_source": None,
            "ambiguous": False, "candidates": []}


def _is_read_input_flag(flag: str) -> bool:
    """A command option that names read files: `--bam(s)`, `--cram(s)`,
    `--fastq`/`--fq1`, `--reads`, `--in(put)`, `-i`, `-b`, with any prefix or
    `-file(s)`/`-path(s)`/`-list` suffix (`--input-bams`, `--bam-files`)."""
    return bool(re.fullmatch(
        r"--?(?:[\w-]*[-_])?(?:bams?|crams?|f(?:ast)?qs?\d?|inputs?|in|reads?\d?|alignments?)"
        r"(?:[-_](?:files?|paths?|lists?|\d+))?|-[ib]",
        flag, re.I,
    ))


def _comma_flag_values(command: str, option_roles: dict[str, str] | None = None
                       ) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Extract `(input_comma_flags, aux_comma_flags)` generically for any option flag
    whose value is a comma-separated list."""
    if not command:
        return {}, {}
    toks = command.split()
    in_flags: dict[str, list[str]] = {}
    aux_flags: dict[str, list[str]] = {}
    i = 0
    while i < len(toks):
        tok = toks[i]
        flag, val = None, None
        if tok.startswith("-") and "=" in tok:
            k, v = tok.split("=", 1)
            flag, val = k.lower(), v
        elif tok.startswith("-") and i + 1 < len(toks) and not toks[i + 1].startswith("-"):
            flag, val = tok.lower(), toks[i + 1]
            i += 1
        if flag and val and "," in val:
            items = val.strip("'\"").split(",")
            if _is_read_input_flag(flag):
                in_flags[flag] = items
            elif not _standard_file_flag(flag, option_roles):
                aux_flags[flag] = items
        i += 1
    return in_flags, aux_flags


def _paired_flag_doc_match(flag: str, line: str) -> str | None:
    """The role (`sample_list`, `library_list` or `parallel_list`) when `line`
    documents `flag` as a list of IDENTIFIERS aligned 1-to-1 with the input
    read files ("comma-separated list of sample IDs, in the same order as the
    BAM files", "list of labels, one per input file"), else None.

    Only identifier lists qualify: reducing them to their first entry renames
    the one registered sample. A list of per-sample attributes (sex, phenotype,
    coverage) would assert a property of the registered sample that nobody
    documented, so it is never reduced."""
    opt_name = re.escape(flag.lstrip("-"))
    head = (rf"(?:\*\*|`?--?){opt_name}(?:\*\*|`?)(?![\w-])[^\n]*?"
            r"\b(?:(?:comma|space|whitespace|tab)[- ]?(?:separated|delimited)\s+(?:list\s+of\s+)?"
            r"|list\s+of\s+)(?:the\s+)?")
    if not re.search(head, line, re.I):
        return None
    ident = r"(?:IDs?|names?|identifiers?|labels?)"
    end = r"(?=\s*[,;.(:]|\s+(?:in|for|one|matching|corresponding|aligned|respectively)\b)"
    for role, noun in (("sample_list", rf"sample(?:s|\s+{ident})?{end}"),
                       ("library_list", rf"librar(?:y|ies)(?:\s+{ident})?{end}"),
                       ("parallel_list", rf"(?:read[- ]group\s+)?{ident}{end}")):
        if re.search(head + noun + _SAMPLE_ORDER_DOC_TAIL, line, re.I):
            return role
    return None


def _read_list_doc_line(line: str, command: str | None) -> bool:
    """Whether `line` positively admits one read input for `command`.

    When `command` uses explicit read-input flags (e.g. `--bams`), `line` must
    bind to one of those read options (either naming the dashed flag or defining
    its bare option name at the head of a bullet/table row). A repeated usage
    synopsis slot (`BAM [BAM ...]`, `FILE[,FILE...]`) counts only when owned by
    a read-input flag of `command` (or positional read usage when `command` has
    no read flags), never when attached to another option like `--region`."""
    plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line).replace("*", "").replace("`", "")
    flags = {f.lower() for f in _DOC_FLAG.findall(plain)}
    cmd_flags = {t.split("=", 1)[0].lower() for t in (command or "").split() if t.startswith("-")}
    read_flags = {f for f in cmd_flags if _is_read_input_flag(f)}

    def _binds_read_flag() -> bool:
        if flags & read_flags:
            return True
        if flags:
            return False
        bare_names = [re.escape(f.lstrip("-")) for f in read_flags if len(f.lstrip("-")) >= 2]
        if not bare_names:
            return False
        return bool(
            re.match(
                rf"^\s*(?:[-+|•]\s*)?(?:{'|'.join(bare_names)})\s*(?:[:|]|--|\()",
                plain,
                re.I,
            )
        )

    hit = READ_LIST_DOC_RE.search(plain)
    if hit:
        if command and read_flags:
            return _binds_read_flag()
        if flags and not any(_is_read_input_flag(f) for f in flags):
            return False
        return True

    for syn in READ_LIST_SYNOPSIS_RE.finditer(plain):
        before = plain[:syn.start()]
        preceding = [m.group(1).lower() for m in _DOC_FLAG.finditer(before)]
        owner_flag = preceding[-1] if preceding else None
        if command and read_flags:
            if owner_flag and owner_flag in read_flags:
                return True
            if owner_flag is None and _READ_SLOT_NAME.search(syn.group(1)) and _binds_read_flag():
                return True
        elif owner_flag is not None:
            if _is_read_input_flag(owner_flag):
                return True
        else:
            if _READ_SLOT_NAME.search(syn.group(1)):
                return True
    return False


def detect_single_sample_bams(readme: str, docs: list[dict] | None = None,
                              readme_name: str | None = None,
                              command: str | None = None) -> dict:
    """Whether the documentation positively permits a single read input:
    "one or more" or a synopsis with optional additional slots. Merely naming
    a list is insufficient. Conflicting cardinality or role evidence blocks
    reduction. When the command also
    supplies auxiliary comma-separated option lists, reduction is allowed only
    if every such option is documented as aligned 1-to-1 with the input read
    files and has the exact same cardinality."""
    import fidelity as _fidelity

    blocked = {"allowed": False, "file": None, "line": None, "text": None,
               "evidence_source": None, "paired_flags": [], "multi_sample_required": False}
    rn = readme_name or "README.md"
    sources: list[tuple[str, str]] = [(rn, readme)]
    for d in docs or []:
        if d.get("origin") != "wiki" and d.get("path") and d.get("text"):
            sources.append((d["path"], d["text"]))

    roles_map = option_role_map([t for _, t in sources])
    if command and _fidelity.has_comparative_structure(command, roles_map):
        return {
            **blocked,
            "multi_sample_required": True,
            "reason": "command specifies distinct comparative or multi-role sample inputs",
        }

    cmd_flags = {t.split("=", 1)[0].lower() for t in (command or "").split() if t.startswith("-")}
    read_flags = {f for f in cmd_flags if _is_read_input_flag(f)}

    for file_path, text in sources:
        lines = text.splitlines()
        next_block = 0
        for idx, line in enumerate(lines):
            if idx < next_block:
                continue
            next_block = idx + 1
            logical_line = line
            for end_idx in range(idx + 1, len(lines)):
                continuation = lines[end_idx]
                if not continuation.strip() or continuation.lstrip().startswith(("-", "*", "#", "```")):
                    break
                logical_line += " " + continuation.strip()
                next_block = end_idx + 1
            plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", logical_line).replace("*", "").replace("`", "")
            if not MULTI_SAMPLE_MIN_CARDINALITY_RE.search(plain):
                continue
            line_flags = {f.lower() for f in _DOC_FLAG.findall(plain)}
            # Reject if the line names no unrelated flag (either names the command's read flag
            # or states a general command/input cardinality requirement).
            if not line_flags or not read_flags or (line_flags & read_flags):
                return {
                    **blocked,
                    "multi_sample_required": True,
                    "file": file_path,
                    "line": idx + 1,
                    "end_line": next_block,
                    "text": "\n".join(lines[idx:next_block]).strip()[:300],
                    "evidence_source": (f"{file_path}:L{idx + 1}" +
                                        (f"-L{next_block}" if next_block > idx + 1 else "")),
                }

    list_hit = None
    for file_path, text in sources:
        lines = text.splitlines()
        for idx, line in enumerate(lines):
            line_no = idx + 1
            if _read_list_doc_line(line, command):
                # Also check the immediate following line in case a bullet wraps across two lines
                next_plain = (
                    re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", lines[idx + 1]).replace("*", "").replace("`", "")
                    if idx + 1 < len(lines) and not lines[idx + 1].lstrip().startswith(("-", "*", "#"))
                    else ""
                )
                if next_plain and MULTI_SAMPLE_MIN_CARDINALITY_RE.search(next_plain):
                    return {
                        **blocked,
                        "multi_sample_required": True,
                        "file": file_path,
                        "line": line_no + 1,
                        "text": lines[idx + 1].strip()[:300],
                        "evidence_source": f"{file_path}:L{line_no + 1}",
                    }
                list_hit = {
                    "allowed": True,
                    "file": file_path,
                    "line": line_no,
                    "text": line.strip()[:300],
                    "evidence_source": f"{file_path}:L{line_no}",
                    "paired_flags": [],
                    "multi_sample_required": False,
                }
                break
        if list_hit:
            break
    if not list_hit:
        return blocked

    in_flags, aux_flags = _comma_flag_values(command or "", option_role_map([t for _, t in sources]))
    if aux_flags:
        read_items = next((vals for vals in in_flags.values()), None)
        if read_items is None:
            # Positional read files (`tool s1.bam s2.bam s3.bam`), not after an option.
            toks = (command or "").split()
            read_items = [t for k, t in enumerate(toks)
                          if re.fullmatch(r"[\w./-]+\.(?:bam|cram|f(?:ast)?q)(?:\.gz)?", t, re.I)
                          and not (k and toks[k - 1].startswith("-"))] or None
        if not read_items or len(read_items) < 2:
            return blocked
        paired: list[dict] = []
        for flag, vals in aux_flags.items():
            if len(vals) != len(read_items):
                return blocked
            hit = None
            for file_path, text in sources:
                for line_no, line in enumerate(text.splitlines(), 1):
                    role = _paired_flag_doc_match(flag, line)
                    if role:
                        hit = {
                            "flag": flag,
                            "role": role,
                            "file": file_path,
                            "line": line_no,
                            "text": line.strip()[:300],
                            "evidence_source": f"{file_path}:L{line_no}",
                        }
                        break
                if hit:
                    break
            if not hit:
                return blocked
            paired.append(hit)
        list_hit["paired_flags"] = paired

    return list_hit


def detect_output(readme: str, commands: list[dict], docs: list[dict] | None = None,
                  readme_name: str | None = None) -> dict:
    """The output format the documentation describes: the README, the
    documents it links (ExpansionHunter describes its VCF and JSON outputs in
    docs/05_OutputJsonFiles.md and 06_OutputVcfFiles.md) and the commands. A
    file a README names that is not an output (requirements.txt) is not a
    vote for TSV; that is how ExpansionHunter's VCF was looked for as a table."""
    rn = readme_name or "README.md"
    text = readme + "\n" + "\n".join(d["text"] for d in docs or []) + "\n" + "\n".join(c["cmd"] for c in commands)
    text = NOT_OUTPUT_FILES.sub(" ", text)
    scores = [(fmt, len(rx.findall(text))) for fmt, rx in OUTPUT_SIGNALS]
    scores.sort(key=lambda x: (-x[1], OUTPUT_PRIORITY.get(x[0], 9)))
    best = scores[0][0] if scores and scores[0][1] else None
    evidence_source: str | None = None
    roles = option_role_map([readme] + [d["text"] for d in docs or [] if d.get("text")])
    # The command writes a file with an explicit format extension: that settles it.
    if commands:
        written = next((m for opt, val in _written_values(commands[0]["cmd"], roles)
                        if (m := re.fullmatch(r"\S+\.(vcf|tsv|csv|json)(?:\.gz)?", _bare(val), re.I))), None)
        if written:
            best = written.group(1).lower()
            c0 = commands[0]
            if c0.get("line"):
                evidence_source = f"{c0.get('file') or rn}:L{c0['line']}"
    if best and not evidence_source:
        rx = dict(OUTPUT_SIGNALS).get(best)
        sources = [(rn, readme)] + [(d["path"], d["text"]) for d in (docs or []) if d.get("path") and d.get("text")]
        tier1_source: str | None = None
        tier2_source: str | None = None
        out_heading_re = re.compile(r"\b(?:outputs?|results?)\b", re.I)
        in_heading_re = re.compile(r"\b(?:inputs?|arguments?|parameters?|options?)\b", re.I)
        lead_opt_re = re.compile(r"^\s*(?:[-*+]\s+)?`?(--[A-Za-z0-9][\w-]*|-[A-Za-z0-9])\b")
        for file_path, doc_text in sources:
            in_output_sec = False
            doc_lines = doc_text.splitlines()
            for idx, ln in enumerate(doc_lines):
                line_no = idx + 1
                hm = re.match(r"^#{1,4}\s+(.+?)\s*$", ln)
                if hm:
                    htxt = hm.group(1)
                    in_output_sec = bool(out_heading_re.search(htxt) and not in_heading_re.search(htxt))
                    continue
                if idx + 1 < len(doc_lines) and re.match(r"^[=-]{3,}\s*$", doc_lines[idx + 1]) and ln.strip():
                    in_output_sec = bool(out_heading_re.search(ln) and not in_heading_re.search(ln))
                    continue
                cleaned = NOT_OUTPUT_FILES.sub(" ", ln)
                if not (rx and rx.search(cleaned)):
                    continue
                line_roles = {r for _, _, r, _ in _option_definitions(ln)}
                lm = lead_opt_re.match(ln)
                if lm and lm.group(1) in roles:
                    line_roles.add(roles[lm.group(1)])
                if "output" in line_roles:
                    tier1_source = f"{file_path}:L{line_no}"
                    break
                if line_roles and "output" not in line_roles:
                    continue
                if best != "bed" and re.search(r"\bbed\s+format\b", cleaned, re.I) and not in_output_sec:
                    continue
                if in_output_sec and not tier1_source:
                    tier1_source = f"{file_path}:L{line_no}"
                elif not tier2_source:
                    tier2_source = f"{file_path}:L{line_no}"
            if tier1_source:
                break
        evidence_source = tier1_source or tier2_source
        if not evidence_source and commands and commands[0].get("line"):
            c0 = commands[0]
            evidence_source = f"{c0.get('file') or rn}:L{c0['line']}"
    return {"format": best, "signals": dict(scores), "evidence_source": evidence_source}


#: Headings under which an author writes down what they already know is wrong
#: or incomplete. Their own words about their own software: the safest thing a
#: report can carry, and the thing a reader most needs when a run stops.
KNOWN_ISSUE_HEADINGS = re.compile(
    r"known[\s-]*(?:bugs?|issues?|problems?|limitations?)|limitations?|caveats?"
    r"|troubleshooting|gotchas?|warnings?", re.I)


def author_known_issues(readme: str) -> list[dict]:
    """Sections where the author documents a known bug or limitation, quoted.

    STRspy's README has a "Known bug" section saying its wrapper can exit
    without doing any work and that the user should choose the Normal version.
    STRhub read that text (it travels in readme_text) and did nothing with it,
    so a report on a run that died in that very wrapper never mentioned that
    the author had written the problem down. A quote needs no heuristic to
    justify it: it is what the author said, at the ref the report names.
    """
    out: list[dict] = []
    lines = readme.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^(#{1,4})\s+(.+?)\s*$", line)
        if not m or not KNOWN_ISSUE_HEADINGS.search(m.group(2)):
            continue
        depth = len(m.group(1))
        body_lines: list[str] = []
        for nxt in lines[i + 1:]:
            h = re.match(r"^(#{1,4})\s+(.+?)\s*$", nxt)
            if h:
                if len(h.group(1)) <= depth:
                    break
                # Stop before a child subsection that will be captured on its own
                # (avoids duplicating parent + child blocks back to back).
                if KNOWN_ISSUE_HEADINGS.search(h.group(2)):
                    break
                continue
            stripped = nxt.strip()
            # Stop before raw Markdown tables that would truncate awkwardly in quotes.
            if stripped.startswith("|") and "|" in stripped[1:]:
                break
            if not stripped:
                continue
            cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", stripped)
            cleaned = re.sub(r"\s+", " ", cleaned)
            body_lines.append(cleaned)
        joined = "\n".join(body_lines).strip()
        if len(joined) < 20:
            continue
        truncated = len(joined) > 600
        if truncated:
            cut = joined[:600].rsplit(" ", 1)[0].rstrip(" ,;:-")
            text = cut or joined[:600]
        else:
            text = joined
        # READMEs write headings with raw HTML in them (STRaitRazor's is
        # "known issues<br>") and with Markdown emphasis; neither is part of
        # the name of the section.
        heading = re.sub(r"<[^>]+>", " ", m.group(2))
        heading = re.sub(r"[*_`#]+", "", heading)
        out.append({
            "heading": " ".join(heading.split()),
            # The line number so a reader can open the README at it, and a
            # bounded quote so a long troubleshooting chapter cannot take over
            # the report.
            "line": i + 1,
            "text": text,
            "truncated": truncated,
        })
        if len(out) >= 4:
            break
    return out


def readme_gaps(readme_name: str | None, build: dict, commands: list[dict],
                input_type: dict, output: dict, examples: list[dict]) -> dict:
    """What a stranger needs and did not find. Each is a fact about the README,
    phrased for the person who can fix it."""
    gaps = []
    if readme_name is None:
        gaps.append({"item": "readme", "text": "The repository has no README at this ref."})
    if build["method"] == "unknown":
        gaps.append({"item": "install",
                     "text": "No build or install instructions were found: no Dockerfile, "
                             "environment.yml, requirements.txt, setup.py/pyproject.toml, "
                             "Makefile or CMakeLists.txt, and no install command in the README."})
    if not commands:
        gaps.append({"item": "command",
                     "text": "No command line invoking the tool was found in the README's code blocks."})
    elif not any(c["has_input_flag"] for c in commands):
        gaps.append({"item": "command_input",
                     "text": "The README's example commands do not show where the input file goes."})
    if input_type["best"] is None and not input_type.get("unsupported"):
        gaps.append({"item": "input",
                     "text": "The README does not say what kind of data the tool takes "
                             "(FASTQ or BAM; Illumina or nanopore; reference build)."})
    if output["format"] is None:
        gaps.append({"item": "output",
                     "text": "The README does not describe the output file or its format."})
    if not examples:
        gaps.append({"item": "example_data",
                     "text": "The repository ships no example input a stranger could run on. "
                             "A trial can still run on STRhub's reference data for the "
                             "detected input type."})
    return {"name": readme_name, "gaps": gaps,
            "sufficient_to_attempt": build["method"] != "unknown" and bool(commands)}


_EXAMPLE_OUT_TOKENS = {">", ">>", "-o", "--out", "--output", "--output-prefix", "--out-prefix", "--out_prefix"}


def _example_input_tokens(cmd: str) -> list[str]:
    """Tokens of `cmd` that are NOT targets of output redirection or output flags."""
    raw = cmd.replace("=", " ").split()
    out: list[str] = []
    skip_next = False
    for raw_t in raw:
        if skip_next:
            skip_next = False
            continue
        if raw_t in _EXAMPLE_OUT_TOKENS:
            skip_next = True
            continue
        if raw_t.startswith((">", ">>")):
            continue
        cleaned = raw_t.strip("'\"<>(),")
        if cleaned:
            parts = [part.strip("'\"<>()") for part in cleaned.split(",") if part.strip("'\"<>()")]
            if len(parts) >= 2 and all(
                re.search(r"\.[A-Za-z0-9]{2,6}(?:\.gz)?$", part) for part in parts
            ):
                out.extend(parts)
            else:
                out.append(cleaned)
    return out


def propose_example(commands: list[dict], tree_paths: list[str], examples: list[dict]) -> dict | None:
    """The manifest `example` block, when the README shows a command that runs on
    data the repository ships. That is the whole condition: a command whose
    input path exists in the tree is one a stranger can run as written."""
    tree = set(tree_paths)
    example_paths = {e["path"] for e in examples}
    primary_ext = (
        DATA_EXT["bam"]
        + DATA_EXT["fastq"]
        + DATA_EXT["sam"]
        + DATA_EXT["signal"]
        + DATA_EXT["maf"]
        + DATA_EXT["fsa"]
    )
    for c in commands:
        tokens = _example_input_tokens(c["cmd"])
        refs = [t for t in tokens if t in tree or t.lstrip("./") in tree]
        # Every file of reads/signal/alignments (or explicit relative data path)
        # the command reads must be shipped: STRsearch's `from_bam` reads the BAM
        # that its `from_fastq` example WRITES, and run on its own it has nothing
        # to read.
        reads = [t for t in tokens if t.lower().endswith(primary_ext)]
        if any(t not in tree and t.lstrip("./") not in tree for t in reads):
            continue
        rel_data_paths = [
            t for t in tokens
            if not t.startswith(("-", "http://", "https://"))
            and "/" in t.lstrip("./")
            and re.search(r"\.[A-Za-z0-9]{2,6}(?:\.gz)?$", t)
            and not re.search(r"\.(?:py|sh|pl|r|jl|jar)$", t, re.I)
        ]
        if any(t not in tree and t.lstrip("./") not in tree for t in rel_data_paths):
            continue
        if any(r.lstrip("./") in example_paths for r in refs):
            inputs_in_repo = sorted({r.lstrip("./") for r in refs})
            cite = (f"{c.get('file') or 'README.md'}:L{c['line']}" if c.get("line")
                    else f"example_file:{inputs_in_repo[0]}")
            return {"cmd": c["cmd"], "cwd": "/opt/tool", "source": "detected",
                    "inputs_in_repo": inputs_in_repo, "evidence_source": cite}
    # Second pass: commands written relative to an example directory in the
    # repository (e.g. ExpansionHunterDenovo's quickstart run from
    # examples/case-control/ on bamlets/sample1.bam and reference.fasta).
    example_dirs: list[str] = []
    for e in examples:
        if e.get("looks_like_output") or "/" not in e["path"]:
            continue
        parts = e["path"].split("/")
        for depth in range(1, len(parts)):
            d = "/".join(parts[:depth])
            if d not in example_dirs:
                example_dirs.append(d)
    for c in commands:
        tokens = _example_input_tokens(c["cmd"])
        reads = [t.lstrip("./") for t in tokens if t.lower().endswith(primary_ext)]
        if not reads:
            continue
        for sub in example_dirs:
            if all(f"{sub}/{r}" in tree for r in reads):
                refs_sub = [f"{sub}/{t.lstrip('./')}" for t in tokens if f"{sub}/{t.lstrip('./')}" in tree]
                if any(p in example_paths for p in refs_sub):
                    cmd_clean = re.sub(r"^(?:\./)?/?path/to/", "", c["cmd"], flags=re.I)
                    inputs_in_repo = sorted(set(refs_sub))
                    cite = (f"{c.get('file') or 'README.md'}:L{c['line']}" if c.get("line")
                            else f"example_file:{inputs_in_repo[0]}")
                    return {"cmd": cmd_clean, "cwd": f"/opt/tool/{sub}", "source": "detected",
                            "inputs_in_repo": inputs_in_repo, "evidence_source": cite}
    return None


# Discovery does not authorize manufacturing an installation.
def generate_dockerfile(slug: str, ref: str, build: dict, image_layout: bool = False,
                        files: dict[str, str] | None = None) -> None:
    """Discovery never manufactures an installation from a build-file family.

    The strict profile builds an upstream Dockerfile unchanged. Other methods
    remain findings in `build`, with an evaluator limitation, until every
    effective installation step can be established from upstream evidence.
    """
    return None


def blob_url(slug: str, ref: str, path: str, line: int | None = None) -> str:
    """The file at the pinned ref on GitHub, at a line when there is one."""
    url = f"https://github.com/{slug}/blob/{ref}/{path}"
    return f"{url}#L{line}" if line else url


def wiki_url(slug: str, page: str) -> str:
    return f"https://github.com/{slug}/wiki/{urllib.parse.quote(page)}"


def evidence_for(slug: str, ref: str, readme: str, readme_name: str | None,
                 build: dict, commands: list[dict], examples: list[dict],
                 known_issues: list[dict], input_type: dict | None = None,
                 docs: list[dict] | None = None) -> list[dict]:
    """Every fact the proposal rests on, as data a reader can open.

    Phase B of docs/PLAN-Claims-Need-Evidence.md. The proposal already knew
    where each thing came from — the README line a command was read on, the
    file that says how to install, the paths that count as example data — and
    kept none of it: the report said "the README's own command" and a reader
    had to trust that. Each entry here is one claim, with the file, the line
    when there is one, the text as read, and the URL at the pinned ref, so
    the claim can be checked in one click and challenged when it is wrong.
    """
    readme_lines = readme.splitlines()
    rn = readme_name or "README.md"

    def readme_at(line: int, claim: str, text: str | None = None) -> dict:
        shown = text if text is not None else (readme_lines[line - 1].strip() if 0 < line <= len(readme_lines) else "")
        return {"claim": claim, "kind": "readme", "path": rn, "line": line,
                "text": shown[:300], "url": blob_url(slug, ref, rn, line)}

    out: list[dict] = []
    if build.get("file"):
        out.append({"claim": "install_method", "kind": "tree", "path": build["file"],
                    "text": build["method"], "url": blob_url(slug, ref, build["file"])})
    if build.get("method") in ("docker_image", "bioconda") and build.get("readme_line"):
        out.append(readme_at(build["readme_line"],
                             "published_image" if build["method"] == "docker_image" else "bioconda_package"))
    fb = build.get("also_published") or {}
    if fb.get("readme_line"):
        out.append(readme_at(fb["readme_line"], "fallback_environment"))
    if commands and commands[0].get("line"):
        c = commands[0]
        origin = c.get("origin", "readme")
        if origin == "readme":
            out.append(readme_at(c["line"], "run_command"))
        else:
            # Read in a document the README links (docs/…) or on the wiki: the
            # cite opens THAT file at that line. A wiki page is not versioned
            # with the code, so its URL has no commit in it, and says so.
            text = next((d["text"] for d in docs or [] if d["path"] == c["file"]), "")
            dl = text.splitlines()
            shown = dl[c["line"] - 1].strip() if 0 < c["line"] <= len(dl) else ""
            if origin == "wiki":
                page = c["file"].removeprefix("wiki/")
                out.append({"claim": "run_command", "kind": "wiki", "path": c["file"], "line": c["line"],
                            "text": shown[:300], "url": wiki_url(slug, page)})
            else:
                out.append({"claim": "run_command", "kind": "doc", "path": c["file"], "line": c["line"],
                            "text": shown[:300], "url": blob_url(slug, ref, c["file"], c["line"])})
    for e in examples[:5]:
        out.append({"claim": "example_data", "kind": "tree", "path": e["path"],
                    "text": e.get("kind", ""), "url": blob_url(slug, ref, e["path"])})
    for k in known_issues:
        out.append(readme_at(k["line"], "known_issue", text=k["heading"]))
    # What the README states about input: every documented kind, the
    # author's recommendation, and any platform the author advises against.
    st = (input_type or {}).get("statements") or {}
    seen_lines: set[tuple[str, int]] = set()
    def once(claim: str, line: int, text: str) -> None:
        # Two kinds read off one sentence are one cite, not two rows.
        if (claim, line) not in seen_lines:
            seen_lines.add((claim, line))
            out.append(readme_at(line, claim, text=text))
    for i in st.get("inputs") or []:
        once("documented_input", i["line"], i["text"])
    if st.get("recommendation"):
        r = st["recommendation"]
        once("author_recommendation", r["line"], r["text"])
    for a in st.get("against") or []:
        once("platform_advice", a["line"], a["text"])
    return out


def detect(slug: str, ref: str, tree_resp: dict, readme: str, readme_name: str | None,
           extras: dict | None = None) -> dict:
    """The proposal. `extras` is the rest of what gather() / load_snapshot()
    read: linked documents, build files, what is published elsewhere."""
    extras = extras or {}
    rn = readme_name or "README.md"
    tree = tree_resp["tree"]
    paths = [e["path"] for e in tree]
    docs = extras.get("docs") or []
    files = extras.get("files") or {}
    pkg = packaging(files)
    docs_text = "\n".join(d["text"] for d in docs)
    build = detect_build(paths, readme, files, docs_text,
                         (extras.get("published") or {}).get("release"), slug)
    if build.get("readme_line"):
        build["evidence_source"] = f"{rn}:L{build['readme_line']}"
    elif build.get("file"):
        build["evidence_source"] = f"repo_file:{build['file']}"
    elif build.get("method") == "release_binary" and build.get("asset"):
        build["evidence_source"] = f"release_asset:{build['asset']}"
    elif build.get("method") == "readme":
        first_inst = next((no for no, ln in _code_lines_numbered(readme) if INSTALL_RE.search(ln)), None)
        build["evidence_source"] = f"{rn}:L{first_inst}" if first_inst else None
    else:
        build["evidence_source"] = None
    examples = detect_example_data(tree)
    names = sorted(set(tool_names(slug, tree)) | set(pkg["executables"]))
    commands = detect_commands(readme, names, docs, readme_name, pkg["executables"], set(paths))
    input_type = detect_input_type(readme, examples, docs, commands[0]["cmd"] if commands else None, readme_name)
    # The kind of reads the run is handed, whether or not a platform was
    # established: a reads mode is preferred over an assembly mode either way.
    run_kind = (_kind_of_type(input_type.get("best"))
                or next((i["kind"] for i in (input_type.get("statements") or {}).get("inputs") or []
                         if i["kind"] in ("bam", "fastq")), None)
                or (kind_from_command(commands[0]["cmd"]) if commands else None))
    commands = attach_prerequisite(prefer_input_kind(commands, run_kind), set(paths))
    slice_overlaps = slice_catalog_overlaps(
        input_type.get("best"), files, commands[0]["cmd"] if commands else None, set(paths)
    )
    if slice_overlaps:
        # Recorded so a later retry on another slice is ordered by what the
        # repository's own catalog covers, not by a fixed preference.
        input_type["slice_overlaps"] = slice_overlaps
    panel_match = detect_panel_from_catalogs(
        input_type.get("best"), files, commands[0]["cmd"] if commands else None, set(paths)
    )
    if panel_match:
        old_best = input_type.get("best")
        new_best = panel_match["dataset"]
        input_type["best"] = new_best
        input_type["candidates"] = [
            new_best if c == old_best else c for c in (input_type.get("candidates") or [])
        ] or [new_best]
        input_type["panel_match"] = panel_match
    for c in commands:
        c_file = c.get("file") or rn
        c["evidence_source"] = f"{c_file}:L{c['line']}" if c.get("line") else None
        if c.get("prerequisite") and c["prerequisite"].get("line"):
            pre_file = c["prerequisite"].get("file") or rn
            c["prerequisite"]["evidence_source"] = f"{pre_file}:L{c['prerequisite']['line']}"
    st = input_type.get("statements") or {}
    sf = input_type.get("statements_file") or rn
    if input_type.get("how") == "read" and st.get("inputs"):
        input_type["evidence_source"] = f"{sf}:L{st['inputs'][0]['line']}"
    elif input_type.get("how") == "command" and commands and commands[0].get("line"):
        c0 = commands[0]
        input_type["evidence_source"] = f"{c0.get('file') or rn}:L{c0['line']}"
    else:
        input_type["evidence_source"] = None
    sup = input_type.get("supported_platforms") or []
    sel = next((p for p in sup if p["platform"] == input_type.get("platform")), None)
    if input_type.get("platform_how") in ("stated", "multi_stated") and sel and sel.get("evidence_source"):
        # The sentence that named the brand, or the one that stated the read
        # modality the registry's dataset was chosen for.
        input_type["platform_evidence_source"] = sel["evidence_source"]
    elif input_type.get("platform_how") in ("stated", "multi_stated") and st.get("platform"):
        pf = st["platform_file"] or rn if "platform_file" in st else sf
        input_type["platform_evidence_source"] = f"{pf}:L{st['platform'][0]['line']}"
    elif input_type.get("platform_how") == "implied_by_kind":
        input_type["platform_evidence_source"] = input_type["evidence_source"]
    else:
        input_type["platform_evidence_source"] = None
    regions = detect_regions_format(readme, docs, readme_name)
    single_sample_bams = detect_single_sample_bams(readme, docs, readme_name,
                                                   commands[0]["cmd"] if commands else None)
    # What the documentation says an option is for, where its name does not
    # show it; fidelity uses an entry only with its citation verified.
    option_roles = detect_option_roles(command_sources(readme, readme_name, docs))
    # Requirements a requirements file or a conda environment's `pip:` list
    # fetches from a URL: an installation that reads that file installs code
    # other than this commit (documented_install).
    install_scripts = {path: script_commands(text) for path, text in sorted(files.items())
                       if _INSTALL_SCRIPT.search(path)}
    remote_requirements = {
        path: found for path, text in sorted(files.items())
        if (re.search(r"(?:^|/)requirements[\w.-]*\.txt$", path, re.I) or CONDA_ENV_FILE.search(path))
        and (found := pip_targets.remote_requirements(path, text))
    }
    output = detect_output(readme, commands, docs, readme_name)
    rd = readme_gaps(readme_name, build, commands, input_type, output, examples)
    known = author_known_issues(readme)
    # Each known-issue quote carries the URL of the line it was read from.
    for k in known:
        k["url"] = blob_url(slug, ref, rn, k["line"])
    example = propose_example(commands, paths, examples)
    inferences = {
        "build": build.get("evidence_source"),
        "run_command": commands[0].get("evidence_source") if commands else None,
        "input_type": input_type.get("evidence_source"),
        "platform": input_type.get("platform_evidence_source"),
        "regions": regions.get("evidence_source"),
        "single_sample_bams": single_sample_bams.get("evidence_source"),
        "output": output.get("evidence_source"),
        "example": example.get("evidence_source") if example else None,
    }
    return {
        "schema": "strhub-verified/recipe-proposal/1",
        "repo": f"https://github.com/{slug}",
        "ref": ref,
        "tree_truncated": tree_resp.get("truncated", False),
        "build": build,
        "example_data": examples,
        "tool_names": names,
        # The tree's paths travel with the proposal: a file the documented
        # command reads is looked for there, never supplied.
        "tree_paths": [e["path"] for e in tree if e["type"] == "blob" and not VENDOR_DIRS.search(e["path"])][:4000],
        # What the packaging declares: the executables a user types and the
        # names a registry knows the tool by.
        "packaging": pkg,
        # What is published outside the repository, documented or not: ten of
        # seventeen STR tools are on Bioconda at the exact release, and only
        # two READMEs say so. A fact for the report and for a recipe STRhub
        # writes; never the documented run's environment unless documented.
        "registry": registry_facts(extras.get("published") or {}, extras.get("tag") or "", build),
        # Documents read besides the README, and where each came from. A wiki
        # page is read as it is today: wikis are not versioned with the code.
        "docs_read": [{"path": d["path"], "origin": d["origin"]} for d in docs],
        "commands": commands,
        "source_documents": command_sources(readme, readme_name, docs),
        "upstream_files": {
            **({build["file"]: files[build["file"]]}
               if build.get("method") in ("dockerfile", "make") and files.get(build.get("file")) else {}),
            **{k: v for k, v in files.items() if CONDA_ENV_FILE.search(k) and v},
        },
        "input_type": input_type,
        "regions": regions,
        "single_sample_bams": single_sample_bams,
        "option_roles": option_roles,
        "remote_requirements": remote_requirements,
        "install_scripts": install_scripts,
        "output": output,
        "inferences": inferences,
        "readme": rd,
        # The first part of the README and linked docs travel with the proposal.
        "readme_text": readme[:20_000],
        "docs_text": docs_text[:30_000],
        # What the author already wrote down as wrong or incomplete. Quoted, so
        # the report carries the author's own words rather than an inference.
        "known_issues": known,
        "readme_name": readme_name,
        # The claims above, each with the file, line and URL it rests on.
        "evidence": evidence_for(slug, ref, readme, readme_name, build, commands, examples, known, input_type,
                                 docs),
        "example": example,
        "dockerfile": generate_dockerfile(slug, ref, build, files=files),
    }


def resolve_commit_sha(slug: str, ref: str | None, token: str | None = None) -> str:
    """Resolve `ref` (or the repository's default branch HEAD when empty) to a 40-hex SHA."""
    target = (ref or "").strip()
    if re.fullmatch(r"[0-9a-fA-F]{40}", target):
        return target.lower()
    if not target:
        raw_repo = _get(f"{API}/repos/{slug}", token)
        if not raw_repo:
            raise SystemExit(f"::error::{slug}: repository not found")
        target = json.loads(raw_repo).get("default_branch") or "HEAD"
    raw_commit = _get(f"{API}/repos/{slug}/commits/{urllib.parse.quote(target)}", token)
    if not raw_commit:
        raise SystemExit(f"::error::{slug}@{target}: ref not found")
    sha = json.loads(raw_commit).get("sha") or ""
    if not re.fullmatch(r"[0-9a-fA-F]{40}", sha):
        raise SystemExit(f"::error::{slug}@{target}: could not resolve commit SHA")
    return sha.lower()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("repo", nargs="?", help="public GitHub repository URL")
    ap.add_argument("ref", nargs="?", default="", help="commit SHA, branch or tag (empty = default branch HEAD)")
    ap.add_argument("--offline", help="directory with tree.json + README.md (tests)")
    ap.add_argument("--json", help="write the proposal here")
    ap.add_argument("--tag", default="", help="the release tag the ref was resolved from, if any")
    args = ap.parse_args()

    if args.offline:
        src = load_snapshot(pathlib.Path(args.offline))
        slug, ref = repo_slug(src["tree_resp"]["repo"]), src["tree_resp"].get("ref", "HEAD")
    else:
        if not args.repo:
            ap.error("repo is required unless --offline is given")
        slug = repo_slug(args.repo)
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        ref = resolve_commit_sha(slug, args.ref, token)
        src = gather(slug, ref, args.tag, token)

    result = detect(slug, ref, src["tree_resp"], src["readme"], src["readme_name"], extras=src)
    text = json.dumps(result, indent=2)
    if args.json:
        pathlib.Path(args.json).write_text(text)
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
