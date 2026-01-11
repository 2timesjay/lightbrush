#!/usr/bin/env python3
import argparse

import numpy as np

from lightbrush.capture.projector import ProjectorWindow


def _checker_pattern(height: int, width: int) -> np.ndarray:
    size = max(min(height, width) // 10, 32)
    yy, xx = np.indices((height, width))
    check = ((xx // size + yy // size) % 2).astype(np.uint8)
    return check * 255


def _crosshair_pattern(height: int, width: int) -> np.ndarray:
    img = np.zeros((height, width), dtype=np.uint8)
    thickness = max(min(height, width) // 150, 2)
    cx = width // 2
    cy = height // 2
    img[:, max(cx - thickness, 0) : cx + thickness + 1] = 255
    img[max(cy - thickness, 0) : cy + thickness + 1, :] = 255
    return img


def build_pattern(name: str, height: int, width: int) -> np.ndarray:
    if name == "black":
        return np.zeros((height, width), dtype=np.uint8)
    if name == "white":
        return np.full((height, width), 255, dtype=np.uint8)
    if name == "gray":
        return np.full((height, width), 127, dtype=np.uint8)
    if name == "checker":
        return _checker_pattern(height, width)
    if name == "crosshair":
        return _crosshair_pattern(height, width)
    raise ValueError(f"Unknown pattern '{name}'")


def print_instructions(patterns: list[str]) -> None:
    print("Projector window opened.")
    print("Keys: 1-5 select pattern, N next, P prev, F fullscreen toggle, Q quit.")
    for idx, name in enumerate(patterns, start=1):
        print(f"  {idx}. {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Lightbrush projector window")
    parser.add_argument("--width", type=int, required=True)
    parser.add_argument("--height", type=int, required=True)
    parser.add_argument("--pattern", type=str, default="gray")
    parser.add_argument("--fullscreen", action="store_true")
    args = parser.parse_args()

    patterns = ["gray", "white", "black", "checker", "crosshair"]
    pattern_index = patterns.index(args.pattern) if args.pattern in patterns else 0

    projector = ProjectorWindow(width=args.width, height=args.height, fullscreen=args.fullscreen)
    print_instructions(patterns)

    while True:
        frame = build_pattern(patterns[pattern_index], args.height, args.width)
        key = projector.show(frame, delay_ms=30)
        if key in (ord("q"), 27):
            break
        if key == ord("f"):
            projector.toggle_fullscreen()
        if key == ord("n"):
            pattern_index = (pattern_index + 1) % len(patterns)
        if key == ord("p"):
            pattern_index = (pattern_index - 1) % len(patterns)
        if key in (ord("1"), ord("2"), ord("3"), ord("4"), ord("5")):
            pattern_index = int(chr(key)) - 1

    projector.close()


if __name__ == "__main__":
    main()
