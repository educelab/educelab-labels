"""Options and Sample List handling shared by the el-* commands."""

import argparse
import csv
import math
import sys
from pathlib import Path

import numpy as np

from educelab.labels.tape import tape_label

DEFAULT_PPI = 180.0
DEFAULT_HEIGHT_DOTS = 112  # 18 mm tape on the PT-1950/1960


def read_sample_list(path: str) -> list[dict[str, str]]:
    """Read a Sample List, exiting with a message if it has no usable index."""
    with Path(path).open(newline="") as csvfile:
        reader = csv.DictReader(csvfile)
        rows = list(reader)
        columns = reader.fieldnames or []
    if "index" not in columns:
        sys.exit(
            f"{path} has no index column. Regenerate it with el-gen-uuids: "
            "the UUIDs come out the same."
        )
    for row in rows:
        if not row["index"].isdecimal():
            sys.exit(f"{path} has a sample index that isn't a number: {row['index']!r}")
    if not rows:
        sys.exit(f"{path} has no samples")
    return rows


def add_selection_options(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group(
        "selecting samples",
        "Sample indices match as numbers, so 7 and 00007 are the same sample.",
    )
    group.add_argument(
        "--from", dest="first", metavar="INDEX", help="First sample index to include"
    )
    group.add_argument(
        "--to", dest="last", metavar="INDEX", help="Last sample index to include"
    )
    group.add_argument(
        "--only",
        metavar="INDEX,...",
        help="Comma-separated sample indices. Can't be combined with --from or --to",
    )


def select_samples(
    parser: argparse.ArgumentParser, args: argparse.Namespace, rows: list[dict]
) -> list[dict]:
    """The rows chosen by ``--from``, ``--to`` and ``--only``, in Sample List order."""
    if args.only is not None and (args.first is not None or args.last is not None):
        parser.error("--only can't be combined with --from or --to")

    by_index = {int(row["index"]): row for row in rows}

    def index(text: str, option: str) -> int:
        if not text.strip().isdecimal():
            parser.error(f"{option} takes sample indices, not {text!r}")
        value = int(text)
        if value not in by_index:
            parser.error(
                f"{option}: sample index {text.strip()} isn't in the Sample List"
            )
        return value

    if args.only is not None:
        wanted = {index(part, "--only") for part in args.only.split(",")}
        return [row for row in rows if int(row["index"]) in wanted]

    low = index(args.first, "--from") if args.first is not None else -math.inf
    high = index(args.last, "--to") if args.last is not None else math.inf
    if low > high:
        parser.error("--from comes after --to")
    return [row for row in rows if low <= int(row["index"]) <= high]


def add_height_options(parser: argparse.ArgumentParser, help_suffix: str) -> None:
    group = parser.add_argument_group(
        "tape label height",
        "Give the height in dots, or in mm or inches at the resolution set by "
        "--ppi or --ppcm. On a PT-1950/1960, 18 mm tape takes 112 dots and "
        "12 mm tape 84." + help_suffix,
    )
    height = group.add_mutually_exclusive_group()
    height.add_argument("--height-dots", type=_positive(int), metavar="DOTS")
    height.add_argument("--height-mm", type=_positive(float), metavar="MM")
    height.add_argument("--height-in", type=_positive(float), metavar="IN")
    resolution = group.add_mutually_exclusive_group()
    resolution.add_argument(
        "--ppi", type=_positive(float), help=f"Dots per inch (default {DEFAULT_PPI:g})"
    )
    resolution.add_argument("--ppcm", type=_positive(float), help="Dots per cm")


def add_qr_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--qr-dots",
        type=_positive(int),
        metavar="DOTS",
        help="Printer dots per QR code module. By default, the largest size "
        "that keeps a safe blank border around the code. A larger size can "
        "leave as little as one module of border at the tape's edges, which may "
        "not scan on a dark surface",
    )


def height_given(args: argparse.Namespace) -> bool:
    return any(
        v is not None for v in (args.height_dots, args.height_mm, args.height_in)
    )


def resolution_given(args: argparse.Namespace) -> bool:
    return args.ppi is not None or args.ppcm is not None


def ppi(args: argparse.Namespace) -> float:
    if args.ppcm is not None:
        return args.ppcm * 2.54
    return args.ppi if args.ppi is not None else DEFAULT_PPI


def height_dots(args: argparse.Namespace, dots_per_inch: float) -> int | None:
    """The height given on the command line in whole dots, rounded down."""
    if args.height_dots is not None:
        return args.height_dots
    if args.height_mm is not None:
        inches = args.height_mm / 25.4
    elif args.height_in is not None:
        inches = args.height_in
    else:
        return None
    # The small allowance keeps float error from losing a whole dot
    dots = math.floor(inches * dots_per_inch + 1e-9)
    if dots < 1:
        sys.exit("That height is less than one dot at this resolution")
    return dots


def draw_tape_labels(
    rows: list[dict], height: int, qr_dots: int | None = None
) -> list[np.ndarray]:
    """Draw the tape label for each sample, as both el-gen-labels and el-print-labels do."""
    try:
        return [
            tape_label(
                row["qr"],
                row["readable-l1"],
                row["readable-l2"],
                height,
                qr_dots=qr_dots,
            )
            for row in rows
        ]
    except ValueError as e:
        sys.exit(f"Can't fit the label in {height} dots: {e}")


def _positive(kind):
    def parse(text: str):
        value = kind(text)
        if value <= 0:
            raise argparse.ArgumentTypeError(f"must be more than 0, not {text}")
        return value

    parse.__name__ = kind.__name__  # argparse names the type in its errors
    return parse
