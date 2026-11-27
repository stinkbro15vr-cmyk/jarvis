// Earth view: a real satellite globe you spin and zoom with your hands, and fly to any city.
'use strict';
(() => {
  const SIZE = 340;
  const TILES = 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/2';
  let texture = null, loading = null;
  const view = { lon: -80, lat: 25, zoom: 1, style: 0, spin: 0.15, target: null };
  const STYLES = ['Satellite', 'Hologram', 'Night'];

  // sixteen satellite tiles stitched into one picture of the world
  function load() {
    loading = loading || new Promise((resolve) => {
      const c = document.createElement('canvas');
      c.width = c.height = 1024;
      const g = c.getContext('2d', { willReadFrequently: true });
      let left = 16, good = 0;
      for (let y = 0; y < 4; y++) {
        for (let x = 0; x < 4; x++) {
          const img = new Image();
          img.crossOrigin = 'anonymous';
          const done = () => { if (!--left) { if (good > 8) texture = g.getImageData(0, 0, 1024, 1024).data; else loading = null; resolve(); } };
          img.onload = () => { g.drawImage(img, x * 256, y * 256); good++; done(); };
          img.onerror = done;
          img.src = `${TILES}/${y}/${x}`;
        }
      }
    });
    return loading;
  }

  function render(ctx, out) {
    const d = out.data, R = (SIZE / 2 - 2) * view.zoom, mid = SIZE / 2;
    const tilt = view.lat * Math.PI / 180, turn = view.lon * Math.PI / 180, ct = Math.cos(tilt), st = Math.sin(tilt);
    for (let py = 0; py < SIZE; py++) {
      const y = (mid - py) / R;
      for (let px = 0; px < SIZE; px++) {
        const i = (py * SIZE + px) * 4, x = (px - mid) / R, zz = 1 - x * x - y * y;
        if (zz < 0 || Math.hypot(px - mid, py - mid) > mid - 1) { d[i + 3] = 0; continue; }
        const z = Math.sqrt(zz), wy = y * ct + z * st, wz = z * ct - y * st;
        const lat = Math.asin(Math.max(-1, Math.min(1, wy))), lon = Math.atan2(x, wz) + turn;
        let r = 8, g = 40, b = 70;
        if (texture) {
          const u = (((lon / (Math.PI * 2) + 0.5) % 1) + 1) % 1;
          const v = Math.max(0, Math.min(1, 0.5 - Math.log(Math.tan(Math.PI / 4 + Math.max(-1.48, Math.min(1.48, lat)) / 2)) / (Math.PI * 2)));
          const k = (((v * 1023) | 0) * 1024 + ((u * 1023) | 0)) * 4;
          r = texture[k]; g = texture[k + 1]; b = texture[k + 2];
        }
        if (view.style === 1) { const l = (r + g + b) / 3; r = l * 0.25; g = l * 1.35 + 18; b = l * 1.6 + 35; }
        if (view.style === 2) { r *= 0.2; g *= 0.26; b = b * 0.5 + 14; }
        const grid = (Math.abs((lat * 57.3) % 15) < 0.35 || Math.abs((lon * 57.3) % 15) < 0.35) ? (view.style === 1 ? 90 : 28) : 0;
        const light = 0.35 + 0.65 * z, rim = (1 - z) ** 3 * 190;
        d[i] = r * light + rim * 0.25; d[i + 1] = g * light + rim * 0.75 + grid; d[i + 2] = b * light + rim + grid; d[i + 3] = 255;
      }
    }
    ctx.putImageData(out, 0, 0);
  }

  async function flyTo(name) {
    const r = await fetch(`https://geocoding-api.open-meteo.com/v1/search?count=1&name=${encodeURIComponent(name)}`).then((x) => x.json()).catch(() => ({}));
    const place = r.results?.[0];
    if (!place) return null;
    view.target = { lat: place.latitude, lon: place.longitude, zoom: 1.9, name: place.name };
    return place.name;
  }

  Panels.add('earth', 'Earth view', 420, (body, win) => {
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = SIZE;
    canvas.className = 'earth';
    const ctx = canvas.getContext('2d'), out = ctx.createImageData(SIZE, SIZE);
    const label = document.createElement('p');
    label.className = 'meta';
    label.textContent = 'Drag or pinch to spin. Scroll or the buttons to zoom.';
    const press = (text, run) => { const b = document.createElement('button'); b.type = 'button'; b.textContent = text; b.addEventListener('click', () => { Sfx.play('click'); run(); }); return b; };
    const row = document.createElement('div');
    row.className = 'pop-row';
    const style = press('View: Satellite', () => { view.style = (view.style + 1) % 3; style.textContent = 'View: ' + STYLES[view.style]; });
    style.textContent = 'View: ' + STYLES[view.style];
    row.append(press('Zoom −', () => { view.zoom = Math.max(0.7, view.zoom / 1.3); view.target = null; }), style, press('Zoom +', () => { view.zoom = Math.min(3.2, view.zoom * 1.3); view.target = null; }));
    const form = document.createElement('form'), input = document.createElement('input');
    input.placeholder = 'Fly to a city...';
    form.append(input);
    form.addEventListener('submit', async (e) => { e.preventDefault(); const found = await flyTo(input.value.trim()); label.textContent = found ? `Flying to ${found}` : 'I couldn’t find that place.'; input.value = ''; });
    body.append(canvas, row, form, label);
    let grab = null;
    const spin = (dx, dy) => { view.lon -= dx * 0.45 / view.zoom; view.lat = Math.max(-80, Math.min(80, view.lat + dy * 0.45 / view.zoom)); view.spin = 0; view.target = null; };
    canvas.addEventListener('pointerdown', (e) => { grab = e; canvas.setPointerCapture(e.pointerId); });
    canvas.addEventListener('pointermove', (e) => { if (grab) { spin(e.clientX - grab.clientX, e.clientY - grab.clientY); grab = e; } });
    canvas.addEventListener('pointerup', () => { grab = null; });
    canvas.addEventListener('wheel', (e) => { e.preventDefault(); view.zoom = Math.max(0.7, Math.min(3.2, view.zoom * (e.deltaY > 0 ? 0.92 : 1.09))); }, { passive: false });
    // a pinching hand over the globe spins it instead of moving the window
    win.spinWith = (x, y, dx, dy) => { const box = canvas.getBoundingClientRect(); if (x < box.left || x > box.right || y < box.top || y > box.bottom) return false; spin(dx, dy); return true; };
    let alive = true, last = 0;
    const frame = (t) => {
      if (!alive) return;
      requestAnimationFrame(frame);
      if (t - last < 45) return;
      last = t;
      if (view.target) {
        const turn = ((view.target.lon - view.lon + 540) % 360) - 180;
        view.lon += turn * 0.09;
        view.lat += (view.target.lat - view.lat) * 0.09;
        view.zoom += (view.target.zoom - view.zoom) * 0.07;
        if (Math.abs(turn) < 0.2) { label.textContent = view.target.name; view.target = null; }
      } else view.lon += view.spin;
      render(ctx, out);
    };
    requestAnimationFrame(frame);
    load().then(() => { if (!texture) label.textContent = 'Satellite pictures didn’t load, so this is the plain globe.'; });
    win.cleanup = () => { alive = false; };
    const credit = document.createElement('small');
    credit.className = 'meta';
    credit.textContent = 'Imagery: Esri, Maxar, Earthstar Geographics';
    body.append(credit);
    if (window.earthTarget) { flyTo(window.earthTarget); window.earthTarget = null; }
  });
})();
