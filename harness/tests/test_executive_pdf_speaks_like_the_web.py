"""The executive PDF says what the web report says.

The PDF circulates on its own, attached to a review, so a reader holding it
and a reader on the page must meet the same verdict, in the same words and
colour: a green "PASS" beside a run the web calls "Runs with standard
adjustments" (amber) told a reviewer the opposite of the page. It also names
the one commit it holds for, sends the reader to the interactive report, and
keeps container internals (mount paths, exit codes, raw coordinates,
diagnostic ids) out of a document written for people who do not program.

Fixtures are a fictitious tool and repository; nothing here is read off a
real README.
"""
import copy
import json
import pathlib
import re

import pytest

pytest.importorskip("reportlab")
import generate_pdf as gp  # noqa: E402
from reportlab.platypus import Paragraph, Table  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
SHA = "9c41e07d2b6a5f3e8c1d0a4b7e2f9d6c3b8a1e05"
TRIAL = "tr_k3m9xq2p_a7b4c1"

MANIFEST = f"""
tool:
  name: loopscan
  version: {SHA[:7]}
source:
  repo: https://github.com/example-lab/loopscan
  ref: {SHA}
report:
  slug: loopscan-ont
environment:
  os:
  - ubuntu-22.04
  source: documented
run:
  cmd: loopscan call reads.bam --ref genome.fa --loci panel.bed -o calls.tsv
inputs:
  type: ont-bam-hg38
outputs:
- path: calls.tsv
  format: tsv
"""

ALL_GATES = dict.fromkeys(("available", "installs", "runs", "io", "content"), True)


def _report(**over) -> dict:
    rep = {
        "mode": "trial",
        "tool": {"name": "loopscan", "version": SHA[:7]},
        "source": {"repo": "https://github.com/example-lab/loopscan", "ref": SHA,
                   "ref_resolved": SHA, "committed": "2026-02-11T09:30:00Z"},
        "environment": {"os": ["ubuntu-22.04"], "source": "documented"},
        "generated": "2026-12-01T10:00:00+00:00",
        "gates": {"available": True, "installs": True, "runs": False, "io": False, "content": False},
        "level": "installs",
        "verdict": {
            "code": "undetermined", "title": "Could not be determined", "basis": "recipe",
            "reason": "The proposed way of running this tool did not work (cmd_not_found). "
                      "That may be STRhub's reading of the README rather than the tool.",
        },
        "step1": {"code": "cannot_tell", "missing": [], "missing_text": []},
        "diagnostics": {"external": [{"id": "cmd_not_found", "severity": "error",
                                      "title": "Command not found: loopscan", "examples": ["loopscan"]}]},
        "needed_beyond_repo": [
            "Test data: no sample from the repository was used, so a public reference sample stood in.",
            "A reference genome (GRCh38 / hg38): the command names one, and STRhub supplied the public reference copy.",
        ],
        "provenance": {"derived": {"command_rewrites": [
            {"original": "reads.bam", "replacement": "/data/in/input.bam"},
            {"original": "genome.fa", "replacement": "/data/ref/hg38.fa"},
        ]}},
        "assisted_run": {
            "attempted": True, "evaluated": True, "passed": True, "level": "content",
            "gates": dict(ALL_GATES),
            "adjustments": [{
                "rule_id": "entry_point_not_on_path",
                "category": "environment",
                "what_failed_strict": "The install steps built the environment but left the `loopscan` "
                                      "entry point outside `$PATH`.",
                "adjustment_applied": "Installed the package at the verified commit (`pip install .`).",
                "author_fix": "List `pip install .` as the last installation step in the README.",
            }],
            "verified_commands": {
                "install": ["pip install ."],
                "run": "loopscan call /data/in/input.bam --ref /data/ref/hg38.fa --loci /data/in/regions.bed -o calls.tsv",
            },
            "io_detail": {"outputs": [{"format": "tsv", "records": 88, "resolved": "calls.tsv",
                                       "checks": {"non_empty": True, "parses_as_tsv": True, "confined": True}}]},
            "content_detail": {"outputs": [{"resolved": "calls.tsv", "stats": {
                "rows": 88, "regions_given": 20, "regions_hit": 19, "malformed_rows": 0,
                "str_loci": ["chr4:1000-1100", "chr7:2000-2060"],
                "top_loci_by_depth": [["chr4:1000-1100", 40]],
            }}]},
        },
    }
    rep.update(over)
    return rep


def _cfg(tmp_path, monkeypatch, report: dict | None = None) -> dict:
    (tmp_path / "reports").mkdir(exist_ok=True)
    (tmp_path / "reports" / "loopscan-ont.json").write_text(json.dumps(report or _report()))
    (tmp_path / "manifest.yml").write_text(MANIFEST)
    # An index.json next to the manifest keeps the catalogue lookup local.
    (tmp_path / "index.json").write_text(json.dumps({"tools": []}))
    monkeypatch.chdir(tmp_path)
    return gp.load_config(str(tmp_path / "manifest.yml"), str(ROOT / "datasets" / "index.json"),
                          publishable=False, dispatch_id=TRIAL)


def _text(flowables) -> str:
    out: list[str] = []

    def walk(f):
        if isinstance(f, (list, tuple)):
            for x in f:
                walk(x)
        elif isinstance(f, Paragraph):
            out.append(f.getPlainText())
        elif isinstance(f, Table):
            for row in f._cellvalues:
                for cell in row:
                    walk(cell)
        elif getattr(f, "_content", None):
            walk(f._content)

    walk(flowables)
    return "\n".join(out)


def _pages(pdf: pathlib.Path) -> int:
    return len(re.findall(rb"/Type\s*/Page\b", pdf.read_bytes()))


# ── The verdict, as the web shows it ─────────────────────────────────────────

def test_a_level2_pass_is_amber_and_says_what_the_web_says(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path, monkeypatch)
    assert gp._verdict_badge(cfg) == ("Runs with standard adjustments", "amber")
    text = _text(gp.build_executive_summary_pdf(cfg))
    assert "Runs with standard adjustments" in text
    assert "Installed · Could not start execution (incomplete command)" in text
    assert "Runs end-to-end and produces valid output (1 adjustment(s))" in text
    assert "0 source-code files modified" in text
    assert "a minor documentation adjustment, not a software defect" in text
    for line in ("What was missing:", "Adjustment applied in Level 2:", "Suggested repository change:"):
        assert line in text
    assert "What this run needed beyond the repository" in text


@pytest.mark.parametrize("mutate,expected", [
    (lambda r: r.update(verdict={"code": "runs"}, gates=dict(ALL_GATES), assisted_run={}, diagnostics={}),
     ("Runs as documented", "green")),
    (lambda r: r.update(verdict={"code": "runs"}, gates=dict(ALL_GATES), assisted_run={}),
     ("Runs as documented (errors reported)", "amber")),
    (lambda r: r["assisted_run"].update(passed=False, gates={"available": True, "installs": True}),
     ("Stopped while running", "red")),
    (lambda r: r["assisted_run"].update(passed=False, gates={"available": True}),
     ("Stopped during setup", "red")),
    (lambda r: r["assisted_run"].update(passed=False, gates={"available": True, "installs": True, "runs": True}),
     ("No valid output", "red")),
    (lambda r: r.update(assisted_run={}, gates={"available": True}),
     ("Could not start (missing steps)", "red")),
    (lambda r: r.update(assisted_run={}, verdict={"code": "out_of_scope", "basis": "scope"}),
     ("Outside automated scope", "grey")),
    (lambda r: r.update(instrument="curated"),
     ("Not verified as documented", "grey")),
])
def test_the_badge_follows_the_web_rule_for_every_outcome(tmp_path, monkeypatch, mutate, expected):
    rep = _report()
    mutate(rep)
    assert gp._verdict_badge(_cfg(tmp_path, monkeypatch, rep)) == expected


def test_a_manual_record_for_the_commit_sets_the_badge_without_touching_the_gates(tmp_path, monkeypatch):
    rep = _report()
    rep["assisted_run"].update(passed=False, gates={"available": True, "installs": True})
    cfg = _cfg(tmp_path, monkeypatch, rep)
    cfg["manual_report"] = {"verdict": {"code": "runs"}, "source": {"ref_resolved": SHA}}
    assert gp._verdict_badge(cfg) == ("Runs with manual setup", "tealSoft")
    text = _text(gp.build_executive_summary_pdf(cfg))
    assert "Works end-to-end · Step-by-step guide ready" in text
    cfg["manual_report"] = {"verdict": {"code": "fails"}, "source": {"ref_resolved": SHA}}
    assert gp._verdict_badge(cfg) == ("Requires code fix", "red")


@pytest.mark.parametrize("gates,verdict,step1,expected", [
    ({"available": True, "installs": True}, {"code": "undetermined"}, {},
     "Installed · Could not start execution (incomplete command)"),
    ({"available": True}, {"code": "undetermined"}, {"code": "cannot_tell"},
     "Could not start · Missing copyable steps in documentation"),
    ({"available": True, "installs": True}, {"code": "fails"}, {},
     "Installed · Stopped with an error while running"),
    ({"available": True, "installs": True, "runs": True}, {"code": "fails"}, {},
     "Ran · No valid output file"),
    ({"available": True}, {"code": "fails"}, {}, "Stopped during installation"),
    ({"available": True}, {"code": "out_of_scope", "basis": "scope"}, {},
     "Could not start · Outside standard automated runner"),
    (dict(ALL_GATES), {"code": "runs"}, {}, "Runs end-to-end and produces valid output"),
])
def test_level1_reads_like_the_web_cover(gates, verdict, step1, expected):
    assert gp._level1_state({"gates": gates, "verdict": verdict, "step1": step1}) == expected


# ── What a reader who does not program should not meet ──────────────────────

def test_no_container_internals_or_engine_jargon(tmp_path, monkeypatch):
    text = _text(gp.build_executive_summary_pdf(_cfg(tmp_path, monkeypatch)))
    for jargon in ("cmd_not_found", "exit 0", "return code", "That may be STRhub's reading",
                   "/data/in/", "/data/ref/", "Input substitutions", "PASS", "SKIPPED"):
        assert jargon not in text, jargon
    assert not re.search(r"chr\w+:\d+-\d+", text), "raw coordinates belong to the web annex"
    assert "19/20 reference panel loci hit" in text


def test_scope_is_stated_once(tmp_path, monkeypatch):
    text = _text(gp.build_executive_summary_pdf(_cfg(tmp_path, monkeypatch)))
    assert text.count("Scope and limitations") == 1
    assert text.count("It does not evaluate biological accuracy") == 1
    assert "SCOPE AND NOT EVALUATED" not in text


def test_a_stopped_level2_is_not_called_a_documentation_gap(tmp_path, monkeypatch):
    rep = _report()
    rep["assisted_run"].update(passed=False, gates={"available": True, "installs": True})
    text = _text(gp.build_executive_summary_pdf(_cfg(tmp_path, monkeypatch, rep)))
    assert "not a software defect" not in text
    assert "Documentation / invocation adjustments tried" in text
    assert "0 source-code files modified in both runs" in text


# ── The commit it holds for, and the way back to the page ───────────────────

def test_the_pdf_is_anchored_to_its_commit_and_links_the_web_report(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path, monkeypatch)
    text = _text(gp.build_executive_summary_pdf(cfg))
    assert SHA[:7] in text and SHA in text and "committed 2026-02-11" in text
    assert "This exact commit only." in text
    assert "Later commits are not covered" in text
    url = f"https://strhub.app/verified/trial/{TRIAL}"
    assert url in text
    assert "copyable step-by-step commands" in text and "Dockerfile" in text

    out = gp.render_executive_pdf(cfg, tmp_path / "exec.pdf")
    # The footer carries the link on every page, after the body's own links.
    assert _pages(out) == 3
    assert out.read_bytes().count(f"/URI ({url})".encode()) >= 2 + 3


def test_a_standard_level2_run_reads_on_three_pages(tmp_path, monkeypatch):
    """Page 1 answers, page 2 explains the levels and what to ask, page 3 holds
    the run's setup, the evidence and the scope."""
    pypdf = pytest.importorskip("pypdf")
    out = gp.render_executive_pdf(_cfg(tmp_path, monkeypatch), tmp_path / "exec.pdf")
    pages = [re.sub(r"\s+", " ", pg.extract_text() or "") for pg in pypdf.PdfReader(str(out)).pages]
    assert len(pages) == 3
    assert "1. Executive summary in plain language" in pages[0]
    assert "What does this report NOT evaluate?" in pages[0]
    # Pages 2 on open with the running header, then their first section.
    for page in pages[1:]:
        assert page.startswith(f"STRhub Verified loopscan {SHA[:7]} · Executive Reproducibility Summary")
    assert "2. Verification progression on this commit" in pages[1]
    assert "3. What to ask the authors" in pages[1] and "For authors:" in pages[1]
    assert "4. What this run needed beyond the repository" in pages[2]
    assert "5. Output evidence and verification data" in pages[2] and "6. Scope and limitations" in pages[2]


def test_section_numbers_follow_the_sections_present(tmp_path, monkeypatch):
    rep = _report()
    rep.update(assisted_run={}, gates={"available": True}, needed_beyond_repo=[],
               verdict={"code": "undetermined", "basis": "procedure"})
    rep.pop("diagnostics")
    story = gp.build_executive_summary_pdf(_cfg(tmp_path, monkeypatch, rep))
    heads = [f.getPlainText() for f in _flowables(story) if isinstance(f, Paragraph) and f.style.name == "x_h2"]
    numbered = sorted((int(h.split(".", 1)[0]), h) for h in heads)
    assert [n for n, _ in numbered] == list(range(1, len(heads) + 1)), heads
    assert numbered[-1][1].endswith("Scope and limitations")
    assert not any("What this run needed" in h for h in heads)


@pytest.mark.parametrize("mutate", [
    lambda r: r.update(verdict={"code": "runs"}, gates=dict(ALL_GATES), assisted_run={}),
    lambda r: r["assisted_run"].update(passed=False, gates={"available": True, "installs": True}),
    lambda r: r.update(assisted_run={"attempted": False, "evaluated": True, "passed": False,
                                     "skip_reason": "No safe documentation-only adjustment applied."},
                       gates={"available": True}),
    lambda r: r.update(assisted_run={}, verdict={"code": "out_of_scope", "basis": "scope"}),
])
def test_every_outcome_renders_compactly(tmp_path, monkeypatch, mutate):
    rep = _report()
    mutate(rep)
    out = gp.render_executive_pdf(_cfg(tmp_path, monkeypatch, rep), tmp_path / "exec.pdf")
    assert 2 <= _pages(out) <= 3


# ── How it looks: a sober reading document ──────────────────────────────────

def _flowables(story):
    """Every flowable in the story, inside keep-together groups and table cells."""
    stack = list(story)
    while stack:
        f = stack.pop()
        if isinstance(f, (list, tuple)):
            stack.extend(f)
            continue
        yield f
        if getattr(f, "_content", None):
            stack.extend(f._content)
        if isinstance(f, Table):
            for row in f._cellvalues:
                stack.extend(c for c in row if not isinstance(c, str))


def _hexval(value) -> str:
    return gp.colors.HexColor(value).hexval() if isinstance(value, str) else value.hexval()


TEALS = {_hexval(h) for h in ("#0F766E", "#00909c", "#0d9488")}


def test_type_stays_readable(tmp_path, monkeypatch):
    story = gp.build_executive_summary_pdf(_cfg(tmp_path, monkeypatch))
    paras = [f for f in _flowables(story) if isinstance(f, Paragraph)]
    sizes = [p.style.fontSize for p in paras]
    assert min(sizes) >= 9, "nothing below 9 pt outside the footer"
    for p in paras:
        for inline in re.findall(r'size="([\d.]+)"', p.text):
            assert float(inline) >= 9, p.text
    body = [p for p in paras if p.style.fontSize == 10 and p.style.fontName == "Helvetica"]
    assert len(body) >= 10 and {p.style.leading for p in body} == {15.5}, "body text: 10 pt at line-height 1.55"


def test_teal_marks_headers_section_titles_and_links_only(tmp_path, monkeypatch):
    story = gp.build_executive_summary_pdf(_cfg(tmp_path, monkeypatch))
    body = story[2:]   # after the page template switch and the logo header
    for f in _flowables(body):
        if isinstance(f, Paragraph):
            assert "◆" not in f.text
            without_links = re.sub(r"<a [^>]*>", "", f.text)
            for hex_ in re.findall(r"#[0-9A-Fa-f]{6}", without_links):
                assert _hexval(hex_) not in TEALS, f.text
            if f.style.textColor.hexval() in TEALS:
                assert f.style.name == "x_h2" and re.match(r"\d+\. ", f.getPlainText()), f.text
        if isinstance(f, Table):
            for cmd in f._linecmds:
                assert cmd[0] in ("LINEABOVE", "LINEBELOW", "BOX"), cmd[0]
                assert _hexval(cmd[4]) not in TEALS
            for cmd in f._bkgrndcmds:
                assert cmd[0] == "BACKGROUND", "no banded rows"
                assert _hexval(cmd[3]) not in TEALS
    rules = [f for f in _flowables(story) if isinstance(f, gp.HRFlowable)]
    assert [_hexval(r.color) for r in rules] == [_hexval("#0F766E")], "one teal rule, under the page-1 header"


def test_no_near_black_and_the_result_is_text(tmp_path, monkeypatch):
    story = gp.build_executive_summary_pdf(_cfg(tmp_path, monkeypatch))
    dark = {_hexval(h) for h in ("#000000", "#111827", "#1F2937")}
    for f in _flowables(story):
        if isinstance(f, Paragraph):
            assert f.style.textColor.hexval() not in dark, f.text
            for hex_ in re.findall(r"#[0-9A-Fa-f]{6}", f.text):
                assert _hexval(hex_) not in dark, f.text
    result = next(f for f in _flowables(story) if isinstance(f, Paragraph)
                  and "Runs with standard adjustments" in f.text)
    assert 'color="#B45309"' in result.text and "Helvetica-Bold" in result.text
    assert "Reached in Level 2 · 0 source-code files modified" in result.getPlainText()


def test_gate_words_are_charcoal_and_grey(tmp_path, monkeypatch):
    rep = _report()
    rep["assisted_run"].update(passed=False, gates={"available": True, "installs": True})
    story = gp.build_executive_summary_pdf(_cfg(tmp_path, monkeypatch, rep))
    cells = [f.text for f in _flowables(story) if isinstance(f, Paragraph)
             and re.search(r">(Completed|Failed|Not attempted|Not established)<", f.text)]
    assert cells
    assert all(re.search(r'color="#(475569|334155|64748B|9CA3AF)"', c) for c in cells), cells


def test_a_chained_command_prints_whole_on_its_own_line(tmp_path, monkeypatch):
    rep = _report()
    rep["assisted_run"]["adjustments"][0]["author_fix"] = (
        "Add `apt-get update && apt-get install -y libbz2-dev` to the build notes."
    )
    text = _text(gp.build_executive_summary_pdf(_cfg(tmp_path, monkeypatch, rep)))
    assert "Suggested repository change: Add the following command to the build notes:" in text
    assert "$ apt-get update && apt-get install -y libbz2-dev" in text
    assert "and and" not in text


# ── Plain text from markdown-ish strings ─────────────────────────────────────

@pytest.mark.parametrize("raw,expected", [
    ("package (`setup.py`), leaving scripts off `$PATH`.", "package (setup.py), leaving scripts off $PATH."),
    ("run`tool --x` now", "run tool --x now"),
    ("`a` and `b`", "a and b"),
])
def test_backticks_are_read_in_pairs(raw, expected):
    assert gp._plain_inline(raw) == gp.esc(expected)


# ── The strings themselves ──────────────────────────────────────────────────

def test_every_mirrored_string_is_the_web_locale_text():
    """WEB_EN copies the web's English strings. Where the web checkout sits
    next to this one (a developer machine), hold every copy to its source."""
    locale = ROOT.parent / "strhub-web" / "lib" / "i18n" / "locales" / "en" / "verified.ts"
    if not locale.is_file():
        pytest.skip("strhub-web checkout not beside this one")
    src = locale.read_text()
    for key, value in gp.WEB_EN.items():
        last = key.rsplit(".", 1)[-1]
        assert f"{last}: {json.dumps(value, ensure_ascii=False)}" in src, key
