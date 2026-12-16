"""The certificate's words travel with the report.

The PDF used to hold its executive summary, its closing lists and its
conclusion as literals of its own; the page could only reword them. Now
report.py writes them into the JSON (certificate_text.certificate_for) and
the PDF prints that block, so a reviewer holding the page and the PDF reads
one text, and this test can hold them to it."""
import json
import pathlib
import subprocess
import sys

import pytest
import yaml

import certificate_text as ct

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _run_report(tmp_path, runs="fail"):
    doc = yaml.safe_load((ROOT / "harness" / "testdata" / "fixtures" / "proposed" / "strspy" / "manifest.yml").read_text())
    manifest = tmp_path / "manifest.yml"
    manifest.write_text(yaml.safe_dump(doc, sort_keys=False))
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)}
    res = subprocess.run([sys.executable, str(ROOT / "harness" / "report.py"), "--manifest", str(manifest),
                          "--available", "pass", "--installs", "pass", "--runs", runs,
                          "--io", str(tmp_path / "no-io.json"), "--content", str(tmp_path / "no-content.json"),
                          "--matrix", str(tmp_path / "no-matrix.json"),
                          "--example", str(tmp_path / "no-example.json")],
                         cwd=str(ROOT), capture_output=True, text=True, env=env)
    assert res.returncode == 0, res.stderr
    written = json.loads((ROOT / "reports" / "strspy-ont.json").read_text())
    badge = json.loads((ROOT / "reports" / "strspy-ont.badge.json").read_text())
    md = (ROOT / "reports" / "strspy-ont.summary.md").read_text()
    html = (ROOT / "reports" / "strspy-ont.html").read_text()
    for p in (ROOT / "reports").glob("strspy-ont.*"):
        p.unlink()
    return written, badge, md, html, manifest


def test_the_report_carries_the_certificate_and_the_badge_says_the_same(tmp_path):
    written, badge, md, html, _ = _run_report(tmp_path)
    cert = written["certificate"]
    assert cert["schema"] == ct.CERTIFICATE_SCHEMA
    # This call hands report.py no procedure review. Synthetic
    # gate outcomes cannot turn it into a documented execution finding.
    assert cert["label"] == badge["message"] == "Could not be determined"
    assert cert["reached"] == "Installs"
    assert cert["summary"]["reached"] == "Installs, 2/5 gates passed"
    assert cert["summary"]["why"] == written["verdict"]["reason"]
    assert cert["summary"]["purpose"] == ct.PURPOSE and cert["summary"]["not_evaluated"] == ct.NOT_EVALUATED
    expected_lims = ct.limitations_for(input_type="ont-bam-hg38", executed=True)
    assert cert["out_of_scope"] == ct.OUT_OF_SCOPE and cert["limitations"] == expected_lims
    assert cert["scope"] == {"statement": ct.SCOPE_STATEMENT, "not": ct.SCOPE_NOT, "disclaimer": ct.DISCLAIMER}
    titles = [c["title"] for c in cert["conclusion"]]
    assert titles[:2] == ["Procedure not established", "Observations retained"]
    assert any(t.startswith("Verdict: Could not be determined") for t in titles)
    # The copies print the same closing lists.
    for text in (md, html):
        for item in ct.OUT_OF_SCOPE + expected_lims:
            assert item in text


def test_the_certificate_prints_the_block_the_report_carries(tmp_path, monkeypatch):
    # The CI job that gates every run installs no renderer; the PDF half of
    # this test runs where reportlab is, the JSON half everywhere.
    pytest.importorskip("reportlab")
    import generate_pdf
    written, _, _, _, manifest = _run_report(tmp_path)
    # The PDF reads reports/<slug>.json from the working directory.
    reports = tmp_path / "reports"; reports.mkdir()
    (reports / "strspy-ont.json").write_text(json.dumps(written))
    monkeypatch.chdir(tmp_path)
    cfg = generate_pdf.load_config(str(manifest), str(ROOT / "datasets" / "index.json"), publishable=True)
    assert cfg["certificate"]["conclusion"] == written["certificate"]["conclusion"]
    assert cfg["headline"] == written["certificate"]["label"]
    # And what the PDF would derive on its own is the same text: the block is
    # not a second opinion.
    assert [(c["title"], c["body"]) for c in written["certificate"]["conclusion"]] == ct.conclusion_items_for(cfg)


def test_failed_run_with_valid_partial_output_preserves_monotonic_gates_and_writes_report(tmp_path):
    """Regression for P1: if a tool writes a valid output file and then crashes
    (`--runs failure`), `gates['io']` must remain False so `presentation_errors`
    never aborts `report.py` with `Stage 1: io without runs`."""
    doc = yaml.safe_load((ROOT / "harness" / "testdata" / "fixtures" / "proposed" / "strspy" / "manifest.yml").read_text())
    manifest = tmp_path / "manifest.yml"
    manifest.write_text(yaml.safe_dump(doc, sort_keys=False))

    io_json = tmp_path / "io_external.json"
    io_json.write_text(json.dumps({
        "gate": "io",
        "passed": True,
        "outputs": [{"resolved": "calls.tsv", "format": "tsv", "passed": True, "records": 5}],
    }))
    content_json = tmp_path / "content_external.json"
    content_json.write_text(json.dumps({"gate": "content", "applicable": True, "passed": True, "outputs": []}))

    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)}
    res = subprocess.run(
        [
            sys.executable, str(ROOT / "harness" / "report.py"),
            "--manifest", str(manifest),
            "--available", "pass",
            "--installs", "pass",
            "--runs", "failure",
            "--io", str(io_json),
            "--content", str(content_json),
            "--matrix", str(tmp_path / "no-matrix.json"),
            "--example", str(tmp_path / "no-example.json"),
        ],
        cwd=str(ROOT), capture_output=True, text=True, env=env,
    )
    try:
        assert res.returncode == 0, res.stderr
        written = json.loads((ROOT / "reports" / "strspy-ont.json").read_text())
        assert written["gates"]["runs"] is False
        assert written["gates"]["io"] is False
        assert written["gates"]["content"] is False
        assert written["level"] == "installs"
    finally:
        for p in (ROOT / "reports").glob("strspy-ont.*"):
            p.unlink()


def test_truncated_or_corrupt_gzip_output_never_aborts_report_preview_or_gates(tmp_path):
    """Regression for P1: a truncated (`EOFError`) or corrupt (`zlib.error`) `.gz`
    file in `out_external/` must never crash `build_output_preview`, `check_io.py`,
    `check_content.py`, or `report.py`."""
    import gzip
    import check_content
    import check_io
    import report as report_mod

    out_dir = tmp_path / "out_external"
    out_dir.mkdir()
    full_gz = gzip.compress(b"##fileformat=VCF4.2\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS1\nchr1\t100\t.\tA\tAT\t.\tPASS\t.\tGT\t0/1\n" * 8)

    # 1) Truncated mid-stream gzip -> raises EOFError if uncaught
    trunc_path = out_dir / "calls.vcf.gz"
    trunc_path.write_bytes(full_gz[: len(full_gz) // 2])
    assert report_mod.build_output_preview(out_dir, ["calls.vcf.gz"], leg="external") is None

    manifest_doc = yaml.safe_load((ROOT / "harness" / "testdata" / "fixtures" / "proposed" / "strspy" / "manifest.yml").read_text())
    manifest_doc["report"] = {"slug": "synth-gz-probe"}
    manifest_doc["outputs"] = [{"path": "calls.vcf.gz", "format": "vcf"}]
    manifest = tmp_path / "manifest_vcf.yml"
    manifest.write_text(yaml.safe_dump(manifest_doc, sort_keys=False))

    io_res_trunc = check_io.check(str(manifest), str(out_dir))
    assert io_res_trunc["passed"] is False
    ct_res_trunc = check_content.check(str(manifest), str(out_dir))
    assert ct_res_trunc["passed"] is False

    # 2) Corrupt deflate payload -> raises zlib.error if uncaught
    corrupt_bytes = bytearray(full_gz)
    corrupt_bytes[14] ^= 0xFF
    corrupt_bytes[15] ^= 0xFF
    trunc_path.write_bytes(bytes(corrupt_bytes))
    assert report_mod.build_output_preview(out_dir, ["calls.vcf.gz"], leg="external") is None
    io_res_corrupt = check_io.check(str(manifest), str(out_dir))
    assert io_res_corrupt["passed"] is False
    ct_res_corrupt = check_content.check(str(manifest), str(out_dir))
    assert ct_res_corrupt["passed"] is False

    # 3) End-to-end report.py execution with truncated .vcf.gz in --out-external
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)}
    res = subprocess.run(
        [
            sys.executable, str(ROOT / "harness" / "report.py"),
            "--manifest", str(manifest),
            "--available", "pass",
            "--installs", "pass",
            "--runs", "failure",
            "--out-external", str(out_dir),
            "--io", str(tmp_path / "no-io.json"),
            "--content", str(tmp_path / "no-content.json"),
            "--matrix", str(tmp_path / "no-matrix.json"),
            "--example", str(tmp_path / "no-example.json"),
        ],
        cwd=str(ROOT), capture_output=True, text=True, env=env,
    )
    try:
        assert res.returncode == 0, res.stderr
        assert (ROOT / "reports" / "synth-gz-probe.json").is_file()
    finally:
        for p in (ROOT / "reports").glob("synth-gz-probe.*"):
            p.unlink()

