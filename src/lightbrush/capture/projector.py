from typing import Optional

import cv2
import numpy as np


class ProjectorWindow:
    def __init__(
        self,
        width: Optional[int] = None,
        height: Optional[int] = None,
        window_name: str = "Lightbrush Projector",
        fullscreen: bool = True,
    ):
        self.window_name = window_name
        self.fullscreen = fullscreen
        cv2.namedWindow(self.window_name, cv2.WINDOW_NORMAL)
        if width and height:
            cv2.resizeWindow(self.window_name, width, height)
        self.set_fullscreen(fullscreen)

    def set_fullscreen(self, enabled: bool) -> None:
        self.fullscreen = enabled
        mode = cv2.WINDOW_FULLSCREEN if enabled else cv2.WINDOW_NORMAL
        cv2.setWindowProperty(self.window_name, cv2.WND_PROP_FULLSCREEN, mode)

    def toggle_fullscreen(self) -> None:
        self.set_fullscreen(not self.fullscreen)

    def show(self, image: np.ndarray, delay_ms: int = 1) -> int:
        cv2.imshow(self.window_name, image)
        return cv2.waitKey(delay_ms) & 0xFF

    def close(self) -> None:
        cv2.destroyWindow(self.window_name)
