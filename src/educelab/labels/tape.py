"""Sample labels drawn for tape label printers."""

import numpy as np
import qrcode
from PIL import Image, ImageDraw, ImageFont

from educelab.labels._font import default_font

__all__ = ["tape_label"]

# (dots per module, quiet zone across the tape, quiet zone along it), in modules,
# largest first. A phone read Sample UUIDs at all three sizes on the PT-1950. The
# thin zone at 4 dots relies on the blank tape past the head on 18 mm.
QR_SIZES = ((4, 1, 2), (3, 2, 2), (2, 4, 4))

# 24 dots on 18 mm tape matches the text on a Label Sheet (3.4 mm)
TEXT_SIZE = 24 / 112


def tape_label(
    qr: str,
    l1: str,
    l2: str,
    height: int,
    font: ImageFont.FreeTypeFont | None = None,
    qr_dots: int | None = None,
) -> np.ndarray:
    """Draw a sample label as a bilevel image for a tape printer.

    The label has a QR code encoding ``qr``, followed by the two text lines
    ``l1`` and ``l2``, and it fills ``height`` dots across the tape. The QR
    code uses the largest size in `QR_SIZES` that fits, so its modules land
    on whole dots. Pass ``qr_dots`` to choose the dots per module instead:
    the code then keeps at least one module of quiet zone across the tape,
    which may be too little where the label meets a dark surface. The text scales with ``height``, and the label's
    length follows the longer text line.

    Returns:
        A 2-D ``bool`` array with ``height`` rows, where ``True`` is ink.
        Rows run across the tape and columns along it, as
        ``educelab.devices`` printers expect.

    Raises:
        ValueError: ``height`` is too small for the QR code, or for
            ``qr_dots``.
    """
    code, quiet = _qr_code(qr, height, qr_dots)
    qr_size = code.shape[0]
    text_x = quiet + qr_size + quiet

    if font is None:
        font = default_font(max(1, round(height * TEXT_SIZE)))
    gap = round(height * 0.09)
    l1_box = font.getbbox(l1)
    l2_box = font.getbbox(l2)
    l1_h = l1_box[3] - l1_box[1]
    l2_h = l2_box[3] - l2_box[1]
    text_w = max(l1_box[2] - l1_box[0], l2_box[2] - l2_box[0])

    canvas = Image.new("L", (text_x + text_w + quiet, height), color=255)
    draw = ImageDraw.Draw(canvas)
    draw.fontmode = "1"  # no antialiasing, so every pixel is ink or not
    y = (height - (l1_h + gap + l2_h)) // 2
    draw.text((text_x - l1_box[0], y - l1_box[1]), l1, fill=0, font=font)
    y += l1_h + gap
    draw.text((text_x - l2_box[0], y - l2_box[1]), l2, fill=0, font=font)

    label = np.asarray(canvas) < 128
    top = (height - qr_size) // 2
    label[top : top + qr_size, quiet : quiet + qr_size] = code
    return label


def _qr_code(data: str, height: int, dots: int | None) -> tuple[np.ndarray, int]:
    """The QR code scaled to whole dots, and its quiet zone along the tape in dots.

    The code is centered across the tape, so the quiet zone there is whatever
    is left over, at least the size `QR_SIZES` asks for.
    """
    qr = qrcode.QRCode(border=0)
    qr.add_data(data)
    qr.make(fit=True)
    modules = np.array(qr.get_matrix(), dtype=bool)
    count = modules.shape[0]
    if dots is not None:
        if (count + 2) * dots > height:
            raise ValueError(
                f"a {count}x{count} QR code at {dots} dots per module needs at "
                f"least {(count + 2) * dots} dots across the tape; this tape has "
                f"{height}"
            )
        # Along the tape, keep the zone the automatic sizes use at this size
        along = next((a for d, _, a in QR_SIZES if d == dots), 2)
        return modules.repeat(dots, axis=0).repeat(dots, axis=1), along * dots
    for size, across, along in QR_SIZES:
        if (count + 2 * across) * size <= height:
            return modules.repeat(size, axis=0).repeat(size, axis=1), along * size
    smallest = min((count + 2 * across) * size for size, across, _ in QR_SIZES)
    raise ValueError(
        f"a {count}x{count} QR code needs at least {smallest} dots across the "
        f"tape; this tape has {height}"
    )
