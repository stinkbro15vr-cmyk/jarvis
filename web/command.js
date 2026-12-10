// The command center: JARVIS's main screen laid out like a real control room, after the biggest JARVIS builds
// (FatihMakes' Mark 57 and others). Live system gauges, status and tasks down the left; the conversation as a
// running log down the right; the core in a framed voice interface in the middle, with a waveform that moves with
// his voice and yours; a status light at the top and the hotkeys along the bottom.
// "Clean screen" (the button, or saying it) brings back the simple look; "command center" brings this one back.
'use strict';
window.Command = (() => {
  if (VIEW) return { update() {}, say() {} };
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const clockNow = () => new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false });
  const panel = (title, tag) => {
    const p = el('section', 'cc-panel');
    const head = el('header', 'cc-head');
    head.append(el('span', '', title));
    if (tag) head.append(el('i', '', tag));
    p.append(head);
    return p;
  };

  // ---------------------------------------------------------------- left: systems, status, tasks
  const left = el('aside', 'cc-col cc-left');
  const systems = panel('Systems', 'LIVE');
  const gauges = el('div', 'cc-gauges');
  const RING = 2 * Math.PI * 26;
  const gauge = (key, label) => {
    const g = el('div', 'cc-gauge');
    g.innerHTML = `<svg viewBox="0 0 64 64"><circle cx="32" cy="32" r="26"/><circle class="v" cx="32" cy="32" r="26" stroke-dasharray="${RING.toFixed(1)}" stroke-dashoffset="${RING.toFixed(1)}"/></svg><b>--</b><span>${label}</span>`;
    gauges.append(g);
    return { set(value) {
      const ok = typeof value === 'number' && !Number.isNaN(value);
      g.querySelector('b').textContent = ok ? `${Math.round(value)}%` : '--';
      g.querySelector('.v').style.strokeDashoffset = (RING * (1 - (ok ? Math.min(100, value) : 0) / 100)).toFixed(1);
      g.classList.toggle('warm', ok && value >= 70 && value < 90);
      g.classList.toggle('hot', ok && value >= 90);
    } };
  };
  const cpu = gauge('cpu', 'CPU'), ram = gauge('ram', 'MEMORY'), gpu = gauge('gpu', 'GPU'), disk = gauge('disk', 'DISK');
  const spark = el('canvas', 'cc-spark');
  const sysMeta = el('div', 'cc-meta', ' ');
  systems.append(gauges, spark, sysMeta);

  const status = panel('Status');
  const rows = {};
  const row = (key, label) => {
    const r = el('div', 'cc-row');
    const value = el('b', '', '--');
    r.append(el('span', '', label), value);
    status.append(r);
    rows[key] = value;
  };
  row('uptime', 'UPTIME');
  row('ears', 'EARS');
  row('voice', 'VOICE');
  row('brain', 'BRAIN');
  row('wake', 'WAKE WORD');
  row('game', 'GAME MODE');

  const tasks = panel('Tasks');
  const taskList = el('ul', 'cc-tasks');
  tasks.append(taskList);

  // a few things to try, changing now and then: click one, or say it
  const tryPanel = panel('Try saying');
  tryPanel.classList.add('cc-grow', 'cc-try-panel');
  const tryList = el('div', 'cc-try');
  tryPanel.append(tryList);
  const IDEAS = ['Brief me', 'Make me a flappy bird game', "What's taking up my storage?", 'Play some chill music',
    'Every Monday at 9 research new VR games and write me a summary', 'Help me call the pizza place', 'Start typing',
    'Remind me tomorrow at 4 to study', "What's on my calendar this week?", 'Rate my outfit', 'Quiz me on the planets',
    'Show me a hologram of a dragon', 'Combat mode', 'Is Call of Duty open?', 'Set a timer for 10 minutes',
    'Summarize the video I copied', 'Game mode on', 'Tell me something cool about space', 'Put my computer to sleep',
    'Where is the save button?', 'Lock in for 25 minutes', 'Roast me', 'Show my arcade', 'What can you do?'];
  let shown = [];
  function shuffleIdeas() {
    const pool = IDEAS.filter((i) => !shown.includes(i));
    shown = pool.sort(() => Math.random() - 0.5).slice(0, 6);
    tryList.replaceChildren(...shown.map((idea) => {
      const b = el('button', 'cc-try-item', `“${idea}”`);
      b.type = 'button';
      b.addEventListener('click', () => { Sfx.play('click'); send(idea); });
      return b;
    }));
  }
  shuffleIdeas();
  setInterval(() => { if (!document.hidden && document.getElementById('sleep').hidden) shuffleIdeas(); }, 45000);
  left.append(systems, status, tasks, tryPanel);

  // ---------------------------------------------------------------- right: the conversation, outside, next up
  const right = el('aside', 'cc-col cc-right');
  const comms = panel('Communications', 'LIVE');
  const log = el('div', 'cc-log');
  comms.append(log);
  comms.classList.add('cc-grow');
  const outside = panel('Atmosphere');
  const weather = el('div', 'cc-weather');
  const next = el('div', 'cc-next');
  outside.append(weather, next);
  right.append(comms, outside);

  // ---------------------------------------------------------------- top light, the frame round the core, the strip
  const light = el('div', 'cc-light');
  const lightDot = el('i'), lightText = el('span', '', 'STANDING BY');
  light.append(lightDot, lightText);
  const frame = el('div', 'cc-frame');
  frame.append(el('span', 'cc-frame-l', 'VOICE INTERFACE'), el('span', 'cc-frame-r', 'MARK XII'));
  const wave = el('canvas', 'cc-wave');
  frame.append(wave);
  const strip = el('div', 'cc-strip');
  const stripLeft = el('span', '', 'ENGINE: OPENROUTER · VOICE: FISH AUDIO · PROTOCOL: MARK XII');
  const stripRight = el('span', '', 'SPACE  TALK   ·   ESC  STOP   ·   “CLEAN SCREEN”  SIMPLE VIEW');
  strip.append(stripLeft, stripRight);
  document.body.append(left, right, light, strip);
  document.getElementById('reactor')?.append(frame);

  // ---------------------------------------------------------------- the log
  function say(who, text) {
    if (!text) return;
    const line = el('div', `cc-line ${who}`);
    line.append(el('b', '', who === 'sys' ? 'SYS' : who === 'you' ? 'YOU' : 'JARVIS'), el('time', '', clockNow()), el('p', '', text));
    log.append(line);
    while (log.children.length > 60) log.firstChild.remove();
    log.scrollTop = log.scrollHeight;
  }
  // everything said goes through feed(): copy it here as well
  if (typeof feed === 'function') {
    const original = feed;
    feed = function (text, mine) { original(text, mine); say(mine ? 'you' : 'jarvis', text); }; // eslint-disable-line no-global-assign
  }
  say('sys', 'Initialised. J.A.R.V.I.S. online.');

  // ---------------------------------------------------------------- the light and the waveform follow his state
  const NAMES = { idle: 'STANDING BY', listening: 'LISTENING', thinking: 'THINKING', speaking: 'SPEAKING' };
  let gaming = false;
  function showState() {
    const now = ['listening', 'thinking', 'speaking'].find((s) => document.body.classList.contains(`state-${s}`)) || 'idle';
    light.dataset.state = gaming && now === 'idle' ? 'game' : now;
    lightText.textContent = gaming && now === 'idle' ? 'GAME MODE · SAY MY NAME' : NAMES[now];
  }
  new MutationObserver(showState).observe(document.body, { attributes: true, attributeFilter: ['class'] });

  const points = new Float32Array(96);
  function drawWave() {
    requestAnimationFrame(drawWave);
    if (!document.body.classList.contains('cc') || document.hidden || !document.getElementById('sleep').hidden) return;
    const w = wave.clientWidth, h = wave.clientHeight;
    if (!w || !h) return;
    const ratio = document.body.classList.contains('lite') ? 1 : Math.min(devicePixelRatio || 1, 2);
    if (wave.width !== Math.round(w * ratio)) { wave.width = Math.round(w * ratio); wave.height = Math.round(h * ratio); }
    const ctx = wave.getContext('2d');
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, w, h);
    const t = performance.now() / 1000;
    const talking = typeof analyser !== 'undefined' && analyser && typeof voice !== 'undefined' && !voice.paused;
    let data = null;
    if (talking) { analyser.getByteTimeDomainData(window.ccWaveData || (window.ccWaveData = new Uint8Array(analyser.fftSize))); data = window.ccWaveData; }
    const hearing = document.body.classList.contains('state-listening');
    const mic = typeof micLevel === 'number' ? micLevel : 0;
    for (let i = 0; i < points.length; i++) {
      let target;
      if (data) target = Math.abs((data[Math.floor(i / points.length * data.length)] - 128) / 128) * 2.4;
      else if (hearing) target = (0.15 + mic * 0.9) * (0.5 + 0.5 * Math.sin(i * 0.55 + t * 9)) * (0.6 + Math.random() * 0.4);
      else target = 0.04 + 0.03 * Math.sin(i * 0.3 + t * 2);
      points[i] += (Math.min(1, target) - points[i]) * 0.35;
    }
    const bar = w / points.length;
    const color = getComputedStyle(light).getPropertyValue('--glow').trim() || '63, 216, 255';
    for (let i = 0; i < points.length; i++) {
      const fade = 1 - Math.abs(i - points.length / 2) / (points.length / 2);
      const height = Math.max(2, points[i] * h * (0.35 + 0.65 * fade));
      ctx.fillStyle = `rgba(${color}, ${0.25 + 0.75 * fade})`;
      ctx.fillRect(i * bar + bar * 0.2, (h - height) / 2, bar * 0.6, height);
    }
  }
  requestAnimationFrame(drawWave);

  // ---------------------------------------------------------------- live numbers, every time the screen asks for them
  const history = [];
  function sparkline(value) {
    history.push(value || 0);
    while (history.length > 60) history.shift();
    const w = spark.clientWidth, h = spark.clientHeight;
    if (!w || !h) return;
    spark.width = w * 2; spark.height = h * 2;
    const ctx = spark.getContext('2d');
    ctx.scale(2, 2);
    ctx.beginPath();
    history.forEach((v, i) => { const x = (i / 59) * w, y = h - 2 - (v / 100) * (h - 4); if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y); });
    ctx.strokeStyle = 'rgba(63, 216, 255, .9)';
    ctx.lineWidth = 1.4;
    ctx.stroke();
    ctx.lineTo(w, h); ctx.lineTo(0, h); ctx.closePath();
    const fill = ctx.createLinearGradient(0, 0, 0, h);
    fill.addColorStop(0, 'rgba(63, 216, 255, .28)'); fill.addColorStop(1, 'rgba(63, 216, 255, 0)');
    ctx.fillStyle = fill;
    ctx.fill();
  }
  const short = (seconds) => {
    if (!seconds) return 'ONLINE';
    const d = Math.floor(seconds / 86400), h = Math.floor(seconds / 3600) % 24, m = Math.floor(seconds / 60) % 60;
    return d ? `${d}d ${h}h ${m}m` : `${h}h ${m}m`;
  };
  const twoDigits = (s) => { const m = Math.floor(s / 60), sec = s % 60; return `${m}:${String(sec).padStart(2, '0')}`; };
  let lastTasks = '', lastOutside = '', wasGaming = null, wasBackup = null;
  function update(d) {
    const s = d.system || {};
    cpu.set(s.cpu); ram.set(s.ram); gpu.set(s.gpu ?? NaN); disk.set(s.disk);
    sparkline(s.cpu);
    sysMeta.textContent = [s.ram_gb ? `${s.ram_gb} GB RAM` : '', s.disk_free != null ? `${s.disk_free} GB free` : '',
      s.gpu_temp != null ? `GPU ${s.gpu_temp}°C` : '', s.battery != null ? `Battery ${s.battery}%` : ''].filter(Boolean).join(' · ');
    rows.uptime.textContent = short(s.uptime);
    const backup = !!Hear?.usingBackup;
    rows.ears.textContent = !Hear?.on ? 'OFF (say “listening on”)' : backup ? 'BACKUP EARS' : 'SPEECH SERVICE';
    rows.voice.textContent = document.getElementById('dotVoice')?.classList.contains('off') ? 'BACKUP VOICE' : 'FISH AUDIO · JARVIS';
    rows.brain.textContent = (window.brainModel || 'OPENROUTER').split('/').pop().replace(/:free$/, '').toUpperCase().slice(0, 26);
    rows.wake.textContent = d.wake ? 'ARMED' : 'OFF';
    gaming = !!d.gaming;
    rows.game.textContent = gaming ? `ON${d.game ? ` · ${d.game.replace(/\.exe$/i, '').replace(/-win64-shipping/i, '').toUpperCase().slice(0, 16)}` : ''}` : 'WATCHING';
    rows.game.classList.toggle('on', gaming);
    if (wasGaming !== null && wasGaming !== gaming) say('sys', gaming ? 'Game detected. Claps off, staying quiet unless called by name.' : 'Game over. Back to normal.');
    if (wasBackup !== null && wasBackup !== backup) say('sys', backup ? 'Speech service unreachable. Switched to backup ears.' : 'Speech service restored.');
    wasGaming = gaming;
    wasBackup = backup;
    showState();

    // tasks: running timers, then what's due, then the list
    const items = [];
    for (const t of d.timers || []) items.push(['timer', t.label || 'Timer', twoDigits(Math.max(0, t.left)), t.total ? t.left / t.total : 0]);
    for (const r of (d.reminders || []).slice(0, 3)) items.push(['due', r.text, r.when, null]);
    for (const todo of (d.todos || []).slice(0, Math.max(0, 5 - items.length))) items.push(['todo', todo, '', null]);
    const key = JSON.stringify(items.map((i) => i.slice(0, 3)));
    if (key !== lastTasks) {
      lastTasks = key;
      taskList.replaceChildren(...(items.length ? items.map(([kind, text, side, part]) => {
        const li = el('li', `cc-task ${kind}`);
        li.append(el('span', '', text), el('b', '', side));
        if (part != null) { const bar = el('i'); bar.style.setProperty('--p', Math.max(0, Math.min(1, part))); li.append(bar); }
        return li;
      }) : [el('li', 'cc-empty', 'No tasks running. Try “set a timer for 10 minutes”.')]));
    }

    const w = d.weather;
    const upcoming = (d.agenda || [])[0];
    const outsideKey = JSON.stringify([w && [w.temp, w.sky, w.high, w.low, w.rain], upcoming]);
    if (outsideKey !== lastOutside) {
      lastOutside = outsideKey;
      weather.replaceChildren(...(w ? [el('b', '', `${w.temp}°`), el('div', '', `${w.sky}`), el('small', '', `H ${w.high}° · L ${w.low}° · RAIN ${w.rain}%`)]
        : [el('small', '', 'Say “set my city to …” for the weather.')]));
      next.replaceChildren(...(upcoming ? [el('span', '', 'NEXT'), el('div', '', upcoming.title), el('small', '', upcoming.when)]
        : [el('span', '', 'NEXT'), el('small', '', 'Nothing planned.')]));
    }
  }

  // ---------------------------------------------------------------- which layout
  const sync = () => document.body.classList.toggle('cc', !document.body.classList.contains('clean'));
  new MutationObserver(sync).observe(document.body, { attributes: true, attributeFilter: ['class'] });
  // everyone gets the command center once with this version; "clean screen" still switches back for good
  if (!localStorage.getItem('jarvis.cc12')) {
    localStorage.setItem('jarvis.cc12', '1');
    window.setLayout?.(false);
  }
  sync();
  fetch('/api/status').then((r) => r.json()).then((s) => {
    window.brainModel = s.model;
    stripLeft.textContent = `ENGINE: ${String(s.model || 'OPENROUTER').split('/').pop().replace(/:free$/, '').toUpperCase()} · VOICE: ${s.voice ? 'FISH AUDIO' : 'BACKUP'} · PROTOCOL: MARK XII`;
    say('sys', `Voice ${s.voice ? 'online' : 'on backup'}. Brain ${s.brain ? 'online' : 'missing its key'}.`);
  }).catch(() => {});
  return { update, say };
})();
