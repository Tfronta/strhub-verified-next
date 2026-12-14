"""Turn a recipe proposal (detect_recipe.py) into a trial recipe: manifest.yml,
Dockerfile and, when the README's command runs on shipped data, the `example`
block. This is what a trial from a bare URL runs, before any human has typed a
command.

Two legs come out of one proposal:

  example   the README's command, verbatim, on the repository's own data,
            captured by the wrapper (see prepare.example_wrapper). Needs no
            rewriting and no STRhub data. The reviewer's gate.
  run       the same command with only the substitutions the closed profile
            in fidelity.rewrite admits: the input token becomes the registered
            dataset's canonical mount (/data/in/input.bam,
            /data/in/sample.fastq), and the reference genome the README
            names becomes the one that dataset is aligned to
            (/data/ref/hg38.fa, a public file no repository ships). A shared
            reference regions/catalog file from datasets/*/regions/ is mounted
            ONLY when the upstream documentation unambiguously declares that
            exact schema (fidelity.documented_regions); ambiguous or undocumented
            catalog schemas are refused and recorded as limitations. Outputs are
            not rewritten: the command runs in the clone and whatever it creates
            is captured, so the tool's own output layout is kept.

Everything uncertain is written down: the manifest carries `caveats` with the
substitutions made and the warnings detect_recipe raised, so the report says
what STRhub did rather than present it as the author's configuration.

Usage:
  python harness/propose_manifest.py proposal.json --slug <slug> \
      [--submitted-by third_party] [--out-dir work/proposal]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import datasets as datasets_lib  # noqa: E402
import detect_recipe as dr  # noqa: E402
import _manifest  # noqa: E402
from prepare import example_wrapper  # noqa: E402

OUTPUT_GLOB = {
    "vcf": ("**/*.vcf*", "vcf"),
    "tsv": ("**/*.t[sx][vt]", "tsv"),   # .tsv and .txt
    "csv": ("**/*.csv", "csv"),
    "json": ("**/*.json", "json"),
}

def rewrite_for_strhub(cmd: str, input_type: str | None, regions: str | None = None,
                       one_sample: bool = False, *, tree_paths=None,
                       paired_roles: dict[str, str] | None = None,
                       option_roles: dict[str, str] | None = None) -> tuple[str, list[str]]:
    """Apply only the closed, independently checked substitution profile."""
    import fidelity
    review = fidelity.rewrite(
        cmd,
        input_type,
        regions=regions,
        one_sample=one_sample,
        tree_paths=tree_paths,
        paired_roles=paired_roles,
        option_roles=option_roles,
    )
    notes = [f"{item['role']}: {item['original']} -> {item['replacement']}."
             for item in review['substitutions']]
    notes += [f"Evaluator limitation: {item}." for item in review['limitations']]
    return review['command'], notes


TYPE_SLUG_SUFFIX = {
    "illumina-bam-hg38": "",
    "illumina-str-fastq": "",
    "illumina-bam-hg38-y": "y",
    "ont-bam-hg38": "ont",
    "ont-bam-hg38-med": "ont-med",
    "ont-fastq": "ont",
    "pacbio-hifi-bam-hg38": "hifi",
    "illumina-bam-hg38-med": "med",
    "pacbio-hifi-bam-hg38-med": "hifi-med",
    "illumina-snp-fastq": "snp",
    "capillary-fsa": "fsa",
}


def catalogue_slug(name: str, input_type: str | None) -> str:
    """The slug a trial from a URL is filed under if it is published.

    One card per tool and assay, whose version moves as releases do: the
    name, and a suffix only for a non-canonical input type. No version and
    no commit — `hipstr-v0-7` would have lied the day v0.8 was verified, or
    spawned a second card. A trial of a tool that is already listed lands on
    its card and refreshes it rather than opening another.
    """
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    suffix = ""
    if input_type:
        mapped = TYPE_SLUG_SUFFIX.get(input_type)
        suffix = mapped if mapped is not None else input_type.split("-")[-1]
    return (f"{base}-{suffix}" if suffix else base) or "tool"


def tool_name_as_written(repo: str, proposal: dict) -> str:
    """The repository's own spelling of its name.

    A GitHub path is case-flattened by its owner as often as not
    (`unique379r/strspy`), and a report that renders that is naming the
    project something nobody calls it. The same word usually appears
    correctly cased in the README prose and in the repository's own file
    names; the most frequent such spelling wins, and the path segment is
    used when there is none.
    """
    segment = repo.rstrip("/").split("/")[-1]
    pattern = re.compile(re.escape(segment), re.I)
    haystack = proposal.get("readme_text", "") + "\n" + "\n".join(proposal.get("tool_names") or [])
    counts: dict[str, int] = {}
    for m in pattern.finditer(haystack):
        counts[m.group(0)] = counts.get(m.group(0), 0) + 1
    if not counts:
        return segment
    # Ties go to the spelling that is not all-lowercase: "STRspy" over "strspy"
    # when a README uses both, since the flat one is what a URL forces.
    return max(counts, key=lambda w: (counts[w], w != w.lower()))


def build(proposal: dict, slug: str, submitted_by: str = "third_party",
          ref_label: str = "") -> dict:
    """Evaluate the repository strictly as documented: its own installation,
    its own command, and nothing of STRhub's beyond the declared constant
    baseline and shared reference sample. Never fall back to a preparation."""
    return _build(proposal, slug, submitted_by, ref_label)


def _build(proposal: dict, slug: str, submitted_by: str = "third_party",
           ref_label: str = "") -> dict:
    """Return {"manifest": dict, "manifest_yml": str, "dockerfile": str,
    "limitations": [...], "readme_gaps": [...]}.

    `slug` names the run (the artifact, the working directories); the
    manifest's report.slug is the catalogue slug derived below, which is
    where the result is filed if it is published. `ref_label` is the tag or
    release the ref was resolved from, when there was one: that is the version
    a person cites, and the report shows it large; a bare commit shows its
    short SHA.
    """
    repo, ref = proposal["repo"], proposal["ref"]
    name = tool_name_as_written(repo, proposal)
    build_info = proposal.get("build") or {}
    commands = proposal.get("commands") or []
    input_type = (proposal.get("input_type") or {}).get("best")
    out_fmt = (proposal.get("output") or {}).get("format")
    limitations: list[str] = []
    it = proposal.get("input_type") or {}
    stmts = it.get("statements") or {}
    # The input caveat quotes what the README says and states what this run
    # did. Nothing in it is inferred: the kinds, the recommendation and the
    # lines come from read_input_statements, and when nothing was there to
    # read the caveat says the type was guessed — which is a limitation the
    # verdict weighs, not a fact about the tool.
    input_note = None
    if input_type:
        if it.get("how") == "command" and commands:
            top = commands[0]
            kind = "BAM" if "bam" in input_type else "FASTQ"
            if it.get("platform_how") == "counted":
                input_note = (f"Input: the documented command takes {kind} ({top.get('file') or 'README.md'}, "
                              f"line {top.get('line')}); no sequencing platform was established from a documented statement.")
            else:
                input_note = (f"Input: the documented command takes {kind} ({top.get('file') or 'README.md'}, "
                              f"line {top.get('line')}); the input format was inferred from this invocation. "
                              f"This plan selects STRhub's {input_type} reference data.")
        elif it.get("how") == "read":
            docs = stmts.get("inputs") or []
            kinds = " and ".join(i["kind"].upper() for i in docs)
            line = docs[0]["line"] if docs else None
            plan_tail = (
                "; no sequencing platform was established from a documented statement."
                if it.get("platform_how") == "counted"
                else f"; this plan selects STRhub's {input_type} reference data."
            )
            input_note = (f"Input: the README documents {kinds}"
                          + (f" (line {line})" if line else "")
                          + plan_tail)
            rec = stmts.get("recommendation")
            if rec:
                quote = re.sub(r"[*_`]+", "", rec["text"])[:90]
                input_note += (f" The author recommends {rec['kind'].upper()} "
                               f"(line {rec['line']}: \"{quote}\").")
        if it.get("platform_basis") == "modality" and it.get("modality") and input_note:
            md = it["modality"]
            kind = "bam" if "bam" in input_type else "fastq" if "fastq" in input_type else None
            default = datasets_lib.modality_default(md, kind)
            input_note += (f" The documentation states {md} reads and names no sequencing platform; "
                           + (f"{input_type} is the dataset registry's {md}-read default."
                              if default == input_type else
                              f"the platform is that of the dataset registry's {md}-read default (`{default}`)."
                              if default else "the dataset registry holds no default for it."))
        if it.get("platform_how") == "multi_stated" and input_note:
            plats = ", ".join(p["platform"] for p in (it.get("supported_platforms") or []))
            if plats:
                input_note += f" Supported platforms documented: {plats}; STRhub selected {it.get('platform')} for this trial."
        if not input_note:
            input_note = (f"Input: the automated profile did not establish a complete compatible input contract; "
                          f"{input_type} was detected, but this is not sufficient authorization to execute.")
            limitations.append("input_type_guessed")
    elif not it.get("unsupported"):
        sig_hits = it.get("signals") or {}
        if it.get("how") == "command" and commands:
            top = commands[0]
            cmd_k = (dr.kind_from_command(top.get("cmd") or "") or "BAM").upper()
            input_note = (f"Input: the documented command takes {cmd_k} ({top.get('file') or 'README.md'}, "
                          f"line {top.get('line')}); sequencing platform is undeclared, so no reference dataset was assigned.")
        elif it.get("how") == "read" and (stmts.get("inputs") or []):
            docs = stmts.get("inputs") or []
            kinds = " and ".join(i["kind"].upper() for i in docs)
            line = docs[0]["line"] if docs else None
            input_note = (f"Input: the README documents {kinds}"
                          + (f" (line {line})" if line else "")
                          + "; sequencing platform is undeclared, so no reference dataset was assigned.")
        elif it.get("how") == "counted" and (sig_hits.get("bam") or sig_hits.get("fastq")):
            guessed_k = "BAM" if (sig_hits.get("bam") or 0) >= (sig_hits.get("fastq") or 0) else "FASTQ"
            input_note = (f"Input: the automated profile did not establish a complete compatible input contract; "
                          f"{guessed_k} was detected, but this is not sufficient authorization to execute.")
            limitations.append("input_type_guessed")
    caveat_items: list[str] = []
    import fidelity
    source_plan = fidelity.install_plan(proposal)

    # --- environment
    if source_plan["ready"]:
        # One generic transcript: no tool names, prior results or package guesses.
        dockerfile_text = source_plan["carrier_dockerfile"]
        env = {"dockerfile": "Dockerfile", "os": ["ubuntu-22.04"], "source": "documented"}
        cwd = "."
        caveat_items.append("Environment: documented install transcribed unchanged into STRhub's carrier ("
                            + source_plan["base_condition"].get("description", source_plan["base_condition"]["image"]) + ").")
    else:
        # Non-runnable: never infer dependencies, interpreters or library paths.
        dockerfile_text = "# Installation profile not established; must not be built.\nFROM scratch\n"
        env = {"dockerfile": "Dockerfile", "os": ["ubuntu-22.04"], "source": "generated"}
        cwd = "."
        limitations.append("install_method_unknown" if build_info.get("method") == "unknown"
                           else "install_profile_unsupported")
        caveat_items.append("Environment: no proven installation profile; STRhub did not manufacture installation steps."
                            + (" STRhub does not build a Dockerfile shipped in a repository." if build_info.get("method") == "dockerfile" else ""))

    # --- the command
    best = commands[0]["cmd"] if commands else ""
    doc_regions = fidelity.documented_regions(proposal)
    doc_one_sample = fidelity.documented_single_sample(proposal, best)
    used_regions = None
    if input_note:
        caveat_items.append(input_note)
    pm = (proposal.get("input_type") or {}).get("panel_match")
    if pm:
        caveat_items.append(
            f"Panel: the shipped loci catalog ({pm['catalog_file']}) overlaps "
            f"{pm['medical_overlap']} loci in STRhub's {pm.get('panel') or 'medical'} STR slice and 0 in the "
            f"forensic slice; this plan selects STRhub's {pm['dataset']} reference data."
        )
    if not best:
        limitations.append("no_command")
        run_cmd = "true  # no command found in the README; nothing to run"
    else:
        paired_roles = fidelity.documented_parallel_roles(proposal)
        rewritten, notes = rewrite_for_strhub(
            best,
            input_type,
            regions=doc_regions,
            one_sample=doc_one_sample,
            tree_paths=proposal.get("tree_paths"),
            paired_roles=paired_roles,
            option_roles=fidelity.documented_option_roles(proposal),
        )
        if doc_regions and "/data/in/regions." in rewritten:
            used_regions = doc_regions
            caveat_items.append(
                f"Regions catalog: STRhub supplied its shared '{used_regions}' locus catalog "
                "(/data/in/regions.*) matching the schema documented by upstream."
            )
        pre = commands[0].get("prerequisite")
        if pre:
            notes.append("Evaluator limitation: a possible prerequisite was discovered but was not automatically chained.")
        caveat_items += notes
        run_cmd = example_wrapper(rewritten, cwd)
        top = commands[0]
        rw_clause = (
            "rewritten to STRhub's mounts"
            if rewritten != best
            else "unchanged (no mount substitutions applied)"
        )
        if top.get("origin", "readme") == "readme":
            caveat_items.append(f"Run command: the README's own command, {rw_clause}; "
                                "the capture wrapper is planned only if the procedure review passes.")
        elif top.get("origin") == "wiki":
            caveat_items.append(f"Run command: the one documented on the wiki ({top['file']}, line {top['line']}), "
                                f"{rw_clause}; the capture wrapper is planned only if the procedure review passes. "
                                "A wiki is not versioned with the code: it was read as it is today.")
        else:
            caveat_items.append(f"Run command: the one documented in {top['file']} (line {top['line']}), "
                                f"{rw_clause}; the capture wrapper is planned only if the procedure review passes.")
    if best and input_type and datasets_lib.resolve(input_type):
        limitations += check_documented_files(run_cmd, proposal, input_type, caveat_items)
    # --- outputs
    glob, fmt = OUTPUT_GLOB.get(out_fmt or "", ("**/*", "text"))
    outputs = [{"path": glob, "format": fmt, "min_records": 1}]

    # A label that is just the SHA again (the form passes the resolved ref
    # through when nothing better was found) is not a version.
    version = ref_label.strip() if ref_label and not ref.startswith(ref_label.strip()) else ref[:7]
    manifest = {
        "tool": {"name": name, "version": version, "contact": f"{repo.rstrip('/')}/issues"},
        "submission": {"by": submitted_by},
        "source": {"repo": repo, "ref": ref},
        # Discovery origin only. Eligibility requires the pinned procedure
        # review; this label does not establish documented execution.
        "recipe": {"origin": "proposed"},
        "report": {"slug": catalogue_slug(name, input_type)},
        "environment": env,
        "run": {"cmd": run_cmd, "timeout_minutes": 20},
        "inputs": ({"type": input_type, **({"regions": used_regions} if used_regions else {})}
                   if input_type else {}),
        "outputs": outputs,
    }
    ex = proposal.get("example")
    if ex and ex.get("cmd"):
        # Executable paths are part of the cited procedure, never rewritten.
        ex_cwd = "." if source_plan["ready"] else (ex.get("cwd") or cwd)
        manifest["example"] = {"cmd": ex["cmd"], "cwd": ex_cwd, "source": "detected"}
    # Nothing to run on at all: no STRhub data for the input type and no
    # example in the repository. Every run leg is then N/A, and a verdict read
    # off the gates would call that "fails" — it is nothing of the kind.
    sig_hits_all = it.get("signals") or {}
    undeclared_reads_platform = bool(
        not input_type
        and not it.get("unsupported")
        and it.get("platform_how") == "counted"
        and (
            it.get("how") in ("read", "command")
            or sig_hits_all.get("bam")
            or sig_hits_all.get("fastq")
        )
    )
    has_declared_unsupported_input = bool(
        (
            input_type
            and not datasets_lib.resolve(input_type)
            and it.get("how") != "counted"
        )
        or it.get("unsupported")
    )
    if has_declared_unsupported_input and not ex:
        limitations.append("no_reference_dataset")
    elif not (input_type and datasets_lib.resolve(input_type)) and not ex and not undeclared_reads_platform:
        limitations.append("input_undetermined")
    warnings = (proposal.get("input_type") or {}).get("warnings") or []
    caveat_items += warnings
    if caveat_items:
        manifest["caveats"] = {"source": "detect_recipe", "items": [c[:300] for c in caveat_items[:8]]}
    # Not a manifest field: the schema rejects anything it does not name, and
    # this is a review of the proposal, not a step the container runs.
    import authorization
    reviewed = authorization.prepare_review(proposal, manifest, limitations, caveat_items)

    header = ("# STRhub Verified candidate, proposed by detect_recipe.\n"
              "# Requires pinned upstream evidence and a strict procedure review.\n"
              "# An origin label is not proof; unsupported procedures must not run.\n")
    return {
        "manifest": manifest,
        "manifest_yml": header + yaml.safe_dump(manifest, sort_keys=False, allow_unicode=True, width=1000),
        "dockerfile": dockerfile_text,
        "limitations": limitations,
        "readme_gaps": (proposal.get("readme") or {}).get("gaps", []),
        "procedure": reviewed,
    }


#: Flags whose value is a file the tool READS (a reference, a catalog, a
#: motif list, a model), as opposed to one it writes.
INPUT_FILE_FLAG = re.compile(r"^--?(?:r|ref|reference|genome|motifs?|catalog|loci|regions?|"
                             r"repeats?|db|database|model|library|lib|config|conf|in|input|i|b|bams?|bed|"
                             r"annotation|table)$", re.I)
DATA_FILE = re.compile(r"\.(?:tsv|txt|json|bed|csv|model|pkl|tab|gz|ini|cfg|conf|config|fa|fasta)$", re.I)
#: A reference genome is STRhub's to supply (fidelity.rewrite mounts the one
#: the dataset is aligned to). When it cannot, that is a limitation of the
#: substitution profile and is recorded there: it is never a file to ask the
#: tool's author to ship.
REFERENCE_GENOME_FILE = re.compile(r"\.(?:fa|fasta|fna)(?:\.(?:gz|bgz))?$|\.2bit$", re.I)


def _is_input_file_flag(flag: str, option_roles: dict[str, str] | None = None) -> bool:
    import fidelity
    if not flag or not flag.startswith("-"):
        return False
    if INPUT_FILE_FLAG.match(flag) or dr._is_read_input_flag(flag):
        return True
    return fidelity.flag_role(flag, option_roles) in ("regions", "reference", "config")


def check_documented_files(run_cmd: str, proposal: dict, input_type: str,
                           caveats: list[str]) -> list[str]:
    """What the documented command reads that the run cannot give it: a file
    that is neither in the repository at the pinned commit nor the registered
    dataset. STRhub puts nothing in its place; the command is not run and the
    report says which file. A reference genome is not such a file: it is
    STRhub's to supply."""
    import fidelity
    from prepare import unwrap_example
    cmd, _ = unwrap_example(run_cmd)
    tree = set(proposal.get("tree_paths") or [])
    opt_roles = fidelity.documented_option_roles(proposal)
    out: list[str] = []
    toks = cmd.split()
    for i, t in enumerate(toks):
        path = t.strip("'\"").lstrip("./")
        prev = toks[i - 1] if i else ""
        if REFERENCE_GENOME_FILE.search(path) and not fidelity._in_tree(path, tree):
            continue
        if (_is_input_file_flag(prev, opt_roles) and DATA_FILE.search(path) and not t.startswith(("/data/", "-"))
                and not fidelity._in_tree(path, tree) and "*" not in path):
            caveats.append(f"File: the documented command reads {t} (after {prev}), which is neither in "
                           "the repository nor among STRhub's data.")
            out.append("documented_file_missing")
        elif "=" in path and not path.startswith("-"):
            k, v = path.split("=", 1)
            v_clean = v.strip("'\"").lstrip("./")
            k_flag = k if k.startswith("-") else f"--{k}"
            if ((_is_input_file_flag(k_flag, opt_roles) or INPUT_FILE_FLAG.match(f"--{k.split('_')[-1]}"))
                    and DATA_FILE.search(v_clean)
                    and not REFERENCE_GENOME_FILE.search(v_clean) and not v.startswith("/data/")
                    and not fidelity._in_tree(v_clean, tree) and "*" not in v_clean):
                caveats.append(f"File: the documented command reads {v} (in {t}), which is neither in "
                               "the repository nor among STRhub's data.")
                out.append("documented_file_missing")
    return list(dict.fromkeys(out))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("proposal", help="detect_recipe.py --json output")
    ap.add_argument("--slug", required=True)
    ap.add_argument("--submitted-by", default="third_party", choices=["maintainer", "third_party"])
    ap.add_argument("--ref-label", default="",
                    help="the tag or release the ref was resolved from, shown as the version")
    ap.add_argument("--out-dir", default="", help="also write manifest.yml + Dockerfile here")
    args = ap.parse_args()
    proposal = json.loads(pathlib.Path(args.proposal).read_text())
    r = build(proposal, args.slug, args.submitted_by, args.ref_label)
    _manifest.loads(r["manifest_yml"])
    # The limitations travel back into the proposal file so the report's verdict
    # can read them alongside the README gaps.
    proposal["limitations"] = r["limitations"]
    proposal["procedure"] = r["procedure"]
    pathlib.Path(args.proposal).write_text(json.dumps(proposal, indent=2))
    if args.out_dir:
        d = pathlib.Path(args.out_dir)
        d.mkdir(parents=True, exist_ok=True)
        (d / "manifest.yml").write_text(r["manifest_yml"])
        (d / "Dockerfile").write_text(r["dockerfile"])
    print(json.dumps({"slug": args.slug, "catalogue_slug": r["manifest"]["report"]["slug"],
                      "limitations": r["limitations"],
                      "example": bool(r["manifest"].get("example")),
                      "input_type": r["manifest"].get("inputs", {}).get("type")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
