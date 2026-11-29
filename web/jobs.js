// Jobs JARVIS does without you: the instructions, the tools they may use, and the finished reports.
'use strict';
(() => {
  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  };
  const button = (label, action, cls) => {
    const b = el('button', cls || '', label);
    b.type = 'button';
    b.addEventListener('click', () => { Sfx.play('click'); action(b); });
    return b;
  };

  Panels.custom('jobs', (d) => {
    const { body } = Panels.frame('jobs', 'Jobs', 560);
    body.append(el('h4', 'job-head', 'Instructions'));
    if (!d.jobs.length) body.append(el('p', 'meta', 'Nothing yet. Add one below, or just say it.'));
    for (const job of d.jobs) {
      const card = el('div', 'job-card');
      const top = el('div', 'job-top');
      top.append(el('b', '', job.title), el('span', 'job-when', job.when));
      const uses = el('div', 'job-uses');
      for (const name of job.uses) uses.append(el('span', '', name));
      const row = el('div', 'pop-row');
      row.append(button('Run now', () => send(`run job ${job.id}`)),
        button('Delete', (b) => {
          // twice, so one slip doesn't lose it
          if (b.dataset.sure) send(`delete job ${job.id}`);
          else { b.dataset.sure = '1'; b.textContent = 'Click again to delete'; }
        }));
      card.append(top, el('p', 'job-what', job.what), uses, row);
      body.append(card);
    }
    const form = el('form', 'job-new');
    const words = el('input');
    words.placeholder = 'every Monday at 9 research new VR games and write me a summary';
    words.setAttribute('aria-label', 'New job');
    const add = el('button', 'go', 'Add');
    add.type = 'submit';
    form.append(words, add);
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      if (words.value.trim()) { Sfx.play('click'); send(words.value.trim()); }
    });
    body.append(form, el('h4', 'job-head', 'Tools jobs may use'));
    const tools = el('div', 'job-tools');
    for (const tool of d.tools) {
      const chip = button(tool.name, () => send(`turn ${tool.on ? 'off' : 'on'} ${tool.key === 'list' ? 'reminders' : tool.key} for jobs`),
        tool.on ? 'on' : '');
      chip.setAttribute('aria-pressed', String(tool.on));
      chip.append(el('i'));
      tools.append(chip);
    }
    body.append(tools, el('p', 'meta', 'Jobs only read, and write a report. They never send, delete or click anything.'));
    if (d.reports.length) {
      const row = el('div', 'pop-row');
      row.append(button('Latest report', () => send('show my report')),
        button('Reports folder', () => Panels.action({ action: 'job_folder' })));
      body.append(row);
    }
  });

  Panels.custom('jobreport', (d) => {
    const { body } = Panels.frame('jobreport', 'Report ready', 620);
    const text = el('div', 'job-report');
    for (const line of d.text.split('\n')) text.append(el('p', '', line));
    if (d.links?.length) text.append(el('p', ''), el('p', '', 'Where I looked:'));
    for (const source of d.links || []) {
      if (!/^https?:\/\//.test(source.url)) continue;
      const link = el('a', '', source.title);
      link.href = source.url;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      text.append(link);
    }
    const row = el('div', 'pop-row');
    row.append(button('Read it to me', () => send('read my report')), button('All jobs', () => send('show my jobs')),
      button('Reports folder', () => Panels.action({ action: 'job_folder' })));
    const used = [d.used?.length ? `Used: ${d.used.join(', ')}.` : '', d.file ? `Saved in Documents, JARVIS, Jobs.` : '']
      .filter(Boolean).join(' ');
    body.append(el('h3', '', d.title), text, el('p', 'meta', `${used} Check facts before you rely on them.`), row);
  });
})();
