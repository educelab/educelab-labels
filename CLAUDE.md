# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

`educelab-labels` generates sample IDs, v5 UUIDs, and printable QR-code label sheets for imaging projects. It installs as `educelab.labels` in the `educelab` namespace package and was built from the `educelab-pymodule` template. Licensed under AGPLv3.

## Commands

Both pip and uv are supported. Don't introduce anything that requires uv.

```bash
# pip (25.1+ for --group)
pip install -e . --group dev
pytest                         # all tests
pytest tests/test_apps.py::test_generate_uuid   # single test
ruff check . && ruff format .

# uv equivalents
uv run pytest
uv run ruff check . && uv run ruff format .

uv build                       # or: python -m build
```

## Architecture and conventions

- **Namespace package:** `src/educelab/` must stay empty: no files, and no `__init__.py`. That is what lets several `educelab.*` distributions share the namespace. Packages are discovered with `namespaces = true` in `[tool.setuptools.packages.find]`, so subpackages such as `app/` work without an `__init__.py`.
- **Module code:** Everything lives in `src/educelab/labels/`. If you rename it, update the directory name, the `[project.scripts]` paths, and the distribution name passed to `version()` in `__init__.py`.
- **Packaging:** All metadata lives in `pyproject.toml` (PEP 621, setuptools backend). There is no `setup.cfg` or `requirements.txt`.
- **Dependencies:** Runtime dependencies go in `[project] dependencies`. Dev tools go in `[dependency-groups] dev` (PEP 735), which both pip and uv read. `educelab-devices[usb]` is the optional `[printer]` extra, and only `el-print-labels` imports it, so drawing labels (including `el-gen-labels --format tape`) never needs pyusb or libusb. Don't make the drawing code depend on it: label heights are user input, not the printer's list of tape widths. numpy is a required dependency because designs return the arrays printers take. The dev group installs `educelab-devices` without `[usb]` so the tests can use its `SimulatedPrinter`.
- **Versioning:** The version is set statically in `pyproject.toml`. `__version__` reads it back through `importlib.metadata`.
- **CLI apps:** `el-gen-uuids`, `el-gen-labels` and `el-print-labels` live in `src/educelab/labels/app/`. Put new ones there with a `main()` function, and register each one under `[project.scripts]`. Use the `el-` prefix for script names.
- **Tests:** Tests run under pytest with `--import-mode=importlib`, so `tests/` needs no `__init__.py`. Tests import from the installed package, so do an editable install first.
- **Typing:** The module ships a `py.typed` marker, included through `[tool.setuptools.package-data]`. Keep that entry if you rename the module.
- **CI:** `.github/workflows/tests.yml` runs `ruff check` and `ruff format --check` (so commit formatted code), then pytest on Linux, macOS, and Windows for every supported Python version. CI uses pip rather than uv on purpose, so it also confirms the project doesn't require uv. When you change the supported Python versions, update the matrix along with `requires-python` and the classifiers.
- **Vocabulary:** `GLOSSARY.md` defines the domain terms (Sample List, Sample Index, Tape Label, Label Height and so on), and `docs/adr/` records design decisions. Use the glossary's terms in code and docs.
- **Sample List:** `el-gen-uuids` writes a CSV with columns `epc,qr,readable-l1,readable-l2,index`. `el-gen-labels` and `el-print-labels` read it through `app/_common.py`, by column name: `qr` is encoded as the QR code, the two `readable-*` columns are printed as text lines, and `index` (the zero-padded Sample Index) drives `--from`/`--to`/`--only` and file names. `epc` is written but not read. Both commands refuse a Sample List without `index`. New columns go at the end, because an RFID tool may read `epc` by position.
- **Label layout:** Sizes are hard-coded in `generate_labels.main()`: 600 ppi, 4"×0.75" labels tiled on 8.5"×11" sheets. Each sheet is saved as an LZW-compressed grayscale TIFF named `{prefix}{NNN}.tif`. Both kinds of label use the Courier Prime font shipped in `src/educelab/labels/fonts/` (SIL OFL, credited in NOTICE), so output is the same on every platform. The tests check only the sheet count and size, not what the sheet looks like.
- **Tape labels:** `el-print-labels` prints on a Brother PT-1950/1960 through `educelab-devices`' `PTouchPrinter`. The printer API takes finished bilevel numpy images and does no layout (devices ADR 0010), so `tape.tape_label()` draws each label at a height in dots: by default the loaded tape's `printable_height` (112 dots on 18 mm tape, 84 on 12 mm). The 18 mm label is the reference design, and 12 mm scales it down. QR modules land on whole dots, using the largest size in `QR_SIZES` that fits, unless `--qr-dots` (the `qr_dots` argument) chooses the size and accepts a quiet zone as thin as one module. Designs are public API for other lab tools (ADR 0001), and choosing between designs is issue #1. `el-gen-labels --format tape` and `el-print-labels` both draw through `_common.draw_tape_labels()`, and `test_gen_labels_matches_print_exactly` keeps their output identical. Keep it that way. Centering a shorter label on wider tape is layout too, so it's public as `tape.center_on_tape()`. `el-print-labels` prints in batches, checks the loaded tape hasn't changed before each one, and turns any printer error into the batch number and a resume hint. The PT-1950's hardware notes in the educelab-devices repo (`docs/hardware/pt-1950/`) cover tape geometry, cutting and leader waste.
- **Sample IDs:** UUIDs are derived from the ID parts (domain, entity, project, zero-padded index) with nested `uuid5` calls. The padded index string is part of the hash, so `--padding` changes the UUIDs as well. Changing any of this changes every UUID already printed on a label, so treat it as a stable format. The README walks through the same derivation, and `test_generate_uuid` pins it.
- **Releases:** `.github/workflows/publish.yml` builds and publishes to PyPI (trusted publishing, `pypi` environment) when a `v*` tag is pushed. The tag must match the `pyproject.toml` version or the build fails. The release steps are in the README. The README is the PyPI long description, so link images and files in it with absolute URLs.
- **Python:** Requires 3.11 or newer.
