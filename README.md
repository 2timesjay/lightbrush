# Lightbrush Phase 1 (Sanity Check)

This is a minimal projector/camera loopback test. The projector is treated as a second monitor; you render patterns into a fullscreen window and verify the camera sees them on the surface.

## Requirements
- Ubuntu with a connected projector set to "Extend" (not mirror).
- A camera accessible by the browser.
- A modern browser (Chrome/Edge recommended).
- A matte surface in view of both projector and camera.

## Pre-flight checks (Ubuntu)
- Displays: Settings -> Displays -> set projector to Extend and 100% scaling.
- Resolution: use the projector's native resolution if possible.
- Power: disable auto-dimming/screensaver while testing.
- Lighting: dim ambient light if the camera saturates or mean stays high.

## Web UI (Phase 2 + Phase 1)
Start the control panel server:

```bash
pyenv activate lightbrush
pip install -e .
python scripts/webui.py
```

Open:
- Phase 2 control + visualizations: `http://localhost:8000/`
- Phase 1 sanity check UI: `http://localhost:8000/phase1/`

Allow camera permissions when prompted.

In the Phase 2 UI, press "Run Capture" and watch the logs. When the run completes, the UV visualizations appear on the right panel.
Use "Prewarp Preview" to project camera-POV symmetric patterns and verify the mapping looks correct from the camera view.
If the preview is black, try toggling "Ignore mask" (best-effort clamping for every pixel), or re-run capture with lower thresholds.
Use "Create Projector Window" to open a standalone projector window with simple patterns for alignment.
Use "Start Camera" to show a live camera preview in the control panel (it stops automatically when you run capture).
Click on the camera view to inspect Gray bit diagnostics for that pixel (based on the selected run).
Prewarp preview now fills every projector pixel using the nearest mapped camera pixel, so patterns should never be sparse.
Each capture begins with two black/white cycles to validate camera response and compute a per-pixel dynamic range map.

## Phase 1 Run (static server fallback)
If you only want the Phase 1 UI without the backend:

```bash
python3 -m http.server 8000
```

Open:

```
http://localhost:8000/web/phase1/
```

The Phase 2 control panel requires `python scripts/webui.py` and will not work with the static server.

## Sanity-check procedure (step by step)
1) Click "Open Projector" and allow popups if prompted.
2) Move the projector window onto the projector display.
3) Click inside the projector window to enter fullscreen (or press F11).
4) In the control panel, cycle patterns:
   - Black -> White: the preview mean brightness should swing noticeably.
   - Checkerboard: squares should be crisp and stable.
   - Moving Bar: a bright bar should move smoothly across the preview.
5) Adjust "Brightness" and confirm the preview mean changes.
6) Press "Flash" and confirm a quick bright pulse appears.
7) Toggle Grid and Crosshair to verify overlays render without stutter.
8) Optional: press "Snapshot" to capture a frame.

## Expected results / pass criteria
- Preview updates smoothly and FPS is stable (roughly 20+ FPS).
- Mean brightness changes when switching Black <-> White or moving the slider.
- Moving Bar visibly traverses the surface in the preview.
- Flash creates an obvious spike in brightness for a fraction of a second.
- No major dropped frames or freezing when projector is fullscreen.

## Optional diagnostics
- Latency feel: wave a hand in the projected area; the preview should follow quickly.
- Saturation check: if the preview washes out on White, lower brightness or reduce exposure.
- Alignment check: turn on Grid and align the camera framing with the projected area.

## Troubleshooting
- Camera permission denied: check the browser lock icon and re-allow the camera.
- Preview is black: confirm the camera works in another app, ensure no other app is holding it, and re-check the selected camera in site settings.
- Projector window blank: confirm it is on the projector display and not minimized.
- Mean never changes: verify the projector is actually emitting light on a visible surface.
- Popup blocked: allow popups for `localhost`.
- Fullscreen not working: click the projector window once, then press F11.

## Notes (Ubuntu)
- On Wayland, browsers block programmatic window placement; manual placement is expected.
- For reliable programmatic placement, use an Xorg session.
- The camera is input only; the projector window is the output you render into.

## Phase 2 setup (Gray code capture)
Run the capture directly (replace projector dimensions with your native resolution):

```bash
python scripts/phase2_setup.py \
  --projector-width 1360 \
  --projector-height 765 \
  --camera-index 0 \
  --coarse-step 8
```

When the projector window appears, move it to the projector display. Press `F` to toggle fullscreen, then press `Space` to start capture.
Use `--fullscreen` to start in fullscreen immediately.
Default capture uses `--coarse-step 8`, 2 frames per pattern, and a contrast-normalized confidence threshold (`--conf-threshold 0.08`) for a more robust sanity-check mapping in blurred scenes.

Outputs are saved under `data/calibration/<timestamp>/`:
- `calibration_maps.npz` + `calibration_meta.json`
- `viz/uv_hsv.png`, `viz/conf.png`, `viz/valid_mask.png`, `viz/uv_overlay.png`

`data/` is gitignored by default.

## Prewarp preview (CLI)
You can also run the camera-POV preview directly:

```bash
python scripts/phase2_pov_preview.py --pattern rings
```

Keys: `1-4` to change pattern, `F` fullscreen toggle, `Q` quit.

## Projector window (CLI)
Open a simple projector window:

```bash
python scripts/projector_window.py --width 1360 --height 765 --pattern gray
```

Keys: `1-5` to change pattern, `F` fullscreen toggle, `Q` quit.

## Tests
Run the simulated integration test:

```bash
python -m unittest tests/integration/test_graycode_sim.py
```
