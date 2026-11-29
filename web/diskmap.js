// The disk map: every folder drawn as a block as big as the room it takes, filling in while the drive is counted.
// Click a block to look inside. Nothing is deleted from here except old temp files, and only after asking twice.
'use strict';
(() => {
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
  const COLORS = ['86,186,255', '255,112,112', '255,184,77', '112,224,190', '176,138,255', '255,132,196', '150,214,96', '255,148,92', '104,214,235', '214,196,110'];
  const KIND = { Games: '176,138,255', Videos: '255,112,112', Pictures: '255,184,77', Music: '112,224,190', Programs: '86,186,255', Documents: '150,214,96', Zips: '255,132,196', Other: '140,160,180' };
  function words(n) {
    for (const [unit, step] of [['TB', 1024 ** 4], ['GB', 1024 ** 3], ['MB', 1024 ** 2], ['KB', 1024]]) {
      if (n >= step) return `${(n / step).toFixed(n / step >= 100 ? 0 : 1)} ${unit}`;
    }
    return `${n} B`;
  }

  // squares as near as can be: fill rows along the shorter side, biggest first
  function squarify(items, x, y, w, h) {
    const total = items.reduce((s, i) => s + i.size, 0);
    if (!total || w < 1 || h < 1) return [];
    const scale = (w * h) / total, out = [];
    let rest = items.map((i) => ({ item: i, area: i.size * scale }));
    const worst = (row, side) => {
      const sum = row.reduce((s, r) => s + r.area, 0);
      return Math.max(...row.map((r) => { const long = sum / side, short = r.area / long; return Math.max(long / short, short / long); }));
    };
    while (rest.length) {
      const side = Math.min(w, h);
      let n = 1;
      while (n < rest.length && worst(rest.slice(0, n + 1), side) <= worst(rest.slice(0, n), side)) n++;
      const row = rest.slice(0, n), thick = row.reduce((s, r) => s + r.area, 0) / side;
      let along = 0;
      for (const r of row) {
        const len = r.area / thick;
        out.push(w >= h ? { item: r.item, x, y: y + along, w: thick, h: len } : { item: r.item, x: x + along, y, w: len, h: thick });
        along += len;
      }
      if (w >= h) { x += thick; w -= thick; } else { y += thick; h -= thick; }
      rest = rest.slice(n);
    }
    return out;
  }

  Panels.custom('disk', () => {
    const { win, body } = Panels.frame('disk', 'Disk map', 1180);
    let at = '', data = null, timer = null, gone = false, asking = null, chosen = '', spoke = false, sawCounting = false, asked = 0;

    const head = el('div', 'dm-head');
    const where = el('div', 'dm-where'), live = el('span', 'dm-live', 'Counting'), stats = el('span', 'dm-stats');
    head.append(where, stats, live);
    const bar = el('div', 'dm-bar');
    const fill = el('i');
    bar.append(fill);
    const main = el('div', 'dm-main');
    const map = el('div', 'dm-map');
    const side = el('aside', 'dm-side');
    const ring = el('div', 'dm-ring'), ringText = el('div');
    const ringBig = el('b'), ringSmall = el('small');
    ringText.append(ringBig, ringSmall);
    ring.append(ringText);
    const room = el('p', 'dm-free');
    const types = el('div', 'dm-types'), largest = el('div', 'dm-largest');
    side.append(ring, room, el('h4', '', 'File types'), types, el('h4', '', 'Largest here'), largest);
    main.append(map, side);
    const tip = el('p', 'dm-tip', 'Reading…');
    const foot = el('div', 'dm-foot');
    const button = (label, run) => { const b = el('button', '', label); b.type = 'button'; b.addEventListener('click', () => { Sfx.play('click'); run(b); }); return b; };
    const back = button('‹ Back', () => go(at.split('/').slice(0, -1).join('/')));
    const open = button('Open folder', () => Panels.action({ action: 'disk_open', at: chosen || at }));
    const again = button('Count again', async () => { spoke = false; await Panels.action({ action: 'disk_scan' }); load(); });
    const clean = button('Clear temp files', async () => {
      if (!asking) { // once to ask, once to mean it
        clean.textContent = `Delete ${words(data.temp.size)} for good? Click again`;
        clean.classList.add('sure');
        asking = setTimeout(() => { asking = null; draw(); }, 6000);
        return;
      }
      clearTimeout(asking);
      asking = null;
      clean.disabled = true;
      clean.textContent = 'Clearing…';
      const done = await Panels.action({ action: 'disk_clear_temp' });
      if (done.reply) tip.textContent = done.reply;
      clean.disabled = false;
      load();
    });
    foot.append(back, open, again, clean);
    body.append(head, bar, main, tip, foot);

    const go = (next) => { at = next; chosen = ''; map.replaceChildren(); blocks.clear(); load(); };
    const blocks = new Map(); // kept between redraws so the blocks glide to their new sizes

    function place(box, r) {
      box.style.left = `${r.x}px`; box.style.top = `${r.y}px`;
      box.style.width = `${Math.max(0, r.w - 2)}px`; box.style.height = `${Math.max(0, r.h - 2)}px`;
    }
    function drawMap() {
      const W = map.clientWidth, H = map.clientHeight, keep = new Set();
      squarify(data.blocks, 0, 0, W, H).forEach((r, i) => {
        const b = r.item, key = b.name;
        let box = blocks.get(key);
        if (!box) {
          box = el('div', 'dm-block');
          box.append(el('span', 'dm-name'), el('div', 'dm-inner'));
          box.addEventListener('click', () => {
            const now = box.info;
            if (now.rest) return;
            const path = at ? `${at}/${now.name}` : now.name;
            Sfx.play('click');
            if (now.open) go(path);
            else { chosen = path; tip.textContent = `${now.name} · ${words(now.size)}. “Open folder” shows where it is.`; }
          });
          box.addEventListener('pointerenter', () => { tip.textContent = `${box.info.name} · ${words(box.info.size)}${box.info.open ? ' · click to look inside' : ''}`; });
          map.append(box);
          blocks.set(key, box);
          place(box, { x: r.x + r.w / 2, y: r.y + r.h / 2, w: 0, h: 0 });
          box.getBoundingClientRect();
        }
        keep.add(key);
        box.info = b;
        box.style.setProperty('--c', b.rest ? '120,140,160' : COLORS[i % COLORS.length]);
        box.classList.toggle('leaf', !b.open);
        place(box, r);
        box.firstChild.textContent = r.w > 56 && r.h > 22 ? `${b.name}${r.h > 38 ? `\n${words(b.size)}` : ''}` : '';
        const inner = box.lastChild;
        const pad = 4, label = r.h > 70 ? 38 : 4;
        inner.replaceChildren(...(r.w > 70 && r.h > 70 ? squarify(b.kids, 0, 0, r.w - 2 - pad * 2, r.h - 2 - label - pad).map((k) => {
          const small = el('i', '', k.w > 62 && k.h > 18 ? k.item.name : '');
          place(small, k);
          return small;
        }) : []));
        inner.style.top = `${label}px`;
      });
      for (const [key, box] of blocks) if (!keep.has(key)) { box.remove(); blocks.delete(key); }
    }

    function draw() {
      const d = data;
      where.textContent = d.path;
      stats.textContent = `${words(d.size)} · ${d.files.toLocaleString()} files · ${d.folders.toLocaleString()} folders`;
      live.textContent = d.done ? `Counted in ${d.seconds}s` : 'Counting';
      live.classList.toggle('done', d.done);
      fill.style.width = `${d.done ? 100 : Math.min(99, (d.counted / Math.max(1, d.used)) * 100)}%`;
      const used = Math.round((d.used / d.total) * 100);
      ring.style.setProperty('--p', used);
      ring.classList.toggle('full', used >= 90);
      ringBig.textContent = `${used}%`;
      ringSmall.textContent = 'full';
      room.textContent = `${words(d.free)} free of ${words(d.total)}`;
      const most = d.types.length ? d.types[0][1] : 1;
      types.replaceChildren(...d.types.slice(0, 6).map(([name, size]) => {
        const r = el('div', 'dm-type');
        r.style.setProperty('--c', KIND[name] || KIND.Other);
        const line = el('i');
        line.style.width = `${Math.max(3, (size / most) * 100)}%`;
        r.append(el('span', '', name), el('b', '', words(size)), line);
        return r;
      }));
      largest.replaceChildren(...d.largest.slice(0, 5).map((l) => {
        const r = button('', () => { const path = at ? `${at}/${l.name}` : l.name; if (l.file) { chosen = path; tip.textContent = `${l.name} · ${words(l.size)}`; } else go(path); });
        r.append(el('span', '', l.name), el('b', '', words(l.size)));
        return r;
      }));
      back.disabled = !at;
      if (!asking && !clean.disabled) {
        clean.hidden = !(d.temp && d.temp.count);
        clean.classList.remove('sure');
        if (!clean.hidden) clean.textContent = `Clear old temp files (${words(d.temp.size)})`;
      }
      if (tip.textContent === 'Reading…' || !d.done) tip.textContent = d.done ? 'Click a block to look inside it.' : d.now;
      drawMap();
    }

    async function load() {
      clearTimeout(timer);
      const ticket = ++asked;
      try {
        const r = await fetch(`/api/disk?at=${encodeURIComponent(at)}`, { headers: { 'X-Jarvis': '1' } });
        const next = await r.json();
        if (gone || ticket !== asked) return;
        data = next;
        draw();
        if (!data.done) sawCounting = true;
        else if (sawCounting && !spoke && data.summary) { // tell you once, when it finishes
          spoke = true;
          tip.textContent = data.summary;
          if (!busy && !listening && state === 'idle') { showExchange('', data.summary); tellBuddy(data.summary); speak(data.summary); }
        }
      } catch { if (!gone) tip.textContent = 'I can’t read the map right now.'; }
      if (!gone) timer = setTimeout(load, data && data.done ? 8000 : 900);
    }
    const resized = new ResizeObserver(() => { if (data) drawMap(); });
    resized.observe(map);
    win.cleanup = () => { gone = true; clearTimeout(timer); clearTimeout(asking); resized.disconnect(); };
    load();
  });
})();
