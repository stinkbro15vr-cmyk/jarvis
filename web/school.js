// School: what's due, from the user's own school calendar (school.py), and a plain card for short instructions.
'use strict';
(() => {
  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  };

  Panels.custom('homework', (d) => {
    const span = d.days === 0 ? 'today' : d.days === 1 ? 'by tomorrow' : `in the next ${d.days} days`;
    const { body } = Panels.frame('homework', `Due ${span}`, 460);
    if (!d.items.length) body.append(el('p', 'meta', 'Nothing due. Nice.'));
    d.items.forEach((item, i) => {
      const row = el('article', 'hw-item');
      row.style.animationDelay = `${i * 0.05}s`;
      const top = el('div', 'hw-top');
      top.append(el('b', '', item.title), el('span', 'hw-when', item.when));
      row.append(top);
      if (item.course) row.append(el('small', 'hw-course', item.course));
      body.append(row);
    });
    body.append(el('p', 'meta', 'From your school calendar. Read only.'));
  });

  Panels.custom('say', (d) => {
    const { body } = Panels.frame('say', d.title || 'JARVIS', 440);
    body.append(el('p', 'say-text', d.text || ''));
  });
})();
