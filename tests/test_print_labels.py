import csv
import sys

import numpy as np
import pytest
from educelab.devices.errors import DeviceTimeout, NotConnected, PrintError
from educelab.devices.printers import CutMode, Media, SimulatedPrinter
from PIL import Image

from educelab.labels.app import generate_labels, generate_uuid, print_labels
from educelab.labels.tape import tape_label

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


def use_printer(monkeypatch, printer):
    monkeypatch.setattr(print_labels, "_open_printer", lambda serial: printer)
    return printer


def no_printer(monkeypatch):
    def fail(serial):
        raise AssertionError("this run shouldn't open a printer")

    monkeypatch.setattr(print_labels, "_open_printer", fail)


def printed_images(printer):
    return [image for batch in printer.printed for image in batch.images]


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
    with pytest.raises(ValueError, match="dots across the tape"):
        tape_label(QR, "a", "b", 50)


# Sample List and selection


def test_missing_index_column(monkeypatch, tmp_path):
    old = tmp_path / "old.csv"
    old.write_text("epc,qr,readable-l1,readable-l2\nA,A,a,b\n")
    use_printer(monkeypatch, SimulatedPrinter(TAPE_18))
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
    out = tmp_path / "out"
    run(
        monkeypatch, generate_labels, "-i", ids, "-o", out, "--format", "tape", *options
    )
    assert sorted(p.stem for p in out.iterdir()) == expected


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
    out = tmp_path / "out"
    run(
        monkeypatch,
        generate_labels,
        "-i",
        ids,
        "-o",
        out,
        "-p",
        "foo-",
        "--format",
        "tape",
    )

    with Image.open(out / "foo-00001.png") as png:
        assert png.height == 112
        assert png.info["dpi"] == pytest.approx(
            (180, 180), rel=1e-3
        )  # PNG stores dots per metre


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
    out = tmp_path / "out"
    run(monkeypatch, generate_labels, "-i", ids, "-o", out, "--format", "tape",
        "--only", "1", *options)  # fmt: skip

    with Image.open(out / "00001.png") as png:
        assert png.height == height


@pytest.mark.parametrize("option", [["--height-dots", "84"], ["--qr-dots", "3"]])
def test_gen_labels_sheets_reject_tape_options(monkeypatch, ids, tmp_path, option):
    with pytest.raises(SystemExit):
        run(monkeypatch, generate_labels, "-i", ids, "-o", tmp_path, *option)


def test_gen_labels_matches_print_exactly(monkeypatch, ids, tmp_path):
    out = tmp_path / "out"
    run(monkeypatch, generate_labels, "-i", ids, "-o", out, "--format", "tape")
    printer = use_printer(monkeypatch, SimulatedPrinter(TAPE_18))
    run(monkeypatch, print_labels, "-i", ids)

    images = printed_images(printer)
    for i, image in enumerate(images, start=1):
        with Image.open(out / f"{i:05}.png") as png:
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


def test_print_cut_each_and_batch_size(monkeypatch, ids, capsys):
    printer = use_printer(monkeypatch, SimulatedPrinter(TAPE_18))
    run(monkeypatch, print_labels, "-i", ids, "--cut", "each", "--batch-size", "20")

    assert [len(b.images) for b in printer.printed] == [20, 5]
    assert printer.printed[0].cut == CutMode.EACH
    assert "625 mm of leader" in capsys.readouterr().out  # one per label


def test_print_smaller_label_is_centered(monkeypatch, ids):
    printer = use_printer(monkeypatch, SimulatedPrinter(TAPE_18))
    run(monkeypatch, print_labels, "-i", ids, "--only", "1", "--height-dots", "84")

    [image] = printed_images(printer)
    assert image.shape[0] == 112
    expected = tape_label(*_row(ids, 0), 84)
    np.testing.assert_array_equal(image[14:98], expected)
    assert not image[:14].any() and not image[98:].any()


def test_print_qr_dots(monkeypatch, ids):
    printer = use_printer(monkeypatch, SimulatedPrinter(TAPE_12))
    run(monkeypatch, print_labels, "-i", ids, "--only", "1", "--qr-dots", "3")

    [image] = printed_images(printer)
    np.testing.assert_array_equal(image, tape_label(*_row(ids, 0), 84, qr_dots=3))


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
    ],
)
def test_resolution_only_for_dry_run_with_height(monkeypatch, ids, options):
    no_printer(monkeypatch)
    with pytest.raises(SystemExit):
        run(monkeypatch, print_labels, "-i", ids, *options)


def test_print_no_tape(monkeypatch, ids):
    use_printer(monkeypatch, SimulatedPrinter(media=None))
    with pytest.raises(SystemExit, match="no tape"):
        run(monkeypatch, print_labels, "-i", ids)


def test_print_error_names_resume_point(monkeypatch, ids):
    printer = SimulatedPrinter(TAPE_12)
    batches = iter([None, PrintError("tape ran out", printed=4)])

    def fail_second(*args, **kwargs):
        if error := next(batches):
            raise error

    monkeypatch.setattr(printer, "_print", fail_second)
    use_printer(monkeypatch, printer)
    with pytest.raises(SystemExit, match=r"4 of 10 labels in batch 2.*--from 00015"):
        run(monkeypatch, print_labels, "-i", ids)


def test_print_timeout_names_batch_start(monkeypatch, ids):
    printer = SimulatedPrinter(TAPE_12)

    def stall(*args, **kwargs):
        raise DeviceTimeout("no reply")

    monkeypatch.setattr(printer, "_print", stall)
    use_printer(monkeypatch, printer)
    with pytest.raises(SystemExit, match=r"(?s)Check the tape.*--from 00001"):
        run(monkeypatch, print_labels, "-i", ids)


def fail_batch(monkeypatch, printer, number, error):
    """Make ``printer`` raise ``error`` on batch ``number``, counting from 1."""
    calls = iter(range(1, 1000))

    def fail(*args, **kwargs):
        if next(calls) == number:
            raise error

    monkeypatch.setattr(printer, "_print", fail)
    return use_printer(monkeypatch, printer)


@pytest.mark.parametrize(
    ("options", "printed", "resume"),
    [
        (["--only", "3,7,12", "--batch-size", "2"], 1, "--only 00007,00012"),
        (["--from", "10", "--to", "20"], 5, "--from 00015 --to 20"),
    ],
)
def test_print_error_resume_keeps_selection(monkeypatch, ids, options, printed, resume):
    fail_batch(monkeypatch, SimulatedPrinter(TAPE_12), 1, PrintError("jam", printed))
    with pytest.raises(SystemExit, match=f"Resume with {resume}$"):
        run(monkeypatch, print_labels, "-i", ids, *options)


def test_print_lost_connection_names_batch(monkeypatch, ids):
    fail_batch(monkeypatch, SimulatedPrinter(TAPE_12), 2, NotConnected("unplugged"))
    with pytest.raises(SystemExit, match=r"(?s)batch 2 \(unplugged\).*--from 00011$"):
        run(monkeypatch, print_labels, "-i", ids)


def test_print_tape_swapped_between_batches(monkeypatch, ids):
    printer = SimulatedPrinter(TAPE_18)
    first_batch = printer._print

    def swap_tape(*args, **kwargs):
        first_batch(*args, **kwargs)
        printer.load(TAPE_12)

    monkeypatch.setattr(printer, "_print", swap_tape)
    use_printer(monkeypatch, printer)
    with pytest.raises(SystemExit, match=r"before batch 2.*--from 00011$"):
        run(monkeypatch, print_labels, "-i", ids)


@pytest.mark.parametrize(
    ("pyusb", "message"),
    [(None, "pip install 'educelab-labels\\[printer\\]'"), (object(), "no libusb")],
)
def test_print_missing_usb(monkeypatch, ids, pyusb, message):
    def missing(serial):
        raise ImportError("no libusb")

    monkeypatch.setattr(print_labels, "_open_printer", missing)
    monkeypatch.setattr(print_labels, "find_spec", lambda name: pyusb)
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


def _row(path, i):
    row = list(csv.DictReader(path.open()))[i]
    return row["qr"], row["readable-l1"], row["readable-l2"]
