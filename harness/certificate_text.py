"""What the certificate claims, as text derived from the gates.

Kept apart from the rendering (generate_pdf) on purpose: these sentences are
the report's claims about somebody's software, and they have to be testable
without a PDF toolchain — the CI job that gates every run installs no
renderer. The rendering decides where a sentence sits on the page; this
decides whether it may be said at all.
"""
from __future__ import annotations
from execution_contract import strict_runs as _strict_runs

import datasets as datasets_lib
import diagnose_log


#: The one instrument this engine has: the repository's own instructions,
#: read off the README and the tree at the pinned commit. Nothing else may
#: stand behind the badge.
INSTRUMENT = "documented"

#: The chapter a report opens with: what happens to the tool as it is in its
#: repository — the label, where it stopped, why, how.
AS_IS_HEADING = "As it is in the repository"
#: The label of a run whose environment STRhub prepared: the command is the
#: README's, the installation is not.
PREPARED_RUNS = "Documented command runs, with STRhub's preparation"
PREPARED_FAILS = "Documented command fails, with STRhub's preparation"
#: The label of a run installed with the README's own commands, where STRhub
#: supplied only the inputs the documented command leaves to its reader.
INPUTS_RUNS = "Runs as documented, on STRhub's inputs"
INPUTS_FAILS = "Does not run as documented, on STRhub's inputs"
#: The label of a documented run whose literal Track 1 stopped, and whose
#: automatic Track 2 (`assisted_run`) passed end-to-end with generic environment/CLI adjustments.
RUNS_WITH_ADJUSTMENTS = "Runs with adjustments"
#: The label of a report on gh-pages that is not a run of this instrument.
NOT_DOCUMENTED = "Not verified as documented"

#: Where a run that does not run stopped, in the label's words, by the rung
#: it reached. The rung itself stays in the ladder.
STOPS_AT = {
    "none": "source not available",
    "available": "stops at install",
    "installs": "stops at run",
    "runs": "no output",
    "io": "output not plausible",
}
#: The rung reached, for the line under the label. Same words as report.LABELS.
REACHED = {"none": "not run", "available": "Available", "installs": "Installs",
           "runs": "Runs", "io": "Runs + Expected IO", "content": "Runs + Plausible output"}
#: shields.io colour → the hex the HTML copies use.
COLOR_HEX = {"brightgreen": "#16a34a", "green": "#22a722", "yellow": "#d4a017",
             "red": "#c33", "lightgrey": "#9ca3af"}


#: What a certificate says about itself, in the same words on the cover, in
#: the executive summary, in the closing sections, and — since the report
#: carries the block below — on the web page. Policy about STRhub's scope,
#: not findings about any tool.
PURPOSE = "Evaluate whether the tool installs, runs end-to-end, and produces structurally valid output."
EXEC_SCOPE = "Installation, execution, and output structure evaluation."
NOT_EVALUATED = ["Genotype accuracy", "Concordance", "Forensic validity", "Regulatory compliance"]
SCOPE_STATEMENT = ("Independent evaluation of reproducible execution for Linux command-line (CLI) "
                   "STR profiling and genotyping tools on MPS/NGS sequencing reads (FASTQ, BAM, CRAM). "
                   "It checks whether the tool installs, runs end-to-end, and produces structurally "
                   "valid output in a standardized CPU container.")
SCOPE_NOT = ("This is not a comparative benchmark or an analytical validation. Interactive R or "
             "Python library packages without a standalone CLI, desktop graphical interfaces (GUI), "
             "capillary electrophoresis (.fsa/.hid) software, and analytical laboratory claims "
             "(genotype accuracy, concordance, forensic casework suitability, or SWGDAM/ISFG/ISO "
             "17025 accreditation) are out of scope.")
DISCLAIMER = ("Each result is a dated snapshot, verified on the tool's public repository at a "
              "pinned commit. STRhub does not store tool source code.")
OUT_OF_SCOPE = [
    "Interactive R or Python library packages without a standalone CLI executable",
    "Desktop graphical interfaces (GUI) or capillary electrophoresis (.fsa/.hid) software",
    "Comparative benchmarking or performance ranking across competing tools",
    "Genotype correctness, allele calling accuracy, or concordance against truth sets",
    "Sensitivity, specificity, stutter modeling, or mixture deconvolution",
    "Forensic casework suitability, clinical validation, or regulatory accreditation (SWGDAM, ISFG, ISO/IEC 17025)",
]
BASE_LIMITATIONS = [
    "Single reference dataset slice per input type (not a multi-dataset benchmark)",
    "Single containerized environment (Docker / ubuntu-22.04)",
    "No comparative benchmarking or performance ranking across competing tools",
    "No truth-set comparison, ground-truth genotypes, accuracy, or concordance assessment",
    "No forensic casework suitability, clinical validation, or regulatory compliance (SWGDAM, ISFG, ISO/IEC 17025)",
]
LIMITATIONS = list(BASE_LIMITATIONS)

DATASET_DESCRIPTIONS: dict[str, str] = {
    "illumina-str-fastq": "NIST Forensic DNA Open Dataset mds2-2157, Illumina ForenSeq STR slice (donor NTD01)",
    "ont-bam-hg38": "1000 Genomes ONT Consortium (HG00113, R10 LSK114, Dorado 0.9.0 SUP), hg38 CODIS slice, 20 autosomal loci",
    "ont-fastq": "1000 Genomes ONT Consortium (HG00113, R10 LSK114, Dorado 0.9.0 SUP), FASTQ reads over 20 hg38 CODIS loci",
    "pacbio-hifi-bam-hg38": "GIAB HG002 PacBio HiFi Revio, hg38 CODIS slice, 20 autosomal forensic STR loci",
    "illumina-bam-hg38": "GIAB NA12878 (HG001) NIST RM 8398 Illumina WGS 300x, hg38 forensic STR slice, 24 autosomal loci",
    "illumina-bam-hg38-y": "GIAB HG002 (NA24385) Illumina WGS 300x, hg38 Y-STR forensic slice, 14 loci",
    "illumina-bam-hg38-med": "GIAB NA12878 (HG001) NIST RM 8398 Illumina WGS 300x, hg38 medical STR slice, 51 disease-associated loci",
    "pacbio-hifi-bam-hg38-med": "GIAB HG002 PacBio HiFi Revio, hg38 medical STR slice, 51 disease-associated loci",
    "ont-bam-hg38-med": "1000 Genomes ONT Vienna (HG00113, R10.4.1 Dorado SUP), hg38 medical STR slice, 51 disease-associated loci",
}


def dataset_full_description(dataset: dict | None = None, input_type: str | None = None) -> str:
    """Full human-readable description of the registered reference dataset."""
    import re as _re
    ds = dataset or {}
    if ds.get("full_name"):
        raw = str(ds["full_name"])
    else:
        key = (input_type or "").strip()
        if not key and ds.get("dir"):
            key = str(ds["dir"]).rstrip("/").split("/")[-1]
        if key in DATASET_DESCRIPTIONS:
            raw = DATASET_DESCRIPTIONS[key]
        else:
            raw = str(ds.get("name") or "").strip()
    cleaned = raw.replace("—", ", ").replace(" & ", " and ")
    cleaned = _re.sub(r"\bBAM\b", "alignment", cleaned, flags=_re.I)
    cleaned = _re.sub(r"\bVCF\b", "variant", cleaned, flags=_re.I)
    return cleaned.strip()


def limitations_for(dataset: dict | None = None, *, input_type: str | None = None,
                    executed: bool = True) -> list[str]:
    """Evidence-grounded technical limitations derived from the actual dataset
    technology and execution state, rather than a fixed short-read assumption."""
    items = list(BASE_LIMITATIONS)
    if not executed:
        items.append("No sequencing data were processed because execution did not complete")
        return items
    ds = dataset or {}
    hint = " ".join(str(x or "") for x in (
        input_type,
        ds.get("chemistry"),
        ds.get("sequencer"),
        ds.get("name"),
    )).lower()
    if any(tok in hint for tok in ("ont", "nanopore", "pacbio", "hifi", "revio", "ccs")):
        items.append(
            "Long-read sequencing characteristics apply (basecalling accuracy, homopolymers, "
            "unphased reads, or extreme repeat expansions can affect allele resolution)"
        )
    elif "illumina" in hint:
        items.append("Short-read limitations apply (very long STR alleles may not span single short reads)")
    elif any(tok in hint for tok in ("capillary", "fsa", "ce-")):
        items.append(
            "Capillary electrophoresis fragment-sizing characteristics apply "
            "(stutter artifacts and dye-channel calibration are not evaluated)"
        )
    return items
CERTIFICATE_SCHEMA = "strhub-verified/certificate/1"


def display_name(m: dict) -> str:
    """The tool's name as the project writes it: the manifest's when it has a
    capital; else the repository's segment, which keeps the author's case
    (.title() made "strspy" into "Strspy")."""
    raw = m["tool"]["name"]
    repo_name = (m.get("source", {}).get("repo") or "").rstrip("/").split("/")[-1]
    if raw != raw.lower():
        return raw
    return repo_name if repo_name.lower() == raw.lower() else raw.title()


def stage_states(gates: dict | None, *, execution_established: bool | None = True) -> list[dict]:
    """Single source of truth for the five cover verification capabilities.

    A stage downstream of a failed or unestablished gate is always
    `NOT ATTEMPTED` (never `PASS` and never `FAIL`), preventing the cover or
    summary from contradicting the gate ladder.
    """
    g = dict(gates or {})
    avail = bool(g.get("available"))
    inst = bool(g.get("installs"))
    runs = bool(g.get("runs"))
    io = bool(g.get("io"))
    content = bool(g.get("content"))

    if execution_established is False:
        return [
            {"key": "available", "label": "Source available", "status": "PASS" if avail else "FAIL"},
            {"key": "installs", "label": "Installation", "status": "PASS" if inst else "NOT ATTEMPTED"},
            {"key": "runs", "label": "End-to-end execution", "status": "PASS" if runs else "NOT ATTEMPTED"},
            {"key": "output", "label": "Output generated",
             "status": "PASS" if io else ("NOT ESTABLISHED" if runs else "NOT ATTEMPTED")},
            {"key": "content", "label": "Plausible output",
             "status": "PASS" if content else ("NOT ESTABLISHED" if io else "NOT ATTEMPTED")},
        ]

    return [
        {"key": "available", "label": "Source available", "status": "PASS" if avail else "FAIL"},
        {"key": "installs", "label": "Installation",
         "status": "NOT ATTEMPTED" if not avail else ("PASS" if inst else "FAIL")},
        {"key": "runs", "label": "End-to-end execution",
         "status": "NOT ATTEMPTED" if not inst else ("PASS" if runs else "FAIL")},
        {"key": "output", "label": "Output generated",
         "status": "NOT ATTEMPTED" if not runs else ("PASS" if io else "FAIL")},
        {"key": "content", "label": "Plausible output",
         "status": "NOT ATTEMPTED" if not io else ("PASS" if content else "FAIL")},
    ]


def certificate_for(report: dict, cfg: dict) -> dict:
    """The certificate's own words, as data in the report: the label and the
    rung, the executive summary, the closing lists and the conclusion — so
    the PDF, the copies and the web page print one text, and a test can hold
    them to it. `cfg` is what conclusion_items_for reads (tool_display, gates,
    verdict, stats, declared_format, dataset, repo_test_data)."""
    label, _ = headline(report)
    level = report.get("level", "none")
    gates = dict(report.get("gates") or {})
    n_pass = sum(1 for k in ("available", "installs", "runs", "io", "content") if gates.get(k))
    verdict = report.get("verdict") or {}
    reached, reached_long = REACHED.get(level, "not run"), f"{REACHED.get(level, 'not run')}, {n_pass}/5 gates passed"
    if verdict.get("basis") == "example":
        # The repository's own example decided. The five gates describe the
        # run on STRhub's sample, which is another matter: counting them here
        # would read "2/5" under a result that says the tool runs.
        reached = "Reproduces own example" if verdict.get("code") == "runs" else "Installs"
        reached_long = ("Installs and reproduces its own example" if verdict.get("code") == "runs"
                        else "Installs; its own example did not produce its output")
    return {
        "schema": CERTIFICATE_SCHEMA,
        "label": label,
        "reached": reached,
        "stages": stage_states(gates, execution_established=cfg.get("execution_finding_established")),
        "summary": {
            "purpose": PURPOSE,
            "result": label,
            "reached": reached_long,
            **({"why": verdict["reason"]} if verdict.get("reason") else {}),
            "scope": EXEC_SCOPE,
            "not_evaluated": list(NOT_EVALUATED),
        },
        "conclusion": [{"title": t, "body": b} for t, b in conclusion_items_for(cfg)],
        "out_of_scope": list(OUT_OF_SCOPE),
        "limitations": limitations_for(
            cfg.get("dataset"),
            input_type=cfg.get("input_type"),
            executed=bool(documented_run_executed({**cfg, "gates": gates})
                          or (report.get("assisted_run") or {}).get("passed")),
        ),
        "scope": {"statement": SCOPE_STATEMENT, "not": SCOPE_NOT, "disclaimer": DISCLAIMER},
    }


def errors_reported(report: dict) -> bool:
    return any(i.get("severity") == "error"
               for issues in (report.get("diagnostics") or {}).values() for i in issues)


#: The four blocks docs/GUIA-PASO-1.md asks for, in its words. A report that
#: says a block is missing uses the same name the guide gives it, so correcting
#: the commit is following that list rather than interpreting a paragraph.
GUIDE = "docs/GUIA-PASO-1.md"
GUIDE_BLOCKS = {
    "install": "Installation, copyable",
    "command": "One command",
    "input": "The declared input",
    "output": "The declared output",
}

#: Which block of the guide a `procedure.blocker` points at, and where the gap
#: is. `commit` is a finding about the documentation, and the author can close
#: it. `strhub` is ours: our sample shelf, or our own reader rewriting the
#: command. A gap of ours is never told as a gap of theirs.
STEP1_BLOCKERS = {
    "no_install_procedure":             ("install", "commit"),
    "install_not_copyable":             ("install", "commit"),
    "published_image":                  ("install", "commit"),
    "no_command":                       ("command", "commit"),
    "synopsis_trimmed":                 ("command", "commit"),
    "output_unnamed":                   ("output", "commit"),
    "input_guessed":                    ("input", "commit"),
    "input_undetermined":               ("input", "commit"),
    "missing_file":                     ("input", "commit"),
    "ambiguous_regions_schema":         ("input", "commit"),
    "input_platform_unproven":          ("input", "commit"),
    "input_assembly_mismatch":          ("input", "commit"),
    "unbacked_inference":               ("command", "commit"),
    "install_profile_unsupported":      ("install", "strhub"),
    "command_profile_unsupported":      ("command", "strhub"),
    "prerequisite_profile_unsupported": ("command", "strhub"),
    "working_directory_changed":        ("command", "strhub"),
    "image_invocation_unsupported":     ("install", "strhub"),
    "command_changed":                  ("command", "strhub"),
    "capture_wrapper_missing":          ("command", "strhub"),
    "capture_wrapper_changed":          ("command", "strhub"),
    "flag_injected":                    ("command", "strhub"),
    "flag_dropped":                     ("command", "strhub"),
    "input_swapped":                    ("input", "strhub"),
    "input_not_substituted":            ("input", "strhub"),
    "missing_input":                    ("input", "strhub"),
    "non_shell_api":                    (None, "strhub"),
    "ssh_rewritten":                    ("install", "strhub"),
    "procedure_evidence_missing":       (None, "strhub"),
    "procedure_evidence_invalid":       (None, "strhub"),
}

#: The three sentences of step 1, and the fourth case that is ours. None of
#: them says the tool does not work: that is not what any of them observed.
#: docs/PLAN-Paso-1.md fixes this wording; the web carries it in es/en/pt.
STEP1_RUNS = (
    "A third party installed the tool with the steps this commit states and ran the command it "
    "writes, and the output file that command names appeared. This says nothing about genotypes "
    "or about concordance on any reference panel."
)
STEP1_DOES_NOT_RUN = (
    "That does not mean the tool does not work. It means a third party following the repository documentation at "
    "this commit cannot run it from start to finish. We suggest updating the documentation, or "
    "the step where it broke, so you can try the link again on the new commit."
)
STEP1_CANNOT_TELL = (
    "Nothing was executed. That does not mean the tool does not work: what the guide asks for is "
    "missing from the repository documentation (README, linked docs, and build files) at this commit. "
    "We suggest adding it so you can try the link again on the new commit."
)
STEP1_INSTALLED_CANNOT_RUN = (
    "The documented installation completed cleanly in an isolated container, and the runtime command "
    "was not executed. That does not mean the tool does not work: running the documented command "
    "unamended requires inputs or details not bundled in the repository checkout at this commit. "
    "We suggest adding it so you can try the link again on the new commit."
)
STEP1_OURS = "The limitation is ours. Nothing here is a finding about the tool."


def step1_says(report: dict) -> dict:
    """The step 1 result in the three sentences a maintainer is owed, plus the
    block of the guide that is missing when one is.

    `code` is `runs`, `does_not_run`, `cannot_tell` or `ours`. The first two
    are findings about the commit; `cannot_tell` is a finding about its
    documentation; `ours` is a limitation of STRhub's reference data or of its
    own reader, and must not be rendered as the tool failing.

    `missing` carries the guide's block keys, not their English names, so the
    web can say them in es/en/pt without parsing a sentence. `missing_text` is
    the same list in the words this repository prints.
    """
    verdict = report.get("verdict") or {}
    code = verdict.get("code")
    review = report.get("procedure_review") or {}
    blocker = review.get("blocker") or ""
    # The blocker decides whose the gap is, and the verdict's `basis` only
    # stands in when the blocker is one this table does not know. They disagree
    # on purpose for two of them: trimming a usage synopsis, or accepting an
    # unnamed output, would be STRhub amending the procedure, which is why the
    # classifier calls the amendment ours. But what the author can act on is
    # that the commit states no command and names no output, so the reader is
    # owed the block of the guide, not a sentence about our machinery
    # (docs/PLAN-Paso-1.md).
    block, whose = STEP1_BLOCKERS.get(blocker, (None, "")) if blocker in STEP1_BLOCKERS \
        else (None, "strhub" if verdict.get("basis") in ("strhub_infra", "scope", "strhub") else "commit")

    def said(code, headline, body, missing=()):
        return {"code": code, "headline": headline, "body": body, "missing": list(missing),
                "missing_text": [GUIDE_BLOCKS[b] for b in missing], "guide": GUIDE}

    if code == "runs":
        return said("runs", "As documented, it runs.", STEP1_RUNS)
    if code == "fails":
        return said("does_not_run", "As documented, it does not run.",
                    " ".join(x for x in (verdict.get("reason"), STEP1_DOES_NOT_RUN) if x))
    if code != "undetermined":
        return said(code or "none", "", "")

    reason = (review.get("reason") if blocker != "ready" else None) or verdict.get("reason") or ""
    if whose == "strhub":
        return said("ours", "STRhub could not attempt the documented run.",
                    " ".join(x for x in (reason, STEP1_OURS) if x))
    missing = [block] if block else _gap_blocks(verdict.get("readme_gaps") or [])
    if bool((report.get("gates") or {}).get("installs")):
        return said(
            "cannot_tell",
            "The documented installation succeeded; the example command could not run unamended.",
            " ".join(x for x in (reason, STEP1_INSTALLED_CANNOT_RUN) if x),
            missing,
        )
    return said("cannot_tell", "As documented, a third party cannot tell how to run it.",
                " ".join(x for x in (reason, STEP1_CANNOT_TELL) if x), missing)


#: The README gaps detect_recipe reports, mapped onto the guide's blocks.
#: They never decide whether a commit is runnable; here they only put a name
#: on a gap the classifier already found.
_GAP_BLOCK = {"install": "install", "install_steps": "install", "command": "command",
              "usage": "command", "input": "input", "input_type": "input",
              "output": "output", "output_format": "output"}


def _gap_blocks(gaps: list) -> list[str]:
    out = []
    for gap in gaps:
        block = _GAP_BLOCK.get(gap.get("item") or "")
        if block and block not in out:
            out.append(block)
    return out


def headline(report: dict) -> tuple[str, str]:
    """The label, in words, and its shields colour: what the run says about
    the tool AS IT IS in its repository. The badge, both summaries, the
    index and the certificate all print this and nothing else as the result;
    the rung reached is a detail under it.

      Runs as documented                          the documented run produced its output
      Runs as documented (errors reported)        … and the tool's log reported errors
      Does not run as documented: stops at run   the documented run did not, and where
      Could not be determined                     nobody knew how to attempt it (the README)
      Out of scope                                the free runner cannot provide something
      Not verified as documented                  not a run of the repository's instructions
    """
    if not is_documented_run(report):
        return NOT_DOCUMENTED, "lightgrey"
    code = (report.get("verdict") or {}).get("code")
    level = report.get("level", "none")
    runs = code == "runs" if code else level in ("io", "content")
    # A run STRhub prepared says so in the label itself: the badge travels
    # alone, and "as documented" would claim the installation for the README.
    if report.get("preparation"):
        if code == "undetermined":
            return "Could not be determined", "lightgrey"
        if code == "out_of_scope":
            return "Out of scope", "lightgrey"
        own_install = report["preparation"].get("installation") == "repository"
        ran, failed = (INPUTS_RUNS, INPUTS_FAILS) if own_install else (PREPARED_RUNS, PREPARED_FAILS)
        if runs:
            return (ran + " (errors reported)", "yellow") if errors_reported(report) else (ran, "green")
        return failed, "red"
    if runs:
        if errors_reported(report):
            return "Runs as documented (errors reported)", "yellow"
        # Content (a file that looks like genotypes) does not strengthen the
        # colour. Phase 1 claims execution, not analytical validity.
        return "Runs as documented", "green"
    if (report.get("assisted_run") or {}).get("passed") is True:
        return RUNS_WITH_ADJUSTMENTS, "yellow"
    if code == "undetermined":
        return "Could not be determined", "lightgrey"
    if code == "out_of_scope":
        return "Out of scope", "lightgrey"
    return f"Does not run as documented: {STOPS_AT.get(level, 'stops at ' + level)}", "red"


def is_documented_run(report: dict) -> bool:
    """Whether a report is a run of the repository's own instructions, which
    is all this engine writes. A report already on gh-pages that is anything
    else (another instrument, a record that is not a run) is history this
    engine did not produce: it is never the badge. Reports from before the
    `instrument` field are recognised by the proposal that wrote them."""
    if report.get("record_type"):
        return False
    instrument = report.get("instrument")
    if instrument:
        return instrument == INSTRUMENT
    return ((report.get("recipe") or {}).get("origin") == "proposed"
            or (report.get("caveats") or {}).get("source") == "detect_recipe")


def documented_run_executed(cfg: dict) -> bool:
    """Whether the documented (Level 1) command was run at all.

    Installing is not running. A command stopped before it ran — a value left
    to fill in, a file neither the repository nor STRhub holds — leaves the
    verdict undetermined, the run step skipped and no run log; a command the
    tool rejected ran, and its step outcome or its log says so."""
    gates = cfg.get("gates") or {}
    if not gates.get("installs"):
        return False
    verdict = cfg.get("verdict") or {}
    if gates.get("example") is True or (
        verdict.get("basis") == "example" and verdict.get("code") in ("runs", "fails")
    ):
        return True
    outcome = cfg.get("run_step_outcome", (cfg.get("run") or {}).get("step_outcome"))
    if outcome in ("skipped", "cancelled"):
        return False
    if gates.get("runs"):
        return True
    if outcome in ("success", "failure", "pass", "fail"):
        return True
    if (cfg.get("verdict") or {}).get("code") != "undetermined":
        return True
    return bool((cfg.get("diagnostics") or {}).get("external"))


def any_run_executed(cfg: dict) -> bool:
    """A documented command ran in Level 1 or in the assisted Level 2 track."""
    assisted = cfg.get("assisted_run") or {}
    executed = ((assisted.get("execution_trace") or {}).get("run") or {}).get("executed")
    return bool(documented_run_executed(cfg) or (executed if executed is not None else
                assisted.get("passed") or (assisted.get("gates") or {}).get("runs")))


def test_data_item(cfg: dict, ds_name: str) -> tuple[str, str]:
    """What the run used (or selected, when installation stopped before execution)
    for input, and — only on evidence — whether the repository ships any of its own."""
    gates = dict(cfg.get("gates") or {})
    assisted = cfg.get("assisted_run") or {}
    attempted = bool(gates.get("installs") or assisted.get("passed"))
    td = cfg.get("repo_test_data") or {}
    if not attempted:
        has_real_ds = bool(
            cfg.get("input_type")
            or (cfg.get("dataset") or {}).get("name")
            or (ds_name and ds_name != "a public reference dataset")
        )
        if not has_real_ds:
            selected = "No public reference dataset was assigned because automatic execution stopped before container staging."
            if not td.get("known"):
                return ("No reference dataset assigned", selected)
            if td.get("present"):
                n = td.get("count") or 0
                return ("Repository test data not used",
                        f"The repository ships example data ({n} file(s)), which was not used. {selected}")
            return ("No bundled demo data",
                    f"{cfg['tool_name']} ships no test or demo data of its own. {selected}")
        selected = (f"STRhub Verified selected {ds_name} as the reference dataset, "
                    "but it was not processed because the installation did not complete.")
        if not td.get("known"):
            return ("Reference dataset selected (not executed)", selected)
        if td.get("present"):
            n = td.get("count") or 0
            return ("Repository test data not used",
                    f"The repository ships example data ({n} file(s)), which was not used. {selected}")
        return ("No bundled demo data",
                f"{cfg['tool_name']} ships no test or demo data of its own. {selected}")

    if not any_run_executed(cfg):
        selected = (f"STRhub Verified selected {ds_name} as the reference dataset, "
                    "but it was not processed because the documented command stopped before running.")
        if not td.get("known"):
            return ("Reference dataset selected (not executed)", selected)
        if td.get("present"):
            n = td.get("count") or 0
            return ("Repository test data not used",
                    f"The repository ships example data ({n} file(s)), which was not used. {selected}")
        return ("No bundled demo data",
                f"{cfg['tool_name']} ships no test or demo data of its own. {selected}")

    verdict = cfg.get("verdict") or {}
    ran_bundled_example = (
        (verdict.get("basis") == "example" and documented_run_executed(cfg))
        or (
            not gates.get("runs")
            and assisted.get("execution_basis") == "example"
            and bool(
                ((assisted.get("execution_trace") or {}).get("run") or {}).get("executed")
                or assisted.get("passed")
                or (assisted.get("gates") or {}).get("runs")
            )
        )
    )
    if ran_bundled_example:
        n = td.get("count") or 0
        count_note = f" ({n} file(s) detected in checkout)" if td.get("present") and n else ""
        return (
            "Repository bundled example data",
            f"STRhub Verified executed the repository's own bundled example data{count_note}; "
            "no external public reference sample was substituted for this run.",
        )

    used = (f"STRhub Verified supplied {ds_name} as the reference input for this "
            "verification run. Users replicating this result should use the same or "
            "equivalent publicly available reference material.")
    if not td.get("known"):
        return ("Reference input", used)
    if td.get("present"):
        n = td.get("count") or 0
        return ("Repository test data not used",
                f"The repository ships example data ({n} file(s)), which this run did not "
                f"use: the gates above ran on STRhub's reference dataset. {used}")
    return ("No bundled demo data",
            f"{cfg['tool_name']} ships no test or demo data of its own. {used}")


def execution_finding_established(report: dict) -> bool | None:
    """Presentation status for new reports; historical blocks remain unchanged.

    This is not authorization. The engine/publisher separately revalidate the
    full evidence; a rendering flag never grants permission to execute.
    """
    if "procedure_validation" not in report:
        return None
    review, verdict = report.get("procedure_review") or {}, report.get("verdict") or {}
    gates = report.get("gates") or {}
    build_failed_reviewed = (
        review.get("install_ready") is True
        and gates.get("available") is True
        and gates.get("installs") is False
        and verdict.get("code") == "fails"
    )
    reviewed = (review.get("may_say_runs") is True
                or build_failed_reviewed
                or (review.get("example_ready") is True and verdict.get("basis") == "example"))
    return bool((report.get("procedure_validation") or {}).get("valid") and reviewed
                and verdict.get("code") in ("runs", "fails")
                and verdict.get("basis") not in ("strhub_infra", "scope", "strhub"))


def conclusion_items_for(cfg: dict) -> list[tuple[str, str]]:
    """The certificate's closing claims, each one derived from a gate.

    This used to be four fixed paragraphs asserting success with the numbers
    interpolated, so a run that stopped at Installs was certified as "installs
    and executes without error ... generated a structurally valid output file",
    with "0 loci" and a read depth of "0 at —" as the only hint that nothing
    had run. A PDF travels on its own, detached from the page and the log; it
    may not say the opposite of the report it renders.
    """
    assisted = cfg.get("assisted_run") or {}
    assisted_note = None
    if assisted.get("passed") is True:
        n_adj = len(assisted.get("adjustments") or [])
        assisted_note = (
            "Automated verification with adjustments",
            f"Although the literal documented procedure did not complete unchanged, the automated "
            f"assisted track executed the pinned commit end-to-end (with no source patches applied by STRhub) using "
            f"{n_adj} standard environment/CLI adjustment(s) and produced structurally valid output.",
        )

    if cfg.get("execution_finding_established") is False:
        items = [("Procedure not established",
                  "The recorded gate observations do not establish whether the documented procedure succeeded or failed."),
                 ("Observations retained",
                  "The supplied run and output observations remain in the report; they do not replace procedure evidence.")]
        verdict = cfg.get("verdict") or {}
        if verdict.get("title") and verdict.get("reason"):
            items.append((f"Verdict: {verdict['title']}", verdict["reason"]))
        if assisted_note:
            items.append(assisted_note)
        else:
            items.append(("Reproducibility not established",
                          "These observations are insufficient to establish a reproducible documented execution finding."))
        return items
    verdict = cfg.get("verdict") or {}
    if verdict.get("basis") == "example":
        # The repository's own example decided: nothing here is about
        # STRhub's sample, so nothing here speaks of loci or reference data.
        ok = verdict.get("code") == "runs"
        items = [("Reproduces its own example" if ok else "Does not reproduce its own example",
                  f"{cfg['tool_display']} installs with the commands its repository documents, in a clean "
                  "ubuntu-22.04 environment at the pinned commit. The example its documentation shows, run on "
                  "the data the repository ships, "
                  + ("produced its output." if ok else
                     "stopped before producing its output. The messages it printed are in the execution log."))]
        if verdict.get("title") and verdict.get("reason"):
            items.append((f"Verdict: {verdict['title']}", verdict["reason"]))
        items.append(("Reproducibility statement",
                      "The documented installation and the documented example command, executed at the "
                      "pinned commit in the described environment, are sufficient to reproduce this "
                      "verification result independently."))
        return items
    stats = cfg.get("stats") or {}
    top_loci = stats.get("top_loci_by_depth", [])
    n_loci = stats.get("distinct_str_loci", 0)
    max_depth = stats.get("max_sequence_depth", 0)
    deepest_locus = top_loci[0][0] if top_loci else "-"
    fmt = (cfg.get("declared_format") or "").strip()
    fmt_label = f"{fmt} " if fmt and fmt not in ("—", "-") else ""
    ds_name = (cfg.get("dataset") or {}).get("name") or "a public reference dataset"
    where = "a clean ubuntu-22.04 environment at the pinned commit"
    gates = dict(cfg.get("gates") or {})
    verdict = cfg.get("verdict") or {}

    a_passed = assisted.get("passed") is True

    if gates.get("runs"):
        ran = ("Runs end-to-end",
               f"{cfg['tool_display']} installs and executes without error in {where}.")
    elif gates.get("installs"):
        if a_passed:
            ran = ("Literal command stopped before completion",
                   f"{cfg['tool_display']} installs in {where}, and the literal command as written "
                   "in the repository stopped before finishing; STRhub then executed the automated "
                   "run with suggested adjustments reported above.")
        else:
            ran = ("Does not run end-to-end",
                   f"{cfg['tool_display']} installs in {where}, but the documented command "
                   "stopped with an error before finishing. The messages it printed are in "
                   "the execution log; Section 4 shows how far it got.")
    else:
        if a_passed:
            ran = ("Literal installation stopped before completion",
                   f"The environment for {cfg['tool_display']} did not finish building from the "
                   "literal steps in the repository alone; STRhub then executed the automated run "
                   "with suggested documentation adjustments reported above.")
        else:
            ran = ("Does not install",
                   f"The environment for {cfg['tool_display']} could not be built from the "
                   "declared install steps, so nothing further was attempted.")

    a_gates = dict(assisted.get("gates") or {}) if a_passed else {}
    a_outs = ((assisted.get("content_detail") or {}).get("outputs") or []) if a_passed else []
    a_stats = a_outs[0].get("stats") or {} if a_outs and isinstance(a_outs[0], dict) else {}
    eff_content = bool(gates.get("content") or a_gates.get("content"))
    eff_io = bool(gates.get("io") or a_gates.get("io"))
    eff_loci = n_loci if gates.get("content") else (a_stats.get("distinct_str_loci") or a_stats.get("distinct_loci") or 0)

    if eff_content:
        # The panel the dataset covers, as the registry names it.
        panel_label = ((cfg.get("dataset") or {}).get("panel_label")
                       or (datasets_lib.resolve(str(cfg.get("input_type") or "")) or {}).get("panel_label")
                       or "recognizable STR loci")
        produced_title = (
            "Produces plausible output"
            if gates.get("content")
            else "Produces plausible output (with adjustments)"
        )
        produced = (produced_title,
                    f"The tool generated a structurally valid {fmt_label}output file containing "
                    f"{eff_loci} distinct recognizable loci ({panel_label}); structural plausibility "
                    f"checks verify output format and locus presence, not genotype validity or "
                    f"completeness across every listed locus.")
    elif eff_io:
        produced_title = (
            "Produces output in the declared format"
            if gates.get("io")
            else "Produces output in the declared format (with adjustments)"
        )
        produced = (produced_title,
                    f"The tool wrote a non-empty {fmt_label}file. Output generated; STR content "
                    "not verified automatically.")
    else:
        produced = ("No output produced",
                    "No file in the declared format was written, so nothing could be checked "
                    "for structure or content. This says the run did not get that far; it is "
                    "not a finding about the quality of the software.")

    items = [ran]
    if verdict.get("title") and verdict.get("reason"):
        items.append((f"Verdict: {verdict['title']}", verdict["reason"]))
    if assisted_note:
        items.append(assisted_note)
    items.append(produced)
    if gates.get("installs") or a_passed:
        repro = (
            "Repeatability of this verification run",
            "The pinned commit, declared base environment, executed installation and "
            "analysis commands, reference input metadata, and CI logs recorded in this "
            "report document the procedure attempted. Base image and unpinned package "
            "versions can change over time, so exact reproduction requires matching "
            "those dependency versions.",
        )
    else:
        repro = (
            "Repeatability of this build attempt",
            "The pinned commit, declared base environment, executed installation "
            "commands, carrier Dockerfile, and CI build log recorded in this report "
            "document the build attempt. Because base image and system package versions "
            "are not pinned by the commands, exact long-term reproduction is not "
            "guaranteed; the documented analysis command was not executed.",
        )

    items += [
        test_data_item(cfg, ds_name),
        repro,
    ]
    return items


def _is_non_shell_command_snippet(cmd: str | None) -> bool:
    """True when a command string is an interactive R/Python expression rather than a shell CLI command."""
    import re as _re
    trimmed = str(cmd or "").strip()
    if not trimmed:
        return False
    if _re.match(r"^[A-Za-z_.][A-Za-z0-9_.$]*\s*<-\s*", trimmed):
        return True
    if _re.match(r"^[A-Za-z_.][A-Za-z0-9_.$]*\s+=\s+[A-Za-z_.][A-Za-z0-9_.:]*\s*\(", trimmed):
        return True
    if _re.match(r"^(?:library|require|source|install\.packages|BiocManager::\w+|devtools::\w+|remotes::\w+)\s*\(", trimmed):
        return True
    if _re.match(r"^[A-Za-z_.][A-Za-z0-9_.]*\s*\(", trimmed) and not _re.match(r"^(?:Rscript|R|python3?|perl|bash|sh)\b", trimmed):
        return True
    return False


def is_non_shell_library_call(cfg: dict) -> bool:
    """True when the evaluated repository documents an interactive library or R
    function package rather than a standalone command-line executable."""
    import re as _re
    proc_rev = cfg.get("procedure_review") or {}
    assisted = cfg.get("assisted_run") or {}
    if proc_rev.get("blocker") == "non_shell_api" or assisted.get("skip_reason_code") == "non_cli_library":
        return True
    skip_reason = str(assisted.get("skip_reason") or "")
    verdict_reason = str((cfg.get("verdict") or {}).get("reason") or "")
    if _re.search(r"interactive library|R function API|non-shell API", f"{skip_reason} {verdict_reason}", _re.I):
        return True
    evidence = cfg.get("evidence") or []
    cmd_ev = next((e for e in evidence if isinstance(e, dict) and e.get("claim") == "run_command"), None)
    raw_cmd = str((cmd_ev or {}).get("text") or (cfg.get("run") or {}).get("cmd") or cfg.get("clean_raw_cmd") or "").strip()
    if raw_cmd and _is_non_shell_command_snippet(raw_cmd):
        return True
    has_r_desc = any(
        isinstance(e, dict)
        and e.get("claim") == "install_method"
        and str(e.get("path") or "").endswith("DESCRIPTION")
        and str(e.get("text") or "").strip().lower() == "r"
        for e in evidence
    )
    if has_r_desc and (not raw_cmd or _is_non_shell_command_snippet(raw_cmd)):
        return True
    return False


def is_capillary_fsa_report(cfg: dict) -> bool:
    """True when the evaluated repository targets capillary electrophoresis
    (`.fsa`/`.hid`) signal files rather than MPS/NGS sequencing reads."""
    import re as _re
    proc_rev = cfg.get("procedure_review") or {}
    ev_prop = ((proc_rev.get("evidence") or {}).get("proposal") or {}) if isinstance(proc_rev, dict) else {}
    unsup = ((ev_prop.get("input_type") or {}).get("unsupported") or {}) if isinstance(ev_prop, dict) else {}
    unsup_kinds = list(unsup.get("kinds") or []) if isinstance(unsup, dict) else []
    if "fsa" in unsup_kinds:
        return True
    skip_reason = str((cfg.get("assisted_run") or {}).get("skip_reason") or "")
    verdict_reason = str((cfg.get("verdict") or {}).get("reason") or "")
    if _re.search(r"capillary electrophoresis|\.fsa/\.hid", f"{skip_reason} {verdict_reason}", _re.I):
        return True
    if cfg.get("input_type") or (cfg.get("input_contract") or {}).get("type"):
        return False
    evidence = cfg.get("evidence") or []
    has_fsa = any(
        isinstance(e, dict)
        and e.get("claim") == "example_data"
        and _re.search(r"\.(?:fsa|hid)$", str(e.get("path") or ""), _re.I)
        for e in evidence
    )
    has_ngs = any(
        isinstance(e, dict)
        and e.get("claim") == "example_data"
        and _re.search(r"\.(?:bam|cram|f(?:ast)?q)(?:\.gz)?$", str(e.get("path") or ""), _re.I)
        for e in evidence
    )
    return bool(has_fsa and not has_ngs)


def has_undetermined_input_gap(cfg: dict) -> bool:
    """True when no supported or unsupported input format was identified in
    documentation (so stopping pre-execution is a documentation/CLI gap rather
    than an unsupported-dataset scope boundary of STRhub)."""
    if is_non_shell_library_call(cfg) or is_capillary_fsa_report(cfg):
        return False
    proc_rev = cfg.get("procedure_review") or {}
    assisted = cfg.get("assisted_run") or {}
    if proc_rev.get("blocker") == "non_shell_api" or assisted.get("skip_reason_code") == "non_cli_library":
        return False
    if proc_rev.get("blocker") == "input_undetermined" or assisted.get("skip_reason_code") == "input_undetermined":
        return True
    if cfg.get("input_type") or (cfg.get("input_contract") or {}).get("type"):
        return False
    ev_prop = ((proc_rev.get("evidence") or {}).get("proposal") or {}) if isinstance(proc_rev, dict) else {}
    it_prop = ev_prop.get("input_type") if isinstance(ev_prop, dict) else None
    if isinstance(it_prop, dict) and not it_prop.get("best") and not it_prop.get("unsupported"):
        if proc_rev.get("blocker") == "missing_input" or assisted.get("skip_reason_code") == "unsupported_input_type":
            return True
    return False


def has_pre_fix_false_scope_gap(cfg: dict) -> bool:
    """True when a historical pre-fix report record set `basis: 'scope'` or
    `step1.code: 'ours'` solely due to a missing literal build block, HTML
    comment in README, or unresolved usage synopsis."""
    import re as _re
    if is_non_shell_library_call(cfg) or is_capillary_fsa_report(cfg):
        return False
    skip_code = str((cfg.get("assisted_run") or {}).get("skip_reason_code") or "")
    if skip_code in (
        "unresolved_placeholders",
        "no_run_command",
        "no_standard_installer",
        "platform_undeclared",
        "input_undetermined",
    ):
        return True
    v_reason = str((cfg.get("verdict") or {}).get("reason") or "").strip()
    is_genuine_scope_skip = not has_undetermined_input_gap(cfg) and skip_code in (
        "unsupported_input_type",
        "non_cli_library",
        "hardware_or_license",
        "runner_resource_boundary",
        "dockerignore_present",
    )
    if (
        not is_genuine_scope_skip
        and _re.match(r"^No repository document shows an installation this profile can transcribe literally", v_reason, _re.I)
        and ".dockerignore" not in v_reason.lower()
    ):
        return True
    return False


def is_cli_mapping_pause(cfg: dict) -> bool:
    """True when pre-execution stopped on a concrete command-line tool solely
    because automated single-sample flag substitution could not map its
    arguments without guessing (as opposed to missing documentation steps,
    non-CLI libraries, unsupported input modalities, or hardware/GUI limits)."""
    if (
        has_undetermined_input_gap(cfg)
        or has_pre_fix_false_scope_gap(cfg)
        or is_non_shell_library_call(cfg)
        or is_capillary_fsa_report(cfg)
    ):
        return False
    gates = cfg.get("gates") or {}
    verdict = cfg.get("verdict") or {}
    code = verdict.get("code")
    step1 = cfg.get("step1") or {}
    assisted = cfg.get("assisted_run") or {}
    if _strict_runs(verdict, gates) or assisted.get("passed") or assisted.get("attempted"):
        return False
    if code in ("fails", "out_of_scope") or step1.get("code") == "cannot_tell":
        return False
    skip_code = str(assisted.get("skip_reason_code") or "")
    if skip_code in (
        "unsupported_input_type",
        "non_cli_library",
        "hardware_or_license",
        "runner_resource_boundary",
        "dockerignore_present",
    ):
        return False
    proc_rev = cfg.get("procedure_review") or {}
    blocker = str(proc_rev.get("blocker") or "")
    if blocker in ("missing_input", "non_shell_api", "install_profile_unsupported"):
        return False
    v_low = str(verdict.get("reason") or "").lower()
    s_low = str(assisted.get("skip_reason") or "").lower()
    if "interactive library function call" in v_low or "interactive library function call" in s_low:
        return False
    if ".dockerignore" in v_low or ".dockerignore" in s_low:
        return False
    status_code = verdict.get("status_code") or proc_rev.get("status_code")
    if status_code == "FAILED_AMBIGUOUS_CLI":
        return True
    if blocker in (
        "command_profile_unsupported",
        "input_not_substituted",
        "prerequisite_profile_unsupported",
        "working_directory_changed",
        "command_changed",
        "flag_injected",
        "flag_dropped",
    ):
        return True
    return any(
        phrase in v_low
        for phrase in (
            "cannot be mapped to a single shared sample",
            "outside the closed input substitution table",
            "cannot establish that the cited command reads",
            "input list cardinality is not changed",
        )
    )


def is_genuine_scope_boundary(cfg: dict) -> bool:
    """Authoritative predicate for `"Outside automated scope"`: true only for
    genuine runner boundaries (GPU, GUI, OS, license, `.dockerignore`),
    unsupported input/cohort modalities (FAST5/POD5, `.fsa`/`.hid`, MAF,
    mandatory cohort/trio), or interactive non-CLI library packages."""
    gates = dict(cfg.get("gates") or {})
    verdict = cfg.get("verdict") or {}
    assisted = cfg.get("assisted_run") or {}
    step1 = cfg.get("step1") or {}
    code = verdict.get("code")
    if (
        _strict_runs(verdict, gates)
        or assisted.get("passed") is True
        or assisted.get("attempted") is True
        or code == "fails"
    ):
        return False
    if is_non_shell_library_call(cfg) or is_capillary_fsa_report(cfg):
        return True
    if (
        has_undetermined_input_gap(cfg)
        or has_pre_fix_false_scope_gap(cfg)
        or is_cli_mapping_pause(cfg)
    ):
        return False
    skip_code = str(assisted.get("skip_reason_code") or "")
    if skip_code in (
        "unsupported_input_type",
        "non_cli_library",
        "hardware_or_license",
        "runner_resource_boundary",
        "dockerignore_present",
    ):
        return True
    if step1.get("code") == "cannot_tell":
        return False
    proc_rev = cfg.get("procedure_review") or {}
    return bool(
        code == "out_of_scope"
        or proc_rev.get("blocker") == "missing_input"
        or step1.get("code") == "ours"
        or verdict.get("basis") in ("strhub_infra", "scope", "strhub")
        or (
            not step1.get("code")
            and cfg.get("execution_finding_established") is False
            and code not in ("undetermined", "fails")
        )
    )


def plain_conclusion_items_for(cfg: dict) -> list[tuple[str, str]]:
    """Short, everyday-language conclusion in four bullet topics for a reader
    with no software or version-control background (no git/commit/Docker/CLI jargon)."""
    gates = dict(cfg.get("gates") or {})
    verdict = cfg.get("verdict") or {}
    assisted = cfg.get("assisted_run") or {}
    step1 = cfg.get("step1") or {}
    code = verdict.get("code")
    strict_runs = _strict_runs(verdict, gates)
    a_passed = assisted.get("passed") is True
    a_attempted = assisted.get("attempted") is True
    a_installs = bool((assisted.get("gates") or {}).get("installs"))
    cli_pause = is_cli_mapping_pause(cfg)
    non_cli_lib = is_non_shell_library_call(cfg)
    capillary_fsa = is_capillary_fsa_report(cfg)
    ours = is_genuine_scope_boundary(cfg)

    if strict_runs:
        t1 = (
            "Yes. The software installed and ran from start to finish without errors, producing valid results."
            if not cfg.get("errors_reported")
            else "Yes. The software ran from start to finish and produced valid results, while printing warning messages along the way."
        )
        t2 = "Yes. An independent person can follow the published instructions as written and obtain results."
    elif a_passed:
        t1 = (
            "Yes. The authors' original software runs from start to finish and produces valid results "
            "with no source patches applied by STRhub."
        )
        t2 = (
            "Not quite as written today, because minor setup details are missing. Following the "
            "step-by-step guide in Section 2, anyone can install and run it today."
        )
    elif a_attempted and a_installs:
        t1 = (
            "In our second automated check with standard setup adjustments (Section 2), the software "
            "installed properly, then stopped with an error while running. This does not prove the software "
            "is broken; it shows an extra reference file or manual setting is still required."
        )
        t2 = (
            "Not yet. Essential steps are missing or incomplete in the public instructions, and even with "
            "standard setup adjustments (with no source patches applied by STRhub) the analysis stopped before finishing "
            "(see the terminal error in Section 2)."
        )
    elif a_attempted:
        t1 = (
            "Not tested on data in this automated check. Even in our second automated attempt with "
            "standard setup adjustments (Section 2), initial installation still stopped with an error "
            "on a clean computer."
        )
        t2 = (
            "Not yet for a direct automated setup: even with standard setup adjustments (with no source patches "
            "applied by STRhub), installation stopped before finishing on a clean computer (see the terminal error "
            "in Section 2)."
        )
    elif cli_pause:
        t1 = (
            "The environment built cleanly when applicable, and automated setup paused because the "
            "documented options could not be linked unambiguously to one reference sample without guessing. "
            "This is an automated mapping boundary, not a fault in the software."
            if gates.get("installs")
            else "Not executed automatically because the documented options could not be linked unambiguously "
            "to one reference sample without guessing. This is an automated mapping boundary, not a fault in the software."
        )
        t2 = (
            "Our automated single-sample check could not map the documented options without guessing; "
            "manual review by a person can verify execution directly."
        )
    elif ours:
        if non_cli_lib:
            t1 = (
                "Not executed automatically as a standalone program because this package provides "
                "functions to load inside an interactive analysis environment (such as R or Python). "
                "This is not a fault in the software."
            )
        else:
            t1 = (
                "Not evaluated automatically due to a technical boundary of our test system (such as "
                "special hardware, visual interface, or input format). This is not a fault in the software."
            )
        t2 = "Our automated system could not check them from start to finish; manual review by a person may be needed."
    elif code == "undetermined" and gates.get("installs") and not documented_run_executed(cfg):
        t1 = (
            "The software installed properly, but the documented command was not run: an input file "
            "or a value it needs is missing from the public instructions (see Section 1). This does "
            "not mean the software does not work."
        )
        t2 = (
            "Not yet. The software installs from the public instructions, but the documented command "
            "cannot run as written until the missing input or value is provided (see Section 1)."
        )
    elif code == "undetermined":
        t1 = (
            "Not tested automatically: the evaluator could not establish a complete executable "
            "procedure from the inspected documentation. This does not mean the software does not work."
        )
        t2 = (
            "Not established by this automated profile. Review the cited instructions and the "
            "evaluator limitations in Section 1."
        )
    elif gates.get("installs"):
        t1 = (
            "The software installed properly, then stopped with an error while running. This does "
            "not prove the software is broken; it shows the analysis did not finish on a clean computer."
        )
        t2 = (
            "Not as written today: an outside user following only the current public instructions "
            "encounters an error before reaching the end (see Section 1)."
        )
    else:
        t1 = (
            "Not tested yet because the initial installation stopped before finishing on a clean "
            "computer. This does not prove the software is defective."
        )
        t2 = (
            "Not as written today: an outside user following only the current public instructions "
            "encounters an error during installation (see Section 1)."
        )

    ds_desc = dataset_full_description(cfg.get("dataset"), cfg.get("input_type"))
    if (verdict.get("basis") == "example" and code == "runs") or (a_passed and assisted.get("execution_basis") == "example"):
        t3 = "Tested on the example data provided directly by the authors."
    elif (verdict.get("basis") == "example" and documented_run_executed(cfg)) or (
        a_attempted and a_installs and assisted.get("execution_basis") == "example"
    ):
        t3 = "Attempted on the example data provided directly by the authors, stopping before a final result file was produced."
    elif strict_runs or a_passed:
        t3 = (
            f"Tested on public reference dataset: {ds_desc}."
            if ds_desc
            else "Tested on an independent public reference sample."
        )
    elif (gates.get("installs") and code == "fails") or (a_attempted and a_installs):
        t3 = (
            f"Attempted on public reference dataset ({ds_desc}), stopping before a final result file was produced."
            if ds_desc
            else "Attempted on an independent public reference sample, stopping before a final result file was produced."
        )
    else:
        t3 = "No biological samples were processed during this automated check."

    t4 = (
        "Checks only whether the software can be installed and run. Not a comparative benchmark, "
        "and does not evaluate biological genotype accuracy, concordance, or forensic/clinical validity."
    )

    return [
        ("Does the software work?", t1),
        ("Are the current instructions enough to use it from start to finish?", t2),
        ("What data was it tested on?", t3),
        ("What does this report NOT evaluate?", t4),
    ]


def interpret_result_items_for(cfg: dict, terminal_lines: list[str] | None = None) -> list[tuple[str, str]]:
    """Plain-language translation of what the terminal / exit code / gate outcome
    means for a reader with no programming background (kept separate from the
    methodological disclaimer)."""
    import re as _re
    gates = dict(cfg.get("gates") or {})
    verdict = cfg.get("verdict") or {}
    assisted = cfg.get("assisted_run") or {}
    step1 = cfg.get("step1") or {}
    code = verdict.get("code")
    strict_runs = _strict_runs(verdict, gates)
    a_passed = assisted.get("passed") is True
    a_attempted = assisted.get("attempted") is True
    eff_gates = (assisted.get("gates") or {}) if a_attempted else gates
    eff_installs = bool(eff_gates.get("installs"))
    eff_runs = bool(eff_gates.get("runs"))
    eff_io = bool(eff_gates.get("io"))

    term_blob = "\n".join(terminal_lines or [])
    m_exits = list(_re.finditer(r"\[exit\s+(\d+)\]", term_blob))
    exit_code = int(m_exits[-1].group(1)) if m_exits else None

    if strict_runs or a_passed:
        ran_on_example = (
            (strict_runs and verdict.get("basis") == "example")
            or (not strict_runs and a_passed and assisted.get("execution_basis") == "example")
        )
        return [
            (
                "Execution return code (`exit 0`)",
                "Return code `exit 0` confirms that the command-line process completed from start to finish without execution errors.",
            ),
            (
                "Observed verification outcome",
                (
                    (
                        "The software installed directly from its repository documentation, processed the bundled example data, and generated its expected output."
                        if ran_on_example
                        else "The software installed directly from its repository documentation, processed the reference sample, and generated a valid output file."
                    )
                    if strict_runs
                    else (
                        "Literal repository instructions omitted minor environment or invocation details; after applying the standard adjustments in Section 2 (with no source patches applied by STRhub), the software installed, executed its bundled example end-to-end, and generated valid output."
                        if ran_on_example
                        else "Literal repository instructions omitted minor environment or invocation details; after applying the standard adjustments in Section 2 (with no source patches applied by STRhub), the software installed, executed end-to-end, and generated valid output."
                    )
                ),
            ),
            (
                "Implications for reproducibility and technical review",
                (
                    "An independent third party can install and execute the software directly on a clean system by following the published repository documentation."
                    if strict_runs
                    else (
                        "The upstream source code executes its bundled example end-to-end using the environment and invocation steps documented in Section 2."
                        if ran_on_example
                        else "The upstream source code executes end-to-end on independent data using the environment and invocation steps documented in Section 2."
                    )
                ),
            ),
        ]

    if exit_code == 137:
        return [
            (
                "Terminal return code (`[exit 137]`)",
                "Return code `exit 137` indicates that the process exceeded the memory allocation of the standardized automated runner (6 GB RAM) and was terminated by the operating system.",
            ),
            (
                "Implications for reproducibility and technical review",
                "This outcome reflects an infrastructure boundary of the standardized automated runner rather than a defect in the software; Manual Verification (Level 3) can evaluate it in an appropriate environment.",
            ),
        ]

    if exit_code == 124:
        return [
            (
                "Terminal return code (`[exit 124]`)",
                "Return code `exit 124` indicates that execution exceeded the maximum time allocation of the automated runner and was terminated.",
            ),
            (
                "Implications for reproducibility and technical review",
                "This outcome reflects a run-time ceiling on the automated runner rather than a defect in the scientific method.",
            ),
        ]

    if a_attempted or code == "fails":
        shown = str(exit_code) if (exit_code is not None and exit_code != 0) else "1"
        conda_conflict = bool(
            _re.search(
                r"UnsatisfiableError|LibMambaUnsatisfiableError|Could not solve for environment specs|PackagesNotFoundError|conflicts with any installable versions",
                term_blob,
                _re.I,
            )
        )
        dep_conflict = bool(
            _re.search(
                r"ResolutionImpossible|No matching distribution found for|Requires-Python",
                term_blob,
                _re.I,
            )
        )
        m_missing = _re.search(
            r"([^\s:'\"`]+\.(?:fasta|fa|fna|bed|bam|cram|vcf|tsv|csv|json|txt|gz|groovy|py|jar|sh|config|yaml|yml))\s+(?:could not be found|does not exist)",
            term_blob,
            _re.I,
        ) or _re.search(
            r"(?:Output directory|Input directory|Directory|File)\s+['\"`]?([^\s'\"`!]+)['\"`]?\s+does not exist",
            term_blob,
            _re.I,
        ) or _re.search(
            r"(?:No such file or directory|cannot open(?:\s+file)?|FileNotFoundError)[^:\n]*:\s*['\"`]?([^\s'\"`\n]+)",
            term_blob,
            _re.I,
        )
        missing_file = None
        if m_missing and not m_missing.group(1).startswith("/etc/ssl/"):
            missing_file = _re.sub(r"^/(?:opt/tool|app)/", "", m_missing.group(1).strip("'\"`(),.;:"))

        archive_dl_fail = diagnose_log.has_download_failure(term_blob)
        if not eff_installs:
            if archive_dl_fail:
                cause = (
                    "Installation stopped during compilation while fetching or extracting an external dependency "
                    "archive declared in the upstream build files (for example a retired download mirror or invalid tarball)."
                )
            elif conda_conflict:
                # The environment file the log shows being created, by its own path.
                m_env = _re.search(r"(?:conda|mamba|micromamba)\s+env\s+(?:create|update)\b[^\n]*?(?:-f|--file)[ =]['\"]?([^\s'\"]+)",
                                   term_blob)
                env_file = f" (`{m_env.group(1)}`)" if m_env else ""
                cause = (
                    f"Installation stopped during environment resolution: the repository's Conda specification{env_file} "
                    "declares version constraints that currently conflict (`UnsatisfiableError`) "
                    "and cannot be installed automatically on a clean system."
                )
            elif dep_conflict:
                cause = (
                    "Installation stopped during dependency resolution: the declared library or Python version "
                    "constraints conflict with packages currently available on a clean system."
                )
            else:
                cause = (
                    "Installation stopped during environment construction due to an undeclared system library, "
                    "unavailable download URL, or missing prerequisite build step on a clean system."
                )
        elif missing_file:
            cause = (
                f"Execution aborted because a required resource (`{missing_file}`) was neither provisioned "
                "by the setup procedure nor present after installation."
            )
        elif eff_runs and not eff_io:
            cause = "Although the command exited cleanly, no valid output records were written in the expected format."
        else:
            cause = (
                "The software installed and initiated execution, then terminated with a console error before completing "
                "the analysis (shown in the recorded terminal)."
            )

        first = (
            (
                "Output validation after process completion",
                "The process completed without a runtime error code, without generating a non-empty output file in the declared format.",
            )
            if (eff_runs and not eff_io)
            else (
                f"Terminal return code (`[exit {shown}]`)",
                f"While `exit 0` denotes normal completion, `exit {shown}` indicates that an error occurred and execution terminated early.",
            )
        )
        return [
            first,
            ("Identified technical cause", cause),
            (
                "Implications for reproducibility and technical review",
                "This result does not evaluate the scientific validity of the underlying method; it documents that "
                "an independent execution on a clean environment halts at this stage and requires manual environment preparation or updated documentation.",
            ),
        ]

    cli_pause = is_cli_mapping_pause(cfg)
    if cli_pause:
        v_reason_cli = str(verdict.get("reason") or "").strip()
        cli_body = (
            f"Automated execution stopped before launching the command due to an automated input-mapping boundary: {v_reason_cli}"
            if v_reason_cli
            else "Automated execution stopped before launching the command because the documented arguments could not be mapped unambiguously to a single reference sample without guessing."
        )
        return [
            ("Absence of execution terminal transcript", cli_body),
            (
                "Implications for reproducibility and technical review",
                "This outcome reflects an automated argument-mapping boundary rather than a defect in the software; "
                "Manual Verification (Stage 3) can evaluate the command directly.",
            ),
        ]

    non_cli_lib_interp = is_non_shell_library_call(cfg)
    capillary_fsa_interp = is_capillary_fsa_report(cfg)
    ours = (
        non_cli_lib_interp
        or capillary_fsa_interp
        or (
            not has_undetermined_input_gap(cfg)
            and not has_pre_fix_false_scope_gap(cfg)
            and step1.get("code") != "cannot_tell"
            and (
                step1.get("code") == "ours"
                or code == "out_of_scope"
                or verdict.get("basis") in ("strhub_infra", "scope", "strhub")
            )
        )
    )
    if ours:
        v_reason_ours = str(verdict.get("reason") or "").strip()
        v_low = v_reason_ours.lower()
        skip_code_ours = str(assisted.get("skip_reason_code") or "")
        skip_reason_ours = str(assisted.get("skip_reason") or "").strip()
        proc_rev = cfg.get("procedure_review") or {}
        blocker_ours = str(proc_rev.get("blocker") or "")
        ev_prop = ((proc_rev.get("evidence") or {}).get("proposal") or {}) if isinstance(proc_rev, dict) else {}
        unsup_info = ((ev_prop.get("input_type") or {}).get("unsupported") or {}) if isinstance(ev_prop, dict) else {}
        unsup_kinds = list(unsup_info.get("kinds") or []) if isinstance(unsup_info, dict) else []

        if (
            non_cli_lib_interp
            or blocker_ours == "non_shell_api"
            or skip_code_ours == "non_cli_library"
            or "interactive library" in v_low
            or "interactive library" in skip_reason_ours.lower()
        ):
            ours_body = (
                "Automated execution was not initiated because this repository provides an interactive library "
                "or function API rather than a standalone command-line executable."
            )
        elif capillary_fsa_interp:
            ours_body = (
                "Automated execution was not initiated because the documented procedure operates on "
                "capillary electrophoresis signal files (.fsa/.hid), "
                "for which no public single-sample reference dataset is registered in the standardized runner."
            )
        elif unsup_kinds or blocker_ours == "missing_input" or skip_code_ours == "unsupported_input_type" or "no reference sample" in v_low:
            kind_map = {
                "signal": "raw nanopore signal data (FAST5/POD5)",
                "fsa": "capillary electrophoresis signal files (.fsa/.hid)",
                "cohort": "multi-sample case-control cohort inputs",
                "vcf": "pre-called variant files (VCF)",
                "maf": "multiple-alignment files (MAF)",
            }
            modality_txt = kind_map.get(unsup_kinds[0] if unsup_kinds else "", "an unsupported input modality")
            ours_body = (
                f"Automated execution was not initiated because the documented procedure operates on {modality_txt}, "
                "for which no public single-sample reference dataset is registered in the standardized runner."
            )
        elif "requires_gpu" in v_low or "cuda" in v_low or "gpu" in v_low:
            ours_body = (
                "Automated execution was not initiated because the procedure requires GPU hardware outside "
                "the standardized CPU-only evaluation runner."
            )
        elif "requires_gui" in v_low or "graphical" in v_low or "display" in v_low:
            ours_body = (
                "Automated execution was not initiated because the procedure requires an interactive graphical "
                "display outside the headless evaluation runner."
            )
        elif "requires_license" in v_low or "license" in v_low:
            ours_body = (
                "Automated execution was not initiated because the procedure requires proprietary licensing "
                "or restricted reference assets."
            )
        elif v_reason_ours:
            ours_body = f"Automated execution was not initiated due to an evaluator scope boundary: {v_reason_ours}"
        elif skip_reason_ours:
            ours_body = f"Automated execution was not initiated. {skip_reason_ours}"
        else:
            ours_body = (
                "Automated execution was not initiated due to a scope boundary of the standardized "
                "container evaluation environment."
            )
        return [
            (
                "Absence of execution terminal transcript",
                ours_body,
            ),
            (
                "Implications for reproducibility and technical review",
                "This outcome reflects an infrastructure or dataset boundary of the automated runner rather than a defect in the software.",
            ),
        ]

    skip_code = str(assisted.get("skip_reason_code") or "")
    skip_reason = str(assisted.get("skip_reason") or "").strip()
    v_reason = str(verdict.get("reason") or "").strip()
    missing_blocks = list(step1.get("missing_text") or [])
    has_hardcoded_evidence = (
        skip_code == "hardcoded_script_paths"
        or "edit paths inside" in skip_reason.lower()
        or "hardcoded" in skip_reason.lower()
    )
    if has_hardcoded_evidence:
        no_exec_body = (
            skip_reason
            or "Container execution was not initiated because scripts shipped in the repository contain hardcoded local file paths."
        )
    elif v_reason:
        suffix = f" Missing documentation blocks: {', '.join(missing_blocks)}." if missing_blocks else ""
        no_exec_body = f"Container execution was not initiated. Detected cause at this commit: {v_reason}{suffix}"
    elif skip_reason:
        no_exec_body = f"Container execution was not initiated. {skip_reason}"
    elif missing_blocks:
        no_exec_body = (
            "Container execution was not initiated because the repository documentation at this commit "
            f"is missing required copyable blocks: {', '.join(missing_blocks)}."
        )
    else:
        no_exec_body = (
            "Container execution was not initiated because the repository documentation at this commit "
            "omits complete copyable installation or execution commands."
        )

    return [
        (
            "Absence of execution terminal transcript",
            no_exec_body,
        ),
        (
            "Implications for reproducibility and technical review",
            "This outcome does not indicate a defect in the source code; it records that the public documentation at this commit "
            "does not yet provide sufficient self-contained steps for direct third-party execution.",
        ),
    ]


def install_meaning(faults: list[str]) -> list[tuple[str, str]]:
    """What a failed build means for each reader, in their own terms."""
    run = ("A build from source at this commit stopped in a clean environment; the "
           "observed build log lines are cited below.")
    review = ("Nothing ran, so this says nothing about the software's output. It "
              "records that this build attempt stopped at the Installs stage and "
              "cites the observed build log lines below.")
    return [("If you are trying to run it", run),
            ("If you are reviewing a paper", review),
            ("If you maintain it", diagnose_log.install_fault_sentence(faults))]
