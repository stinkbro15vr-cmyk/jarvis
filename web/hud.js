// The command dock at the bottom and the first-time setup screen.
'use strict';
(() => {
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const icon = (path) => {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    p.setAttribute('d', path);
    svg.append(p);
    return svg;
  };

  // ---------------------------------------------------------------- dock
  const bar = document.querySelector('.chips');
  const find = (say) => bar.querySelector(`button[data-say="${say}"]`);
  const flyout = (label, path, buttons) => {
    const wrap = el('div', 'fly');
    const main = el('button', 'fly-main');
    main.type = 'button';
    main.append(icon(path), el('span', '', label));
    const menu = el('div', 'fly-menu');
    buttons.filter(Boolean).forEach((b, i) => { b.style.setProperty('--n', i); menu.append(b); });
    main.addEventListener('click', (e) => { e.stopPropagation(); Sfx.play('click'); document.querySelectorAll('.fly.open').forEach((f) => f !== wrap && f.classList.remove('open')); wrap.classList.toggle('open'); });
    wrap.append(menu, main);
    return wrap;
  };
  const modes = flyout('Modes', 'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z',
    ['homework mode', 'workout mode', 'chill mode', 'gaming mode'].map(find));
  const tools = flyout('Tools', 'M12 8a4 4 0 100 8 4 4 0 000-8zM12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2',
    [document.getElementById('screenBtn'), find('system status'), find("what's on my screen"), find('show my disk map'), find('start typing'), find('help me call someone'), find('show my jobs'), find('pull up sounds')]);
  const mic = el('button', 'mic');
  mic.type = 'button';
  mic.setAttribute('aria-label', 'Talk to JARVIS');
  mic.append(el('i'), el('i'), icon('M12 3a3 3 0 00-3 3v6a3 3 0 006 0V6a3 3 0 00-3-3zM5 11a7 7 0 0014 0M12 18v3M8 21h8'), el('span', '', 'Talk'));
  mic.addEventListener('click', () => (listening ? stopListening() : startListening()));
  const sep = () => el('b', 'sep');
  const extra = (label, path, run) => {
    const b = el('button', 'keep');
    b.type = 'button';
    b.append(icon(path), el('span', '', label));
    b.addEventListener('click', () => { Sfx.play('click'); run(b); });
    return b;
  };
  const skillsButton = extra('What I can do', 'M12 3l2.5 5.5L20 9l-4 4 1 6-5-3-5 3 1-6-4-4 5.500-.5z', () => send('what can you do'));
  const layoutButton = extra('Command center', 'M4 4h7v9H4zM13 4h7v5h-7zM13 11h7v9h-7zM4 15h7v5H4z', () => setLayout(!document.body.classList.contains('clean')));
  find('open holo desktop')?.classList.add('keep');
  find('go to sleep')?.classList.add('keep');
  // a short dock: everything else lives under Tools
  const toolMenu = tools.querySelector('.fly-menu');
  [skillsButton, find('pull up talk'), find('open holo desktop'), find('check my email'), document.getElementById('clapBtn')].filter(Boolean)
    .forEach((b) => { b.style.setProperty('--n', toolMenu.children.length); toolMenu.prepend(b); });
  bar.replaceChildren(...[find('brief me'), sep(), mic, sep(), modes, tools, layoutButton, find('go to sleep')].filter(Boolean));
  // the clean screen shows the core, the time and what's being said; the dashboard brings back every panel
  function setLayout(clean) {
    document.body.classList.toggle('clean', clean);
    localStorage.setItem('jarvis.layout', clean ? 'clean' : 'full');
    layoutButton.querySelector('span').textContent = clean ? 'Command center' : 'Clean screen';
    dispatchEvent(new Event('resize'));
  }
  window.setLayout = setLayout;
  if (!VIEW) setLayout(localStorage.getItem('jarvis.layout') !== 'full');
  document.addEventListener('click', () => document.querySelectorAll('.fly.open').forEach((f) => f.classList.remove('open')));
  // icons swell as the mouse passes, like a real dock
  bar.addEventListener('pointermove', (e) => {
    for (const b of bar.querySelectorAll(':scope > button, .fly-main')) {
      const r = b.getBoundingClientRect();
      const near = Math.max(0, 1 - Math.abs(e.clientX - (r.left + r.width / 2)) / 130);
      b.style.setProperty('--s', (1 + near * 0.32).toFixed(3));
    }
  });
  bar.addEventListener('pointerleave', () => bar.querySelectorAll('button').forEach((b) => b.style.removeProperty('--s')));
  const form = document.getElementById('typeForm');
  form.querySelector('button').replaceChildren(icon('M4 12l16-8-6 16-3-6z'));
  form.querySelector('input').placeholder = 'Ask JARVIS anything, or hold SPACE';

  // ---------------------------------------------------------------- setup
  const STEPS = [
    ['Nice to meet you', 'A few details so I can look after you. They’re saved on this computer, and every box is optional.',
      [['your_name', 'Your name', 'Sam'], ['name', 'What should I call you?', 'sir, boss, captain...']]],
    ['How to reach you', 'For email drafts and calls. I never need your passwords here.',
      [['email', 'Email address', 'you@example.com', 'email'], ['phone', 'Phone number', '+1 555 123 4567', 'tel']]],
    ['About you', 'For your weather, your birthday countdown and better conversations.',
      [['city', 'Your city', 'for the weather'], ['birthday', 'Your birthday', 'June 8'], ['likes', 'Things you love', 'VR games, pizza, space...']]],
    // only asked when a copy has no keys yet, since he can't talk or think without them
    ['My brain and voice', 'This copy has no keys yet. Paste both; they’re saved only on this computer.',
      [['fish', 'Fish Audio key', 'voice', 'password', 'fish'], ['openrouter', 'OpenRouter key', 'brain, starts with sk-or-', 'password', 'openrouter']]],
  ];
  let screen = null;
  async function setup() {
    if (screen) return;
    const status = await fetch('/api/status').then((r) => r.json()).catch(() => ({}));
    const values = {};
    const steps = STEPS.filter(([, , fields]) => !fields.every(([, , , , saved]) => saved && status.has?.[saved]));
    screen = el('div', 'setup');
    const card = el('form', 'setup-card');
    screen.append(card);
    document.body.append(screen);
    const close = () => { clearInterval(idle); screen?.remove(); screen = null; };
    // left alone for a few minutes it steps aside, so he isn't kept from listening (it asks again next time)
    let touched = Date.now();
    const idle = setInterval(() => { if (Date.now() - touched > 180000) close(); }, 5000);
    for (const kind of ['input', 'pointerdown', 'keydown']) screen.addEventListener(kind, () => { touched = Date.now(); });
    const save = () => fetch('/api/setup', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(values) });
    function show(i) {
      const [title, about, fields] = steps[i];
      const dots = el('div', 'steps');
      steps.forEach((_, n) => dots.append(el('i', n <= i ? 'on' : '')));
      const rows = fields.map(([key, label, hint, type = 'text', saved]) => {
        const row = el('label', '', label);
        const input = el('input');
        input.name = key;
        input.type = type;
        input.autocomplete = 'off';
        input.maxLength = 200;
        input.placeholder = saved && status.has?.[saved] ? 'already saved, leave empty to keep it' : hint;
        input.value = values[key] || '';
        row.append(input);
        return row;
      });
      const nav = el('div', 'pop-row');
      const later = el('button', '', 'Skip');
      later.type = 'button';
      later.addEventListener('click', async () => { for (const input of card.querySelectorAll('input')) values[input.name] = input.value.trim(); await save(); close(); toast('Skipped. Say “run setup” any time.'); });
      const next = el('button', 'go', i === steps.length - 1 ? 'Finish' : 'Next');
      nav.append(later, next);
      card.replaceChildren(el('small', '', `SETUP ${i + 1} / ${steps.length}`), el('h3', '', title), el('p', '', about), ...rows, dots, nav);
      card.onsubmit = async (e) => {
        e.preventDefault();
        for (const input of card.querySelectorAll('input')) values[input.name] = input.value.trim();
        Sfx.play('click');
        if (i < steps.length - 1) { show(i + 1); return; }
        const r = await save().then((x) => x.json()).catch(() => ({}));
        close();
        toast(r.ok ? 'All set. Say: wake up, daddy’s home.' : 'I could not save that. Try again.');
        loadStatus();
      };
      card.style.animation = 'none';
      void card.offsetWidth;
      card.style.animation = '';
      wakeUp();
      card.querySelector('input').focus();
    }
    show(0);
  }
  window.openSetup = setup;
  if (!VIEW) fetch('/api/status').then((r) => r.json()).then((s) => { if (s.setup_needed && IS_APP) setup(); }).catch(() => {});
})();
