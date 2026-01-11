const video = document.getElementById("video");
const preview = document.getElementById("preview");
const statusText = document.getElementById("statusText");
const fpsText = document.getElementById("fpsText");
const exposureText = document.getElementById("exposureText");
const logText = document.getElementById("logText");
const projectorBtn = document.getElementById("projectorBtn");
const projectorStatus = document.getElementById("projectorStatus");
const patternSelect = document.getElementById("patternSelect");
const brightness = document.getElementById("brightness");
const brightnessValue = document.getElementById("brightnessValue");
const flashBtn = document.getElementById("flashBtn");
const snapshotBtn = document.getElementById("snapshotBtn");
const gridToggle = document.getElementById("gridToggle");
const crossToggle = document.getElementById("crossToggle");
const meanText = document.getElementById("meanText");
const snapshot = document.getElementById("snapshot");

const previewCtx = preview.getContext("2d");
const metricCanvas = document.createElement("canvas");
const metricCtx = metricCanvas.getContext("2d", { willReadFrequently: true });

const state = {
  pattern: "black",
  brightness: Number(brightness.value),
  grid: false,
  crosshair: false,
};

let projectorWindow = null;
let lastMetricTime = 0;
let fpsFrameCount = 0;
let fpsLastTime = performance.now();
let drawLoopStarted = false;

const targetOrigin = window.location.origin === "null" ? "*" : window.location.origin;

function log(message) {
  logText.textContent = `Log: ${message}`;
}

function updateExposure(stream) {
  const track = stream.getVideoTracks()[0];
  if (!track || !track.getSettings) {
    exposureText.textContent = "Exposure: n/a";
    return;
  }
  const settings = track.getSettings();
  const mode = settings.exposureMode || "n/a";
  exposureText.textContent = `Exposure: ${mode}`;
}

function resizePreview() {
  const width = video.videoWidth || preview.clientWidth || 1280;
  const height = video.videoHeight || preview.clientHeight || 720;
  if (!width || !height) {
    return;
  }
  preview.width = width;
  preview.height = height;
}

function startDrawLoop() {
  if (drawLoopStarted) {
    return;
  }
  drawLoopStarted = true;
  requestAnimationFrame(drawLoop);
}

async function startCamera() {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      video: { width: { ideal: 1280 }, height: { ideal: 720 } },
      audio: false,
    });
    video.addEventListener("loadedmetadata", () => {
      resizePreview();
      metricCanvas.width = 64;
      metricCanvas.height = 36;
      updateExposure(stream);
      statusText.textContent = "Status: camera ready";
      log("camera stream started");
      startDrawLoop();
    });
    video.addEventListener("playing", () => {
      resizePreview();
      startDrawLoop();
    });
    video.srcObject = stream;
    try {
      await video.play();
    } catch (err) {
      log(`camera autoplay blocked: ${err.message || err}`);
    }
  } catch (err) {
    statusText.textContent = "Status: camera error";
    log(`camera error: ${err.message || err}`);
  }
}

function drawGrid(ctx, width, height) {
  ctx.save();
  ctx.strokeStyle = "rgba(255, 255, 255, 0.25)";
  ctx.lineWidth = 1;
  const cols = 3;
  const rows = 3;
  for (let i = 1; i < cols; i += 1) {
    const x = (width / cols) * i;
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, height);
    ctx.stroke();
  }
  for (let j = 1; j < rows; j += 1) {
    const y = (height / rows) * j;
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(width, y);
    ctx.stroke();
  }
  ctx.restore();
}

function drawCrosshair(ctx, width, height) {
  ctx.save();
  ctx.strokeStyle = "rgba(255, 255, 255, 0.4)";
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(width / 2, 0);
  ctx.lineTo(width / 2, height);
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(0, height / 2);
  ctx.lineTo(width, height / 2);
  ctx.stroke();
  ctx.restore();
}

function updateMeanBrightness() {
  if (video.readyState < 2) {
    return;
  }
  metricCtx.drawImage(video, 0, 0, metricCanvas.width, metricCanvas.height);
  const data = metricCtx.getImageData(
    0,
    0,
    metricCanvas.width,
    metricCanvas.height
  ).data;
  let sum = 0;
  let count = 0;
  const step = 16;
  for (let i = 0; i < data.length; i += step) {
    const r = data[i];
    const g = data[i + 1];
    const b = data[i + 2];
    sum += (r + g + b) / 3;
    count += 1;
  }
  const mean = count ? sum / count / 255 : 0;
  meanText.textContent = `Mean: ${mean.toFixed(2)}`;
}

function drawLoop(now) {
  if (video.readyState >= 2) {
    previewCtx.drawImage(video, 0, 0, preview.width, preview.height);
    if (state.grid) {
      drawGrid(previewCtx, preview.width, preview.height);
    }
    if (state.crosshair) {
      drawCrosshair(previewCtx, preview.width, preview.height);
    }
  }

  fpsFrameCount += 1;
  if (now - fpsLastTime >= 1000) {
    const fps = Math.round((fpsFrameCount * 1000) / (now - fpsLastTime));
    fpsText.textContent = `FPS: ${fps}`;
    fpsFrameCount = 0;
    fpsLastTime = now;
  }

  if (now - lastMetricTime >= 250) {
    updateMeanBrightness();
    lastMetricTime = now;
  }

  requestAnimationFrame(drawLoop);
}

function sendToProjector(payload) {
  if (!projectorWindow || projectorWindow.closed) {
    projectorStatus.textContent = "Status: closed";
    return false;
  }
  projectorWindow.postMessage(
    { type: "projector-control", ...payload },
    targetOrigin
  );
  return true;
}

function syncProjectorState() {
  sendToProjector({
    pattern: state.pattern,
    brightness: state.brightness,
  });
}

function openProjector() {
  if (projectorWindow && !projectorWindow.closed) {
    projectorWindow.focus();
    return;
  }
  projectorWindow = window.open(
    "projector.html",
    "lightbrush-projector",
    "width=1024,height=768"
  );
  if (!projectorWindow) {
    log("popup blocked, allow popups for this site");
    return;
  }
  projectorStatus.textContent = "Status: open";
  log("projector window opened - move to projector display");
  let attempts = 0;
  const timer = setInterval(() => {
    if (!projectorWindow || projectorWindow.closed) {
      projectorStatus.textContent = "Status: closed";
      clearInterval(timer);
      return;
    }
    syncProjectorState();
    attempts += 1;
    if (attempts > 10) {
      clearInterval(timer);
    }
  }, 200);
}

projectorBtn.addEventListener("click", () => {
  openProjector();
});

patternSelect.addEventListener("change", (event) => {
  state.pattern = event.target.value;
  if (!sendToProjector({ pattern: state.pattern })) {
    log("projector not open");
  }
});

brightness.addEventListener("input", (event) => {
  state.brightness = Number(event.target.value);
  brightnessValue.textContent = state.brightness.toFixed(2);
  sendToProjector({ brightness: state.brightness });
});

flashBtn.addEventListener("click", () => {
  if (!sendToProjector({ flash: true, durationMs: 250 })) {
    log("projector not open");
  }
});

snapshotBtn.addEventListener("click", () => {
  try {
    snapshot.src = preview.toDataURL("image/png");
    log("snapshot captured");
  } catch (err) {
    log(`snapshot error: ${err.message || err}`);
  }
});

gridToggle.addEventListener("change", (event) => {
  state.grid = event.target.checked;
});

crossToggle.addEventListener("change", (event) => {
  state.crosshair = event.target.checked;
});

window.addEventListener("focus", () => {
  if (projectorWindow && projectorWindow.closed) {
    projectorStatus.textContent = "Status: closed";
  }
});

window.addEventListener("resize", () => {
  resizePreview();
});

if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
  statusText.textContent = "Status: camera unsupported";
  log("getUserMedia not supported in this browser");
} else {
  startCamera();
}
