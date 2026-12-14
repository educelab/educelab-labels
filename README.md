# EduceLab Sample Labels

Scripts for generating human-readable sample IDs, UUIDs, and label sheets for
use during imaging projects.

## Installation
```shell
pip install git+https://github.com/educelab/sample-labels.git
```

This installs two commands: `el-gen-uuids` and `el-gen-labels`.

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

Use `el-gen-uuids` to generate a CSV of UUIDs for a project:
```shell
el-gen-uuids --project foo --start-index 1 --end-index 100 -o foo.csv
```

## Sample labels

To track samples during an imaging session, EduceLab uses sample labels
containing each sample's project specific ID, UUID, and UUID encoded as a QR
code:

![Example sample label](docs/example-label.png)

These labels are designed to be printed as stickers, affixed to a 5"x0.85"
card stock, and inserted into the designated slot in the EduceLab sample
square.

Use `el-gen-labels` to generate 8.5"x11" label sheets from a CSV of sample IDs:
```shell
el-gen-labels -i foo.csv -o sheets/ -p foo-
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
