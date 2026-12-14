"""Sample labels drawn for tape label printers."""

import numpy as np
import qrcode
from PIL import Image, ImageDraw

from educelab.labels._font import default_font

__all__ = ["center_on_tape", "tape_label"]

# (dots per module, quiet zone across the tape, quiet zone along it), in modules,
# largest first. A phone read Sample UUIDs at all three sizes on the PT-1950. The
# thin zone at 4 dots relies on the blank tape past the head on 18 mm.
QR_SIZES = ((4, 1, 2), (3, 2, 2), (2, 4, 4))

# 24 dots on 18 mm tape matches the text on a Label Sheet (3.4 mm)
TEXT_SIZE = 24 / 112


def tape_label(
    qr: str, l1: str, l2: str, height: int, qr_dots: int | None = None
) -> np.ndarray:
    """Draw a sample label as a bilevel image for a tape printer.

    The label has a QR code encoding ``qr``, followed by the two text lines
    ``l1`` and ``l2``, and it fills ``height`` dots across the tape. The QR
    code uses the largest size in `QR_SIZES` that fits, so its modules land
    on whole dots. Pass ``qr_dots`` to choose the dots per module instead:
    the code then keeps at least one module of quiet zone across the tape,
    which may be too little where the label meets a dark surface. The text
    scales with ``height``, and the label's length follows the longer line.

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

    font = default_font(max(1, round(height * TEXT_SIZE)))
    gap = round(height * 0.09)
    lines = [(text, font.getbbox(text)) for text in (l1, l2)]
    text_w = max(right - left for _, (left, _, right, _) in lines)
    text_h = sum(bottom - top for _, (_, top, _, bottom) in lines) + gap

    canvas = Image.new("L", (text_x + text_w + quiet, height), color=255)
    draw = ImageDraw.Draw(canvas)
    draw.fontmode = "1"  # no antialiasing, so every pixel is ink or not
    y = (height - text_h) // 2
    for text, (left, top, _, bottom) in lines:
        draw.text((text_x - left, y - top), text, fill=0, font=font)
        y += bottom - top + gap

    label = np.asarray(canvas) < 128
    top = (height - qr_size) // 2
    label[top : top + qr_size, quiet : quiet + qr_size] = code
    return label


def center_on_tape(label: np.ndarray, printable_height: int) -> np.ndarray:
    """Pad ``label`` with blank rows so it sits centered across the tape.

    Printers put an image shorter than the tape's printable height at the top
    of it, so a label drawn for narrower tape needs this to print centered.

    Raises:
        ValueError: ``label`` is taller than ``printable_height``.
    """
    spare = printable_height - label.shape[0]
    if spare < 0:
        raise ValueError(
            f"a {label.shape[0]}-row label doesn't fit in {printable_height} rows"
        )
    if spare == 0:
        return label
    return np.pad(label, ((spare // 2, spare - spare // 2), (0, 0)))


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
    sizes = QR_SIZES
    if dots is not None:
        # A chosen size keeps one module across, and the automatic zone along
        along = next((a for d, _, a in QR_SIZES if d == dots), 2)
        sizes = ((dots, 1, along),)
    for size, across, along in sizes:
        if (count + 2 * across) * size <= height:
            return modules.repeat(size, axis=0).repeat(size, axis=1), along * size
    needed = min((count + 2 * across) * size for size, across, _ in sizes)
    chosen = "" if dots is None else f" at {dots} dots per module"
    raise ValueError(
        f"a {count}x{count} QR code{chosen} needs at least {needed} dots across "
        f"the tape; this tape has {height}"
    )
