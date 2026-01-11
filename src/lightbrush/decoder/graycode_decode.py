from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import numpy as np

from lightbrush.patterns.sequence import PatternSpec


def _collect_gray_pairs(
    frames: List[np.ndarray],
    specs: List[PatternSpec],
) -> Tuple[
    Dict[int, Dict[bool, np.ndarray]],
    Dict[int, Dict[bool, np.ndarray]],
    List[np.ndarray],
    List[np.ndarray],
]:
    if len(frames) != len(specs):
        raise ValueError("frames/specs length mismatch")

    x_bits: Dict[int, Dict[bool, np.ndarray]] = {}
    y_bits: Dict[int, Dict[bool, np.ndarray]] = {}
    black_frames: List[np.ndarray] = []
    white_frames: List[np.ndarray] = []

    for frame, spec in zip(frames, specs):
        if spec.kind == "black":
            black_frames.append(frame)
            continue
        if spec.kind == "white":
            white_frames.append(frame)
            continue
        if spec.kind != "gray":
            continue
        if spec.axis == "x":
            x_bits.setdefault(spec.bit, {})[spec.inverted] = frame
        elif spec.axis == "y":
            y_bits.setdefault(spec.bit, {})[spec.inverted] = frame

    return x_bits, y_bits, black_frames, white_frames


def _decode_axis(
    bits_dict: Dict[int, Dict[bool, np.ndarray]],
    contrast: Optional[np.ndarray] = None,
    eps: float = 1.0,
) -> Tuple[np.ndarray, np.ndarray]:
    if not bits_dict:
        raise ValueError("No gray code frames found for axis")

    bit_keys = sorted(bits_dict.keys())
    sample_frame = next(iter(bits_dict[bit_keys[0]].values()))
    height, width = sample_frame.shape[:2]

    gray_bits = np.zeros((len(bit_keys), height, width), dtype=np.uint8)
    conf_bits = np.zeros((len(bit_keys), height, width), dtype=np.float32)

    if contrast is not None:
        contrast_safe = np.clip(contrast.astype(np.float32), eps, None)
    else:
        contrast_safe = None

    for idx, bit in enumerate(bit_keys):
        pair = bits_dict[bit]
        if False not in pair or True not in pair:
            raise ValueError(f"Missing inverse pair for bit {bit}")
        on = pair[False].astype(np.float32)
        off = pair[True].astype(np.float32)
        diff = on - off
        gray_bits[idx] = (diff > 0).astype(np.uint8)
        if contrast_safe is not None:
            conf_bits[idx] = np.abs(diff) / contrast_safe
        else:
            conf_bits[idx] = np.abs(diff)

    binary_bits = np.zeros_like(gray_bits)
    binary_bits[0] = gray_bits[0]
    for idx in range(1, len(bit_keys)):
        binary_bits[idx] = np.bitwise_xor(binary_bits[idx - 1], gray_bits[idx])

    value = np.zeros((height, width), dtype=np.int32)
    for idx in range(len(bit_keys)):
        value = (value << 1) | binary_bits[idx].astype(np.int32)

    conf = np.min(conf_bits, axis=0)
    return value, conf


def decode_graycode(
    frames: List[np.ndarray],
    specs: List[PatternSpec],
    projector_width: int,
    projector_height: int,
    coarse_step: int = 1,
    conf_threshold: float = 10.0,
    contrast_threshold: float = 10.0,
) -> Dict[str, np.ndarray]:
    x_bits, y_bits, black_frames, white_frames = _collect_gray_pairs(frames, specs)
    contrast = None
    black = None
    white = None
    conf_normalized = False

    if black_frames and white_frames:
        black = np.mean(np.stack(black_frames, axis=0).astype(np.float32), axis=0)
        white = np.mean(np.stack(white_frames, axis=0).astype(np.float32), axis=0)
        contrast = white - black
        conf_normalized = True

    u_map, conf_x = _decode_axis(x_bits, contrast=contrast)
    v_map, conf_y = _decode_axis(y_bits, contrast=contrast)

    step = max(int(coarse_step), 1)
    if step > 1:
        u_map = (u_map * step + step // 2).astype(np.int32)
        v_map = (v_map * step + step // 2).astype(np.int32)

    u_map = np.clip(u_map, 0, projector_width - 1).astype(np.int32)
    v_map = np.clip(v_map, 0, projector_height - 1).astype(np.int32)

    conf = np.minimum(conf_x, conf_y)

    valid = conf >= conf_threshold
    if contrast is not None:
        valid = valid & (contrast >= contrast_threshold)

    return {
        "u_map": u_map.astype(np.int32),
        "v_map": v_map.astype(np.int32),
        "conf": conf.astype(np.float32),
        "valid_mask": valid.astype(np.uint8),
        "black": black,
        "white": white,
        "contrast": contrast,
        "conf_normalized": conf_normalized,
    }


def _axis_bit_stats(
    bits_dict: Dict[int, Dict[bool, np.ndarray]],
    weak_threshold: float,
    contrast: Optional[np.ndarray] = None,
    eps: float = 1.0,
) -> Dict[str, object]:
    stats_list: List[Dict[str, float]] = []
    for bit in sorted(bits_dict.keys()):
        pair = bits_dict[bit]
        if False not in pair or True not in pair:
            continue
        on = pair[False].astype(np.float32)
        off = pair[True].astype(np.float32)
        diff = on - off
        abs_diff = np.abs(diff)
        if contrast is not None:
            contrast_safe = np.clip(contrast.astype(np.float32), eps, None)
            abs_diff = abs_diff / contrast_safe
        stats_list.append(
            {
                "bit": int(bit),
                "mean_abs": float(np.mean(abs_diff)),
                "median_abs": float(np.median(abs_diff)),
                "weak_frac": float(np.mean(abs_diff < weak_threshold)),
            }
        )
    if not stats_list:
        return {}
    weak_fracs = [item["weak_frac"] for item in stats_list]
    mean_abs = [item["mean_abs"] for item in stats_list]
    return {
        "bits": stats_list,
        "weak_frac_mean": float(np.mean(weak_fracs)),
        "mean_abs_mean": float(np.mean(mean_abs)),
    }


def compute_graycode_stats(
    frames: List[np.ndarray],
    specs: List[PatternSpec],
    weak_threshold: float,
) -> Dict[str, object]:
    x_bits, y_bits, black_frames, white_frames = _collect_gray_pairs(frames, specs)
    stats: Dict[str, object] = {}
    contrast = None
    if black_frames and white_frames:
        black = np.mean(np.stack(black_frames, axis=0).astype(np.float32), axis=0)
        white = np.mean(np.stack(white_frames, axis=0).astype(np.float32), axis=0)
        contrast = white - black
        stats["contrast"] = {
            "mean": float(np.mean(contrast)),
            "median": float(np.median(contrast)),
            "p10": float(np.percentile(contrast, 10)),
            "p90": float(np.percentile(contrast, 90)),
        }
    stats["x"] = _axis_bit_stats(x_bits, weak_threshold, contrast=contrast)
    stats["y"] = _axis_bit_stats(y_bits, weak_threshold, contrast=contrast)
    return stats
