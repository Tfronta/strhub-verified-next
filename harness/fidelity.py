"""Conservative, read-only comparison with a pinned upstream procedure.

This is a closed substitution profile, not a shell equivalence prover. A
construct we cannot establish is an evaluator limitation; it is never repaired.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import shlex

import datasets as datasets_lib

PROFILE = "strhub-upstream-procedure/1"
TOKEN = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"|<[^<>\n]+>|\[[^\[\]\n]+\]|[^\s'\";&|<>()\[\]]+|[;&|<>()]+")
# --- What an option is for, read from its NAME ------------------------------
# An option name is split into words (`--out-vcf` -> out, vcf; `--outDir` ->
# out, dir) and its role is read from the words, never from a list of
# particular tools' options. The documentation of a repository can state a
# role the name does not show (`--snp-vcf`, `--str-vcf`): `option_roles`
# carries that, and it is used only with a verified citation
# (`documented_option_roles`).
#: Trailing words that qualify the noun of an option without changing it.
_FLAG_QUALIFIERS = {"file", "files", "path", "paths", "fn", "filename", "name", "loc", "location",
                    "json", "tsv", "csv", "txt", "yaml", "yml", "gz"}
_OUTPUT_WORDS = {"out", "output", "outs", "outputs", "outdir", "outfile", "outpath", "outprefix",
                 "outname", "outbase", "prefix"}
#: Leading words of a directory the tool works or writes in.
_WORKDIR_LEADS = {"work", "working", "workdir", "workspace", "tmp", "temp", "tmpdir", "tempdir", "scratch"}
_DIR_WORDS = {"dir", "dirs", "directory", "folder", "path", "root"}
_REGION_WORDS = {"region", "regions", "loci", "locus", "repeat", "repeats", "catalog", "catalogue",
                 "bed", "target", "targets", "interval", "intervals"}
_REFERENCE_WORDS = {"ref", "reference", "fasta", "fa", "fna", "genome"}
_CONFIG_WORDS = {"config", "cfg", "conf", "configuration"}
#: Words that say an option takes no file of that role: a negation
#: (`--exclude-regions`) or a setting about it (`--output-format`, `--min-repeats`).
_NOT_THE_FILE = {"exclude", "excluded", "excl", "skip", "ignore", "blacklist", "mask", "offtarget", "offtargets",
                 "background", "decoy", "negative", "no", "not", "without",
                 "format", "fmt", "type", "mode", "level", "compression", "verbosity", "verbose",
                 "min", "max", "minimum", "maximum", "num", "number", "count", "size", "length", "len",
                 "threshold", "cutoff", "build", "version", "threads", "cores", "jobs"}
_INPUT_LEADS = {"in", "input", "inputs", "read", "reads"}
#: Single-letter options by the near-universal POSIX convention.
_SHORT_ROLES = {"-o": "output", "-r": "reference", "-R": "reference", "-f": "reference", "-g": "reference",
                "-l": "regions", "-c": "config"}
FLAG_ROLES = ("output", "reference", "regions", "config")


def flag_words(flag: str) -> list[str]:
    """The words of an option name: `--out-vcf` -> ["out", "vcf"],
    `--outDir` -> ["out", "dir"], `--working_path` -> ["working", "path"]."""
    body = str(flag or "").split("=", 1)[0].lstrip("-")
    body = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", body)
    return [w for w in re.split(r"[-_.]+", body.lower()) if w]


def flag_role(flag: str, option_roles: dict[str, str] | None = None) -> str | None:
    """`output`, `reference`, `regions`, `config` or None for an option token.
    A role the repository's documentation states for this option
    (`option_roles`, verified by the caller) wins over its name."""
    if not flag or not str(flag).startswith("-") or len(flag) < 2:
        return None
    name = str(flag).split("=", 1)[0]
    documented = (option_roles or {}).get(name.lower())
    if documented in FLAG_ROLES:
        return documented
    if re.fullmatch(r"-[A-Za-z]", name):
        return _SHORT_ROLES.get(name)
    words = flag_words(name)
    if not words or _NOT_THE_FILE & set(words):
        return None
    noun = list(words)
    while len(noun) > 1 and noun[-1] in _FLAG_QUALIFIERS:
        noun.pop()
    head = noun[-1]
    if head in _REGION_WORDS:
        return "regions"
    if head in _REFERENCE_WORDS:
        return "reference"
    if head in _CONFIG_WORDS:
        return "config"
    if words[0] in _INPUT_LEADS:
        return None
    if words[0] in _OUTPUT_WORDS or head in _OUTPUT_WORDS:
        return "output"
    if words[0] in _WORKDIR_LEADS and (len(words) == 1 or words[-1] in _DIR_WORDS):
        return "output"
    return None


#: What a file's own extension says it is, where neither the option's name nor
#: the documentation says: a BED file names regions, a FASTA file the
#: reference genome.
_EXTENSION_ROLES = (
    (re.compile(r"\.bed(?:\.gz)?\Z", re.I), "regions"),
    (re.compile(r"\.(?:fa|fasta|fna)(?:\.gz)?\Z", re.I), "reference"),
)


def value_role(flag: str, value: str, option_roles: dict[str, str] | None = None) -> str | None:
    """The role of the file `value` passed to option `flag`: what the
    documentation or the option's name says (`flag_role`), else what the
    value's extension says. A FASTA after an option that takes reads in any
    format (`-i`, `--input`) stays a read input: FASTA reads are reads."""
    role = flag_role(flag, option_roles)
    if role is not None or not flag or not str(flag).startswith("-"):
        return role
    name = str(flag).split("=", 1)[0]
    if _NOT_THE_FILE & set(flag_words(name)):
        return None
    raw = str(value or "")
    raw = raw[1:-1] if len(raw) > 1 and raw[0] == raw[-1] and raw[0] in "'\"" else raw
    _, inner = _is_wrapped_placeholder(raw)
    for pattern, ext_role in _EXTENSION_ROLES:
        if pattern.search(inner):
            if ext_role == "reference" and _input_flag_kind(name, option_roles=option_roles) == "any":
                return None
            return ext_role
    return None


def output_names_directory(flag: str) -> bool:
    """Whether an output option names a DIRECTORY the tool writes into
    (`--outdir`, `--out-dir`, `--working_path`, `--tmp-dir`) rather than a file
    or a file prefix."""
    words = flag_words(flag)
    if not words:
        return False
    if words[0] in _WORKDIR_LEADS:
        return True
    return words[-1] in {"dir", "dirs", "directory", "folder", "outdir"} or (
        len(words) == 1 and words[0].endswith("dir"))
_SYMBOLIC_PLACEHOLDER = re.compile(
    r"(?:[a-z][A-Za-z0-9]*(?:File|Path|Dir)"
    r"|(?:in(?:put)?|reads?|seq|bam|cram|f(?:ast)?q|vcf|bed|cfg|conf(?:ig)?|data)[_-]?(?:file|path|dir))\Z"
)
_EXCLUDED_INPUT_FLAG_SUFFIX = re.compile(
    r"(?:^|[-_])(?:samps?|samples?|libs?|libraries|sex|cohorts?|groups?|labels?|out(?:put)?|dir|prefix|"
    r"vcf|json|bed|loci|regions?|repeats?|catalog|ref(?:erence)?|fasta|genome|exclude|chroms?|"
    r"threads?|procs?|nprocs|cores?|jobs?|seed|threshold|min|max|no)$",
    re.I,
)
_NON_READ_EXT = re.compile(
    r"\.(?:py|sh|pl|r|rmd|jl|groovy|jar|bed|vcf|bcf|json|tsv|csv|txt|fa|fasta|fna|2bit|"
    r"ini|cfg|conf|config|ya?ml|toml|maf|bin|model|pkl)(?:\.gz)?\Z",
    re.I,
)
#: A part of a placeholder name that names read data: a read-file format, or
#: the generic noun a synopsis uses for it, alone or with `file`/`path`
#: (`bamfile`). Whatever else the name says (`your_reads`, `tu_bam`,
#: `my_sample`, `bam1`) is not read: no word list of any one language decides.
_READ_SLOT_PART = re.compile(r"(?:bams?|crams?|f(?:ast)?qs?|reads?|samples?|inputs?|seqs?|data)(?:files?|paths?)?", re.I)
#: A part that names something other than reads: the reference, an output,
#: the regions.
_NON_READ_PART = re.compile(r"(?:ref(?:erence)?|fasta|genome|out(?:put)?s?|outdir|prefix|bed|loci|catalog)"
                            r"(?:files?|paths?)?", re.I)


def _name_parts(text: str) -> list[str]:
    """`your_reads` -> [your, reads]; `bam1` -> [bam, 1]; `<BAM/CRAM file>` -> [BAM, CRAM, file]."""
    return [p for p in re.split(r"[^A-Za-z0-9]+|(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])", text or "") if p]


def _names_read_data(text: str) -> bool:
    parts = _name_parts(text)
    return (any(_READ_SLOT_PART.fullmatch(p) for p in parts)
            or (bool(parts) and parts[0].lower() == "in" and len(parts) > 1))


def _names_non_read(text: str) -> bool:
    return any(_NON_READ_PART.fullmatch(p) for p in _name_parts(text))


def _generic_read_placeholder(token: str) -> bool:
    """A bare positional token shaped as a fill-in name for read data: an
    extension-less identifier of two or more parts, or one word joined to
    `file`/`path` (`bamfile`), with a part naming read data and none naming
    the reference, an output or the regions."""
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", token or ""):
        return False
    if len(_name_parts(token)) < 2 and not re.fullmatch(r"[A-Za-z]+(?:files?|paths?)", token, re.I):
        return False
    return _names_read_data(token) and not _names_non_read(token)
_NON_READ_POS_TAIL = re.compile(
    r"(?:^|[_-])(?:out(?:put)?|dir|prefix|ref(?:erence)?|fasta|genome|bed|loci|catalog|vcf|cfg|conf(?:ig)?)\d*\Z",
    re.I,
)
READ_PATH = re.compile(r"[\w./-]+\.(?:bam|cram|f(?:ast)?q)(?:\.gz)?\Z", re.I)
#: A reference genome is a public, standard file the documentation names and no
#: repository ships. When the registered dataset is aligned to one, the token
#: that names it becomes that genome's read-only mount: after an option whose
#: role is `reference` (`flag_role`), or anywhere when the file is called
#: hg38/GRCh38.
REFERENCE_PATH = re.compile(r"[\w./-]+\.(?:fa|fasta|fna)\Z", re.I)
REFERENCE_OTHER_FORM = re.compile(r"[\w./-]+\.(?:(?:fa|fasta|fna)\.(?:gz|bgz)|2bit)\Z", re.I)
HG38_NAME = re.compile(r"(?:hg38|grch38)", re.I)
#: A name of a human reference assembly other than hg38/GRCh38.
OTHER_ASSEMBLY = re.compile(r"(?:hg19|grch37|b37|hs37d5|ncbi37|hg18|ncbi36|t2t|chm13)(?![a-z0-9])", re.I)
ASSEMBLY_LIMITATION = "the command names a different assembly from the registered hg38 dataset"


def example_data_left(command: str, option_roles: dict[str, str] | None = None) -> list[str]:
    """The genome and regions files a command still reads from its own example
    (not a `/data/` mount, not something it writes). Read files are left to the
    caller, which binds the sample or refuses the plan."""
    try:
        toks = tokens(command)
    except ValueError:
        return []
    left = []
    for i, raw in enumerate(toks[1:], 1):
        val = raw[1:-1] if len(raw) > 1 and raw[0] == raw[-1] and raw[0] in "'\"" else raw
        if val.startswith(("-", "/data/")) or READ_PATH.fullmatch(val):
            continue
        role = value_role(toks[i - 1], val, option_roles)
        if role == "output":
            continue
        if (REFERENCE_PATH.fullmatch(val) or REFERENCE_OTHER_FORM.fullmatch(val)
                or (role in ("reference", "regions") and REGION_PATH.fullmatch(val))):
            left.append(val)
    return left


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


_STANDALONE_BACKTICK = re.compile(r"^`{1,3}([^`\s][^`]*\s[^`]*)`{1,3}$")


def _clean_doc_line(raw: str) -> str:
    """Strip single-line inline-code backticks, shell `$ `, and `USAGE:` prefix."""
    line = raw.strip()
    m_bt = _STANDALONE_BACKTICK.match(line)
    if m_bt:
        line = m_bt.group(1).strip()
    return re.sub(r"^(?:\$\s+|usage:\s*)", "", line, flags=re.I)


def literal_lines(text: str) -> list[tuple[int, str]]:
    """Only explicit unquoted shell continuations, never inferred flag lines."""
    result = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = _clean_doc_line(raw)
        if result and result[-1][1].endswith("\\") and all(result[-1][1].count(q) % 2 == 0 for q in "'\""):
            start, previous = result.pop()
            result.append((start, previous[:-1].rstrip() + " " + line))
        else:
            result.append((number, line))
    return result


CONTINUATION = re.compile(r"^[ \t]+--?[A-Za-z]")


def continued_lines(text: str) -> list[tuple[int, int, str]]:
    """Commands a document writes over several lines without a backslash: a
    line followed by indented lines that each begin with an option.

        ./tool --bams   sample.bam
               --fasta  genome.fa

    is one command, read the way its reader reads it. (start, end, command),
    the continuation lines joined by one space with their indentation
    dropped. A following line that does not begin with an option is not
    joined, so two commands are never read as one."""
    rows = text.splitlines()
    out = []
    for i, raw in enumerate(rows):
        if CONTINUATION.match(raw) or not raw.strip():
            continue
        j = i + 1
        while j < len(rows) and CONTINUATION.match(rows[j]):
            j += 1
        if j > i + 1:
            head = _clean_doc_line(raw)
            out.append((i + 1, j, " ".join([head] + [r.strip() for r in rows[i + 1:j]])))
    return out


def tokens(command: str) -> list[str]:
    matches = list(TOKEN.finditer(command))
    end = 0
    for m in matches:
        if command[end:m.start()].strip():
            raise ValueError("unrecognized shell quoting")
        end = m.end()
    if command[end:].strip():
        raise ValueError("unrecognized shell quoting")
    return [m.group() for m in matches]


REGION_PATH = re.compile(r"[\w./-]+\.(?:bed|json|tsv|txt)(?:\.gz)?\Z", re.I)


def _is_wrapped_placeholder(val: str) -> tuple[bool, str]:
    if val.startswith("<") and val.endswith(">") and len(val) > 2:
        return True, val[1:-1].strip()
    if val.startswith("[") and val.endswith("]") and len(val) > 2 and not val[1:].lstrip().startswith("-"):
        return True, val[1:-1].strip()
    return False, val


def _input_flag_kind(flag: str, *, strict_only: bool = False,
                     option_roles: dict[str, str] | None = None) -> str | None:
    if not flag.startswith("-"):
        return None
    low = flag.lower()
    if flag_role(flag, option_roles) is not None:
        return None
    if strict_only:
        if low in {"--bam", "--bams", "-b"}:
            return "bam"
        if low == "--fastq":
            return "fastq"
        if low in {"--in", "--input", "--reads", "-i"}:
            return "any"
        return None
    if len(low) == 2 and low[0] == "-" and low[1] != "-":
        if low == "-b":
            return "bam"
        if low == "-i":
            return "any"
        return None
    body = low.lstrip("-")
    if _EXCLUDED_INPUT_FLAG_SUFFIX.search(body) and body not in ("in", "input", "inputs", "read", "reads"):
        return None
    if re.search(r"(?:^|[-_])bams?(?:[-_]?(?:files?|paths?|inputs?|lists?|\d+))?$", body, re.I) or re.search(r"bam[-_]?file$", body, re.I):
        return "bam"
    if re.search(r"(?:^|[-_])crams?(?:[-_]?(?:files?|paths?|inputs?))?$", body, re.I):
        return "cram"
    if re.search(r"(?:^|[-_])f(?:ast)?qs?\d?(?:[-_]?(?:files?|paths?|inputs?))?$", body, re.I) or re.search(r"f(?:ast)?q[-_]?file$", body, re.I):
        return "fastq"
    if re.search(r"(?:^|[-_])(?:in(?:put)?s?|reads?\d?)(?:[-_]?(?:files?|paths?))?$", body, re.I):
        return "any"
    return None


def _read_kind(path: str) -> str:
    if re.search(r"\.f(?:ast)?q(?:\.gz)?$", path, re.I):
        return "fastq"
    if re.search(r"\.cram(?:\.gz)?$", path, re.I):
        return "cram"
    return "bam"


def _implied_item_kind(item: str, ds_kind: str | None) -> tuple[str | None, bool | None]:
    """Return `(implied_kind, is_gz)` when `item` names a specific read format, else `(None, None)`."""
    _, inner = _is_wrapped_placeholder(item)
    if READ_PATH.fullmatch(inner):
        return _read_kind(inner), inner.lower().endswith(".gz")
    kinds: list[str] = []
    if re.search(r"(?:^|[^a-z])bams?(?:\d+|[_-]|\b|file|path)", inner, re.I):
        kinds.append("bam")
    if re.search(r"(?:^|[^a-z])crams?(?:\d+|[_-]|\b|file|path)", inner, re.I):
        kinds.append("cram")
    if re.search(r"(?:^|[^a-z])f(?:ast)?q(?:\d+|[_-]|\b|file|path)", inner, re.I):
        kinds.append("fastq")
    if kinds:
        if ds_kind and ds_kind in kinds:
            return ds_kind, False
        return kinds[0], False
    return None, None


#: Limitation recorded when a command names the two mate files of one
#: paired-end sample. They are one sample, never a list of samples to reduce.
MATES_LIMITATION = ("paired-end mate files of one sample (read 1 / read 2) cannot be mapped "
                    "to the single registered sample; mates are never collapsed")
#: Limitation recorded when a command names distinct relational/comparative
#: sample roles (case/control, tumor/normal, trio) rather than a homogeneous list.
DISTINCT_ROLE_LIMITATION = ("distinct sample roles (such as case/control, tumor/normal, or trio inputs) "
                            "cannot be collapsed to a single sample")
_RELATIONAL_SAMPLE_ROLES = frozenset({
    "case", "cases", "control", "controls", "ctrl",
    "tumor", "tumour", "normal", "norm", "germline", "somatic",
    "mother", "mom", "maternal", "father", "dad", "paternal",
    "child", "proband", "offspring", "son", "daughter",
    "treated", "untreated", "baseline", "before", "after",
    "donor", "recipient", "affected", "unaffected", "carrier", "wildtype",
})
_COMPARATIVE_SUBCOMMANDS = frozenset({
    "compare", "comparison", "diff", "differential",
    "trio", "somatic", "case-control", "case_control", "versus", "vs",
})
#: A comma list beside a reduced sample list, of the same length, that no
#: document aligns 1-to-1 with the input samples (`--chroms chr1,chr2`).
UNDOCUMENTED_PARALLEL_LIMITATION = ("a parallel comma-separated list has no documented 1-to-1 alignment "
                                    "with the input samples, so it is not reduced with them")
#: Provenance wording for each documented parallel-list role.
PARALLEL_LIST_BASIS = {
    "sample_list": "documented sample list aligned 1-to-1 with the input read files",
    "library_list": "documented library list aligned 1-to-1 with the input read files",
    "parallel_list": "documented list aligned 1-to-1 with the input read files",
}


def _bare_item_name(item: str) -> str:
    value = item.strip("'\"")
    _, inner = _is_wrapped_placeholder(value)
    return pathlib.PurePosixPath(inner).name


def are_paired_mates(first: str, second: str) -> bool:
    """Whether two read items name the two mate files of ONE paired-end sample:
    names identical except for a single standalone mate index `1` <-> `2`
    (`x_R1_001.fastq.gz`/`x_R2_001.fastq.gz`, `x_1.fq`/`x_2.fq`,
    `x.1.fastq`/`x.2.fastq`, `<reads1>`/`<reads2>`). The index must not be part
    of a longer number (`s11`/`s12` are not mates)."""
    a, b = _bare_item_name(first), _bare_item_name(second)
    if len(a) != len(b) or a == b:
        return False
    diffs = [k for k, (x, y) in enumerate(zip(a, b)) if x != y]
    if len(diffs) != 1:
        return False
    k = diffs[0]
    if {a[k], b[k]} != {"1", "2"}:
        return False
    left = a[k - 1] if k else ""
    right = a[k + 1] if k + 1 < len(a) else ""
    return not (left.isdigit() or right.isdigit())


def has_paired_mates(items) -> bool:
    """True when any two read items of `items` are paired-end mates. Aligned
    containers (BAM/CRAM) keep both mates of a pair in one file, so `s1.bam`
    and `s2.bam` are two samples; every other read item (FASTQ, or a
    placeholder that names no format) is checked."""
    cands = [it for it in items if _implied_item_kind(it, None)[0] not in ("bam", "cram")]
    return any(are_paired_mates(x, y) for idx, x in enumerate(cands) for y in cands[idx + 1:])


def has_distinct_sample_roles(items) -> bool:
    """True when `items` carry two or more distinct relational/comparative sample
    role names (`case.bam` vs `control.bam`, `tumor.bam` vs `normal.bam`,
    `mother.bam`/`father.bam`/`proband.bam`), which are never interchangeable
    with a single sample."""
    roles_seen: set[str] = set()
    for it in items or ():
        stem = pathlib.PurePosixPath(_bare_item_name(str(it))).stem
        stem = re.sub(r"\.(?:bam|cram|f(?:ast)?q)$", "", stem, flags=re.I)
        for part in _name_parts(stem):
            low = part.lower()
            if low in _RELATIONAL_SAMPLE_ROLES:
                roles_seen.add(low)
    return len(roles_seen) >= 2


def has_comparative_structure(command: str, option_roles: dict[str, str] | None = None) -> bool:
    """True when `command` structurally expresses a multi-role comparison rather
    than a single-sample or homogeneous variadic call:
      1. Subcommand word is a comparative mode (`compare`, `diff`, `trio`, `somatic`)
         alongside >= 2 read tokens; or
      2. Read files are supplied under >= 2 distinct option flags whose names
         are not paired-end mates (e.g. `--case case.bam --control control.bam`)."""
    try:
        toks = tokens(command)
    except ValueError:
        return False
    if len(toks) < 3:
        return False
    strip_q = lambda s: s[1:-1] if len(s) > 1 and s[0] == s[-1] and s[0] in "'\"" else s

    read_entries: list[tuple[str, str]] = []
    for idx in range(1, len(toks)):
        val = strip_q(toks[idx])
        prev = toks[idx - 1]
        if val.startswith("-") and "=" in val:
            k, v = val.split("=", 1)
            v_clean = strip_q(v)
            if flag_role(k, option_roles) != "output":
                for part in v_clean.split(","):
                    if READ_PATH.fullmatch(part):
                        read_entries.append((k.lower(), part))
            continue
        if val.startswith("-") or flag_role(prev, option_roles) == "output" or prev in (">", ">>", "2>"):
            continue
        for part in val.split(","):
            if READ_PATH.fullmatch(part):
                read_entries.append((prev.lower() if prev.startswith("-") else "", part))

    if len(read_entries) < 2:
        return False
    all_vals = [v for _, v in read_entries]
    if has_distinct_sample_roles(all_vals):
        return True
    distinct_flags = [f for f, _ in read_entries if f]
    if len(set(distinct_flags)) >= 2 and not has_paired_mates(all_vals):
        return True

    sub_idx = 1
    first_arg = strip_q(toks[1])
    if re.search(r"\.(?:py|sh|pl|r|jar)\Z", first_arg, re.I) and len(toks) > 2:
        sub_idx = 2
    sub_tok = strip_q(toks[sub_idx])
    if not sub_tok.startswith("-") and not READ_PATH.fullmatch(sub_tok):
        sub_low = sub_tok.lower()
        if sub_low in _COMPARATIVE_SUBCOMMANDS or any(p.lower() in _COMPARATIVE_SUBCOMMANDS for p in _name_parts(sub_low)):
            return True
    return False


def _in_tree(path: str, tree_set: set[str]) -> bool:
    """Whether `path` names a file or directory present in the commit's `tree_set`."""
    clean = str(path or "").lstrip("./").rstrip("/")
    if not clean or not tree_set:
        return False
    prefix = clean + "/"
    return clean in tree_set or any(p.startswith(prefix) for p in tree_set)


def _is_user_read_slot_item(item: str, tree_set: set[str], *, after_input_flag: bool, strict_only: bool = False) -> bool:
    if not item or item.startswith(("-", "/data/")) or item in (">", ">>", "2>", "|", "&&", ";"):
        return False
    if re.fullmatch(r"\d+(?:\.\d+)?", item):
        return False
    wrapped, inner = _is_wrapped_placeholder(item)
    clean = inner.lstrip("./")
    if strict_only:
        if not after_input_flag:
            return False
        if item.startswith("["):
            return False
        return bool(READ_PATH.fullmatch(item) or (item.startswith("<") and item.endswith(">") and re.search(r"bam|cram|fastq|reads|input", item, re.I)))
    if after_input_flag:
        if READ_PATH.fullmatch(inner):
            return True
        if wrapped:
            return not _names_non_read(inner)
        if _in_tree(clean, tree_set) or _NON_READ_EXT.search(inner):
            return False
        return bool(re.fullmatch(r"[\w./-]+", inner))
    # Positional slot: must NOT exist in `tree_paths` of the commit.
    if _in_tree(clean, tree_set) or _NON_READ_EXT.search(inner):
        return False
    if READ_PATH.fullmatch(inner):
        return True
    if wrapped:
        return _names_read_data(inner) and not _names_non_read(inner)
    if "." not in pathlib.PurePosixPath(inner).name and not _NON_READ_POS_TAIL.search(inner):
        return _generic_read_placeholder(inner)
    return False


def unresolved_placeholders(command: str, tree_paths=None,
                            option_roles: dict[str, str] | None = None) -> list[str]:
    """The fill-in values a command still carries, as written: a wrapped
    template (`<sample.bam>`, `[options]`), a `path/to/...` path, a value
    after a configuration option that names no file in the commit, or a
    symbolic name (`settingsFile`, `inputPath`). One criterion for every level:
    a command that carries one is never run, since running it would only
    report that value missing. An unparseable command is returned whole."""
    found = [m.group() for m in re.finditer(r"<[^<>]+>|(?<!\w)path/to/\S+", command, re.I)]
    found += [m.group() for m in re.finditer(r"\[[^\[\]\n]+\]", command)]
    if found:
        return list(dict.fromkeys(found))
    tree_set = {p.lstrip("./") for p in (tree_paths or ())}
    try:
        rew_toks = tokens(command)
    except ValueError:
        return [command]
    out: list[str] = []
    for idx, raw_tok in enumerate(rew_toks):
        if idx == 0:
            continue
        if idx == 1 and not raw_tok.startswith("-") and idx + 1 < len(rew_toks) and rew_toks[idx + 1].startswith("-"):
            continue
        val = raw_tok[1:-1] if len(raw_tok) > 1 and raw_tok[0] == raw_tok[-1] and raw_tok[0] in "'\"" else raw_tok
        prev = rew_toks[idx - 1]
        if (flag_role(prev, option_roles) == "output" or prev in (">", ">>", "2>", "|", "&&", ";")
                or val in (">", ">>", "2>", "|", "&&", ";")
                or val.startswith(("-", "/data/"))
                or re.fullmatch(r"\d+(?:\.\d+)?", val)):
            continue
        if _in_tree(val, tree_set):
            continue
        if "." not in pathlib.PurePosixPath(val).name:
            if flag_role(prev, option_roles) == "config" or _SYMBOLIC_PLACEHOLDER.fullmatch(val):
                out.append(val)
    return list(dict.fromkeys(out))


def _has_unresolved_placeholder(rewritten: str, tree_paths=None,
                                option_roles: dict[str, str] | None = None) -> bool:
    return bool(unresolved_placeholders(rewritten, tree_paths=tree_paths, option_roles=option_roles))


def rewrite(command: str, input_type: str | None, regions: str | None = None, one_sample: bool = False,
            *, tree_paths=None, paired_roles: dict[str, str] | None = None,
            strict_only: bool = False, option_roles: dict[str, str] | None = None,
            example_assembly: bool = False) -> dict:
    """Only standalone read paths, the reference genome the registered dataset
    is aligned to, and explicit output placeholders.

    A command that names another assembly than the registered hg38 dataset's
    is refused whole. `example_assembly` (Level 2 only, when the documentation
    also states hg38) treats the files named for that other assembly as the
    example's own data: they are replaced like any other example file, and the
    command is still refused if, after the replacement, anything but a read
    file names the other assembly or an example genome or regions file is left
    (reads, genome and regions must all come from one assembly).

    No executable changes, defaults, config selection, region conversion,
    synopsis expansion, shell-variable filling or mkdir. A documented list of
    samples is reduced to the one registered sample only when the caller says
    so (`one_sample`, which `rewrite_for` grants only with documentary
    backing), and a parallel list is reduced with it only when `paired_roles`
    names it. Paired-end mates are never reduced. What an option is for is
    read from its name (`flag_role`), or from `option_roles`, the roles the
    repository documents (verified by `documented_option_roles`). The original
    quoting, operators and whitespace are otherwise preserved.
    """
    result = {"profile": PROFILE, "cited": command, "command": command,
              "substitutions": [], "read_bindings": [], "limitations": []}
    if (re.search(r"[$`#\\\n\r*?{}]", command) or re.search(r"\[\s*--?", command)
            or re.search(r"\.\.\.|…", command)):
        result["limitations"].append("shell expansion or synopsis is outside the substitution profile")
        return result
    try:
        toks = tokens(command)
    except ValueError as exc:
        result["limitations"].append(str(exc))
        return result
    ds = datasets_lib.resolve(input_type) if input_type else None
    canonical = (ds or {}).get("canonical_input")
    reference_mount = ((ds or {}).get("reference_genome") or {}).get("mount_path")
    reference_used = False
    # The regions file a preparation named: the dataset's own loci, in the
    # layout the tool reads, mounted beside the sample. Never without one.
    norm_regions = datasets_lib.normalize_region_layout(regions)
    regions_source = datasets_lib.resolve_region_source((ds or {}).get("regions"), norm_regions)
    regions_mount = ("/data/in/regions" + pathlib.PurePosixPath(regions_source).suffix) if regions_source else None
    regions_used = False
    other_assembly = (ds or {}).get("reference") == "hg38" and bool(OTHER_ASSEMBLY.search(command))
    if other_assembly and not example_assembly:
        result["limitations"].append(ASSEMBLY_LIMITATION)
        return result
    ds_kind = _read_kind(canonical) if canonical else None
    ds_gz = canonical.endswith(".gz") if canonical else False
    tree_set = {p.lstrip("./") for p in (tree_paths or ())}
    comparative_cmd = has_comparative_structure(command, option_roles)
    eff_one_sample = bool(one_sample and not comparative_cmd)

    def _item_compatible(item: str, flag_kind: str | None = None) -> bool:
        if not canonical or not ds_kind:
            return False
        if flag_kind in ("bam", "cram", "fastq") and flag_kind != ds_kind:
            return False
        imp_kind, imp_gz = _implied_item_kind(item, ds_kind)
        if imp_kind is not None and imp_kind != ds_kind:
            return False
        if imp_gz is not None and imp_gz != ds_gz:
            return False
        return True

    tok_matches = list(TOKEN.finditer(command))

    def _whole_arg(m: re.Match[str]) -> bool:
        return not (
            (m.start() and not command[m.start() - 1].isspace())
            or (m.end() < len(command) and not command[m.end()].isspace())
        )

    def _strip_quotes(raw_s: str) -> str:
        return raw_s[1:-1] if len(raw_s) > 1 and raw_s[0] == raw_s[-1] and raw_s[0] in "'\"" else raw_s

    read_flag_in_command = any(
        t.startswith("-") and _input_flag_kind(t.split("=", 1)[0], strict_only=strict_only,
                                               option_roles=option_roles) is not None
        for t in toks[1:])
    has_explicit_read_arg = any(
        idx_t > 0
        and READ_PATH.fullmatch(_strip_quotes(t.split("=", 1)[-1] if t.startswith("-") and "=" in t else t))
        and value_role(
            t.split("=", 1)[0] if t.startswith("-") and "=" in t else toks[idx_t - 1],
            _strip_quotes(t.split("=", 1)[-1] if t.startswith("-") and "=" in t else t),
            option_roles,
        ) is None
        for idx_t, t in enumerate(toks)
        if not (t.startswith("-") and "=" not in t)
    )

    def _slot_flag_info(idx: int, val: str) -> tuple[bool, str | None, bool]:
        """Return `(after_input_flag, flag_kind, is_positional_slot)` for token `idx`."""
        if idx == 0:
            return False, None, False
        prev = toks[idx - 1]
        fk = _input_flag_kind(prev, strict_only=strict_only, option_roles=option_roles)
        # A value whose extension names another role (`-b regions.bed`) is
        # not read data, whatever the option is usually for.
        if fk is not None and value_role(prev, val, option_roles) is None:
            if prev.lower() == "-b" and has_explicit_read_arg:
                _, inner_val = _is_wrapped_placeholder(val)
                if not READ_PATH.fullmatch(inner_val) and not any(
                    re.fullmatch(r"(?:bam|cram)s?", p, re.I) for p in _name_parts(inner_val)
                ):
                    return False, None, False
            return True, fk, False
        if prev.startswith("-") or prev in (">", ">>", "2>"):
            return False, None, False
        if strict_only:
            return False, None, False
        if not val.startswith(("<", "[")) and idx + 1 < len(toks) and toks[idx + 1].startswith("-"):
            is_subcmd_pos = idx == 1 or (
                idx == 2 and re.search(r"\.(?:py|sh|pl|r|jar)\Z", _strip_quotes(toks[1]), re.I)
            )
            # A word where a subcommand goes is the subcommand, unless it is
            # the command's only read input (`./caller your_reads -o out`);
            # `pipeline.py from_bam --bam x.bam` already reads through `--bam`.
            if is_subcmd_pos and not READ_PATH.fullmatch(val) and (
                    read_flag_in_command or not _generic_read_placeholder(val)):
                return False, None, False
        return False, None, True

    # Pre-detect multi-sample read cardinality N >= 2 (comma-separated OR contiguous space-separated).
    collapsed_list_len: int | None = None
    space_multi_span: tuple[int, int] | None = None  # (start_idx, end_idx_inclusive)
    if eff_one_sample and canonical:
        # 1) Comma-separated read list (`bam1,bam2` or `--bams=s1.bam,s2.bam`)
        comma_lens: list[int] = []
        for idx, m in enumerate(tok_matches):
            if idx == 0 or not _whole_arg(m):
                continue
            val_tok = _strip_quotes(m.group())
            eq_fk = None
            rhs_val = val_tok
            if val_tok.startswith("-") and "=" in val_tok and not strict_only:
                lhs, rhs = val_tok.split("=", 1)
                eq_fk = _input_flag_kind(lhs, strict_only=False, option_roles=option_roles)
                rhs_val = _strip_quotes(rhs)
            after_in, fk, is_pos = _slot_flag_info(idx, val_tok)
            if eq_fk is not None:
                after_in, fk = True, eq_fk
            if (after_in or is_pos) and "," in rhs_val:
                parts = rhs_val.split(",")
                if (len(parts) >= 2
                        and all(_is_user_read_slot_item(p, tree_set, after_input_flag=after_in, strict_only=strict_only) for p in parts)
                        and _item_compatible(parts[0], fk)
                        and not has_paired_mates(parts)
                        and not has_distinct_sample_roles(parts)):
                    comma_lens.append(len(parts))
        if len(comma_lens) == 1:
            collapsed_list_len = comma_lens[0]
        elif not comma_lens:
            # 2) Contiguous space-separated read arguments (`s1.bam s2.bam [s3.bam]`)
            cand_indices: list[int] = []
            for idx, m in enumerate(tok_matches):
                if idx == 0 or not _whole_arg(m):
                    continue
                val_tok = _strip_quotes(m.group())
                if "," in val_tok or val_tok.startswith(("-", "/data/")):
                    continue
                after_in, fk, is_pos = _slot_flag_info(idx, val_tok)
                if (after_in or is_pos) and _is_user_read_slot_item(
                    val_tok, tree_set, after_input_flag=after_in, strict_only=strict_only
                ) and _item_compatible(val_tok, fk):
                    if not _in_tree(val_tok, tree_set):
                        cand_indices.append(idx)
            cand_values = [_strip_quotes(tok_matches[k].group()) for k in cand_indices]
            if (len(cand_indices) >= 2
                    and cand_indices == list(range(cand_indices[0], cand_indices[0] + len(cand_indices)))
                    and not has_paired_mates(cand_values)
                    and not has_distinct_sample_roles(cand_values)):
                space_multi_span = (cand_indices[0], cand_indices[-1])
                collapsed_list_len = len(cand_indices)

    changes = []
    i = 0
    while i < len(tok_matches):
        m = tok_matches[i]
        raw = m.group()
        if not _whole_arg(m):
            i += 1
            continue
        if space_multi_span and i == space_multi_span[0]:
            end_i = space_multi_span[1]
            end_m = tok_matches[end_i]
            orig_span = command[m.start():end_m.end()]
            target = f"/data/in/{canonical}"
            changes.append((m.start(), end_m.end(), target))
            result["read_bindings"].append({"token": i, "original": orig_span, "target": target})
            result["substitutions"].append({
                "token": i,
                "original": orig_span,
                "replacement": target,
                "role": "read_path",
                "basis": "declared dataset mount",
                "cardinality": {"from": end_i - i + 1, "to": 1},
            })
            i = end_i + 1
            continue

        value = _strip_quotes(raw)
        previous = toks[i - 1] if i else ""
        prev_role = value_role(previous, value, option_roles) if i else None
        target, role, card = None, None, None
        wrapped, inner = _is_wrapped_placeholder(value)
        after_in, fk, is_pos = _slot_flag_info(i, value)

        # Support `--flag=value` syntax in universal mode
        if i and value.startswith("-") and "=" in value and not strict_only:
            lhs, rhs = value.split("=", 1)
            rq = rhs[0] if len(rhs) > 1 and rhs[0] == rhs[-1] and rhs[0] in "'\"" else ""
            rval = rhs[1:-1] if rq else rhs
            eq_fk = _input_flag_kind(lhs, strict_only=False, option_roles=option_roles)
            if eq_fk is not None and canonical:
                if "," in rval and has_paired_mates(rval.split(",")):
                    result["limitations"].append(MATES_LIMITATION)
                elif "," in rval and (has_distinct_sample_roles(rval.split(",")) or comparative_cmd):
                    result["limitations"].append(DISTINCT_ROLE_LIMITATION)
                elif "," in rval:
                    parts = rval.split(",")
                    if eff_one_sample and len(parts) >= 2 and all(
                        _is_user_read_slot_item(p, tree_set, after_input_flag=True) for p in parts
                    ):
                        if _item_compatible(parts[0], eq_fk):
                            new_r = f"/data/in/{canonical}"
                            rebuilt = f"{lhs}={rq}{new_r}{rq}" if rq else f"{lhs}={new_r}"
                            repl_eq = raw[0] + rebuilt + raw[-1] if raw[0] in "'\"" else rebuilt
                            changes.append((m.start(), m.end(), repl_eq))
                            result["read_bindings"].append({"token": i, "original": raw, "target": new_r})
                            result["substitutions"].append({
                                "token": i,
                                "original": rval,
                                "replacement": new_r,
                                "role": "read_path",
                                "basis": "declared dataset mount",
                                "cardinality": {"from": len(parts), "to": 1},
                            })
                        else:
                            result["limitations"].append("the declared sample does not have the documented read-file kind")
                    else:
                        result["limitations"].append("input list cardinality is not changed to fit one available sample")
                elif _is_user_read_slot_item(rval, tree_set, after_input_flag=True):
                    if _item_compatible(rval, eq_fk):
                        new_r = f"/data/in/{canonical}"
                        rebuilt = f"{lhs}={rq}{new_r}{rq}" if rq else f"{lhs}={new_r}"
                        repl_eq = raw[0] + rebuilt + raw[-1] if raw[0] in "'\"" else rebuilt
                        changes.append((m.start(), m.end(), repl_eq))
                        result["read_bindings"].append({"token": i, "original": raw, "target": new_r})
                        result["substitutions"].append({
                            "token": i,
                            "original": rval,
                            "replacement": new_r,
                            "role": "read_path",
                            "basis": "declared dataset mount",
                        })
                    else:
                        result["limitations"].append("the declared sample does not have the documented read-file kind")
                i += 1
                continue
            elif (eff_one_sample and collapsed_list_len and "," in rval
                  and flag_role(lhs, option_roles) not in ("output", "regions", "reference")):
                parts = rval.split(",")
                p_role = (paired_roles or {}).get(lhs.lower())
                if len(parts) == collapsed_list_len and all(re.fullmatch(r"[\w.-]+", p) for p in parts) and p_role:
                    rebuilt = f"{lhs}={rq}{parts[0]}{rq}" if rq else f"{lhs}={parts[0]}"
                    repl_eq = raw[0] + rebuilt + raw[-1] if raw[0] in "'\"" else rebuilt
                    changes.append((m.start(), m.end(), repl_eq))
                    result["substitutions"].append({
                        "token": i,
                        "original": rval,
                        "replacement": parts[0],
                        "role": p_role,
                        "basis": PARALLEL_LIST_BASIS.get(p_role, PARALLEL_LIST_BASIS["parallel_list"]),
                        "cardinality": {"from": len(parts), "to": 1},
                    })
                elif len(parts) == collapsed_list_len:
                    result["limitations"].append(UNDOCUMENTED_PARALLEL_LIMITATION)
                elif len(parts) >= 2:
                    result["limitations"].append("parallel comma-separated list cardinality does not match the input sample list")
                i += 1
                continue

        if (after_in or is_pos) and canonical and "," not in value and _is_user_read_slot_item(
            value, tree_set, after_input_flag=after_in, strict_only=strict_only
        ):
            if _item_compatible(value, fk):
                target, role = f"/data/in/{canonical}", "read_path"
            else:
                result["limitations"].append("the declared sample does not have the documented read-file kind")
        elif (after_in or is_pos) and "," in value and canonical:
            parts = value.split(",")
            read_list = len(parts) >= 2 and all(
                _is_user_read_slot_item(part, tree_set, after_input_flag=after_in, strict_only=strict_only)
                for part in parts
            )
            if read_list and has_paired_mates(parts):
                result["limitations"].append(MATES_LIMITATION)
            elif read_list and (has_distinct_sample_roles(parts) or comparative_cmd):
                result["limitations"].append(DISTINCT_ROLE_LIMITATION)
            elif eff_one_sample and read_list:
                if _item_compatible(parts[0], fk):
                    target, role = f"/data/in/{canonical}", "read_path"
                    card = {"from": len(parts), "to": 1}
                else:
                    result["limitations"].append("the declared sample does not have the documented read-file kind")
            elif after_in or read_list:
                result["limitations"].append("input list cardinality is not changed to fit one available sample")
        elif (eff_one_sample and collapsed_list_len and previous.startswith("-")
              and _input_flag_kind(previous, strict_only=strict_only, option_roles=option_roles) is None
              and prev_role not in ("output", "regions", "reference")
              and "," in value):
            parts = value.split(",")
            p_role = (paired_roles or {}).get(previous.lower())
            if len(parts) == collapsed_list_len and all(re.fullmatch(r"[\w.-]+", part) for part in parts) and p_role:
                target = parts[0]
                role = p_role
                card = {"from": len(parts), "to": 1}
            elif len(parts) == collapsed_list_len:
                result["limitations"].append(UNDOCUMENTED_PARALLEL_LIMITATION)
            elif len(parts) >= 2:
                result["limitations"].append("parallel comma-separated list cardinality does not match the input sample list")
        elif regions_mount and prev_role == "regions" and (REGION_PATH.fullmatch(value) or wrapped) \
                and not _in_tree(value, tree_set) and not value.startswith("/data/"):
            target, role = regions_mount, "regions_path"
            regions_used = True
        elif prev_role == "output" and wrapped:
            # The option writes; what its placeholder is called does not matter.
            target, role = "sample", "output_placeholder"
        elif ds and i and prev_role != "output" and not value.startswith("/data/") and (
                (prev_role == "reference" and (REFERENCE_PATH.fullmatch(value) or REFERENCE_OTHER_FORM.fullmatch(value)
                                                  or (wrapped and re.search(r"reference|ref|genome|fasta|\.fa\b", inner, re.I))))
                or ((REFERENCE_PATH.fullmatch(value) or REFERENCE_OTHER_FORM.fullmatch(value))
                    and HG38_NAME.search(value.rsplit("/", 1)[-1]))):
            if not reference_mount:
                result["limitations"].append("the command reads a reference genome and none is registered for the declared dataset")
            elif REFERENCE_OTHER_FORM.fullmatch(value):
                result["limitations"].append("the command reads the reference genome in a form STRhub does not mount (it mounts an uncompressed FASTA with its .fai index)")
            else:
                target, role = reference_mount, "reference_path"
                reference_used = True
        elif ds and i and prev_role != "output" and READ_PATH.fullmatch(value) and value != f"/data/in/{canonical}":
            # Reached when `strict_only=True` or when a read path sits after a non-input flag
            # or uses a different format from the mounted sample.
            if not strict_only and _read_kind(value) != ds_kind:
                result["limitations"].append("the declared sample does not have the documented read-file kind")
            else:
                result["limitations"].append("a read-file argument is outside the closed input substitution table")
        if target and role == "read_path":
            result["read_bindings"].append({"token": i, "original": raw, "target": target})
        if target and target != value:
            replacement = raw[0] + target + raw[-1] if raw[0] in "'\"" else target
            changes.append((m.start(), m.end(), replacement))
            sub_entry = {
                "token": i,
                "original": raw,
                "replacement": replacement,
                "role": role,
                "basis": {
                    "output_placeholder": "explicit output-path placeholder",
                    "reference_path": "registered reference genome mount",
                    "regions_path": f"registered regions file ({norm_regions})",
                    **PARALLEL_LIST_BASIS,
                }.get(role, "declared dataset mount"),
            }
            if card:
                sub_entry["cardinality"] = card
            result["substitutions"].append(sub_entry)
        i += 1
    if len(result["read_bindings"]) > 1:
        bound = [_strip_quotes(s["original"]) for s in result["substitutions"] if s.get("role") == "read_path"]
        result["limitations"].append(
            MATES_LIMITATION if has_paired_mates(bound)
            else "multiple read inputs cannot be mapped to a single shared sample"
        )
        return result
    if any("cardinality does not match" in lim or "read-file kind" in lim
           or lim in (MATES_LIMITATION, DISTINCT_ROLE_LIMITATION, UNDOCUMENTED_PARALLEL_LIMITATION)
           for lim in result["limitations"]):
        return result
    rewritten = command
    for start, end, value in reversed(changes):
        rewritten = rewritten[:start] + value + rewritten[end:]
    if other_assembly and (
            any(OTHER_ASSEMBLY.search(t) for t in tokens(rewritten) if not READ_PATH.fullmatch(_strip_quotes(t)))
            or example_data_left(rewritten, option_roles)):
        result["limitations"].append(ASSEMBLY_LIMITATION)
        result["substitutions"], result["read_bindings"] = [], []
        return result
    result["command"] = rewritten
    declared_paths = {f"/data/in/{canonical}"} if canonical else set()
    if canonical and (ds or {}).get("format") == "bam":
        declared_paths.add(f"/data/in/{canonical}.bai")
    if reference_used:
        declared_paths.add(reference_mount)
    if regions_used:
        declared_paths.add(regions_mount)
    mounted_paths = set(re.findall(r"/data/(?:in|ref)(?:/[\w./-]+)?", rewritten))
    if mounted_paths - declared_paths:
        result["limitations"].append("the command requires a runner input outside the shared dataset; no catalog, regions file or configuration is supplied to fill that path")
    if _has_unresolved_placeholder(rewritten, tree_paths=tree_paths, option_roles=option_roles):
        result["limitations"].append("unresolved placeholder; no value was invented")
    return result


def cite(proposal: dict, candidate: dict) -> dict:
    """Bind a complete command to its source line, rather than a 300-char quote."""
    source = {"repo": proposal.get("repo"), "ref": proposal.get("ref")}
    out = {"repo": source.get("repo"), "ref": source.get("ref"),
           "path": candidate.get("file"), "line": candidate.get("line"), "verified": False}
    if not re.fullmatch(r"[0-9a-f]{40}", str(source.get("ref") or "")):
        out["reason"] = "upstream ref is not a full immutable commit"
        return out
    for doc in proposal.get("source_documents") or []:
        if doc.get("file") != candidate.get("file") or doc.get("origin") == "wiki":
            continue
        # Unlike discovery, never join separate flag lines or strip a synopsis.
        text = doc.get("text") or ""
        if any(n == candidate.get("line") and line.strip() == candidate.get("cmd")
               for n, line in literal_lines(text)):
            out.update(verified=True, document_sha256=digest(text), command_sha256=digest(candidate["cmd"]))
            return out
        for start, end, joined in continued_lines(text):
            if start == candidate.get("line") and joined == candidate.get("cmd"):
                # Written over several lines; say so, with where it ends.
                out.update(verified=True, end_line=end, continued=True,
                           document_sha256=digest(text), command_sha256=digest(candidate["cmd"]))
                return out
    out["reason"] = "the complete command is not established at the cited repository line"
    return out


def example_citation(proposal: dict, manifest: dict) -> dict | None:
    """An example uses the literal command and the files in the upstream image."""
    example = manifest.get("example") or {}
    cmd = example.get("cmd")
    if not cmd or example.get("cwd") != "." or rewrite(cmd, None, tree_paths=proposal.get("tree_paths"))["limitations"]:
        return None
    for candidate in proposal.get("commands", []):
        if candidate.get("cmd") == cmd:
            evidence = cite(proposal, candidate)
            if evidence["verified"]:
                return evidence
    return None


def install_profiles() -> dict:
    """The installation profiles this evaluator admits, by name, in the order
    they are tried. Each one builds a carrier the evaluator writes around
    commands the repository documents; none builds a file the repository ships."""
    import documented_install
    import preparation
    import source_install
    return {source_install.PROFILE: source_install, documented_install.PROFILE: documented_install,
            preparation.PROFILE: preparation}


def literal_profiles() -> list:
    """The profiles that install from the repository's documentation alone."""
    import documented_install
    import source_install
    return [source_install, documented_install]


def verify_evidence_source(proposal: dict | None, cite_str: str | None,
                           quoted_text: str | None = None) -> dict:
    """Verify that an `evidence_source` citation (e.g. `README.md:L308-L322`,
    `README.md:L75`, `repo_file:Makefile`, `example_file:test/sample.bam`)
    points to real, non-wiki repository content in `proposal`."""
    out = {"verified": False, "evidence_source": cite_str}
    if not proposal or not cite_str or not isinstance(cite_str, str):
        return out
    if cite_str.startswith(("repo_file:", "example_file:")):
        path = cite_str.split(":", 1)[1]
        if path and path in set(proposal.get("tree_paths") or []):
            return {"verified": True, "kind": "tree", "path": path, "evidence_source": cite_str}
        return out
    m = re.fullmatch(r"(?P<path>[^:]+):L(?P<start>\d+)(?:-L(?P<end>\d+))?", cite_str)
    if not m:
        return out
    path = m.group("path")
    start = int(m.group("start"))
    end = int(m.group("end") or start)
    for doc in proposal.get("source_documents") or []:
        if doc.get("file") != path or doc.get("origin") == "wiki":
            continue
        raw_text = doc.get("text") or ""
        lines = raw_text.splitlines()
        if 1 <= start <= end <= len(lines):
            span = "\n".join(lines[start - 1:end])
            if quoted_text is not None and (not quoted_text or quoted_text not in span):
                return out
            return {
                "verified": True,
                "kind": "doc",
                "path": path,
                "line": start,
                "end_line": end,
                "document_sha256": digest(raw_text),
                "evidence_source": cite_str,
            }
    return out


def documented_regions(proposal: dict | None) -> str | None:
    """The regions layout documented in the repository, when backed by a
    verified citation in `source_documents`."""
    if not proposal:
        return None
    reg = proposal.get("regions") or {}
    if reg.get("ambiguous"):
        return None
    fmt = datasets_lib.normalize_region_layout(reg.get("format"))
    if not fmt:
        return None
    check = verify_evidence_source(proposal, reg.get("evidence_source"), reg.get("text"))
    return fmt if check["verified"] else None


def _all_comma_flags(command: str, option_roles: dict[str, str] | None = None
                     ) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Return `(input_comma_flags, aux_comma_flags)` for option flags with
    comma-separated values: read inputs by their name, and every option that
    is not an input, output, reference or regions option."""
    if not command:
        return {}, {}
    toks = command.split()
    in_out: dict[str, list[str]] = {}
    aux_out: dict[str, list[str]] = {}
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
            if _input_flag_kind(flag, option_roles=option_roles) is not None:
                in_out[flag] = items
            elif flag_role(flag, option_roles) not in ("output", "regions", "reference"):
                aux_out[flag] = items
        i += 1
    return in_out, aux_out


def aux_comma_flags(command: str) -> dict[str, list[str]]:
    """Auxiliary option flags in `command` whose value is a comma-separated list."""
    return _all_comma_flags(command)[1]


def documented_single_sample(proposal: dict | None, command: str = "") -> bool:
    """Whether the repository's own documentation establishes that the read
    input of `command` permits one sample, with a verified citation. Every parallel comma list
    the documentation aligns 1-to-1 with the inputs must also be verified and
    of the same length. Without that backing a multi-sample list is never
    reduced; an undocumented parallel list is refused by `rewrite`."""
    if not proposal:
        return False
    ss = proposal.get("single_sample_bams") or {}
    if not ss.get("allowed"):
        return False
    if not verify_evidence_source(proposal, ss.get("evidence_source"), ss.get("text"))["verified"]:
        return False
    import detect_recipe
    if not detect_recipe._read_list_doc_line(str(ss.get("text") or ""), command):
        return False
    if not command:
        return True
    in_flags, aux_flags = _all_comma_flags(command, documented_option_roles(proposal))
    read_items = next(iter(in_flags.values()), None)
    paired = {str(p.get("flag") or "").lower(): p for p in ss.get("paired_flags") or []}
    for flag, vals in aux_flags.items():
        entry = paired.get(flag)
        if entry is None:
            return False
        if not verify_evidence_source(proposal, entry.get("evidence_source"), entry.get("text"))["verified"]:
            return False
        if read_items and len(vals) != len(read_items):
            return False
    return True


def documented_parallel_roles(proposal: dict | None) -> dict[str, str]:
    """`{flag: role}` for parallel lists the documentation aligns 1-to-1 with
    the read inputs, each with a verified citation."""
    roles: dict[str, str] = {}
    for p in (((proposal or {}).get("single_sample_bams") or {}).get("paired_flags") or []):
        if p.get("flag") and verify_evidence_source(proposal, p.get("evidence_source"), p.get("text"))["verified"]:
            roles[p["flag"].lower()] = p.get("role") or "parallel_list"
    return roles


def documented_option_roles(proposal: dict | None) -> dict[str, str]:
    """`{option: role}` for the options whose role (`output`, `reference`,
    `regions`) the repository's documentation states on an option-definition
    line (`* **--str-vcf** : The output path for the STR genotypes`), each with
    a verified citation. An unverified entry gives no role."""
    roles: dict[str, str] = {}
    for entry in (proposal or {}).get("option_roles") or []:
        flag = str(entry.get("flag") or "").lower()
        role = entry.get("role")
        if not flag.startswith("-") or role not in FLAG_ROLES:
            continue
        if verify_evidence_source(proposal, entry.get("evidence_source"), entry.get("text"))["verified"]:
            roles[flag] = role
    return roles


def rewrite_for(manifest: dict, command: str, proposal: dict | None = None) -> dict:
    """`rewrite` with what the effective manifest says about the run: its
    dataset, the regions layout a preparation or verified repository
    documentation named, and whether one sample stands in for a documented
    list (only with documentary backing, or a preparation that says so)."""
    inputs = manifest.get("inputs") or {}
    env_source = (manifest.get("environment") or {}).get("source")
    prepared = env_source == "prepared"
    doc_ok = env_source in ("documented", "generated") and proposal is not None
    req_regions = datasets_lib.normalize_region_layout(inputs.get("regions"))
    regions = req_regions if (prepared or (doc_ok and req_regions and req_regions == documented_regions(proposal))) else None
    one_sample = prepared or (doc_ok and documented_single_sample(proposal, command))
    paired_roles = documented_parallel_roles(proposal) if proposal else None
    return rewrite(
        command,
        inputs.get("type"),
        regions=regions,
        one_sample=one_sample,
        tree_paths=(proposal or {}).get("tree_paths") if proposal else None,
        paired_roles=paired_roles,
        option_roles=documented_option_roles(proposal),
    )


def install_plan(proposal: dict) -> dict:
    """The first profile that can transcribe the repository's installation."""
    plan = {}
    for module in literal_profiles():
        plan = module.discover(proposal)
        if plan.get("ready"):
            break
    return plan


def installation(proposal: dict, manifest: dict) -> dict:
    """Review the installations this evaluator admits: a literal source
    transcript (harness/source_install.py) or the install commands a document
    shows (harness/documented_install.py).

    A Dockerfile in the repository is never built. It is arbitrary code its
    author wrote for their own machines, and building it would hand the
    evaluator's build to it. A Makefile, package name or release link alone is
    discovery evidence, not proof of every dependency, compiler option and
    environment setting we might add.
    """
    env, build = manifest.get("environment") or {}, proposal.get("build") or {}
    if env.get("source") == "prepared":
        import preparation
        return preparation.installation(proposal, manifest)
    if env.get("source") == "documented":
        result = {}
        for module in literal_profiles():
            result = module.installation(proposal, manifest)
            if result.get("ready"):
                break
        return result
    # Why no profile could transcribe the installation, in the plan's own
    # words, and whose the gap is: the documentation's or this evaluator's.
    plan = install_plan(proposal)
    reason = plan.get("reason") or ("This evaluator has no proven installation profile for this recipe; no "
                                    "dependencies, compiler options or environment fixes may be supplied by STRhub.")
    if build.get("method") == "dockerfile":
        reason += " A Dockerfile shipped in the repository is not built."
    return {"profile": PROFILE, "ready": False, "method": build.get("method", "unknown"), "reason": reason,
            "gap": plan.get("gap", "strhub")}


def image_invocation_supported(proposal: dict, installation_review: dict | None = None) -> bool:
    """The only image is the evaluator's own carrier around the cited
    transcript, whose entrypoint is fixed; anything else is not run."""
    module = install_profiles().get((installation_review or {}).get("profile"))
    return bool(module and installation_review.get("ready") and module.discover(proposal) == installation_review)


def verify_checkout(root, review: dict, manifest: dict | None = None) -> None:
    """Check the cited documents and source against the actual pinned checkout."""
    import _paths
    import authorization
    checked = authorization.validate(review, manifest)
    if not checked.valid:
        raise ValueError("no proven procedure for the effective manifest: " + checked.reason)
    review = checked.review
    install = review.get("installation") or {}
    if review.get("profile") != PROFILE or not install.get("ready"):
        raise ValueError("no proven installation profile; Docker must not run")
    module = install_profiles().get(install.get("profile"))
    if module is None:
        raise ValueError("no proven installation profile; Docker must not run")
    module.verify_checkout(root, install)
    citations = (review.get("command_review") or {}).get("citations") or []
    checks = [(c.get("path"), c.get("document_sha256")) for c in citations]
    for inf in (review.get("inferences") or {}).values():
        if isinstance(inf, dict) and inf.get("kind") == "doc" and inf.get("path") and inf.get("document_sha256"):
            pair = (inf["path"], inf["document_sha256"])
            if pair not in checks:
                checks.append(pair)
    example = (example_citation(review["evidence"]["proposal"], manifest)
               if review["may_say_runs"] or review.get("example_ready") else None)
    if example:
        checks.append((example["path"], example["document_sha256"]))
    for relative, expected in checks:
        if not relative or not expected:
            raise ValueError("incomplete upstream file evidence")
        path = _paths.confined(root, relative)
        # Hash raw bytes; decoding/newline changes must not be disguised.
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"upstream evidence differs at pinned checkout: {relative}")


if __name__ == "__main__":
    import argparse
    import json
    import pathlib
    parser = argparse.ArgumentParser(description="Check upstream evidence before Docker")
    parser.add_argument("--checkout", required=True)
    parser.add_argument("--review", required=True)
    parser.add_argument("--manifest", required=True, help="actual effective manifest, not a cached contract")
    parser.add_argument("--source-install-dockerfile", help="Materialise only a verified source-installation carrier")
    args = parser.parse_args()
    review = json.loads(pathlib.Path(args.review).read_text())
    import _manifest
    verify_checkout(pathlib.Path(args.checkout), review, _manifest.load(args.manifest))
    if args.source_install_dockerfile:
        install_profiles()[review["installation"]["profile"]].materialise(
            pathlib.Path(args.checkout), review["installation"], pathlib.Path(args.source_install_dockerfile))
