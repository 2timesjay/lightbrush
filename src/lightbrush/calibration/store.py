import json
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np


def save_calibration(
    output_dir: Path,
    u_map: np.ndarray,
    v_map: np.ndarray,
    conf: np.ndarray,
    valid_mask: np.ndarray,
    baseline: Optional[np.ndarray],
    baseline_var: Optional[np.ndarray],
    meta: Dict[str, Any],
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    archive_path = output_dir / "calibration_maps.npz"
    np.savez_compressed(
        archive_path,
        u_map=u_map,
        v_map=v_map,
        conf=conf,
        valid_mask=valid_mask,
        baseline=baseline if baseline is not None else np.zeros_like(conf),
        baseline_var=baseline_var if baseline_var is not None else np.zeros_like(conf),
    )

    meta_path = output_dir / "calibration_meta.json"
    meta_path.write_text(json.dumps(meta, indent=2))
    return archive_path


def load_calibration(output_dir: Path) -> Dict[str, Any]:
    archive_path = output_dir / "calibration_maps.npz"
    meta_path = output_dir / "calibration_meta.json"
    data = dict(np.load(archive_path))
    if meta_path.exists():
        data["meta"] = json.loads(meta_path.read_text())
    return data
