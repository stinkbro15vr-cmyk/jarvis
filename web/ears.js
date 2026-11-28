// Backup ears: when the browser's speech service can't be reached, record the words and let
// JARVIS's free AI write them down. Used only while you're talking to him.
'use strict';
const Ears = (() => {
  let live = null;

  function wav(chunks, rate) {
    const total = chunks.reduce((n, c) => n + c.length, 0);
    const all = new Float32Array(total);
    let at = 0;
    for (const c of chunks) { all.set(c, at); at += c.length; }
    const step = rate / 16000, count = Math.floor(total / step);
    const view = new DataView(new ArrayBuffer(44 + count * 2));
    const text = (o, s) => [...s].forEach((ch, i) => view.setUint8(o + i, ch.charCodeAt(0)));
    text(0, 'RIFF'); view.setUint32(4, 36 + count * 2, true); text(8, 'WAVEfmt '); view.setUint32(16, 16, true);
    view.setUint16(20, 1, true); view.setUint16(22, 1, true); view.setUint32(24, 16000, true); view.setUint32(28, 32000, true);
    view.setUint16(32, 2, true); view.setUint16(34, 16, true); text(36, 'data'); view.setUint32(40, count * 2, true);
    for (let i = 0; i < count; i++) {
      // average the samples that fall into this one, so shrinking doesn't add hiss
      let sum = 0, n = 0;
      for (let k = Math.floor(i * step); k < Math.floor((i + 1) * step) && k < total; k++) { sum += all[k]; n++; }
      view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, n ? sum / n : 0)) * 32767, true);
    }
    return view.buffer;
  }
  function base64(buffer) {
    const bytes = new Uint8Array(buffer);
    let out = '';
    for (let i = 0; i < bytes.length; i += 32768) out += String.fromCharCode(...bytes.subarray(i, i + 32768));
    return btoa(out);
  }

  // hooks: level(0..1), done(words), problem(text). handsFree stops by itself when you go quiet.
  async function start(handsFree, hooks, patience = 7000) {
    if (live) return false;
    const session = { cancelled: false, stop: () => { session.wanted = true; } };
    live = session;
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    } catch {
      live = null;
      hooks.problem('Microphone blocked. Allow it from the icon at the top of the window.');
      return false;
    }
    const ctx = new AudioContext();
    await ctx.resume().catch(() => {});
    const source = ctx.createMediaStreamSource(stream);
    const tap = ctx.createScriptProcessor(4096, 1, 1);
    const chunks = [];
    const began = performance.now();
    let spoke = 0, loudest = 0, floor = 0.01;
    const finish = async () => {
      if (live !== session) return;
      live = null;
      tap.onaudioprocess = null;
      stream.getTracks().forEach((t) => t.stop());
      const rate = ctx.sampleRate;
      ctx.close();
      if (session.cancelled) return;
      if (loudest < 0.012 || !chunks.length) { hooks.done(''); return; }
      hooks.thinking();
      try {
        const r = await fetch('/api/listen', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ audio: base64(wav(chunks, rate)) }) });
        const data = await r.json();
        if (data.error) hooks.problem(data.error); else hooks.done(data.text || '');
      } catch {
        hooks.problem('I couldn’t reach my backup ears. Check the internet.');
      }
    };
    session.finish = finish;
    tap.onaudioprocess = (e) => {
      const data = e.inputBuffer.getChannelData(0);
      chunks.push(new Float32Array(data));
      let sum = 0;
      for (const v of data) sum += v * v;
      const level = Math.sqrt(sum / data.length), now = performance.now();
      loudest = Math.max(loudest, level);
      hooks.level(Math.min(1, level * 8));
      if (level > Math.max(0.018, floor * 3)) spoke = now; else floor = floor * 0.9 + level * 0.1;
      const quiet = handsFree && ((spoke && now - spoke > 750) || (!spoke && now - began > patience));
      if (session.wanted || quiet || now - began > 15000) finish();
    };
    source.connect(tap);
    tap.connect(ctx.destination);
    return true;
  }

  return {
    start, wav, base64,
    stop() { if (live) { if (live.finish) live.finish(); else live.stop(); } },
    cancel() { if (live) { live.cancelled = true; if (live.finish) live.finish(); else live = null; } },
    get on() { return !!live; },
  };
})();
