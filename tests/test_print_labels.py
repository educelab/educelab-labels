import itertools
import sys

import numpy as np
import pytest
from educelab.devices.errors import DeviceTimeout, NotConnected, PrintError
from educelab.devices.printers import (
    CutMode,
    ImageKind,
    Media,
    PrinterCapabilities,
    SimulatedPrinter,
    ptouch,
)
from PIL import Image

from educelab.labels.app import _common, generate_labels, generate_uuid, print_labels
from educelab.labels.tape import center_on_tape, tape_label

QR = "0123456789ABCDEF0123456789ABCDEF"  # a version 2 code: 25 modules
TAPE_18 = Media("laminated tape", 18.0, 112)
TAPE_12 = Media("laminated tape", 12.0, 84)


def run(monkeypatch, module, *args):
    monkeypatch.setattr(sys, "argv", [module.__name__, *map(str, args)])
    module.main()


@pytest.fixture
def ids(monkeypatch, tmp_path):
    path = tmp_path / "uuid.csv"
    run(monkeypatch, generate_uuid, "--project", "foo", "--end-index", "25", "-o", path)
    return path


def gen_tape(monkeypatch, ids, out, *options):
    run(
        monkeypatch, generate_labels, "-i", ids, "-o", out, "--format", "tape", *options
    )


def use_printer(monkeypatch, printer):
    monkeypatch.setattr(print_labels, "_open_printer", lambda serial: printer)
    return printer


def no_printer(monkeypatch):
    def fail(serial):
        raise AssertionError("this run shouldn't open a printer")

    monkeypatch.setattr(print_labels, "_open_printer", fail)


def fail_batch(monkeypatch, printer, number, error):
    """Make ``printer`` raise ``error`` on batch ``number``, counting from 1."""
    calls = itertools.count(1)

    def fail(*args, **kwargs):
        if next(calls) == number:
            raise error

    monkeypatch.setattr(printer, "_print", fail)
    return use_printer(monkeypatch, printer)


def printed_images(printer):
    return [image for batch in printer.printed for image in batch.images]


def label_content(path, i):
    row = _common.read_sample_list(str(path))[i]
    return row["qr"], row["readable-l1"], row["readable-l2"]


# Design


@pytest.mark.parametrize(
    ("height", "dots", "quiet"),
    [(112, 4, 2), (100, 3, 2), (84, 2, 4)],  # 112: 18 mm tape, 84: 12 mm
)
def test_tape_label_qr_on_whole_dots(height, dots, quiet):
    label = tape_label(QR, "edu.uky.educelab.foo.00001", "a-b-c", height)

    assert label.dtype == np.bool_
    assert label.shape[0] == height
    size = 25 * dots
    top = (height - size) // 2
    left = quiet * dots
    # Finder pattern: a 7-module dark ring in the top-left corner
    assert label[top : top + 7 * dots, left : left + dots].all()
    assert not label[top - 1, left : left + size].any()
    assert not label[top : top + size, left - 1].any()


def test_tape_label_qr_dots_on_12mm():
    label = tape_label(QR, "a", "b", 84, qr_dots=3)

    top = (84 - 75) // 2  # 4 dots: just over one module of quiet zone
    assert label[top : top + 21, 6 : 6 + 3].all()  # finder pattern, 3 dots wide
    assert not label[:top].any()


def test_tape_label_qr_dots_matching_automatic_size():
    np.testing.assert_array_equal(
        tape_label(QR, "a", "b", 84, qr_dots=2), tape_label(QR, "a", "b", 84)
    )


def test_tape_label_qr_dots_too_big():
    with pytest.raises(ValueError, match="at 4 dots per module needs at least 108"):
        tape_label(QR, "a", "b", 84, qr_dots=4)


def test_tape_label_too_narrow():
    with pytest.raises(ValueError, match="needs at least 66 dots across the tape"):
        tape_label(QR, "a", "b", 50)


def test_center_on_tape():
    label = tape_label(QR, "a", "b", 84)

    assert center_on_tape(label, 84) is label
    centered = center_on_tape(label, 112)
    np.testing.assert_array_equal(centered[14:98], label)
    assert not centered[:14].any() and not centered[98:].any()
    with pytest.raises(ValueError, match="doesn't fit in 80 rows"):
        center_on_tape(label, 80)


# Sample List and selection


def test_missing_index_column(monkeypatch, tmp_path):
    old = tmp_path / "old.csv"
    old.write_text("epc,qr,readable-l1,readable-l2\nA,A,a,b\n")
    no_printer(monkeypatch)
    with pytest.raises(SystemExit, match="Regenerate it with el-gen-uuids"):
        run(monkeypatch, print_labels, "-i", old)


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        (["--from", "23"], ["00023", "00024", "00025"]),
        (["--to", "2"], ["00001", "00002"]),
        (["--from", "00010", "--to", "011"], ["00010", "00011"]),
        (["--only", "7, 00003"], ["00003", "00007"]),
    ],
)
def test_selection(monkeypatch, ids, tmp_path, options, expected):
    gen_tape(monkeypatch, ids, tmp_path / "out", *options)
    assert sorted(p.stem for p in (tmp_path / "out").iterdir()) == expected


@pytest.mark.parametrize(
    ("options", "message"),
    [
        (["--only", "3", "--from", "1"], "can't be combined"),
        (["--only", "99"], "99 isn't in the Sample List"),
        (["--from", "x"], "takes sample indices"),
        (["--from", "5", "--to", "4"], "comes after"),
    ],
)
def test_selection_errors(monkeypatch, ids, capsys, options, message):
    no_printer(monkeypatch)
    with pytest.raises(SystemExit):
        run(monkeypatch, print_labels, "-i", ids, *options)
    assert message in capsys.readouterr().err


# el-gen-labels --format tape


def test_gen_labels_tape_defaults_to_18mm(monkeypatch, ids, tmp_path):
    gen_tape(monkeypatch, ids, tmp_path, "-p", "foo-")

    with Image.open(tmp_path / "foo-00001.png") as png:
        assert png.height == 112
        # PNG stores dots per metre, so 180 ppi comes back slightly off
        assert png.info["dpi"] == pytest.approx((180, 180), rel=1e-3)


@pytest.mark.parametrize(
    ("options", "height"),
    [
        (["--height-dots", "84"], 84),
        (["--height-mm", "11.9"], 84),  # 84.3 dots, rounded down
        (["--height-in", "0.5", "--ppi", "300"], 150),
        (["--height-mm", "10", "--ppcm", "100"], 100),
    ],
)
def test_gen_labels_tape_heights(monkeypatch, ids, tmp_path, options, height):
    gen_tape(monkeypatch, ids, tmp_path, "--only", "1", *options)

    with Image.open(tmp_path / "00001.png") as png:
        assert png.height == height


@pytest.mark.parametrize("option", [["--height-dots", "84"], ["--qr-dots", "3"]])
def test_gen_labels_sheets_reject_tape_options(monkeypatch, ids, tmp_path, option):
    with pytest.raises(SystemExit):
        run(monkeypatch, generate_labels, "-i", ids, "-o", tmp_path, *option)


def test_gen_labels_matches_print_exactly(monkeypatch, ids, tmp_path):
    gen_tape(monkeypatch, ids, tmp_path)
    printer = use_printer(monkeypatch, SimulatedPrinter(TAPE_18))
    run(monkeypatch, print_labels, "-i", ids)

    for i, image in enumerate(printed_images(printer), start=1):
        with Image.open(tmp_path / f"{i:05}.png") as png:
            np.testing.assert_array_equal(~np.asarray(png), image)


# el-print-labels


def test_print_in_batches(monkeypatch, ids, capsys):
    printer = use_printer(monkeypatch, SimulatedPrinter(TAPE_12))
    run(monkeypatch, print_labels, "-i", ids)

    assert [len(b.images) for b in printer.printed] == [10, 10, 5]
    assert all(b.cut == CutMode.MARKS for b in printer.printed)
    out = capsys.readouterr().out
    assert "Printing 25 labels in 3 batches" in out
    assert "75 mm of leader on 12 mm laminated tape" in out
    assert "Batch 3 of 3: 00021 to 00025" in out
    assert "Printed 25 labels" in out


def test_print_cut_each_and_batch_size(monkeypatch, ids, capsys):
    printer = use_printer(monkeypatch, SimulatedPrinter(TAPE_18))
    run(monkeypatch, print_labels, "-i", ids, "--cut", "each", "--batch-size", "20")

    assert [len(b.images) for b in printer.printed] == [20, 5]
    assert printer.printed[0].cut == CutMode.EACH
    assert "625 mm of leader" in capsys.readouterr().out  # one per label


def test_print_unsupported_cut(monkeypatch, ids):
    end_only = PrinterCapabilities(
        resolution_dpi=(180.0, 180.0),
        cut_modes=frozenset({CutMode.END}),
        image_kinds=frozenset({ImageKind.BILEVEL}),
    )
    use_printer(monkeypatch, SimulatedPrinter(TAPE_12, end_only))
    with pytest.raises(SystemExit, match="can't cut marks"):
        run(monkeypatch, print_labels, "-i", ids)


def test_print_smaller_label_is_centered(monkeypatch, ids):
    printer = use_printer(monkeypatch, SimulatedPrinter(TAPE_18))
    run(monkeypatch, print_labels, "-i", ids, "--only", "1", "--height-dots", "84")

    [image] = printed_images(printer)
    expected = center_on_tape(tape_label(*label_content(ids, 0), 84), 112)
    np.testing.assert_array_equal(image, expected)


def test_print_qr_dots(monkeypatch, ids):
    printer = use_printer(monkeypatch, SimulatedPrinter(TAPE_12))
    run(monkeypatch, print_labels, "-i", ids, "--only", "1", "--qr-dots", "3")

    [image] = printed_images(printer)
    expected = tape_label(*label_content(ids, 0), 84, qr_dots=3)
    np.testing.assert_array_equal(image, expected)


def test_print_qr_dots_too_big(monkeypatch, ids):
    use_printer(monkeypatch, SimulatedPrinter(TAPE_12))
    with pytest.raises(SystemExit, match="at 4 dots per module"):
        run(monkeypatch, print_labels, "-i", ids, "--qr-dots", "4")


def test_print_label_too_tall_for_tape(monkeypatch, ids):
    use_printer(monkeypatch, SimulatedPrinter(TAPE_12))
    with pytest.raises(SystemExit, match="doesn't fit on the loaded 12 mm"):
        run(monkeypatch, print_labels, "-i", ids, "--height-dots", "112")


@pytest.mark.parametrize(
    "options",
    [
        ["--ppi", "180"],
        ["--dry-run", "--ppcm", "70"],
        ["--height-mm", "12", "--ppi", "180"],
        ["--batch-size", "0"],
    ],
)
def test_bad_options(monkeypatch, ids, options):
    no_printer(monkeypatch)
    with pytest.raises(SystemExit):
        run(monkeypatch, print_labels, "-i", ids, *options)


def test_print_no_tape(monkeypatch, ids):
    use_printer(monkeypatch, SimulatedPrinter(media=None))
    with pytest.raises(SystemExit, match="no tape"):
        run(monkeypatch, print_labels, "-i", ids)


@pytest.mark.parametrize(
    ("batch", "error", "message"),
    [
        (2, PrintError("tape ran out", printed=4), r"batch 2 \(tape ran out\)\. 4 of"),
        (1, DeviceTimeout("no reply"), r"batch 1 \(no reply\)\. 0 of"),
        (2, NotConnected("unplugged"), r"batch 2 \(unplugged\)\. 0 of"),
    ],
)
def test_print_failure_names_batch_and_resume(monkeypatch, ids, batch, error, message):
    fail_batch(monkeypatch, SimulatedPrinter(TAPE_12), batch, error)
    resume = f"--from {10 * (batch - 1) + 1 + getattr(error, 'printed', 0):05}"
    with pytest.raises(SystemExit, match=f"(?s){message}.*check the tape.*{resume}$"):
        run(monkeypatch, print_labels, "-i", ids)


@pytest.mark.parametrize(
    ("options", "printed", "resume"),
    [
        (["--only", "3,7,12", "--batch-size", "2"], 1, "--only 00007,00012"),
        (["--from", "10", "--to", "20"], 5, "--from 00015 --to 20"),
    ],
)
def test_print_resume_keeps_selection(monkeypatch, ids, options, printed, resume):
    fail_batch(monkeypatch, SimulatedPrinter(TAPE_12), 1, PrintError("jam", printed))
    with pytest.raises(SystemExit, match=f"resume is {resume}$"):
        run(monkeypatch, print_labels, "-i", ids, *options)


@pytest.mark.parametrize(("first", "then"), [(TAPE_18, TAPE_12), (TAPE_12, TAPE_18)])
def test_print_tape_swapped_between_batches(monkeypatch, ids, first, then):
    printer = SimulatedPrinter(first)
    print_batch = printer._print

    def swap_tape(*args, **kwargs):
        print_batch(*args, **kwargs)
        printer.load(then)

    monkeypatch.setattr(printer, "_print", swap_tape)
    use_printer(monkeypatch, printer)
    with pytest.raises(SystemExit, match=r"changed before batch 2.*--from 00011$"):
        run(monkeypatch, print_labels, "-i", ids)
    assert len(printer.printed) == 1


@pytest.mark.parametrize(
    ("module", "message"),
    [
        ("usb", r"pip install 'educelab-labels\[printer\]'"),
        ("usb.core", r"pip install 'educelab-labels\[printer\]'"),
        (None, "no libusb"),
    ],
)
def test_print_missing_usb(monkeypatch, ids, module, message):
    class NoUsb:
        def __init__(self, serial_number):
            pass

        def open(self):
            raise ImportError("no libusb", name=module)

    monkeypatch.setattr(ptouch, "PTouchPrinter", NoUsb)
    with pytest.raises(SystemExit, match=message):
        run(monkeypatch, print_labels, "-i", ids)


# --dry-run


def test_dry_run_with_height_needs_no_printer(monkeypatch, ids, capsys):
    no_printer(monkeypatch)
    run(monkeypatch, print_labels, "-i", ids, "--dry-run", "--to", "2",
        "--height-mm", "15.8", "--ppi", "180")  # fmt: skip

    lines = capsys.readouterr().out.splitlines()
    assert [line.split()[0] for line in lines[:2]] == ["00001", "00002"]
    assert lines[2].startswith("2 labels in 1 batch: about")
    assert lines[2].endswith("plus about 25 mm of leader")


def test_dry_run_reads_printer_and_prints_nothing(monkeypatch, ids, capsys):
    printer = use_printer(monkeypatch, SimulatedPrinter(TAPE_18))
    run(monkeypatch, print_labels, "-i", ids, "--dry-run")

    assert printer.printed == []
    assert "25 labels in 3 batches" in capsys.readouterr().out
