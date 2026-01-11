from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np

from .graycode import generate_graycode_patterns, required_bits


@dataclass(frozen=True)
class PatternSpec:
    kind: str
    axis: Optional[str] = None
    bit: Optional[int] = None
    inverted: bool = False


def _expand_pattern(pattern: np.ndarray, width: int, height: int, step: int) -> np.ndarray:
    if step <= 1:
        return pattern.astype(np.uint8)
    expanded = np.repeat(pattern, step, axis=1)
    expanded = np.repeat(expanded, step, axis=0)
    return expanded[:height, :width].astype(np.uint8)


def build_graycode_sequence(
    width: int,
    height: int,
    include_black: bool = True,
    include_white: bool = True,
    coarse_step: int = 1,
    prelude_cycles: int = 2,
) -> List[Tuple[PatternSpec, np.ndarray]]:
    if width <= 0 or height <= 0:
        raise ValueError("width and height must be positive")

    coarse_step = max(int(coarse_step), 1)
    coarse_width = int(math.ceil(width / coarse_step))
    coarse_height = int(math.ceil(height / coarse_step))

    sequence: List[Tuple[PatternSpec, np.ndarray]] = []

    prelude_cycles = max(int(prelude_cycles), 0)
    if include_black or include_white:
        for _ in range(prelude_cycles):
            if include_black:
                sequence.append(
                    (PatternSpec(kind="black"), np.zeros((height, width), dtype=np.uint8))
                )
            if include_white:
                sequence.append(
                    (PatternSpec(kind="white"), np.full((height, width), 255, dtype=np.uint8))
                )

    x_patterns = generate_graycode_patterns(coarse_width, coarse_height, axis="x")
    y_patterns = generate_graycode_patterns(coarse_width, coarse_height, axis="y")

    for idx, pattern in enumerate(x_patterns):
        expanded = _expand_pattern(pattern, width, height, coarse_step)
        sequence.append((PatternSpec(kind="gray", axis="x", bit=idx), expanded))
        sequence.append(
            (PatternSpec(kind="gray", axis="x", bit=idx, inverted=True), 255 - expanded)
        )

    for idx, pattern in enumerate(y_patterns):
        expanded = _expand_pattern(pattern, width, height, coarse_step)
        sequence.append((PatternSpec(kind="gray", axis="y", bit=idx), expanded))
        sequence.append(
            (PatternSpec(kind="gray", axis="y", bit=idx, inverted=True), 255 - expanded)
        )

    return sequence


def save_sequence_metadata(
    path: Path,
    width: int,
    height: int,
    sequence: List[Tuple[PatternSpec, np.ndarray]],
    coarse_step: int = 1,
    prelude_cycles: int = 2,
) -> None:
    coarse_step = max(int(coarse_step), 1)
    coarse_width = int(math.ceil(width / coarse_step))
    coarse_height = int(math.ceil(height / coarse_step))
    payload = {
        "width": width,
        "height": height,
        "coarse_step": coarse_step,
        "coarse_width": coarse_width,
        "coarse_height": coarse_height,
        "bits_x": required_bits(coarse_width),
        "bits_y": required_bits(coarse_height),
        "prelude_cycles": prelude_cycles,
        "patterns": [asdict(spec) for spec, _ in sequence],
    }
    path.write_text(json.dumps(payload, indent=2))
