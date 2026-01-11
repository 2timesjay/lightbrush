#!/usr/bin/env python3
import argparse
import time
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import numpy as np

from lightbrush.calibration.store import save_calibration
from lightbrush.capture.camera import Camera
from lightbrush.capture.projector import ProjectorWindow
from lightbrush.decoder.graycode_decode import compute_graycode_stats, decode_graycode
from lightbrush.patterns.sequence import build_graycode_sequence, save_sequence_metadata
from lightbrush.visualize.uv_viz import save_dynamic_range, save_uv_visualizations


def capture_sequence(
    camera: Camera,
    projector: ProjectorWindow,
    sequence,
    settle_ms: int,
    frames_per_pattern: int,
    save_frames: bool,
    frame_dir: Path,
) -> Tuple[
    List[np.ndarray],
    Optional[np.ndarray],
    Optional[np.ndarray],
    Optional[np.ndarray],
    Optional[np.ndarray],
]:
    captured = []
    white_means: List[np.ndarray] = []
    black_means: List[np.ndarray] = []
    white_vars: List[np.ndarray] = []

    for idx, (spec, pattern) in enumerate(sequence):
        projector.show(pattern, delay_ms=1)
        time.sleep(settle_ms / 1000.0)
        stack = []
        for _ in range(frames_per_pattern):
            frame = camera.read_gray()
            stack.append(frame.astype(np.float32))
            time.sleep(0.005)
        stack_arr = np.stack(stack, axis=0)
        mean_frame = np.mean(stack_arr, axis=0)
        if spec.kind == "white":
            white_means.append(mean_frame)
            if frames_per_pattern > 1:
                white_vars.append(np.var(stack_arr, axis=0))
        if spec.kind == "black":
            black_means.append(mean_frame)
        captured.append(mean_frame)

        if save_frames:
            if spec.kind == "gray":
                label = f"{spec.axis}_b{spec.bit}_{'inv' if spec.inverted else 'pos'}"
            else:
                label = spec.kind
            frame_path = frame_dir / f"cap_{idx:03d}_{label}.png"
            cv2.imwrite(str(frame_path), mean_frame.astype(np.uint8))

        print(
            f"[{idx + 1}/{len(sequence)}] captured {spec.kind} "
            f"{spec.axis or ''} bit={spec.bit} inverted={spec.inverted}"
        )

    baseline = np.mean(np.stack(white_means, axis=0), axis=0) if white_means else None
    baseline_var = (
        np.mean(np.stack(white_vars, axis=0), axis=0) if white_vars else None
    )
    black_mean = np.mean(np.stack(black_means, axis=0), axis=0) if black_means else None
    white_mean = baseline
    return captured, baseline, baseline_var, black_mean, white_mean


def wait_for_start(projector: ProjectorWindow, width: int, height: int) -> bool:
    idle = np.full((height, width), 127, dtype=np.uint8)
    projector.show(idle, delay_ms=1)
    print("Projector window ready. Move it to the projector display.")
    print("Press F to toggle fullscreen, SPACE to start capture, or Q to quit.")
    while True:
        key = cv2.waitKey(30) & 0xFF
        if key == ord("f"):
            projector.toggle_fullscreen()
        if key == ord(" "):
            return True
        if key in (ord("q"), 27):
            return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Lightbrush Phase 2 setup (Gray code capture)")
    parser.add_argument("--projector-width", type=int, required=True)
    parser.add_argument("--projector-height", type=int, required=True)
    parser.add_argument("--camera-index", type=int, default=0)
    parser.add_argument("--camera-width", type=int, default=1920)
    parser.add_argument("--camera-height", type=int, default=1080)
    parser.add_argument("--settle-ms", type=int, default=200)
    parser.add_argument("--frames-per-pattern", type=int, default=2)
    parser.add_argument("--coarse-step", type=int, default=8)
    parser.add_argument("--conf-threshold", type=float, default=0.08)
    parser.add_argument("--contrast-threshold", type=float, default=10.0)
    parser.add_argument("--output", type=str, default=None)
    parser.add_argument("--save-frames", action="store_true")
    parser.add_argument("--fullscreen", action="store_true")
    args = parser.parse_args()

    output_dir = (
        Path(args.output)
        if args.output
        else Path("data")
        / "calibration"
        / datetime.now().strftime("%Y%m%d_%H%M%S")
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    camera = Camera(index=args.camera_index, width=args.camera_width, height=args.camera_height)
    camera.warmup()

    projector = ProjectorWindow(
        width=args.projector_width,
        height=args.projector_height,
        fullscreen=args.fullscreen,
    )

    if not wait_for_start(projector, args.projector_width, args.projector_height):
        projector.close()
        camera.release()
        return

    sequence = build_graycode_sequence(
        args.projector_width,
        args.projector_height,
        coarse_step=args.coarse_step,
        prelude_cycles=2,
    )
    save_sequence_metadata(
        output_dir / "sequence.json",
        args.projector_width,
        args.projector_height,
        sequence,
        coarse_step=args.coarse_step,
        prelude_cycles=2,
    )

    if args.save_frames:
        frame_dir = output_dir / "frames"
        frame_dir.mkdir(parents=True, exist_ok=True)
    else:
        frame_dir = output_dir

    captured, baseline, baseline_var, black_mean, white_mean = capture_sequence(
        camera=camera,
        projector=projector,
        sequence=sequence,
        settle_ms=args.settle_ms,
        frames_per_pattern=args.frames_per_pattern,
        save_frames=args.save_frames,
        frame_dir=frame_dir,
    )

    camera.release()
    projector.close()

    specs = [spec for spec, _ in sequence]
    frames_np = np.stack(captured, axis=0).astype(np.float32)
    np.savez_compressed(output_dir / "frames.npz", frames=frames_np)
    decode = decode_graycode(
        frames=captured,
        specs=specs,
        projector_width=args.projector_width,
        projector_height=args.projector_height,
        coarse_step=args.coarse_step,
        conf_threshold=args.conf_threshold,
        contrast_threshold=args.contrast_threshold,
    )

    valid_mask = decode["valid_mask"].astype(np.uint8)
    total_pixels = valid_mask.size
    valid_pixels = int(np.count_nonzero(valid_mask))
    coverage = valid_pixels / total_pixels if total_pixels else 0.0
    u_map = decode["u_map"].astype(np.int64)
    v_map = decode["v_map"].astype(np.int64)
    yy, xx = np.nonzero(valid_mask)
    mapped_coords = np.stack([u_map[yy, xx], v_map[yy, xx]], axis=1) if yy.size else np.empty((0, 2))
    if mapped_coords.size == 0:
        unique_mapped = 0
    else:
        unique_mapped = int(np.unique(mapped_coords, axis=0).shape[0])
    unique_ratio = unique_mapped / (valid_pixels or 1)

    conf = decode["conf"]
    conf_stats = {
        "conf_min": float(np.min(conf)),
        "conf_mean": float(np.mean(conf)),
        "conf_p10": float(np.percentile(conf, 10)),
        "conf_p50": float(np.percentile(conf, 50)),
        "conf_p90": float(np.percentile(conf, 90)),
    }

    if black_mean is not None and white_mean is not None:
        dynamic_range = white_mean - black_mean
        dynamic_stats = {
            "dynamic_range_mean": float(np.mean(dynamic_range)),
            "dynamic_range_p10": float(np.percentile(dynamic_range, 10)),
            "dynamic_range_p50": float(np.percentile(dynamic_range, 50)),
            "dynamic_range_p90": float(np.percentile(dynamic_range, 90)),
            "dynamic_range_low_frac": float(
                np.mean(dynamic_range < args.contrast_threshold)
            ),
        }
    else:
        dynamic_range = None
        dynamic_stats = {
            "dynamic_range_mean": None,
            "dynamic_range_p10": None,
            "dynamic_range_p50": None,
            "dynamic_range_p90": None,
            "dynamic_range_low_frac": None,
        }

    bit_stats = compute_graycode_stats(captured, specs, weak_threshold=args.conf_threshold)
    x_stats = bit_stats.get("x", {})
    y_stats = bit_stats.get("y", {})
    contrast_stats = bit_stats.get("contrast", {})

    cam_height, cam_width = captured[0].shape[:2]
    coarse_step = max(args.coarse_step, 1)
    coarse_width = int(np.ceil(args.projector_width / coarse_step))
    coarse_height = int(np.ceil(args.projector_height / coarse_step))
    meta = {
        "projector_width": args.projector_width,
        "projector_height": args.projector_height,
        "coarse_step": coarse_step,
        "coarse_width": coarse_width,
        "coarse_height": coarse_height,
        "camera_index": args.camera_index,
        "camera_width": cam_width,
        "camera_height": cam_height,
        "conf_threshold": args.conf_threshold,
        "contrast_threshold": args.contrast_threshold,
        "frames_per_pattern": args.frames_per_pattern,
        "settle_ms": args.settle_ms,
        "sequence_length": len(sequence),
        "timestamp": datetime.now().isoformat(),
        "valid_pixels": valid_pixels,
        "valid_coverage": coverage,
        "unique_projector_pixels": unique_mapped,
        "unique_ratio": unique_ratio,
        "x_bit_weak_frac_mean": float(x_stats.get("weak_frac_mean", 0.0))
        if x_stats
        else None,
        "y_bit_weak_frac_mean": float(y_stats.get("weak_frac_mean", 0.0))
        if y_stats
        else None,
        "contrast_p10": float(contrast_stats.get("p10", 0.0))
        if contrast_stats
        else None,
        "contrast_mean": float(contrast_stats.get("mean", 0.0))
        if contrast_stats
        else None,
        **conf_stats,
        "conf_normalized": bool(decode.get("conf_normalized", False)),
        **dynamic_stats,
        "bit_stats": bit_stats,
    }

    save_calibration(
        output_dir=output_dir,
        u_map=decode["u_map"],
        v_map=decode["v_map"],
        conf=decode["conf"],
        valid_mask=decode["valid_mask"],
        baseline=baseline,
        baseline_var=baseline_var,
        meta=meta,
    )

    viz_dir = output_dir / "viz"
    reference = decode.get("white")
    save_uv_visualizations(
        output_dir=viz_dir,
        u_map=decode["u_map"],
        v_map=decode["v_map"],
        conf=decode["conf"],
        valid_mask=decode["valid_mask"],
        projector_width=args.projector_width,
        projector_height=args.projector_height,
        reference_frame=reference,
    )
    if dynamic_range is not None:
        save_dynamic_range(viz_dir, dynamic_range)

    print(
        "Mapping stats: "
        f"valid={valid_pixels}/{total_pixels} "
        f"coverage={coverage:.3f} "
        f"unique_proj={unique_mapped} "
        f"unique_ratio={unique_ratio:.3f}"
    )
    print(
        "Confidence stats: "
        f"min={conf_stats['conf_min']:.2f} "
        f"p10={conf_stats['conf_p10']:.2f} "
        f"p50={conf_stats['conf_p50']:.2f} "
        f"p90={conf_stats['conf_p90']:.2f}"
    )
    if dynamic_range is not None:
        print(
            "Dynamic range: "
            f"mean={dynamic_stats['dynamic_range_mean']:.2f} "
            f"p10={dynamic_stats['dynamic_range_p10']:.2f} "
            f"p50={dynamic_stats['dynamic_range_p50']:.2f} "
            f"p90={dynamic_stats['dynamic_range_p90']:.2f} "
            f"low_frac={dynamic_stats['dynamic_range_low_frac']:.3f}"
        )
    if contrast_stats:
        print(
            "Contrast stats: "
            f"mean={contrast_stats.get('mean', 0):.2f} "
            f"p10={contrast_stats.get('p10', 0):.2f}"
        )
    if x_stats or y_stats:
        print(
            "Weak bit frac mean: "
            f"x={x_stats.get('weak_frac_mean', 0):.3f} "
            f"y={y_stats.get('weak_frac_mean', 0):.3f}"
        )
    print(f"Calibration saved to: {output_dir}")
    print(f"Visualizations saved to: {viz_dir}")


if __name__ == "__main__":
    main()
