"""``el-print-labels``: print sample labels on a Brother PT-1950/1960."""

import argparse
import sys
from importlib.util import find_spec

import numpy as np

from educelab.labels.app import _common

EXTRA_MISSING = (
    "el-print-labels needs the printer extra: pip install 'educelab-labels[printer]'"
)

# Blank tape the PT-1950 feeds before each job (educelab-devices: docs/hardware/pt-1950)
LEADER_MM = 25


def _open_printer(serial_number: str | None):
    from educelab.devices.printers.ptouch import PTouchPrinter

    return PTouchPrinter(serial_number)


def main():
    try:
        from educelab.devices.errors import DeviceError, PrintError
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
        type=int,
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
    if args.batch_size < 1:
        parser.error("--batch-size must be at least 1")
    if _common.resolution_given(args) and not (
        args.dry_run and _common.height_given(args)
    ):
        parser.error(
            "--ppi and --ppcm work only with --dry-run and a height option; "
            "otherwise the printer's own resolution is used"
        )

    rows = _common.read_sample_list(args.input)
    rows = _common.select_samples(parser, args, rows)
    batches = [
        rows[i : i + args.batch_size] for i in range(0, len(rows), args.batch_size)
    ]

    if args.dry_run and _common.height_given(args):
        ppi = _common.ppi(args)
        labels = _common.draw_tape_labels(
            rows, _common.height_dots(args, ppi), args.qr_dots
        )
        _report(rows, labels, batches, args.cut, ppi)
        return

    try:
        with _open_printer(args.serial_number) as printer:
            media = printer.media()
            if media is None:
                sys.exit("The printer has no tape loaded")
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
                _report(rows, labels, batches, args.cut, along_ppi)
                return

            print(
                f"Printing {_summary(labels, batches, args.cut, along_ppi)} "
                f"on {media.width_mm:g} mm {media.kind}"
            )
            labels = [_center(label, media.printable_height) for label in labels]
            done = 0
            for number, batch in enumerate(batches, start=1):
                first = batch[0]["index"]
                print(
                    f"Batch {number} of {len(batches)}: {first} to {batch[-1]['index']}"
                )
                try:
                    printer.print(labels[done : done + len(batch)], cut=args.cut)
                except PrintError as e:
                    msg = (
                        f"Printing stopped after {e.printed} of {len(batch)} labels "
                        f"in batch {number} ({e})."
                    )
                    later = rows[done + e.printed :]
                    if later:
                        msg += f" Resume with {_resume(args, later)}"
                    sys.exit(msg)
                except ValueError as e:
                    # The printer checks the tape again for every batch
                    sys.exit(
                        f"The tape changed before batch {number} ({e}). Nothing in "
                        f"that batch printed. Resume with {_resume(args, rows[done:])}"
                    )
                except DeviceError as e:
                    # A timeout or lost connection: how much printed is unknown
                    sys.exit(
                        f"Printing failed during batch {number} ({e}). Check the "
                        "tape to see which labels printed. The earliest safe place "
                        f"to resume is {_resume(args, rows[done:])}"
                    )
                done += len(batch)
            print(f"Printed {done} labels")
    except ImportError as e:
        if find_spec("usb") is None:
            sys.exit(EXTRA_MISSING)
        sys.exit(str(e))  # libusb is missing, which no Python extra installs
    except DeviceError as e:
        sys.exit(str(e))


def _resume(args: argparse.Namespace, remaining: list[dict]) -> str:
    """The selection options that print ``remaining`` and nothing else."""
    if args.only is not None:
        return "--only " + ",".join(row["index"] for row in remaining)
    hint = f"--from {remaining[0]['index']}"
    if args.last is not None:
        hint += f" --to {args.last}"
    return hint


def _center(label: np.ndarray, height: int) -> np.ndarray:
    spare = height - label.shape[0]
    return np.pad(label, ((spare // 2, spare - spare // 2), (0, 0)))


def _length_mm(label: np.ndarray, ppi: float) -> float:
    return label.shape[1] / ppi * 25.4


def _leader_count(batches: list[list], cut: str) -> int:
    # With cut "each", every label is its own job on the PT-1950, with its own leader
    return sum(len(b) for b in batches) if cut == "each" else len(batches)


def _summary(labels: list, batches: list[list], cut: str, ppi: float) -> str:
    total = sum(_length_mm(label, ppi) for label in labels)
    shown = f"{total / 1000:.1f} m" if total >= 1000 else f"{total:.0f} mm"
    leaders = _leader_count(batches, cut)
    return (
        f"{len(labels)} {'label' if len(labels) == 1 else 'labels'} in {len(batches)} "
        f"{'batch' if len(batches) == 1 else 'batches'}: about {shown} of labels, "
        f"plus about {leaders * LEADER_MM} mm of leader"
    )


def _report(rows: list[dict], labels: list, batches: list, cut: str, ppi: float):
    for row, label in zip(rows, labels, strict=True):
        print(f"{row['index']}  {_length_mm(label, ppi):6.1f} mm")
    print(_summary(labels, batches, cut, ppi))


if __name__ == "__main__":
    main()
