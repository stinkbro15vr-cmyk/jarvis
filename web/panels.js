// Movable holographic pop-ups: music, email, phone, websites, talking, weather and more.
'use strict';
const Panels = (() => {
  let top = 40;
  let state = {};
  let lastSong = '';
  const open = new Map();
  const shown = new Map(); // what each pop-up was made from, so it can move to its own window
  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  };
  const button = (label, action) => {
    const b = el('button', '', label);
    b.type = 'button';
    b.addEventListener('click', () => { Sfx.play('click'); action(b); });
    return b;
  };
  const action = (body) => fetch('/api/action', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    .then((r) => r.json()).catch(() => ({}));

  function drag(win, handle) {
    handle.addEventListener('pointerdown', (e) => {
      if (e.target.closest('button')) return;
      const box = win.getBoundingClientRect();
      const dx = e.clientX - box.left, dy = e.clientY - box.top;
      handle.setPointerCapture(e.pointerId);
      const move = (m) => place(win, m.clientX - dx, m.clientY - dy);
      const up = (u) => {
        handle.removeEventListener('pointermove', move);
        handle.removeEventListener('pointerup', up);
        // let go outside the window: it becomes a window of its own, right there
        // (in full screen there is no "outside", so letting go right at a side or the bottom counts too)
        const outside = u.clientX <= 12 || u.clientY < 0 || u.clientX >= innerWidth - 12 || u.clientY >= innerHeight - 12;
        const kind = win.dataset.kind;
        if (outside && !document.body.classList.contains('popped')) window.popOut?.(kind, u.screenX - dx, u.screenY - dy);
      };
      handle.addEventListener('pointermove', move);
      handle.addEventListener('pointerup', up);
    });
    win.addEventListener('pointerdown', () => { win.style.zIndex = ++top; });
  }
  function place(win, x, y) {
    win.style.left = Math.max(-win.offsetWidth / 2, Math.min(innerWidth - win.offsetWidth / 2, x)) + 'px';
    win.style.top = Math.max(0, Math.min(innerHeight - 40, y)) + 'px';
  }
  function close(kind) {
    const win = open.get(kind);
    if (!win) return;
    open.delete(kind);
    if (win.cleanup) win.cleanup();
    win.classList.add('closing');
    setTimeout(() => win.remove(), 380);
  }
  function frame(kind, title, width) {
    close(kind);
    const win = el('section', 'pop pop-' + kind);
    win.dataset.kind = kind;
    win.style.width = `min(${width}px, 94vw)`;
    win.style.zIndex = ++top;
    const bar = el('header', 'pop-bar');
    const away = button('⧉', () => window.popOut?.(kind));
    away.title = 'Move to its own window (or drag it off the screen)';
    bar.append(el('span', '', title), away, button('×', () => close(kind)));
    const body = el('div', 'pop-body');
    win.append(bar, body);
    document.body.append(win);
    // first one in the middle, the next ones either side of it, so they don't pile up
    const n = open.size;
    open.set(kind, win);
    const side = [0, -1, 1][n % 3] * Math.min(win.offsetWidth + 24, innerWidth / 3);
    const x = innerWidth / 2 - win.offsetWidth / 2 + side;
    // always open fully on screen
    place(win, Math.max(10, Math.min(innerWidth - win.offsetWidth - 10, x)), innerHeight * 0.13 + Math.floor(n / 3) * 60);
    drag(win, bar);
    Sfx.play('wake');
    return { win, body };
  }

  const kinds = {
    music(d) {
      lastSong = d.search || d.query;
      const { win, body } = frame('music', 'Now playing', 440);
      if (d.video && /^[\w-]{11}$/.test(d.video)) { // the whole song
        const screen = el('iframe', 'player');
        screen.allow = 'autoplay; encrypted-media; picture-in-picture; fullscreen';
        screen.referrerPolicy = 'strict-origin-when-cross-origin';
        const wait = d.at ? 0 : 2600; // let JARVIS say the name first
        const start = Math.max(0, Number(d.at) || 0);
        const load = setTimeout(() => {
          screen.src = `https://www.youtube-nocookie.com/embed/${d.video}?autoplay=1&enablejsapi=1&rel=0&playsinline=1&start=${start}`;
          win.started = performance.now() - start * 1000;
        }, wait);
        const tell = (func, args = []) => screen.contentWindow?.postMessage(JSON.stringify({ event: 'command', func, args }), '*');
        let playing = true;
        const toggle = button('Pause', () => win.control(playing ? 'pause' : 'play'));
        win.control = (what) => {
          if (what === 'stop') { close('music'); return; }
          playing = what === 'play';
          tell(playing ? 'playVideo' : 'pauseVideo');
          toggle.textContent = playing ? 'Pause' : 'Play';
        };
        win.volume = (v) => tell('setVolume', [v]);
        win.cleanup = () => { clearTimeout(load); window.songPlaying = false; };
        window.songPlaying = true;
        const row = el('div', 'pop-row');
        row.append(toggle, button('Open on YouTube', () => { win.control('pause'); window.open(`https://www.youtube.com/watch?v=${d.video}`, '_blank', 'noopener'); }),
          button('Spotify', () => { win.control('pause'); action({ action: 'spotify', query: d.search || d.query }); }));
        body.append(screen, el('h3', '', d.title), el('p', 'meta', [d.artist, d.album].filter(Boolean).join(' · ')), row);
        return;
      }
      const disc = el('div', 'disc');
      if (d.art) { const img = el('img'); img.src = d.art; img.alt = ''; disc.append(img); }
      const bars = el('div', 'eq');
      for (let i = 0; i < 28; i++) { const b = el('i'); b.style.animationDelay = `${-Math.random()}s`; bars.append(b); }
      body.append(disc, el('h3', '', d.title), el('p', 'meta', [d.artist, d.album].filter(Boolean).join(' · ')), bars);
      const row = el('div', 'pop-row');
      if (d.preview) {
        const audio = new Audio(d.preview);
        const play = button('Pause', () => (audio.paused ? audio.play() : audio.pause()));
        audio.onplay = () => { win.classList.add('playing'); play.textContent = 'Pause'; };
        audio.onpause = () => { win.classList.remove('playing'); play.textContent = 'Play preview'; };
        win.cleanup = () => audio.pause();
        win.audio = audio;
        audio.volume = 0.8;
        // give JARVIS a moment to say the name first
        setTimeout(() => { if (open.get('music') === win) audio.play().catch(() => audio.onpause()); }, 3200);
        row.append(play);
      }
      row.append(button('Open in Spotify', () => { if (win.audio) win.audio.pause(); action({ action: 'spotify', query: d.search || d.query }); }));
      body.append(row);
    },
    spotify_last() { if (lastSong) action({ action: 'spotify', query: lastSong }); },
    mail(d) {
      const { body } = frame('mail', d.messages.length ? `Inbox · ${d.total || d.messages.length} unread` : 'Inbox', 520);
      if (!d.messages.length) body.append(el('p', 'meta', 'Nothing unread. Enjoy the quiet.'));
      d.messages.forEach((m, i) => {
        const row = el('article', 'mail' + (m.alert ? ' alert-mail' : ''));
        row.style.animationDelay = i * 0.06 + 's';
        row.append(el('b', '', (m.alert ? '⚠ ' : '') + m.from), el('span', '', m.subject), el('small', '', `${m.address} · ${m.when}`));
        body.append(row);
      });
      body.append(el('p', 'meta', 'Read only. JARVIS never sends, deletes or opens links.'));
    },
    phone(d) {
      const { body } = frame('phone', 'Call', 320);
      body.append(el('div', 'avatar', d.name[0].toUpperCase()), el('h3', '', d.name));
      const row = el('div', 'pop-row');
      row.append(button('Call', () => action({ action: 'dial', name: d.name })), button('Cancel', () => close('phone')));
      body.append(row);
    },
    web(d) {
      const { body } = frame('web', 'Website · ' + d.topic, 900);
      const view = el('iframe');
      view.setAttribute('sandbox', 'allow-scripts'); // locked box: it can't reach JARVIS or your files
      view.srcdoc = d.html;
      const row = el('div', 'pop-row');
      row.append(button('Open in browser', () => action({ action: 'open_site', folder: d.folder })));
      body.append(view, row);
    },
    talk() {
      const { win, body } = frame('talk', 'Talk to JARVIS', 440);
      const orb = button('', () => (listening ? stopListening() : startListening()));
      orb.className = 'talk-orb';
      orb.setAttribute('aria-label', 'Hold a conversation');
      const history = el('div', 'talk-log');
      const form = el('form');
      const input = el('input');
      input.placeholder = 'Type here, or tap the orb';
      form.append(input);
      form.addEventListener('submit', (e) => { e.preventDefault(); send(input.value); input.value = ''; });
      const row = el('div', 'pop-row');
      for (const [label, say] of [['Brief me', 'brief me'], ['Inbox', 'check my email'], ['Weather', 'pull up weather'], ['System', 'pull up system']]) {
        row.append(button(label, () => send(say)));
      }
      body.append(orb, history, row, form);
      let seen = '';
      const mirror = setInterval(() => {
        orb.dataset.state = document.body.className.match(/state-(\w+)/)?.[1] || 'idle';
        for (const line of document.querySelectorAll('#log .line')) {
          const words = line.querySelector('.txt').textContent;
          const mine = line.classList.contains('you');
          const key = (mine ? 'You: ' : 'JARVIS: ') + words;
          if (!words || words === '. . .' || key === seen || /[ΞΛΔ#=]{1}.{0,2}$/.test(words)) continue;
          const last = history.lastElementChild;
          if (last && key.startsWith(last.textContent)) last.textContent = key;
          else if (![...history.children].slice(-2).some((c) => c.textContent.startsWith(key))) history.append(el('p', mine ? 'mine' : '', key));
          seen = key;
          history.scrollTop = history.scrollHeight;
        }
      }, 250);
      win.cleanup = () => clearInterval(mirror);
    },
    weather() {
      const { body } = frame('weather', 'Atmosphere', 360);
      const w = state.weather;
      if (!w) { body.append(el('p', '', 'Say "set my city to" and your city name.')); return; }
      body.append(el('div', 'temp', w.temp + '°'), el('h3', '', `${w.sky} · ${w.city}`),
        el('p', 'meta', `High ${w.high}° · Low ${w.low}° · Rain ${w.rain}% · Wind ${w.wind} mph`));
    },
    news() {
      const { body } = frame('news', 'Headlines', 520);
      (state.news || []).forEach((n, i) => { const p = el('p', 'headline', n); p.style.animationDelay = i * 0.07 + 's'; body.append(p); });
    },
    lists() {
      const { body } = frame('lists', 'Mission control', 380);
      body.append(el('h4', '', 'Mission list'));
      const missions = [...(state.reminders || []).map((r) => `${r.text} · ${r.when}`), ...(state.todos || [])];
      (missions.length ? missions : ['Nothing yet']).forEach((t) => body.append(el('p', 'headline', t)));
      body.append(el('h4', '', 'Timers'));
      (state.timers?.length ? state.timers.map((t) => `${t.label} · ${Math.ceil(t.left / 60)} min`) : ['None running'])
        .forEach((t) => body.append(el('p', 'headline', t)));
    },
    system() {
      const { win, body } = frame('system', 'System core', 360);
      const draw = () => {
        const s = state.system || {};
        body.replaceChildren(...[['Processor', s.cpu], ['Memory', s.ram], ['Graphics', s.gpu], ['Drive', s.disk]].map(([name, v]) => {
          const row = el('div', 'meter');
          const bar = el('i');
          bar.style.width = (v || 0) + '%';
          row.append(el('span', '', name), bar, el('b', '', v == null ? '--' : v + '%'));
          return row;
        }));
      };
      draw();
      const timer = setInterval(draw, 1500);
      win.cleanup = () => clearInterval(timer);
    },
    sounds() {
      const { body } = frame('sounds', 'Sounds', 470);
      body.append(el('p', 'meta', 'Press a name to hear it. Then choose what plays for each moment.'));
      fetch('/api/status').then((r) => r.json()).then((s) => {
        if (s.sounds) return;
        const get = button('Download sounds (about 1.6 MB from Mixkit)', async (b) => {
          b.disabled = true;
          b.textContent = 'Downloading...';
          const r = await action({ action: 'get_sounds' });
          if (r.ok) { await Sfx.reload(); b.textContent = 'Done. Press a name to hear it.'; Sfx.play('wake'); } else { b.disabled = false; b.textContent = 'Failed. Try again'; }
        });
        body.prepend(get);
      }).catch(() => {});
      const list = el('div', 'pop-row');
      Sfx.sounds.forEach((s) => list.append(button(s, () => Sfx.preview(s))));
      body.append(list);
      for (const [moment, label] of [['boot', 'Start-up'], ['alert', 'Timer and call ring'], ['listen', 'Listening'], ['send', 'Message sent'], ['sleep', 'Going to sleep'], ['click', 'Button press']]) {
        const row = el('label', 'sound-row', label);
        const choose = el('select');
        for (const [value, name] of [['', 'Normal'], ['none', 'Silent'], ...Sfx.sounds.map((s) => [s, s])]) {
          const o = el('option', '', name);
          o.value = value;
          choose.append(o);
        }
        choose.value = Sfx.picked(moment);
        choose.addEventListener('change', () => { Sfx.pick(moment, choose.value); Sfx.play(moment); });
        row.append(choose);
        body.append(row);
      }
    },
    memory(d) {
      const { body } = frame('memory', 'What I remember', 440);
      (d.facts?.length ? d.facts : ['Nothing yet. Say "remember that ..."']).forEach((f, i) => {
        const p = el('p', 'headline', f);
        p.style.animationDelay = i * 0.05 + 's';
        body.append(p);
      });
      body.append(el('p', 'meta', 'Saved on this computer. Say "forget everything" to wipe it.'));
    },
    findsong() {
      const { body } = frame('findsong', 'Find a song', 380);
      const form = el('form');
      const input = el('input');
      input.placeholder = 'Song or artist, then press Enter';
      form.append(input);
      form.addEventListener('submit', (e) => { e.preventDefault(); if (input.value.trim()) { close('findsong'); send(`play ${input.value.trim()}`); } });
      body.append(form);
      const row = el('div', 'pop-row');
      for (const song of ['Blinding Lights', 'Levitating', 'Yellow by Coldplay']) row.append(button(song, () => { close('findsong'); send(`play ${song}`); }));
      body.append(row);
      input.focus();
    },
    info(d) {
      const { body } = frame('info', d.title || 'JARVIS', 480);
      if (d.image) { const img = el('img', 'info-img'); img.src = d.image; img.alt = ''; body.append(img); }
      (d.lines || []).filter(Boolean).forEach((t) => body.append(el('p', 'headline', t)));
      if (d.link) { const row = el('div', 'pop-row'); row.append(button('Open', () => window.open(d.link, '_blank'))); body.append(row); }
    },
    plan(d) {
      const { body } = frame('plan', 'My plan', 480);
      d.steps.forEach((s) => body.append(el('p', 'headline', s)));
      const list = el('div', 'talk-log');
      d.details.forEach((x) => list.append(el('p', '', x)));
      if (d.details.length) body.append(list);
      const row = el('div', 'pop-row');
      row.append(button('Do it', () => { close('plan'); send('do it'); }), button('Cancel', () => { close('plan'); send('cancel the plan'); }));
      body.append(row, el('p', 'meta', 'Nothing changes until you press Do it. Moves can be undone.'));
    },
    video(d) {
      const { body } = frame('video', 'Video summary', 520);
      if (/^[\w-]{11}$/.test(d.id)) { const img = el('img', 'info-img'); img.src = `https://i.ytimg.com/vi/${d.id}/mqdefault.jpg`; img.alt = ''; body.append(img); }
      body.append(el('h3', '', d.title), el('p', 'meta', d.by));
      (d.lines || []).forEach((t, i) => { const p = el('p', 'headline', t); p.style.animationDelay = i * 0.12 + 's'; body.append(p); });
      const row = el('div', 'pop-row');
      row.append(button('Quiz me on it', () => send('quiz me on that video')),
        button('Watch it', () => window.open(`https://www.youtube.com/watch?v=${encodeURIComponent(d.id)}`, '_blank', 'noopener')));
      body.append(row, el('p', 'meta', 'Ask: "what did the video say about ..."'));
    },
    guard(d) {
      const { body } = frame('guard', 'While you were away', 460);
      d.alerts.slice().reverse().forEach((a) => {
        body.append(el('p', 'headline', `${a.time} · I ${a.what}`));
        if (a.picture && a.picture.startsWith('data:image/jpeg')) { const img = el('img', 'info-img'); img.src = a.picture; img.alt = ''; body.append(img); }
      });
      body.append(el('p', 'meta', 'These pictures aren’t saved. Close this and they’re gone.'));
    },
    camera() {
      const { win, body } = frame('camera', 'Mirror', 480);
      const video = el('video', 'mirror');
      video.autoplay = true;
      video.muted = true;
      video.playsInline = true;
      body.append(video);
      let stream = null;
      navigator.mediaDevices.getUserMedia({ video: true }).then((s) => {
        stream = s;
        if (open.get('camera') !== win) s.getTracks().forEach((t) => t.stop());
        else video.srcObject = s;
      }).catch(() => body.append(el('p', '', 'No camera found, or it is blocked.')));
      win.cleanup = () => stream && stream.getTracks().forEach((t) => t.stop());
    },
  };

  return {
    add(kind, title, width, build) {
      kinds[kind] = () => { const { win, body } = frame(kind, title, width); build(body, win, () => state); };
    },
    show(panel) {
      if (!panel) return;
      if (panel.type === 'none') { [...open.keys()].forEach(close); return; }
      if (panel.type === 'close') { close(panel.kind); return; }
      if (panel.type === 'earthfly') { window.earthTarget = panel.query; kinds.earth(panel); return; }
      if (panel.type === 'browse') { window.browseTo(panel.query, panel.mode); return; }
      if (kinds[panel.type]) { shown.set(panel.type, panel); kinds[panel.type](panel); }
    },
    update(data) { state = data; },
    closeAll() { [...open.keys()].forEach(close); },
    // quieten song previews while JARVIS talks
    duck(down) {
      const win = open.get('music');
      if (win?.audio) win.audio.volume = down ? 0.2 : 0.8;
      win?.volume?.(down ? 18 : 90);
    },
    // "pause the music": the pop-up if there is one, otherwise the computer's own media key
    music(what) {
      const win = open.get('music');
      if (win?.control) win.control(what);
      else if (win?.audio) { if (what === 'play') win.audio.play(); else win.audio.pause(); if (what === 'stop') close('music'); }
      else action({ action: 'media', what: 'play' });
    },
    custom(kind, show) { kinds[kind] = show; },
    frame,
    data: (kind) => shown.get(kind),
    win: (kind) => open.get(kind),
    action,
  };
})();
