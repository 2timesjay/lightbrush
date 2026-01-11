#!/usr/bin/env python3
import json
import os
import sys
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Deque, Dict, Optional
from urllib.parse import parse_qs, urlparse

import subprocess

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = ROOT / "web"
DATA_ROOT = ROOT / "data"
CALIB_ROOT = DATA_ROOT / "calibration"
JOB_ROOT = DATA_ROOT / "jobs"


@dataclass
class Job:
    job_id: str
    output_dir: Path
    status: str = "running"
    started_at: float = field(default_factory=time.time)
    finished_at: Optional[float] = None
    return_code: Optional[int] = None
    log_lines: Deque[str] = field(default_factory=lambda: deque(maxlen=300))
    log_path: Optional[Path] = None
    lock: threading.Lock = field(default_factory=threading.Lock)


JOBS: Dict[str, Job] = {}
JOBS_LOCK = threading.Lock()


def _safe_resolve(base: Path, relative: str) -> Optional[Path]:
    target = (base / relative.lstrip("/")).resolve()
    try:
        target.relative_to(base.resolve())
    except ValueError:
        return None
    return target


def _job_runner(job: Job, cmd: list[str]) -> None:
    job.output_dir.mkdir(parents=True, exist_ok=True)
    log_path = job.output_dir / "run.log"
    job.log_path = log_path
    process = subprocess.Popen(
        cmd,
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    with log_path.open("w") as log_file:
        if process.stdout is not None:
            for line in process.stdout:
                line = line.rstrip("\n")
                with job.lock:
                    job.log_lines.append(line)
                log_file.write(line + "\n")
                log_file.flush()

    return_code = process.wait()
    with job.lock:
        job.return_code = return_code
        job.finished_at = time.time()
        job.status = "completed" if return_code == 0 else "failed"


def _latest_runs(limit: int = 20) -> list[dict]:
    runs = []
    if not CALIB_ROOT.exists():
        return runs
    for path in sorted(CALIB_ROOT.iterdir(), reverse=True):
        if not path.is_dir():
            continue
        meta_path = path / "calibration_meta.json"
        meta = {}
        if meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text())
            except json.JSONDecodeError:
                meta = {}
        viz_dir = path / "viz"
        viz = {}
        if viz_dir.exists():
            for name in [
                "uv_hsv.png",
                "uv_overlay.png",
                "conf.png",
                "valid_mask.png",
                "dynamic_range.png",
            ]:
                candidate = viz_dir / name
                if candidate.exists():
                    rel = f"/data/calibration/{path.name}/viz/{name}"
                    viz[name.replace(".png", "")] = rel
        runs.append(
            {
                "id": path.name,
                "path": f"data/calibration/{path.name}",
                "meta": meta,
                "viz": viz,
            }
        )
        if len(runs) >= limit:
            break
    return runs


def _resolve_run_dir(run_id: Optional[str]) -> Optional[Path]:
    if run_id:
        candidate = CALIB_ROOT / run_id
        if candidate.exists():
            return candidate
    latest = _latest_runs(limit=1)
    if latest:
        return CALIB_ROOT / latest[0]["id"]
    return None


def _load_sequence(run_dir: Path) -> list[dict]:
    seq_path = run_dir / "sequence.json"
    if not seq_path.exists():
        raise FileNotFoundError("sequence.json not found for this run")
    payload = json.loads(seq_path.read_text())
    return payload.get("patterns", [])


def _load_frames(run_dir: Path) -> np.ndarray:
    frames_path = run_dir / "frames.npz"
    if not frames_path.exists():
        raise FileNotFoundError(
            "frames.npz not found. Re-run capture with the latest version."
        )
    data = np.load(frames_path)
    frames = data.get("frames")
    if frames is None:
        raise ValueError("frames.npz missing frames array")
    return frames


def _gray_bits_for_pixel(run_dir: Path, x: int, y: int) -> dict:
    from lightbrush.calibration.store import load_calibration

    x = int(x)
    y = int(y)
    patterns = _load_sequence(run_dir)
    frames = _load_frames(run_dir)
    if frames.ndim != 3:
        raise ValueError("frames array must be (N, H, W)")
    _, height, width = frames.shape
    if x < 0 or x >= width or y < 0 or y >= height:
        raise ValueError("Pixel out of bounds for captured frames")

    pairs_x: Dict[int, Dict[bool, float]] = {}
    pairs_y: Dict[int, Dict[bool, float]] = {}
    black = None
    white = None

    for idx, spec in enumerate(patterns):
        value = float(frames[idx, y, x])
        kind = spec.get("kind")
        if kind == "black":
            black = value
            continue
        if kind == "white":
            white = value
            continue
        if kind != "gray":
            continue
        axis = spec.get("axis")
        bit = int(spec.get("bit", 0))
        inverted = bool(spec.get("inverted", False))
        if axis == "x":
            pairs_x.setdefault(bit, {})[inverted] = value
        elif axis == "y":
            pairs_y.setdefault(bit, {})[inverted] = value

    def build_bits(pairs: Dict[int, Dict[bool, float]]) -> tuple[str, list[dict], Optional[int]]:
        bits_out = []
        gray_bits = []
        if not pairs:
            return "", [], None
        for bit in sorted(pairs.keys()):
            pair = pairs[bit]
            on = pair.get(False)
            off = pair.get(True)
            if on is None or off is None:
                continue
            diff = on - off
            gray = 1 if diff > 0 else 0
            bits_out.append(
                {
                    "bit": bit,
                    "on": on,
                    "off": off,
                    "diff": diff,
                    "gray": gray,
                }
            )
            gray_bits.append(gray)

        if not gray_bits:
            return "", bits_out, None

        binary = []
        binary.append(gray_bits[0])
        for idx in range(1, len(gray_bits)):
            binary.append(binary[idx - 1] ^ gray_bits[idx])
        value = 0
        for b in binary:
            value = (value << 1) | b
        gray_str = "".join(str(b) for b in gray_bits)
        return gray_str, bits_out, value

    gray_x, bits_x, x_val = build_bits(pairs_x)
    gray_y, bits_y, y_val = build_bits(pairs_y)

    calib = load_calibration(run_dir)
    u_map = calib["u_map"]
    v_map = calib["v_map"]
    conf = calib["conf"]
    valid_mask = calib["valid_mask"]

    contrast = None
    if black is not None and white is not None:
        contrast = float(white - black)

    return {
        "x": x,
        "y": y,
        "u_map": int(u_map[y, x]),
        "v_map": int(v_map[y, x]),
        "conf": float(conf[y, x]),
        "valid": int(valid_mask[y, x]),
        "black": black,
        "white": white,
        "contrast": contrast,
        "gray_x": gray_x,
        "gray_y": gray_y,
        "x_val": x_val,
        "y_val": y_val,
        "x_bits": bits_x,
        "y_bits": bits_y,
    }


class WebUIHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_ROOT), **kwargs)

    def _json_response(self, payload: dict, status: int = 200) -> None:
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        body = self.rfile.read(length)
        return json.loads(body.decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self.path = "/index.html"
            return super().do_GET()

        if parsed.path.startswith("/api/runs"):
            runs = _latest_runs()
            return self._json_response({"runs": runs})

        if parsed.path.startswith("/api/jobs/"):
            job_id = parsed.path.split("/")[-1]
            with JOBS_LOCK:
                job = JOBS.get(job_id)
            if not job:
                return self._json_response({"error": "job not found"}, status=404)
            query = parse_qs(parsed.query)
            tail = int(query.get("tail", ["200"])[0])
            with job.lock:
                logs = list(job.log_lines)[-tail:]
                payload = {
                    "job_id": job.job_id,
                    "status": job.status,
                    "return_code": job.return_code,
                    "output_dir": str(job.output_dir),
                    "log": logs,
                }
            return self._json_response(payload)

        if parsed.path.startswith("/data/"):
            rel = parsed.path[len("/data/") :]
            target = _safe_resolve(DATA_ROOT, rel)
            if target is None or not target.exists():
                self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
                return
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", self.guess_type(str(target)))
            fs = target.stat()
            self.send_header("Content-Length", str(fs.st_size))
            self.end_headers()
            with target.open("rb") as handle:
                self.wfile.write(handle.read())
            return

        return super().do_GET()

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/phase2/run":
            payload = self._read_json()
            with JOBS_LOCK:
                for job in JOBS.values():
                    if job.status == "running":
                        return self._json_response(
                            {"error": "job already running", "job_id": job.job_id}, status=409
                        )

            projector_width = int(payload.get("projector_width", 1360))
            projector_height = int(payload.get("projector_height", 765))
            camera_index = int(payload.get("camera_index", 0))
            camera_width = payload.get("camera_width", 1920)
            camera_height = payload.get("camera_height", 1080)
            if camera_width in (None, ""):
                camera_width = 1920
            if camera_height in (None, ""):
                camera_height = 1080
            settle_ms = int(payload.get("settle_ms", 200))
            frames_per_pattern = int(payload.get("frames_per_pattern", 2))
            coarse_step = int(payload.get("coarse_step", 8))
            conf_threshold = float(payload.get("conf_threshold", 0.08))
            contrast_threshold = float(payload.get("contrast_threshold", 10.0))
            save_frames = bool(payload.get("save_frames", False))
            fullscreen = bool(payload.get("fullscreen", False))

            job_id = uuid.uuid4().hex[:8]
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            output_dir = CALIB_ROOT / f"{timestamp}_{job_id}"
            cmd = [
                sys.executable,
                "-u",
                str(ROOT / "scripts" / "phase2_setup.py"),
                "--projector-width",
                str(projector_width),
                "--projector-height",
                str(projector_height),
                "--camera-index",
                str(camera_index),
                "--settle-ms",
                str(settle_ms),
                "--frames-per-pattern",
                str(frames_per_pattern),
                "--coarse-step",
                str(coarse_step),
                "--conf-threshold",
                str(conf_threshold),
                "--contrast-threshold",
                str(contrast_threshold),
                "--output",
                str(output_dir),
            ]
            if camera_width:
                cmd.extend(["--camera-width", str(camera_width)])
            if camera_height:
                cmd.extend(["--camera-height", str(camera_height)])
            if save_frames:
                cmd.append("--save-frames")
            if fullscreen:
                cmd.append("--fullscreen")

            job = Job(job_id=job_id, output_dir=output_dir)
            with JOBS_LOCK:
                JOBS[job_id] = job

            thread = threading.Thread(target=_job_runner, args=(job, cmd), daemon=True)
            thread.start()

            return self._json_response(
                {"job_id": job_id, "output_dir": str(output_dir), "status": job.status}
            )

        if parsed.path == "/api/phase2/pov":
            payload = self._read_json()
            with JOBS_LOCK:
                for job in JOBS.values():
                    if job.status == "running":
                        return self._json_response(
                            {"error": "job already running", "job_id": job.job_id}, status=409
                        )

            run_id = payload.get("run_id")
            pattern = payload.get("pattern", "rings")
            fullscreen = bool(payload.get("fullscreen", False))
            ignore_mask = bool(payload.get("ignore_mask", False))
            min_conf = payload.get("min_conf")

            calib_dir = _resolve_run_dir(run_id)
            if calib_dir is None:
                return self._json_response({"error": "no calibration found"}, status=404)

            job_id = uuid.uuid4().hex[:8]
            cmd = [
                sys.executable,
                "-u",
                str(ROOT / "scripts" / "phase2_pov_preview.py"),
                "--calibration",
                str(calib_dir),
                "--pattern",
                str(pattern),
            ]
            if fullscreen:
                cmd.append("--fullscreen")
            if ignore_mask:
                cmd.append("--ignore-mask")
            if min_conf is not None and min_conf != "":
                cmd.extend(["--min-conf", str(min_conf)])

            job = Job(job_id=job_id, output_dir=calib_dir)
            with JOBS_LOCK:
                JOBS[job_id] = job

            thread = threading.Thread(target=_job_runner, args=(job, cmd), daemon=True)
            thread.start()

            return self._json_response({"job_id": job_id, "status": job.status})

        if parsed.path == "/api/projector/open":
            payload = self._read_json()
            with JOBS_LOCK:
                for job in JOBS.values():
                    if job.status == "running":
                        return self._json_response(
                            {"error": "job already running", "job_id": job.job_id}, status=409
                        )

            width = int(payload.get("width", 1360))
            height = int(payload.get("height", 765))
            pattern = payload.get("pattern", "gray")
            fullscreen = bool(payload.get("fullscreen", False))

            job_id = uuid.uuid4().hex[:8]
            output_dir = JOB_ROOT / f"{time.strftime('%Y%m%d_%H%M%S')}_{job_id}"
            cmd = [
                sys.executable,
                "-u",
                str(ROOT / "scripts" / "projector_window.py"),
                "--width",
                str(width),
                "--height",
                str(height),
                "--pattern",
                str(pattern),
            ]
            if fullscreen:
                cmd.append("--fullscreen")

            job = Job(job_id=job_id, output_dir=output_dir)
            with JOBS_LOCK:
                JOBS[job_id] = job

            thread = threading.Thread(target=_job_runner, args=(job, cmd), daemon=True)
            thread.start()

            return self._json_response({"job_id": job_id, "status": job.status})

        if parsed.path == "/api/phase2/graybits":
            payload = self._read_json()
            run_id = payload.get("run_id")
            x = int(payload.get("x", -1))
            y = int(payload.get("y", -1))

            run_dir = _resolve_run_dir(run_id)
            if run_dir is None:
                return self._json_response({"error": "no calibration found"}, status=404)

            try:
                data = _gray_bits_for_pixel(run_dir, x, y)
            except (ValueError, FileNotFoundError) as err:
                return self._json_response({"error": str(err)}, status=400)

            return self._json_response(data)

        return self._json_response({"error": "unsupported endpoint"}, status=404)


def main() -> None:
    os.chdir(str(ROOT))
    server = ThreadingHTTPServer(("0.0.0.0", 8000), WebUIHandler)
    print("Lightbrush Web UI running at http://localhost:8000/")
    print("Phase 1 UI at http://localhost:8000/phase1/")
    server.serve_forever()


if __name__ == "__main__":
    main()
