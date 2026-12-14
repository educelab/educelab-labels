# EduceLab Labels

[![Tests](https://github.com/educelab/educelab-labels/actions/workflows/tests.yml/badge.svg)](https://github.com/educelab/educelab-labels/actions/workflows/tests.yml)
[![PyPI](https://img.shields.io/pypi/v/educelab-labels)](https://pypi.org/project/educelab-labels/)

Scripts for generating human-readable sample IDs, UUIDs, and label sheets for
use during imaging projects.

## Installation
Install from PyPI:
```shell
pip install educelab-labels
```

This installs two commands: `el-gen-uuids` and `el-gen-labels`. To print labels
on a Brother PT-1950/1960 tape printer with a third command, `el-print-labels`,
install the `printer` extra:
```shell
pip install "educelab-labels[printer]"
```
The printer is driven over USB by
[educelab-devices](https://github.com/educelab/educelab-devices), which needs
libusb and, on Linux, its udev rules. Follow its
[setup guides](https://educelab.github.io/educelab-devices/setup/) first.

## Sample IDs and UUIDs
The standard EduceLab sample ID follows an inverse domain style:
```
edu.uky.educelab.[project].[sample index]
```

In this format, `project` is a string without spaces and `sample index` is a
zero-padded integer string. For example:
```
edu.uky.educelab.mellon-herc.00001
```

These IDs can then be used to generate a sample-specific UUIDs (v5) which are
unique within each project:
```python
import uuid

# Project and sample configuration
padding = 5
project = "foo"
idx = f"{1:0{padding}}"

# UUID generation
domain = uuid.uuid5(uuid.NAMESPACE_DNS, "edu.uky")
entity = uuid.uuid5(domain, "educelab")
project = uuid.uuid5(entity, project)
uuid = uuid.uuid5(project, idx)
```

Use `el-gen-uuids` to generate a Sample List, a CSV with each sample's ID,
UUID and index:
```shell
el-gen-uuids --project foo --start-index 1 --end-index 100 -o foo.csv
```

Regenerating a Sample List always gives the same UUIDs, so it is safe to
regenerate one made by an older version that lacks the `index` column.

## Sample labels

To track samples during an imaging session, EduceLab uses sample labels
containing each sample's project specific ID, UUID, and UUID encoded as a QR
code:

![Example sample label](https://raw.githubusercontent.com/educelab/educelab-labels/main/docs/example-label.png)

These labels are designed to be printed as stickers, affixed to a 5"x0.85"
card stock, and inserted into the designated slot in the EduceLab sample
square.

Use `el-gen-labels` to generate 8.5"x11" label sheets from a Sample List:
```shell
el-gen-labels -i foo.csv -o sheets/ -p foo-
```

Both `el-gen-labels` and `el-print-labels` can work on part of a Sample List,
chosen by sample index. Indices match as numbers, so `7` and `00007` are the
same sample:
```shell
el-gen-labels -i foo.csv -o sheets/ --from 31 --to 40
el-gen-labels -i foo.csv -o sheets/ --only 7,12
```

### Tape labels

Use `el-print-labels` to print labels directly on a Brother PT-1950/1960:
```shell
el-print-labels -i foo.csv
```

Labels fill the loaded tape. On 18 mm tape the QR code uses 4 printer dots per
module and the text matches a label sheet's. On 12 mm tape the QR code uses 2
dots per module, and the text is smaller. A label's length
follows its text, so longer project names make longer labels.

Labels go to the printer in batches of 10 (`--batch-size`). By default each
batch prints as one strip with cut marks between labels (`--cut marks`). Use
`--cut end` for strips without marks, or `--cut each` to cut every label
apart, at the cost of about 25 mm of extra tape per label. If printing stops,
the message says which `--from` to resume with.

To print a bigger QR code, choose its dots per module with `--qr-dots`. On
12 mm tape, `--qr-dots 3` makes the code half as big again, but it then nearly
reaches the tape's edges, so check it scans where the label will be stuck,
especially on a dark surface. `el-gen-labels --format tape` takes the same
option.

To print a smaller label, give a height. A label shorter than the tape is
centered on it:
```shell
el-print-labels -i foo.csv --height-dots 84   # a 12 mm label on 18 mm tape
```

To see how much tape a run takes without printing, use `--dry-run`. It reads
the loaded tape, or you can give a height and resolution so no printer is
needed:
```shell
el-print-labels -i foo.csv --dry-run
el-print-labels -i foo.csv --dry-run --height-mm 11.9 --ppi 180
```

To see the labels as images, have `el-gen-labels` write one PNG per sample,
named by sample index. With the same height, they are exactly what
`el-print-labels` prints. The height defaults to 112 dots, which is 18 mm tape
on the PT-1950/1960, and can be given in dots, mm or inches (`--height-dots`,
`--height-mm`, `--height-in`) at a resolution of `--ppi` or `--ppcm` (default
180 ppi):
```shell
el-gen-labels -i foo.csv -o tape/ --format tape --height-dots 84
```

## Development
Either pip or [uv](https://docs.astral.sh/uv/) can be used.

With pip (25.1+):
```shell
python -m venv .venv
source .venv/bin/activate
pip install -e . --group dev
pytest
ruff check . && ruff format .
```

With uv:
```shell
uv run pytest
uv run ruff check . && uv run ruff format .
```

To install the latest development version from GitHub instead:
```shell
pip install git+https://github.com/educelab/educelab-labels.git
```

## Releasing
Pushing a `vX.Y.Z` tag publishes that release to PyPI through
`.github/workflows/publish.yml`, using PyPI trusted publishing (no API token).

1. Bump `version` in `pyproject.toml` and merge it to `main` through a PR.
2. Tag the merge commit and push the tag:
   ```shell
   git tag vX.Y.Z
   git push origin vX.Y.Z
   ```

The workflow fails without publishing if the tag doesn't match the version in
`pyproject.toml`. Running it by hand from the Actions tab builds the
distributions without publishing them.

Publishing needs a one-time setup: a trusted publisher for `educelab-labels`
on PyPI (owner `educelab`, repository `educelab-labels`, workflow
`publish.yml`, environment `pypi`), and a `pypi` environment in the GitHub
repository's settings.
