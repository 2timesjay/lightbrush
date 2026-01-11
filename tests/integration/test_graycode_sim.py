import unittest

import numpy as np

from lightbrush.decoder.graycode_decode import decode_graycode
from lightbrush.patterns.sequence import build_graycode_sequence


class TestGraycodeSim(unittest.TestCase):
    def test_small_angle_offset(self) -> None:
        rng = np.random.default_rng(0)
        proj_w, proj_h = 96, 64
        cam_w, cam_h = 80, 60
        coarse_step = 4

        sequence = build_graycode_sequence(proj_w, proj_h, coarse_step=coarse_step)
        specs = [spec for spec, _ in sequence]

        yy, xx = np.indices((cam_h, cam_w))
        cam_cx = (cam_w - 1) / 2.0
        cam_cy = (cam_h - 1) / 2.0
        proj_cx = (proj_w - 1) / 2.0
        proj_cy = (proj_h - 1) / 2.0

        x_norm = (xx - cam_cx) / (cam_w / 2.0)
        y_norm = (yy - cam_cy) / (cam_h / 2.0)
        angle = np.deg2rad(3.0)
        cos_a = np.cos(angle)
        sin_a = np.sin(angle)
        x_rot = cos_a * x_norm - sin_a * y_norm + 0.03
        y_rot = sin_a * x_norm + cos_a * y_norm - 0.02

        u_gt = x_rot * (proj_w / 2.0) + proj_cx
        v_gt = y_rot * (proj_h / 2.0) + proj_cy

        u_idx = np.clip(np.round(u_gt).astype(int), 0, proj_w - 1)
        v_idx = np.clip(np.round(v_gt).astype(int), 0, proj_h - 1)

        frames = []
        ambient = 12.0
        gain = 0.8
        for _, pattern in sequence:
            sampled = pattern[v_idx, u_idx].astype(np.float32)
            noise = rng.normal(0, 1.0, sampled.shape)
            frame = np.clip(ambient + gain * sampled + noise, 0, 255).astype(np.uint8)
            frames.append(frame)

        decode = decode_graycode(
            frames,
            specs,
            projector_width=proj_w,
            projector_height=proj_h,
            coarse_step=coarse_step,
            conf_threshold=0.05,
            contrast_threshold=2.0,
        )

        valid = decode["valid_mask"].astype(bool)
        coverage = float(np.mean(valid))
        self.assertGreater(coverage, 0.5)

        step = coarse_step
        u_expected = (np.clip(u_gt, 0, proj_w - 1).astype(int) // step) * step + step // 2
        v_expected = (np.clip(v_gt, 0, proj_h - 1).astype(int) // step) * step + step // 2

        u_err = np.abs(decode["u_map"].astype(int) - u_expected)
        v_err = np.abs(decode["v_map"].astype(int) - v_expected)
        combined = (u_err + v_err)[valid]
        median_err = float(np.median(combined))
        self.assertLess(median_err, step)


if __name__ == "__main__":
    unittest.main()
