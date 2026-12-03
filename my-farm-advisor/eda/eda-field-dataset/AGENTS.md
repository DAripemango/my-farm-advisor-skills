# Local Instructions

## Purpose

This folder owns the Assignment 2 field-level EDA package: boundary, weather, and CDL
analysis plus ten static figures for the 30 verified IL/IA/NE fields.

## Safe edit scope

Edits should stay in this folder and its children unless the user explicitly asks for a
broader skill change. Do not change parent `SKILL.md`, sibling EDA workflows, or root
policy from a subskill task unless explicitly requested. The canonical CDL legend lives in
`../../soil/cdl-cropland/src`; change it there, not here.

## Read nearby docs first

Read `GUIDE.md` first. If routing context is needed, read `../INDEX.md` and
`../../SKILL.md`.

## Runtime contract

- `DATA_PIPELINE_DATA_ROOT` is required for normal runs; the default is
  `~/my-farm-advisor-runtime`.
- All outputs go under `${DATA_PIPELINE_DATA_ROOT}/assignment-2/eda`. Nothing generated is
  written into the repository checkout.
- Run scripts from `src/` with the runtime venv:
  `${DATA_PIPELINE_DATA_ROOT}/data-pipeline/.venv/bin/python`.
- Assignment 1 tables, maps, rasters, and manifests are read-only. The workflow recomputes
  CDL composition into its own `derived/` directory.
- `config.py` pins the CDL source to the active checkout. Do not replace it with ambient
  `ensure_skill_path` resolution; that resolves to the Assignment 1 mirror.

## Local validation

Run `./scripts/validate.sh` from the repository root after structural changes. For code
changes, run the narrow check first:

```bash
cd my-farm-advisor/eda/eda-field-dataset/src
"${DATA_PIPELINE_DATA_ROOT}/data-pipeline/.venv/bin/python" run_eda.py --skip-render
```

Then run the full render and `run_eda.py --check`.

## Figure duties

Every figure is subject to the root five-point vision gate in `../../../../CONTRIBUTING.md`.
Re-run all affected renders after changing a shared renderer, inspect each PNG, and record
the verdict in the commit message. Do not commit a figure that fails panel coverage, the
map frame contract, colourbar semantics, or label legibility.

## Local-delta-only reminder

This nested AGENTS.md only records instructions that differ from the parent or root files.
Do not duplicate root-wide asset, vendor, or validation policy here except this pointer to
`../../../../AGENTS.md`.
