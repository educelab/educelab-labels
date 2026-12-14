"""``el-print-labels``: print sample labels on a Brother PT-1950/1960."""

import argparse
import math
import sys

import numpy as np

from educelab.labels.app import _common
from educelab.labels.tape import center_on_tape

EXTRA_MISSING = (
    "el-print-labels needs the printer extra: pip install 'educelab-labels[printer]'"
)

# Blank tape the PT-1950 feeds before each job (educelab-devices: docs/hardware/pt-1950)
LEADER_MM = 25


def _open_printer(serial_number: str | None):
    """Open the printer, or exit saying what to install if USB support is missing."""
    from educelab.devices.printers.ptouch import PTouchPrinter

    printer = PTouchPrinter(serial_number)
    try:
        printer.open()
    except ImportError as e:
        if (e.name or "").split(".")[0] == "usb":
            sys.exit(EXTRA_MISSING)
        sys.exit(str(e))  # libusb is missing, which no Python extra installs
    return printer


def main():
    try:
        from educelab.devices.errors import DeviceError
        from educelab.devices.printers import CutMode
    except ImportError:
        sys.exit(EXTRA_MISSING)

    parser = argparse.ArgumentParser(
        description="Print sample labels from a Sample List (made by el-gen-uuids) "
        "on a Brother PT-1950/1960 tape printer."
    )
    parser.add_argument(
        "--input", "-i", type=str, required=True, help="Input CSV file path"
    )
    parser.add_argument(
        "--cut",
        choices=[mode.value for mode in CutMode],
        default=CutMode.MARKS.value,
        help="marks (default): one strip per batch, with cut marks between labels. "
        "end: one strip per batch without marks. each: cut after every label, "
        f"which uses about {LEADER_MM} mm of extra tape per label",
    )
    parser.add_argument(
        "--batch-size",
        type=_common.positive(int),
        default=10,
        help="Labels sent to the printer at a time (default 10)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report how long the labels would be, without printing",
    )
    parser.add_argument(
        "--serial-number", help="Printer to use when more than one is attached"
    )
    _common.add_selection_options(parser)
    _common.add_qr_option(parser)
    _common.add_height_options(
        parser,
        " Without one, labels fill the loaded tape. A smaller label is centered on "
        "the tape. --ppi and --ppcm work only with --dry-run and a height; prints "
        "use the printer's own resolution.",
    )
    args = parser.parse_args()
    if _common.resolution_given(args) and not (
        args.dry_run and _common.height_given(args)
    ):
        parser.error(
            "--ppi and --ppcm work only with --dry-run and a height option; "
            "otherwise the printer's own resolution is used"
        )

    rows = _common.read_sample_list(args.input)
    rows = _common.select_samples(parser, args, rows)

    if args.dry_run and _common.height_given(args):
        ppi = _common.ppi(args)
        height = _common.height_dots(args, ppi)
        _report(rows, _common.draw_tape_labels(rows, height, args.qr_dots), args, ppi)
        return

    try:
        with _open_printer(args.serial_number) as printer:
            _print_labels(printer, rows, args)
    except DeviceError as e:
        sys.exit(str(e))


def _print_labels(printer, rows: list[dict], args: argparse.Namespace) -> None:
    """Draw the labels for the loaded tape, then report or print them."""
    from educelab.devices.errors import DeviceError, PrintError

    media = printer.media()
    if media is None:
        sys.exit("The printer has no tape loaded")
    if args.cut not in printer.capabilities.cut_modes:
        sys.exit(f"This printer can't cut {args.cut}")
    across_ppi, along_ppi = printer.capabilities.resolution_dpi
    height = _common.height_dots(args, across_ppi) or media.printable_height
    if height > media.printable_height:
        sys.exit(
            f"A {height}-dot label doesn't fit on the loaded "
            f"{media.width_mm:g} mm {media.kind}, which takes at most "
            f"{media.printable_height} dots"
        )
    labels = _common.draw_tape_labels(rows, height, args.qr_dots)
    if args.dry_run:
        _report(rows, labels, args, along_ppi)
        return

    print(
        f"Printing {_summary(labels, args, along_ppi)} "
        f"on {media.width_mm:g} mm {media.kind}"
    )
    labels = [center_on_tape(label, media.printable_height) for label in labels]
    size = args.batch_size
    count = _batch_count(rows, args)
    for start in range(0, len(rows), size):
        number = start // size + 1
        batch = rows[start : start + size]
        print(f"Batch {number} of {count}: {batch[0]['index']} to {batch[-1]['index']}")
        if printer.media() != media:
            sys.exit(
                f"The tape changed before batch {number}. Nothing in that batch "
                f"printed. Resume with {_resume(args, rows[start:])}"
            )
        try:
            printer.print(labels[start : start + size], cut=args.cut)
        except DeviceError as e:
            # PrintError counts the labels confirmed; others leave it unknown
            confirmed = e.printed if isinstance(e, PrintError) else 0
            msg = (
                f"Printing stopped during batch {number} ({e}). {confirmed} of its "
                f"{len(batch)} labels were confirmed printed; check the tape for more."
            )
            if later := rows[start + confirmed :]:
                msg += f" The earliest safe place to resume is {_resume(args, later)}"
            sys.exit(msg)
    print(f"Printed {len(rows)} labels")


def _resume(args: argparse.Namespace, remaining: list[dict]) -> str:
    """The selection options that print ``remaining`` and nothing else."""
    if args.only is not None:
        return "--only " + ",".join(row["index"] for row in remaining)
    hint = f"--from {remaining[0]['index']}"
    if args.last is not None:
        hint += f" --to {args.last}"
    return hint


def _batch_count(rows: list, args: argparse.Namespace) -> int:
    return math.ceil(len(rows) / args.batch_size)


def _length_mm(label: np.ndarray, ppi: float) -> float:
    return label.shape[1] / ppi * 25.4


def _summary(labels: list, args: argparse.Namespace, ppi: float) -> str:
    total = sum(_length_mm(label, ppi) for label in labels)
    shown = f"{total / 1000:.1f} m" if total >= 1000 else f"{total:.0f} mm"
    batches = _batch_count(labels, args)
    # With cut "each", every label is its own job on the PT-1950, with its own leader
    leaders = len(labels) if args.cut == "each" else batches
    return (
        f"{len(labels)} {'label' if len(labels) == 1 else 'labels'} in {batches} "
        f"{'batch' if batches == 1 else 'batches'}: about {shown} of labels, "
        f"plus about {leaders * LEADER_MM} mm of leader"
    )


def _report(rows: list[dict], labels: list, args: argparse.Namespace, ppi: float):
    for row, label in zip(rows, labels, strict=True):
        print(f"{row['index']}  {_length_mm(label, ppi):6.1f} mm")
    print(_summary(labels, args, ppi))


if __name__ == "__main__":
    main()
