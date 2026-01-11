const runForm = document.getElementById("runForm");
const runBtn = document.getElementById("runBtn");
const refreshBtn = document.getElementById("refreshBtn");
const jobStatus = document.getElementById("jobStatus");
const jobLog = document.getElementById("jobLog");
const runSelect = document.getElementById("runSelect");
const loadBtn = document.getElementById("loadBtn");
const runMeta = document.getElementById("runMeta");
const patternSelect = document.getElementById("patternSelect");
const previewBtn = document.getElementById("previewBtn");
const previewFullscreen = document.getElementById("previewFullscreen");
const previewIgnoreMask = document.getElementById("previewIgnoreMask");
const projectorBtn = document.getElementById("projectorBtn");
const projectorPattern = document.getElementById("projectorPattern");
const projectorFullscreen = document.getElementById("projectorFullscreen");

const vizOverlay = document.getElementById("vizOverlay");
const vizHSV = document.getElementById("vizHSV");
const vizConf = document.getElementById("vizConf");
const vizMask = document.getElementById("vizMask");
const vizDynamic = document.getElementById("vizDynamic");
const cameraStartBtn = document.getElementById("cameraStartBtn");
const cameraStopBtn = document.getElementById("cameraStopBtn");
const cameraStatus = document.getElementById("cameraStatus");
const cameraView = document.getElementById("cameraView");
const bitDebug = document.getElementById("bitDebug");

let currentJobId = null;
let pollTimer = null;
let runsCache = [];
let cameraStream = null;

function getValue(id) {
  const el = document.getElementById(id);
  return el ? el.value : "";
}

function getChecked(id) {
  const el = document.getElementById(id);
  return el ? el.checked : false;
}

async function apiFetch(path, options = {}) {
  const resp = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const contentType = resp.headers.get("content-type") || "";
  if (!contentType.includes("application/json")) {
    const text = await resp.text();
    const hint = text.includes("<!DOCTYPE")
      ? "API unavailable. Start `python scripts/webui.py`."
      : `Unexpected response (${resp.status}).`;
    throw new Error(hint);
  }
  const data = await resp.json();
  if (!resp.ok) {
    throw new Error(data.error || `Request failed (${resp.status})`);
  }
  return data;
}

function checkRunSelected() {
  if (!runsCache.length) {
    setBitDebug("No run selected. Capture a run first.");
    return false;
  }
  return true;
}

function setJobStatus(text) {
  jobStatus.textContent = text;
}

function setJobLog(lines) {
  jobLog.textContent = lines.join("\n");
  jobLog.scrollTop = jobLog.scrollHeight;
}

function setBitDebug(text) {
  bitDebug.value = text;
}

function buildRunOption(run) {
  const opt = document.createElement("option");
  opt.value = run.id;
  const ts = run.meta?.timestamp ? ` • ${run.meta.timestamp}` : "";
  opt.textContent = `${run.id}${ts}`;
  return opt;
}

function formatMeta(run) {
  if (!run.meta) {
    return "No metadata found for this run.";
  }
  const items = [
    `Projector: ${run.meta.projector_width}x${run.meta.projector_height}`,
    `Camera: ${run.meta.camera_width}x${run.meta.camera_height}`,
    `Conf/Contrast: ${run.meta.conf_threshold} / ${run.meta.contrast_threshold}`,
    `Frames/Settle: ${run.meta.frames_per_pattern} / ${run.meta.settle_ms}ms`,
    `Coverage: ${(run.meta.valid_coverage ?? 0).toFixed(3)}`,
    `Unique proj: ${run.meta.unique_projector_pixels ?? "n/a"}`,
    run.meta.conf_p10 !== undefined ? `Conf p10: ${run.meta.conf_p10.toFixed(1)}` : null,
    run.meta.conf_normalized ? "Conf: normalized" : null,
    run.meta.dynamic_range_p10 !== undefined
      ? `Dyn range p10: ${run.meta.dynamic_range_p10.toFixed(1)}`
      : null,
    run.meta.x_bit_weak_frac_mean !== undefined
      ? `Weak bits x/y: ${run.meta.x_bit_weak_frac_mean.toFixed(3)} / ${
          run.meta.y_bit_weak_frac_mean?.toFixed(3) ?? "n/a"
        }`
      : null,
  ];
  return items.filter(Boolean).join(" • ");
}

function loadRun(run) {
  if (!run) {
    runMeta.textContent = "No runs available yet.";
    vizOverlay.removeAttribute("src");
    vizHSV.removeAttribute("src");
    vizConf.removeAttribute("src");
    vizMask.removeAttribute("src");
    vizDynamic.removeAttribute("src");
    return;
  }
  runMeta.textContent = formatMeta(run);
  vizOverlay.src = run.viz?.uv_overlay || "";
  vizHSV.src = run.viz?.uv_hsv || "";
  vizConf.src = run.viz?.conf || "";
  vizMask.src = run.viz?.valid_mask || "";
  vizDynamic.src = run.viz?.dynamic_range || "";
}

async function startCamera() {
  if (cameraStream) {
    return;
  }
  cameraStatus.textContent = "Starting...";
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      video: {
        width: { ideal: 1920 },
        height: { ideal: 1080 },
      },
      audio: false,
    });
    cameraStream = stream;
    cameraView.srcObject = stream;
    await cameraView.play();
    cameraStatus.textContent = "Live";
  } catch (err) {
    cameraStatus.textContent = `Error: ${err.message || err}`;
  }
}

function stopCamera() {
  if (!cameraStream) {
    return;
  }
  cameraStream.getTracks().forEach((track) => track.stop());
  cameraStream = null;
  cameraView.srcObject = null;
  cameraStatus.textContent = "Stopped";
}

function formatBitResponse(data) {
  const contrastText = data.contrast === null ? "n/a" : data.contrast.toFixed(1);
  const header =
    `(${data.x},${data.y})->(${data.u_map},${data.v_map}) ` +
    `valid=${data.valid} conf=${data.conf.toFixed(1)} contrast=${contrastText}`;
  const xBits = data.gray_x ? `X:${data.gray_x}` : "X:n/a";
  const yBits = data.gray_y ? `Y:${data.gray_y}` : "Y:n/a";
  return `${header} ${xBits} ${yBits}`;
}

async function refreshRuns(selectLatest = true) {
  try {
    const data = await apiFetch("/api/runs");
    runsCache = data.runs || [];
    runSelect.innerHTML = "";
    runsCache.forEach((run) => runSelect.appendChild(buildRunOption(run)));
    if (selectLatest && runsCache.length > 0) {
      runSelect.value = runsCache[0].id;
      loadRun(runsCache[0]);
    }
  } catch (err) {
    setJobStatus(`Runs error: ${err.message}`);
  }
}

async function pollJob(jobId) {
  try {
    const data = await apiFetch(`/api/jobs/${jobId}?tail=200`);
    setJobStatus(`Job ${data.job_id}: ${data.status}`);
    setJobLog(data.log || []);
    if (data.status === "completed" || data.status === "failed") {
      clearInterval(pollTimer);
      pollTimer = null;
      currentJobId = null;
      await refreshRuns(true);
    }
  } catch (err) {
    setJobStatus(`Job error: ${err.message}`);
  }
}

runForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  stopCamera();
  runBtn.disabled = true;
  setJobStatus("Starting capture...");
  setJobLog([]);

  const payload = {
    projector_width: Number(getValue("projectorWidth") || 1360),
    projector_height: Number(getValue("projectorHeight") || 765),
    camera_index: Number(getValue("cameraIndex") || 0),
    camera_width: getValue("cameraWidth") || 1920,
    camera_height: getValue("cameraHeight") || 1080,
    settle_ms: Number(getValue("settleMs") || 200),
    frames_per_pattern: Number(getValue("framesPerPattern") || 2),
    coarse_step: Number(getValue("coarseStep") || 8),
    conf_threshold: Number(getValue("confThreshold") || 0.08),
    contrast_threshold: Number(getValue("contrastThreshold") || 10.0),
    save_frames: getChecked("saveFrames"),
    fullscreen: getChecked("fullscreen"),
  };

  try {
    const data = await apiFetch("/api/phase2/run", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    currentJobId = data.job_id;
    setJobStatus(`Job ${data.job_id}: ${data.status}`);
    if (pollTimer) {
      clearInterval(pollTimer);
    }
    pollTimer = setInterval(() => pollJob(currentJobId), 1000);
  } catch (err) {
    setJobStatus(`Start failed: ${err.message}`);
  } finally {
    runBtn.disabled = false;
  }
});

refreshBtn.addEventListener("click", () => refreshRuns(true));

loadBtn.addEventListener("click", () => {
  const selected = runsCache.find((run) => run.id === runSelect.value);
  loadRun(selected);
});

previewBtn.addEventListener("click", async () => {
  const selected = runsCache.find((run) => run.id === runSelect.value) || null;
  setJobStatus("Starting prewarp preview...");
  setJobLog([]);
  try {
    const data = await apiFetch("/api/phase2/pov", {
      method: "POST",
      body: JSON.stringify({
        run_id: selected ? selected.id : null,
        pattern: patternSelect.value,
        fullscreen: previewFullscreen.checked,
        ignore_mask: previewIgnoreMask.checked,
      }),
    });
    currentJobId = data.job_id;
    setJobStatus(`Job ${data.job_id}: ${data.status}`);
    if (pollTimer) {
      clearInterval(pollTimer);
    }
    pollTimer = setInterval(() => pollJob(currentJobId), 1000);
  } catch (err) {
    setJobStatus(`Preview failed: ${err.message}`);
  }
});

projectorBtn.addEventListener("click", async () => {
  setJobStatus("Opening projector window...");
  setJobLog([]);
  const payload = {
    width: Number(getValue("projectorWidth") || 1360),
    height: Number(getValue("projectorHeight") || 765),
    pattern: projectorPattern.value,
    fullscreen: projectorFullscreen.checked,
  };
  try {
    const data = await apiFetch("/api/projector/open", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    currentJobId = data.job_id;
    setJobStatus(`Job ${data.job_id}: ${data.status}`);
    if (pollTimer) {
      clearInterval(pollTimer);
    }
    pollTimer = setInterval(() => pollJob(currentJobId), 1000);
  } catch (err) {
    setJobStatus(`Projector failed: ${err.message}`);
  }
});

cameraStartBtn.addEventListener("click", () => {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    cameraStatus.textContent = "Camera unsupported";
    return;
  }
  startCamera();
});

cameraStopBtn.addEventListener("click", () => {
  stopCamera();
});

cameraView.addEventListener("click", async (event) => {
  if (!cameraView.videoWidth || !cameraView.videoHeight) {
    setBitDebug("Camera not running. Click Start Camera first.");
    return;
  }
  if (!checkRunSelected()) {
    return;
  }
  const rect = cameraView.getBoundingClientRect();
  const x = Math.floor(((event.clientX - rect.left) / rect.width) * cameraView.videoWidth);
  const y = Math.floor(((event.clientY - rect.top) / rect.height) * cameraView.videoHeight);
  const selected = runsCache.find((run) => run.id === runSelect.value) || null;
  if (!selected) {
    setBitDebug("No run selected. Capture a run first.");
    return;
  }
  setBitDebug(`Loading bits for (${x}, ${y})...`);
  try {
    const data = await apiFetch("/api/phase2/graybits", {
      method: "POST",
      body: JSON.stringify({
        run_id: selected ? selected.id : null,
        x,
        y,
      }),
    });
    setBitDebug(formatBitResponse(data));
  } catch (err) {
    setBitDebug(`Gray bits error: ${err.message}`);
  }
});

refreshRuns(true);
