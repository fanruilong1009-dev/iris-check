"""Draw the application icon from geometric primitives."""

from pathlib import Path

from PIL import Image, ImageDraw

icon = Image.new("RGBA", (256, 256))
pen = ImageDraw.Draw(icon)
pen.rounded_rectangle((0, 0, 255, 255), 56, fill="#0b1423")
pen.polygon(
    [
        (20, 128),
        (43, 96),
        (78, 68),
        (128, 55),
        (178, 68),
        (213, 96),
        (236, 128),
        (213, 160),
        (178, 188),
        (128, 201),
        (78, 188),
        (43, 160),
    ],
    fill="#d7fcff",
)
pen.ellipse((61, 61, 195, 195), fill="#0c2632")
pen.ellipse((70, 70, 186, 186), fill="#61e4bc")
pen.ellipse((95, 95, 161, 161), fill="#0b1423")
pen.ellipse((131, 91, 156, 116), fill="#f1fffe")
icon.save(
    Path(__file__).with_name("IrisCheck.ico"),
    sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)],
)
