// A floating browser for the Holo Desk: look things up, see maps and play YouTube links inside JARVIS.
'use strict';
(() => {
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const wiki = (q) => (q ? `https://en.m.wikipedia.org/w/index.php?search=${encodeURIComponent(q)}` : 'https://en.m.wikipedia.org/wiki/Main_Page');

  // what was typed -> a page that can be shown here
  async function resolve(text, mode) {
    const typed = text.trim();
    const video = typed.match(/(?:youtu\.be\/|youtube\.com\/(?:watch\?v=|shorts\/|embed\/))([\w-]{11})/);
    if (video) return { url: `https://www.youtube-nocookie.com/embed/${video[1]}`, real: typed };
    if (mode === 'map') {
      const r = await fetch(`https://geocoding-api.open-meteo.com/v1/search?count=1&name=${encodeURIComponent(typed)}`).then((x) => x.json()).catch(() => ({}));
      const place = r.results?.[0];
      if (!place) return { problem: `I couldn't find ${typed} on the map. Try a city name.` };
      const { latitude: lat, longitude: lon } = place;
      const box = [lon - 0.12, lat - 0.07, lon + 0.12, lat + 0.07].join(',');
      return { url: `https://www.openstreetmap.org/export/embed.html?bbox=${box}&layer=mapnik&marker=${lat},${lon}`, real: `https://www.openstreetmap.org/#map=12/${lat}/${lon}`, title: place.name };
    }
    if (/^(https?:\/\/)?[\w-]+(\.[\w-]+)+(\/\S*)?$/i.test(typed)) {
      const url = new URL(/^https?:/i.test(typed) ? typed : `https://${typed}`);
      // never load this computer's own pages in here
      if (/^(localhost|127\.|0\.|192\.168\.|10\.|\[)/.test(url.hostname) || url.hostname === location.hostname) return { problem: 'I only open websites in here.' };
      return { url: url.href, real: url.href };
    }
    return { url: wiki(typed), real: `https://www.google.com/search?q=${encodeURIComponent(typed)}` };
  }

  Panels.add('browser', 'Holo browser', 760, (body, win) => {
    const start = window.holoBrowse || {};
    window.holoBrowse = null;
    let mode = start.mode || 'web', real = 'https://www.google.com';
    const form = el('form', 'browse-bar');
    const input = el('input');
    const go = el('button', '', 'Go');
    form.append(input, go);
    const frame = el('iframe', 'browse-view');
    // the page is boxed in: it can't touch JARVIS, your camera or your microphone
    frame.setAttribute('sandbox', 'allow-scripts allow-same-origin allow-forms allow-popups');
    frame.setAttribute('referrerpolicy', 'strict-origin-when-cross-origin');
    const note = el('p', 'meta');
    const tabs = el('div', 'pop-row');
    const press = (label, run) => { const b = el('button', '', label); b.type = 'button'; b.addEventListener('click', () => { Sfx.play('click'); run(); }); return b; };
    async function open(text) {
      input.value = text;
      const page = await resolve(text, mode);
      if (page.problem) { note.textContent = page.problem; return; }
      real = page.real;
      frame.src = page.url;
      note.textContent = mode === 'map' ? 'Drag the map with your mouse.' : 'Blank page? That site refuses to be shown inside other apps. Press "Open for real".';
    }
    const setMode = (next, hint, first) => {
      mode = next;
      input.placeholder = hint;
      if (first !== undefined) open(first);
    };
    tabs.append(
      press('Wikipedia', () => setMode('web', 'Search Wikipedia, or type a website', '')),
      press('Map', () => setMode('map', 'Type a city', 'New York')),
      press('YouTube link', () => { setMode('web', 'Paste a YouTube link here'); input.value = ''; input.focus(); }),
      press('Open for real', () => window.open(real, '_blank', 'noopener')),
      press('Bigger', () => win.classList.toggle('wide')),
    );
    form.addEventListener('submit', (e) => { e.preventDefault(); open(input.value); });
    body.append(form, frame, tabs, note);
    input.placeholder = mode === 'map' ? 'Type a city' : 'Search Wikipedia, or type a website';
    open(start.query ?? (mode === 'map' ? 'New York' : ''));
  });

  window.browseTo = (query, mode = 'web') => { window.holoBrowse = { query, mode }; Panels.show({ type: 'browser' }); };

  // two more buttons on the Holo Desk
  Holo.use({
    build(root) {
      const bar = root.querySelector('.powers');
      for (const [label, mode, path] of [['Browser', 'web', 'M12 3a9 9 0 100 18 9 9 0 000-18zM3 12h18M12 3c4 4 4 14 0 18M12 3c-4 4-4 14 0 18'], ['Maps', 'map', 'M12 21s7-6 7-12a7 7 0 10-14 0c0 6 7 12 7 12zM12 7a2.500 2.500 0 100 5 2.500 2.500 0 000-5z']]) {
        const b = el('button');
        b.type = 'button';
        const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        svg.setAttribute('viewBox', '0 0 24 24');
        const line = document.createElementNS('http://www.w3.org/2000/svg', 'path');
        line.setAttribute('d', path);
        svg.append(line);
        b.append(svg, el('span', '', label));
        b.addEventListener('click', () => { Sfx.play('click'); window.browseTo(undefined, mode); });
        bar?.prepend(b);
      }
    },
    hands() {}, draw() {}, leave() {},
  });
})();
