// The glance: what's worth seeing at once on the main screen. Cards down each side (weather, what's next, timers,
// your list, countdowns), a hello when nothing's been said yet, and a few one-tap ideas above the typing box.
'use strict';
window.Glance = (() => {
  if (VIEW) return { update() {} };
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
  const left = el('div', 'glance left'), right = el('div', 'glance right');
  document.body.append(left, right);
  const cards = {};
  function card(side, name, title, say) {
    const c = el(say ? 'button' : 'section', `g-card g-${name}`);
    if (say) { c.type = 'button'; c.addEventListener('click', () => { Sfx.play('click'); send(say); }); }
    const body = el('div', 'g-body');
    c.append(el('span', 'g-title', title), body);
    c.hidden = true;
    side.append(c);
    cards[name] = { card: c, body, last: '' };
  }
  card(left, 'weather', 'Weather', 'what\'s the weather');
  card(left, 'next', 'Coming up', 'what\'s on my calendar this week');
  card(right, 'timers', 'Timers', 'check my timers');
  card(right, 'todo', 'To do', 'what\'s on my list');
  card(right, 'count', 'Countdown', 'what holidays are coming up');

  // only redraw a card when what's in it changes, so nothing flickers
  function fill(name, key, build) {
    const c = cards[name];
    c.card.hidden = !key;
    if (!key || key === c.last) return;
    c.last = key;
    c.body.replaceChildren(...build());
  }
  const row = (main, side) => { const r = el('div', 'g-row'); r.append(el('span', '', main)); if (side) r.append(el('b', '', side)); return r; };
  const clock = (s) => { const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
    return (h ? `${h}:${String(m).padStart(2, '0')}` : String(m)) + `:${String(sec).padStart(2, '0')}`; };

  // the hello under the core, until you start talking
  const hello = el('div', 'g-hello');
  const helloMain = el('h1'), helloSub = el('p');
  hello.append(helloMain, helloSub);
  document.getElementById('log').before(hello);
  // one-tap ideas
  const ideas = el('div', 'g-ideas');
  for (const [label, say] of [['Brief me', 'brief me'], ['My week', 'what\'s on my calendar this week'], ['Make me a game', 'make me a snake game'],
    ['Play music', 'play blinding lights'], ['Voice type', 'start typing'], ['My storage', 'show my disk map'], ['My arcade', 'show my arcade']]) {
    const b = el('button', '', label);
    b.type = 'button';
    b.addEventListener('click', () => { Sfx.play('click'); send(say); });
    ideas.append(b);
  }
  document.getElementById('typeForm').before(ideas);
  // "Online" under the name
  const live = el('div', 'g-live');
  live.append(el('i'), el('span', '', 'Online'));
  document.querySelector('.brand')?.append(live);

  function update(d) {
    live.lastChild.textContent = d.buddy ? 'Online · little guy out' : 'Online';
    const w = d.weather;
    fill('weather', w && `${w.temp}|${w.sky}|${w.city}|${w.high}`, () => {
      const top = el('div', 'g-temp', `${w.temp}°`);
      return [top, el('div', 'g-sky', w.sky), el('div', 'g-meta', `${w.city} · High ${w.high}° Low ${w.low}°${w.rain >= 30 ? ` · Rain ${w.rain}%` : ''}`)];
    });
    const coming = [...(d.agenda || []).map((a) => [a.title, a.when]), ...(d.reminders || []).map((r) => [r.text, r.when])].slice(0, 4);
    fill('next', coming.length ? JSON.stringify(coming) : 'none', () => (coming.length ? coming.map(([t, when]) => {
      const r = el('div', 'g-event');
      r.append(el('b', '', t), el('small', '', when));
      return r;
    }) : [el('div', 'g-meta', 'Nothing planned. Say “add practice to my calendar Saturday at 3”.')]));
    const timers = (d.timers || []).slice(0, 3);
    fill('timers', timers.length ? JSON.stringify(timers.map((t) => [t.label, t.left])) : '', () => timers.map((t) => {
      const r = row(t.label, clock(Math.max(0, Math.round(t.left))));
      const bar = el('i', 'g-bar');
      bar.style.width = `${t.total ? Math.max(2, Math.min(100, (t.left / t.total) * 100)) : 100}%`;
      r.append(bar);
      return r;
    }));
    const todos = (d.todos || []).slice(0, 4);
    fill('todo', todos.length ? JSON.stringify([todos, d.todos.length]) : '', () => [...todos.map((t) => row(t)),
      ...(d.todos.length > 4 ? [el('div', 'g-meta', `and ${d.todos.length - 4} more`)] : [])]);
    const counts = (d.countdowns || []).slice(0, 2);
    fill('count', counts.length ? JSON.stringify(counts) : '', () => counts.map((c) => {
      const r = el('div', 'g-days');
      r.append(el('b', '', c.days === 0 ? 'Today' : String(c.days)), el('span', '', c.days === 0 ? c.name : `${c.days === 1 ? 'day' : 'days'} to ${c.name}`));
      return r;
    }));
    const hour = new Date().getHours();
    const title = d.you ? `, ${d.you}` : '';
    helloMain.textContent = `${hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening'}${title}`;
    helloSub.textContent = coming.length ? `Next up: ${coming[0][0]}, ${coming[0][1]}` : 'Say “Jarvis”, or ask me anything.';
  }
  return { update };
})();
