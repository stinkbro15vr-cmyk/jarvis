// The JARVIS core: the helmet display from the Iron Man films, with a hologram gyroscope at its heart.
// Core.create(canvas, { mode: 'sleep' | 'core', lite }) returns a controller:
//   .state = 'idle' | 'listening' | 'thinking' | 'speaking' | 'game'
//   .voice, .mic (0..1), .spectrum (his voice, numbers 0..255), .data ({cpu, mem, gpu, disk, weather, next, log})
//   .boot() plays the power-up, .paused stops drawing, .stop() ends it.
'use strict';
const Core = (() => {
  const TAU = Math.PI * 2;
  const LOOK = {
    idle: { a: [120, 220, 255], hot: [232, 250, 255], warn: [255, 165, 70], speed: 1, label: 'STANDING BY' },
    listening: { a: [150, 238, 255], hot: [245, 254, 255], warn: [255, 165, 70], speed: 1.8, label: 'LISTENING' },
    thinking: { a: [125, 215, 255], hot: [255, 236, 210], warn: [255, 175, 70], speed: 3.2, label: 'PROCESSING' },
    speaking: { a: [120, 220, 255], hot: [236, 252, 255], warn: [255, 165, 70], speed: 1.4, label: 'SPEAKING' },
    game: { a: [170, 125, 255], hot: [236, 224, 255], warn: [255, 120, 200], speed: 0.45, label: 'GAME MODE' },
  };
  const SPHERE = [...Array(150)].map((_, i) => {
    const y = 1 - (i / 149) * 2, r = Math.sqrt(1 - y * y), th = i * 2.39996;
    return [Math.cos(th) * r, y, Math.sin(th) * r];
  });
  const font = (size, face, weight = 400) => `${weight} ${size}px ${face === 'mono' ? '"Share Tech Mono", ui-monospace, monospace' : '"Orbitron", "Rajdhani", system-ui, sans-serif'}`;
  const ease = (p) => (p <= 0 ? 0 : p >= 1 ? 1 : 1 - (1 - p) ** 3);
  const mix = (a, b, k) => a.map((v, i) => v + (b[i] - v) * k);
  function rot3([x, y, z], ax, ay, az) {
    let c = Math.cos(ax), s = Math.sin(ax);
    [y, z] = [y * c - z * s, y * s + z * c];
    c = Math.cos(ay); s = Math.sin(ay);
    [x, z] = [x * c + z * s, -x * s + z * c];
    c = Math.cos(az); s = Math.sin(az);
    return [x * c - y * s, x * s + y * c, z];
  }
  // scanlines as a pattern, drawn in one go
  const lines = document.createElement('canvas');
  lines.width = 2; lines.height = 3;
  { const l = lines.getContext('2d'); l.fillStyle = 'rgba(0,0,0,0.15)'; l.fillRect(0, 0, 2, 1); }

  function create(canvas, opts = {}) {
    const me = { state: 'idle', voice: 0, mic: 0, spectrum: null, data: {}, lite: !!opts.lite, mode: opts.mode || 'sleep', paused: false };
    const g = canvas.getContext('2d');
    const layer = document.createElement('canvas'), L = layer.getContext('2d');
    const soft = document.createElement('canvas'), S = soft.getContext('2d');
    const wide = document.createElement('canvas'), B = wide.getContext('2d');
    let W = 1, H = 1, dpr = 1, x = L, cx = 0, cy = 0, R = 100, u = 0.5, spin = 0, last = performance.now(), bootAt = -1e9;
    let col = [...LOOK.idle.a], hot = [...LOOK.idle.hot], warn = [...LOOK.idle.warn], speed = 1, energy = 0, level = 0.75, frame = 0;
    const view = { px: 0, py: 0, tx: 0, ty: 0, moved: -1e9 };
    const lock = { at: 0, a: 0, r: 0, label: '' };
    const motes = Array.from({ length: 46 }, () => ({ x: Math.random(), y: Math.random(), z: 0.2 + Math.random() * 0.8 }));
    let scan = null;
    const c = (rgb, a) => `rgba(${rgb[0] | 0},${rgb[1] | 0},${rgb[2] | 0},${Math.max(0, Math.min(1, a))})`;
    const onMove = (e) => { view.tx = e.clientX / innerWidth * 2 - 1; view.ty = e.clientY / innerHeight * 2 - 1; view.moved = performance.now(); };
    addEventListener('mousemove', onMove);

    function fit() {
      const box = canvas.getBoundingClientRect();
      W = Math.max(1, box.width); H = Math.max(1, box.height);
      // sharp, but never more than about 3 million dots (the big screen is 3440 wide)
      dpr = Math.min(me.lite ? 1 : 2, devicePixelRatio || 1, Math.sqrt(3.2e6 / (W * H)));
      canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
      layer.width = canvas.width; layer.height = canvas.height;
      soft.width = Math.max(1, canvas.width >> 1); soft.height = Math.max(1, canvas.height >> 1);
      wide.width = Math.max(1, canvas.width >> 2); wide.height = Math.max(1, canvas.height >> 2);
      scan = null;
    }
    // how far the power-up has got for a part that starts at `start` seconds
    const grow = (start, len = 0.55) => ease(((performance.now() - bootAt) / 1000 - start) / len);

    // a flat part of the display, leaning back a little and drifting with the mouse: deeper parts move less
    function plane(depth) {
      const lean = (me.mode === 'sleep' ? 0.3 : 0.16) + view.py * 0.08;
      x.setTransform(dpr, 0, dpr * view.px * 0.06 * depth, dpr * Math.cos(lean), dpr * (cx + view.px * depth * 18), dpr * (cy + view.py * depth * 12));
    }
    function flat(depth) { x.setTransform(dpr, 0, 0, dpr, dpr * (cx + view.px * depth * 18), dpr * (cy + view.py * depth * 12)); }
    function ring(r, a, w = 1, rgb = col) { x.beginPath(); x.arc(0, 0, Math.max(0, r), 0, TAU); x.lineWidth = w; x.strokeStyle = c(rgb, a); x.stroke(); }
    function arc(r, a0, a1, w, a, rgb = col) { if (a1 <= a0 || r <= 0) return; x.beginPath(); x.arc(0, 0, r, a0, a1); x.lineWidth = w; x.strokeStyle = c(rgb, a); x.stroke(); }
    function spoke(a, r0, r1, w, al, rgb = col) {
      x.beginPath(); x.moveTo(Math.cos(a) * r0, Math.sin(a) * r0); x.lineTo(Math.cos(a) * r1, Math.sin(a) * r1);
      x.lineWidth = w; x.strokeStyle = c(rgb, al); x.stroke();
    }
    function capped(r, a0, a1, w, al, rgb = col) { arc(r, a0, a1, w, al, rgb); spoke(a0, r - 7 * u, r + 7 * u, 1, al, rgb); spoke(a1, r - 7 * u, r + 7 * u, 1, al, rgb); }
    function ticks(r, n, len, rot, al, every = 0, big = 0) {
      x.beginPath();
      for (let i = 0; i < n; i++) {
        const a = rot + i / n * TAU, l = every && i % every === 0 ? big : len;
        x.moveTo(Math.cos(a) * r, Math.sin(a) * r); x.lineTo(Math.cos(a) * (r - l), Math.sin(a) * (r - l));
      }
      x.lineWidth = 1; x.strokeStyle = c(col, al); x.stroke();
    }
    function text(s, px, py, size, a, align = 'center', face = 'mono', rgb = col, weight = 400) {
      x.font = font(size, face, weight); x.textAlign = align; x.textBaseline = 'middle'; x.fillStyle = c(rgb, a); x.fillText(s, px, py);
    }
    const small = (n) => Math.max(9, Math.round(n * u));

    // ---------------------------------------------------------------- the parts, from the back to the front
    function dial() {
      const p = grow(0, 0.8); if (!p) return;
      plane(0);
      const r = R * (0.9 + 0.1 * p), rot = -spin * 0.035;
      ticks(r, 180, 3 * u, rot, 0.28 * p, 5, 7 * u);
      ticks(r, 24, 12 * u, rot, 0.85 * p);
      if (!me.lite) {
        for (let i = 0; i < 24; i++) {
          x.save(); x.rotate(rot + i / 24 * TAU + Math.PI / 2);
          text(String(i * 15).padStart(3, '0'), 0, -r - 11 * u, small(9), 0.6 * p); x.restore();
        }
      }
      ring(r - 16 * u, 0.22 * p);
    }
    function heavy(t) {
      const p = grow(0.15, 0.9); if (!p) return;
      plane(0.3);
      const r = R - 27 * u, sp = spin * 0.11;
      [[0.2, 0.8], [1.45, 0.42], [2.6, 1.15], [4.35, 0.3], [5.0, 0.62]].forEach(([s, len], i) =>
        capped(r, s + sp, s + sp + len * p, (i === 3 ? 5 : 3.5) * u, 0.9, i === 3 ? warn : col));
      x.save(); x.setLineDash([2 * u, 5 * u]); x.lineDashOffset = spin * 18; ring(R - 38 * u, 0.45 * p); x.restore();
      if (me.state === 'thinking') { // a fast orange scan while he works it out
        const a = t * 4.2;
        arc(R - 33 * u, a, a + 0.9, 2.5 * u, 0.95, warn); arc(R - 33 * u, a + Math.PI, a + Math.PI + 0.5, 2.5 * u, 0.7, warn);
      }
    }
    function gauge(t) {
      const p = grow(0.3, 0.9); if (!p) return;
      plane(0.5);
      const r = R - 50 * u, n = 60;
      const want = me.state === 'listening' ? 0.35 + me.mic * 0.65 : me.state === 'speaking' ? 0.5 + me.voice * 0.5 : 0.72 + 0.08 * Math.sin(t * 0.6);
      level += (want - level) * 0.12;
      for (let i = 0; i < n && i / n <= p; i++) {
        const a0 = Math.PI * 0.75 + i * (Math.PI * 1.5 / n), on = i / n < level;
        arc(r, a0, a0 + Math.PI * 1.5 / n * 0.62, 7 * u, on ? 0.8 : 0.1, on && i > n * 0.88 ? warn : col);
      }
      const what = me.state === 'listening' ? 'MIC' : me.state === 'speaking' ? 'VOX' : 'PWR';
      text(`${what} ${Math.round(level * 100)}%`, -r * 0.74 - 10 * u, r * 0.74 + 14 * u, small(10), 0.75 * p, 'right');
      text((LOOK[me.state] || LOOK.idle).label, r * 0.74 + 10 * u, r * 0.74 + 14 * u, small(10), 0.75 * p, 'left');
    }
    function markers() {
      const p = grow(0.45); if (!p) return;
      plane(0.62);
      const r = R - 64 * u;
      ring(r, 0.3 * p);
      x.rotate(spin * 0.32);
      for (let k = 0; k < 4; k++) {
        x.rotate(Math.PI / 2);
        x.beginPath(); x.moveTo(0, -r + 1); x.lineTo(-5 * u, -r - 8 * u); x.lineTo(5 * u, -r - 8 * u); x.closePath();
        x.fillStyle = c(k === 0 ? warn : col, 0.9 * p); x.fill();
      }
    }
    function comet() {
      const p = grow(0.6); if (!p) return;
      plane(0.75);
      const r = R - 78 * u, a = spin * 1.15;
      ring(r, 0.16 * p);
      for (let k = 0; k < 36; k++) arc(r, a - (k + 1) * 0.022, a - k * 0.022, 2.4 * u, 0.95 * (1 - k / 36) * p, hot);
    }
    function voiceRing(t) {
      const p = grow(0.75); if (!p) return;
      plane(0.9);
      const r = R - 100 * u, n = me.lite ? 72 : 144, sp = me.spectrum;
      for (let i = 0; i < n; i++) {
        const a = i / n * TAU - Math.PI / 2;
        let lv;
        if (sp && sp.length && me.state === 'speaking') { // his real voice, mirrored left and right
          const m = i < n / 2 ? i : n - i;
          lv = (sp[Math.floor(m / (n / 2) * sp.length * 0.55)] || 0) / 255;
        } else lv = (0.5 + 0.5 * Math.sin(i * 0.83 + t * 8.5) * Math.sin(i * 0.27 - t * 3.7)) * (0.12 + 0.88 * energy);
        spoke(a, r, r + (2 + lv * 26) * u * p, 1.4 * u, (0.25 + 0.7 * lv) * p, lv > 0.7 ? hot : col);
      }
    }
    function gyro(t, size, al, p) { // the hologram heart: gyroscope rings round a ball of light
      flat(1.1);
      const yaw = spin * 0.35, cam = 3.2, proj = ([a, b, z]) => { const k = cam / (cam - z); return [a * size * k, b * size * k, z]; };
      [[0, 0, spin * 0.6, 1], [Math.PI / 2, spin * 0.45, 0, 0.9], [Math.PI / 3, -spin * 0.3, spin * 0.2, 0.8]].forEach(([ax, ay, az, s], ri) => {
        let prev = null;
        for (let i = 0; i <= 72; i++) {
          const a = i / 72 * TAU, q = proj(rot3(rot3([Math.cos(a) * s * p, Math.sin(a) * s * p, 0], ax, ay, az), 0.35, yaw, 0));
          if (prev) {
            const dep = (prev[2] + 1) / 2;
            x.beginPath(); x.moveTo(prev[0], prev[1]); x.lineTo(q[0], q[1]);
            x.lineWidth = (ri ? 1.2 : 1.8) * Math.max(1, u * 0.8); x.strokeStyle = c(ri === 2 ? warn : col, (0.15 + 0.8 * dep) * al); x.stroke();
          }
          prev = q;
        }
      });
      const swell = (0.34 + 0.05 * Math.sin(t * 2) + energy * 0.14) * p;
      for (const pt of SPHERE) {
        const q = proj(rot3([pt[0] * swell, pt[1] * swell, pt[2] * swell], 0.35, -yaw * 1.6, 0)), dep = (q[2] / Math.max(0.01, swell) + 1) / 2;
        x.fillStyle = c(col, (0.2 + 0.8 * dep) * al); x.beginPath(); x.arc(q[0], q[1], (0.6 + 1.4 * dep) * Math.max(1, u * 0.8), 0, TAU); x.fill();
      }
      const glowR = size * 0.5, gr = x.createRadialGradient(0, 0, 0, 0, 0, glowR);
      gr.addColorStop(0, c(hot, (0.7 + energy * 0.3) * al)); gr.addColorStop(0.4, c(col, 0.3 * al)); gr.addColorStop(1, c(col, 0));
      x.fillStyle = gr; x.beginPath(); x.arc(0, 0, glowR, 0, TAU); x.fill();
    }
    function centre(t) {
      const p = grow(0.9, 0.8); if (!p) return;
      plane(1);
      const r = R - 112 * u, d = new Date(), sec = d.getSeconds() + d.getMilliseconds() / 1000;
      ring(r, 0.12 * p);
      arc(r, -Math.PI / 2, -Math.PI / 2 + TAU * sec / 60, 1.6 * u, 0.85 * p, hot);
      if (me.mode !== 'sleep') {
        gyro(t, r * 0.95, 1, p);
        if (me.state === 'thinking' && me.caption) text(String(me.caption).toUpperCase().slice(0, 44), 0, R - 44 * u, small(10), 0.9, 'center', 'mono', hot);
        return;
      }
      gyro(t, r * 0.8, 0.3, p);
      flat(1.35);
      const hm = `${d.getHours() % 12 || 12}:${String(d.getMinutes()).padStart(2, '0')}`, size = Math.round(R * 0.27);
      text(hm, 0, -2 * u, size, 0.97 * p, 'center', 'orb', hot, 500);
      x.font = font(size, 'orb', 500);
      const w = x.measureText(hm).width;
      text(d.getHours() < 12 ? 'AM' : 'PM', w / 2 + 6 * u, -R * 0.07, small(11), 0.75 * p, 'left', 'orb');
      text('J . A . R . V . I . S .', 0, -R * 0.25, small(10), 0.75 * p, 'center', 'orb');
      text(d.toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' }).toUpperCase(), 0, R * 0.2, small(10), 0.6 * p);
    }
    function target(t) { // now and then it locks on to something, like the helmet does
      if (me.lite) return;
      if (t > lock.at + 5.5) {
        lock.at = t + 1.5 + Math.random() * 4; lock.a = Math.random() * TAU; lock.r = R * (0.5 + Math.random() * 0.38);
        lock.label = `${['TRACKING', 'SCAN', 'LOCK', 'SIG'][Math.floor(Math.random() * 4)]} ${Math.floor(Math.random() * 900 + 100)}`;
      }
      const age = t - lock.at; if (age < 0 || age > 2.6) return;
      plane(0.45);
      const px = Math.cos(lock.a) * lock.r, py = Math.sin(lock.a) * lock.r, close = ease(age / 0.5);
      const s = (28 - 16 * close) * u, k = 6 * u, fade = age > 2.1 ? 1 - (age - 2.1) / 0.5 : 1;
      x.beginPath();
      for (const [sx, sy] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
        x.moveTo(px + sx * s, py + sy * (s - k)); x.lineTo(px + sx * s, py + sy * s); x.lineTo(px + sx * (s - k), py + sy * s);
      }
      x.lineWidth = 1.2; x.strokeStyle = c(warn, 0.9 * fade); x.stroke();
      if (close > 0.95) text(lock.label, px + s + 6 * u, py, small(9), 0.85 * fade, 'left', 'mono', warn);
    }
    function panels() { // the sleep screen's edges: a few real numbers, nothing more
      const p = grow(1.2, 0.8); if (!p) return;
      x.setTransform(dpr, 0, 0, dpr, dpr * view.px * 4, dpr * view.py * 3);
      const m = Math.max(24, W * 0.03), top = Math.max(60, H * 0.12), s = Math.round(Math.max(10, Math.min(13, W * 0.008))), D = me.data || {};
      const bw = Math.max(110, Math.min(180, W * 0.08));
      text('SYSTEMS', m, top, s + 1, 0.85 * p, 'left', 'orb');
      [['CPU', D.cpu], ['MEMORY', D.mem], ['GPU', D.gpu], ['DISK', D.disk]].forEach(([name, val], i) => {
        const y = top + 26 + i * 26, v = typeof val === 'number' ? val : null;
        text(name, m, y, s - 1, 0.6 * p, 'left'); text(v === null ? '--' : `${Math.round(v)}%`, m + bw, y, s - 1, 0.85 * p, 'right');
        x.fillStyle = c(col, 0.12 * p); x.fillRect(m, y + 8, bw, 3);
        if (v !== null) { x.fillStyle = c(col, 0.75 * p); x.fillRect(m, y + 8, bw * Math.min(100, v) / 100, 3); }
      });
      const rx = W - m, info = [D.weather, D.next && `NEXT  ${D.next}`, ...(D.log || [])].filter(Boolean).slice(0, 6);
      text('STATUS', rx, top, s + 1, 0.85 * p, 'right', 'orb');
      info.forEach((ln, i) => text(String(ln).toUpperCase().slice(0, 36), rx, top + 26 + i * 22, s - 1, (i ? 0.7 : 0.9) * p, 'right'));
      x.beginPath();
      const b = 16, len = 28;
      for (const [px, py, dx, dy] of [[b, b, 1, 1], [W - b, b, -1, 1], [b, H - b, 1, -1], [W - b, H - b, -1, -1]]) {
        x.moveTo(px, py + dy * len); x.lineTo(px, py); x.lineTo(px + dx * len, py);
      }
      x.lineWidth = 1.2; x.strokeStyle = c(col, 0.5 * p); x.stroke();
    }
    function backdrop(dt) {
      g.setTransform(1, 0, 0, 1, 0, 0);
      const w = canvas.width, h = canvas.height, gr = g.createRadialGradient(w / 2, h * 0.47, 0, w / 2, h * 0.47, Math.max(w, h) * 0.7);
      gr.addColorStop(0, '#071c30'); gr.addColorStop(0.5, '#020b16'); gr.addColorStop(1, '#000306');
      g.fillStyle = gr; g.fillRect(0, 0, w, h);
      g.beginPath();
      const step = 34 * dpr;
      for (let a = ((view.px * 6 * dpr) % step + step) % step; a < w; a += step) { g.moveTo(a, 0); g.lineTo(a, h); }
      for (let b = ((view.py * 4 * dpr) % step + step) % step; b < h; b += step) { g.moveTo(0, b); g.lineTo(w, b); }
      g.lineWidth = 1; g.strokeStyle = c(col, 0.03); g.stroke();
      for (const m of motes) { // dust floating in the light
        m.y -= dt * 0.012 * m.z; if (m.y < -0.02) { m.y = 1.02; m.x = Math.random(); }
        g.fillStyle = c(col, 0.08 + 0.25 * m.z);
        g.beginPath(); g.arc((m.x * W + view.px * m.z * 30) * dpr, (m.y * H + view.py * m.z * 20) * dpr, (0.6 + m.z * 1.2) * dpr, 0, TAU); g.fill();
      }
    }
    function sheen(t) {
      g.setTransform(1, 0, 0, 1, 0, 0);
      if (!scan) scan = g.createPattern(lines, 'repeat');
      g.fillStyle = scan; g.fillRect(0, 0, canvas.width, canvas.height);
      const sy = ((t * 70) % (H + 160) - 80) * dpr, gr = g.createLinearGradient(0, sy - 60 * dpr, 0, sy);
      gr.addColorStop(0, c(col, 0)); gr.addColorStop(1, c(col, 0.045));
      g.fillStyle = gr; g.fillRect(0, sy - 60 * dpr, canvas.width, 60 * dpr);
    }

    function draw(now) {
      const dt = Math.min(0.05, (now - last) / 1000), t = now / 1000;
      last = now;
      const look = LOOK[me.state] || LOOK.idle, k = 1 - 0.02 ** dt;
      col = mix(col, look.a, k); hot = mix(hot, look.hot, k); warn = mix(warn, look.warn, k);
      speed += (look.speed - speed) * k;
      spin += dt * speed;
      const push = me.state === 'speaking' ? me.voice : me.state === 'listening' ? Math.max(me.mic, 0.25) : 0;
      energy += (push - energy) * Math.min(1, dt * 12);
      // follow the mouse; with the mouse still it drifts slowly by itself
      const still = now - view.moved > 4000;
      const tx = still ? Math.sin(t * 0.21) * 0.5 : view.tx, ty = still ? Math.sin(t * 0.17 + 1) * 0.35 : view.ty;
      view.px += (tx - view.px) * Math.min(1, dt * 2); view.py += (ty - view.py) * Math.min(1, dt * 2);
      cx = W / 2; cy = me.mode === 'sleep' ? H * 0.48 : H / 2;
      R = me.mode === 'sleep' ? Math.min(W * 0.3, H * 0.4) : Math.min(W, H) * 0.46;
      u = R / 200;
      x = L; x.setTransform(1, 0, 0, 1, 0, 0); x.clearRect(0, 0, layer.width, layer.height);
      dial(); heavy(t); gauge(t); markers(); comet(); voiceRing(t); target(t); centre(t);
      if (me.mode === 'sleep') panels();
      g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.globalCompositeOperation = 'source-over';
      if (me.mode === 'sleep') backdrop(dt); else g.clearRect(0, 0, canvas.width, canvas.height);
      g.drawImage(layer, 0, 0);
      if (!me.lite) { // the glow: the display again, blurred, added on top
        S.setTransform(1, 0, 0, 1, 0, 0); S.clearRect(0, 0, soft.width, soft.height); S.filter = 'blur(3px)'; S.drawImage(layer, 0, 0, soft.width, soft.height); S.filter = 'none';
        B.setTransform(1, 0, 0, 1, 0, 0); B.clearRect(0, 0, wide.width, wide.height); B.filter = 'blur(5px)'; B.drawImage(layer, 0, 0, wide.width, wide.height); B.filter = 'none';
        g.globalCompositeOperation = 'lighter';
        g.globalAlpha = 0.8; g.drawImage(soft, 0, 0, canvas.width, canvas.height);
        g.globalAlpha = 0.55 + energy * 0.4; g.drawImage(wide, 0, 0, canvas.width, canvas.height);
        g.globalAlpha = 1; g.globalCompositeOperation = 'source-over';
      }
      if (me.mode === 'sleep') sheen(t);
    }

    let raf = 0, skip = 0;
    function loop(now) {
      raf = requestAnimationFrame(loop);
      if (me.paused || document.hidden || !canvas.isConnected || !canvas.offsetParent) { last = now; return; }
      // calm or on the lighter computer: about 30 pictures a second is plenty
      if ((me.lite || (me.state === 'idle' && now - view.moved > 10000)) && (skip++ & 1)) return;
      draw(now);
    }
    fit();
    const watch = new ResizeObserver(fit);
    watch.observe(canvas);
    raf = requestAnimationFrame(loop);
    me.boot = () => { bootAt = performance.now(); };
    me.stop = () => { cancelAnimationFrame(raf); watch.disconnect(); removeEventListener('mousemove', onMove); };
    me.fit = fit;
    return me;
  }
  return { create, LOOK };
})();
