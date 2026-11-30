"""Convert same-size sprite PNGs to indexed frames for the handoff example."""
import argparse
import json
from pathlib import Path

from PIL import Image

KEYS = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--foot", nargs=2, type=int, required=True)
    cli.add_argument("--effect", nargs=2, type=int, required=True)
    cli.add_argument("png", nargs="+", type=Path)
    args = cli.parse_args()
    frames = []
    colors = {}
    size = None
    for path in args.png:
        with Image.open(path) as src:
            if size is None:
                size = src.size
            if src.format != "PNG" or src.size != size or getattr(src, "n_frames", 1) != 1:
                cli.error("use single-frame PNGs on a shared canvas")
            image = src.convert("RGBA")
        rows = []
        for y in range(image.height):
            row = []
            for x in range(image.width):
                r, g, b, a = image.getpixel((x, y))
                if a == 0:
                    row.append(".")
                elif a != 255:
                    cli.error("use binary alpha")
                else:
                    color = f"#{r:02x}{g:02x}{b:02x}"
                    if color not in colors:
                        if len(colors) == len(KEYS):
                            cli.error("too many colors for a shared palette")
                        colors[color] = KEYS[len(colors)]
                    row.append(colors[color])
            rows.append("".join(row))
        if all(set(row) == {"."} for row in rows):
            cli.error("empty frame")
        frames.append(rows)
    for x, y in (args.foot, args.effect):
        if not (0 <= x < size[0] and 0 <= y < size[1]):
            cli.error("anchors must be on the canvas")
    print(json.dumps(dict(palette=list(colors), foot=args.foot, effect=args.effect, frames=frames)))


if __name__ == "__main__":
    main()
