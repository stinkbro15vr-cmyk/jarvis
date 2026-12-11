// All the moving pictures: background network, the reactor core, the globe and the sleep ring.
'use strict';
const Scene = (() => {
  const TAU = Math.PI * 2;
  const COLORS = { idle: [63, 216, 255], listening: [120, 255, 230], thinking: [255, 184, 77], speaking: [90, 226, 255] };
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let state = 'idle', level = 0, target = [63, 216, 255], color = [63, 216, 255];
  let spin = 0, last = performance.now(), levelSource = () => 0, spectrumSource = () => null;
  const bursts = [];
  const $ = (id) => document.getElementById(id);
  const rgba = (a) => `rgba(${color[0] | 0},${color[1] | 0},${color[2] | 0},${a})`;

  // Size a canvas to its box, sharp on high-resolution screens
  function fit(canvas) {
    const ratio = document.body.classList.contains('lite') ? 1 : Math.min(devicePixelRatio || 1, 2);
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return null;
    if (canvas.width !== Math.round(w * ratio) || canvas.height !== Math.round(h * ratio)) {
      canvas.width = Math.round(w * ratio);
      canvas.height = Math.round(h * ratio);
    }
    const ctx = canvas.getContext('2d');
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, w, h);
    return { ctx, w, h };
  }

  // falling data streams at the edges
  const GLYPHS = '01ΞΛΔΣΨ<>/#+=';
  const rain = Array.from({ length: 26 }, (_, i) => ({ side: i % 2, lane: Math.floor(i / 2), y: Math.random(), v: .00004 + Math.random() * .00009, text: '' }));
  function streams(ctx, w, h, dt) {
    ctx.font = '12px monospace';
    for (const s of rain) {
      s.y += s.v * dt;
      if (s.y > 1.3 || !s.text) { if (s.text) s.y = -.2; s.text = Array.from({ length: 14 }, () => GLYPHS[Math.random() * GLYPHS.length | 0]).join(''); }
      if (Math.random() < .03) s.text = GLYPHS[Math.random() * GLYPHS.length | 0] + s.text.slice(0, -1);
      const x = s.side ? w - 14 - s.lane * 17 : 6 + s.lane * 17;
      for (let k = 0; k < s.text.length; k++) {
        ctx.fillStyle = k === 13 ? 'rgba(220,250,255,.75)' : rgba(.025 + k * .018 * (1 - s.lane / 16));
        ctx.fillText(s.text[k], x, s.y * h + k * 14);
      }
    }
  }

  // ---------- background: kept empty, so the core has room to breathe
  function background() {
    fit($('bg')); // clears what the wake-up animation drew
  }

  // ---------- the core: a living sphere of light in 3D
  function arc(ctx, r, from, length, width, alpha) {
    ctx.strokeStyle = rgba(alpha); ctx.lineWidth = width;
    ctx.beginPath(); ctx.arc(0, 0, r, from, from + length); ctx.stroke();
  }
  const COUNT = 1500;
  const cloud = Array.from({ length: COUNT }, (_, i) => {
    const y = 1 - (i / (COUNT - 1)) * 2, r = Math.sqrt(1 - y * y), a = i * 2.399963;
    return { x: Math.cos(a) * r, y, z: Math.sin(a) * r, seed: Math.random() * TAU,
      from: { x: (Math.random() - .5) * 7, y: (Math.random() - .5) * 7, z: (Math.random() - .5) * 7 } };
  });
  let born = performance.now(), swirl = 0, wasState = 'idle';
  function orb(t) {
    const f = fit($('orb'));
    if (!f) return;
    const { ctx, w, h } = f;
    const R = Math.min(w, h - 26) * .47;
    if (R < 20) return;
    ctx.translate(w / 2, (h - 20) / 2);
    ctx.globalCompositeOperation = 'lighter';
    swirl += ((state === 'thinking' ? 1 : 0) - swirl) * .05;
    wasState = state;
    const spectrum = spectrumSource();

    const halo = ctx.createRadialGradient(0, 0, 0, 0, 0, R * 1.15);
    halo.addColorStop(0, rgba(.34 + level * .35)); halo.addColorStop(.32, rgba(.1 + level * .12)); halo.addColorStop(1, rgba(0));
    ctx.fillStyle = halo; ctx.beginPath(); ctx.arc(0, 0, R * 1.15, 0, TAU); ctx.fill();

    // one quiet ring with two arcs turning on it
    arc(ctx, R, 0, TAU, 1, .14);
    arc(ctx, R, spin * -.4, .9, 2, .75); arc(ctx, R, spin * -.4 + Math.PI, .9, 2, .75);

    // a single voice line, which moves when he listens or speaks
    ctx.strokeStyle = rgba(.4); ctx.lineWidth = 1.3;
    ctx.beginPath();
    for (let i = 0; i <= 120; i++) {
      const a = i / 120 * TAU, m = i <= 60 ? i : 120 - i;
      const voice = spectrum ? spectrum[2 + m] / 255 : state === 'listening' ? level * Math.abs(Math.sin(m * .7 + t * .01)) : 0;
      const r = R * .72 + Math.sin(a * 6 + t * .002) * R * (.004 + voice * .075) + voice * R * .09;
      ctx.lineTo(Math.cos(a - Math.PI / 2) * r, Math.sin(a - Math.PI / 2) * r);
    }
    ctx.stroke();

    // the particle sphere: gathers on wake, twists into a vortex while thinking, ripples when speaking
    const gather = Math.min(1, (t - born) / 1700), ease = 1 - (1 - gather) ** 3;
    const turnY = t * .00028 + spin * .25, tilt = .42 + Math.sin(t * .0004) * .18;
    const cy = Math.cos(turnY), sy = Math.sin(turnY), cx = Math.cos(tilt), sx = Math.sin(tilt);
    const size = R * .56;
    const drawn = [];
    const thin = document.body.classList.contains('lite') ? 6 : 1;
    for (let i = 0; i < COUNT; i += thin) {
      const p = cloud[i];
      const ripple = Math.sin(p.y * 7 + t * .004 + p.seed * .3) * (.025 + level * .22) + Math.sin(p.x * 5 - t * .0023) * (.02 + level * .12);
      let x = p.x * (1 + ripple), y = p.y * (1 + ripple), z = p.z * (1 + ripple);
      if (swirl > .01) {
        const twist = p.y * 3.2 * swirl + t * .002 * swirl, pinch = 1 - swirl * (.65 - Math.abs(p.y) * .8);
        const nx = (x * Math.cos(twist) - z * Math.sin(twist)) * pinch, nz = (x * Math.sin(twist) + z * Math.cos(twist)) * pinch;
        x = nx; z = nz;
      }
      x = p.from.x + (x - p.from.x) * ease; y = p.from.y + (y - p.from.y) * ease; z = p.from.z + (z - p.from.z) * ease;
      const rx = x * cy - z * sy, rz = x * sy + z * cy;
      const ry = y * cx - rz * sx, depth = y * sx + rz * cx;
      const scale = 3 / (3 - depth);
      const px = rx * size * scale, py = ry * size * scale, front = (depth + 1.3) / 2.6;
      const dot = Math.max(.6, scale * (i % 23 === 0 ? 2.6 : 1.15) * (R / 260));
      ctx.fillStyle = i % 23 === 0 ? `rgba(235,253,255,${Math.max(0, front)})` : rgba(Math.max(0, .12 + front * .75));
      ctx.fillRect(px - dot / 2, py - dot / 2, dot, dot);
      if (i % 11 === 0) drawn.push([px, py, front]);
    }
    // heart
    const beat = R * (.1 + level * .12 + .008 * Math.sin(t * .004));
    const heart = ctx.createRadialGradient(0, 0, 0, 0, 0, beat * 2.2);
    heart.addColorStop(0, 'rgba(255,255,255,.95)'); heart.addColorStop(.3, rgba(.65)); heart.addColorStop(1, rgba(0));
    ctx.fillStyle = heart; ctx.beginPath(); ctx.arc(0, 0, beat * 2.2, 0, TAU); ctx.fill();
    for (let i = bursts.length - 1; i >= 0; i--) {
      const age = (t - bursts[i]) / 1100;
      if (age >= 1) bursts.splice(i, 1);
      else if (age >= 0) arc(ctx, R * (.2 + age * 1.5), 0, TAU, 10 * (1 - age) + 1, 1 - age);
    }
    ctx.globalCompositeOperation = 'source-over';
    ctx.fillStyle = '#f2fdff'; ctx.font = `700 ${Math.max(10, R * .082)}px Orbitron, sans-serif`;
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.shadowColor = 'rgba(0,20,35,1)'; ctx.shadowBlur = 18;
    ctx.fillText('J A R V I S', 0, 1); ctx.fillText('J A R V I S', 0, 1);
    ctx.shadowBlur = 0;
  }

  // ---------- the globe
  const points = Array.from({ length: 900 }, (_, i) => {
    const y = 1 - (i / 899) * 2, r = Math.sqrt(1 - y * y), a = i * 2.399963;
    // clumps that read as land
    const land = Math.sin(a * 0 + y * 5.2 + Math.cos(a) * 2.4) + Math.sin(Math.sin(a) * 4.1 - y * 3) > .35;
    return { x: Math.cos(a) * r, y, z: Math.sin(a) * r, land };
  });
  function globe(t) {
    const f = fit($('globe'));
    if (!f) return;
    const { ctx, w, h } = f;
    const R = Math.min(w, h) * .42;
    if (R < 15) return;
    ctx.translate(w / 2, h / 2);
    const turn = t * .00022, tilt = .38;
    const place = (p) => {
      const x = p.x * Math.cos(turn) - p.z * Math.sin(turn), z = p.x * Math.sin(turn) + p.z * Math.cos(turn);
      return { x, y: p.y * Math.cos(tilt) - z * Math.sin(tilt), z: p.y * Math.sin(tilt) + z * Math.cos(tilt) };
    };
    const glow = ctx.createRadialGradient(0, 0, R * .3, 0, 0, R * 1.25);
    glow.addColorStop(0, rgba(.14)); glow.addColorStop(.75, rgba(.06)); glow.addColorStop(1, rgba(0));
    ctx.fillStyle = glow; ctx.beginPath(); ctx.arc(0, 0, R * 1.25, 0, TAU); ctx.fill();
    for (const p of points) {
      const q = place(p), front = (q.z + 1) / 2;
      ctx.fillStyle = rgba(p.land ? .18 + front * .82 : .04 + front * .16);
      ctx.fillRect(q.x * R - 1, q.y * R - 1, p.land ? 2.2 : 1.4, p.land ? 2.2 : 1.4);
    }
    // signals leaping between places on the globe
    for (let k = 0; k < (document.body.classList.contains('lite') ? 1 : 5); k++) {
      const progress = (t * .00038 + k * .37) % 1.4;
      const seed = Math.floor(t * .00038 / 1.4 + k * .37 / 1.4);
      const a = points[(k * 173 + seed * 59) % points.length], b = points[(k * 397 + seed * 131 + 211) % points.length];
      ctx.beginPath();
      let head = null;
      for (let i = 0; i <= 24; i++) {
        const u = i / 24 * Math.min(1, progress);
        const mix = { x: a.x + (b.x - a.x) * u, y: a.y + (b.y - a.y) * u, z: a.z + (b.z - a.z) * u };
        const length = Math.hypot(mix.x, mix.y, mix.z) || 1, lift = 1 + Math.sin(u * Math.PI) * .32;
        const q = place({ x: mix.x / length * lift, y: mix.y / length * lift, z: mix.z / length * lift });
        ctx.lineTo(q.x * R, q.y * R);
        head = q;
      }
      ctx.strokeStyle = rgba(.75 * Math.min(1, (1.4 - progress) * 2.5)); ctx.lineWidth = 1.3; ctx.stroke();
      ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(head.x * R, head.y * R, 2.2, 0, TAU); ctx.fill();
    }
    arc(ctx, R * 1.02, 0, TAU, 1, .35);
    for (let i = 0; i < 2; i++) {
      ctx.save(); ctx.rotate(i ? .55 : -.4); ctx.strokeStyle = rgba(.4); ctx.lineWidth = 1;
      ctx.beginPath(); ctx.ellipse(0, 0, R * 1.18, R * (.3 + i * .12), 0, 0, TAU); ctx.stroke();
      const a = t * .0011 * (i ? -1 : 1);
      ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(Math.cos(a) * R * 1.18, Math.sin(a) * R * (.3 + i * .12), 2.4, 0, TAU); ctx.fill();
      ctx.restore();
    }
  }

  // ---------- sleep mode: JARVIS's brain, a turning web of light with sparks running along it
  const nerves = (() => {
    let seed = 7;
    const luck = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    const nodes = Array.from({ length: 340 }, (_, i) => {
      const y = 1 - i / 339 * 2, r = Math.sqrt(1 - y * y), a = i * 2.39996, k = .55 + luck() * .5;
      return { x: Math.cos(a) * r * k, y: y * k, z: Math.sin(a) * r * k };
    });
    const links = [];
    nodes.forEach((a, i) => {
      for (let j = i + 1, n = 0; j < nodes.length && n < 4; j++) {
        const b = nodes[j];
        if (Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z) < .32) { links.push([i, j]); n++; }
      }
    });
    return { nodes, links };
  })();
  let dozed = 0, seen = -1e9;
  function sleeping(t) {
    const f = fit($('sleepOrb'));
    if (!f) return;
    const { ctx, w, h } = f;
    const lite = document.body.classList.contains('lite');
    if (t - seen > 600) dozed = t; // just fell asleep: it gathers itself together
    seen = t;
    const arrive = 1 - (1 - Math.min(1, (t - dozed) / 1400)) ** 3;
    const R = Math.min(w * .31, h * .235) * (.6 + .4 * arrive);
    ctx.translate(w / 2, h * .41);
    ctx.globalCompositeOperation = 'lighter';
    ctx.globalAlpha = arrive;
    web(ctx, R, t * .00028, .14, t, lite);
  }
  // the brain itself, drawn around the middle of wherever the page has been moved to
  function web(ctx, R, turn, tilt, t, lite) {
    const k = R / 150;
    const halo = ctx.createRadialGradient(0, 0, 0, 0, 0, R * 1.65);
    halo.addColorStop(0, 'rgba(40,150,255,.4)'); halo.addColorStop(.5, 'rgba(15,100,220,.09)'); halo.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = halo; ctx.beginPath(); ctx.arc(0, 0, R * 1.65, 0, TAU); ctx.fill();

    const c = Math.cos(turn), s = Math.sin(turn);
    const at = nerves.nodes.map((p) => {
      const x = p.x * c - p.z * s, z = p.x * s + p.z * c, near = 1 + z * .18;
      return { x: x * R * near, y: (p.y * Math.cos(tilt) + z * Math.sin(tilt)) * R * near, d: (z + 1.1) / 2.2 };
    });
    // the web, drawn in a few batches from back to front brightness
    const depths = [[], [], [], [], []];
    for (let n = 0; n < nerves.links.length; n += lite ? 2 : 1) {
      const [i, j] = nerves.links[n];
      depths[Math.min(4, Math.max(0, (at[i].d * 5) | 0))].push([at[i], at[j]]);
    }
    ctx.lineWidth = Math.max(.7, k * .8);
    depths.forEach((group, level) => {
      ctx.strokeStyle = `rgba(55,165,255,${(.08 + level * .1).toFixed(2)})`;
      ctx.beginPath();
      for (const [p, q] of group) { ctx.moveTo(p.x, p.y); ctx.lineTo(q.x, q.y); }
      ctx.stroke();
    });
    for (const p of at) {
      ctx.fillStyle = `rgba(165,228,255,${(.2 + p.d * .8).toFixed(2)})`;
      const size = (1 + p.d * 2) * Math.max(.8, k);
      ctx.fillRect(p.x - size / 2, p.y - size / 2, size, size);
    }
    // sparks of thought running from point to point
    for (let n = 0; n < (lite ? 28 : 65); n++) {
      const beat = t / 900 + n * .37, along = beat % 1;
      const [i, j] = nerves.links[(n * 37 + (beat | 0) * 11) % nerves.links.length];
      const p = at[i], q = at[j];
      ctx.fillStyle = `rgba(232,250,255,${Math.sin(along * Math.PI).toFixed(2)})`;
      ctx.beginPath(); ctx.arc(p.x + (q.x - p.x) * along, p.y + (q.y - p.y) * along, 2.3 * Math.max(.8, k), 0, TAU); ctx.fill();
    }
    const heart = ctx.createRadialGradient(0, 0, 0, 0, 0, R * .3);
    heart.addColorStop(0, `rgba(225,247,255,${(.75 + Math.sin(t * .002) * .15).toFixed(2)})`); heart.addColorStop(.4, 'rgba(70,180,255,.35)'); heart.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = heart; ctx.beginPath(); ctx.arc(0, 0, R * .3, 0, TAU); ctx.fill();
    // rings sweeping round it at different tilts
    for (let n = 0; n < 3; n++) {
      ctx.save();
      ctx.rotate(n * 1.05 + t * .00007 * (n % 2 ? 1 : -1));
      ctx.scale(1, .28 + n * .07);
      const r = R * (1.17 + n * .08), from = t * .0006 + n;
      arc(ctx, r, from, 4.2, 1.6 * Math.max(1, k), .55);
      arc(ctx, r, from + 4.5, .7, 5.5 * Math.max(1, k), .4);
      ctx.restore();
    }
  }

  // wake-up: light streaks rush into the core, then hexagons blast outward
  const streaks = [];
  let waveAt = -1e9;
  function warp() {
    waveAt = performance.now();
    born = waveAt; // the core rebuilds itself from scattered light
    for (let i = 0; i < 170; i++) streaks.push({ a: Math.random() * TAU, d: .55 + Math.random() * .7, v: .55 + Math.random() * .9, born: waveAt + Math.random() * 350 });
  }
  function surge(t, dt) {
    if (!streaks.length && t - waveAt > 1800) return;
    const ctx = $('bg').getContext('2d');
    const w = $('bg').clientWidth, h = $('bg').clientHeight, reach = Math.hypot(w, h) / 2;
    ctx.save();
    ctx.translate(w / 2, h * .43);
    ctx.globalCompositeOperation = 'lighter';
    for (let i = streaks.length - 1; i >= 0; i--) {
      const s = streaks[i];
      if (t < s.born) continue;
      s.d -= s.v * dt * .0012 * (1.4 - s.d * .5);
      if (s.d < .06) { streaks.splice(i, 1); continue; }
      const from = s.d * reach, to = from + 25 + (1 - s.d) * 90;
      ctx.strokeStyle = rgba(.25 + (1 - s.d) * .7); ctx.lineWidth = 1 + (1 - s.d) * 2;
      ctx.beginPath(); ctx.moveTo(Math.cos(s.a) * from, Math.sin(s.a) * from); ctx.lineTo(Math.cos(s.a) * to, Math.sin(s.a) * to); ctx.stroke();
    }
    for (let k = 0; k < 4; k++) {
      const age = (t - waveAt - 550 - k * 140) / 1000;
      if (age <= 0 || age >= 1) continue;
      const r = reach * (1 - (1 - age) ** 3);
      ctx.strokeStyle = rgba((1 - age) * .75); ctx.lineWidth = 7 * (1 - age) + 1;
      ctx.beginPath();
      for (let i = 0; i <= 6; i++) { const a = i * TAU / 6 + k * .26 + age; ctx.lineTo(Math.cos(a) * r, Math.sin(a) * r); }
      ctx.stroke();
    }
    ctx.restore();
  }

  function frame(t) {
    // Holo Desktop covers all of this, so don't spend the computer drawing it
    if (document.body.classList.contains('holo')) { last = t; requestAnimationFrame(frame); return; }
    // asleep he only needs about 20 pictures a second, which leaves your games alone
    if (!$('sleep').hidden && t - last < (document.body.classList.contains('lite') ? 48 : 30)) { requestAnimationFrame(frame); return; }
    // calm moments are drawn at half speed, which is much easier on the computer
    if (state === 'idle' && t - waveAt > 2500 && t - last < 30) { requestAnimationFrame(frame); return; }
    if (document.body.classList.contains('lite')) {
      // busy moments get 20 pictures a second, calm ones 8, and almost none while you're in another window
      // (the sleep screen keeps the quicker pace so its rings turn smoothly)
      const gap = !document.hasFocus() ? 500 : state === 'idle' && t - waveAt > 2500 && $('sleep').hidden ? 66 : 45;
      if (t - last < gap) { setTimeout(() => requestAnimationFrame(frame), Math.max(0, gap - (t - last) - 8)); return; }
    }
    const dt = Math.min(50, t - last);
    last = t;
    level += (levelSource() - level) * .35;
    target = COLORS[state];
    color = color.map((c, i) => c + (target[i] - c) * .08);
    spin += dt * .001 * (state === 'thinking' ? 3.2 : state === 'listening' ? 1.8 : 1 + level * 2);
    const fresh = window.CoreView?.main; // the new core draws itself (core.js)
    if (!$('sleep').hidden) { if (!fresh) sleeping(t); }
    else { background(t, dt); surge(t, dt); if (!fresh) orb(t); globe(t); }
    if (!still) requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
  if (still) setInterval(() => requestAnimationFrame(frame), 500);

  return {
    setState: (s) => { state = s; },
    tint: (rgb) => { COLORS.idle = rgb; COLORS.speaking = rgb.map((c) => Math.min(255, c + 27)); },
    brain: (ctx, x, y, R, turn, tilt, lite) => { ctx.save(); ctx.translate(x, y); web(ctx, R, turn, tilt, performance.now(), lite); ctx.restore(); },
    burst: () => { const now = performance.now(); bursts.push(now, now + 160, now + 340); warp(); },
    listenTo: (levelFn, spectrumFn) => { levelSource = levelFn; spectrumSource = spectrumFn; },
  };
})();
