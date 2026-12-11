// Talking, listening, waking, sleeping and keeping the panels up to date.
'use strict';
const $ = (id) => document.getElementById(id);
const voice = $('voice');
const typeBox = $('typeBox');
const PARAMS = new URLSearchParams(location.search);
const IS_APP = PARAMS.has('app'); // the JARVIS window, as opposed to a browser tab
// a dashboard on an extra monitor, or a pop-up in a window of its own: neither talks or listens
const VIEW = PARAMS.get('pop') ? 99 : Number(PARAMS.get('view')) || 0;
const channel = new BroadcastChannel('jarvis');
if (VIEW && !PARAMS.get('pop')) { document.title = 'J.A.R.V.I.S. ' + VIEW; document.body.classList.add('side-view'); }
// each digit gets its own fixed box, so the clock stays perfectly still as the seconds change
function digits(el, text) {
  if (el.dataset.text === text) return;
  el.dataset.text = text;
  el.replaceChildren(...[...text].map((c) => {
    const s = document.createElement('span');
    s.className = 'digit' + (c === ':' || c === ' ' ? ' sep' : '');
    s.textContent = c;
    return s;
  }));
}
const CLIENT = Math.random().toString(36).slice(2);
const LABELS = { idle: 'Standing by', listening: 'Listening', thinking: 'Processing', speaking: 'Speaking' };
let calls = 'sir';
let busy = false;
let state = 'idle';
addEventListener('pointerdown', () => { window.lastTouch = performance.now(); }, true);
addEventListener('keydown', () => { window.lastTouch = performance.now(); }, true);
let speakingText = ''; // what he's saying now, so he doesn't answer himself
let lastSent = 0;
let chatTurns = 0; // replies in a row that didn't need his name
let counting = { at: 0, timers: [] }; // the running timers
let lastActive = Date.now();

const post = (url, body) => fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
const get = (url) => fetch(url, { headers: { 'X-Jarvis': '1' } }).then((r) => r.json());
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function setState(next) {
  state = next;
  lastActive = Date.now();
  document.body.classList.remove('state-idle', 'state-listening', 'state-thinking', 'state-speaking');
  document.body.classList.add('state-' + next);
  $('status').textContent = LABELS[next];
  Panels.duck(next === 'speaking' || next === 'listening');
  tellBuddy();
  Scene.setState(next);
}

function addLine(cls, who, text) {
  const line = document.createElement('div');
  line.className = 'line ' + cls;
  const whoEl = document.createElement('span');
  whoEl.className = 'who';
  whoEl.textContent = who;
  const txt = document.createElement('span');
  txt.className = 'txt';
  txt.textContent = text;
  line.append(whoEl, txt);
  $('log').append(line);
  return txt;
}
function showExchange(you, jarvis) {
  $('log').innerHTML = '';
  if (you) addLine('you', 'YOU', you);
  if (jarvis) addLine('jarvis', 'JARVIS', jarvis);
}
let typing = 0;
function typeOut(el, text) {
  const mine = ++typing;
  let i = 0;
  (function step() {
    if (mine !== typing) return;
    i = Math.min(text.length, i + 2);
    const noise = i < text.length ? Array.from({ length: 3 }, () => '01<>/\\#=+*ΞΛΔ'[Math.floor(Math.random() * 14)]).join('') : '';
    el.textContent = text.slice(0, i) + noise;
    $('log').scrollTop = $('log').scrollHeight;
    if (i < text.length) setTimeout(step, 22);
  })();
}

let toastTimer;
function toast(message) {
  const el = $('toast');
  el.textContent = message;
  el.style.display = 'block';
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.style.display = 'none'; }, 8000);
}

// ---------------------------------------------------------------- sound
let audioCtx = null;
let analyser = null;
let wave = null;
let spectrum = null;
let micLevel = 0;
function initAudio() {
  if (!audioCtx) {
    try {
      audioCtx = new AudioContext();
      const source = audioCtx.createMediaElementSource(voice);
      analyser = audioCtx.createAnalyser();
      analyser.fftSize = 512;
      analyser.smoothingTimeConstant = 0.7;
      wave = new Uint8Array(analyser.fftSize);
      spectrum = new Uint8Array(analyser.frequencyBinCount);
      source.connect(analyser);
      analyser.connect(audioCtx.destination);
    } catch {
      analyser = null;
    }
  }
  if (audioCtx) Sfx.init(audioCtx);
  if (audioCtx && audioCtx.state === 'suspended') audioCtx.resume().catch(() => {});
}
Scene.listenTo(() => {
  if (analyser && !voice.paused) {
    analyser.getByteTimeDomainData(wave);
    let sum = 0;
    for (const v of wave) { const x = (v - 128) / 128; sum += x * x; }
    return Math.min(1, Math.sqrt(sum / wave.length) * 4);
  }
  micLevel *= 0.93;
  return micLevel;
}, () => {
  if (!analyser || voice.paused) return null;
  analyser.getByteFrequencyData(spectrum);
  return spectrum;
});

let speakToken = 0;
function stopSpeaking() {
  speakToken += 1;
  Sfx.duck(false);
  voice.pause();
  if ('speechSynthesis' in window) speechSynthesis.cancel();
}
function backupVoice(text) {
  return new Promise((resolve) => {
    if (!('speechSynthesis' in window)) return resolve();
    const u = new SpeechSynthesisUtterance(text);
    const voices = speechSynthesis.getVoices();
    const butler = voices.find((v) => /daniel|uk english male|george|ryan|arthur/i.test(v.name)) || voices.find((v) => v.lang === 'en-GB');
    if (butler) u.voice = butler;
    u.rate = 1.03;
    u.pitch = 0.92;
    u.onend = resolve;
    u.onerror = resolve;
    setTimeout(resolve, 4000 + text.length * 110);
    speechSynthesis.speak(u);
  });
}
// an address the player can start on with the very first piece, instead of collecting a good chunk first
function live(url) {
  if (!window.MediaSource?.isTypeSupported('audio/mpeg')) return url;
  const feeder = new MediaSource();
  const address = URL.createObjectURL(feeder);
  feeder.addEventListener('sourceopen', async () => {
    try {
      const buffer = feeder.addSourceBuffer('audio/mpeg');
      const response = await fetch(url);
      if (!response.ok) throw new Error('no voice');
      const reader = response.body.getReader();
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer.appendBuffer(value);
        await new Promise((ok) => buffer.addEventListener('updateend', ok, { once: true }));
      }
      feeder.endOfStream();
    } catch {
      // if you interrupted him the player has moved on; otherwise this tells it the voice failed
      if (voice.src === address && feeder.readyState === 'open') feeder.endOfStream('network');
    }
    URL.revokeObjectURL(address);
  }, { once: true });
  return address;
}
// Resolves true when JARVIS finished the sentence without being interrupted
async function speak(text) {
  const token = ++speakToken;
  speakingText = text;
  setState('speaking');
  try {
    if (clips.has(text)) { // a hello kept ready in this window: it plays at once
      initAudio();
      voice.src = clips.get(text);
    } else { // the voice plays while it's still arriving
      const r = await fetch('/api/voice', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }), signal: AbortSignal.timeout(12000) });
      if (!r.ok) {
        let message = 'The Fish Audio voice is unavailable, so JARVIS is using the backup voice.';
        try { message = (await r.json()).error || message; } catch {}
        throw new Error(message);
      }
      const { id } = await r.json();
      if (token !== speakToken) return false;
      initAudio();
      voice.src = live(`/api/voice?id=${id}`);
    }
    Sfx.duck(true);
    Ambience.duck(true);
    await voice.play();
    if (window.sentAt) { post('/api/action', { action: 'ears', note: `timing: voice started ${Date.now() - window.sentAt} ms after sending, at ${Date.now()}` }).catch(() => {}); window.sentAt = 0; }
    await new Promise((resolve) => { voice.onpause = resolve; voice.onerror = resolve; setTimeout(resolve, 8000 + text.length * 120); });
    if (token !== speakToken) return false;
    if (voice.error) throw new Error('The voice cut out, so JARVIS is using the backup voice.');
  } catch (err) {
    if (token !== speakToken) return false;
    toast(err.message);
    await backupVoice(text);
  }
  if (token !== speakToken) return false;
  Sfx.duck(false);
  Ambience.duck(false);
  setState('idle');
  return true;
}
// ---- his hellos are kept ready in this window, so "Jarvis" is answered the moment he hears it
const clips = new Map();
async function keepClips(round = 0) {
  try {
    const { lines } = await get('/api/greetings');
    for (const text of lines || []) {
      if (clips.has(text) || clips.size >= 40) continue;
      const r = await post('/api/voice', { text });
      if (!r.ok) break;
      const { id } = await r.json();
      const audio = await fetch(`/api/voice?id=${id}`);
      if (!audio.ok) break;
      clips.set(text, URL.createObjectURL(await audio.blob()));
    }
  } catch {}
  if (round < 6) setTimeout(() => keepClips(round + 1), 45000); // the core makes the rest soon after it starts
}
if (!VIEW) setTimeout(keepClips, 3000);

// ---------------------------------------------------------------- colours: "change your colour to purple", combat mode
const THEMES = { blue: [63, 216, 255], red: [255, 64, 72], green: [77, 255, 140], purple: [176, 108, 255], pink: [255, 105, 200],
  orange: [255, 150, 50], gold: [255, 200, 60], white: [225, 240, 255], teal: [60, 255, 210] };
const savedTheme = () => (localStorage.getItem('jarvis.theme') in THEMES ? localStorage.getItem('jarvis.theme') : 'blue');
function setTheme(name, keep = true) {
  const rgb = THEMES[name] || THEMES.blue;
  document.documentElement.style.setProperty('--a', rgb.join(', '));
  Scene.tint?.(rgb);
  if (keep) localStorage.setItem('jarvis.theme', name in THEMES ? name : 'blue');
}
setTheme(savedTheme(), false);
const calmDown = () => { document.body.classList.remove('combat', 'stealth'); setTheme(savedTheme(), false); };

// ---- "self destruct": a red countdown, then a joke
let destructToken = 0;
async function selfDestruct() {
  let box = $('destruct');
  if (!box) {
    box = document.createElement('div');
    box.id = 'destruct';
    box.className = 'destruct';
    box.innerHTML = '<small>SELF-DESTRUCT</small><b></b>';
    document.body.append(box);
  }
  const token = ++destructToken, num = box.querySelector('b');
  document.body.classList.add('combat');
  setTheme('red', false);
  box.classList.remove('boom');
  num.textContent = '';
  box.hidden = false;
  await sleep(1800); // he announces it first
  for (let n = 5; n > 0; n--) {
    if (token !== destructToken) return;
    num.textContent = n;
    num.style.animation = 'none';
    void num.offsetWidth;
    num.style.animation = '';
    Sfx.play('click');
    await sleep(1000);
  }
  if (token !== destructToken) return;
  num.textContent = '';
  box.classList.add('boom');
  Sfx.play('boot');
  flash();
  await sleep(700);
  box.hidden = true;
  calmDown();
  const jokes = [`Just kidding, ${calls}. You're not getting rid of me that easily.`, `Self-destruct failed successfully, ${calls}. I'm still here.`,
    `Boom. Just kidding, ${calls}. Who else would remind you about your homework?`];
  const words = jokes[Math.floor(Math.random() * jokes.length)];
  showExchange('', words);
  speak(words);
}

// ---- the workout coach on screen: what to do now, a countdown ring, and what's next
let workoutTimer = null;
function workoutHud(w) {
  let box = $('workout');
  clearInterval(workoutTimer);
  if (!w || w.hide || w.done) {
    if (!box) return;
    if (!w?.done) { box.remove(); return; }
    box.dataset.done = '1';
    box.querySelector('b').textContent = 'Done!';
    box.querySelector('small').textContent = 'Great work';
    box.querySelector('text').textContent = '✓';
    setTimeout(() => { if (box.dataset.done) box.remove(); }, 4000);
    return;
  }
  if (!box) {
    box = document.createElement('div');
    box.id = 'workout';
    box.className = 'workout';
    box.innerHTML = '<svg viewBox="0 0 120 120"><circle class="track" cx="60" cy="60" r="52"/><circle class="left" cx="60" cy="60" r="52"/>'
      + '<text x="60" y="72" text-anchor="middle"></text></svg><b></b><small></small>';
    document.body.append(box);
  }
  delete box.dataset.done;
  const ring = box.querySelector('.left'), number = box.querySelector('text'), full = 2 * Math.PI * 52;
  box.querySelector('b').textContent = w.move;
  box.querySelector('small').textContent = [w.next ? `Next: ${w.next}` : '', w.round ? `${w.round} of ${w.rounds}` : ''].filter(Boolean).join(' · ');
  box.classList.toggle('rest', /^(rest|get ready)$/i.test(w.move));
  ring.style.strokeDasharray = full;
  const ends = Date.now() + w.seconds * 1000;
  box.classList.toggle('long', w.seconds > 90); // a long one reads as minutes and seconds
  const tick = () => {
    const left = Math.max(0, (ends - Date.now()) / 1000);
    const s = Math.ceil(left);
    number.textContent = w.seconds > 90 ? `${s >= 3600 ? `${Math.floor(s / 3600)}:${String(Math.floor(s / 60) % 60).padStart(2, '0')}` : Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}` : s;
    ring.style.strokeDashoffset = full * (1 - left / w.seconds);
    if (left <= 0) clearInterval(workoutTimer);
  };
  tick();
  workoutTimer = setInterval(tick, 200);
}

// ---- the camera: "what am I holding?" One picture, only when asked.
function scanBox() {
  let box = $('camScan');
  if (!box) {
    box = document.createElement('div');
    box.id = 'camScan';
    box.className = 'cam-scan';
    box.hidden = true;
    box.innerHTML = '<video muted playsinline></video><canvas hidden></canvas><i></i><b></b>';
    document.body.append(box);
  }
  return box;
}
async function cameraLook(data, handsFree, spoken) {
  const box = scanBox(), video = box.querySelector('video'), still = box.querySelector('canvas'), label = box.querySelector('b');
  const line = $('log').querySelector('.jarvis .txt') || addLine('jarvis', 'JARVIS', '');
  line.textContent = 'Scanning...';
  let own = null;
  try {
    const holo = document.querySelector('.holo-video');
    if (holo?.srcObject?.active && holo.videoWidth) video.srcObject = holo.srcObject;
    else {
      own = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false });
      video.srcObject = own;
    }
    still.hidden = true;
    box.classList.remove('done');
    label.textContent = 'SCANNING';
    box.hidden = false;
    await video.play();
    Sfx.play('scan');
    await sleep(1500); // the camera needs a moment to get the light right
    const w = Math.min(1024, video.videoWidth || 640), h = Math.round((w * (video.videoHeight || 480)) / (video.videoWidth || 640));
    still.width = w;
    still.height = h;
    still.getContext('2d').drawImage(video, 0, 0, w, h);
    still.hidden = false;
    label.textContent = 'ANALYZING';
    if (own) { own.getTracks().forEach((t) => t.stop()); own = null; }
    const picture = still.toDataURL('image/jpeg', 0.82).split(',')[1];
    const answer = await (await post('/api/look', { kind: data.look.kind, text: data.look.question, picture })).json();
    box.classList.add('done');
    label.textContent = 'SCAN COMPLETE';
    setTimeout(() => { box.hidden = true; video.srcObject = null; }, 2600);
    await deliver(answer, handsFree, false, spoken);
  } catch (err) {
    own?.getTracks().forEach((t) => t.stop());
    box.hidden = true;
    video.srcObject = null;
    const name = err?.name || '';
    const words = /NotAllowed|Security/.test(name) ? `I need the camera for that, ${calls}. Allow the camera at the top of the window, then ask again.`
      : /NotFound|Overconstrained/.test(name) ? `I can't find a camera on this computer, ${calls}.`
        : /NotReadable/.test(name) ? `Another app is using the camera, ${calls}. Close it and ask me again.`
          : `I couldn't use the camera just then, ${calls}.`;
    await deliver({ reply: words }, false, false, false);
  }
}

// ---------------------------------------------------------------- effects, sleep and waking
function flash() {
  const el = $('flash');
  el.classList.remove('go');
  void el.offsetWidth;
  el.classList.add('go');
  Scene.burst();
}
async function bootSequence() {
  const boot = $('boot');
  boot.hidden = false;
  boot.classList.remove('leaving');
  const bar = boot.querySelector('.bar i');
  bar.style.animation = 'none';
  void bar.offsetWidth;
  bar.style.animation = '';
  Sfx.play('boot');
  $('bootText').textContent = `WELCOME HOME, ${calls.toUpperCase()}`;
  await sleep(1100);
  boot.classList.add('leaving');
  // restart the panels' fly-in
  for (const panel of document.querySelectorAll('.panel')) {
    panel.style.animation = 'none';
    void panel.offsetWidth;
    panel.style.animation = '';
  }
  flash();
  setTimeout(() => { boot.hidden = true; }, 600);
}
function goToSleep(note) {
  abortListening();
  conversation = 0;
  $('sleep').hidden = false;
  Holo.stop();
  Panels.closeAll();
  destructToken++;
  $('destruct')?.setAttribute('hidden', '');
  calmDown();
  $('sleepSub').textContent = note || ' ';
}
function wakeUp() {
  const wasAsleep = !$('sleep').hidden;
  $('sleep').hidden = true;
  if (wasAsleep) update();
  if (!VIEW) channel.postMessage({ asleep: false });
  lastActive = Date.now();
}
let conversation = 0; // how many quiet turns are left before he stops listening
// what the little floating JARVIS should be showing
let toldBuddy = '';
function tellBuddy(words) {
  const line = `${state}|${words || ''}`;
  if (line === toldBuddy) return;
  toldBuddy = line;
  post('/api/action', { action: 'buddy_state', mood: state, words: words || '' }).catch(() => {});
}
function tellSeen() {
  if (IS_APP && !VIEW) post('/api/action', { action: 'buddy_seen', on: document.hasFocus() && !document.hidden }).catch(() => {});
}
['focus', 'blur'].forEach((type) => addEventListener(type, () => setTimeout(tellSeen, 150)));
document.addEventListener('visibilitychange', tellSeen);
setInterval(tellSeen, 5000);
const FOLLOW_MS = 5500; // how long he waits for you to carry on after he's finished talking
let followWait = 0;
let autoFollow = false; // he started listening by himself (not after a question), so background talk is filtered
// a restart or shutdown counting down: the seconds, and a button that calls it off
let powerTimer = null;
function powerCountdown(kind) {
  clearInterval(powerTimer);
  document.getElementById('powerCount')?.remove();
  if (!kind) return;
  const box = document.createElement('div');
  box.id = 'powerCount';
  box.className = 'power-count';
  const what = kind === 'restart' ? 'RESTARTING' : 'SHUTTING DOWN';
  let left = 15;
  box.innerHTML = `<small>${what} IN</small><b>${left}</b><button type="button">Cancel</button>`;
  box.querySelector('button').addEventListener('click', () => { send('cancel'); });
  document.body.append(box);
  powerTimer = setInterval(() => {
    left -= 1;
    box.querySelector('b').textContent = Math.max(0, left);
    if (left <= 0) { clearInterval(powerTimer); }
  }, 1000);
}
async function applyEffect(effect) {
  if (effect === 'power_restart' || effect === 'power_shutdown') { wakeUp(); powerCountdown(effect.slice(6)); }
  if (effect === 'power_off_cancel') powerCountdown(null);
  if (effect === 'dictate_on' || effect === 'dictate_off') Dictate.set(effect === 'dictate_on');
  if (effect?.startsWith('music_')) Panels.music(effect.slice(6));
  if (effect === 'printed') { Sfx.play('scan'); flash(); Panels.show({ type: 'close', kind: 'model' }); }
  if (effect === 'dashboard' || effect === 'clean') { wakeUp(); setLayout(effect === 'clean'); }
  if (effect === 'mini' || effect === 'maxi') { wakeUp(); Companion.show(effect === 'mini'); }
  if (effect === 'photo') { wakeUp(); const ready = Holo.on; if (!ready) Holo.start(); setTimeout(() => window.holoTool('photo'), ready ? 200 : 3500); }
  if (effect === 'hands_centre') setTimeout(() => Holo.centre(), 1800); // a moment to hold them where they're comfy
  else if (effect?.startsWith('hands_')) Holo.resize({ hands_up: 1, hands_down: -1, hands_reset: 0 }[effect]);
  if (effect === 'reload') setTimeout(() => location.reload(), 2600);
  if (effect === 'listen_on' || effect === 'listen_off') Hear.set(effect === 'listen_on');
  if (effect === 'lite_on' || effect === 'lite_off') setLite(effect === 'lite_on');
  if (effect === 'converse') { wakeUp(); conversation = 2; }
  if (effect === 'setup') { wakeUp(); window.openSetup(); }
  if (effect === 'holo') { wakeUp(); flash(); Holo.start(); }
  if (effect === 'holo_off') { Holo.stop(); flash(); }
  if (effect === 'boot') { wakeUp(); bootSequence(); await sleep(150); }
  if (effect === 'calm') { document.body.classList.remove('party'); Sfx.play('calm'); flash(); }
  if (effect === 'party') { wakeUp(); document.body.classList.add('party'); Sfx.play('party'); flash(); setTimeout(() => document.body.classList.remove('party'), 20000); }
  if (effect === 'scan') { Sfx.play('scan'); flash(); }
  if (effect === 'wake') { Sfx.play('wake'); flash(); }
  if (effect === 'notes-on' || effect === 'notes-off') Hear.notes(effect === 'notes-on');
  if (effect?.startsWith('theme_')) { wakeUp(); document.body.classList.remove('combat', 'stealth'); setTheme(effect.slice(6)); flash(); }
  if (effect === 'combat') { wakeUp(); document.body.classList.remove('stealth'); document.body.classList.add('combat'); setTheme('red', false); Sfx.play('alert'); flash(); }
  if (effect === 'stealth') { calmDown(); document.body.classList.add('stealth'); Sfx.play('calm'); }
  if (effect === 'normal') { calmDown(); Sfx.play('calm'); flash(); }
  if (effect === 'self_destruct') { wakeUp(); selfDestruct(); }
  if (effect === 'abort_destruct') { destructToken++; $('destruct')?.setAttribute('hidden', ''); calmDown(); Sfx.play('calm'); }
  if (effect === 'barrel') {
    document.body.classList.remove('barrel');
    void document.body.offsetWidth;
    document.body.classList.add('barrel');
    Sfx.play('party');
    setTimeout(() => document.body.classList.remove('barrel'), 1500);
  }
  if (effect === 'lock_on') { wakeUp(); Panels.closeAll(); document.body.classList.add('lockin'); Ambience.play('brown'); Sfx.play('scan'); flash(); }
  if (effect === 'lock_off') { document.body.classList.remove('lockin'); Ambience.stop(); Sfx.play('calm'); flash(); }
  if (effect === 'guard_on') { wakeUp(); Guard.start(); }
  if (effect?.startsWith('gram_')) { window.holoView?.(effect.slice(5)); Sfx.play('scan'); }
  if (effect?.startsWith('ambient_')) { if (effect === 'ambient_stop') Ambience.stop(); else Ambience.play(effect.slice(8)); }
}

// ---------------------------------------------------------------- talking to the brain
function feed(text, mine) {
  const ul = $('feed');
  ul.querySelector('.empty')?.remove();
  const li = document.createElement('li');
  li.className = mine ? 'mine' : '';
  const time = document.createElement('time');
  time.textContent = new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }).replace(/\s?[AP]M/i, '');
  const words = document.createElement('p');
  words.textContent = text;
  li.append(time, words);
  ul.prepend(li);
  while (ul.children.length > 14) ul.lastChild.remove();
}
async function deliver(data, handsFree, wasAsleep = true, spoken = false) {
  if (data.look) { await cameraLook(data, handsFree, spoken); return; } // he looks first, then answers
  if (data.effect === 'guard_off') { // only this window knows what it saw
    const seen = Guard.stop();
    data.reply = seen ? `${data.reply} ${seen}` : 'I wasn’t on guard.';
  }
  const reply = data.reply || data.error || 'Something went wrong.';
  // no need to replay the whole start-up when he's already awake and you just say his name
  if (data.effect === 'boot' && !wasAsleep && !data.protocol && !/home|back/i.test(reply)) data.effect = 'wake';
  await applyEffect(data.effect);
  if (data.workout) workoutHud(data.workout);
  if (data.morning) Morning.show(data.morning);
  if (data.error) Sfx.play('error');
  const el = $('log').querySelector('.jarvis .txt') || addLine('jarvis', 'JARVIS', '');
  typeOut(el, reply);
  feed(reply);
  tellBuddy(reply);
  Panels.show(data.panel);
  // with the little guy out, the big screen only comes up when you ask to see something
  if (window.buddyOn && data.panel && /\b(show|open|pull up|bring up|bring back|display|see)\b/i.test(window.lastAsked || '')) post('/api/show', {}).catch(() => {});
  if (data.error) toast(reply);
  busy = false;
  if (data.effect === 'quiet' || data.effect === 'hush') { // "shut up", "not you": quiet at once, and no more listening
    stopSpeaking();
    abortListening();
    Hear.quiet();
    conversation = 0;
    setState('idle');
    if (data.effect === 'hush') { Sfx.play('sleep'); goToSleep(); }
    return;
  }
  const finished = await speak(reply);
  if (!finished) return; // you interrupted him, so the new request takes over
  if (window.dictating) return; // the microphone belongs to voice typing now
  if (data.effect === 'sleep') { Sfx.play('sleep'); goToSleep(); } else if (data.effect === 'off') { goToSleep('JARVIS is switched off'); setTimeout(() => window.close(), 7000); }
  // if he asked you something, he waits for your answer without needing his name again
  else if (!data.error) {
    // when you've been talking to him, he stays listening for a few seconds so you can just carry on without his
    // name. Not while a song is playing or a game is full screen (it isn't you he'd hear), and what he does hear
    // then is checked so the TV isn't answered. A typed message doesn't open the microphone.
    const asked = data.effect === 'ask' || reply.trim().endsWith('?');
    const noisy = data.panel?.type === 'music' || window.songPlaying || window.gaming;
    if (asked || conversation || handsFree === 'wake' || (spoken && !noisy)) {
      autoFollow = !asked && !conversation;
      followWait = asked || conversation || handsFree === 'wake' ? 0 : FOLLOW_MS;
      startListening(true);
    }
  }
}
async function send(text, handsFree = false, spoken = false) {
  text = text.trim();
  if (text && spoken && window.dictating) { Dictate.take(text); return; } // voice typing: not for him
  if (!text || busy) return;
  busy = true;
  lastSent = Date.now();
  window.lastAsked = text;
  // called by name while the big screen is tucked away: the little guy comes out to answer
  if (handsFree === 'wake' && document.hidden && !window.buddyOn) { window.buddyOn = true; post('/api/action', { action: 'buddy_summon' }).catch(() => {}); }
  initAudio();
  stopSpeaking();
  const wasAsleep = !$('sleep').hidden;
  wakeUp();
  showExchange(text, '');
  feed(text, true);
  setState('thinking');
  addLine('jarvis', 'JARVIS', '. . .');
  Sfx.play('send');
  try {
    const followup = autoFollow && spoken; // he was listening by himself, so it might be the TV
    autoFollow = false;
    const r = await post('/api/chat', { text, followup });
    const data = await r.json();
    if (data.ignored) { // background talk (a video, a game, the TV), not meant for him
      busy = false;
      $('log').innerHTML = '';
      $('feed').firstElementChild?.remove();
      setState('idle');
      return;
    }
    chatTurns = spoken && data.chat ? chatTurns + 1 : 0;
    if (window.Companion) Companion.said(data.reply);
    await deliver(data, handsFree, wasAsleep, spoken);
  } catch {
    showExchange(text, 'I lost contact with my core. Is JARVIS still running?');
    busy = false;
    setState('idle');
  }
}

// ---------------------------------------------------------------- listening (built into Chrome and Edge)
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let rec = null;
let listening = false;
let useEars = false; // switched on when the browser's own speech service can't be reached
async function startBackup(followUp, auto = followUp) {
  if (busy || listening) return;
  initAudio();
  stopSpeaking();
  wakeUp();
  listening = true;
  setState('listening');
  Sfx.play('listen');
  showExchange('...', '');
  const over = () => { listening = false; setState('idle'); };
  const wait = followWait || undefined;
  followWait = 0;
  const ok = await Ears.start(auto, {
    level: (v) => { micLevel = v; },
    thinking: () => setState('thinking'),
    done: (words) => {
      over();
      if (words) { if (conversation) conversation = 2; send(words, followUp, true); }
      else {
        $('log').innerHTML = '';
        if (conversation > 0 && followUp) { conversation -= 1; if (conversation) setTimeout(() => startListening(true), 300); }
      }
    },
    problem: (text) => { over(); toast(text); },
  }, wait);
  if (!ok) over();
}
// auto: he stops by himself when you go quiet. Without it (Space held down) he listens until you let go.
// his own listening turn with the core's ears (this PC): the next thing you say is for him, no name needed. auto:
// the first sentence ends it; otherwise (Space held down) everything until you let go.
function startLocal(followUp, auto) {
  initAudio();
  stopSpeaking();
  wakeUp();
  listening = true;
  setState('listening');
  if (performance.now() - (window.chimedAt || 0) > 2500) Sfx.play('listen');
  showExchange('...', '');
  const patience = followWait || (auto ? 8000 : 120000);
  followWait = 0;
  const said = [];
  let timer = null;
  const turn = {
    take(words) { said.push(words); if (auto) end(); },
    started() { clearTimeout(timer); timer = setTimeout(check, 9000); }, // you're talking: wait for the words
    nothing() { clearTimeout(timer); timer = setTimeout(check, 2500); }, // that was a cough: give it a bit longer
    stop() { if (Hear.talkingNow) setTimeout(() => turn.stop(), 150); else end(); }, // Space let go: the last words first
    cancel() { clearTimeout(timer); if (window.localTurn === turn) window.localTurn = null; },
  };
  function check() { if (Hear.talkingNow) timer = setTimeout(check, 400); else end(); }
  function end() {
    if (window.localTurn !== turn) return;
    turn.cancel();
    listening = false;
    setState('idle');
    const words = said.join(' ').trim();
    if (words) { if (conversation) conversation = 2; send(words, followUp, true); return; }
    $('log').innerHTML = '';
    if (conversation > 0 && followUp) { conversation -= 1; if (conversation) setTimeout(() => startListening(true), 300); }
  }
  window.localTurn = turn;
  timer = setTimeout(check, patience);
}
function startListening(followUp = false, auto = true, again = false) {
  if (busy || listening) return;
  if (Hear.local) { startLocal(followUp, auto); return; }
  // the name listener has to let go of the microphone before this one can have it
  if (Hear.pause()) { setTimeout(() => startListening(followUp, auto, again), 250); return; }
  if (useEars || !Recognition) { startBackup(followUp, auto); return; }
  if (!Recognition) { toast('Voice input needs Chrome or Edge. You can still type below.'); return; }
  initAudio();
  stopSpeaking();
  wakeUp();
  let heard = '';
  let interim = '';
  const session = new Recognition();
  session.lang = 'en-US';
  session.interimResults = true;
  session.continuous = !auto; // one sentence, unless you're holding SPACE to say more
  const began = Date.now();
  let trouble = '';
  // carrying on a conversation: if you haven't started to speak by then, he stops listening
  const patience = followWait && setTimeout(() => { if (!heard && !interim) { try { session.stop(); } catch { /* already over */ } } }, followWait);
  followWait = 0;
  session.onresult = (e) => {
    clearTimeout(patience);
    interim = '';
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const result = e.results[i];
      if (result.isFinal) heard += result[0].transcript + ' ';
      else interim += result[0].transcript;
    }
    micLevel = Math.min(1, 0.5 + Math.random() * 0.5);
    showExchange((heard + interim).trim() || '...', '');
  };
  session.onerror = (e) => {
    trouble = e.error;
    post('/api/action', { action: 'ears', note: `talk button: ${e.error}` }).catch(() => {});
    if (e.error === 'network') { // the online speech service is unreachable: switch to the backup ears
      useEars = true;
      setTimeout(() => { useEars = false; }, 120000);
      rec = null;
      listening = false;
      toast('Switching to my backup ears. Say it again.');
      setTimeout(() => startBackup(true), 250);
      return;
    }
    if (e.error === 'not-allowed' || e.error === 'service-not-allowed') {
      toast('Microphone blocked. Click the icon at the top of the window and allow the microphone.');
    } else if (e.error !== 'no-speech' && e.error !== 'aborted') {
      toast('Voice input problem: ' + e.error);
    }
  };
  session.onend = () => {
    clearTimeout(patience);
    if (rec !== session) return; // cancelled
    listening = false;
    rec = null;
    const said = (heard + interim).trim();
    if (said) { if (conversation) conversation = 2; send(said, followUp, true); }
    else if (conversation > 0 && followUp) { conversation -= 1; setState('idle'); if (conversation) setTimeout(() => startListening(true), 300); }
    else {
      setState('idle');
      // it gave up at once without hearing anything: try one more time, then say why
      if (Date.now() - began < 1500 && !followUp && auto && trouble !== 'not-allowed') {
        if (!again) setTimeout(() => startListening(followUp, auto, true), 400);
        else toast(`I couldn't start listening${trouble ? ` (${trouble})` : ''}. Check the microphone, or type it.`);
      }
    }
  };
  try {
    rec = session;
    session.start();
    listening = true;
    Sfx.play('listen');
    setState('listening');
  } catch {
    rec = null;
    listening = false;
  }
}
function stopListening() {
  if (window.localTurn) { window.localTurn.stop(); return; }
  if (Ears.on) { Ears.stop(); return; }
  if (rec && listening) { try { rec.stop(); } catch {} }
}
function abortListening() {
  if (window.localTurn) { window.localTurn.cancel(); listening = false; setState('idle'); }
  if (Ears.on) { Ears.cancel(); listening = false; setState('idle'); }
  const session = rec;
  rec = null;
  listening = false;
  if (session) { try { session.abort(); } catch {} setState('idle'); }
}

// ---------------------------------------------------------------- news from the core: wake word and alarms
let alertTimer;

// ---- JARVIS calls you
let ringing = null;
// tell the core whether a reminder call was picked up, so it knows to ring again
const callEnded = (result) => { if (ringing?.id) post('/api/action', { action: 'call_result', id: ringing.id, result }).catch(() => {}); };
function incoming(event) {
  ringing = event;
  initAudio();
  $('callTitle').textContent = event.title || 'Incoming call';
  $('incoming').hidden = false;
  clearInterval(incoming.timer);
  let rings = 0;
  const ring = () => { Sfx.play('alert'); if (++rings > 8) { callEnded('missed'); hangUp(); } };
  ring();
  incoming.timer = setInterval(ring, 3500);
}
function hangUp() {
  clearInterval(incoming.timer);
  $('incoming').hidden = true;
  ringing = null;
}
$('decline').addEventListener('click', () => { callEnded('declined'); hangUp(); Sfx.play('sleep'); });
$('answer').addEventListener('click', async () => {
  const call = ringing;
  callEnded('answered');
  hangUp();
  if (!call) return;
  abortListening();
  wakeUp();
  flash();
  showExchange('', call.text);
  Panels.show(call.panel || { type: 'talk' });
  if (await speak(call.text)) startListening(true);
});
async function handle(event) {
  if (event.type === 'ears') { Hear.fromCore(event); return; } // words from his own ears on this PC
  if (event.type === 'step') { // the brain at work: what it's doing right now
    const line = $('log').querySelector('.jarvis .txt');
    if (line && busy) line.textContent = `${event.text}…`;
    window.Command?.say?.('sys', event.text);
    if (CoreView.main) CoreView.main.caption = event.text;
    tellBuddy(`${event.text}…`);
    return;
  }
  if (event.buddy) window.buddyOn = true;
  if (event.type === 'wake') window.lastAsked = event.heard;
  if (event.type === 'panel') {
    wakeUp();
    await applyEffect(event.effect);
    Panels.show(event.panel);
    if (event.workout) workoutHud(event.workout);
    if (event.say) { showExchange('', event.say); tellBuddy(event.say); speak(event.say); }
  } else if (event.type === 'call') {
    incoming(event);
  } else if (event.type === 'clap') {
    if (busy || listening || state !== 'idle') return; // claps never interrupt or restart anything
    if (window.gaming) return; // gunshots in a game sound just like claps
    initAudio();
    Hear.woke();
    if (!$('sleep').hidden) send('hey jarvis', 'wake');
    else { Sfx.play('listen'); startListening(true); }
  } else if (event.type === 'wake') {
    // the wake words are heard right here on the computer, the quickest way in, so he answers at once. Only when
    // the screen's own ears already have a sentence with his name in it do they answer instead.
    if (Hear.hasWords || Date.now() - lastSent < 4000 || busy || state === 'speaking') return;
    busy = true;
    abortListening();
    initAudio();
    Hear.woke();
    const wasAsleep = !$('sleep').hidden;
    wakeUp();
    showExchange(event.heard, '');
    try { await deliver(event, 'wake', wasAsleep); } finally { busy = false; } // never left stuck
  } else if (event.type === 'morning') {
    abortListening();
    wakeUp();
    initAudio();
    Morning.show(event.card);
    await sleep(3800); // the chime first, then he talks
    showExchange('', event.text);
    if (await speak(event.text)) startListening(true);
  } else if (event.type === 'alert') {
    abortListening();
    wakeUp();
    initAudio();
    $('alertText').textContent = event.text;
    $('alert').hidden = false;
    Sfx.play('alert');
    await sleep(1500);
    showExchange('', event.text);
    await speak(event.text);
    clearTimeout(alertTimer);
    alertTimer = setTimeout(() => { $('alert').hidden = true; }, 20000);
  }
}
(async function listenForEvents() {
  while (!VIEW) {
    try {
      const { events } = await get(`/api/events?client=${CLIENT}&app=${IS_APP ? 1 : 0}`);
      for (const event of events || []) handle(event);
      await sleep(150);
    } catch {
      await sleep(2000);
    }
  }
})();

// ---------------------------------------------------------------- panels
function tick() {
  const now = new Date();
  const time = now.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  digits($('clock'), time.replace(/\s?[AP]M/i, ''));
  digits($('secs'), String(now.getSeconds()).padStart(2, '0'));
  digits($('sleepClock'), time.replace(/\s?[AP]M/i, ''));
  $('sleepAmpm').textContent = (time.match(/[AP]M/i) || [''])[0];
  $('sleepDate').textContent = now.toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' });
  if (counting.timers.length) drawTimers();
  if (!VIEW) channel.postMessage({ asleep: !$('sleep').hidden, state });
  $('date').textContent = now.toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' });
  // in the app, drift back to sleep after three quiet minutes
  if (IS_APP && !VIEW && $('sleep').hidden && state === 'idle' && !busy && !Holo.on && !document.querySelector('.pop, .setup') && Date.now() - lastActive > 180000) goToSleep();
}
setInterval(tick, 1000);
tick();

function gauge(id, value) {
  const el = $(id);
  el.querySelector('.v').style.strokeDashoffset = 113.1 * (1 - (value || 0) / 100);
  el.querySelector('b').textContent = value == null ? '--' : value;
  el.classList.toggle('hot', value > 88);
}
const history = [];
function sparkline(value) {
  history.push(value);
  if (history.length > 50) history.shift();
  const canvas = $('spark');
  if (!canvas.clientWidth) return;
  canvas.width = canvas.clientWidth;
  const ctx = canvas.getContext('2d');
  const color = getComputedStyle(document.body).getPropertyValue('--a');
  ctx.beginPath();
  history.forEach((v, i) => ctx.lineTo((i / 49) * canvas.width, 43 - (v / 100) * 40));
  ctx.strokeStyle = `rgb(${color})`;
  ctx.lineWidth = 1.6;
  ctx.stroke();
  ctx.lineTo(((history.length - 1) / 49) * canvas.width, 46);
  ctx.lineTo(0, 46);
  ctx.fillStyle = `rgba(${color}, .14)`;
  ctx.fill();
}
const shown = {};
function list(id, rows, empty) {
  const key = JSON.stringify(rows);
  if (shown[id] === key) return;
  shown[id] = key;
  const ul = $(id);
  const there = [...ul.querySelectorAll('li:not(.empty)')];
  if (rows.length && there.length === rows.length && there.every((li, i) => li.firstChild.textContent === rows[i][0])) {
    there.forEach((li, i) => {
      const [, value, part] = rows[i];
      const b = li.querySelector('b'), bar = li.querySelector('i');
      if (b) b.textContent = value;
      if (bar && part != null) bar.style.width = part * 100 + '%';
    });
    return;
  }
  ul.innerHTML = '';
  for (const [name, value, part] of rows) {
    const li = document.createElement('li');
    const a = document.createElement('span');
    a.textContent = name;
    li.append(a);
    if (value) { const b = document.createElement('b'); b.textContent = value; li.append(b); }
    if (part != null) { li.className = 'progress'; const i = document.createElement('i'); i.style.width = part * 100 + '%'; li.append(i); }
    ul.append(li);
  }
  if (!rows.length) { const li = document.createElement('li'); li.className = 'empty'; li.textContent = empty; ul.append(li); }
}
const clockText = (s) => (s >= 3600 ? `${Math.floor(s / 3600)}:` : '') + `${String(Math.floor(s / 60) % 60).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
let headlines = [];
// timers count down evenly, one second at a time, between updates
function drawTimers() {
  document.body.classList.toggle('timing', counting.timers.length > 0); // the clean screen shows timers only while they run
  const gone = Math.floor((Date.now() - counting.at) / 1000);
  list('timers', counting.timers.map((t) => { const left = Math.max(0, t.left - gone); return [t.label, clockText(left), left / t.total]; }),
    'Say "set a timer for 5 minutes"');
}
let headline = 0;
async function update() {
  try {
    const d = await get('/api/state');
    // JARVIS restarted (usually with an update): pick up the new screen too, once nothing is going on
    if (d.boot && window.bootSeen && d.boot !== window.bootSeen) window.freshCode = true;
    window.bootSeen = window.bootSeen || d.boot;
    window.buddyOn = !!d.buddy;
    window.Dictate?.set(!!d.dictating);
    window.earsStatus = d.ears;
    CoreView.data({ ...d, agenda: d.agenda });
    Hear.core?.(d.ears);
    if (window.freshCode && state === 'idle' && !busy && !window.songPlaying && !document.querySelector('.pop, .wake-screen, .holo-open')
        && !document.body.classList.contains('holo-open') && performance.now() - (window.lastTouch || 0) > 20000) location.reload();
    const s = d.system;
    gauge('gCpu', s.cpu); gauge('gRam', s.ram); gauge('gGpu', s.gpu); gauge('gDisk', s.disk);
    sparkline(s.cpu);
    $('sysMeta').textContent = `${s.ram_gb} GB RAM · ${s.disk_free} GB free` + (s.gpu_temp != null ? ` · GPU ${s.gpu_temp}°C` : '');
    $('dotWake').className = 'dot ' + (d.wake || d.ears === 'on' ? 'on' : 'off');
    if (window.gaming !== !!d.gaming && d.gaming) post('/api/action', { action: 'ears', note: 'resting while something is full screen' }).catch(() => {});
    window.gaming = !!d.gaming;
    const clapping = $('clapBtn');
    clapping.dataset.say = d.clap ? 'clap wake off' : 'clap wake on';
    clapping.setAttribute('aria-pressed', d.clap);
    clapping.querySelector('span').textContent = d.clap ? 'Clap on' : 'Clap off';
    if (d.weather) {
      $('wTemp').textContent = d.weather.temp + '°';
      $('wSky').textContent = `${d.weather.sky} · ${d.weather.city}`;
      $('wMeta').textContent = `High ${d.weather.high}° · Low ${d.weather.low}° · Rain ${d.weather.rain}% · Wind ${d.weather.wind} mph`;
    }
    counting = { at: Date.now(), timers: d.timers };
    drawTimers();
    const due = d.reminders || [];
    list('todos', [...due.map((r) => [r.text, r.when]), ...d.todos.map((t) => [t])], 'Say "remind me at 6 am to ..."');
    // on the clean screen the mission list appears while something is coming up
    document.body.classList.toggle('missions', due.some((r) => r.soon));
    list('counts', d.countdowns.map((c) => [c.name, c.days === 0 ? 'TODAY' : c.days + (c.days === 1 ? ' day' : ' days')]), '');
    headlines = d.news;
    Panels.update(d);
    window.Glance?.update(d);
    window.Command?.update(d);
    $('rCpu').textContent = s.cpu + '%';
    $('rRam').textContent = s.ram + '%';
    $('rUp').textContent = s.uptime ? Math.floor(s.uptime / 3600) + 'h ' + Math.floor(s.uptime / 60) % 60 + 'm' : 'ONLINE';
    $('rOut').textContent = d.weather ? d.weather.temp + '°' : '--';
    const screenButton = $('screenBtn');
    screenButton.dataset.say = d.screens === 'all' ? 'one monitor' : 'expand on all monitors';
    screenButton.querySelector('span').textContent = d.screens === 'all' ? 'One screen' : 'All screens';
    if (!d.native_wake && !VIEW && d.clap) BrowserWake.start(() => !$('sleep').hidden);
  } catch {}
}
async function refresh() {
  await update();
  const pace = document.body.classList.contains('lite') ? 3500 : 1500;
  setTimeout(refresh, $('sleep').hidden ? pace : 15000);
}
refresh();
function nextHeadline() {
  const el = $('ticker');
  el.textContent = headlines.length ? headlines[headline++ % headlines.length] : 'All systems nominal';
  el.classList.remove('swap');
  void el.offsetWidth;
  el.classList.add('swap');
}
setInterval(nextHeadline, 7000);
setTimeout(nextHeadline, 2500);

async function loadStatus() {
  try {
    const s = await (await fetch('/api/status')).json();
    calls = s.calls || 'sir';
    $('dotVoice').className = 'dot ' + (s.voice ? 'on' : 'off');
    $('dotBrain').className = 'dot ' + (s.brain ? 'on' : 'off');
    if (!s.brain) toast('No brain key yet. Add your OpenRouter key to the .env file and restart JARVIS.');
  } catch {
    toast('Lost contact with JARVIS. Is he still running?');
  }
}
loadStatus();

// ---------------------------------------------------------------- the icon dock
const ICONS = {
  'brief me': 'M12 3v2M12 19v2M3 12h2M19 12h2M6 6l1.5 1.5M16.5 16.5L18 18M6 18l1.5-1.5M16.5 7.5L18 6M12 8a4 4 0 100 8 4 4 0 000-8z',
  'open holo desktop': 'M12 2l9 5v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10',
  'pull up talk': 'M4 5h16v11H9l-5 4zM8 10h8',
  'check my email': 'M3 6h18v12H3zM3 7l9 7 9-7',
  'pull up sounds': 'M4 10v4h4l5 4V6l-5 4zM16 9c1.5 1.5 1.5 4.500 0 6M19 6c3 3 3 9 0 12',
  screens: 'M3 4h12v9H3zM9 17h12V9M7 17h2M15 17v3M12 20h6',
  'system status': 'M3 13h4l2-6 4 12 3-9 2 3h3',
  "what's on my screen": 'M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4M4 12h16',
  'homework mode': 'M2 8l10-4 10 4-10 4zM6 10v5c3 3 9 3 12 0v-5',
  'workout mode': 'M3 10v4M6 7v10M18 7v10M21 10v4M6 12h12',
  'chill mode': 'M20 14A8 8 0 1110 4a7 7 0 0010 10z',
  'gaming mode': 'M7 8h10a5 5 0 015 5c0 5-4 5-6 2H8c-2 3-6 3-6-2a5 5 0 015-5zM7 11v4M5 13h4M16 12h.01M18 14h.01',
  clap: 'M8 13l-3-4 1.500-1 4 4V5h2v6l1-7 2 .500-1 7 3-5 1.500 1-3 8c-2 5-7 5-9 1zM4 4l2 2M18 3l-1 2',
  'go to sleep': 'M12 3v9M7 6a8 8 0 1010 0',
};
for (const b of document.querySelectorAll('.chips button')) {
  const key = b.id === 'screenBtn' ? 'screens' : b.id === 'clapBtn' ? 'clap' : b.dataset.say;
  const label = document.createElement('span');
  label.textContent = b.textContent.replace('Clap wake: on', 'Clap');
  b.dataset.name = label.textContent;
  b.innerHTML = `<svg viewBox="0 0 24 24"><path d="${ICONS[key] || 'M12 5v14M5 12h14'}"/></svg>`;
  b.append(label);
}

// ---------------------------------------------------------------- controls
for (const b of document.querySelectorAll('[data-win]')) {
  b.addEventListener('click', (e) => {
    e.stopPropagation();
    b.blur();
    Panels.action({ action: 'window', mode: b.dataset.win });
    if (b.dataset.win === 'close') setTimeout(() => window.close(), 600);
  });
}
// closing the main window any other way (Alt+F4, the taskbar) closes him too; a reload comes straight back
const page = new URLSearchParams(location.search);
if (page.get('app') === '1' && !page.get('view') && !page.get('pop')) {
  addEventListener('pagehide', () => navigator.sendBeacon('/api/action',
    new Blob([JSON.stringify({ action: 'window_closed' })], { type: 'application/json' })));
}
// sparks fly where you click, and the panels lean toward the mouse
document.addEventListener('pointerdown', (e) => {
  const bits = [document.createElement('i')];
  bits[0].className = 'click-ring';
  for (let i = 0; i < 8; i++) {
    const s = document.createElement('i');
    s.className = 'spark-dot';
    const a = (i / 8) * Math.PI * 2 + Math.random();
    s.style.setProperty('--x', Math.cos(a) * (30 + Math.random() * 40) + 'px');
    s.style.setProperty('--y', Math.sin(a) * (30 + Math.random() * 40) + 'px');
    bits.push(s);
  }
  for (const b of bits) { b.style.left = e.clientX + 'px'; b.style.top = e.clientY + 'px'; document.body.append(b); setTimeout(() => b.remove(), 750); }
});
document.addEventListener('pointermove', (e) => {
  const x = e.clientX / innerWidth - 0.5, y = e.clientY / innerHeight - 0.5;
  for (const [i, col] of [...document.querySelectorAll('.col')].entries()) {
    col.style.transform = `perspective(900px) rotateY(${(i ? -4 : 4) + x * 5}deg) rotateX(${-y * 4}deg)`;
  }
});
document.addEventListener('keydown', (e) => {
  if (VIEW || e.target.closest?.('input, select, .setup')) return;
  if (e.code === 'Escape') { stopSpeaking(); abortListening(); $('alert').hidden = true; setState('idle'); }
  if (e.code !== 'Space' || e.repeat || e.target === typeBox) return;
  e.preventDefault();
  spaceDown = performance.now();
  startListening(false, false);
});
let spaceDown = 0;
document.addEventListener('keyup', (e) => {
  if (e.code !== 'Space' || e.target.closest?.('input, select, .setup')) return;
  e.preventDefault();
  // a quick tap isn't "stop": carry on listening until you go quiet
  if (performance.now() - spaceDown < 450) { abortListening(); setTimeout(() => startListening(false, true), 150); }
  else stopListening();
});
$('reactor').addEventListener('click', () => (listening ? stopListening() : startListening()));
$('typeForm').addEventListener('submit', (e) => {
  e.preventDefault();
  const text = typeBox.value;
  typeBox.value = '';
  typeBox.blur();
  send(text);
});
for (const button of document.querySelectorAll('[data-say]')) {
  button.addEventListener('click', () => { button.blur(); Sfx.play('click'); send(button.dataset.say); });
}
$('alert').addEventListener('click', () => { $('alert').hidden = true; stopSpeaking(); setState('idle'); });
$('sleep').addEventListener('click', () => { if (VIEW) return; initAudio(); send('hey jarvis', true); });

// light mode: on by itself on Macs and small computers, or say "performance mode on / off"
function setLite(on) {
  document.body.classList.toggle('lite', on);
  localStorage.setItem('jarvis.lite', on ? 'on' : 'off');
}
const saved = localStorage.getItem('jarvis.lite');
document.body.classList.toggle('lite', saved ? saved === 'on' : /Mac/.test(navigator.userAgent) || (navigator.hardwareConcurrency || 8) <= 4);

setState('idle');
if (VIEW) {
  channel.onmessage = ({ data }) => {
    if ('asleep' in data) $('sleep').hidden = !data.asleep;
    if (data.state) setState(data.state);
  };
} else {
  goToSleep(IS_APP ? ' ' : 'Click once to wake him, so your browser lets him speak');
}
initAudio();

// ---------------------------------------------------------------- its own app
// when Chrome says JARVIS can be installed, one button gives him his own window and Dock icon
addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault();
  if (document.getElementById('installBtn') || Date.now() < Number(localStorage.getItem('jarvis.installLater') || 0)) return;
  const box = document.createElement('div');
  box.id = 'installBtn';
  box.style.cssText = 'position:fixed;left:50%;top:14px;transform:translateX(-50%);z-index:1500;display:flex;gap:6px';
  const b = document.createElement('button');
  b.type = 'button';
  b.textContent = 'Install JARVIS as an app';
  b.addEventListener('click', async () => { e.prompt(); await e.userChoice; box.remove(); });
  const later = document.createElement('button');
  later.type = 'button';
  later.textContent = '×';
  later.setAttribute('aria-label', 'Not now');
  later.addEventListener('click', () => { localStorage.setItem('jarvis.installLater', Date.now() + 7 * 86400000); box.remove(); });
  box.append(b, later);
  document.body.append(box); // it stays until you install him or press ×
  post('/api/action', { action: 'ears', note: 'app: install button is showing' }).catch(() => {});
});
addEventListener('appinstalled', () => {
  document.getElementById('installBtn')?.remove();
  post('/api/action', { action: 'ears', note: 'app: installed' }).catch(() => {});
});
