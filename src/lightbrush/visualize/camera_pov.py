from typing import Dict, Tuple

import cv2
import numpy as np


def _ring_pattern(height: int, width: int) -> np.ndarray:
    yy, xx = np.indices((height, width))
    cx = (width - 1) / 2.0
    cy = (height - 1) / 2.0
    rr = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    period = max(min(height, width) / 10.0, 24.0)
    rings = ((rr / period).astype(int) % 2).astype(np.uint8)
    return rings * 255


def _checker_pattern(height: int, width: int) -> np.ndarray:
    size = max(min(height, width) // 10, 24)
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


def _spokes_pattern(height: int, width: int) -> np.ndarray:
    yy, xx = np.indices((height, width))
    cx = (width - 1) / 2.0
    cy = (height - 1) / 2.0
    angle = np.arctan2(yy - cy, xx - cx)
    stripes = ((angle / (np.pi / 6)).astype(int) % 2).astype(np.uint8)
    return stripes * 255


def generate_camera_pattern(name: str, height: int, width: int) -> np.ndarray:
    patterns: Dict[str, np.ndarray] = {
        "rings": _ring_pattern(height, width),
        "checker": _checker_pattern(height, width),
        "crosshair": _crosshair_pattern(height, width),
        "spokes": _spokes_pattern(height, width),
    }
    if name not in patterns:
        raise ValueError(f"Unknown pattern '{name}'")
    return patterns[name]


def camera_to_projector(
    pattern: np.ndarray,
    u_map: np.ndarray,
    v_map: np.ndarray,
    valid_mask: np.ndarray,
    projector_width: int,
    projector_height: int,
    force_all: bool = False,
    fill_nearest: bool = True,
) -> np.ndarray:
    if pattern.shape != u_map.shape:
        raise ValueError("Pattern and maps must have the same shape")

    proj = np.zeros((projector_height, projector_width), dtype=np.float32)
    counts = np.zeros((projector_height, projector_width), dtype=np.float32)

    if force_all:
        u = u_map.astype(np.int64).ravel()
        v = v_map.astype(np.int64).ravel()
        vals = pattern.astype(np.float32).ravel()
        u = np.clip(u, 0, projector_width - 1)
        v = np.clip(v, 0, projector_height - 1)
    else:
        yy, xx = np.nonzero(valid_mask)
        if yy.size == 0:
            return proj.astype(np.uint8)

        u = u_map[yy, xx]
        v = v_map[yy, xx]
        in_bounds = (u >= 0) & (u < projector_width) & (v >= 0) & (v < projector_height)
        if not np.any(in_bounds):
            return proj.astype(np.uint8)

        u = u[in_bounds]
        v = v[in_bounds]
        vals = pattern[yy[in_bounds], xx[in_bounds]].astype(np.float32)

    np.add.at(proj, (v, u), vals)
    np.add.at(counts, (v, u), 1.0)

    counts = np.maximum(counts, 0.0)
    avg = proj / np.maximum(counts, 1.0)
    if fill_nearest and np.count_nonzero(counts) > 0:
        avg = _fill_nearest(avg, counts)
    return avg.astype(np.uint8)


def _fill_nearest(values: np.ndarray, counts: np.ndarray) -> np.ndarray:
    if np.count_nonzero(counts) == 0:
        return values
    src = np.where(counts > 0, 0, 255).astype(np.uint8)
    _, labels = cv2.distanceTransformWithLabels(
        src, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL
    )
    max_label = int(labels.max())
    if max_label == 0:
        return values
    ys, xs = np.nonzero(src == 0)
    label_ids = labels[ys, xs]
    coords_y = np.full(max_label + 1, -1, dtype=np.int32)
    coords_x = np.full(max_label + 1, -1, dtype=np.int32)
    coords_y[label_ids] = ys
    coords_x[label_ids] = xs
    filled = values.copy()
    idx_y = coords_y[labels]
    idx_x = coords_x[labels]
    missing = counts == 0
    valid_idx = missing & (idx_y >= 0) & (idx_x >= 0)
    filled[valid_idx] = values[idx_y[valid_idx], idx_x[valid_idx]]
    return filled


def preview_patterns() -> Tuple[str, ...]:
    return "rings", "checker", "crosshair", "spokes"
