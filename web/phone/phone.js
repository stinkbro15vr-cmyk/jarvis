// JARVIS on your phone: sign in once, then talk to him, hear him, and run your day.
'use strict';
(() => {
  const $ = (id) => document.getElementById(id);
  const all = (sel) => [...document.querySelectorAll(sel)];
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
  const PATHS = {
    home: 'M3 11.5 12 4l9 7.5M5.5 10v9.5h13V10', spark: 'M12 3l1.9 5.6L19.5 10.5l-5.6 1.9L12 18l-1.9-5.6L4.5 10.5l5.6-1.9zM19 16v4M17 18h4',
    cal: 'M4 6.5h16V20H4zM4 10.5h16M8 3.5v5M16 3.5v5', game: 'M7 8h10a5 5 0 0 1 0 10c-2 0-2.5-2-5-2s-3 2-5 2a5 5 0 0 1 0-10zM8 11v4M6 13h4M16 12.5h.01M18 14.5h.01',
    sun: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2.5v2.5M12 19v2.5M2.5 12H5M19 12h2.5M5.3 5.3 7 7M17 17l1.7 1.7M5.3 18.7 7 17M17 7l1.7-1.7',
    chat: 'M4 5h16v11H10l-5 4v-4H4z', mail: 'M3.5 6h17v12h-17zM4 7l8 6 8-6', screen: 'M3.5 5h17v11h-17zM9 20h6M12 16v4',
    send: 'M12 19V5M6 11l6-6 6 6', plus: 'M12 5v14M5 12h14', trash: 'M5 7h14M10 7V4.5h4V7M7 7l1 13h8l1-13',
    sound: 'M4 9.5h4L13 5v14l-5-4.5H4zM16.5 9a4 4 0 0 1 0 6M19 6.5a8 8 0 0 1 0 11', mute: 'M4 9.5h4L13 5v14l-5-4.5H4zM17 9.5l5 5M22 9.5l-5 5',
  };
  const icon = (name) => {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('class', 'i');
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', PATHS[name]);
    svg.append(path);
    return svg;
  };
  all('[data-icon]').forEach((n) => n.prepend(icon(n.dataset.icon)));
  all('[data-reactor]').forEach((n) => n.append($('reactorShape').content.cloneNode(true)));

  const get = (url) => fetch(url, { credentials: 'same-origin' });
  const post = (url, body) => fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), credentials: 'same-origin' });
  const signedOut = (r) => { if (r.status !== 401) return false; showLogin(); return true; };
  const mode = (m) => { document.body.dataset.mode = m; $('mode').textContent = { thinking: 'Thinking…', speaking: 'Speaking…' }[m] || 'Ready'; };

  // ---- his voice. One player, unlocked by your first tap, so the iPhone lets him talk after that.
  let voiceOn = localStorage.getItem('jarvis.voice') !== 'off';
  const player = new Audio();
  let unlocked = false;
  const SILENCE = 'data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA=';
  addEventListener('click', () => { if (unlocked) return; unlocked = true; player.src = SILENCE; player.play().catch(() => {}); }, { once: true, capture: true });
  async function say(text) {
    if (!voiceOn || !text) return;
    mode('speaking');
    try {
      const r = await post('/api/tts', { text: text.slice(0, 400) });
      if (!r.ok) throw new Error('no voice');
      const url = URL.createObjectURL(await r.blob());
      player.src = url;
      await player.play();
      await new Promise((done) => { player.onended = done; player.onpause = done; });
      URL.revokeObjectURL(url);
    } catch {
      if (voiceOn && 'speechSynthesis' in window) { // his own voice isn't available: the phone's instead
        const u = new SpeechSynthesisUtterance(text);
        u.lang = 'en-GB';
        speechSynthesis.speak(u);
        await new Promise((done) => { u.onend = done; u.onerror = done; });
      }
    }
    mode('idle');
  }
  function paintVoice() {
    all('.voice').forEach((b) => { b.replaceChildren(icon(voiceOn ? 'sound' : 'mute')); b.setAttribute('aria-pressed', String(voiceOn)); });
  }
  all('.voice').forEach((b) => b.addEventListener('click', () => {
    voiceOn = !voiceOn;
    localStorage.setItem('jarvis.voice', voiceOn ? 'on' : 'off');
    if (!voiceOn) { player.pause(); window.speechSynthesis?.cancel(); mode('idle'); }
    paintVoice();
  }));
  paintVoice();

  // ---- tabs
  function go(name) {
    all('.view').forEach((v) => { v.hidden = v.dataset.view !== name; });
    all('.tabs button').forEach((b) => b.classList.toggle('on', b.dataset.go === name));
    if (name === 'calendar') calendar();
    if (name === 'arcade') arcade();
    if (name === 'home') home();
    if (name === 'chat') $('feed').scrollTop = $('feed').scrollHeight;
  }
  all('[data-go]').forEach((b) => b.addEventListener('click', () => go(b.dataset.go)));
  $('talk').addEventListener('click', () => { go('chat'); $('text').focus(); });

  // ---- talking
  function bubble(text, cls) {
    $('empty')?.remove();
    const b = el('div', 'msg' + (cls ? ` ${cls}` : ''), text);
    $('feed').append(b);
    while ($('feed').children.length > 40) $('feed').firstChild.remove();
    $('feed').scrollTop = $('feed').scrollHeight;
    return b;
  }
  function jump(box, label, where) {
    const b = el('button', '', label);
    b.type = 'button';
    b.addEventListener('click', () => go(where));
    box.append(b);
  }
  async function ask(text) {
    text = text.trim();
    if (!text) return;
    go('chat');
    bubble(text, 'mine');
    mode('thinking');
    const wait = bubble('', 'dots');
    wait.append(el('i'), el('i'), el('i'));
    try {
      const r = await post('/api/chat', { text });
      wait.remove();
      if (signedOut(r)) return;
      const d = await r.json();
      const answer = bubble(d.reply || d.error || 'Done.');
      const p = d.panel;
      if (p?.type === 'calendar') jump(answer, 'Open calendar', 'calendar');
      if (p?.type === 'arcade') jump(answer, 'Open arcade', 'arcade');
      if (p?.type === 'texts') p.messages.slice(0, 8).forEach((m) => bubble(`${m.from} · ${m.at}\n${m.text}`, 'text'));
      if (p?.type === 'callscript') {
        const script = bubble(p.lines.join('

'), 'text');
        if (p.number) {
          const dial = el('a', 'jump', 'Call from this phone');
          dial.href = `tel:${p.number.replace(/[^\d+]/g, '')}`;
          script.append(dial);
        }
      }
      if (p?.type === 'jobreport') bubble(`${p.title}\n\n${p.text}`, 'text');
      if (d.elsewhere) bubble('Showing that on your computer.', 'note');
      $('feed').scrollTop = $('feed').scrollHeight;
      mode('idle');
      say(d.reply);
    } catch {
      wait.remove();
      bubble("I can't reach your computer. Check it's on, JARVIS is running, and you're on the same Wi-Fi.", 'note');
      mode('idle');
    }
  }
  $('ask').addEventListener('submit', (e) => { e.preventDefault(); const t = $('text').value; $('text').value = ''; ask(t); });
  all('[data-say]').forEach((b) => b.addEventListener('click', () => ask(b.dataset.say)));
  // busy and free change right here, without leaving home
  all('[data-quiet]').forEach((b) => b.addEventListener('click', async () => {
    b.classList.add('on');
    try {
      const r = await post('/api/chat', { text: b.dataset.quiet });
      if (!signedOut(r)) await home();
    } catch { offline(); }
    b.classList.remove('on');
  }));

  // ---- home
  const offline = () => { $('status').className = 'link off'; $('status').lastChild.textContent = "Can't reach JARVIS"; };
  async function home() {
    try {
      const r = await get('/api/home');
      if (signedOut(r)) return;
      const d = await r.json();
      $('status').className = 'link';
      $('status').lastChild.textContent = 'Online';
      $('hello').textContent = d.hello;
      $('date').textContent = d.date;
      $('temp').textContent = d.weather ? `${d.weather.temp}°` : '—';
      $('sky').textContent = d.weather ? d.weather.sky.replace(/^./, (c) => c.toUpperCase()) : 'Not available';
      const next = d.today[0];
      $('nextTime').textContent = next ? next.when : '—';
      $('nextWhat').textContent = next ? next.text : 'Nothing planned';
      $('busyText').textContent = d.busy ? `Busy until ${d.busy_until}` : "You're free";
      $('presence').classList.toggle('on', d.busy);
      $('busyNote').textContent = !d.mac ? 'Text replies work when JARVIS is on your Mac'
        : !d.replies ? 'Busy replies are off' : d.busy ? `Answering your texts${d.answered ? ` · ${d.answered} today` : ''}` : "I'll cover your texts when you're busy";
      $('countdown').textContent = d.countdown || '';
    } catch { offline(); }
  }

  // ---- calendar
  let days = [], picked = '';
  async function calendar() {
    try {
      const r = await get('/api/calendar');
      if (signedOut(r)) return;
      days = (await r.json()).days;
      if (!days.some((d) => d.iso === picked)) picked = days[0].iso;
      drawDays();
    } catch { $('events').replaceChildren(el('div', 'clear', "Can't reach JARVIS right now.")); }
  }
  function drawDays() {
    $('days').replaceChildren(...days.map((d) => {
      const b = el('button', (d.iso === picked ? 'on' : '') + (d.events.length ? ' has' : ''));
      b.append(el('small', '', d.day.slice(0, 3)), el('b', '', String(Number(d.iso.slice(8)))), el('i'));
      b.addEventListener('click', () => { picked = d.iso; drawDays(); });
      return b;
    }));
    const day = days.find((d) => d.iso === picked);
    $('dayName').textContent = day.today ? 'Today' : `${day.day}, ${day.date}`;
    const box = $('events');
    box.replaceChildren();
    if (!day.events.length) {
      const empty = el('div', 'clear', 'Nothing planned.');
      const add = el('button', '', 'Add something');
      add.addEventListener('click', openSheet);
      empty.append(add);
      box.append(empty);
    }
    day.events.forEach((e, i) => {
      const row = el('div', 'event');
      row.style.animationDelay = `${i * 0.05}s`;
      const time = el('time', '', e.start);
      time.append(el('span', '', e.end));
      const bin = el('button');
      bin.append(icon('trash'));
      bin.setAttribute('aria-label', `Delete ${e.title}`);
      bin.addEventListener('click', async () => {
        if (!bin.classList.contains('sure')) { // a second tap confirms
          bin.classList.add('sure');
          bin.replaceChildren('Delete');
          setTimeout(() => { bin.classList.remove('sure'); bin.replaceChildren(icon('trash')); }, 3000);
          return;
        }
        await post('/api/event', { delete: e.id });
        calendar();
      });
      row.append(time, el('i'), el('b', '', e.title), bin);
      box.append(row);
    });
  }
  function openSheet() {
    const hour = Math.min(22, new Date().getHours() + 1);
    const at = (h) => `${String(h).padStart(2, '0')}:00`;
    $('evTitle').value = '';
    $('evDate').value = picked || new Date().toLocaleDateString('en-CA');
    $('evStart').value = at(hour);
    $('evEnd').value = at(hour + 1);
    $('evNote').textContent = '';
    $('sheet').hidden = false;
  }
  $('addBtn').addEventListener('click', openSheet);
  $('evCancel').addEventListener('click', () => { $('sheet').hidden = true; });
  $('sheet').addEventListener('click', (e) => { if (e.target === $('sheet')) $('sheet').hidden = true; });
  $('eventForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      const r = await post('/api/event', { title: $('evTitle').value, date: $('evDate').value, start: $('evStart').value, end: $('evEnd').value });
      if (signedOut(r)) return;
      if (!r.ok) { $('evNote').textContent = (await r.json()).error; return; }
      picked = $('evDate').value;
      $('sheet').hidden = true;
      calendar();
    } catch { $('evNote').textContent = "Can't reach JARVIS right now."; }
  });

  // ---- arcade
  const hue = (s) => [...s].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7);
  async function arcade() {
    try {
      const r = await get('/api/arcade');
      if (signedOut(r)) return;
      const { items } = await r.json();
      const box = $('arcade');
      box.replaceChildren();
      if (!items.length) {
        const empty = el('div', 'clear', 'Nothing built yet.');
        empty.style.gridColumn = '1 / -1';
        const make = el('button', '', 'Make me a snake game');
        make.addEventListener('click', () => ask('make me a snake game'));
        empty.append(make);
        box.append(empty);
      }
      items.forEach((g, i) => {
        const b = el('button', 'cart');
        b.style.animationDelay = `${i * 0.04}s`;
        const art = el('span', 'art', g.title.charAt(0).toUpperCase());
        const h = hue(g.title);
        art.style.background = `linear-gradient(140deg, hsl(${h} 75% 52%), hsl(${(h + 55) % 360} 70% 26%))`;
        b.append(art, el('b', '', g.title), el('small', '', `${g.kind.replace(/^./, (c) => c.toUpperCase())} · ${g.when}`));
        b.addEventListener('click', () => { $('game').src = `/play/${g.folder}`; $('player').hidden = false; });
        box.append(b);
      });
    } catch { $('arcade').replaceChildren(el('p', 'sub', "Can't reach JARVIS right now.")); }
  }
  $('closePlayer').addEventListener('click', () => { $('player').hidden = true; $('game').src = 'about:blank'; });

  // ---- sign in
  function showLogin() { $('app').hidden = true; $('sheet').hidden = true; $('login').hidden = false; }
  function showApp() { $('login').hidden = true; $('app').hidden = false; go('home'); }
  $('loginForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    $('loginNote').textContent = 'Checking…';
    try {
      const r = await post('/api/login', { code: $('code').value.replace(/\D/g, '') });
      const d = await r.json();
      if (r.ok) { $('code').value = ''; $('loginNote').textContent = ''; $('code').blur(); showApp(); }
      else $('loginNote').textContent = d.error || "That didn't work.";
    } catch { $('loginNote').textContent = "Can't reach JARVIS. Same Wi-Fi as the computer?"; }
  });
  $('code').addEventListener('input', () => { if ($('code').value.replace(/\D/g, '').length === 6) $('loginForm').requestSubmit(); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden && !$('app').hidden) home(); });
  setInterval(() => { if (!document.hidden && !$('app').hidden) home(); }, 60000);
  get('/api/home').then((r) => (r.status === 401 ? showLogin() : showApp())).catch(showLogin);
})();
