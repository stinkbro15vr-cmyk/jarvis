// The fabricator: watch JARVIS write a game, website or app line by line, then play it right here.
'use strict';
(() => {
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
  const button = (label, run) => { const b = el('button', '', label); b.type = 'button'; b.addEventListener('click', () => { Sfx.play('click'); run(b); }); return b; };
  // Built pages run in a locked box where the browser's own saving is blocked, so they get a stand-in that keeps
  // their saves (high scores, to-do items) with JARVIS instead. One line, so error line numbers still match.
  const saved = (title) => { try { return JSON.parse(localStorage.getItem('fab-store:' + title) || '{}'); } catch { return {}; } };
  const keeper = (title) => '<script>(function(){try{localStorage.length;return}catch(e){}var d=' + JSON.stringify(saved(title)).replace(/</g, '\\u003c') +
    ";function put(){parent.postMessage({fabStore:d},'*')}var s={getItem:function(k){k=String(k);return Object.prototype.hasOwnProperty.call(d,k)?d[k]:null}," +
    'setItem:function(k,v){d[String(k)]=String(v);put()},removeItem:function(k){delete d[String(k)];put()},clear:function(){d={};put()},key:function(i){return Object.keys(d)[i]||null}};' +
    "Object.defineProperty(s,'length',{get:function(){return Object.keys(d).length}});try{Object.defineProperty(window,'localStorage',{value:s,configurable:true})}catch(e){}" +
    "try{Object.defineProperty(window,'sessionStorage',{value:s,configurable:true})}catch(e){}})();<\/script>";
  // every sound a built page makes goes through one volume knob: quiet by default, and the Sound button mutes it
  let volume = (() => { try { return Number(localStorage.getItem('fab-volume') ?? 0.3); } catch { return 0.3; } })();
  const quiet = () => "<script>(function(){var v=" + volume + ",gs=[],els=[];var A=window.AudioContext||window.webkitAudioContext;" +
    "if(A){var real=Object.getOwnPropertyDescriptor((window.BaseAudioContext||A).prototype,'destination').get;var W=function(o){var c=new A(o);var g=c.createGain();g.gain.value=v;g.connect(real.call(c));" +
    "try{Object.defineProperty(c,'destination',{value:g})}catch(e){}gs.push(g);return c};W.prototype=A.prototype;window.AudioContext=W;window.webkitAudioContext=W}" +
    "var P=window.HTMLMediaElement&&HTMLMediaElement.prototype.play;if(P)HTMLMediaElement.prototype.play=function(){this.volume=Math.min(this.volume,v);return P.apply(this,arguments)};" +
    "addEventListener('message',function(e){if(e.data&&typeof e.data.fabVolume==='number'){v=e.data.fabVolume;gs.forEach(function(g){g.gain.value=v});" +
    "[].forEach.call(document.querySelectorAll('audio,video'),function(m){m.volume=Math.min(m.volume||1,v)})}})})();<\/script>";
  const withHead = (html, extra) => (/<head[^>]*>/i.test(html) ? html.replace(/<head[^>]*>/i, (h) => h + extra) : extra + html);
  addEventListener('message', (e) => {
    const view = document.querySelector('.fab-view');
    if (!view || e.source !== view.contentWindow || !e.data?.fabStore) return;
    try { localStorage.setItem('fab-store:' + view.dataset.title, JSON.stringify(e.data.fabStore).slice(0, 200000)); } catch { /* full */ }
  });
  const STEPS = ['Planning', 'Laying out the page', 'Styling it', 'Writing the logic', 'Building the parts', 'Adding animation', 'Adding sound', 'Saving progress', 'Testing', 'Done'];

  Panels.custom('build', (d) => {
    const open = Panels.win('build');
    if (open?.update && open.job === d.job) { open.update(d); return; }
    const { win, body } = Panels.frame('build', `Fabricator · ${d.title}`, 1320);
    win.job = d.job;
    const stage = el('div', 'fab-stage');
    const code = el('pre', 'fab-code');
    const side = el('aside', 'fab-side');
    const ring = el('div', 'fab-ring');
    ring.innerHTML = '<svg viewBox="0 0 120 120"><circle cx="60" cy="60" r="52" class="track"/><circle cx="60" cy="60" r="52" class="fill"/><circle cx="60" cy="60" r="40" class="spin"/></svg><b>0%</b>';
    const status = el('div', 'fab-status', d.stage);
    const steps = el('ol', 'fab-steps');
    STEPS.slice(0, -1).forEach((s) => steps.append(el('li', '', s)));
    const stats = el('div', 'fab-stats');
    side.append(ring, status, steps, stats);
    // the live preview: the page as it is so far, drawn every second or so with its scripts switched off. Two frames
    // take turns so it never flashes white while the next one loads.
    const preview = el('div', 'fab-preview');
    const glass = [el('iframe'), el('iframe')];
    glass.forEach((g) => { g.setAttribute('sandbox', 'allow-scripts'); g.setAttribute('tabindex', '-1'); preview.append(g); });
    preview.append(el('span', 'fab-live', 'Live preview'));
    let front = 0, drawn = 0, drawnAt = 0;
    const paint = (html) => {
      const back = glass[1 - front];
      back.onload = () => { back.classList.add('on'); glass[front].classList.remove('on'); front = 1 - front; };
      back.srcdoc = withHead(html, keeper('preview:' + d.title) + quiet().replace('var v=' + volume, 'var v=0'));
    };
    stage.append(code, preview, side);
    const row = el('div', 'pop-row');
    body.append(stage, row);
    let typed = '', target = '', started = performance.now(), done = false, frame = null;
    // the code types itself out a little behind what has arrived, so it reads like someone writing it
    const type = () => {
      if (!win.isConnected) return;
      if (typed.length < target.length) {
        typed = target.slice(0, typed.length + Math.max(6, Math.ceil((target.length - typed.length) / 18)));
        code.textContent = typed.slice(-6000);
        code.scrollTop = code.scrollHeight;
      }
      const lines = (target.match(/\n/g) || []).length;
      const guess = Math.min(97, Math.round(Math.sqrt(target.length / 140) * 10));
      ring.querySelector('b').textContent = done ? '100%' : `${guess}%`;
      ring.querySelector('.fill').style.strokeDashoffset = 327 * (1 - (done ? 1 : guess / 100));
      // redraw the preview once a page has started and enough new code has arrived
      if (target.length - drawn > 400 && performance.now() - drawnAt > 1100 && /<(body|style|div|section|canvas)/i.test(target)) {
        drawn = target.length; drawnAt = performance.now();
        paint(target);
      }
      stats.textContent = `${lines} lines · ${(target.length / 1024).toFixed(1)} KB · ${Math.round((performance.now() - started) / 1000)}s`;
      frame = requestAnimationFrame(type);
    };
    type();
    win.update = (n) => {
      if (n.restart) { target = ''; typed = ''; drawn = 0; done = false; if (n.stage !== 'Writing') started = performance.now(); win.classList.remove('fab-debug'); }
      if (n.more) target += n.more;
      status.textContent = n.stage;
      if (n.stage === 'Debugging') win.classList.add('fab-debug');
      const at = STEPS.indexOf(n.stage);
      [...steps.children].forEach((li, i) => { li.className = i < at ? 'done' : i === at ? 'now' : ''; });
      if (n.failed) { status.textContent = 'Something went wrong'; win.classList.add('fab-failed'); return; }
      if (!n.done) return;
      done = true;
      target = n.html;
      if (n.show) { [...steps.children].forEach((li) => { li.className = 'done'; }); Sfx.play('wake'); setTimeout(() => show(n), 700); return; }
      test(n);
    };
    // before showing it, JARVIS plays it once in a hidden copy: loads it, presses its first button and Space, and
    // listens for errors. Anything that breaks goes back to be fixed.
    function test(n) {
      const probe = '<script>(function(){var errs=[];function r(m){if(errs.length<8)errs.push(String(m).slice(0,240))}' +
        "addEventListener('submit',function(e){e.preventDefault()},true);addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('a[href]');if(a&&!/^#/.test(a.getAttribute('href')))e.preventDefault()},true);" +
        "addEventListener('pagehide',function(){parent.postMessage({fabLeft:1},'*')});" +
        "addEventListener('error',function(e){r((e.message||'Error')+(e.lineno?' (line '+e.lineno+')':''))});" +
        "addEventListener('unhandledrejection',function(e){r('Unhandled promise: '+((e.reason&&e.reason.message)||e.reason))});" +
        "addEventListener('load',function(){setTimeout(function(){try{var all=[].slice.call(document.querySelectorAll('button,[role=button],.btn,a.button,input[type=button]')).filter(function(x){return x.offsetParent!==null&&x.type!=='submit'});var b=all.filter(function(x){return /start|play|begin|go\b/i.test(x.textContent)})[0]||all[0];if(b)b.click();" +
        "document.dispatchEvent(new KeyboardEvent('keydown',{code:'Space',key:' ',keyCode:32,bubbles:true}));var c=document.querySelector('canvas');if(c){c.dispatchEvent(new MouseEvent('mousedown',{bubbles:true}));c.dispatchEvent(new MouseEvent('click',{bubbles:true}));}}catch(e){r(e.message)}" +
        "setTimeout(function(){parent.postMessage({fabTest:1,errors:errs},'*')},2000)},700);parent.postMessage({fabLoaded:1},'*')});})();<\/script>";
      // on the same line as <head>, so the line numbers in any errors still match the real file
      const html = withHead(n.html, probe + keeper(n.title) + quiet().replace('var v=' + volume, 'var v=0'));
      const box = el('iframe');
      box.setAttribute('sandbox', 'allow-scripts allow-forms');
      box.style.cssText = 'position:fixed;left:-3000px;top:0;width:1000px;height:700px;opacity:0;pointer-events:none';
      let over = false;
      const finish = (errors) => {
        if (over) return;
        over = true;
        removeEventListener('message', heard);
        box.remove();
        Panels.action({ action: 'build_tested', job: n.job || win.job, errors: errors.join('\n') });
      };
      let loaded = false;
      const heard = (e) => {
        if (e.source !== box.contentWindow) return;
        if (e.data?.fabLoaded) loaded = true;
        if (e.data?.fabLeft) loaded = false; // it went to another page: not a freeze
        if (e.data?.fabTest) finish(e.data.errors || []);
      };
      addEventListener('message', heard);
      document.body.append(box);
      box.srcdoc = html;
      // it loaded but never reported back: it froze (an endless loop) once its button was pressed
      setTimeout(() => finish(loaded ? ['The page froze and stopped responding after its first button was clicked (probably an endless loop).'] : []), 9000);
    }
    // finished: the real thing, playable, in a locked box
    function show(n) {
      cancelAnimationFrame(frame);
      win.querySelector('.pop-bar span').textContent = `${n.kind === 'game' ? 'Arcade' : n.kind === 'website' ? 'Website' : 'App'} · ${n.title}`;
      const view = el('iframe', 'fab-view');
      view.setAttribute('sandbox', 'allow-scripts allow-pointer-lock allow-forms allow-modals');
      view.dataset.title = n.title;
      const page = () => withHead(n.html, keeper(n.title) + quiet());
      view.srcdoc = page();
      stage.replaceWith(view);
      row.replaceChildren(button(n.kind === 'game' ? 'Play again' : 'Reload', () => { view.srcdoc = page(); }),
        button(volume ? 'Sound: on' : 'Sound: off', (b) => {
          volume = volume ? 0 : 0.3;
          try { localStorage.setItem('fab-volume', String(volume)); } catch { /* fine */ }
          view.contentWindow?.postMessage({ fabVolume: volume }, '*');
          b.textContent = volume ? 'Sound: on' : 'Sound: off';
        }),
        button('Full screen', () => (view.requestFullscreen?.() || win.classList.toggle('big'))),
        button('Open in browser', () => Panels.action({ action: 'open_site', folder: n.folder })),
        el('span', 'meta', 'Say “change it so …” to change it'));
      setTimeout(() => view.focus(), 300);
    }
    win.update(d);
    win.cleanup = () => cancelAnimationFrame(frame);
  });

  // the Arcade: everything JARVIS has built, each with a live miniature. Click one to bring it back.
  Panels.custom('arcade', (d) => {
    const { body } = Panels.frame('arcade', `Arcade · ${d.items.length} builds`, 1000);
    const grid = el('div', 'arcade-grid');
    d.items.forEach((item, i) => {
      const card = el('button', 'arcade-card');
      card.type = 'button';
      card.style.animationDelay = `${i * 0.05}s`;
      const shot = el('div', 'arcade-shot');
      const mini = el('iframe');
      mini.setAttribute('sandbox', '');
      mini.setAttribute('tabindex', '-1');
      mini.loading = 'lazy';
      mini.srcdoc = item.html;
      shot.append(mini);
      const tag = el('span', 'arcade-kind ' + item.kind, item.kind === 'game' ? 'Game' : item.kind === 'website' ? 'Website' : 'App');
      card.append(shot, tag, el('b', '', item.title), el('small', '', item.when));
      card.addEventListener('click', async () => {
        Sfx.play('click');
        const r = await Panels.action({ action: 'build_open', folder: item.folder });
        if (r.panel) Panels.show(r.panel);
      });
      grid.append(card);
    });
    body.append(grid);
  });

  // the newest texts (on the Mac, read straight from Messages)
  Panels.custom('texts', (d) => {
    const { body } = Panels.frame('texts', d.who ? `Messages · ${d.who}` : 'Messages', 460);
    if (!d.messages.length) body.append(el('p', 'meta', 'No new texts.'));
    d.messages.forEach((m, i) => {
      const box = el('div', 'text-msg' + (m.new ? ' new' : ''));
      box.style.animationDelay = `${i * 0.06}s`;
      box.append(el('b', '', m.from), el('span', '', m.text), el('small', '', m.at + (m.new ? ' · new' : '')));
      body.append(box);
    });
  });
})();
