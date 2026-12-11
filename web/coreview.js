// Puts the JARVIS core (core.js) on the sleep screen and in the middle of the main screen, and keeps it in step with
// him: listening, thinking, speaking (with his real voice), game mode, and a power-up whenever he wakes or sleeps.
'use strict';
window.CoreView = (() => { // on window, so scene.js can see it and stop drawing the old picture
  const $ = (id) => document.getElementById(id);
  const lite = () => document.body.classList.contains('lite');
  let main = null, rest = null, spectrumFn = () => null, said = 'idle';

  // listen in on the old picture-maker's state and voice, so nothing else has to change
  const setState = Scene.setState, listenTo = Scene.listenTo;
  Scene.setState = (s) => { setState(s); said = s; };
  Scene.listenTo = (levelFn, specFn) => { listenTo(levelFn, specFn); spectrumFn = specFn; };

  function start() {
    if (main || !$('orb') || !$('sleepOrb')) return;
    main = Core.create($('orb'), { mode: 'core', lite: lite() });
    rest = Core.create($('sleepOrb'), { mode: 'sleep', lite: lite() });
    document.body.classList.add('newcore');
    const sleep = $('sleep');
    const swap = () => {
      const asleep = !sleep.hidden;
      rest.paused = !asleep; main.paused = asleep;
      (asleep ? rest : main).boot(); // the rings power up each time
    };
    new MutationObserver(swap).observe(sleep, { attributes: true, attributeFilter: ['hidden'] });
    swap();
    setInterval(() => {
      main.lite = rest.lite = lite();
      const gaming = !!window.gaming;
      main.state = said === 'idle' && gaming ? 'game' : said;
      rest.state = gaming ? 'game' : 'idle';
      // you talking to him (heard on this PC) lights up his listening ring
      main.mic = typeof Hear !== 'undefined' && Hear.talkingNow ? 0.55 + Math.random() * 0.3 : Math.max(0, main.mic - 0.1);
    }, 100);
    (function voice() { // his voice, as it plays
      const sp = said === 'speaking' ? spectrumFn() : null;
      main.spectrum = sp;
      if (sp) { let sum = 0; for (let i = 0; i < 24; i++) sum += sp[i]; main.voice = Math.min(1, sum / 24 / 160); } else main.voice *= 0.85;
      requestAnimationFrame(voice);
    })();
  }

  // the real numbers on the sleep screen's edges
  function data(d) {
    if (!rest || !d) return;
    const s = d.system || {}, w = d.weather, next = (d.agenda || [])[0];
    rest.data = {
      cpu: s.cpu, mem: s.ram, gpu: typeof s.gpu === 'number' ? s.gpu : null, disk: s.disk,
      weather: w ? `${w.temp}° ${w.sky}  //  H ${w.high}° L ${w.low}°` : '',
      next: next ? `${next.title} ${next.when}` : 'NOTHING PLANNED',
      log: [window.earsStatus === 'on' ? 'EARS: LOCAL // GPU' : 'EARS: SPEECH SERVICE', d.gaming ? 'GAME DETECTED' : 'ALL SYSTEMS NOMINAL'],
    };
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
  return { data, get main() { return main; }, get rest() { return rest; } };
})();
