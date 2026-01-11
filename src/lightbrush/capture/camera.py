from typing import Optional, Tuple

import cv2
import numpy as np


class Camera:
    def __init__(self, index: int = 0, width: Optional[int] = None, height: Optional[int] = None):
        self.cap = cv2.VideoCapture(index, cv2.CAP_V4L2)
        if width:
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        if height:
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)

    def warmup(self, frames: int = 30) -> None:
        for _ in range(frames):
            self.cap.read()

    def read(self) -> Tuple[np.ndarray, np.ndarray]:
        ok, frame = self.cap.read()
        if not ok or frame is None:
            raise RuntimeError("Failed to read from camera")
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        return frame, gray

    def read_gray(self) -> np.ndarray:
        _, gray = self.read()
        return gray

    def release(self) -> None:
        if self.cap:
            self.cap.release()
