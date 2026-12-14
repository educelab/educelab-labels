import argparse
import math
from pathlib import Path

import qrcode
from PIL import Image, ImageDraw, ImageFont

from educelab.labels._font import default_font
from educelab.labels.app import _common

# Setup qr code generator
# 495x495
QR_GEN = qrcode.QRCode(box_size=15)


def create_label(
    width: int,
    height: int,
    qr: str,
    l1: str,
    l2: str,
    font: ImageFont.FreeTypeFont | None = None,
) -> Image.Image:
    if font is None:
        font = default_font(80)
    qr_pad = 0
    line_spacing = 40

    # setup label image
    label = Image.new("L", (width, height), color=255)

    # add QR code
    QR_GEN.add_data(qr)
    QR_GEN.make(fit=True)
    code_img = QR_GEN.make_image().get_image()
    QR_GEN.clear()
    y_offset = int((height - code_img.size[1]) / 2)
    label.paste(code_img, (qr_pad, y_offset))

    # add text
    text_margin = qr_pad + code_img.size[0] - 50
    text_area = width - text_margin

    # setup drawing
    d1 = ImageDraw.Draw(label)

    # calculate sizes
    l1_l, l1_t, l1_r, l1_b = font.getbbox(l1)
    l2_l, l2_t, l2_r, l2_b = font.getbbox(l2)
    l1_height = l1_b - l1_t
    l2_height = l2_b - l2_t
    text_height = l1_height + l2_height + line_spacing
    # write line 1
    x_offset = text_margin + (text_area - (l1_r - l1_l)) / 2
    y_offset = (height - text_height) / 2
    d1.text((x_offset, y_offset), l1, fill=0, font=font)
    # write line 2
    x_offset = text_margin + (text_area - (l2_r - l2_l)) / 2
    y_offset += l1_height + line_spacing
    d1.text((x_offset, y_offset), l2, fill=0, font=font)

    return label


def main():
    parser = argparse.ArgumentParser(
        description="Draw sample labels from a Sample List (made by el-gen-uuids)."
    )
    parser.add_argument(
        "--input", "-i", type=str, required=True, help="Input CSV file path"
    )
    parser.add_argument("--output", "-o", type=str, help="Output directory")
    parser.add_argument(
        "--file-prefix", "-p", type=str, default="", help="Prefix for generated files"
    )
    parser.add_argument(
        "--format",
        choices=["sheets", "tape"],
        default="sheets",
        help="sheets (default): 8.5x11 inch Label Sheets as TIFFs. tape: one PNG "
        "per sample, named by sample index, exactly as el-print-labels prints it",
    )
    _common.add_selection_options(parser)
    _common.add_height_options(
        parser, f" For --format tape only (default {_common.DEFAULT_HEIGHT_DOTS} dots)."
    )
    _common.add_qr_option(parser)
    args = parser.parse_args()
    if args.format != "tape" and (
        _common.height_given(args)
        or _common.resolution_given(args)
        or args.qr_dots is not None
    ):
        parser.error(
            "height, resolution and --qr-dots options apply only to --format tape"
        )

    rows = _common.read_sample_list(args.input)
    rows = _common.select_samples(parser, args, rows)

    # Get output dir
    if args.output is not None:
        output_dir = Path(args.output)
    else:
        output_dir = Path("qrcodes/")
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.format == "tape":
        _write_tape(rows, args, output_dir)
    else:
        _write_sheets(rows, output_dir, args.file_prefix)


def _write_tape(rows: list[dict], args: argparse.Namespace, output_dir: Path) -> None:
    ppi = _common.ppi(args)
    height = _common.height_dots(args, ppi) or _common.DEFAULT_HEIGHT_DOTS
    for row, label in zip(
        rows, _common.draw_tape_labels(rows, height, args.qr_dots), strict=True
    ):
        # Inverted, because True is ink and Pillow draws True as white
        Image.fromarray(~label).save(
            output_dir / f"{args.file_prefix}{row['index']}.png", dpi=(ppi, ppi)
        )


def _write_sheets(data: list[dict], output_dir: Path, prefix: str) -> None:
    # Label parameters
    label_h_in = 3 / 4
    label_w_in = 4
    ppi = 600
    label_h = math.ceil(ppi * label_h_in)
    label_w = math.ceil(ppi * label_w_in)

    # Label sheet parameters
    sheet_width = math.ceil(8.5 * ppi)
    sheet_height = math.ceil(11 * ppi)
    label_pad = math.ceil(0.1 * ppi)
    labels_x = sheet_width // (label_w + label_pad)
    labels_y = sheet_height // (label_h + label_pad)
    label_offset_x = label_w + label_pad
    label_offset_y = label_h + label_pad
    start_x = (sheet_width - labels_x * label_offset_x) / 2
    start_y = (sheet_height - labels_y * label_offset_y) / 2

    # Generate and layout each label
    x_index = 0
    y_index = 0
    sheet_idx = 0
    sheet = Image.new("L", (sheet_width, sheet_height), color=245)
    for entry in data:
        # create label image
        label = create_label(
            width=label_w,
            height=label_h,
            qr=entry["qr"],
            l1=entry["readable-l1"],
            l2=entry["readable-l2"],
        )

        # paste label into sheet
        x_pos = int(start_x + x_index * label_offset_x)
        y_pos = int(start_y + y_index * label_offset_y)
        sheet.paste(label, (x_pos, y_pos))

        # increment counters
        x_index += 1
        if x_index == labels_x:
            x_index = 0
            y_index += 1
        if y_index == labels_y:
            y_index = 0
            sheet.save(
                output_dir / f"{prefix}{sheet_idx:03}.tif",
                dpi=(ppi, ppi),
                compression="tiff_lzw",
            )
            sheet_idx += 1
            sheet = Image.new("L", (sheet_width, sheet_height), color=245)

    # save last sheet if not full
    if x_index != 0 or y_index != 0:
        sheet.save(
            output_dir / f"{prefix}{sheet_idx:03}.tif",
            dpi=(ppi, ppi),
            compression="tiff_lzw",
        )


if __name__ == "__main__":
    main()
