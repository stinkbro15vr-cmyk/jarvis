// The wake-up: lights come up, a soft chime grows, and JARVIS talks you through the day on a full-screen briefing.
'use strict';
const Morning = (() => {
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
  let screen = null;

  // a gentle rising chime, made right here (no sound files)
  function chime() {
    try {
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      [0, 1.1, 2.2].forEach((at, round) => [523.25, 659.25, 783.99, 1046.5].forEach((f, i) => {
        const o = ctx.createOscillator(), g = ctx.createGain();
        o.type = 'sine'; o.frequency.value = f;
        const t = ctx.currentTime + at + i * 0.14;
        g.gain.setValueAtTime(0, t);
        g.gain.linearRampToValueAtTime(0.05 + round * 0.04, t + 0.04);
        g.gain.exponentialRampToValueAtTime(0.0001, t + 1.4);
        o.connect(g).connect(ctx.destination); o.start(t); o.stop(t + 1.5);
      }));
      setTimeout(() => ctx.close(), 5000);
    } catch { /* no sound, still shows */ }
  }

  function card(title, cls) {
    const c = el('section', 'wake-card ' + (cls || ''));
    c.append(el('h4', '', title));
    return c;
  }

  function show(d) {
    close();
    screen = el('div', 'wake-screen');
    const ring = el('div', 'wake-ring');
    ring.innerHTML = '<svg viewBox="0 0 400 400"><circle cx="200" cy="200" r="190" class="r1"/><circle cx="200" cy="200" r="168" class="r2"/>' +
      '<circle cx="200" cy="200" r="150" class="r3"/><circle cx="200" cy="200" r="132" class="r4"/></svg>';
    const clock = el('div', 'wake-clock');
    clock.append(el('b', '', d.time), el('small', '', d.half));
    ring.append(clock);
    const hello = el('h2', 'wake-hello', d.hello);
    const date = el('div', 'wake-date', d.date);
    const grid = el('div', 'wake-grid');
    if (d.weather) {
      const w = d.weather, c = card('Atmosphere', 'w');
      c.append(el('div', 'big', `${w.temp}°`), el('p', '', `${w.sky} · ${w.city}`),
        el('p', 'meta', `High ${w.high}° · Low ${w.low}° · Rain ${w.rain}% · Wind ${w.wind} mph`));
      grid.append(c);
    }
    const today = card('Today');
    if (d.today.length) {
      const ol = el('ol');
      d.today.forEach((r) => { const li = el('li'); li.append(el('time', '', r.when), el('span', '', r.text)); ol.append(li); });
      today.append(ol);
    } else today.append(el('p', 'meta', 'Clear schedule. The day is yours.'));
    grid.append(today);
    if (d.todos.length) {
      const c = card('Mission list'), ul = el('ul');
      d.todos.forEach((t) => ul.append(el('li', '', t)));
      c.append(ul);
      grid.append(c);
    }
    if (d.headline || d.countdown) {
      const c = card('Intel');
      if (d.countdown) c.append(el('div', 'count', d.countdown));
      if (d.headline) c.append(el('p', '', d.headline));
      grid.append(c);
    }
    const up = el('button', 'wake-up', "I'm up");
    up.type = 'button';
    up.addEventListener('click', () => { if (typeof stopSpeaking === 'function') stopSpeaking(); window.speechSynthesis?.cancel(); close(); });
    const nap = el('button', 'wake-up snooze', 'Snooze 9 min');
    nap.type = 'button';
    nap.addEventListener('click', () => { if (typeof stopSpeaking === 'function') stopSpeaking(); window.speechSynthesis?.cancel(); close(); if (typeof send === 'function') send('snooze'); });
    const buttons = el('div', 'wake-buttons');
    buttons.append(up, nap);
    screen.append(el('div', 'wake-sun'), ring, hello, date, grid, buttons);
    document.body.append(screen);
    [...grid.children].forEach((c, i) => { c.style.animationDelay = `${1.2 + i * 0.25}s`; });
    chime();
  }
  function close() {
    if (!screen) return;
    const s = screen; screen = null;
    s.classList.add('closing');
    setTimeout(() => s.remove(), 700);
  }
  return { show, close };
})();
