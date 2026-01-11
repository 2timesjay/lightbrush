# LIGHTBRUSH_PLAN

Goal: Build "Lightbrush" with dense camera↔projector correspondence for non-planar surfaces and dynamic occlusion suppression, presented in a simple, sparse webapp.

## Scope and assumptions
- Local system with camera + projector connected to the same machine.
- Projector is treated as a second monitor; you render a fullscreen window on that display.
- Web UI is a thin client; a local backend handles camera capture and projector output.
- Use `pyenv activate lightbrush` for dependency installs and runtime.
- Phase 1 focuses on sanity-checking projector/camera sync and visibility, not calibration.

## Project layout (target, non-phase)
- `src/lightbrush/`: Python package for capture, decoding, runtime, and calibration.
  - `capture/`, `patterns/`, `decoder/`, `calibration/`, `reach/`, `brush/`, `projector/`, `runtime/`, `filtering/`, `tuning/`
- `web/`: frontend assets (Phase 1 UI lives at `web/phase1/`).
- `tests/unit/`, `tests/integration/`: automated tests.
- `scripts/`: CLI utilities and calibration helpers.
- `data/`: captures and calibration artifacts (gitignored by default).

## Phase 1 — Sanity check (easy to test)
Purpose: Verify the end-to-end loop (projector → surface → camera) with simple patterns and minimal UI.

Deliverables
- Camera preview with optional overlay grid/crosshair.
- Projector pattern player (black, white, checkerboard, moving bar).
- Basic metrics: FPS, mean brightness, exposure/auto-exposure status.
- Manual controls: brightness slider, pattern selector, "flash" button.
- Optional: "snapshot" capture for later comparison.

Tasks
1) Backend
   - Initialize camera capture and projector output window/framebuffer.
   - On Ubuntu: prefer Xorg for programmatic window placement; on Wayland or in-browser, assume manual placement to the projector display.
   - Provide endpoints for: start/stop capture, set pattern, set brightness, snapshot.
2) Frontend
   - Sparse UI: large preview, minimal controls, small status bar.
   - Show live metrics and current pattern state.
3) Test script
   - Quick checklist: camera sees white/black delta, moving bar visible, brightness control works.

Success criteria
- Camera visibly responds to projector patterns within a second.
- Moving bar or checkerboard is clearly detected in the preview.
- Operator can adjust brightness to avoid saturation.

## Phase 2a — Setup/sync (dense correspondence)
Purpose: Build C2P map + confidence + valid surface mask and baseline brightness.

Deliverables
- Structured-light capture sequence (Gray code + inverse).
- Decoder producing C2P[x,y] = (u,v,conf), valid mask V, baseline_brightness + variance.
- Saved calibration artifact (e.g., JSON + binary maps).

Tasks
1) Pattern generation
   - Use OpenCV structured_light if available; else generate Gray code patterns.
   - Code pointers: `src/lightbrush/patterns/graycode.py`, `src/lightbrush/patterns/sequence.py`, `src/lightbrush/patterns/export.py`.
2) Capture + decode
   - Project sequence, capture frames, decode per-pixel projector coords.
   - Code pointers: `src/lightbrush/capture/camera.py`, `src/lightbrush/capture/projector.py`, `src/lightbrush/decoder/graycode_decode.py`.
3) Confidence + masking
   - Compute conf from bit margins/contrast; derive valid mask.
   - Code pointers: `src/lightbrush/decoder/confidence.py`, `src/lightbrush/decoder/valid_mask.py`.
4) Storage
   - Save C2P, conf, V, baseline stats for reuse in live mode.
   - Code pointers: `src/lightbrush/calibration/store.py`, `src/lightbrush/calibration/schema.json`.

Success criteria
- Dense mapping on the visible surface with stable confidence.
- Visual inspection tools show coherent u/v fields and valid mask.

Gaps and risks
- Python OpenCV structured_light bindings may be missing; fallback generator and decoder must be tested.
- Projector window placement needs a manual step on Wayland/browsers; ensure operator guidance in UI.
- Exposure/auto-white-balance drift across sequence can corrupt decoding; lock settings where possible.

Testing strategy
- Unit tests
  - Gray code generation yields expected bitplanes and inverse patterns.
  - Decoder reconstructs known (u,v) from synthetic pattern images.
  - Confidence scoring responds to low contrast/noise as expected.
  - Calibration serialization round-trips without data loss.
- Integration tests
  - Simulated capture pipeline: render patterns to offscreen buffer, feed into decoder, verify C2P shape and mask.
  - Real device run: full capture on a flat board; verify mapping smoothness and expected valid region.

## Phase 2b — Mapping improvement (quality + validation)
Purpose: Improve mapping quality (subpixel accuracy, blur/shimmer, and edge artifacts) and validate during capture.

Deliverables
- Capture-time validation metrics + auto-flagging of bad runs.
- Subpixel refinement or interpolation to reduce pixelation.
- Post-capture refinement pipeline (filtering, consistency checks, and optional re-capture hints).
- Visual validation artifacts saved alongside calibration (error heatmaps, edge sharpness maps).

Top strategies (prioritized)
1) Subpixel decoding
   - Use gray-code bit margins to estimate fractional position per bit transition.
   - Option: phase-shift or multi-frequency patterns for fine-grain offset.
2) Confidence-weighted smoothing
   - Apply guided/bilateral filtering to u/v fields with conf as weights.
   - Avoid over-smoothing across edges; preserve discontinuities.
3) Consistency checks
   - Forward/backward consistency: map camera→projector and project back.
   - Reject pixels with high reprojection error.
4) Dynamic range gating
   - Mask low contrast / low dynamic-range pixels early.
   - Adapt thresholds based on per-run stats to reduce blur.
5) Edge-aware hole filling
   - Inpaint tiny gaps only where confidence is high around boundaries.

Capture-time validation (automatic)
- Metric set: valid coverage, unique projector coverage, conf percentiles, contrast percentiles, dynamic range low fraction.
- Validate bit-plane stability: per-bit weak fraction; auto-warn if above threshold.
- Store a “quality score” and auto-flag runs below threshold in the UI.

Post-capture refinement (automatic)
- Step 1: confidence-weighted median/guided filter on u/v.
- Step 2: reprojection consistency check (drop outliers).
- Step 3: optional inpainting for holes under size threshold.
- Step 4: export refined maps + visual validation artifacts.

Verification outputs
- Error heatmaps: reprojection error, u/v gradient magnitude.
- Overlay checks: refined C2P overlay vs. camera white frame.
- Summary: before/after stats and quality score.

## Phase 3 — Live paint with dynamic occlusion
Purpose: Use C2P to map brush strokes, suppressing painting when blocked.

Deliverables
- Drawing UI on camera preview (mouse/touch).
- Dynamic occlusion probe and reach mask.
- Projector framebuffer that receives brush stamps at mapped (u,v).

Tasks
1) Reach probe
   - Interleave low-intensity uniform frame or sparse dot grid at 10–30 Hz.
   - Compute reach[x,y] = (observed - black) / (baseline - black).
   - Code pointers: `src/lightbrush/reach/probe.py`, `src/lightbrush/reach/reach_mask.py`.
2) Brush mapping
   - For each stroke sample in camera coords:
     - Require V[x,y] and reach[x,y] > threshold.
     - Stamp into projector framebuffer at (u,v).
   - Code pointers: `src/lightbrush/brush/mapper.py`, `src/lightbrush/brush/stamp.py`, `src/lightbrush/projector/framebuffer.py`.
3) Latency tuning
   - Ensure probe frames minimally disrupt drawing.
   - Code pointers: `src/lightbrush/runtime/scheduler.py`, `src/lightbrush/runtime/timing.py`.

Success criteria
- Brush appears on the physical surface where it is illuminated.
- When a blocker occludes the surface, strokes are suppressed there.

Gaps and risks
- Probe frames can flicker or interfere with drawing if intensity and cadence are wrong.
- Reach thresholds are surface-dependent; require calibration defaults per setup.
- Camera/projector latency mismatch can smear strokes at fast brush speeds.

Testing strategy
- Unit tests
  - Reach computation clamps correctly for black/baseline limits.
  - Brush mapping skips invalid or low-confidence pixels.
  - Stamp produces consistent kernel footprint in projector space.
- Integration tests
  - Simulate reach mask changes and confirm brush suppression.
  - Real device test: occlude surface with hand and verify no paint appears.

## Phase 4 — Refinement and robustness
Purpose: Improve stability on irregular surfaces and reduce artifacts.

Deliverables
- Confidence-weighted filtering of (u,v) fields.
- Optional inpainting for tiny gaps (opt-in).
- Tuning UI for thresholds and exposure.

Tasks
1) Filtering
   - Median/guided filtering using conf as weights.
   - Code pointers: `src/lightbrush/filtering/uv_filter.py`, `src/lightbrush/filtering/guided.py`.
2) Tuning
   - Adjust thresholds for conf and reach; store defaults.
   - Code pointers: `src/lightbrush/tuning/thresholds.py`, `src/lightbrush/tuning/config_store.py`.
3) UX polish
   - Quick "setup/run" mode switch and saved profiles.
   - Code pointers: `web/ui/mode_switch.js`, `web/ui/profiles.js`.

Success criteria
- Fewer speckles/holes in mapping output.
- Repeatable setup across sessions.

Gaps and risks
- Over-filtering can blur detail and introduce drift in projector mapping.
- Inpainting can hallucinate mappings where none exist; keep opt-in.

Testing strategy
- Unit tests
  - Filtering preserves edges given high confidence and rejects low confidence.
  - Threshold configs load/save with defaults intact.
- Integration tests
  - Before/after comparison on the same capture set to ensure improvements are visible.

## UI philosophy
- Simple and sparse, optimized for quick setup and live operation.
- One primary surface (camera preview), minimal controls on the side.

## Display/projector control (simple path)
- Treat the projector as monitor #2 and draw into a fullscreen window on that display.
- In the browser, open a projector window and manually move it to the projector display before fullscreen.
- On Ubuntu, programmatic placement is reliable on Xorg; Wayland often blocks it, so manual placement is expected.
