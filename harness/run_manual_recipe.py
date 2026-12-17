"""Execute a declarative Ubuntu 22.04 manual verification recipe and produce a validated curated bundle.

Every recipe lives under `manual_recipes/<slug>.yml` and pins:
  - Official upstream `repo` URL and full 40-char `sha`
  - `setup_script` run inside a clean `ubuntu:22.04` (`linux/amd64`) container image
  - `cmd` executed inside `ubuntu:22.04` against staged STRhub reference slices (`/data/in`, `/data/ref`)
  - Methodological notes (`os`, `base`, `without_preparation`, `recommendations`, `i18n`)

Mechanical guarantees:
  1. Clones `repo` at `sha` and runs `manual_record.verify_checkout` BEFORE and AFTER execution.
  2. Executes strictly inside `ubuntu:22.04` (`linux/amd64`), eliminating host OS confounding variables.
  3. Validates outputs mechanically with `manual_record.record_manual_run` (`vcf_structure` + `content_auto`)
     and checks the resulting bundle with `publish_manual.validate_bundle` (zero personal path/host leaks).
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import content_auto  # noqa: E402
import manual_record  # noqa: E402
import publish_manual  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
RECIPES_DIR = ROOT / "manual_recipes"


def _clone_pinned_checkout(repo: str, sha: str, dest: pathlib.Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "-C", str(dest), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(dest), "remote", "add", "origin", repo], check=True)
    subprocess.run(
        ["git", "-C", str(dest), "fetch", "-q", "--depth", "1", "origin", sha],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(dest), "checkout", "-q", "--detach", "FETCH_HEAD"],
        check=True,
    )


def _generate_auxiliary_input(kind: str, spec: dict, dataset_dir: pathlib.Path, dst: pathlib.Path) -> None:
    if kind == "literal":
        dst.write_text(str(spec.get("content") or ""), encoding="utf-8")
        return

    motif_bed = dataset_dir / "regions" / "motif.bed"
    loci_bed = dataset_dir / "loci.bed"
    named_regions = content_auto.name_regions(content_auto.read_regions(motif_bed), loci_bed)

    if kind == "constrain_bed5":
        # BED3+2 (0-based half-open): chrom, start0, end, period, repeat_unit
        # ConSTRain panics if (end - start0) is not an exact integer multiple of period.
        lines: list[str] = []
        for raw in motif_bed.read_text(encoding="utf-8").splitlines():
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
            cols = s.split("\t")
            if len(cols) >= 4:
                motif = cols[3].strip()
                period = len(motif)
                start0 = int(cols[1]) - 1
                end = int(cols[2])
                if period > 0 and end > start0 and (end - start0) % period == 0:
                    lines.append(f"{cols[0]}\t{start0}\t{end}\t{period}\t{motif}")
        dst.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return

    if kind == "female_hg38_karyotype":
        karyo = {f"chr{i}": 2 for i in range(1, 23)}
        karyo["chrX"] = 2
        karyo["chrY"] = 0
        dst.write_text(json.dumps(karyo, indent=2) + "\n", encoding="utf-8")
        return

    if kind == "strsensor_loci":
        # Header + 7 columns: STRLocus Chrom Start End MotifLen NotCountedBase AsHaplotype
        motif_rows: list[tuple[str, int, int, str]] = []
        for raw in motif_bed.read_text(encoding="utf-8").splitlines():
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
            cols = s.split("\t")
            if len(cols) >= 4:
                motif_rows.append((cols[0], int(cols[1]), int(cols[2]), cols[3].strip()))
        out_lines = ["STRLocus\tChrom\tStart\tEnd\tMotifLen\tNotCountedBase\tAsHaplotype"]
        for idx, (chrom, start, end, motif) in enumerate(motif_rows):
            locus_name = named_regions[idx][3] if idx < len(named_regions) else f"{chrom}_{start}"
            locus_clean = locus_name.replace(":", "_").replace("-", "_")
            out_lines.append(f"{locus_clean}\t{chrom}\t{start}\t{end}\t{len(motif)}\t0\tNo")
        dst.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
        return

    if kind == "lobstr_trf_bed":
        # 15-column TRF table read by lobstr_index.py and GetSTRInfo.py
        lines = []
        for raw in motif_bed.read_text(encoding="utf-8").splitlines():
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
            cols = s.split("\t")
            if len(cols) >= 4:
                chrom, start_s, end_s, motif = cols[0], cols[1], cols[2], cols[3].strip().upper()
                start_i, end_i = int(start_s), int(end_s)
                period = max(1, len(motif))
                span = max(period, end_i - start_i)
                copies = round(span / period, 1)
                score = span * 2
                cnt_a = round(100 * motif.count("A") / period)
                cnt_c = round(100 * motif.count("C") / period)
                cnt_g = round(100 * motif.count("G") / period)
                cnt_t = max(0, 100 - cnt_a - cnt_c - cnt_g)
                lines.append(
                    f"{chrom}\t{start_i}\t{end_i}\t{period}\t{copies}\t{period}\t"
                    f"{start_i}\t{end_i}\t{score}\t{cnt_a}\t{cnt_c}\t{cnt_g}\t{cnt_t}\t1.85\t{motif}"
                )
        dst.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return

    if kind == "repeathmm_pa":
        # 8-column comma-separated RepeatHMM pattern file (.pa)
        motif_rows_pa: list[tuple[str, int, int, str]] = []
        for raw in motif_bed.read_text(encoding="utf-8").splitlines():
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
            cols = s.split("\t")
            if len(cols) >= 4:
                motif_rows_pa.append((cols[0], int(cols[1]), int(cols[2]), cols[3].strip().upper()))
        out_pa = ["#0.Name, 1.chr, 2.start-pos, 3.end-pos, 4.pattern, 5.strand, 6.range, 7.others"]
        for idx, (chrom, start, end, motif) in enumerate(motif_rows_pa):
            locus_name = named_regions[idx][3] if idx < len(named_regions) else f"{chrom}_{start}"
            copies = max(1, (end - start) // max(1, len(motif)))
            out_pa.append(f"{locus_name},{chrom},{start},{end},{motif},+{copies},,")
        dst.write_text("\n".join(out_pa) + "\n", encoding="utf-8")
        return

    raise ValueError(f"Unknown generated input kind: {kind!r}")


def _stage_inputs(
    recipe: dict,
    input_dir: pathlib.Path,
    ref_dir: pathlib.Path,
    ref_fasta: pathlib.Path | None,
) -> pathlib.Path | None:
    input_dir.mkdir(parents=True, exist_ok=True)
    ref_dir.mkdir(parents=True, exist_ok=True)

    dataset_type = recipe.get("dataset_type")
    if not dataset_type:
        return None
    dataset_dir = ROOT / "datasets" / str(dataset_type)
    ds_meta = yaml.safe_load((dataset_dir / "dataset.yml").read_text(encoding="utf-8"))

    def _resolve_ds_path(rel_str: str) -> pathlib.Path:
        cand = dataset_dir / rel_str
        return cand if cand.is_file() else (ROOT / rel_str)

    stage_cfg = recipe.get("stage_inputs") or {}
    data_rel = ds_meta.get("data")
    if data_rel:
        src_data = _resolve_ds_path(str(data_rel))
        fmt = str(ds_meta.get("format") or "").lower()
        default_name = (
            "input.bam"
            if fmt == "bam"
            else ("sample.fastq.gz" if str(data_rel).endswith(".gz") else "sample.fastq")
        )
        dst_name = str(stage_cfg.get("data_as") or default_name)
        dst_data = input_dir / dst_name
        shutil.copy2(src_data, dst_data)

        bai_rel = ds_meta.get("bam_index")
        if bai_rel and _resolve_ds_path(str(bai_rel)).is_file():
            src_bai = _resolve_ds_path(str(bai_rel))
            shutil.copy2(src_bai, input_dir / f"{dst_name}.bai")
            if dst_name.endswith(".bam"):
                shutil.copy2(src_bai, input_dir / f"{dst_name[:-4]}.bai")

        for alias in stage_cfg.get("extra_data_aliases") or []:
            alias_path = input_dir / str(alias)
            if not alias_path.exists():
                shutil.copy2(src_data, alias_path)
            if bai_rel and _resolve_ds_path(str(bai_rel)).is_file():
                shutil.copy2(_resolve_ds_path(str(bai_rel)), input_dir / f"{alias}.bai")

    regions_src = stage_cfg.get("regions_src")
    if regions_src:
        src_reg = ROOT / str(regions_src)
        dst_reg = input_dir / str(stage_cfg.get("regions_dst") or src_reg.name)
        shutil.copy2(src_reg, dst_reg)

    if stage_cfg.get("need_ref", False) or ds_meta.get("reference_genome"):
        if ref_fasta and ref_fasta.is_file():
            ref_name = str(stage_cfg.get("ref_as") or "hg38.fa")
            # Hardlink or symlink into ref_dir and input_dir to avoid copying 3.1 GB per tool.
            for target_dir in (ref_dir, input_dir):
                dest_fa = target_dir / ref_name
                if not dest_fa.exists():
                    try:
                        os.link(ref_fasta, dest_fa)
                    except OSError:
                        shutil.copy2(ref_fasta, dest_fa)
                fai = pathlib.Path(f"{ref_fasta}.fai")
                dest_fai = pathlib.Path(f"{dest_fa}.fai")
                if fai.is_file() and not dest_fai.exists():
                    try:
                        os.link(fai, dest_fai)
                    except OSError:
                        shutil.copy2(fai, dest_fai)
        elif stage_cfg.get("need_ref", False):
            raise FileNotFoundError(
                f"Recipe {recipe['slug']} requires reference genome (--ref-fasta hg38.fa), "
                "but no valid --ref-fasta file was supplied."
            )

    for gen in stage_cfg.get("generated_files") or []:
        _generate_auxiliary_input(
            kind=str(gen["kind"]),
            spec=gen,
            dataset_dir=dataset_dir,
            dst=input_dir / str(gen["name"]),
        )

    reg_override = recipe.get("regions_file")
    if reg_override:
        return ROOT / str(reg_override)
    loci_default = dataset_dir / "loci.bed"
    return loci_default if loci_default.is_file() else None


def run_recipe(
    recipe_path: pathlib.Path,
    out_dir: pathlib.Path,
    *,
    ref_fasta: pathlib.Path | None = None,
    platform_arch: str = "linux/amd64",
    ci_run: str | None = None,
) -> dict:
    recipe = yaml.safe_load(recipe_path.read_text(encoding="utf-8"))
    if not isinstance(recipe, dict):
        raise ValueError(f"Invalid recipe YAML: {recipe_path}")

    slug = str(recipe["slug"])
    repo = str(recipe["repo"])
    sha = str(recipe["sha"]).lower().strip()
    version = str(recipe.get("version") or sha[:7])
    cmd = str(recipe["cmd"]).strip()
    allow_untracked = [str(x) for x in (recipe.get("allow_untracked") or [])]
    timeout_sec = int(recipe.get("timeout_seconds") or 1800)

    tmp_root = pathlib.Path(tempfile.mkdtemp(prefix=f"strhub-linux-manual-{slug}-"))
    try:
        build_ctx = tmp_root / "ctx"
        build_ctx.mkdir(parents=True, exist_ok=True)
        checkout = build_ctx / "checkout"
        _clone_pinned_checkout(repo, sha, checkout)

        # Verify checkout purity BEFORE building container.
        manual_record.verify_checkout(
            checkout,
            expected_repo=repo,
            expected_sha=sha,
            allow_untracked=(),
        )

        input_dir = tmp_root / "in"
        ref_dir = tmp_root / "ref"
        output_dir = tmp_root / "out"
        output_dir.mkdir(parents=True, exist_ok=True)

        regions_file = _stage_inputs(recipe, input_dir, ref_dir, ref_fasta)

        setup_script = "set -euo pipefail\n" + str(recipe.get("setup_script") or "true\n")
        (build_ctx / "setup.sh").write_text(setup_script, encoding="utf-8")
        dockerfile_text = (
            "FROM ubuntu:22.04\n"
            "SHELL [\"/bin/bash\", \"-o\", \"pipefail\", \"-c\"]\n"
            "ENV DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8 LANG=C.UTF-8\n"
            "COPY checkout /opt/src\n"
            "WORKDIR /opt/src\n"
            "COPY setup.sh /tmp/strhub_setup.sh\n"
            "RUN bash /tmp/strhub_setup.sh && rm -f /tmp/strhub_setup.sh\n"
        )
        (build_ctx / "Dockerfile").write_text(dockerfile_text, encoding="utf-8")

        image_tag = f"strhub-manual-{slug}:{sha[:12]}"
        build_cmd = ["docker", "build", "--platform", platform_arch, "-t", image_tag, str(build_ctx)]
        build_proc = subprocess.run(
            build_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            timeout=timeout_sec,
        )

        install_failed = build_proc.returncode != 0
        if install_failed:
            rc = build_proc.returncode
            raw_output = build_proc.stdout or ""
        else:
            # Write any explicitly allowed untracked config files into checkout
            for uf in recipe.get("untracked_work_files") or []:
                rel_p = str(uf["path"]).lstrip("./")
                target_uf = checkout / rel_p
                target_uf.parent.mkdir(parents=True, exist_ok=True)
                target_uf.write_text(str(uf.get("content") or ""), encoding="utf-8")

            container_workdir = str(recipe.get("container_workdir") or "/work")
            work_mount_mode = "rw" if allow_untracked else "ro"
            pre_run_script = str(recipe.get("pre_run_script") or "").strip()
            prep_marker = "__STRHUB_CMD_START_7f9a2b__"
            if pre_run_script:
                pre_sh = tmp_root / "pre_run.sh"
                pre_sh.write_text(f"set -euo pipefail\n{pre_run_script}\n", encoding="utf-8")
                inner_script = f"bash /tmp/strhub_pre_run.sh && printf '%s\\n' '{prep_marker}' && {cmd}"
                extra_mounts = ["-v", f"{pre_sh}:/tmp/strhub_pre_run.sh:ro"]
            else:
                inner_script = cmd
                extra_mounts = []

            run_args = [
                "docker", "run", "--rm",
                "--platform", platform_arch,
                "-v", f"{checkout}:/work:{work_mount_mode}",
                "-v", f"{input_dir}:/data/in:ro",
                "-v", f"{ref_dir}:/data/ref:ro",
                "-v", f"{output_dir}:/data/out:rw",
                *extra_mounts,
                "-w", container_workdir,
                image_tag,
                "bash", "-lc", inner_script,
            ]
            run_proc = subprocess.run(
                run_args,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
                timeout=timeout_sec,
            )
            rc = run_proc.returncode
            full_out = run_proc.stdout or ""
            if pre_run_script:
                if prep_marker in full_out:
                    raw_output = full_out.split(prep_marker, 1)[1].lstrip("\r\n")
                else:
                    # pre_run_script failed before cmd started
                    install_failed = True
                    raw_output = full_out
            else:
                raw_output = full_out

        # Verify checkout purity AFTER container execution and record bundle mechanically.
        report = manual_record.record_manual_run(
            slug=slug,
            repo=repo,
            checkout=checkout,
            cmd=cmd,
            out_dir=out_dir,
            version=version,
            expected_sha=sha,
            allow_untracked=allow_untracked,
            input_dir=input_dir,
            output_dir=output_dir,
            output_glob=recipe.get("output_glob"),
            regions_file=regions_file,
            notes_path=recipe_path,
            install_failed=install_failed,
            timeout_seconds=timeout_sec,
            extra_redact=["/opt/src=/work"],
            pre_recorded=(rc, raw_output),
            ci_run=ci_run,
        )

        # Run strict bundle validation (instrument == curated, 40-char SHA, zero leaks).
        publish_manual.validate_bundle(out_dir, slug)
        return report
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)


def _detect_ci_run_url() -> str | None:
    server = os.environ.get("GITHUB_SERVER_URL")
    repo = os.environ.get("GITHUB_REPOSITORY")
    run_id = os.environ.get("GITHUB_RUN_ID")
    if server and repo and run_id:
        return f"{server}/{repo}/actions/runs/{run_id}"
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Execute an Ubuntu 22.04 manual verification recipe.")
    ap.add_argument("--slug", help="Recipe slug under manual_recipes/<slug>.yml")
    ap.add_argument("--recipe", help="Explicit path to recipe YAML")
    ap.add_argument("--out-dir", required=True, help="Output bundle directory")
    ap.add_argument("--ref-fasta", default=None, help="Path to uncompressed hg38.fa (with .fai alongside)")
    ap.add_argument("--platform", default="linux/amd64", help="Docker platform (default: linux/amd64)")
    ap.add_argument("--ci-run", default=None, help="Optional CI run URL override")
    args = ap.parse_args(argv)

    if args.recipe:
        recipe_path = pathlib.Path(args.recipe).resolve()
    elif args.slug:
        recipe_path = (RECIPES_DIR / f"{args.slug}.yml").resolve()
    else:
        ap.error("Pass either --slug or --recipe")
        return 2

    if not recipe_path.is_file():
        raise FileNotFoundError(f"Recipe file not found: {recipe_path}")

    ref_fa = pathlib.Path(args.ref_fasta).resolve() if args.ref_fasta else None
    ci_url = args.ci_run or _detect_ci_run_url()
    report = run_recipe(
        recipe_path,
        pathlib.Path(args.out_dir).resolve(),
        ref_fasta=ref_fa,
        platform_arch=args.platform,
        ci_run=ci_url,
    )
    print(
        f"[run_manual_recipe] {report['tool']['name']} ({recipe_path.stem}) @ "
        f"{report['source']['ref_resolved'][:7]} -> verdict={report['verdict']['code']} "
        f"level={report['level']} gates={report['gates']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
