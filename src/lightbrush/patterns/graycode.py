from __future__ import annotations

from typing import List

import numpy as np


def required_bits(size: int) -> int:
    if size <= 0:
        raise ValueError("size must be positive")
    if size <= 1:
        return 1
    return (size - 1).bit_length()


def gray_code(values: np.ndarray) -> np.ndarray:
    return values ^ (values >> 1)


def generate_graycode_patterns(
    width: int, height: int, axis: str = "x"
) -> List[np.ndarray]:
    if width <= 0 or height <= 0:
        raise ValueError("width and height must be positive")
    if axis not in ("x", "y"):
        raise ValueError("axis must be 'x' or 'y'")

    size = width if axis == "x" else height
    bits = required_bits(size)

    coords = np.arange(size, dtype=np.uint32)
    gray = gray_code(coords)

    patterns: List[np.ndarray] = []
    for bit_index in range(bits):
        shift = bits - 1 - bit_index
        bit_plane = ((gray >> shift) & 1).astype(np.uint8) * 255
        if axis == "x":
            pattern = np.tile(bit_plane, (height, 1))
        else:
            pattern = np.tile(bit_plane[:, None], (1, width))
        patterns.append(pattern.astype(np.uint8))

    return patterns
