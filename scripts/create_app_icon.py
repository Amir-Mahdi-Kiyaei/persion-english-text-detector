"""Create the local app icon from primitive shapes using the pinned Pillow build tool."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    scale = 4
    size = 256
    image = Image.new("RGBA", (size * scale, size * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    s = lambda value: int(value * scale)
    draw.rounded_rectangle((s(8), s(8), s(248), s(248)), radius=s(52), fill="#14243A")
    draw.rounded_rectangle((s(54), s(34), s(197), s(222)), radius=s(17), fill="#F7FAFF")
    draw.polygon([(s(158), s(34)), (s(197), s(72)), (s(158), s(72))], fill="#C9D8E9")
    draw.rounded_rectangle((s(76), s(95), s(167), s(106)), radius=s(5), fill="#91A6C0")
    draw.rounded_rectangle((s(76), s(122), s(175), s(133)), radius=s(5), fill="#91A6C0")
    draw.rounded_rectangle((s(76), s(149), s(150), s(160)), radius=s(5), fill="#91A6C0")
    draw.rounded_rectangle((s(76), s(176), s(128), s(187)), radius=s(5), fill="#91A6C0")
    draw.ellipse((s(143), s(150), s(221), s(228)), fill="#13A89E", outline="#F7FAFF", width=s(7))
    draw.line([(s(161), s(188)), (s(176), s(202)), (s(202), s(173))], fill="#FFFFFF", width=s(9), joint="curve")
    image = image.resize((size, size), Image.Resampling.LANCZOS)
    (ROOT / "assets").mkdir(exist_ok=True)
    image.save(ROOT / "assets" / "article_detector.ico", format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    image.save(ROOT / "assets" / "article_detector_icon.png", format="PNG", optimize=True)


if __name__ == "__main__":
    main()
