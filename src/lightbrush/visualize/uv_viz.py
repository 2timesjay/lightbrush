from pathlib import Path
from typing import Optional

import cv2
import numpy as np


def _normalize(value: np.ndarray, eps: float = 1e-6) -> np.ndarray:
    min_val = np.nanmin(value)
    max_val = np.nanmax(value)
    if max_val - min_val < eps:
        return np.zeros_like(value, dtype=np.float32)
    return (value - min_val) / (max_val - min_val)


def save_uv_visualizations(
    output_dir: Path,
    u_map: np.ndarray,
    v_map: np.ndarray,
    conf: np.ndarray,
    valid_mask: np.ndarray,
    projector_width: int,
    projector_height: int,
    reference_frame: Optional[np.ndarray] = None,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)

    conf_norm = _normalize(conf.astype(np.float32))
    u_norm = np.clip(u_map / max(projector_width - 1, 1), 0, 1)
    v_norm = np.clip(v_map / max(projector_height - 1, 1), 0, 1)

    hsv = np.zeros((*u_map.shape, 3), dtype=np.uint8)
    hsv[..., 0] = (u_norm * 179).astype(np.uint8)
    hsv[..., 1] = (conf_norm * 255).astype(np.uint8)
    hsv[..., 2] = (v_norm * 255).astype(np.uint8)
    bgr = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    bgr[valid_mask == 0] = 0

    cv2.imwrite(str(output_dir / "uv_hsv.png"), bgr)

    conf_img = (conf_norm * 255).astype(np.uint8)
    conf_img[valid_mask == 0] = 0
    cv2.imwrite(str(output_dir / "conf.png"), conf_img)

    mask_img = (valid_mask * 255).astype(np.uint8)
    cv2.imwrite(str(output_dir / "valid_mask.png"), mask_img)

    if reference_frame is not None:
        if reference_frame.ndim == 2:
            ref_bgr = cv2.cvtColor(reference_frame, cv2.COLOR_GRAY2BGR)
        else:
            ref_bgr = reference_frame
        if ref_bgr.dtype != np.uint8:
            ref_bgr = np.clip(ref_bgr, 0, 255).astype(np.uint8)
        overlay = cv2.addWeighted(ref_bgr, 0.6, bgr, 0.4, 0)
        cv2.imwrite(str(output_dir / "uv_overlay.png"), overlay)


def save_dynamic_range(output_dir: Path, dynamic_range: np.ndarray) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    dr = dynamic_range.astype(np.float32)
    dr_norm = _normalize(dr)
    dr_img = (dr_norm * 255).astype(np.uint8)
    cv2.imwrite(str(output_dir / "dynamic_range.png"), dr_img)
