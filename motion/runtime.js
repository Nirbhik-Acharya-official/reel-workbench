// The scene coordinate system is 1080 × 1920. Every drawing is a pure function
// of the frame number so seeking and final export use exactly the same clock.
"use strict";

const styles = {
  paper:     ["#FCFCFA", "#101719", "#225CE2", "#E1EBFF", "#73787B", "#EC6548", "#12966C", "#FFFFFF"],
  studio:    ["#F3F0EA", "#191813", "#E85126", "#FFE3D5", "#676760", "#2360C6", "#13886D", "#FFFEFB"],
  blueprint: ["#071D39", "#F5F9FF", "#79C9FF", "#183B62", "#9FB7CF", "#FF926F", "#3DDAB3", "#102B4D"],
  punch:     ["#FFFADE", "#151312", "#6345EC", "#EAE2FF", "#695F5C", "#FF7746", "#048666", "#FFFFFF"],
  botanical: ["#172C28", "#F5F5E9", "#C4EB92", "#304F43", "#B3C5B9", "#FF9974", "#68CDAD", "#203A32"],
  violet:    ["#2D2445", "#FCF6FF", "#D7BCFF", "#493660", "#BDAEC7", "#FF9777", "#77E9C0", "#392C53"],
  clay:      ["#482B25", "#FFF4DF", "#FFBB91", "#714339", "#DABAB1", "#B6C9FF", "#91E4C4", "#5D332A"],
  midnight:  ["#142F49", "#F2F8FB", "#9FE0EC", "#254C65", "#B2BECC", "#FF9777", "#72D7B2", "#173854"],
};
let canvas, ctx, reel, theme, background, portrait, photo;
const programs = new Map();
const tau = Math.PI * 2;
const clamp = (value, min = 0, max = 1) => Math.min(max, Math.max(min, value));
const mix = (a, b, p) => a + (b - a) * p;
const progress = (t, start = 0, duration = 1) => clamp((t - start) / duration);
const ease = p => 1 - (1 - clamp(p)) ** 3;
const smooth = p => clamp(p) ** 2 * (3 - 2 * clamp(p));
const spring = (time, stiffness = 1) => {
  const t = Math.max(0, time * stiffness);
  return 1 - Math.exp(-10 * t) * (Math.cos(15 * t) + 0.28 * Math.sin(15 * t));
};

function register(name, draw) {
  if (programs.has(name) || typeof draw !== "function") throw Error("Invalid or repeated scene " + name);
  programs.set(name, draw);
}

function group(x, y, scale, angle, draw, opacity = 1) {
  if (scale < 0.0001 || opacity <= 0) return;
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(angle);
  ctx.scale(scale, scale);
  ctx.globalAlpha *= clamp(opacity);
  draw();
  ctx.restore();
}

function paint(fill, stroke, width) {
  if (fill) {
    ctx.fillStyle = fill;
    ctx.fill();
  }
  if (stroke && width > 0) {
    ctx.lineWidth = width;
    ctx.strokeStyle = stroke;
    ctx.stroke();
  }
}

function box(x, y, width, height, radius, fill, stroke, weight = 3) {
  ctx.beginPath();
  ctx.roundRect(x, y, width, height, radius);
  paint(fill, stroke, weight);
}

function oval(x, y, rx, ry, fill, stroke, width = 3) {
  ctx.beginPath();
  ctx.ellipse(x, y, Math.max(0, rx), Math.max(0, ry), 0, 0, tau);
  paint(fill, stroke, width);
}

function dot(x, y, radius, fill, stroke, width = 3) {
  oval(x, y, radius, radius, fill, stroke, width);
}

function line(points, color, width = 3, dash = []) {
  ctx.beginPath();
  ctx.setLineDash(dash);
  for (const [x, y] of points) ctx.lineTo(x, y);
  paint(null, color, width);
  ctx.setLineDash([]);
}

function shape(points, fill, stroke, weight = 3) {
  ctx.beginPath();
  for (const [x, y] of points) ctx.lineTo(x, y);
  ctx.closePath();
  paint(fill, stroke, weight);
}

function type(size, weight = 600, family = "Sans") {
  const font = family === "Serif" ? "italic 400" : String(weight);
  ctx.font = font + " " + size + "px " + family + ", sans-serif";
  ctx.letterSpacing = (family === "Sans" ? -size * 0.017 : 0) + "px";
}

function text(value, x, y, size, color, weight = 600, align = "center", family = "Sans", maxWidth = 920) {
  type(size, weight, family);
  ctx.textAlign = align;
  ctx.textBaseline = "middle";
  ctx.fillStyle = color;
  ctx.fillText(String(value), x, y, maxWidth);
}

function shadow(draw, blur = 25, dy = 10, color = "#142A521F") {
  ctx.save();
  ctx.shadowColor = color;
  ctx.shadowBlur = blur * canvas.width / 1080;
  ctx.shadowOffsetY = dy * canvas.width / 1080;
  draw();
  ctx.restore();
}

function pointer(x, y, size, press = 0) {
  group(x, y, size * (1 - 0.12 * press), -0.22, () => {
    shadow(() => shape([[0,0],[5,77],[26,59],[42,92],[59,84],[43,52],[72,49]],
      "#11181A", "#FFFFFF", 5), 8, 5);
  });
}

function arrow(x1, y1, x2, y2, color, width = 5) {
  const angle = Math.atan2(y2 - y1, x2 - x1);
  line([[x1, y1], [x2, y2]], color, width);
  group(x2, y2, width / 5, angle, () => line([[-20,-14],[0,0],[-20,14]], color, 5));
}

function star(x, y, radius, color, angle = 0) {
  group(x, y, radius, angle, () => {
    ctx.beginPath();
    ctx.moveTo(0, -1);
    ctx.quadraticCurveTo(0.09, -0.09, 1, 0);
    ctx.quadraticCurveTo(0.09, 0.09, 0, 1);
    ctx.quadraticCurveTo(-0.09, 0.09, -1, 0);
    ctx.quadraticCurveTo(-0.09, -0.09, 0, -1);
    ctx.fillStyle = color;
    ctx.fill();
  });
}

function burst(x, y, elapsed, color, radius = 90, count = 8) {
  const u = progress(elapsed, 0, 0.39);
  if (u <= 0 || u >= 1) return;
  group(x, y, 1, 0, () => {
    for (let i = 0; i < count; i++) {
      const angle = i * tau / count + 0.1;
      const inner = radius * (0.3 + 0.68 * ease(u));
      const outer = inner + 0.32 * radius * (1 - u);
      const c = Math.cos(angle), s = Math.sin(angle);
      line([[c * inner,s * inner],[c * outer,s * outer]], color, 7 * (1 - u));
    }
  }, 1 - u * u);
}

function fitPhoto(image, x, y, width, height, radius = 0, zoom = 1) {
  if (!image) return;
  const scale = zoom * Math.max(width / image.width, height / image.height);
  ctx.save();
  ctx.beginPath();
  ctx.roundRect(x, y, width, height, radius);
  ctx.clip();
  ctx.drawImage(image, x + (width - image.width * scale) / 2, y + (height - image.height * scale) / 2,
    image.width * scale, image.height * scale);
  ctx.restore();
}

function drawPaper() {
  const [paper, ink, accent, tint, muted, warm, good, white] = styles[reel.style];
  theme = {paper, ink, accent, tint, muted, warm, good, white, ...reel.colors};
  const base = new OffscreenCanvas(canvas.width, canvas.height);
  const paperCtx = base.getContext("2d");
  const scale = canvas.width / 1080;
  paperCtx.scale(scale, scale);
  paperCtx.fillStyle = theme.paper;
  paperCtx.fillRect(0, 0, 1080, 1920);
  paperCtx.fillStyle = theme.ink + "0B";
  if (reel.style === "punch") {
    for (let x = 0; x <= 1080; x += 48) {
      for (let y = 0; y <= 1920; y += 48) paperCtx.fillRect(x, y, 3, 3);
    }
  } else {
    const step = reel.style === "studio" ? 36 : 72;
    for (let x = 0; x <= 1080; x += step) paperCtx.fillRect(x, 0, 1.25, 1920);
    for (let y = 0; y <= 1920; y += step) paperCtx.fillRect(0, y, 1080, 1.25);
  }
  background = base;
}

function cleanWord(value) {
  return value.toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
}

function makePages(scene) {
  let tokens = [], pages = [], count = 0;
  const breaks = scene.breaks || [];
  const highlighted = (scene.emphasis || []).map(cleanWord);
  for (const [index, cue] of scene.words.entries()) {
    const emphasis = highlighted.includes(cleanWord(cue.text));
    const size = emphasis ? 88 : 72;
    const family = emphasis ? "Serif" : "Sans";
    type(size, 800, family);
    const width = ctx.measureText(cue.text).width;
    const token = {...cue, width, size, family, emphasis};
    if (tokens.length && (count + width > 1540 || tokens.length >= 8)) {
      pages.push(tokens);
      tokens = [];
      count = 0;
    }
    tokens.push(token);
    count += width + 17;
    if (breaks.includes(index + 1) || (!breaks.length && /[.!?]$/.test(cue.text))) {
      pages.push(tokens);
      tokens = [];
      count = 0;
    }
  }
  if (tokens.length) pages.push(tokens);
  for (const page of pages) {
    let rows = [page];
    const widthOf = row => row.reduce((sum, token) => sum + token.width + 17, -17);
    if (widthOf(page) > 860 && page.length > 1) {
      let split = 1, score = Infinity;
      for (let i = 1; i < page.length; i++) {
        const a = widthOf(page.slice(0,i)), b = widthOf(page.slice(i));
        if (Math.abs(a - b) < score) {
          split = i;
          score = Math.abs(a - b);
        }
      }
      rows = [page.slice(0, split), page.slice(split)];
    }
    const scale = Math.min(1, 886 / Math.max(...rows.map(widthOf)));
    for (const [i,row] of rows.entries()) {
      let x = 530 - widthOf(row) * scale / 2;
      for (const token of row) {
        token.x = x + token.width * scale / 2;
        token.row = i;
        token.y = 388 + (i - (rows.length - 1) / 2) * 88 * scale;
        token.scale = scale;
        x += (token.width + 17) * scale;
      }
    }
  }
  return pages;
}

function captions(scene, t) {
  const page = scene.pages.findLast(tokens => tokens[0].start <= t + 0.045) || scene.pages[0];
  const current = page.findLast(word => word.start <= t + 0.045) || page[0];
  const shifts = [0, 0];
  for (const word of page) {
    const first = page.find(token => token.row === word.row);
    if (word === first) continue;
    const hidden = 1 - ease(progress(t, word.start - .075, .115));
    shifts[word.row] += hidden * (word.width + 17) * word.scale / 2;
  }
  const second = page.find(token => token.row === 1);
  const drop = second ? (1 - ease(progress(t,second.start-.075,.115))) * 44 * second.scale : 0;
  for (const word of page) {
    const elapsed = t - word.start + 0.045;
    if (elapsed < 0 && word !== page[0]) continue;
    const active = word === current;
    const amount = word === page[0] ? 1 : ease(progress(elapsed, 0, 0.095));
    const color = word.emphasis ? theme.accent : active ? theme.ink : theme.muted;
    group(word.x + shifts[word.row], word.y + drop + (1 - amount) * 11, word.scale, 0, () => {
      text(word.text, 0, 0, word.size, color, active ? 820 : 460, "center", word.family, word.width + 6);
    }, amount);
  }
}

function coverTitle() {
  const words = reel.title.split(/\s+/);
  let rows = [], size;
  for (size = 144; size >= 48; size -= 4) {
    type(size, 860);
    rows = [""];
    for (const word of words) {
      const current = rows.at(-1);
      const next = current ? current + " " + word : word;
      if (current && ctx.measureText(next).width > 890) rows.push(word);
      else rows[rows.length - 1] = next;
    }
    if (rows.length * size <= 428 && rows.every(row => ctx.measureText(row).width <= 890)) break;
  }
  const start = 735 - (rows.length - 1) * size * 0.95;
  box(90, start - 115, 112, 10, 5, theme.accent);
  rows.forEach((row, i) => text(row, 86, start + i * size * 0.95, size,
    i === rows.length - 1 ? theme.accent : theme.ink, 860, "left", "Sans", 895));
}

async function loadBitmap(data) {
  if (!data) return null;
  const binary = atob(data);
  const bytes = Uint8Array.from(binary, c => c.charCodeAt(0));
  return createImageBitmap(new Blob([bytes]));
}

async function initialize(config) {
  reel = config;
  canvas = new OffscreenCanvas(config.width, config.width * 16 / 9);
  ctx = canvas.getContext("2d", {alpha: false});
  await Promise.all(config.fonts.map(async font => {
    const binary = Uint8Array.from(atob(font.file), c => c.charCodeAt(0));
    const face = new FontFace(font.name, binary, font.options);
    self.fonts.add(await face.load());
  }));
  portrait = await loadBitmap(reel.portrait);
  drawPaper();
  for (const scene of reel.scenes) {
    if (!programs.has(scene.art)) throw Error("Unknown drawing program: " + scene.art);
    scene.pages = makePages(scene);
  }
}

async function renderFrame(index, frame, cover, format, media) {
  const scene = reel.scenes[index];
  if (media !== undefined) {
    if (photo) photo.close();
    photo = await loadBitmap(media);
  }
  const t = frame / reel.fps;
  const duration = scene.frames / reel.fps;
  const p = t / duration;
  const time = (scene.offset + frame) / reel.fps;
  const at = (word, fallback = 0) => {
    const cue = typeof word === "number" ? scene.words[word] :
      scene.words.find(cue => cleanWord(cue.text) === cleanWord(word));
    return cue ? cue.start : fallback;
  };
  const amplitude = scene.levels[frame] || 0;
  const env = {scene, ctx, theme, t, p, time, frame, duration, index, at, amplitude, photo, cover};
  ctx.reset();
  ctx.drawImage(background, 0, 0);
  ctx.scale(canvas.width / 1080, canvas.width / 1080);
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  const enter = scene.transition === "cut" || cover ? 1 : ease(t / 0.32);
  const exit = scene.transition === "cut" || cover ? 0 : smooth(progress(t, duration - 0.15, 0.15));
  const stageY = cover ? 1205 : reel.presenter ? 955 : 1035;
  const size = cover ? 0.81 : reel.presenter ? 0.86 : 1;
  const shift = scene.transition === "slide" ? 900 * (1 - enter - exit) : 0;
  const zoom = scene.transition === "slide" ? 1 : 0.94 + enter * 0.06 - exit * 0.04;
  group(530 + shift, stageY + (1 - enter) * 45, size * zoom, 0,
    () => programs.get(scene.art)(env), (0.5 + enter * 0.5) * (1 - exit * 0.65));
  if (cover) coverTitle();
  else if (reel.captions) captions(scene, t);
  if (reel.presenter && !cover) drawPresenter(env, reel.presenter, portrait);
  if (reel.byline) text(reel.byline, 530, 1638, 25, theme.muted, 400, "center", "Mono", 805);
  const blob = await canvas.convertToBlob({type: format, quality: 0.96});
  return blob.arrayBuffer();
}

