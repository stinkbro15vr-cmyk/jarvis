// The calendar: the next seven days, what's on, and whether JARVIS is covering your texts right now.
'use strict';
(() => {
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
  // JARVIS on your phone: the link to type into Safari, and the passcode
  Panels.custom('phonelink', (d) => {
    const { body } = Panels.frame('phonelink', 'Phone link', 440);
    const steps = el('ol', 'phone-steps');
    ['On your iPhone, join the same Wi-Fi as this computer.', 'Open Safari and type this address:', 'Type the passcode.', 'Press Share, then “Add to Home Screen”.'].forEach((s, i) => {
      const li = el('li', '', s);
      if (i === 1) li.append(el('b', 'phone-link', d.link));
      if (i === 2) li.append(el('b', 'phone-code', d.code));
      steps.append(li);
    });
    body.append(steps, el('p', 'meta', 'Only share the passcode with family. Say “turn off phone access” to close it.'));
  });

  Panels.custom('calendar', (d) => {
    const { body } = Panels.frame('calendar', 'Schedule', 560);
    const status = el('div', 'cal-status' + (d.busy ? ' busy' : ''));
    status.append(el('i'), el('b', '', d.busy ? `Busy until ${d.busy_until}` : 'Free right now'),
      el('span', '', !d.mac ? 'Text replies run on your Mac' : d.replies ? (d.busy ? 'Answering your texts for you' : 'Busy replies on') : 'Busy replies off'));
    body.append(status);
    const week = el('div', 'cal-week');
    d.days.forEach((day, i) => {
      const col = el('section', 'cal-day' + (day.today ? ' today' : ''));
      col.style.animationDelay = `${i * 0.05}s`;
      const head = el('header');
      head.append(el('b', '', day.today ? 'Today' : day.day.slice(0, 3)), el('small', '', day.date));
      col.append(head);
      if (!day.events.length) col.append(el('p', 'cal-none', '—'));
      day.events.forEach((e) => {
        const card = el('div', 'cal-event' + (e.busy ? '' : ' free'));
        card.append(el('time', '', `${e.start} – ${e.end}`), el('span', '', e.title));
        col.append(card);
      });
      week.append(col);
    });
    body.append(week, el('p', 'meta cal-tip', 'Say "add practice to my calendar Saturday from 3 to 5", "I\'m busy until 5", or "I\'m free".'));
  });
})();
