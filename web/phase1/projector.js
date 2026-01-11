const canvas = document.getElementById("projector");
const ctx = canvas.getContext("2d");
const hint = document.getElementById("hint");

const state = {
  pattern: "black",
  brightness: 0.8,
  flashUntil: 0,
  flashPrev: "black",
};

function resize() {
  canvas.width = window.innerWidth;
  canvas.height = window.innerHeight;
}

window.addEventListener("resize", resize);
resize();

function clamp(value, min, max) {
  return Math.min(Math.max(value, min), max);
}

function fillBackground(value) {
  ctx.fillStyle = `rgb(${value}, ${value}, ${value})`;
  ctx.fillRect(0, 0, canvas.width, canvas.height);
}

function drawChecker(value) {
  const size = Math.max(40, Math.floor(Math.min(canvas.width, canvas.height) / 8));
  fillBackground(0);
  ctx.fillStyle = `rgb(${value}, ${value}, ${value})`;
  for (let y = 0; y < canvas.height; y += size) {
    for (let x = 0; x < canvas.width; x += size) {
      if (((x / size) + (y / size)) % 2 === 0) {
        ctx.fillRect(x, y, size, size);
      }
    }
  }
}

function drawMovingBar(value, nowMs) {
  fillBackground(0);
  const barWidth = Math.max(60, Math.round(canvas.width * 0.1));
  const speed = canvas.width * 0.25;
  const offset = (nowMs / 1000) * speed;
  const x = (offset % (canvas.width + barWidth)) - barWidth;
  ctx.fillStyle = `rgb(${value}, ${value}, ${value})`;
  ctx.fillRect(x, 0, barWidth, canvas.height);
}

function drawPattern(nowMs) {
  const value = Math.round(255 * clamp(state.brightness, 0, 1));
  let activePattern = state.pattern;
  if (nowMs < state.flashUntil) {
    activePattern = "white";
  } else if (state.flashUntil !== 0) {
    state.flashUntil = 0;
    state.pattern = state.flashPrev;
  }

  if (activePattern === "white") {
    fillBackground(value);
  } else if (activePattern === "checker") {
    drawChecker(value);
  } else if (activePattern === "bar") {
    drawMovingBar(value, nowMs);
  } else {
    fillBackground(0);
  }
}

function loop(nowMs) {
  drawPattern(nowMs);
  requestAnimationFrame(loop);
}

async function requestFullscreen() {
  if (document.fullscreenElement) {
    return;
  }
  try {
    await document.documentElement.requestFullscreen();
    if (hint) {
      hint.classList.add("hidden");
    }
  } catch (err) {
    // Fullscreen can fail without a user gesture; ignore.
  }
}

canvas.addEventListener("click", () => {
  requestFullscreen();
  if (hint) {
    hint.classList.add("hidden");
  }
});

window.addEventListener("message", (event) => {
  const data = event.data;
  if (!data || data.type !== "projector-control") {
    return;
  }
  if (typeof data.pattern === "string") {
    state.pattern = data.pattern;
  }
  if (typeof data.brightness === "number") {
    state.brightness = data.brightness;
  }
  if (data.flash) {
    state.flashPrev = state.pattern;
    state.flashUntil = performance.now() + (data.durationMs || 250);
  }
});

requestAnimationFrame(loop);

setTimeout(() => {
  if (hint) {
    hint.classList.add("hidden");
  }
}, 4000);
