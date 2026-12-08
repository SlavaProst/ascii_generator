const $ = (id) => document.getElementById(id);

const DEFAULTS = {
  width: 100,
  style: "chars",
  color: "truecolor",
  ramp: "standard",
  custom_ramp: "",
  invert: false,
  gamma: 0.72,
  dither: false,
  boost: 0.2,
  bg_tint: 0.22,
  edge: 0.35,
  saturation: 1.0,
  contrast: 1.06,
  structure: 0.25,
  tint: "green",
  tint_strength: 0.22,
  posterize: 0.12,
  scanlines: 0.22,
  vignette: 0.16,
  glow: 0.16,
};

const PRESETS = {
  terminal: {
    width: 140, style: "chars", color: "truecolor", ramp: "standard",
    edge: 0.5, gamma: 0.82, boost: 0.22, bg_tint: 0.34,
    saturation: 0.9, dither: false, invert: false,
    contrast: 1.12, structure: 0.3,
    tint: "green", tint_strength: 0.88,
    posterize: 0.5, scanlines: 0.34, vignette: 0.32, glow: 0.36,
  },
  amber: {
    width: 140, style: "chars", color: "truecolor", ramp: "standard",
    edge: 0.5, gamma: 0.8, boost: 0.26, bg_tint: 0.32,
    saturation: 0.9, dither: false, invert: false,
    contrast: 1.12, structure: 0.28,
    tint: "amber", tint_strength: 0.9,
    posterize: 0.56, scanlines: 0.3, vignette: 0.3, glow: 0.34,
  },
  crt: {
    width: 130, style: "chars", color: "truecolor", ramp: "standard",
    edge: 0.55, gamma: 0.76, boost: 0.24, bg_tint: 0.26,
    saturation: 1.3, dither: false, invert: false,
    contrast: 1.1, structure: 0.22,
    tint: "none", tint_strength: 0,
    posterize: 0.28, scanlines: 0.44, vignette: 0.38, glow: 0.44,
  },
  matrix: {
    width: 160, style: "chars", color: "truecolor", ramp: "binary",
    edge: 0.6, gamma: 0.62, boost: 0.32, bg_tint: 0.3,
    saturation: 0.4, dither: false, invert: false,
    contrast: 1.35, structure: 0.55,
    tint: "green", tint_strength: 1.0,
    posterize: 0.7, scanlines: 0.36, vignette: 0.34, glow: 0.5,
  },
  cinema: {
    width: 110, style: "chars", color: "truecolor", ramp: "standard",
    edge: 0.5, gamma: 0.72, boost: 0.26, bg_tint: 0.3,
    saturation: 1.25, dither: false, invert: false,
    contrast: 1.06, structure: 0.18,
    tint: "none", tint_strength: 0,
    posterize: 0.12, scanlines: 0.12, vignette: 0.2, glow: 0.1,
  },
  graphic: {
    width: 120, style: "chars", color: "truecolor", ramp: "detailed",
    edge: 0.75, gamma: 0.9, boost: 0.12, bg_tint: 0.08,
    saturation: 0.8, dither: true, invert: false,
    contrast: 1.08, structure: 0.35,
    tint: "none", tint_strength: 0,
    posterize: 0.0, scanlines: 0.0, vignette: 0.08, glow: 0.0,
  },
  neon: {
    width: 100, style: "chars", color: "truecolor", ramp: "standard",
    edge: 0.3, gamma: 0.62, boost: 0.32, bg_tint: 0.36,
    saturation: 1.55, dither: false, invert: false,
    contrast: 1.05, structure: 0.15,
    tint: "magenta", tint_strength: 0.22,
    posterize: 0.18, scanlines: 0.2, vignette: 0.24, glow: 0.3,
  },
  blocks: {
    width: 120, style: "blocks", color: "truecolor", ramp: "standard",
    edge: 0.2, gamma: 0.8, boost: 0.18, bg_tint: 0.22,
    saturation: 1.1, dither: false, invert: false,
    contrast: 1.02, structure: 0.0,
    tint: "none", tint_strength: 0,
    posterize: 0.0, scanlines: 0.12, vignette: 0.1, glow: 0.08,
  },
  classic: {
    width: 110, style: "chars", color: "mono", ramp: "detailed",
    edge: 0.45, gamma: 0.9, boost: 0, bg_tint: 0,
    saturation: 1, dither: false, invert: false,
    contrast: 1.12, structure: 0.32,
    tint: "none", tint_strength: 0,
    posterize: 0, scanlines: 0.16, vignette: 0.14, glow: 0.18,
  },
};

const MODE_COPY = {
  image: {
    title: "Начните с изображения",
    text: "Перетащите файл в окно или нажмите на зону загрузки.<br>Настройки справа меняют арт в реальном времени.",
  },
  video: {
    title: "Загрузите видео",
    text: "MP4, WebM, MOV или AVI. Кадры обрабатываются локально,<br>а готовый арт можно сохранить в MP4 или PNG.",
  },
  webcam: {
    title: "Включите камеру",
    text: "Камера откроется на этом компьютере через локальный сервер.<br>Настройки и зеркалирование применяются на лету.",
  },
};

const state = { ...DEFAULTS };
const image = {
  id: null, name: "", width: 0, height: 0,
  seq: 0, uploadSeq: 0, controller: null, timer: null,
};
const video = {
  id: null, name: "", width: 0, height: 0,
  duration: 0, fps: 0, time: 0, playing: false, loop: false,
  inFlight: false, seq: 0, uploadSeq: 0, controller: null,
  timer: null, renderTimer: null, playStartWall: 0, playStartTime: 0,
};
const webcam = {
  running: false, inFlight: false, seq: 0, startSeq: 0,
  controller: null, timer: null,
};

let mode = "image";
let toastTimer = null;
let thumbUrl = "";

const rangeIds = [
  "width", "edge", "saturation", "gamma", "boost", "bg_tint",
  "contrast", "structure", "tint_strength", "posterize",
  "scanlines", "vignette", "glow",
];
const VIDEO_EXT = /\.(mp4|m4v|webm|mov|avi|mkv)$/i;
const IMAGE_EXT = /\.(png|jpe?g|webp|gif|bmp|tiff?)$/i;
const LIVE_FPS = 30;
const LIVE_INTERVAL = 1000 / LIVE_FPS;

/* ---------- ui helpers ---------- */

function setStatus(text, kind = "ready") {
  $("status").textContent = text;
  const dot = $("statusDot");
  dot.className = "status-dot";
  if (kind === "busy") dot.classList.add("busy");
  if (kind === "error") dot.classList.add("error");
  if (kind === "idle") dot.classList.add("idle");
  if (kind === "live") dot.classList.add("live");
}

function showToast(message, kind = "") {
  const toast = $("toast");
  toast.textContent = message;
  toast.className = "toast" + (kind === "error" ? " error" : "");
  toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.hidden = true; }, 4600);
}

function formatBytes(bytes) {
  if (!bytes) return "0 КБ";
  const units = ["Б", "КБ", "МБ", "ГБ"];
  const index = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
  const value = bytes / Math.pow(1024, index);
  return `${value >= 10 || index === 0 ? value.toFixed(0) : value.toFixed(1)} ${units[index]}`;
}

function formatTime(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return "0:00";
  const whole = Math.floor(seconds);
  const hours = Math.floor(whole / 3600);
  const minutes = Math.floor((whole % 3600) / 60);
  const secs = whole % 60;
  const mm = hours > 0 ? String(minutes).padStart(2, "0") : String(minutes);
  const ss = String(secs).padStart(2, "0");
  return hours > 0 ? `${hours}:${mm}:${ss}` : `${mm}:${ss}`;
}

function paintRange(node) {
  const min = Number(node.min);
  const max = Number(node.max);
  const value = Number(node.value);
  const fill = max > min ? ((value - min) / (max - min)) * 100 : 0;
  node.style.setProperty("--fill", `${Math.max(0, Math.min(100, fill))}%`);
}

function updateLabels() {
  $("widthValue").textContent = state.width;
  $("edgeValue").textContent = state.edge.toFixed(2);
  $("structureValue").textContent = state.structure.toFixed(2);
  $("contrastValue").textContent = state.contrast.toFixed(2);
  $("saturationValue").textContent = state.saturation.toFixed(2);
  $("gammaValue").textContent = state.gamma.toFixed(2);
  $("boostValue").textContent = state.boost.toFixed(2);
  $("bg_tintValue").textContent = state.bg_tint.toFixed(2);
  $("tint_strengthValue").textContent = state.tint_strength.toFixed(2);
  $("posterizeValue").textContent = state.posterize.toFixed(2);
  $("scanlinesValue").textContent = state.scanlines.toFixed(2);
  $("vignetteValue").textContent = state.vignette.toFixed(2);
  $("glowValue").textContent = state.glow.toFixed(2);
  for (const id of rangeIds) paintRange($(id));
}

function readUI() {
  state.width = Number($("width").value);
  state.style = $("style").value;
  state.color = $("color").value;
  state.ramp = $("ramp").value;
  state.custom_ramp = $("customRamp").value;
  state.invert = $("invert").checked;
  state.gamma = Number($("gamma").value);
  state.dither = $("dither").checked;
  state.boost = Number($("boost").value);
  state.bg_tint = Number($("bg_tint").value);
  state.edge = Number($("edge").value);
  state.saturation = Number($("saturation").value);
  state.contrast = Number($("contrast").value);
  state.structure = Number($("structure").value);
  state.tint = $("tint").value;
  state.tint_strength = Number($("tint_strength").value);
  state.posterize = Number($("posterize").value);
  state.scanlines = Number($("scanlines").value);
  state.vignette = Number($("vignette").value);
  state.glow = Number($("glow").value);
}

function syncUIFromState() {
  for (const id of rangeIds) $(id).value = state[id];
  $("style").value = state.style;
  $("color").value = state.color;
  $("tint").value = state.tint;
  if (["standard", "detailed", "simple", "minimal", "binary"].includes(state.ramp)) {
    $("ramp").value = state.ramp;
    $("customRamp").value = state.custom_ramp;
  } else {
    $("ramp").value = "custom";
    $("customRamp").value = state.custom_ramp;
  }
  $("dither").checked = state.dither;
  $("invert").checked = state.invert;
}

function setFieldDisabled(id, disabled) {
  const node = $(id);
  node.disabled = disabled;
  const field = node.closest(".field");
  if (field) field.classList.toggle("is-disabled", disabled);
}

function updateAvailability() {
  const blocks = state.style === "blocks";
  const mono = state.color === "mono";
  const custom = state.ramp === "custom";

  $("rampField").classList.toggle("is-disabled", blocks);
  $("ramp").disabled = blocks;
  $("customRampField").hidden = blocks || !custom;
  $("customRamp").disabled = blocks || !custom;

  setFieldDisabled("boost", mono);
  setFieldDisabled("saturation", mono);
  setFieldDisabled("bg_tint", mono || blocks);
  setFieldDisabled("posterize", mono);
  setFieldDisabled("structure", blocks);
  setFieldDisabled("tint_strength", state.tint === "none");
}

/* ---------- preview ---------- */

const FONT_STACK = '"Cascadia Mono", Consolas, "DejaVu Sans Mono", "Liberation Mono", monospace';
const canvas = $("preview");
const ctx = canvas.getContext("2d", { alpha: false });

const view = {
  cols: 0,
  rows: 0,
  mode: "chars",
  mono: false,
  text: [],
  fg: null,
  bg: null,
  bgTint: 0,
  fontSize: 12,
  cellW: 8,
  cellH: 12,
  cellWpx: 8,
  cellHpx: 12,
  fontPx: 12,
  scale: 1,
  fx: { scanlines: 0, vignette: 0, glow: 0 },
  monoColor: [238, 242, 248],
};

let glowCanvas = null;
let glowCtx = null;
let scanPattern = null;
let scanPatternKey = "";
let vignetteGradient = null;
let vignetteKey = "";

const previewPerf = { frames: 0, since: performance.now(), fps: 0 };
let statsPaintedAt = 0;

function resetPreviewPerf() {
  previewPerf.frames = 0;
  previewPerf.since = performance.now();
  previewPerf.fps = 0;
}

function previewFps() {
  return previewPerf.fps;
}

function trackPreviewFrame() {
  previewPerf.frames += 1;
  const now = performance.now();
  const elapsed = now - previewPerf.since;
  if (elapsed >= 650) {
    previewPerf.fps = (previewPerf.frames * 1000) / elapsed;
    previewPerf.frames = 0;
    previewPerf.since = now;
  }
}

function decodeRgb(value, target) {
  if (!value) return null;
  const binary = atob(value);
  let bytes = target;
  if (!bytes || bytes.length !== binary.length) {
    bytes = new Uint8Array(binary.length);
  }
  for (let index = 0; index < binary.length; index += 1) {
    bytes[index] = binary.charCodeAt(index);
  }
  return bytes;
}

let previewImage = null;
let previewPixels = null;
let glyphMasks = new Map();
const LITTLE_ENDIAN =
  new Uint8Array(new Uint32Array([0x0a0b0c0d]).buffer)[0] === 0x0d;

function packRgb(red, green, blue) {
  if (LITTLE_ENDIAN) {
    return (255 << 24) | (blue << 16) | (green << 8) | red;
  }
  return (red << 24) | (green << 16) | (blue << 8) | 255;
}

function blendRgb(fr, fg, fb, br, bg, bb, alpha) {
  const inv = 255 - alpha;
  return packRgb(
    (fr * alpha + br * inv) >> 8,
    (fg * alpha + bg * inv) >> 8,
    (fb * alpha + bb * inv) >> 8,
  );
}

function layoutPreview(cols, rows) {
  const shell = $("previewShell");
  const css = getComputedStyle(shell);
  const padX = parseFloat(css.paddingLeft) + parseFloat(css.paddingRight);
  const padY = parseFloat(css.paddingTop) + parseFloat(css.paddingBottom);
  const availableW = Math.max(80, shell.clientWidth - padX - 8);
  const availableH = Math.max(80, shell.clientHeight - padY - 8);

  ctx.font = `100px ${FONT_STACK}`;
  const ratio = Math.max(0.4, ctx.measureText("M").width / 100);
  let fontSize = Math.min(
    16,
    availableW / (Math.max(1, cols) * ratio),
    availableH / Math.max(1, rows),
  );
  fontSize = Math.max(2.5, Math.floor(fontSize * 4) / 4);

  ctx.font = `${fontSize}px ${FONT_STACK}`;
  const cellW = ctx.measureText("M").width;
  const cellH = fontSize;
  const scale = Math.min(2, Math.max(1, window.devicePixelRatio || 1));
  const cellWpx = Math.max(1, Math.round(cellW * scale));
  const cellHpx = Math.max(1, Math.round(cellH * scale));
  const width = Math.max(1, cols * cellWpx);
  const height = Math.max(1, rows * cellHpx);

  canvas.width = width;
  canvas.height = height;
  canvas.style.width = `${width / scale}px`;
  canvas.style.height = `${height / scale}px`;

  view.cols = cols;
  view.rows = rows;
  view.fontSize = fontSize;
  view.cellW = cellWpx / scale;
  view.cellH = cellHpx / scale;
  view.cellWpx = cellWpx;
  view.cellHpx = cellHpx;
  view.fontPx = fontSize * scale;
  view.scale = scale;

  previewImage = null;
  previewPixels = null;
  glyphMasks = new Map();
  glowCanvas = null;
  glowCtx = null;
  scanPattern = null;
  scanPatternKey = "";
  vignetteGradient = null;
  vignetteKey = "";
}

function glyphMask(char) {
  let mask = glyphMasks.get(char);
  if (mask) return mask;
  const width = view.cellWpx;
  const height = view.cellHpx;
  const offscreen = document.createElement("canvas");
  offscreen.width = width;
  offscreen.height = height;
  const context = offscreen.getContext("2d", { willReadFrequently: true });
  context.font = `${view.fontPx}px ${FONT_STACK}`;
  context.textAlign = "left";
  context.textBaseline = "middle";
  context.fillStyle = "#fff";
  context.fillText(char, 0, height / 2);
  const data = context.getImageData(0, 0, width, height).data;
  mask = new Uint8Array(width * height);
  for (let index = 0; index < mask.length; index += 1) {
    mask[index] = data[index * 4 + 3];
  }
  glyphMasks.set(char, mask);
  return mask;
}

function drawBlocks(pixels, width) {
  const { cols, rows, cellWpx, cellHpx } = view;
  const fg = view.fg;
  const bg = view.bg || fg;
  const half = Math.max(1, Math.ceil(cellHpx / 2));

  for (let row = 0; row < rows; row += 1) {
    const y0 = row * cellHpx;
    for (let col = 0; col < cols; col += 1) {
      const index = (row * cols + col) * 3;
      const top = packRgb(fg[index], fg[index + 1], fg[index + 2]);
      const bottom = packRgb(bg[index], bg[index + 1], bg[index + 2]);
      const x = col * cellWpx;
      for (let py = 0; py < half; py += 1) {
        const start = (y0 + py) * width + x;
        pixels.fill(top, start, start + cellWpx);
      }
      for (let py = half; py < cellHpx; py += 1) {
        const start = (y0 + py) * width + x;
        pixels.fill(bottom, start, start + cellWpx);
      }
    }
  }
}

function drawChars(pixels, width) {
  const { cols, rows, cellWpx, cellHpx } = view;
  const fg = view.fg;
  const tint = view.bgTint;
  const mono = !fg;
  const monoColor = view.monoColor;

  for (let row = 0; row < rows; row += 1) {
    const line = view.text[row] || "";
    const cells = line.length === cols ? line : Array.from(line);
    const y0 = row * cellHpx;

    for (let col = 0; col < cols; col += 1) {
      const cell = row * cols + col;
      let fr = monoColor[0];
      let fgG = monoColor[1];
      let fb = monoColor[2];
      if (!mono) {
        const index = cell * 3;
        fr = fg[index];
        fgG = fg[index + 1];
        fb = fg[index + 2];
      }
      let br = 0;
      let bgG = 0;
      let bb = 0;
      if (!mono && tint > 0) {
        br = (fr * tint) | 0;
        bgG = (fgG * tint) | 0;
        bb = (fb * tint) | 0;
      }
      const fgPacked = packRgb(fr, fgG, fb);
      const bgPacked = packRgb(br, bgG, bb);
      const x0 = col * cellWpx;
      const char = cells[col] || " ";

      if (char === " ") {
        for (let py = 0; py < cellHpx; py += 1) {
          const start = (y0 + py) * width + x0;
          pixels.fill(bgPacked, start, start + cellWpx);
        }
        continue;
      }

      const mask = glyphMask(char);
      for (let py = 0; py < cellHpx; py += 1) {
        let pixel = (y0 + py) * width + x0;
        const maskRow = py * cellWpx;
        for (let px = 0; px < cellWpx; px += 1, pixel += 1) {
          const alpha = mask[maskRow + px];
          if (alpha === 0) pixels[pixel] = bgPacked;
          else if (alpha === 255) pixels[pixel] = fgPacked;
          else pixels[pixel] = blendRgb(fr, fgG, fb, br, bgG, bb, alpha);
        }
      }
    }
  }
}

function scanlinePattern(strength) {
  const key = strength.toFixed(3);
  if (scanPattern && scanPatternKey === key) return scanPattern;
  const tile = document.createElement("canvas");
  tile.width = 1;
  tile.height = 3;
  const tileCtx = tile.getContext("2d");
  tileCtx.clearRect(0, 0, 1, 3);
  tileCtx.fillStyle = `rgba(0, 0, 0, ${Math.min(0.75, strength * 0.55)})`;
  tileCtx.fillRect(0, 0, 1, 1);
  scanPattern = ctx.createPattern(tile, "repeat");
  scanPatternKey = key;
  return scanPattern;
}

function getVignetteGradient(strength, width, height) {
  const key = `${strength.toFixed(3)}:${width}x${height}`;
  if (vignetteGradient && vignetteKey === key) return vignetteGradient;
  const centerX = width / 2;
  const centerY = height / 2;
  const gradient = ctx.createRadialGradient(
    centerX,
    centerY,
    Math.min(width, height) * 0.28,
    centerX,
    centerY,
    Math.hypot(width, height) * 0.55,
  );
  gradient.addColorStop(0, "rgba(0, 0, 0, 0)");
  gradient.addColorStop(0.55, "rgba(0, 0, 0, 0)");
  gradient.addColorStop(1, `rgba(0, 0, 0, ${Math.min(0.9, strength * 0.8)})`);
  vignetteGradient = gradient;
  vignetteKey = key;
  return gradient;
}

function applyCanvasFx() {
  const { scanlines, vignette, glow } = view.fx;
  if (!scanlines && !vignette && !glow) return;
  const width = canvas.width;
  const height = canvas.height;

  if (glow > 0 && "filter" in ctx) {
    if (
      !glowCanvas
      || glowCanvas.width !== width
      || glowCanvas.height !== height
    ) {
      glowCanvas = document.createElement("canvas");
      glowCanvas.width = width;
      glowCanvas.height = height;
      glowCtx = glowCanvas.getContext("2d", { alpha: false });
    }
    glowCtx.putImageData(previewImage, 0, 0);
    ctx.save();
    ctx.globalCompositeOperation = "lighter";
    ctx.globalAlpha = Math.min(0.8, glow * 0.85);
    ctx.filter = `blur(${Math.max(1, view.cellHpx * 0.35)}px)`;
    ctx.drawImage(glowCanvas, 0, 0);
    ctx.restore();
  }

  if (scanlines > 0) {
    const pattern = scanlinePattern(scanlines);
    if (pattern) {
      ctx.save();
      ctx.fillStyle = pattern;
      ctx.fillRect(0, 0, width, height);
      ctx.restore();
    }
  }

  if (vignette > 0) {
    const gradient = getVignetteGradient(vignette, width, height);
    if (gradient) {
      ctx.save();
      ctx.fillStyle = gradient;
      ctx.fillRect(0, 0, width, height);
      ctx.restore();
    }
  }
}

function drawPreview() {
  if (!view.cols || !view.rows || canvas.hidden) return;
  const width = canvas.width;
  const height = canvas.height;
  if (
    !previewImage
    || previewImage.width !== width
    || previewImage.height !== height
  ) {
    previewImage = ctx.createImageData(width, height);
    previewPixels = new Uint32Array(previewImage.data.buffer);
  }
  if (view.mode === "blocks" && view.fg && view.bg) {
    drawBlocks(previewPixels, width);
  } else {
    drawChars(previewPixels, width);
  }
  ctx.putImageData(previewImage, 0, 0);
  applyCanvasFx();
}

function showPreview(data, statsText) {
  const changed = view.cols !== data.cols || view.rows !== data.rows || canvas.hidden;
  view.mode = data.mode === "blocks" ? "blocks" : "chars";
  view.mono = Boolean(data.mono);
  view.text = String(data.text || "").split("\n");
  view.fg = decodeRgb(data.fg, view.fg);
  view.bg = decodeRgb(data.bg, view.bg);
  view.bgTint = Number(data.bg_tint) || 0;
  const fx = data.fx || {};
  view.fx.scanlines = Number(fx.scanlines) || 0;
  view.fx.vignette = Number(fx.vignette) || 0;
  view.fx.glow = Number(fx.glow) || 0;
  view.monoColor =
    Array.isArray(data.mono_color) && data.mono_color.length === 3
      ? data.mono_color.map(Number)
      : [238, 242, 248];

  if (changed) {
    layoutPreview(data.cols, data.rows);
    canvas.dataset.cols = String(data.cols);
    canvas.dataset.rows = String(data.rows);
    canvas.hidden = false;
    $("empty").hidden = true;
    $("dimensions").textContent = `${data.cols} × ${data.rows}`;
  }
  const now = performance.now();
  if (changed || now - statsPaintedAt > 160) {
    $("stats").textContent = statsText;
    statsPaintedAt = now;
  }
  trackPreviewFrame();
  drawPreview();
}

function hidePreview() {
  canvas.hidden = true;
  canvas.dataset.cols = "0";
  canvas.dataset.rows = "0";
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  previewImage = null;
  previewPixels = null;
  glyphMasks = new Map();
  glowCanvas = null;
  glowCtx = null;
  scanPattern = null;
  scanPatternKey = "";
  vignetteGradient = null;
  vignetteKey = "";
  view.cols = 0;
  view.rows = 0;
  view.fg = null;
  view.bg = null;
  view.text = [];
  view.fx = { scanlines: 0, vignette: 0, glow: 0 };
  view.monoColor = [238, 242, 248];
  resetPreviewPerf();
  $("empty").hidden = false;
  $("dimensions").textContent = "—";
  $("stats").textContent = "Пока пусто";
}

function updateEmptyCopy() {
  $("emptyTitle").textContent = MODE_COPY[mode].title;
  $("emptyText").innerHTML = MODE_COPY[mode].text;
}

/* ---------- mode / availability ---------- */

function updateModeUI() {
  document.querySelectorAll("[data-mode]").forEach((button) => {
    const active = button.dataset.mode === mode;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });

  $("imageSource").hidden = mode !== "image";
  $("videoSource").hidden = mode !== "video";
  $("webcamSource").hidden = mode !== "webcam";
  $("imageExports").hidden = mode !== "image";
  $("videoExports").hidden = mode !== "video";
  $("webcamExports").hidden = mode !== "webcam";
  $("videoPlayer").hidden = mode !== "video" || !video.id;

  $("sourceTitle").textContent = {
    image: "Изображение",
    video: "Видео",
    webcam: "Веб-камера",
  }[mode];
  $("sourceHint").textContent = {
    image: "PNG, JPEG, WebP, GIF",
    video: "MP4, WebM, MOV, AVI",
    webcam: "локальная камера",
  }[mode];

  $("liveBadge").hidden = !(mode === "webcam" && webcam.running);
  updateEmptyCopy();
  updateWebcamUI();
  updateExports();
}

function updateExports() {
  const enabled = {
    image: Boolean(image.id),
    video: Boolean(video.id),
    webcam: webcam.running,
  };
  document.querySelectorAll("#imageExports [data-export]").forEach((button) => {
    button.disabled = !enabled.image;
  });
  document.querySelectorAll("#videoExports [data-export]").forEach((button) => {
    button.disabled = !enabled.video;
  });
  document.querySelectorAll("#webcamExports [data-export]").forEach((button) => {
    button.disabled = !enabled.webcam;
  });
}

function refreshIdleStatus() {
  if (mode === "image") {
    setStatus(image.id ? "Готово" : "Загрузите изображение", image.id ? "ready" : "idle");
  } else if (mode === "video") {
    if (!video.id) setStatus("Загрузите видео", "idle");
    else setStatus(video.playing ? "Воспроизведение" : "Готово", "ready");
  } else {
    setStatus(webcam.running ? "LIVE" : "Камера выключена", webcam.running ? "live" : "idle");
  }
}

function setMode(next) {
  if (!["image", "video", "webcam"].includes(next) || next === mode) return;
  if (mode === "video") pauseVideo({ silent: true, render: false });
  if (mode === "webcam") stopWebcam({ silent: true });
  mode = next;
  hidePreview();
  updateModeUI();
  refreshIdleStatus();

  if (mode === "image" && image.id) requestImagePreview();
  if (mode === "video" && video.id) requestVideoFrame(video.time, { immediate: true });
}

/* ---------- requests ---------- */

async function postJSON(path, payload, signal) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.error || "Сервер не смог выполнить запрос.");
  }
  return data;
}

/* ---------- image ---------- */

function scheduleImagePreview(immediate = false) {
  if (!image.id || mode !== "image") return;
  clearTimeout(image.timer);
  image.timer = setTimeout(requestImagePreview, immediate ? 0 : 120);
}

async function requestImagePreview() {
  if (!image.id || mode !== "image") return;
  if (image.controller) image.controller.abort();
  const controller = new AbortController();
  image.controller = controller;
  const seq = ++image.seq;
  setStatus("Рендерю…", "busy");
  try {
    const data = await postJSON(
      "/api/preview",
      { id: image.id, ...state },
      controller.signal,
    );
    if (seq !== image.seq || mode !== "image") return;
    showPreview(
      data,
      `${image.name} · ${data.cols} × ${data.rows} · ${data.elapsed_ms.toFixed(1)} мс`,
    );
    setStatus("Готово");
  } catch (error) {
    if (error.name === "AbortError") return;
    if (mode === "image") setStatus("Ошибка", "error");
    showToast(error.message || "Ошибка предпросмотра.", "error");
  }
}

function fileToDataURL(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error("Не удалось прочитать файл."));
    reader.readAsDataURL(file);
  });
}

async function uploadImage(file) {
  if (!file) return;
  if (!file.type.startsWith("image/") && !IMAGE_EXT.test(file.name)) {
    showToast("Выберите файл изображения: PNG, JPEG, WebP или GIF.", "error");
    return;
  }
  if (mode !== "image") setMode("image");
  const uploadSeq = ++image.uploadSeq;
  setStatus("Загружаю изображение…", "busy");
  try {
    const dataUrl = await fileToDataURL(file);
    if (uploadSeq !== image.uploadSeq) return;
    const data = await postJSON("/api/upload", { name: file.name, data: dataUrl });
    if (uploadSeq !== image.uploadSeq) return;

    image.id = data.id;
    image.name = data.name;
    image.width = data.width;
    image.height = data.height;

    if (thumbUrl) URL.revokeObjectURL(thumbUrl);
    thumbUrl = URL.createObjectURL(file);
    $("imageThumb").src = thumbUrl;
    $("imageFileName").textContent = data.name;
    $("imageFileSize").textContent = formatBytes(file.size);
    $("imageFileInfo").textContent = `${data.width} × ${data.height} px`;
    $("imageFileCard").hidden = false;
    $("imageDropzone").hidden = true;
    updateExports();
    requestImagePreview();
  } catch (error) {
    if (uploadSeq !== image.uploadSeq) return;
    setStatus("Ошибка", "error");
    showToast(error.message || "Не удалось загрузить изображение.", "error");
  }
}

/* ---------- video ---------- */

let lastTimelinePaint = 0;

function updateTimeline(force = false) {
  const now = performance.now();
  if (!force && video.playing && now - lastTimelinePaint < 100) return;
  lastTimelinePaint = now;
  const timeline = $("timeline");
  const duration = Math.max(video.duration, 0.001);
  timeline.max = String(duration);
  timeline.value = String(Math.max(0, Math.min(video.time, duration)));
  timeline.disabled = !video.id || video.duration <= 0;
  $("playPause").disabled = !video.id || video.duration <= 0;
  $("timeLabel").textContent = video.duration > 0
    ? `${formatTime(video.time)} / ${formatTime(video.duration)}`
    : `${formatTime(video.time)} / —`;
  paintRange(timeline);
}

function updatePlayButton() {
  const button = $("playPause");
  button.textContent = video.playing ? "❚❚" : "▶";
  button.setAttribute(
    "aria-label",
    video.playing ? "Пауза" : "Воспроизвести",
  );
}

function scheduleVideoRender(immediate = false) {
  if (!video.id || mode !== "video" || video.playing) return;
  clearTimeout(video.renderTimer);
  video.renderTimer = setTimeout(
    () => requestVideoFrame(video.time, { immediate: true }),
    immediate ? 0 : 120,
  );
}

function abortVideoRequest() {
  video.seq += 1;
  if (video.controller) video.controller.abort();
  video.controller = null;
  video.inFlight = false;
}

function videoClock() {
  return video.playStartTime + (performance.now() - video.playStartWall) / 1000;
}

async function requestVideoFrame(moment, options = {}) {
  const silent = Boolean(options.silent);
  const immediate = Boolean(options.immediate);
  if (!video.id || mode !== "video") return;
  if (video.inFlight && !immediate) return;
  if (video.inFlight) abortVideoRequest();

  const controller = new AbortController();
  video.controller = controller;
  const seq = ++video.seq;
  video.inFlight = true;
  if (!silent) setStatus("Рендерю кадр…", "busy");
  try {
    const data = await postJSON(
      "/api/video/frame",
      { id: video.id, time: moment, ...state },
      controller.signal,
    );
    if (seq !== video.seq || mode !== "video") return;
    if (!video.playing) video.time = data.time;
    const fps = video.playing && previewFps() > 0
      ? ` · ${previewFps().toFixed(0)} кадр/с`
      : "";
    showPreview(
      data,
      `${video.name} · ${data.cols} × ${data.rows} · `
      + `${formatTime(video.time)} / ${formatTime(video.duration)} · `
      + `${data.elapsed_ms.toFixed(1)} мс${fps}`,
    );
    updateTimeline();
    if (!video.playing && !silent) setStatus("Готово");
  } catch (error) {
    if (error.name === "AbortError") return;
    if (video.playing) pauseVideo({ silent: true });
    setStatus("Ошибка", "error");
    showToast(error.message || "Не удалось получить кадр видео.", "error");
  } finally {
    if (seq === video.seq) {
      video.inFlight = false;
      video.controller = null;
    }
  }
}

function scheduleVideoTick(delay = 0) {
  if (video.timer) clearTimeout(video.timer);
  video.timer = setTimeout(videoTick, Math.max(0, delay));
}

async function videoTick() {
  video.timer = null;
  if (!video.playing || mode !== "video") return;
  const now = performance.now();
  let moment = videoClock();
  if (!Number.isFinite(moment) || moment < 0) moment = 0;

  if (moment >= video.duration) {
    if (video.loop) {
      video.time = 0;
      video.playStartWall = now;
      video.playStartTime = 0;
      updateTimeline();
    } else {
      video.time = video.duration;
      updateTimeline();
      pauseVideo({ silent: true, render: false });
      requestVideoFrame(video.time, { immediate: true });
      return;
    }
  } else {
    video.time = moment;
    updateTimeline();
  }

  if (video.inFlight) {
    scheduleVideoTick(8);
    return;
  }

  const started = performance.now();
  await requestVideoFrame(video.time, { silent: true });
  if (!video.playing || mode !== "video") return;
  const elapsed = performance.now() - started;
  scheduleVideoTick(LIVE_INTERVAL - elapsed);
}

function startVideoPlayback() {
  if (!video.id || video.duration <= 0 || video.playing) return;
  const tail = Math.max(0.05, 1 / Math.max(video.fps, 1) + 0.02);
  if (video.time >= video.duration - tail) video.time = 0;
  clearTimeout(video.renderTimer);
  video.renderTimer = null;
  video.playing = true;
  video.playStartWall = performance.now();
  video.playStartTime = video.time;
  updatePlayButton();
  updateTimeline(true);
  setStatus("Воспроизведение");
  scheduleVideoTick(0);
}

function pauseVideo(options = {}) {
  const silent = Boolean(options.silent);
  const render = options.render !== false;
  if (video.timer) {
    clearTimeout(video.timer);
    video.timer = null;
  }
  if (!video.playing) {
    updatePlayButton();
    return;
  }
  video.time = Math.max(0, Math.min(video.duration, videoClock()));
  abortVideoRequest();
  video.playing = false;
  updatePlayButton();
  updateTimeline();
  if (!silent) setStatus("Готово");
  if (render && mode === "video") scheduleVideoRender(true);
}

function toggleVideoPlayback() {
  if (!video.id || video.duration <= 0) return;
  if (video.playing) pauseVideo({ render: true });
  else startVideoPlayback();
}

function seekVideo(moment) {
  if (!video.id) return;
  video.time = Math.max(0, Math.min(video.duration, moment));
  video.playStartWall = performance.now();
  video.playStartTime = video.time;
  updateTimeline(true);
  if (video.playing) {
    abortVideoRequest();
    scheduleVideoTick(0);
  } else {
    scheduleVideoRender(true);
  }
}

async function uploadVideo(file) {
  if (!file) return;
  const looksVideo = file.type.startsWith("video/") || VIDEO_EXT.test(file.name);
  if (!looksVideo) {
    showToast("Выберите видеофайл: MP4, WebM, MOV или AVI.", "error");
    return;
  }
  if (file.size > 512 * 1024 * 1024) {
    showToast("Видео больше 512 МБ — уменьшите файл или используйте CLI.", "error");
    return;
  }
  if (mode !== "video") setMode("video");
  if (video.playing) pauseVideo({ silent: true, render: false });
  const uploadSeq = ++video.uploadSeq;
  setStatus("Загружаю видео…", "busy");

  try {
    const response = await fetch(
      `/api/video/upload?name=${encodeURIComponent(file.name)}`,
      {
        method: "POST",
        headers: { "Content-Type": file.type || "application/octet-stream" },
        body: file,
      },
    );
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.error || "Не удалось загрузить видео.");
    }
    if (uploadSeq !== video.uploadSeq) return;

    video.id = data.id;
    video.name = data.name;
    video.width = data.width;
    video.height = data.height;
    video.duration = data.duration;
    video.fps = data.fps;
    video.time = 0;
    video.playing = false;
    video.inFlight = false;
    abortVideoRequest();

    $("videoFileName").textContent = data.name;
    $("videoFileSize").textContent = formatBytes(file.size);
    $("videoFileInfo").textContent =
      `${data.width} × ${data.height} px · ${formatTime(data.duration)} · `
      + `${data.fps.toFixed(0)} fps`;
    $("videoFileCard").hidden = false;
    $("videoDropzone").hidden = true;
    $("videoPlayer").hidden = false;
    updatePlayButton();
    updateTimeline();
    updateExports();
    if (video.duration <= 0) {
      showToast("Длительность видео неизвестна — перемотка недоступна.");
    }
    requestVideoFrame(0, { immediate: true });
  } catch (error) {
    if (uploadSeq !== video.uploadSeq) return;
    setStatus("Ошибка", "error");
    showToast(error.message || "Не удалось загрузить видео.", "error");
  }
}

/* ---------- webcam ---------- */

function updateWebcamUI() {
  const button = $("webcamToggle");
  button.textContent = webcam.running ? "Остановить камеру" : "Включить камеру";
  button.classList.toggle("stop", webcam.running);
  $("camera").disabled = webcam.running;
  $("liveBadge").hidden = !(mode === "webcam" && webcam.running);
  updateExports();
}

async function startWebcam() {
  if (webcam.running) return;
  const camera = Number($("camera").value);
  const startSeq = ++webcam.startSeq;
  $("webcamToggle").disabled = true;
  setStatus("Открываю камеру…", "busy");
  try {
    const data = await postJSON("/api/webcam/start", { camera });
    if (startSeq !== webcam.startSeq || mode !== "webcam") {
      fetch("/api/webcam/stop", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      }).catch(() => {});
      return;
    }
    webcam.running = true;
    webcam.inFlight = false;
    updateWebcamUI();
    setStatus("LIVE", "live");
    resetPreviewPerf();
    scheduleWebcamTick(0);
  } catch (error) {
    if (startSeq !== webcam.startSeq) return;
    webcam.running = false;
    updateWebcamUI();
    setStatus("Ошибка", "error");
    showToast(error.message || "Не удалось открыть камеру.", "error");
  } finally {
    $("webcamToggle").disabled = false;
  }
}

function stopWebcam(options = {}) {
  const silent = Boolean(options.silent);
  const wasRunning = webcam.running;
  webcam.startSeq += 1;
  webcam.seq += 1;
  webcam.running = false;
  if (webcam.timer) {
    clearTimeout(webcam.timer);
    webcam.timer = null;
  }
  if (webcam.controller) webcam.controller.abort();
  webcam.controller = null;
  webcam.inFlight = false;
  resetPreviewPerf();
  if (wasRunning) {
    fetch("/api/webcam/stop", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
      keepalive: true,
    }).catch(() => {});
  }
  updateWebcamUI();
  if (!silent) setStatus("Камера выключена", "idle");
}

function scheduleWebcamTick(delay = 0) {
  if (webcam.timer) clearTimeout(webcam.timer);
  webcam.timer = setTimeout(webcamTick, Math.max(0, delay));
}

async function webcamTick() {
  webcam.timer = null;
  if (!webcam.running || mode !== "webcam") return;
  if (webcam.inFlight) {
    scheduleWebcamTick(8);
    return;
  }
  const started = performance.now();
  await requestWebcamFrame();
  if (!webcam.running || mode !== "webcam") return;
  scheduleWebcamTick(LIVE_INTERVAL - (performance.now() - started));
}

async function requestWebcamFrame() {
  if (!webcam.running || mode !== "webcam" || webcam.inFlight) return;
  const controller = new AbortController();
  webcam.controller = controller;
  const seq = ++webcam.seq;
  webcam.inFlight = true;
  try {
    const data = await postJSON(
      "/api/webcam/frame",
      { ...state, mirror: $("mirror").checked },
      controller.signal,
    );
    if (seq !== webcam.seq || !webcam.running || mode !== "webcam") return;
    const fps = previewFps() > 0 ? ` · ${previewFps().toFixed(0)} кадр/с` : "";
    showPreview(
      data,
      `Веб-камера · ${data.cols} × ${data.rows} · `
      + `${data.elapsed_ms.toFixed(1)} мс${fps}`,
    );
  } catch (error) {
    if (error.name === "AbortError") return;
    stopWebcam({ silent: true });
    setStatus("Ошибка", "error");
    showToast(error.message || "Камера перестала отвечать.", "error");
  } finally {
    if (seq === webcam.seq) {
      webcam.inFlight = false;
      webcam.controller = null;
    }
  }
}

/* ---------- export ---------- */

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}

function filenameFromResponse(response) {
  const header = response.headers.get("X-Filename");
  if (header) {
    try {
      return decodeURIComponent(header);
    } catch (_) {
      return header;
    }
  }
  return "ascii";
}

function exportPayload(format) {
  const payload = { ...state, format };
  if (mode === "image") {
    payload.source = "image";
    payload.id = image.id;
  } else if (mode === "video") {
    payload.source = "video";
    payload.id = video.id;
    payload.time = video.time;
  } else {
    payload.source = "webcam";
    payload.mirror = $("mirror").checked;
  }
  return payload;
}

async function exportAs(format, button) {
  if (mode === "image" && !image.id) return;
  if (mode === "video" && !video.id) return;
  if (mode === "webcam" && !webcam.running) return;

  if (format === "mp4" && video.playing) {
    pauseVideo({ silent: true, render: true });
  }

  const original = button.textContent;
  button.disabled = true;
  button.textContent = "…";
  setStatus(
    format === "mp4" ? "Рендерю MP4… это может занять время" : "Готовлю файл…",
    "busy",
  );
  try {
    const response = await fetch("/api/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(exportPayload(format)),
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.error || "Не удалось подготовить файл.");
    }
    const blob = await response.blob();
    const filename = filenameFromResponse(response) || `ascii.${format}`;
    downloadBlob(blob, filename);
    showToast(`Скачано: ${filename}`);
    refreshIdleStatus();
  } catch (error) {
    setStatus("Ошибка", "error");
    showToast(error.message || "Ошибка экспорта.", "error");
  } finally {
    button.textContent = original;
    updateExports();
  }
}

/* ---------- settings / sources ---------- */

function scheduleRender(immediate = false) {
  if (mode === "image") {
    scheduleImagePreview(immediate);
  } else if (mode === "video") {
    if (video.playing) {
      if (immediate) {
        const moment = Math.min(videoClock(), video.duration);
        requestVideoFrame(moment, { immediate: true });
      }
    } else {
      scheduleVideoRender(immediate);
    }
  }
}

function handleControlChange(immediate = false) {
  readUI();
  syncUIFromState();
  updateLabels();
  updateAvailability();
  clearPresetActive();
  scheduleRender(immediate);
}

function clearPresetActive() {
  document.querySelectorAll("[data-preset]").forEach((button) => {
    button.classList.remove("active");
  });
}

function markPresetActive(name) {
  clearPresetActive();
  const button = document.querySelector(`[data-preset="${name}"]`);
  if (button) button.classList.add("active");
}

function applyPreset(name) {
  const preset = PRESETS[name];
  if (!preset) return;
  Object.assign(state, DEFAULTS, preset, { custom_ramp: "" });
  $("customRamp").value = "";
  syncUIFromState();
  updateLabels();
  updateAvailability();
  markPresetActive(name);
  scheduleRender(true);
}

function resetSettings() {
  Object.assign(state, DEFAULTS);
  $("customRamp").value = "";
  syncUIFromState();
  updateLabels();
  updateAvailability();
  clearPresetActive();
  scheduleRender(true);
}

/* ---------- uploads / drag&drop ---------- */

function bindDropzone(dropzone, input) {
  const openPicker = () => input.click();
  dropzone.addEventListener("click", openPicker);
  dropzone.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      openPicker();
    }
  });
  input.addEventListener("change", () => {
    if (input.files && input.files[0]) {
      if (input === $("videoInput")) uploadVideo(input.files[0]);
      else uploadImage(input.files[0]);
    }
    input.value = "";
  });
}

function activeDropzone() {
  if (mode === "video") return $("videoDropzone");
  if (mode === "image") return $("imageDropzone");
  return null;
}

function handleFile(file) {
  if (!file) return;
  if (file.type.startsWith("video/") || VIDEO_EXT.test(file.name)) {
    if (mode !== "video") setMode("video");
    uploadVideo(file);
  } else if (file.type.startsWith("image/") || IMAGE_EXT.test(file.name)) {
    if (mode !== "image") setMode("image");
    uploadImage(file);
  } else {
    showToast("Это не изображение и не видео.", "error");
  }
}

function bindDrops() {
  let dragDepth = 0;
  document.addEventListener("dragenter", (event) => {
    event.preventDefault();
    dragDepth += 1;
    const zone = activeDropzone();
    if (zone) zone.classList.add("dragover");
  });
  document.addEventListener("dragover", (event) => {
    event.preventDefault();
  });
  document.addEventListener("dragleave", (event) => {
    event.preventDefault();
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0) {
      $("imageDropzone").classList.remove("dragover");
      $("videoDropzone").classList.remove("dragover");
    }
  });
  document.addEventListener("drop", (event) => {
    event.preventDefault();
    dragDepth = 0;
    $("imageDropzone").classList.remove("dragover");
    $("videoDropzone").classList.remove("dragover");
    const file = event.dataTransfer && event.dataTransfer.files[0];
    if (file) handleFile(file);
  });
  document.addEventListener("paste", (event) => {
    if (!event.clipboardData) return;
    for (const item of event.clipboardData.items) {
      if (item.type.startsWith("image/")) {
        const file = item.getAsFile();
        if (file) {
          handleFile(file);
          break;
        }
      }
    }
  });
}

/* ---------- bindings ---------- */

function bindControls() {
  for (const id of rangeIds) {
    const node = $(id);
    node.addEventListener("input", () => handleControlChange());
    node.addEventListener("change", () => handleControlChange(true));
  }
  for (const id of ["style", "color", "ramp", "dither", "invert"]) {
    $(id).addEventListener("change", () => handleControlChange(true));
  }
  $("tint").addEventListener("change", () => {
    if ($("tint").value !== "none" && Number($("tint_strength").value) === 0) {
      $("tint_strength").value = "0.8";
    }
    handleControlChange(true);
  });
  $("customRamp").addEventListener("input", () => handleControlChange());
  $("customRamp").addEventListener("change", () => handleControlChange(true));
  $("mirror").addEventListener("change", () => {
    if (webcam.running) scheduleWebcamTick(0);
  });
}

function bindPresets() {
  document.querySelectorAll("[data-preset]").forEach((button) => {
    button.addEventListener("click", () => applyPreset(button.dataset.preset));
  });
  $("reset").addEventListener("click", resetSettings);
}

function bindModes() {
  document.querySelectorAll("[data-mode]").forEach((button) => {
    button.addEventListener("click", () => setMode(button.dataset.mode));
  });
}

function bindPlayer() {
  $("playPause").addEventListener("click", toggleVideoPlayback);
  $("timeline").addEventListener("input", () => {
    seekVideo(Number($("timeline").value));
  });
  $("timeline").addEventListener("change", () => {
    seekVideo(Number($("timeline").value));
  });
  $("loop").addEventListener("change", () => {
    video.loop = $("loop").checked;
  });

  document.addEventListener("keydown", (event) => {
    if (mode !== "video" || !video.id) return;
    const tag = event.target.tagName;
    if (["INPUT", "SELECT", "TEXTAREA", "BUTTON"].includes(tag)) return;
    if (event.code === "Space") {
      event.preventDefault();
      toggleVideoPlayback();
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      seekVideo(video.time - 5);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      seekVideo(video.time + 5);
    }
  });
}

function bindWebcam() {
  $("webcamToggle").addEventListener("click", () => {
    if (webcam.running) stopWebcam();
    else startWebcam();
  });
}

function bindExports() {
  document.querySelectorAll("[data-export]").forEach((button) => {
    button.addEventListener("click", () => exportAs(button.dataset.export, button));
  });
}

function bindResize() {
  const shell = $("previewShell");
  let frameRequest = 0;
  const refit = () => {
    if (!view.cols || !view.rows) return;
    cancelAnimationFrame(frameRequest);
    frameRequest = requestAnimationFrame(() => {
      layoutPreview(view.cols, view.rows);
      drawPreview();
    });
  };
  if (typeof ResizeObserver === "undefined") {
    window.addEventListener("resize", refit);
  } else {
    new ResizeObserver(refit).observe(shell);
  }

  const app = document.querySelector(".app");
  const setFocusPreview = (on) => {
    app.classList.toggle("focus-preview", on);
    const button = $("expandPreview");
    button.setAttribute("aria-pressed", on ? "true" : "false");
    button.title = on ? "Вернуть панель настроек" : "Развернуть предпросмотр";
    button.setAttribute("aria-label", button.title);
    refit();
  };
  $("expandPreview").addEventListener("click", () => {
    setFocusPreview(!app.classList.contains("focus-preview"));
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && app.classList.contains("focus-preview")) {
      setFocusPreview(false);
    }
  });
}

function init() {
  syncUIFromState();
  updateLabels();
  updateAvailability();
  updateModeUI();
  refreshIdleStatus();
  bindControls();
  bindPresets();
  bindModes();
  bindPlayer();
  bindWebcam();
  bindExports();
  bindResize();
  bindDropzone($("imageDropzone"), $("imageInput"));
  bindDropzone($("videoDropzone"), $("videoInput"));
  bindDrops();

  $("changeImage").addEventListener("click", () => $("imageInput").click());
  $("changeVideo").addEventListener("click", () => $("videoInput").click());

  const stopCameraBeacon = () => {
    if (!webcam.running) return;
    const body = new Blob(["{}"], { type: "application/json" });
    if (navigator.sendBeacon) navigator.sendBeacon("/api/webcam/stop", body);
    else {
      fetch("/api/webcam/stop", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
        keepalive: true,
      }).catch(() => {});
    }
  };
  window.addEventListener("beforeunload", stopCameraBeacon);
  window.addEventListener("pagehide", stopCameraBeacon);
}

init();
