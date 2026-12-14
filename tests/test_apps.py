import csv
import sys
import uuid

from PIL import Image

from educelab.labels.app import generate_labels, generate_uuid


def run(monkeypatch, module, *args):
    monkeypatch.setattr(sys, "argv", [module.__name__, *map(str, args)])
    module.main()


def test_generate_uuid(monkeypatch, tmp_path):
    out = tmp_path / "uuid.csv"
    run(monkeypatch, generate_uuid, "--project", "foo", "--end-index", "3", "-o", out)

    rows = list(csv.DictReader(out.open()))
    assert len(rows) == 3

    domain = uuid.uuid5(uuid.NAMESPACE_DNS, "edu.uky")
    project = uuid.uuid5(uuid.uuid5(domain, "educelab"), "foo")
    expected = uuid.uuid5(project, "00001")
    assert rows[0] == {
        "epc": expected.hex.upper(),
        "qr": expected.hex.upper(),
        "readable-l1": "edu.uky.educelab.foo.00001",
        "readable-l2": str(expected),
        "index": "00001",
    }


def test_generate_labels(monkeypatch, tmp_path):
    ids = tmp_path / "uuid.csv"
    run(monkeypatch, generate_uuid, "--project", "foo", "--end-index", "3", "-o", ids)
    out = tmp_path / "sheets"
    run(monkeypatch, generate_labels, "-i", ids, "-o", out, "-p", "foo-")

    sheets = sorted(out.iterdir())
    assert [s.name for s in sheets] == ["foo-000.tif"]
    with Image.open(sheets[0]) as sheet:
        assert sheet.size == (5100, 6600)
