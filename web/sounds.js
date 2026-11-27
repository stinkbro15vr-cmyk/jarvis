// Sounds. Recorded effects in web/sounds are used when they're there. Without them JARVIS keeps
// quiet except for a few soft, deep effects made here, so the screen never beeps or dings at you.
'use strict';
const Sfx = (() => {
  // which recordings each moment uses: [file, delay in seconds, volume]
  const FILES = {
    boot: [['wake-sweep', 0, 0.55], ['zoom-in', 1.9, 0.45]],
    wake: [['wake-sweep', 0, 0.7]],
    listen: [['zoom-in', 0, 0.55]],
    send: [['transition', 0, 0.45]],
    sleep: [['zoom-out', 0, 0.7]],
    scan: [['calculations', 0, 0.55]],
    alert: [['zoom-in', 0, 0.8], ['zoom-in', 0.45, 0.8]],
    error: [['reject', 0, 0.5]],
    click: [['click', 0, 0.4]],
    party: [['wake-sweep', 0, 0.7], ['transition', 0.3, 0.6]],
    calm: [['zoom-out', 0, 0.4]],
  };

  // the user's own picks, saved in this browser: moment -> one file, or 'none'
  const SOUNDS = ['wake-sweep', 'zoom-in', 'zoom-out', 'transition', 'click', 'calculations', 'reject', 'cinematic-sweep', 'power-up', 'alert',
    'tech-bleep', 'bleep-confirm', 'cyber-yes', 'system-loading', 'interface-expand', 'interface-zoom', 'space-intro', 'air-swoosh', 'stomp-impact', 'transition-sweep', 'metal-sweep', 'scifi-swell', 'machine-on'];
  const picks = () => { try { return JSON.parse(localStorage.getItem('jarvis.sounds')) || {}; } catch { return {}; } };
  const partsFor = (moment) => {
    const mine = picks()[moment];
    if (mine) return mine === 'none' ? [] : [[mine, 0, 0.7]];
    return FILES[moment] || [];
  };

  function build(ctx) {
    const master = ctx.createGain();
    const glue = ctx.createDynamicsCompressor();
    glue.threshold.value = -14; glue.ratio.value = 3; glue.release.value = 0.25;
    master.connect(glue).connect(ctx.destination);
    // a soft room around every sound, so they feel big and cinematic instead of flat
    const room = ctx.createConvolver();
    const echo = ctx.createBuffer(2, Math.floor(ctx.sampleRate * 1.6), ctx.sampleRate);
    for (let c = 0; c < 2; c++) {
      const d = echo.getChannelData(c);
      for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / d.length) ** 3.2;
    }
    room.buffer = echo;
    const wet = ctx.createGain();
    wet.gain.value = 0.14;
    const low = ctx.createBiquadFilter(); // the echo stays warm, never hissy
    low.type = 'lowpass'; low.frequency.value = 5200;
    master.connect(room).connect(low).connect(wet).connect(glue);
    const buffers = {};
    const lastPlayed = {};

    const noise = ctx.createBuffer(1, ctx.sampleRate * 3, ctx.sampleRate);
    const grain = noise.getChannelData(0);
    for (let i = 0; i < grain.length; i++) grain[i] = Math.random() * 2 - 1;

    function shape(t, attack, release, volume) {
      const g = ctx.createGain();
      g.gain.setValueAtTime(0.0001, t);
      g.gain.exponentialRampToValueAtTime(volume, t + attack);
      g.gain.exponentialRampToValueAtTime(0.0001, t + attack + release);
      g.connect(master);
      return g;
    }
    // a deep, smooth tone that glides
    function deep(at, from, to, attack, release, volume) {
      const t = ctx.currentTime + at;
      const osc = ctx.createOscillator();
      osc.frequency.setValueAtTime(from, t);
      osc.frequency.exponentialRampToValueAtTime(to, t + attack + release);
      osc.connect(shape(t, attack, release, volume));
      osc.start(t);
      osc.stop(t + attack + release + 0.05);
    }
    // soft moving air
    function air(at, from, to, attack, release, volume) {
      const t = ctx.currentTime + at;
      const source = ctx.createBufferSource();
      source.buffer = noise;
      const filter = ctx.createBiquadFilter();
      filter.type = 'lowpass';
      filter.frequency.setValueAtTime(from, t);
      filter.frequency.exponentialRampToValueAtTime(to, t + attack + release);
      source.connect(filter).connect(shape(t, attack, release, volume));
      source.start(t);
      source.stop(t + attack + release + 0.05);
    }

    // used only while the recording for that moment is missing
    const fallback = {
      boot() { deep(0, 40, 110, 1.4, 1.2, 0.35); air(0, 120, 2400, 1.7, 0.7, 0.12); deep(1.9, 90, 38, 0.02, 1.4, 0.5); },
      sleep() { deep(0, 130, 35, 0.05, 1.3, 0.25); air(0, 1800, 100, 0.05, 1.2, 0.08); },
    };

    return {
      async load(folder) {
        const names = SOUNDS;
        await Promise.all(names.map(async (name) => {
          try {
            const r = await fetch(`${folder}/${name}.mp3`);
            if (r.ok) buffers[name] = await ctx.decodeAudioData(await r.arrayBuffer());
          } catch {}
        }));
        return Object.keys(buffers).length;
      },
      play(moment) {
        if (picks()[moment] === 'none') return;
        // the same sound twice at once just sounds like a glitch
        if (ctx.currentTime - (lastPlayed[moment] || -1) < 0.09) return;
        lastPlayed[moment] = ctx.currentTime;
        const parts = partsFor(moment).filter(([file]) => buffers[file]);
        if (!parts.length) { if (fallback[moment]) fallback[moment](); return; }
        this.parts(parts);
      },
      parts(parts) {
        for (const [file, delay, volume] of parts.filter(([file]) => buffers[file])) {
          const source = ctx.createBufferSource();
          const gain = ctx.createGain();
          source.buffer = buffers[file];
          // a touch of natural variety, so repeats never sound machine-made, and a smooth start with no click
          source.playbackRate.value = 1 + (Math.random() - 0.5) * 0.05;
          const at = ctx.currentTime + delay;
          gain.gain.setValueAtTime(0, at);
          gain.gain.linearRampToValueAtTime(volume * (0.92 + Math.random() * 0.12), at + 0.008);
          source.connect(gain).connect(master);
          source.start(at);
        }
      },
      // turn the effects down while JARVIS is talking
      duck: (down) => master.gain.setTargetAtTime(down ? 0.25 : 1, ctx.currentTime, 0.15),
      moments: Object.keys(FILES),
    };
  }

  let live = null;
  let liveContext = null;
  return {
    build,
    init(ctx) { if (!live) { live = build(ctx); liveContext = ctx; live.load('/sounds'); } },
    play(moment) { if (live && liveContext.state === 'running') live.play(moment); },
    duck(down) { if (live) live.duck(down); },
    sounds: SOUNDS,
    reload: () => (live ? live.load('/sounds') : Promise.resolve(0)),
    preview(file) { if (live) { liveContext.resume(); live.parts([[file, 0, 0.7]]); } },
    pick(moment, file) {
      const mine = picks();
      if (file) mine[moment] = file; else delete mine[moment];
      localStorage.setItem('jarvis.sounds', JSON.stringify(mine));
    },
    picked: (moment) => picks()[moment] || '',
  };
})();
