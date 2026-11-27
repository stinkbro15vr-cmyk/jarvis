// Companion mode: a living holographic core that sits in a corner of your screen, moves with his voice
// and yours, and shows what he says. Say "companion mode", and "go big" to come back.
'use strict';
window.Companion = (() => {
  const TAU = Math.PI * 2;
  const WORDS = { idle: 'STANDING BY', listening: 'LISTENING', thinking: 'THINKING', speaking: 'SPEAKING' };
  const TINT = { idle: [80, 200, 255], listening: [70, 255, 195], thinking: [255, 184, 92], speaking: [110, 225, 255] };
  const dots = Array.from({ length: 620 }, (_, i) => {
    const y = 1 - (i / 619) * 2, r = Math.sqrt(1 - y * y), a = i * 2.399963;
    return { x: Math.cos(a) * r, y, z: Math.sin(a) * r, seed: (i * 7.31) % TAU };
  });
  let root = null, canvas = null, caption = null, status = null, back = null;
  let level = 0, spin = 0, last = 0, tint = [...TINT.idle];

  function said(text) {
    if (!caption || !text) return;
    caption.textContent = text;
    caption.classList.remove('fresh');
    void caption.offsetWidth;
    caption.classList.add('fresh');
  }
  function loudness() {
    analyser.getByteTimeDomainData(wave);
    let sum = 0;
    for (const v of wave) sum += ((v - 128) / 128) ** 2;
    return Math.min(1, Math.sqrt(sum / wave.length) * 4);
  }

  function draw() {
    if (!root) return;
    const lite = document.body.classList.contains('lite');
    const size = Math.max(220, Math.min(innerWidth - 20, innerHeight - 170));
    const sharp = Math.min(devicePixelRatio || 1, lite ? 1 : 2);
    if (canvas.width !== Math.round(size * sharp)) {
      canvas.width = canvas.height = Math.round(size * sharp);
      canvas.style.width = canvas.style.height = size + 'px';
    }
    const g = canvas.getContext('2d'), t = performance.now(), s = (size * sharp) / 360;
    const step = Math.min(.1, (t - last) / 1000 || .016);
    last = t;
    g.setTransform(s, 0, 0, s, 0, 0);
    g.clearRect(0, 0, 360, 360);
    g.globalCompositeOperation = 'lighter';
    g.lineCap = 'round';
    const mood = WORDS[state] ? state : 'idle';
    if (status.textContent !== WORDS[mood]) { status.textContent = WORDS[mood]; root.dataset.mood = mood; }
    tint = tint.map((v, i) => v + (TINT[mood][i] - v) * .08); // colours melt into each other
    const rgb = tint.map(Math.round).join(',');
    const wanted = mood === 'speaking' ? (analyser && !voice.paused ? loudness() : .3 + Math.abs(Math.sin(t / 120) * Math.sin(t / 310)) * .6)
      : mood === 'listening' ? Math.max(micLevel, .22 + Math.sin(t / 170) * .12) : mood === 'thinking' ? .25 : .07 + Math.sin(t / 1100) * .05;
    level += (wanted - level) * (wanted > level ? .45 : .15); // quick to rise, slow to fall
    spin += step * (mood === 'thinking' ? 2.2 : .35 + level * .9);

    const arc = (r, from, length, width, alpha) => {
      g.strokeStyle = `rgba(${rgb},${alpha})`; g.lineWidth = width; g.beginPath();
      g.arc(180, 180, r, from, from + length); g.stroke();
    };
    // soft light behind everything
    const halo = g.createRadialGradient(180, 180, 10, 180, 180, 178);
    halo.addColorStop(0, `rgba(${rgb},${.30 + level * .3})`); halo.addColorStop(.45, `rgba(${rgb},.08)`); halo.addColorStop(1, `rgba(${rgb},0)`);
    g.fillStyle = halo; g.fillRect(0, 0, 360, 360);
    // outer instrument rings
    arc(170, spin * .35, 1.5, 1.5, .8); arc(170, spin * .35 + Math.PI, 1.5, 1.5, .8);
    arc(163, -spin * .2, 4.2, .7, .35);
    for (let k = 0; k < 90; k++) arc(155, k / 90 * TAU - spin * .12, .004, k % 5 ? 3 : 8, k % 5 ? .3 : .75);
    // two ribbons of sound that ripple around the core
    for (const [base, turns, rate, alpha, width] of [[126, 5, 1, .95, 1.8], [134, 8, -1.4, .4, 1]]) {
      g.strokeStyle = `rgba(${rgb},${alpha})`; g.lineWidth = width; g.beginPath();
      for (let k = 0; k <= 180; k++) {
        const a = k / 180 * TAU;
        const swell = Math.sin(a * turns + t * .004 * rate) * Math.sin(a * (turns - 2) - t * .0027 * rate) * (3 + level * 20);
        const r = base + swell;
        if (k) g.lineTo(180 + Math.cos(a) * r, 180 + Math.sin(a) * r);
        else g.moveTo(180 + r, 180);
      }
      g.closePath(); g.stroke();
    }
    // the sphere of points: it breathes, and bursts outward as he talks
    const radius = 72 + level * 16, tilt = .45 + Math.sin(t / 5200) * .2;
    const cs = Math.cos(spin), sn = Math.sin(spin), ct = Math.cos(tilt), st = Math.sin(tilt);
    for (let n = 0; n < dots.length; n += lite ? 3 : 1) {
      const p = dots[n];
      const rx = p.x * cs - p.z * sn, rz = p.x * sn + p.z * cs;
      const ry = p.y * ct - rz * st, depth = p.y * st + rz * ct;
      const push = radius * (1 + level * .28 * Math.sin(p.seed * 3 + t * .006));
      const near = (depth + 1) / 2, d = .8 + near * 1.9;
      g.fillStyle = `rgba(${rgb},${.1 + near * .85})`;
      g.fillRect(180 + rx * push - d / 2, 180 + ry * push - d / 2, d, d);
    }
    // three orbits, each with a spark and its tail
    for (const [tiltAt, wide, high, rate] of [[-.5, 112, 34, 1.5], [.62, 106, 28, -1.1], [1.65, 100, 40, .8]]) {
      g.save(); g.translate(180, 180); g.rotate(tiltAt);
      g.strokeStyle = `rgba(${rgb},.22)`; g.lineWidth = .8; g.beginPath(); g.ellipse(0, 0, wide, high, 0, 0, TAU); g.stroke();
      for (let k = 0; k < 14; k++) {
        const a = spin * rate * 1.6 - k * .06 * Math.sign(rate);
        g.fillStyle = k ? `rgba(${rgb},${.5 * (1 - k / 14)})` : '#fff';
        g.beginPath(); g.arc(Math.cos(a) * wide, Math.sin(a) * high, k ? 2.2 * (1 - k / 16) : 3, 0, TAU); g.fill();
      }
      g.restore();
    }
    // reactor blocks and the heart
    for (let k = 0; k < 12; k++) arc(48, k / 12 * TAU + spin * .5, .3, 7, .22 + level * .55);
    arc(37, -spin * 1.3, 4.6, 1.5, .85);
    const heart = 20 + level * 22;
    const light = g.createRadialGradient(180, 180, 0, 180, 180, heart);
    light.addColorStop(0, 'rgba(255,255,255,1)'); light.addColorStop(.35, `rgba(${rgb},.95)`); light.addColorStop(1, `rgba(${rgb},0)`);
    g.fillStyle = light; g.beginPath(); g.arc(180, 180, heart, 0, TAU); g.fill();
    // a streak of light across the middle
    const streak = g.createLinearGradient(40, 0, 320, 0);
    streak.addColorStop(0, `rgba(${rgb},0)`); streak.addColorStop(.5, `rgba(230,250,255,${.25 + level * .6})`); streak.addColorStop(1, `rgba(${rgb},0)`);
    g.fillStyle = streak; g.fillRect(40, 179.2, 280, 1.6);
    g.globalCompositeOperation = 'source-over';
    setTimeout(() => requestAnimationFrame(draw), lite ? 45 : 16);
  }

  // shrink the window into the bottom corner, and put it back afterwards
  function place(small) {
    try {
      if (small) {
        back = { w: outerWidth, h: outerHeight, x: screenX, y: screenY };
        resizeTo(390, 560);
        moveTo(screen.availLeft + screen.availWidth - 400, screen.availTop + screen.availHeight - 570);
      } else if (back) {
        moveTo(back.x, back.y);
        resizeTo(back.w, back.h);
      }
    } catch {}
  }
  function show(on) {
    if (!on) {
      if (!root) return;
      root.remove(); root = null;
      document.body.classList.remove('companion');
      place(false);
      return;
    }
    if (root) return;
    Holo.stop();
    Panels.closeAll();
    const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text) n.textContent = text; return n; };
    root = el('div', 'companion-layer');
    canvas = el('canvas');
    canvas.title = 'Click to talk. Double-click to go big.';
    canvas.addEventListener('click', () => (listening ? stopListening() : startListening()));
    canvas.addEventListener('dblclick', () => show(false));
    status = el('div', 'companion-status');
    caption = el('p', 'companion-words', 'Say "Jarvis" any time, or click the core.');
    const big = el('button', '', 'Go big');
    big.type = 'button';
    big.addEventListener('click', () => show(false));
    root.append(el('div', 'companion-name', 'J.A.R.V.I.S.'), canvas, status, caption, big);
    document.body.append(root);
    document.body.classList.add('companion');
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    place(true);
    draw();
  }
  document.addEventListener('keydown', (e) => { if (e.code === 'Escape' && root) show(false); });
  return { show, said, get on() { return !!root; } };
})();
