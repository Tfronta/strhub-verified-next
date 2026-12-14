# The contract between strhub-verified and strhub-web

This file is the whole of what the web (`Tfronta/strhub-web`) depends on from
this engine. Nothing else the engine writes is read by the web, and nothing
the web reads is outside this file. **A change to any item below changes
this file in the same commit**, and lands on the web in the same step: a
fresh real artifact goes to `lib/verified/__fixtures__/` there, and its
test (`lib/verified/trial-artifact.test.ts`) says what the web stopped
reading. Fields the engine stops writing are removed from the web's
`types/verified.ts` in that same change, so nothing dead stays readable
by mistake.

What the feature is, in the owner's words: an external auditor. It reads
the public repository, checks whether it holds everything needed to install
and run the tool exactly as the author documents, tries to run it that way,
and if anything is missing or fails it does not force it: "could not run"
is a result. The report shows the terminal with the exact error. "Could
not run" may mean "badly documented"; then the author is asked, through a
GitHub issue draft, to document better and try again.

## 1. Dispatch (web → engine)

One `workflow_dispatch` of `.github/workflows/verify.yml` on `main`
(`VERIFIED_ENGINE_BRANCH` on the web, default `main`), sent by the web's
GitHub App installation (`lib/verified/github.ts::dispatchTrial`). Inputs:

| input | value |
|---|---|
| `tool` | the run's own name, e.g. `trial-hipstr-v0.7`; also the artifact's suffix |
| `repo` | the public repository URL the user typed |
| `ref` | the commit, tag or branch to pin; empty means the default branch |
| `ref_label` | optional, the ref as the user typed it, for the page |
| `dispatch_id` | `tr_<…>`, the web's correlation id |
| `mode` | `trial` (the web never dispatches a publication); `publish` only renames the artifact `attestation-<tool>` and stamps the report |
| `publish` | `false`; only the literal `true` lets a run reach `gh-pages` |

`tool` and `repo` are required and have no default: a dispatch without
either fails in the workflow's first step and says why. These seven are
the only inputs; the workflow has no other trigger.

The run is named `Trial <tool> [<dispatch_id>]` (`run-name` in the
workflow), whatever the mode. GitHub returns no run id for a dispatch, so
the web finds the run by that name (`findRunByDispatchId`). Do not change
the shape of the run name.

## 2. The trial artifact (engine → web)

Uploaded by the workflow's `Upload attestation` step, named
`trial-<tool>`, kept 30 days. Its layout since c485b42:

```
reports/<slug>.json            the report (§3)
reports/<slug>.recipe.json     the manifest and Dockerfile the run used
reports/<slug>.summary.md      the report in prose
reports/<slug>.badge.json      shields.io badge (not read by the web)
reports/<slug>.html            static page of the report
reports/<slug>.pdf             certificate
reports/<slug>.log-<leg>.txt       output of a leg that ran (build, example, external)
reports/<slug>.terminal-<leg>.txt  the same with the exact argv, as record_terminal.sh wrote it
run_record.json                every stage's command, exit status and log path (not read by the web yet)
```

The legs are `build` (the `docker build`), `example` (the README's own
command on the repository's own data) and `external` (the documented
command on the registered dataset). The stages in `run_record.json` are
`available`, `installs`, `runs_example`, `example`, `runs_external`,
`io_external`, `content_external`.

`<slug>` is the report's slug (`report.slug` in the manifest, e.g.
`hipstr`), which is not the run's `tool` name. The web finds the report
first (`reports/<slug>.json`, else `<slug>.json`, else any JSON that is not
`.recipe.json`, `.badge.json` or `run_record.json`) and keys every other
file off the stem it was found under. Before c485b42 the same files sat at
the artifact's root; the web still reads that layout for artifacts within
their 30 days.

A leg that did not run has no log and no terminal. When the review refuses
to run (no proven install procedure, a command that cannot be established
at the pinned commit), the only text is `verdict.reason`.

## 3. The report, `schema: strhub-verified/1`

Written by `harness/report.py`. The web's type is
`types/verified.ts::VerifiedReport`. Fields the web reads, by what they
are for:

**Identity and source**
- `schema`, `generated`, `ci_run`, `mode` (`trial` | `publish`)
- `tool`: `{ name, version?, contact? }`
- `source`: `{ repo, ref, ref_resolved?, committed?, fork? }`. `fork` is
  present only when the repository is a fork: `{ is_fork: true, parent,
  parent_url, base_branch, merge_base, ahead_by, behind_by, files_changed,
  truncated, counts: { documentation, data, code }, changed: { documentation[],
  data[], code[] } (up to 25 paths each), kind, compare_url }`. `kind` is
  `documentation_only`, `documentation_and_data` (the code is the original
  author's) or `code` (the result is about the fork). **The web does not
  render it yet.**
- `submission`: `{ by }`
- `instrument`: always `documented` (the repository's own instructions; the
  engine has no other instrument)
- `recipe`: `{ origin: "proposed" }`

**What happened**
- Execution observations must be coherent before presentation. A skipped or
  cancelled strict run cannot have positive execution gates. A positive
  assisted gate with a receipt requires `executed: true`, integer
  `exit_code: 0` and `passed: true`; a reused Level 1 build is explicitly
  distinguished by `reused_stage1_image`. Absent historical receipts remain
  absent, never synthesized. IO/content receipts must agree with their gates.
- `assisted_run.execution_trace.build.planned` contains the install command
  array and `run.planned` the run command string (legacy booleans are accepted).
  `run.attempts` preserves the single assisted invocation, exit status and log,
  including unsuccessful attempts. No result-driven panel exploration occurs.
- `assisted_run.source_integrity.scope: "host_checkout_only"` bounds the hashes
  to the host checkout, not the installed container tree.
  `strhub_source_patches_applied: false` means STRhub applied no source patches;
  it is not proof that the documented build left every installed file intact.
- The web's derived `contract_validation: { valid: false, issues: string[] }`
  withdraws contradictory badges, level, conclusion, certificate and output
  claims together. Original downloadable JSON/logs are preserved. The PDF
  generator refuses contradictory execution receipts instead of certifying them.
- `gates`: `{ available, installs, runs, io, content }`, booleans
- `level`: the furthest gate passed (`none` … `content`)
- `verdict`: `{ code, title, reason, basis?, readme_gaps?, blockers? }`;
  `code` ∈ `runs` | `fails` | `undetermined` | `out_of_scope`;
  `blockers[]` = `{ code, what, ask_owner: { title, body } }` — the issue
  the web drafts for the author. **Never again:** `self_fix`,
  `self_fix_text` (removed in ca612d9).
- `step1`: the documented run as the headline: `{ code, headline, body, missing, missing_text, guide }`
- `environment`: `{ dockerfile?, os?, source? }`; `source` is `documented`
  (the evaluator's carrier around the cited install block) or `generated`
  (no proven install; nothing was built). **Never again:** `source:
  repository` and `from_repo` (a Dockerfile shipped in the repository is
  never built; removed 2026-11-13). **Never again:**
  `environment.fallback`, `fallback_used` (removed in df57a78).
- `install_detail`: `{ passed?, diagnostics?, faults? }` — why the build failed
- `io_detail`, `content_detail`, `datasets`, `run`: what the run read and wrote
- `diagnostics`: per leg, the errors the tool's own log reported
- `logs`, `terminals`: `{ <leg>: <file name> }`, the files of §2 / §4
- `evidence[]`: `{ claim, kind, path, line?, text?, url }` — where each
  claim was read in the repository, openable at the pinned ref. `claim`
  includes `fallback_environment` (the published image the README names;
  evidence, not a plan B).
- `preparation`: present only when STRhub prepared the environment by hand
  because the repository's own instructions were not enough
  (`docs/PREPARATION.md`): `{ file, dataset, regions?, installation, base, steps[],
  files[] ({ path, replaces }), why[], without_preparation ({ blocker,
  basis, reason }), control? }`. The command is still the README's. The
  report's label then reads "Documented command runs, with STRhub's
  preparation" or "Documented command fails, with STRhub's preparation",
  and the same card carries it. `environment.source` is `prepared`.
  `installation` is `strhub` (the steps are STRhub's) or `repository` (the
  steps are the README's own install commands, unchanged, and the
  preparation supplied only inputs); for `repository` the label reads "Runs
  as documented, on STRhub's inputs" or "Does not run as documented, on
  STRhub's inputs".
  **The web does not render it yet.**
- `recommendations[]`: `{ code, text }`, what the README or the repository
  could add, on every report whatever the verdict (never what stopped the
  run: that is `verdict.readme_gaps` and `verdict.blockers`). Codes:
  `example_data`, `reference_assembly`, `preparation_<n>` (one per thing a preparation had to do), and the README gap items (`readme`,
  `install`, `command`, `command_input`, `input`, `output`). Absent when
  there is none. **The web does not render it yet.**
- `mounted_inputs`: what the external leg was given, verified before launch:
  `files[]` (the registered dataset under `/data/in`, by sha256) and, only
  when the documented command names a reference genome, `reference`:
  `{ mount_path, index_mount_path, assembly, source_url, sha256, size_bytes,
  transformation }` (the public genome mounted read-only at `/data/ref`).
  The web does not read it yet.
- `upstream`, `procedure_review`, `procedure_validation`,
  `author_known_issues`, `needed_beyond_repo`, `repo_test_data`,
  `caveats`, `scope`, `recipe`, `certificate`
- **Never again:** `manual_verification`, `readme_check`, `regions`,
  `gates.starts`, `record_type`, `evidence_review`, `recipe.workarounds`,
  any `instrument` other than `documented`, and the `own` leg in `datasets`,
  `logs`, `terminals` and `diagnostics` (removed on `prune/clean-engine`).

## 4. Publication (engine → gh-pages → web)

Publication is a job of its own (`publish`), the only one with write
permission. It runs only on `main`, only when the dispatch said
`publish: true`, and decides again on the downloaded report whether it is
published. The job that built and ran the tool (`verify`) cannot write.
None of this changes what the web reads.

`harness/publish_layout.py` lands a published run at
`<slug>/<sha>/<slug>.{json,html,pdf,badge.json,log-*.txt,terminal-*.txt}`
on `gh-pages`, with the root `<slug>.*` set an alias of the newest commit.
`index.json` at the root (`harness/build_index.py`) is what the web's
catalogue reads (`lib/verified.ts`, raw.githubusercontent on `gh-pages`):
one entry per slug with `slug, name, level, label, verdict, generated,
sha, version, variant, committed, versions[], report, page, …` and per
version `{ sha, instrument, version, variant, committed, generated, level,
label, verdict, errors_reported, ci_run, report, page, pdf?, retired? }`.
Only runs of the repository's own instructions are placed, listed in
`versions[]` or aliased at the root. A report already on `gh-pages` that
the engine did not write (another `instrument`, a `record_type`) is left
where it is; if it is still a root set its entry's `label` reads "Not
verified as documented". **Never again:** `fallback_used`, `own_state`,
`readme_score`, `readme_max`, `record_type`, `evidence_review` on entries
or versions, and version rows under `<slug>/<sha>/curated/`.

## 5. How to change any of this

1. Change the engine and this file in one commit.
2. Run one trial from the web form; download its artifact
   (`gh run download <run> -n trial-<tool>` or the API zip) into
   strhub-web `lib/verified/__fixtures__/` and point the test at it.
3. Change the web's reader and types in the same pull request as the
   fixture, and remove every field the engine no longer writes.
4. Merge the engine first, then the web (the web deploys to production
   from `main`).
