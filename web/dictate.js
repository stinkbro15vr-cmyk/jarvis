// Voice typing: while it's on, everything you say goes to the window you're using instead of to JARVIS, and a
// badge says so the whole time, with a Stop button.
'use strict';
window.Dictate = (() => {
  let badge = null, line = null, queue = Promise.resolve();
  const idle = 'Say “stop typing” when you’re done';
  const show = (words) => { if (line) line.textContent = words || idle; };
  function set(on) {
    if (on === !!window.dictating) return;
    window.dictating = on;
    if (!on) { badge?.remove(); badge = line = null; return; }
    badge = document.createElement('div');
    badge.className = 'dictating';
    const text = document.createElement('div');
    const title = document.createElement('b');
    title.textContent = 'Voice typing';
    line = document.createElement('span');
    text.append(title, line);
    const stop = document.createElement('button');
    stop.type = 'button';
    stop.textContent = 'Stop';
    stop.addEventListener('click', () => take('stop typing'));
    badge.append(document.createElement('i'), text, stop);
    document.body.append(badge);
    show('');
  }
  // one at a time, so the words come out in the order you said them
  function take(words) {
    queue = queue.then(async () => {
      if (!window.dictating) return;
      try {
        const r = await post('/api/dictate', { text: words });
        const d = await r.json();
        if (d.note) { show(d.note); tellBuddy(`Typed: ${d.note}`); }
        if (!d.on) {
          set(false);
          if (d.reply) { showExchange('', d.reply); tellBuddy(d.reply); speak(d.reply); }
        }
      } catch { show('I lost contact for a moment. Say it again.'); }
    });
    return queue;
  }
  return { set, take, hearing: (words) => show(words) };
})();
