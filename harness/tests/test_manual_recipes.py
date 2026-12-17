"""Unit and contract tests for Ubuntu 22.04 manual verification recipes (`manual_recipes/*.yml`)."""
from __future__ import annotations

import pathlib
import re
import subprocess
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "harness"))

import manual_record  # noqa: E402
import publish_manual  # noqa: E402
import run_manual_recipe  # noqa: E402

RECIPES_DIR = ROOT / "manual_recipes"
FULL_SHA_RE = re.compile(r"^[0-9a-f]{40}$")

PROSE_KEYS = (
    "tool_name",
    "os",
    "base",
    "without_preparation",
    "summary",
    "failure_summary",
    "plain_summary",
    "proposed_fix_note",
)


def _init_dummy_repo(tmp_path: pathlib.Path, repo_url: str = "https://github.com/example/strtool") -> tuple[pathlib.Path, str]:
    co = tmp_path / "checkout"
    co.mkdir()
    subprocess.run(["git", "-C", str(co), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(co), "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", str(co), "config", "user.name", "Tester"], check=True)
    subprocess.run(["git", "-C", str(co), "remote", "add", "origin", repo_url], check=True)
    (co / "README.md").write_text("# strtool\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(co), "add", "README.md"], check=True)
    subprocess.run(["git", "-C", str(co), "commit", "-q", "-m", "init"], check=True)
    sha = subprocess.check_output(["git", "-C", str(co), "rev-parse", "HEAD"], text=True).strip()
    return co, sha


def test_manual_record_pre_recorded_and_per_locus_files(tmp_path: pathlib.Path) -> None:
    co, sha = _init_dummy_repo(tmp_path)
    out_data = tmp_path / "tool_out"
    out_data.mkdir()
    for loc, reads in (("CSF1PO", 75), ("TH01", 82), ("TPOX", 64), ("vWA", 91)):
        (out_data / f"{loc}.txt").write_text(
            f"#Locus\t{loc}\n#Sample\tAllele\tProb\tTotalReads\ninput.bam\t11.0/12.0\t1.0\t{reads}\n",
            encoding="utf-8",
        )
    bundle = tmp_path / "bundle"
    notes = tmp_path / "notes.yml"
    notes.write_text(
        yaml.safe_dump({
            "tool_name": "DummySensor",
            "os": "Ubuntu 22.04 LTS (x86_64 container)",
            "base": "Ubuntu 22.04 LTS",
            "dataset_type": "illumina-bam-hg38",
            "dataset_label": "Illumina BAM (hg38), NA12878",
        }),
        encoding="utf-8",
    )
    rep = manual_record.record_manual_run(
        slug="dummysensor",
        repo="https://github.com/example/strtool",
        checkout=co,
        cmd="dummysensor -i /data/in/BamList.txt -o /data/out",
        out_dir=bundle,
        version="v1.0",
        expected_sha=sha,
        output_dir=out_data,
        regions_file=ROOT / "datasets" / "illumina-bam-hg38" / "loci.bed",
        notes_path=notes,
        pre_recorded=(0, "Typed 4 forensic STR loci cleanly.\n"),
        ci_run="https://github.com/Tfronta/strhub-verified-next/actions/runs/12345",
    )
    assert rep["verdict"]["code"] == "runs"
    assert rep["level"] == "content"
    assert rep["gates"]["io"] is True
    assert rep["gates"]["content"] is True
    assert rep["ci_run"] == "https://github.com/Tfronta/strhub-verified-next/actions/runs/12345"
    validated = publish_manual.validate_bundle(bundle, "dummysensor")
    assert validated["environment"]["os"] == ["Ubuntu 22.04 LTS (x86_64 container)"]


def test_manual_record_fasta_output_is_honest_four_of_five(tmp_path: pathlib.Path) -> None:
    co, sha = _init_dummy_repo(tmp_path)
    out_data = tmp_path / "fasta_out"
    out_data.mkdir()
    (out_data / "contigs.str.fa").write_text(
        ">Block1 ATAT 10 20 60\nACGTACGTATATATATATATATATATATACGTACGT\n"
        ">Block2 CAGCAG 8 15 39\nACGTCAGCAGCAGCAGCAGCAGCAGCAGACGT\n",
        encoding="utf-8",
    )
    bundle = tmp_path / "bundle_fa"
    rep = manual_record.record_manual_run(
        slug="dummyfasta",
        repo="https://github.com/example/strtool",
        checkout=co,
        cmd="extend_strs /data/in/sample.fastq > /data/out/contigs.str.fa",
        out_dir=bundle,
        version="v0.1",
        expected_sha=sha,
        output_dir=out_data,
        output_glob="**/*.fa",
        pre_recorded=(0, "Assembled 2 STR contigs.\n"),
    )
    assert rep["verdict"]["code"] == "runs"
    assert rep["gates"]["io"] is True
    assert rep["gates"]["content"] is False
    assert rep["level"] == "io"


def test_all_committed_manual_recipes_follow_ubuntu_and_typography_contracts() -> None:
    recipe_files = sorted(RECIPES_DIR.glob("*.yml"))
    for rp in recipe_files:
        data = yaml.safe_load(rp.read_text(encoding="utf-8"))
        assert isinstance(data, dict), f"{rp.name}: must be YAML mapping"
        assert data.get("slug") == rp.stem, f"{rp.name}: slug must match filename"
        assert str(data.get("repo", "")).startswith("https://github.com/"), f"{rp.name}: invalid repo URL"
        assert FULL_SHA_RE.match(str(data.get("sha", ""))), f"{rp.name}: sha must be full 40-char lowercase hex"
        os_str = str(data.get("os", ""))
        assert "Ubuntu 22.04" in os_str, f"{rp.name}: os must declare Ubuntu 22.04, got {os_str!r}"
        ds = str(data.get("dataset_type") or "")
        assert (ROOT / "datasets" / ds / "dataset.yml").is_file(), f"{rp.name}: unknown dataset_type {ds!r}"
        assert str(data.get("cmd") or "").strip(), f"{rp.name}: missing cmd"
        assert str(data.get("setup_script") or "").strip(), f"{rp.name}: missing setup_script"

        # Check typography rules: zero em-dashes and zero '&' in prose/recommendations/i18n
        prose_blobs: list[str] = []
        for k in PROSE_KEYS:
            if data.get(k):
                prose_blobs.append(str(data[k]))
        for rec in data.get("recommendations") or []:
            prose_blobs.append(str(rec))
        for why in data.get("why") or []:
            prose_blobs.append(str(why))
        for fitem in data.get("files") or []:
            if isinstance(fitem, dict):
                prose_blobs.append(str(fitem.get("path") or ""))
                prose_blobs.append(str(fitem.get("replaces") or ""))
        i18n = data.get("i18n") or {}
        assert "es" in i18n and "pt" in i18n, f"{rp.name}: must include es and pt i18n blocks"
        for lang in ("es", "pt"):
            blk = i18n[lang]
            for k in ("plain_why", "without_preparation", "reason", "base", "proposed_fix_note"):
                if blk.get(k):
                    prose_blobs.append(str(blk[k]))
            for rec in blk.get("recommendations") or []:
                prose_blobs.append(str(rec))

        for blob in prose_blobs:
            assert "\u2014" not in blob, f"{rp.name}: em-dash found in prose: {blob!r}"
            prose_no_code = re.sub(r"`[^`]+`", "", blob)
            assert "&" not in prose_no_code, f"{rp.name}: '&' found in prose outside commands: {blob!r}"
            assert not re.search(r"(?<!&)\s+&\s+(?!&)", blob), f"{rp.name}: '&' used as conjunction: {blob!r}"


def test_all_committed_manual_recipes_stage_inputs_cleanly(tmp_path: pathlib.Path) -> None:
    dummy_ref = tmp_path / "hg38.fa"
    dummy_ref.write_text(">chr1\nACGT\n", encoding="utf-8")
    (tmp_path / "hg38.fa.fai").write_text("chr1\t4\t6\t4\t5\n", encoding="utf-8")
    for rp in sorted(RECIPES_DIR.glob("*.yml")):
        data = yaml.safe_load(rp.read_text(encoding="utf-8"))
        in_d = tmp_path / f"in_{rp.stem}"
        ref_d = tmp_path / f"ref_{rp.stem}"
        reg = run_manual_recipe._stage_inputs(data, in_d, ref_d, dummy_ref)
        assert any(in_d.iterdir()), f"{rp.name}: staged input_dir is empty"
        if reg is not None:
            assert reg.is_file(), f"{rp.name}: regions_file missing: {reg}"
