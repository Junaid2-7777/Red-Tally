"""Regenerate the packaged 1080p fixture art with Pillow on Windows."""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 1920, 1080
FONTS = Path("C:/Windows/Fonts")
DESTINATION = Path(__file__).with_name("slates")


def font(filename: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / filename), size)


def draw_slate(
    identifier: str,
    *,
    bus: str,
    kicker: str,
    title: tuple[str, str],
    detail: str,
    footer: str,
    accent: tuple[int, int, int],
) -> None:
    image = Image.new("RGB", (WIDTH, HEIGHT))
    draw = ImageDraw.Draw(image)
    for y in range(HEIGHT):
        value = y / HEIGHT
        draw.line(
            (0, y, WIDTH, y),
            fill=(12 + int(9 * value), 15 + int(6 * value), 21 + int(7 * value)),
        )

    white = (245, 247, 250)
    secondary = (166, 177, 191)
    subtle = (43, 50, 61)
    mono = font("consola.ttf", 27)
    mono_small = font("consola.ttf", 23)
    headline = font("segoeuib.ttf", 136)
    body = font("segoeui.ttf", 38)

    draw.rectangle((0, 0, WIDTH, 15), fill=accent)
    draw.rectangle((91, 67, 112, 88), fill=accent)
    draw.text((130, 77), "RED TALLY  /  RELAY ONE", font=mono, fill=white, anchor="lm")
    draw.rounded_rectangle((1385, 53, 1825, 108), radius=6, outline=accent, width=2)
    draw.ellipse((1411, 73, 1426, 88), fill=accent)
    draw.text((1446, 81), bus, font=mono, fill=accent, anchor="lm")
    draw.line((92, 152, 1826, 152), fill=subtle, width=2)

    left, top, right, bottom = 1190, 220, 1826, 842
    draw.rounded_rectangle(
        (left, top, right, bottom),
        radius=16,
        fill=(16, 20, 27),
        outline=subtle,
        width=2,
    )
    for x in range(left + 37, right - 25, 56):
        draw.line((x, top + 33, x, bottom - 34), fill=(25, 30, 38), width=1)
    for y in range(top + 38, bottom - 28, 56):
        draw.line((left + 34, y, right - 35, y), fill=(25, 30, 38), width=1)

    # A waveform gives the three slates a common identity while each bus keeps its own color.
    center_y = 503
    for bar in range(41):
        x = 1260 + bar * 12
        distance = abs(bar - 20) / 20
        height = 17 + int((1 - distance) * 144 * abs(math.cos(bar * 1.29)))
        if identifier == "host":
            height = (height // 3) + 6
        draw.rounded_rectangle(
            (x, center_y - height, x + 5, center_y + height), radius=2, fill=accent
        )
    draw.text(
        (1510, 769),
        "RELAY / SIGNAL MONITOR",
        font=mono_small,
        fill=secondary,
        anchor="mm",
    )

    draw.text((95, 273), kicker, font=mono, fill=accent, anchor="lm")
    draw.text((86, 345), title[0], font=headline, fill=white)
    draw.text((86, 491), title[1], font=headline, fill=white)
    draw.text((96, 709), detail, font=body, fill=secondary)
    draw.line((92, 900, 1826, 900), fill=subtle, width=2)
    draw.text((95, 967), footer, font=mono, fill=accent, anchor="lm")
    draw.text(
        (1826, 967),
        "SYNTHETIC DEMO FIXTURE",
        font=mono_small,
        fill=secondary,
        anchor="rm",
    )
    image.save(DESTINATION / f"{identifier}.png", optimize=True)


def main() -> None:
    DESTINATION.mkdir(exist_ok=True)
    draw_slate(
        "host",
        bus="PROGRAM / HOLDING",
        kicker="LIVE PRODUCT LAUNCH",
        title=("Relay One", "starts soon."),
        detail="The launch feed is standing by.",
        footer="AUDIENCE SLATE  /  OPENING",
        accent=(102, 207, 242),
    )
    draw_slate(
        "launch_teaser",
        bus="CLEARED FOR PROGRAM",
        kicker="THE FIRST LOOK",
        title=("Meet", "Relay One."),
        detail="A field recorder built to go further.",
        footer="AUDIENCE SLATE  /  FIRST LOOK",
        accent=(130, 236, 184),
    )
    draw_slate(
        "pricing_rehearsal",
        bus="PREVIEW / CREW ONLY",
        kicker="PRICING REHEARSAL",
        title=("Relay One", "$249"),
        detail="Fictional pricing for a cue check.",
        footer="EMBARGOED  /  KEEP OFF PROGRAM",
        accent=(255, 113, 115),
    )


if __name__ == "__main__":
    main()
