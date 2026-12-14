from functools import cache
from importlib.resources import files
from io import BytesIO

from PIL import ImageFont


@cache
def _font_data() -> bytes:
    return (
        files("educelab.labels").joinpath("fonts/CourierPrime-Regular.ttf").read_bytes()
    )


def default_font(size: int) -> ImageFont.FreeTypeFont:
    """Courier Prime at ``size`` pixels, the font shipped for every label design."""
    return ImageFont.truetype(BytesIO(_font_data()), size)
