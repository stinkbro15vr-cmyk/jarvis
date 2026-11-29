// Useful floating tools for the Holo Desk (and as pop-ups anywhere else).
'use strict';
(() => {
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
  const row = (...kids) => { const r = el('div', 'pop-row'); r.append(...kids); return r; };
  const ask = (placeholder, run) => {
    const form = el('form'), input = el('input');
    input.placeholder = placeholder;
    form.append(input);
    form.addEventListener('submit', (e) => { e.preventDefault(); const v = input.value.trim(); if (v) { run(v); input.value = ''; } });
    return form;
  };

  // sums without running any code
  function work(text) {
    const parts = text.match(/\d*\.?\d+|[+\-*/()]/g) || [];
    let i = 0;
    const value = () => {
      const p = parts[i++];
      if (p === '(') { const v = sum(); i++; return v; }
      if (p === '-') return -value();
      return Number(p);
    };
    const product = () => { let v = value(); while (parts[i] === '*' || parts[i] === '/') v = parts[i++] === '*' ? v * value() : v / value(); return v; };
    const sum = () => { let v = product(); while (parts[i] === '+' || parts[i] === '-') v = parts[i++] === '+' ? v + product() : v - product(); return v; };
    const result = sum();
    return Number.isFinite(result) && i >= parts.length ? String(Math.round(result * 1e8) / 1e8) : 'Error';
  }

  Panels.add('apps', 'Apps', 400, (body) => {
    const grid = el('div', 'tool-grid');
    for (const name of ['Chrome', 'Files', 'Discord', 'Steam', 'Spotify', 'YouTube', 'Gmail', 'Notepad', 'Settings']) {
      grid.append(button(name, () => send(`open ${name}`)));
    }
    body.append(grid, ask('Open any app or website...', (v) => send(`open ${v}`)));
  });
  Panels.add('search', 'Search', 400, (body) => {
    let where = 'google';
    const form = ask('What should I look up?', (v) => send(where === 'google' ? `search for ${v}` : `search youtube for ${v}`));
    const google = button('Google', () => { where = 'google'; google.setAttribute('aria-pressed', true); tube.setAttribute('aria-pressed', false); });
    const tube = button('YouTube', () => { where = 'youtube'; tube.setAttribute('aria-pressed', true); google.setAttribute('aria-pressed', false); });
    google.setAttribute('aria-pressed', true);
    body.append(row(google, tube), form);
  });
  Panels.add('timer', 'Timer', 360, (body, win, state) => {
    const list = el('div');
    body.append(row(...[1, 5, 10, 25].map((m) => button(`${m} min`, () => send(`set a timer for ${m} minutes`)))),
      ask('Or type minutes', (v) => send(`set a timer for ${parseInt(v, 10) || 1} minutes`)), list, row(button('Cancel all', () => send('cancel all timers'))));
    const draw = () => list.replaceChildren(...(state().timers || []).map((t) => el('div', 'tool-big', `${Math.floor(t.left / 60)}:${String(t.left % 60).padStart(2, '0')}`)));
    draw();
    const every = setInterval(draw, 500);
    win.cleanup = () => clearInterval(every);
  });
  Panels.add('calc', 'Calculator', 320, (body) => {
    let text = '';
    const out = el('div', 'tool-big', '0');
    const pad = el('div', 'tool-grid four');
    for (const key of ['7', '8', '9', '/', '4', '5', '6', '*', '1', '2', '3', '-', '0', '.', '=', '+', '(', ')', 'C', '⌫']) {
      pad.append(button(key, () => {
        if (key === 'C') text = '';
        else if (key === '⌫') text = text.slice(0, -1);
        else if (key === '=') { text = work(text); if (text === 'Error') { out.textContent = 'Error'; text = ''; return; } }
        else text += key;
        out.textContent = text || '0';
      }));
    }
    body.append(out, pad);
  });
  Panels.add('notes', 'Notes', 420, (body) => {
    const pad = el('textarea', 'tool-notes');
    pad.placeholder = 'Type here. It saves by itself.';
    pad.value = localStorage.getItem('jarvis.notes') || '';
    pad.addEventListener('input', () => localStorage.setItem('jarvis.notes', pad.value));
    body.append(pad);
  });
  Panels.add('todo', 'To-do', 400, (body, win, state) => {
    const list = el('div');
    body.append(ask('Add something to do...', (v) => send(`add ${v} to my list`)), list);
    let shown = '';
    const draw = () => {
      const items = state().todos || [];
      if (JSON.stringify(items) === shown) return;
      shown = JSON.stringify(items);
      list.replaceChildren(...(items.length ? items.map((t) => { const r = el('div', 'tool-line'); r.append(el('span', '', t), button('Done', () => send(`remove ${t} from my list`))); return r; }) : [el('p', 'meta', 'All clear.')]));
    };
    draw();
    const every = setInterval(draw, 700);
    win.cleanup = () => clearInterval(every);
  });
  Panels.add('remote', 'Music and sound', 380, (body) => {
    body.append(row(button('⏮ Back', () => send('previous song')), button('⏯ Play / pause', () => send('pause')), button('Next ⏭', () => send('next song'))),
      row(button('Volume −', () => send('volume down')), button('Mute', () => send('mute')), button('Volume +', () => send('volume up'))),
      ask('Find a song...', (v) => send(`play ${v}`)));
  });
  Panels.add('calendar', 'Calendar', 380, (body, win) => {
    const clock = el('div', 'tool-big');
    const now = new Date(), year = now.getFullYear(), month = now.getMonth();
    const grid = el('div', 'tool-grid seven');
    for (const d of 'SMTWTFS') grid.append(el('b', '', d));
    for (let i = 0; i < new Date(year, month, 1).getDay(); i++) grid.append(el('span'));
    for (let d = 1; d <= new Date(year, month + 1, 0).getDate(); d++) grid.append(el('span', d === now.getDate() ? 'today' : '', d));
    body.append(clock, el('h3', '', now.toLocaleDateString([], { month: 'long', year: 'numeric' })), grid);
    const tick = () => { clock.textContent = new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }); };
    tick();
    const every = setInterval(tick, 1000);
    win.cleanup = () => clearInterval(every);
  });

  // ---------------------------------------------------------------- everything he can do, one tap each
  const CAN = [
    ['Ask', ['when is Halloween', "what's 5 miles in kilometers", 'what time is it in Tokyo', 'will it rain tomorrow', 'system status']],
    ['Websites', ['open YouTube', 'open Chrome and go to Instagram', 'directions to Disney World', 'play some lofi']],
    ['Play', ['quiz me', 'tell me a riddle', 'tell me a joke', 'rock paper scissors', 'guess my number', 'would you rather']],
    ['Study', ['make flashcards about planets', 'quiz me on planets', 'how do you spell necessary', 'start a streak for reading', 'check off reading', 'what did I say today', 'start taking notes', 'stop taking notes', 'give me a point', "what's the score", 'breathing exercise']],
    ['Look up', ['where is the space station', 'speed test', 'convert 20 dollars to euros', 'define gravity', 'open my history essay', 'times tables practice']],
    ['Computer', ['click the play button', 'check for updates', 'check yourself', 'dark mode on', 'light mode', 'brightness up', "what's playing", 'make me a password', 'read my clipboard', 'keep my computer awake']],
    ['Get things done', ['start a focus session', 'set a timer for 5 minutes', 'help me organize my downloads folder', 'brief me', 'what routines do i have']],
    ['Make', ['give me ideas', 'make a 3D model of a rocket', 'make a keychain that says Sam', 'open the workshop', 'write a report about black holes', 'summarize what I copied']],
    ['Screen', ["what's on my screen", 'read my screen to me', 'help me with the question on my screen', 'where is the search bar on my screen', 'click the play button', 'use my screen to find a cat video on YouTube']],
    ['Live', ['NFL scores', 'how are the Lions doing', 'who won the World Cup', 'translate good morning to Spanish', 'recipe for pancakes', 'news about Minecraft', 'pokemon pikachu', 'what should I wear today', 'when is sunset', 'moon phase', 'fun fact', '20 percent tip on 45', 'open my latest download']],
    ['Jobs', ['every Monday at 9 research new VR games and write me a summary', 'every school night at 7 check my calendar and homework', 'show my jobs', 'run job 1', 'show my report']],
    ['Calls', ['help me call the pizza place', 'call Mom', 'FaceTime Dad', 'text Mom and Dad saying I am on my way', 'reply saying thank you', 'what did I send', 'redial']],
    ['Messages', ['what are my reminders', 'what did I forget', 'send an email', 'show my contacts']],
    ['Music', ['play Blinding Lights', 'next song', 'another song by them', "what's this song", 'stop the music in 30 minutes', 'use spotify for music', 'play rain sounds', 'white noise', 'stop the sounds']],
    ['Holograms', ['pull up everything about Spider-Man', 'pull up everything about sharks', 'next', 'hologram of a dragon', 'hologram of a race car', 'hologram of the word Jarvis', 'show me a hologram of a spider', 'hologram of a human', 'hologram of an arc reactor', 'hologram of a rocket', 'take it apart', 'put it back together', 'zoom in', 'stop spinning', 'print it', 'close the hologram']],
    ['New', ['summarize this video', 'quiz me on that video', 'lock me in', 'stop lock in', 'are we dialed', 'guard mode', 'stand down guard', 'pizza near me', 'bitcoin price', 'sass mode', 'be nice again', 'security check', 'save my layout', 'restore my layout']],
    ['Show off', ['what am I holding', 'rate my outfit', 'scan me', 'how many fingers am I holding up', 'combat mode', 'normal mode', 'self destruct', 'change your color to purple', 'back to blue', 'do a barrel roll', 'start a workout', 'stop the workout', 'roast me', 'hype me up', 'what planes are above me', 'how many people are in space', 'change my wallpaper']],
    ['Streaming', ['clip that', 'start recording', 'stop recording', 'play my latest clip', 'design me a neon overlay', 'how long have i been live']],
    ['Holo Desk', ['open holo desktop', 'take a photo', 'bigger hands', 'smaller hands', 'center my hands']],
    ['Me', ['companion mode', 'exit companion mode', "let's talk", 'what do you remember']],
  ];
  Panels.add('abilities', 'What I can do', 660, (body) => {
    for (const [title, says] of CAN) body.append(el('h3', '', title), row(...says.map((s) => button(s, () => send(s)))));
    body.append(el('p', 'meta', 'Say: "remind me tomorrow at 4 to study", "text Mom saying I\'m on my way", "email Sam about Saturday", "add the dentist to my calendar Friday at 3".'));
    body.append(el('p', 'meta', 'Also try: "go live", "lock my computer", "draft an email to Sam about Saturday", "open Twitch and OBS side by side", "when I say game time, open Discord and Roblox", "I put my charger in my backpack", "where is my charger".'));
  });

  // ---------------------------------------------------------------- photo and tidy up
  function photo() {
    const video = document.querySelector('.holo-video');
    if (!video?.videoWidth) { toast('I need the camera for photos.'); return; }
    let left = 3;
    const note = document.querySelector('.holo-note');
    const step = setInterval(() => {
      if (left > 0) { if (note) note.textContent = `Photo in ${left--}...`; Sfx.play('click'); return; }
      clearInterval(step);
      if (!video.videoWidth) return;
      const c = el('canvas');
      c.width = video.videoWidth;
      c.height = video.videoHeight;
      const g = c.getContext('2d');
      g.translate(c.width, 0);
      g.scale(-1, 1);
      g.drawImage(video, 0, 0);
      const link = el('a');
      link.href = c.toDataURL('image/png');
      link.download = `jarvis-photo-${Date.now()}.png`;
      link.click();
      if (note) note.textContent = 'Photo saved to your Downloads.';
    }, 1000);
  }
  function tidy() {
    const wins = [...document.querySelectorAll('.pop')];
    if (!wins.length) return;
    const left = 30, top = 90, wide = innerWidth - left - 170;
    const columns = Math.max(1, Math.min(wins.length, Math.floor(wide / 360)));
    const cell = wide / columns, rows = Math.ceil(wins.length / columns), high = (innerHeight - top - 130) / rows;
    wins.forEach((w, i) => {
      w.style.scale = Math.min(1, (cell - 16) / w.offsetWidth, (high - 12) / w.offsetHeight);
      w.dataset.scale = w.style.scale || 1;
      w.style.transformOrigin = 'top left';
      w.style.transition = 'left .4s, top .4s';
      w.style.left = left + (i % columns) * cell + 'px';
      w.style.top = top + Math.floor(i / columns) * high + 'px';
      setTimeout(() => { w.style.transition = ''; }, 450);
    });
  }
  window.holoTool = (name) => (name === 'photo' ? photo() : name === 'tidy' ? tidy() : Panels.show({ type: name }));

  // ---------------------------------------------------------------- the tool buttons down the right side of the Holo Desk
  const ICONS = {
    Apps: 'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z', Search: 'M11 4a7 7 0 100 14 7 7 0 000-14zM16 16l5 5', Timer: 'M12 7a7 7 0 100 14 7 7 0 000-14zM12 10v4l3 2M9 3h6',
    Calc: 'M6 3h12v18H6zM9 7h6M9 12h.01M12 12h.01M15 12h.01M9 16h.01M12 16h.01M15 16h.01', Notes: 'M6 3h9l4 4v14H6zM9 10h7M9 14h7M9 17h4', 'To-do': 'M4 6l2 2 3-4M12 7h8M4 14l2 2 3-4M12 15h8',
    Remote: 'M9 18V5l11-2v13M9 18a3 3 0 11-6 0 3 3 0 016 0zM20 16a3 3 0 11-6 0 3 3 0 016 0z', Calendar: 'M4 6h16v15H4zM4 10h16M8 3v5M16 3v5',
    'My screen': 'M3 4h18v12H3zM8 20h8M12 16v4', Voice: 'M12 3a3 3 0 00-3 3v6a3 3 0 006 0V6a3 3 0 00-3-3zM5 11a7 7 0 0014 0M12 18v3', Photo: 'M4 7h4l2-2h4l2 2h4v12H4zM12 10a3 3 0 100 6 3 3 0 000-6z', Tidy: 'M3 4h8v7H3zM13 4h8v7h-8zM3 13h8v7H3zM13 13h8v7h-8z',
  };
  const SIDE = [['Apps', 'apps'], ['Search', 'search'], ['Timer', 'timer'], ['Calc', 'calc'], ['Notes', 'notes'], ['To-do', 'todo'],
    ['Remote', 'remote'], ['Calendar', 'calendar'], ['My screen', "what's on my screen"], ['Voice', 'mic'], ['Photo', 'photo'], ['Tidy', 'tidy']];
  Holo.use({
    build(root) {
      const bar = el('nav', 'powers');
      for (const [label, key] of SIDE) {
        const b = button('', () => {
          if (key === 'mic') (listening ? stopListening() : startListening());
          else if (key.includes(' ')) send(key);
          else window.holoTool(key);
        });
        const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        svg.setAttribute('viewBox', '0 0 24 24');
        const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
        path.setAttribute('d', ICONS[label]);
        svg.append(path);
        b.append(svg, el('span', '', label));
        bar.append(b);
      }
      root.append(bar);
    },
    hands() {}, draw() {}, leave() {},
  });
})();
