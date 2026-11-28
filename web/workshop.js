// The workshop hologram (a 3D model you can turn with the mouse or a pinch), message previews,
// and pop-ups that can be dragged right off the JARVIS window to live on their own.
'use strict';
(() => {
  const TAU = Math.PI * 2;
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const button = (label, run) => {
    const b = el('button', '', label);
    b.type = 'button';
    b.addEventListener('click', () => { Sfx.play('click'); run(); });
    return b;
  };

  // ---------------------------------------------------------------- 3D model: turn it, edit its parts, print it
  let angle = 0.7, tilt = 1.1, mode = 'turn';
  const ADD = ['cube', 'sphere', 'cylinder', 'cone', 'star', 'heart', 'ring', 'gear'];
  const edit = async (body) => {
    const r = await Panels.action({ action: 'model', ...body });
    if (r.ok && r.panel) Panels.show(r.panel);
  };
  Panels.custom('model', (d) => {
    const open = Panels.win('model');
    if (open?.update) { open.update(d); return; } // already on the desk: change it where it is
    const { win, body } = Panels.frame('model', `Workshop · ${d.name}`, 500);
    const canvas = el('canvas', 'workshop');
    canvas.width = 840; canvas.height = 560;
    const meta = el('p', 'meta');
    const confirm = el('div', 'print-confirm');
    confirm.append(el('b', '', 'SEND TO PRINTER?'), button('Print', () => send('yes, print it')), button('Cancel', () => send('cancel')));
    const modes = el('div', 'pop-row');
    const modeButtons = ['turn', 'move', 'size'].map((m) => {
      const b = button({ turn: 'Turn', move: 'Move part', size: 'Size part' }[m], () => setMode(m));
      b.dataset.mode = m;
      return b;
    });
    function setMode(next) {
      mode = next;
      modeButtons.forEach((b) => b.setAttribute('aria-pressed', b.dataset.mode === mode));
      canvas.dataset.mode = mode;
    }
    modes.append(...modeButtons, button('Next part', () => edit({ op: 'next' })), button('Delete', () => edit({ op: 'delete' })), button('Undo', () => edit({ op: 'undo' })));
    const adding = el('div', 'pop-row');
    adding.append(el('span', 'meta', 'Add:'), ...ADD.map((s) => button(s, () => send(`add a ${s} on top`))));
    const row = el('div', 'pop-row');
    row.append(button('Smaller', () => send('make it smaller')), button('Bigger', () => send('make it bigger')), button('Print it', () => send('print it')), button('Save', () => send('save the model')));
    body.append(canvas, confirm, meta, modes, adding, row);
    setMode(mode);
    let data, mid, fit, low, high, owner = [], shift = [0, 0, 0], grown = 1, born = performance.now();
    win.update = (next) => {
      const fresh = !data || data.name !== next.name;
      data = next; shift = [0, 0, 0]; grown = 1;
      if (fresh) born = performance.now();
      owner = data.groups.flatMap((n, i) => Array(n).fill(i));
      low = [1e9, 1e9, 1e9]; high = [-1e9, -1e9, -1e9];
      for (const t of data.tris) for (let i = 0; i < 9; i++) { low[i % 3] = Math.min(low[i % 3], t[i]); high[i % 3] = Math.max(high[i % 3], t[i]); }
      mid = low.map((v, i) => (v + high[i]) / 2);
      fit = 400 / Math.max(30, Math.hypot(high[0] - low[0], high[1] - low[1], high[2] - low[2]));
      const [w, dd, h] = data.size;
      meta.textContent = `${w} × ${dd} × ${h} mm · part ${data.sel + 1} of ${data.groups.length} · drag or pinch the hologram`;
      confirm.hidden = !data.confirm;
      win.querySelector('.pop-bar span').textContent = `Workshop · ${data.name}`;
    };
    win.update(d);
    // one drag (mouse or pinch) turns the view, moves the chosen part, or sizes it
    let held = false, last = null;
    const drag = (dx, dy) => {
      if (mode === 'turn') { angle += dx * 0.01; tilt = Math.max(0.2, Math.min(2.4, tilt + dy * 0.008)); return; }
      const perMm = fit * (canvas.getBoundingClientRect().width / canvas.width || 1);
      if (mode === 'move') {
        const across = dx / perMm, up = -dy / perMm;
        shift = [shift[0] + across * Math.cos(angle), shift[1] - across * Math.sin(angle), shift[2] + up];
      } else grown = Math.max(0.4, Math.min(2.5, grown * Math.exp(-dy * 0.006)));
    };
    const finish = () => {
      if (mode === 'move' && Math.hypot(...shift) > 0.5) edit({ op: 'move', dx: shift[0], dy: shift[1], dz: shift[2] });
      else if (mode === 'size' && Math.abs(grown - 1) > 0.03) edit({ op: 'size', factor: grown });
      else { shift = [0, 0, 0]; grown = 1; }
    };
    canvas.addEventListener('pointerdown', (e) => { held = true; last = e; canvas.setPointerCapture(e.pointerId); e.stopPropagation(); });
    canvas.addEventListener('pointermove', (e) => { if (held) { drag(e.clientX - last.clientX, e.clientY - last.clientY); last = e; } });
    canvas.addEventListener('pointerup', () => { if (held) { held = false; finish(); } });
    let pinching = false;
    win.spinWith = (x, y, dx, dy) => { // a pinch that starts on the hologram works on the model instead of moving the window
      const r = canvas.getBoundingClientRect();
      if (!pinching && (x < r.left || x > r.right || y < r.top || y > r.bottom)) return false;
      pinching = true;
      drag(dx, dy);
      return true;
    };
    win.pinchEnd = () => { if (pinching) { pinching = false; finish(); } };
    let live = true, frame = 0;
    function draw() {
      if (!live) return;
      const g = canvas.getContext('2d'), t = performance.now();
      if (!held && !pinching && mode === 'turn') angle += 0.005;
      const ca = Math.cos(angle), sa = Math.sin(angle), ct = Math.cos(tilt), st = Math.sin(tilt);
      const see = (x, y, z) => {
        const px = x - mid[0], py = y - mid[1], pz = z - mid[2];
        const rx = px * ca - py * sa, ry = px * sa + py * ca;
        return [420 + rx * fit, 290 - (pz * st + ry * ct) * fit, ry * st - pz * ct];
      };
      g.clearRect(0, 0, canvas.width, canvas.height);
      g.strokeStyle = 'rgba(90,215,255,.28)'; g.lineWidth = 1;
      const reach = Math.max(high[0] - low[0], high[1] - low[1]) * 0.75 + 8;
      for (let k = -5; k <= 5; k++) {
        for (const [a, b] of [[[k / 5, -1], [k / 5, 1]], [[-1, k / 5], [1, k / 5]]]) {
          const p = see(mid[0] + a[0] * reach, mid[1] + a[1] * reach, low[2]), q = see(mid[0] + b[0] * reach, mid[1] + b[1] * reach, low[2]);
          g.beginPath(); g.moveTo(p[0], p[1]); g.lineTo(q[0], q[1]); g.stroke();
        }
      }
      // the chosen part's middle, so a drag can be shown before it's saved
      const centre = [0, 0, 0]; let count = 0, base = 1e9;
      data.tris.forEach((v, i) => { if (owner[i] === data.sel) for (let k = 0; k < 9; k += 3) { centre[0] += v[k]; centre[1] += v[k + 1]; base = Math.min(base, v[k + 2]); count++; } });
      centre[0] /= count || 1; centre[1] /= count || 1; centre[2] = base;
      const many = data.groups.length > 1;
      const faces = data.tris.map((v, i) => {
        const mine = owner[i] === data.sel;
        const at = (k) => (mine ? see(...[0, 1, 2].map((j) => centre[j] + (v[k + j] - centre[j]) * grown + shift[j])) : see(v[k], v[k + 1], v[k + 2]));
        const a = at(0), b = at(3), c = at(6);
        return { a, b, c, deep: a[2] + b[2] + c[2], z: (v[2] + v[5] + v[8]) / 3, mine };
      }).sort((m, n) => n.deep - m.deep);
      const edge = low[2] + (high[2] - low[2]) * Math.min(1, (t - born) / 1100) + 0.01; // builds up from the bed, like a print
      for (const f of faces) {
        if (f.z > edge) continue;
        const ux = f.b[0] - f.a[0], uy = f.b[1] - f.a[1], uz = (f.b[2] - f.a[2]) * fit;
        const vx = f.c[0] - f.a[0], vy = f.c[1] - f.a[1], vz = (f.c[2] - f.a[2]) * fit;
        const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
        const light = Math.abs((-0.35 * nx - 0.55 * ny - 0.76 * nz) / (Math.hypot(nx, ny, nz) || 1));
        g.fillStyle = f.mine && many ? `rgb(${60 + light * 190}, ${55 + light * 150}, ${10 + light * 60})` : `rgb(${12 + light * 70}, ${60 + light * 170}, ${95 + light * 160})`;
        g.strokeStyle = 'rgba(170,240,255,.2)';
        g.beginPath(); g.moveTo(f.a[0], f.a[1]); g.lineTo(f.b[0], f.b[1]); g.lineTo(f.c[0], f.c[1]); g.closePath(); g.fill(); g.stroke();
      }
      g.strokeStyle = 'rgba(120,230,255,.55)'; g.lineWidth = 2;
      g.beginPath(); g.ellipse(420, 290, 300, 80, 0, t * 0.001, t * 0.001 + 1.6); g.stroke();
      frame = setTimeout(() => requestAnimationFrame(draw), document.body.classList.contains('lite') ? 70 : 33);
    }
    draw();
    win.cleanup = () => { live = false; clearTimeout(frame); };
  });

  // ---------------------------------------------------------------- three ideas to pick from
  Panels.custom('ideas', (d) => {
    const { body } = Panels.frame('ideas', 'Suggestions', 460);
    for (const idea of d.ideas) {
      const card = el('button', 'idea');
      card.type = 'button';
      card.append(el('b', '', idea.name), el('span', '', idea.why));
      card.addEventListener('click', () => { Sfx.play('click'); Panels.show({ type: 'close', kind: 'ideas' }); send(`tell me more about the idea: ${idea.name}`); });
      body.append(card);
    }
    const row = el('div', 'pop-row');
    row.append(button('Three more', () => send('give me three different ideas')));
    body.append(row);
  });

  // ---------------------------------------------------------------- a message waiting for "send it"
  Panels.custom('message', (d) => {
    const { body } = Panels.frame('message', 'Ready to send', 460);
    const row = el('div', 'pop-row');
    row.append(button('Send it', () => send('send it')), button('Cancel', () => send('cancel')));
    body.append(el('h3', '', d.title), el('p', 'meta', `To: ${d.to}`), el('p', 'message-body', d.body), row, el('p', 'meta', 'Nothing is sent until you say so.'));
  });

  // a small button on every pop-up, and dragging one off the window, both give it a window of its own
  window.popOut = (kind, x, y) => {
    if (kind === 'holo') return false; // the hologram table stays put
    const data = Panels.data(kind), win = Panels.win(kind);
    if (!data || !win) return false;
    const box = win.getBoundingClientRect();
    if (data.type === 'music' && win.started) data.at = Math.round((performance.now() - win.started) / 1000);
    localStorage.setItem(`jarvis.pop.${kind}`, JSON.stringify(data));
    const wide = Math.round(Math.max(360, box.width)), tall = Math.round(Math.max(300, box.height + 10));
    const left = Math.round(x ?? screenX + box.left + 40), top = Math.round(y ?? screenY + box.top + 40);
    const made = window.open(`/?app=1&pop=${kind}`, `jarvis-${kind}`, `popup=yes,width=${wide},height=${tall},left=${left},top=${top}`);
    if (!made) { toast('Your browser blocked the new window. Press the ⧉ button on the pop-up instead.'); return false; }
    Panels.show({ type: 'close', kind });
    return true;
  };

  // the new window: just that one pop-up, filling it
  const popped = new URLSearchParams(location.search).get('pop');
  if (popped && /^[a-z]+$/.test(popped)) {
    document.body.classList.add('popped');
    let data = null;
    try { data = JSON.parse(localStorage.getItem(`jarvis.pop.${popped}`)); } catch {}
    document.title = `JARVIS · ${popped}`;
    if (data) setTimeout(() => Panels.show(data), 300);
    else document.body.append(el('p', 'meta', 'That pop-up is gone. Close this window.'));
  }
})();
