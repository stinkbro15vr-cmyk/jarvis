// The call helper's script: what to say, in big lines you can read while you talk.
'use strict';
(() => {
  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  };
  const button = (label, say, cls) => {
    const b = el('button', cls || '', label);
    b.type = 'button';
    b.addEventListener('click', () => { Sfx.play('click'); send(say); });
    return b;
  };

  Panels.custom('callscript', (d) => {
    const { body } = Panels.frame('callscript', 'Call helper', 520);
    const lines = el('ol', 'call-lines');
    for (const line of d.lines) {
      const asked = /^if they ask/i.test(line);
      lines.append(el('li', asked ? 'if' : '', line));
    }
    const row = el('form', 'pop-row call-row');
    let number = null;
    if (!d.number) {
      number = el('input');
      number.type = 'tel';
      number.placeholder = 'Phone number';
      number.setAttribute('aria-label', 'Phone number');
      row.append(number);
    }
    const start = el('button', 'go', 'Start the call');
    start.type = 'submit';
    row.addEventListener('submit', (e) => {
      e.preventDefault();
      Sfx.play('click');
      if (!number) send('start the call');
      else if (number.value.replace(/\D/g, '').length >= 7) send(`the number is ${number.value.replace(/[^\d+ ()-]/g, '')}`);
      else number.focus();
    });
    row.append(start, button('Read it to me', 'read the script'), button('Done', "i'm done"));
    body.append(el('h3', '', `Calling ${d.who}`), lines, row,
      el('p', 'meta', 'You do the talking. Say "add" and something else to change the script.'));
  });
})();
