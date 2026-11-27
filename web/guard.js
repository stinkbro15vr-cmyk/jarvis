// Guard mode: after a ten-second countdown, the camera watches for movement and the microphone for sudden noise.
// A red badge shows the whole time. Everything stays in this window: nothing is saved or sent anywhere.
'use strict';
const Guard = (() => {
  let run = null;
  let alerts = [];

  const badge = (text) => {
    let box = $('guardBadge');
    if (!box) {
      box = document.createElement('div');
      box.id = 'guardBadge';
      box.className = 'guard-badge';
      document.body.append(box);
    }
    box.textContent = text;
  };
  const clock = (t) => new Date(t).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });

  async function open(kind) {
    try {
      return await navigator.mediaDevices.getUserMedia(kind === 'video' ? { video: { width: 320, height: 240 } }
        : { audio: { echoCancellation: true, noiseSuppression: false, autoGainControl: false } });
    } catch { return null; }
  }

  // how much of the picture changed, ignoring the whole room getting lighter or darker
  function moved(before, after) {
    let shift = 0;
    for (let i = 0; i < after.length; i++) shift += after[i] - before[i];
    shift /= after.length;
    let changed = 0;
    for (let i = 0; i < after.length; i++) if (Math.abs(after[i] - before[i] - shift) > 26) changed++;
    return changed / after.length;
  }

  function alarm(mine, what) {
    if (run !== mine || Date.now() - mine.last < 15000) return;
    mine.last = Date.now();
    const picture = mine.video ? mine.shot.toDataURL('image/jpeg', 0.7) : null;
    // if that was you talking to JARVIS, it isn't an intruder
    setTimeout(() => {
      if (run !== mine || (what === 'heard something' && (busy || listening || Hear.hasWords || Date.now() - lastSent < 5000))) return;
      alerts.push({ at: Date.now(), what, picture });
      alerts = alerts.slice(-12);
      badge(`● GUARD MODE · ${alerts.length} alert${alerts.length === 1 ? '' : 's'} · last ${clock(Date.now())}`);
      document.body.classList.add('guard-alert');
      setTimeout(() => document.body.classList.remove('guard-alert'), 4000);
      initAudio();
      Sfx.play('alert');
      if (!busy && state === 'idle') {
        const words = `Intruder alert. I ${what}.`;
        showExchange('', words);
        speak(words);
      }
    }, 1800);
  }

  function watch(mine) {
    if (run !== mine) return;
    // movement
    if (mine.video && mine.video.videoWidth) {
      mine.shot.width = 320;
      mine.shot.height = 240;
      mine.shot.getContext('2d').drawImage(mine.video, 0, 0, 320, 240);
      const small = mine.small.getContext('2d', { willReadFrequently: true });
      small.drawImage(mine.video, 0, 0, 64, 48);
      const data = small.getImageData(0, 0, 64, 48).data;
      const grey = new Float32Array(64 * 48);
      for (let i = 0; i < grey.length; i++) grey[i] = data[i * 4] * 0.3 + data[i * 4 + 1] * 0.6 + data[i * 4 + 2] * 0.1;
      if (mine.before) {
        mine.motion = moved(mine.before, grey) > 0.04 ? mine.motion + 1 : 0;
        if (mine.motion >= 2) { mine.motion = 0; alarm(mine, 'saw movement'); }
      }
      mine.before = grey;
    }
    // sudden noise, compared with how loud the room normally is (his own voice and music don't count)
    if (mine.ear) {
      mine.ear.getFloatTimeDomainData(mine.wave);
      let sum = 0;
      for (const v of mine.wave) sum += v * v;
      const level = Math.sqrt(sum / mine.wave.length);
      if (state === 'speaking' || window.songPlaying || Ambience.on) mine.quietUntil = Date.now() + 3000;
      if (Date.now() > mine.quietUntil) {
        mine.noise = level > Math.max(0.05, mine.floor * 4) ? mine.noise + 1 : 0;
        if (mine.noise >= 2) { mine.noise = 0; alarm(mine, 'heard something'); }
        mine.floor = mine.floor * 0.98 + Math.min(level, 0.1) * 0.02;
      }
    }
  }

  async function start() {
    if (run) return;
    const mine = run = { motion: 0, noise: 0, floor: 0.01, last: 0, quietUntil: 0, streams: [] };
    alerts = [];
    badge('● GUARD MODE · getting ready');
    const [camera, mic] = [await open('video'), await open('audio')];
    if (run !== mine) { camera?.getTracks().forEach((t) => t.stop()); mic?.getTracks().forEach((t) => t.stop()); return; }
    if (!camera && !mic) {
      stop();
      const words = 'I need a camera or a microphone to keep watch, and I can’t reach either.';
      showExchange('', words);
      speak(words);
      return;
    }
    if (camera) {
      mine.streams.push(camera);
      mine.video = document.createElement('video');
      mine.video.muted = true;
      mine.video.srcObject = camera;
      mine.video.play().catch(() => {});
      mine.shot = document.createElement('canvas');
      mine.small = document.createElement('canvas');
      mine.small.width = 64;
      mine.small.height = 48;
    }
    if (mic) {
      mine.streams.push(mic);
      mine.audio = new AudioContext();
      mine.audio.resume().catch(() => {});
      mine.ear = mine.audio.createAnalyser();
      mine.ear.fftSize = 2048;
      mine.wave = new Float32Array(2048);
      mine.audio.createMediaStreamSource(mic).connect(mine.ear);
    }
    const using = camera && mic ? 'camera and microphone' : camera ? 'camera' : 'microphone only';
    let left = 10;
    const count = () => {
      if (run !== mine) return;
      if (left > 0) { badge(`● GUARD MODE · starts in ${left--} · ${using}`); mine.timer = setTimeout(count, 1000); return; }
      badge(`● GUARD MODE · watching with the ${using}`);
      Sfx.play('scan');
      mine.timer = setInterval(() => watch(mine), 300);
    };
    count();
  }

  // stop watching, show what was seen, and say how it went
  function stop() {
    const mine = run;
    run = null;
    $('guardBadge')?.remove();
    document.body.classList.remove('guard-alert');
    if (!mine) return null;
    clearTimeout(mine.timer);
    clearInterval(mine.timer);
    mine.streams.forEach((s) => s.getTracks().forEach((t) => t.stop()));
    mine.audio?.close().catch(() => {});
    if (!alerts.length) return 'All quiet while I watched.';
    Panels.show({ type: 'guard', alerts: alerts.map((a) => ({ time: clock(a.at), what: a.what, picture: a.picture })) });
    return `${alerts.length} alert${alerts.length === 1 ? '' : 's'} while I watched, the last at ${clock(alerts[alerts.length - 1].at)}.`;
  }

  return { start, stop, get on() { return !!run; } };
})();
