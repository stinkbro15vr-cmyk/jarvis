// Calm background sounds, made right here with no downloads: rain, a thunderstorm, ocean waves, a campfire, wind,
// a spaceship hum, and white, pink or brown noise. "play rain sounds", "stop the sounds".
'use strict';
const Ambience = (() => {
  let ctx = null, master = null, playing = null, level = 0.5, ducked = false;
  const buffers = {};

  function noise(kind) {
    if (buffers[kind]) return buffers[kind];
    const rate = ctx.sampleRate, buffer = ctx.createBuffer(2, rate * 6, rate);
    for (let c = 0; c < 2; c++) {
      const d = buffer.getChannelData(c);
      let last = 0, b0 = 0, b1 = 0, b2 = 0, b3 = 0, b4 = 0, b5 = 0, b6 = 0;
      for (let i = 0; i < d.length; i++) {
        const w = Math.random() * 2 - 1;
        if (kind === 'brown') { last = (last + 0.02 * w) / 1.02; d[i] = last * 3.5; }
        else if (kind === 'pink') {
          b0 = 0.99886 * b0 + w * 0.0555179; b1 = 0.99332 * b1 + w * 0.0750759; b2 = 0.969 * b2 + w * 0.153852;
          b3 = 0.8665 * b3 + w * 0.3104856; b4 = 0.55 * b4 + w * 0.5329522; b5 = -0.7616 * b5 - w * 0.016898;
          d[i] = (b0 + b1 + b2 + b3 + b4 + b5 + b6 + w * 0.5362) * 0.11; b6 = w * 0.115926;
        } else d[i] = w * 0.5;
      }
      // fade the loop's ends together so it never clicks
      for (let i = 0; i < 2000; i++) { const k = i / 2000; d[i] = d[i] * k + d[d.length - 2000 + i] * (1 - k); }
    }
    return (buffers[kind] = buffer);
  }
  const loop = (kind) => { const s = ctx.createBufferSource(); s.buffer = noise(kind); s.loop = true; s.loopStart = 2000 / ctx.sampleRate; s.start(); return s; };
  const filter = (type, freq, q = 0.7) => { const f = ctx.createBiquadFilter(); f.type = type; f.frequency.value = freq; f.Q.value = q; return f; };
  const gain = (v) => { const g = ctx.createGain(); g.gain.value = v; return g; };
  // a slow wobble on a setting: waves rolling in, wind gusting
  const wobble = (param, base, depth, rate) => { param.value = base; const o = ctx.createOscillator(), g = gain(depth); o.frequency.value = rate; o.connect(g).connect(param); o.start(); return o; };
  const chain = (...nodes) => { nodes.reduce((a, b) => a.connect(b)); return nodes; };

  // short sounds now and then: rain drops, crackles in the fire, distant thunder
  function burst(out, kind, at, length, volume, low, high) {
    const s = ctx.createBufferSource(), f = filter(low ? 'lowpass' : 'bandpass', low || high, low ? 0.7 : 1.4), g = ctx.createGain();
    s.buffer = noise(kind);
    g.gain.setValueAtTime(0.0001, at);
    g.gain.exponentialRampToValueAtTime(volume, at + Math.min(0.4, length * 0.15));
    g.gain.exponentialRampToValueAtTime(0.0001, at + length);
    chain(s, f, g, out);
    s.start(at, Math.random() * 4, length + 0.1);
  }

  function build(kind, out) {
    const nodes = [], timers = [];
    const every = (ms, fn) => timers.push(setInterval(fn, ms));
    const bed = (noiseKind, type, freq, volume, q) => { const parts = chain(loop(noiseKind), filter(type, freq, q), gain(volume), out); nodes.push(...parts); return parts; };
    if (kind === 'rain' || kind === 'storm') {
      bed('pink', 'highpass', 450, 0.55);
      bed('brown', 'lowpass', 900, 0.4);
      every(90, () => { for (let i = 0; i < 3; i++) burst(out, 'white', ctx.currentTime + Math.random() * 0.09, 0.03, 0.02 + Math.random() * 0.05, 0, 2500 + Math.random() * 3500); });
      if (kind === 'storm') {
        const thunder = () => { burst(out, 'brown', ctx.currentTime + 0.05, 3 + Math.random() * 4, 0.9, 140 + Math.random() * 160); timers.push(setTimeout(thunder, 9000 + Math.random() * 14000)); };
        timers.push(setTimeout(thunder, 2500));
      }
    } else if (kind === 'ocean') {
      const [, low, swell] = bed('brown', 'lowpass', 700, 0.4);
      nodes.push(wobble(low.frequency, 800, 500, 0.09), wobble(swell.gain, 0.45, 0.3, 0.09));
      const [, , foam] = bed('pink', 'highpass', 1600, 0.12);
      nodes.push(wobble(foam.gain, 0.12, 0.1, 0.09));
    } else if (kind === 'fire') {
      bed('brown', 'lowpass', 450, 0.6);
      every(120, () => { if (Math.random() < 0.55) burst(out, 'white', ctx.currentTime + Math.random() * 0.1, 0.006 + Math.random() * 0.02, 0.08 + Math.random() * 0.25, 0, 1800 + Math.random() * 3000); });
    } else if (kind === 'wind') {
      const [, band, gust] = bed('pink', 'bandpass', 500, 0.5, 1.6);
      nodes.push(wobble(band.frequency, 550, 300, 0.05), wobble(gust.gain, 0.45, 0.3, 0.07));
    } else if (kind === 'space') {
      const low = filter('lowpass', 200), hum = gain(0.32);
      for (const hz of [41.2, 41.7, 82.6]) { const o = ctx.createOscillator(); o.type = 'sawtooth'; o.frequency.value = hz; o.connect(low); o.start(); nodes.push(o); }
      chain(low, hum, out);
      nodes.push(low, hum, wobble(low.frequency, 200, 70, 0.04));
      bed('brown', 'lowpass', 260, 0.45);
    } else {
      bed(kind === 'white' ? 'white' : kind, 'lowpass', kind === 'white' ? 9000 : 12000, kind === 'brown' ? 0.75 : 0.45);
    }
    return { stop() { timers.forEach((t) => { clearInterval(t); clearTimeout(t); }); nodes.forEach((n) => { try { n.stop?.(); n.disconnect(); } catch {} }); } };
  }

  const loudness = () => (ducked ? level * 0.3 : level);
  function play(kind) {
    ctx = ctx || new (window.AudioContext || window.webkitAudioContext)();
    ctx.resume?.();
    if (!master) { master = ctx.createGain(); master.gain.value = 0; master.connect(ctx.destination); }
    stop(true);
    const out = ctx.createGain();
    out.connect(master);
    playing = { kind, out, sound: build(kind, out) };
    master.gain.cancelScheduledValues(ctx.currentTime);
    master.gain.setTargetAtTime(loudness(), ctx.currentTime, 0.8); // a gentle fade in
  }
  function stop(now = false) {
    if (!playing) return;
    const old = playing;
    playing = null;
    if (now) { old.sound.stop(); old.out.disconnect(); return; }
    master.gain.setTargetAtTime(0, ctx.currentTime, 0.4);
    setTimeout(() => { old.sound.stop(); old.out.disconnect(); }, 1800);
  }
  function duck(on) {
    ducked = on;
    if (playing) master.gain.setTargetAtTime(loudness(), ctx.currentTime, 0.25);
  }
  return { play, stop: () => stop(false), duck, get on() { return Boolean(playing); }, get kind() { return playing?.kind; } };
})();
