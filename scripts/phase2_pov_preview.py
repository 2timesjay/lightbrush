#!/usr/bin/env python3
import argparse
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from lightbrush.calibration.store import load_calibration
from lightbrush.capture.projector import ProjectorWindow
from lightbrush.visualize.camera_pov import camera_to_projector, generate_camera_pattern, preview_patterns


def find_latest_calibration(root: Path) -> Optional[Path]:
    if not root.exists():
        return None
    runs = [path for path in root.iterdir() if path.is_dir()]
    if not runs:
        return None
    return sorted(runs)[-1]


def print_instructions(patterns: list[str]) -> None:
    print("Prewarp preview running.")
    print("Keys: 1-4 select pattern, N next, P prev, F fullscreen toggle, Q quit.")
    print("Patterns:")
    for idx, name in enumerate(patterns, start=1):
        print(f"  {idx}. {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Lightbrush prewarp preview (camera POV patterns)")
    parser.add_argument("--calibration", type=str, default=None)
    parser.add_argument("--pattern", type=str, default="rings")
    parser.add_argument("--fullscreen", action="store_true")
    parser.add_argument("--ignore-mask", action="store_true")
    parser.add_argument("--min-conf", type=float, default=None)
    args = parser.parse_args()

    calib_root = Path("data") / "calibration"
    calibration_dir = Path(args.calibration) if args.calibration else find_latest_calibration(calib_root)
    if calibration_dir is None or not calibration_dir.exists():
        raise SystemExit("No calibration found. Run Phase 2 setup first.")

    data = load_calibration(calibration_dir)
    u_map = data["u_map"]
    v_map = data["v_map"]
    valid_mask = data["valid_mask"]
    conf = data.get("conf")
    meta = data.get("meta", {})

    projector_width = int(meta.get("projector_width", np.max(u_map) + 1))
    projector_height = int(meta.get("projector_height", np.max(v_map) + 1))

    patterns = list(preview_patterns())
    if args.pattern in patterns:
        pattern_index = patterns.index(args.pattern)
    else:
        pattern_index = 0

    cam_height, cam_width = u_map.shape[:2]
    mask = valid_mask.astype(np.uint8)
    if args.ignore_mask:
        mask = np.ones_like(valid_mask, dtype=np.uint8)
        print("Ignoring all masks; clamping all pixels into projector bounds.")
    else:
        if conf is not None:
            coverage = float(np.count_nonzero(mask)) / float(mask.size)
            if coverage < 0.01:
                max_conf = float(np.max(conf))
                min_conf = (
                    args.min_conf if args.min_conf is not None else max(1.0, 0.1 * max_conf)
                )
                mask = (conf >= min_conf).astype(np.uint8)
                new_coverage = float(np.count_nonzero(mask)) / float(mask.size)
                print(
                    "Valid mask coverage low. Falling back to conf mask "
                    f"(min_conf={min_conf:.2f}, coverage={new_coverage:.3f})."
                )
    projector = ProjectorWindow(
        width=projector_width, height=projector_height, fullscreen=args.fullscreen
    )

    print_instructions(patterns)

    while True:
        cam_pattern = generate_camera_pattern(patterns[pattern_index], cam_height, cam_width)
        projector_frame = camera_to_projector(
            cam_pattern,
            u_map,
            v_map,
            mask,
            projector_width,
            projector_height,
            force_all=args.ignore_mask,
            fill_nearest=True,
        )
        key = projector.show(projector_frame, delay_ms=30)
        if key == ord("q") or key == 27:
            break
        if key == ord("f"):
            projector.toggle_fullscreen()
        if key == ord("n"):
            pattern_index = (pattern_index + 1) % len(patterns)
        if key == ord("p"):
            pattern_index = (pattern_index - 1) % len(patterns)
        if key in (ord("1"), ord("2"), ord("3"), ord("4")):
            pattern_index = int(chr(key)) - 1

    projector.close()


if __name__ == "__main__":
    main()
