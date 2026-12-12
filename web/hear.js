// "Jarvis, ..." at any time: say his name anywhere in a sentence and the whole sentence is the command.
// "Wake up", "wake up, daddy's home" and "I'm home" work too. While he talks, "stop" or "wait" cuts him
// off, and so does his name.
// This uses the browser's speech service, so what the microphone hears goes to that service while it's
// on. If that service can't be reached, he records each thing that's said and has the AI service write
// it down instead. Say "listening off" or "listening on" to change it.
'use strict';
const Hear = (() => {
  const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
  // the ways speech recognition writes "Jarvis"
  const NAMES = '(?:jarvis|jarvus|jervis|jarves|jarvice|jarviss|jarviz|jarvi|jervais|gervais|charvis|darvis|garvis|travis|jar vis)';
  const NAME = new RegExp(`\\b(?:(?:hey|hi|ok|okay|yo)[\\s,]+)?${NAMES}(?:'s)?\\b`, 'i');
  const EVERY_NAME = new RegExp(NAME, 'gi');
  const HOME = /\b(?:wake ?up[\s,.!]+(?:the )?(?:dad|dads|dad's|daddy|daddys|daddy's|daddies)(?: is)?|(?:daddy|daddys|daddy's|daddies)(?: is)?)[\s,]+(?:home|back|here)\b/i;
  const IM_HOME = /^(?:(?:honey|hey|yo)[\s,]+)?i(?:'m| am) (?:home|back)[\s.!?,]*$/i;
  const WAKE_ONLY = /^(?:(?:hey|ok|okay|yo)[\s,]+)?(?:wake ?up(?:[\s,]+(?:wake ?up|now|please|buddy|sleepy ?head))*|rise and shine|time to wake up|are you awake|you awake)[\s.!?,]*$/i;
  const ASKING = /^(?:who|what|when|where|why|how|which|can|could|would|will|is|are|am|do|does|did|should|open|close|play|pause|set|remind|tell|show|turn|search|google|go|take|give|find|add|check|start|stop|skip|next|call|make|build|pull|put|launch|exit|read|spell|calculate|convert|pick|choose|flip|roll|volume|mute|lock|quiz)\b/i;
  const FILLER = /^(?:(?:um+|uh+|so|and|ok|okay|hey|yo|well|alright|please|now)[\s,]*)+$/i;
  const HOMECOMING = "wake up daddy's home";
  const WAKING = /\b(?:wake ?up|woke ?up|waking up|wakey(?: wakey)?)\b/i; // anything with "wake up" wakes him
  const QUIET = /(?:^|\s)(stop(?: talking| it| please| now)?|shut up|be quiet|quiet|that'?s enough|enough|hold on|wait|never ?mind|cancel)[\s.!?,]*$/i;
  let session = null, born = 0, failures = 0, restAfter = 0;
  let lastResult = 0; // when words last arrived
  let drops = 0, retryAt = 0; // the speech service sometimes loses its connection: count it, and try again later
  let spokeAt = 0, nameAt = 0; // for the timing lines in the log
  const timing = (note) => fetch('/api/action', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: 'ears', note }) }).catch(() => {});
  let lastWake = 0, expectUntil = 0; // after "Jarvis" on its own, the next words are the request even without his name
  let held = '', talking = '', holdTimer = null, noticed = false, before = { words: '', at: 0 };
  // the backup ears, used when the browser's speech service can't be reached
  let backup = null, useBackup = !Speech, sending = false, waiting = null, restBackup = 0, recent = [];
  // on unless you've turned it off
  let on = localStorage.getItem('jarvis.listen') !== 'off';

  const trim = (words) => words.replace(/\s+/g, ' ').replace(/^[\s,.:!?]+|[\s,.:!?]+$/g, '');
  // words that are really his own voice coming back through the microphone
  const echo = (words) => {
    if (state !== 'speaking') return false;
    const his = new Set(String(speakingText || '').toLowerCase().match(/[a-z']+/g) || []);
    const heard = String(words).toLowerCase().match(/[a-z']+/g) || [];
    return heard.length > 0 && heard.filter((w) => his.has(w)).length / heard.length > 0.5;
  };
  // while holograms are open you can just talk to them: "next", "let's start with the mask", "select a machine"
  const HOLO = new RegExp("^(?:(?:ok(?:ay)?|now|so|and|alright|all right|um+|uh+|then)[\\s,.]+)*(?:next(?: one)?|previous(?: one)?|go back|no(?:[\\s,.]+no)+|"
    + "there we go|that'?s (?:the one|it)|(?:let'?s |lets )?(?:start|begin) with .{2,30}|(?:show me|select|pick|choose|grab) .{2,40}|take (?:it|that) apart|"
    + "put (?:it|that) (?:back )?together|zoom (?:in|out)|spin it|stop spinning|(?:let'?s )?(?:3d )?print (?:it|this|that)|(?:we )?(?:just )?select (?:one of )?(?:the )?ma\\w*|"
    + "(?:for .{0,40}?)?(?:i(?:'d| would)? like to |i'?ll |let'?s )?use (?:my |the )?.{2,30}|pull up (?:everything|anything|all) .{3,60}|close (?:the )?holograms?|save (?:the )?file|cancel)[\\s.!?]*$", 'i');
  // the words meant for JARVIS, or null if he wasn't spoken to
  function command(text) {
    const said = String(text).replace(/’/g, "'").trim();
    if (window.holoOpen?.() && HOLO.test(said)) return trim(said);
    if (WAKING.test(said)) {
      const more = trim(said.replace(HOME, ' ').replace(new RegExp(WAKING, 'gi'), ' ').replace(EVERY_NAME, ' ')
        .replace(/\b(?:hey|ok|okay|yo|buddy|please|now|sir|and|then|dad|dads|dad's|daddy|daddys|daddy's|daddies|is|home|back|here|the|sleepy ?head)\b/gi, ' '));
      // "wake up and open YouTube" does the job as well
      if (more.split(' ').length > 1 && ASKING.test(more)) return more;
      return HOMECOMING; // every wake-up works like "daddy's home"
    }
    if (HOME.test(said)) {
      const more = trim(said.replace(HOME, ' ').replace(EVERY_NAME, ' '));
      return more.split(' ').length > 1 ? more : HOMECOMING; // "daddy's home, open YouTube" does the extra part
    }
    if (IM_HOME.test(said)) return HOMECOMING;
    if (WAKE_ONLY.test(said)) return HOMECOMING;
    const found = said.match(NAME);
    if (!found) return null;
    let lead = trim(said.slice(0, found.index));
    let rest = trim(said.slice(found.index + found[0].length).replace(EVERY_NAME, ' '));
    if (FILLER.test(lead)) lead = '';
    if (FILLER.test(rest)) rest = ''; // "Jarvis, um..." is just his name: the request is still coming
    if (!lead && !rest) return 'hey jarvis';
    const both = trim(`${lead} ${rest}`);
    if (WAKE_ONLY.test(both)) return HOMECOMING;
    if (IM_HOME.test(both)) return HOMECOMING;
    if (!lead) return rest;
    if (!rest) return lead; // "when is Halloween, Jarvis?"
    // a full request after the name stands alone; otherwise the whole sentence is the request
    if (ASKING.test(rest) && !/\b(?:it|that|this|them|one)\b/i.test(rest)) return rest;
    return `${lead} ${rest}`;
  }

  // he listens while he's quiet, and while he talks, so you can interrupt (the welcome form doesn't stop him)
  const canListen = () => !busy && !listening && (state === 'idle' || state === 'speaking') && !Ears.on;
  // while he's calling you, "answer" or "decline" works by voice
  function onCall(words) {
    if ($('incoming').hidden) return false;
    if (/\b(?:answer|pick up|accept|yes|hello|i'?m here)\b/i.test(words)) { pause(); $('answer').click(); }
    else if (/\b(?:decline|ignore|hang up|not now|go away)\b/i.test(words)) { pause(); $('decline').click(); }
    return true;
  }
  // "stop" while he's talking. Words he is saying himself don't count: that's his voice in the microphone.
  function hush(words) {
    const found = words.match(QUIET);
    if (!found || new RegExp(`\\b${found[1]}\\b`, 'i').test(speakingText)) return false;
    stopSpeaking();
    setState('idle');
    chatTurns = 0;
    fetch('/api/action', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{"action":"cancel_click"}' }).catch(() => {});
    if (NAME.test(words)) return false; // "Jarvis, stop the timer" carries on as a request
    pause();
    return true;
  }

  // a line at the bottom of the screen shows what his ears are doing, and the log keeps the main events
  const told = {};
  function report(note, once = note) {
    if (Date.now() - (told[once] || 0) < 60000) return;
    told[once] = Date.now();
    fetch('/api/action', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: 'ears', note }) }).catch(() => {});
  }
  let line = null, fade = null;
  function show(text, bad) {
    if (!bad) { if (line) { line.remove(); line = null; } return; } // a clean screen unless something's wrong
    if (!line) { line = document.createElement('div'); line.id = 'earLine'; document.body.append(line); }
    line.textContent = text;
    line.classList.toggle('bad', !!bad);
    line.classList.remove('faded');
    clearTimeout(fade);
    if (!bad) fade = setTimeout(() => line.classList.add('faded'), 6000);
  }
  function drop() {
    clearTimeout(holdTimer);
    held = talking = '';
    noticed = false;
  }
  // everything heard of this sentence so far
  function sentence() {
    let words = trim(`${held} ${talking}`);
    // the question may have been finished just before his name was said
    if (command(words) === 'hey jarvis' && Date.now() - before.at < 2500 && ASKING.test(before.words)) words = `${before.words} ${words}`;
    // while he's talking, anything before the name is probably his own voice
    if (state === 'speaking') words = words.slice(Math.max(0, words.search(NAME)));
    return words;
  }
  function finish() {
    const words = sentence();
    const said = command(words);
    drop();
    if (said === null || (state === 'speaking' && !NAME.test(words))) return; // while he talks, only his name counts
    const greeting = said === 'hey jarvis' || said === HOMECOMING;
    if (greeting && Date.now() - lastWake < 6000) { expectUntil = Date.now() + 6000; return; } // he's answered that already
    if (!canListen()) {
      // he's waiting for words in his own listening turn, but they already arrived here: use them
      if (listening && !busy && !greeting) abortListening(); else return;
    }
    before = { words: '', at: 0 };
    pause();
    restAfter = Date.now() + 250;
    chatTurns = 0;
    if (greeting) { lastWake = Date.now(); expectUntil = lastWake + 7000; }
    window.sentAt = Date.now();
    if (nameAt) timing(`timing: talk to name ${spokeAt ? nameAt - spokeAt : '?'} ms, name at ${nameAt}, sent ${window.sentAt - nameAt} ms later`);
    nameAt = 0;
    send(said, greeting ? 'wake' : false, true); // a greeting: he answers, then listens for the rest
  }
  // answer as soon as you stop talking, without waiting longer than needed
  function settle() {
    clearTimeout(holdTimer);
    const said = command(sentence());
    if (said === null) return;
    const greeting = said === 'hey jarvis' || said === HOMECOMING;
    if (state === 'idle') { // show and chime the moment he hears his name
      if (!noticed) { noticed = true; wakeUp(); Sfx.play('listen'); }
      if (!greeting) showExchange(said, '');
    }
    // a bare "wake up" waits a moment, in case "daddy's home" is still coming
    const wait = talking ? (greeting ? 350 : 600) : said === HOMECOMING && /\b(?:home|back)\b/i.test(sentence()) ? 100 : greeting ? 250 : 250;
    holdTimer = setTimeout(finish, wait);
  }

  // stop listening; true if there was something to stop
  function pause() {
    const old = session;
    session = null;
    drop();
    if (backup) backup.take = null;
    restAfter = Math.max(restAfter, Date.now() + 700);
    if (old) { try { old.abort(); } catch {} }
    return !!old;
  }

  // ---------------------------------------------------------------- the browser's speech service
  // the recogniser offers a few guesses: take the one where it heard his name
  const guess = (result) => {
    for (let k = 0; k < result.length; k++) {
      const words = result[k].transcript.trim();
      if (command(words) !== null) return words;
    }
    return result[0].transcript.trim();
  };
  function begin() {
    const next = new Speech();
    next.lang = 'en-US';
    next.continuous = true;
    next.interimResults = true;
    next.maxAlternatives = 4;
    next.onspeechstart = () => { spokeAt = Date.now(); };
    next.onresult = (e) => {
      if (session !== next || !canListen()) return;
      failures = drops = 0;
      lastResult = Date.now();
      const latest = e.results[e.results.length - 1][0].transcript.trim();
      if (window.dictating) { // voice typing: every finished sentence is typed, with no name needed
        let sofar = '';
        for (let i = e.resultIndex; i < e.results.length; i++) {
          const words = e.results[i][0].transcript.trim();
          if (state === 'speaking' || !words) continue;
          if (e.results[i].isFinal) Dictate.take(words); else sofar += ` ${words}`;
        }
        if (sofar) Dictate.hearing(sofar.trim().slice(-80));
        return;
      }
      show(`Heard: ${latest.slice(-70)}`);
      report('words are arriving from the microphone', 'words');
      if (command(latest) !== null) { report('heard my name', 'name'); nameAt = nameAt || Date.now(); }
      if (onCall(latest)) return;
      if (state === 'speaking') {
        if (hush(latest)) return; // stops on the very first word heard
        if (state === 'speaking' && NAME.test(speakingText)) return; // he's saying his own name
      }
      talking = '';
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const result = e.results[i];
        if (!result.isFinal) { talking += ` ${result[0].transcript.trim()}`; continue; }
        const words = guess(result);
        if (held || command(words) !== null) held = trim(`${held} ${words}`);
        else if (Date.now() < expectUntil && !echo(words)) { held = trim(`jarvis ${words}`); autoFollow = true; } // said just after his name
        else { before = { words, at: Date.now() }; jot(words); }
      }
      settle();
    };
    next.onerror = (e) => {
      if (e.error === 'no-speech' || e.error === 'aborted') return;
      report(`speech problem: ${e.error}`);
      if (e.error === 'network' || e.error === 'service-not-allowed') {
        pause();
        // a dropped connection usually comes straight back, so try a couple more times first
        if (e.error === 'network' && ++drops < 3) { restAfter = Date.now() + 1500 * drops; return; }
        useBackup = true;
        useEars = true;
        // and keep going back to it: after 30 seconds, then less often, never more than 5 minutes apart
        retryAt = e.error === 'network' ? Date.now() + Math.min(300000, 30000 * 2 ** (drops - 3)) : 0;
        report('switching to the backup ears');
        return;
      }
      const why = { 'not-allowed': 'the microphone is blocked', 'audio-capture': 'no microphone found' }[e.error] || e.error;
      show(`I can’t hear you: ${why}.`, true);
      failures += 1;
      restAfter = Date.now() + Math.min(60000, 2000 * failures * failures); // keeps trying, less often
    };
    next.onend = () => {
      if (session !== next) return;
      session = null;
      // start again straight away, so there's no deaf gap
      if (on && !useBackup && !held && Date.now() - born > 1500 && Date.now() > restAfter && canListen()) begin();
    };
    next.onaudiostart = () => { report('listening for my name', 'start'); if (!line || line.classList.contains('bad')) show('Listening. Say “Jarvis”.'); };
    try { next.start(); session = next; born = Date.now(); } catch (err) { report(`could not start listening: ${err.name}`); restAfter = Date.now() + 1500; }
  }

  // ---------------------------------------------------------------- backup ears
  // free listening is limited each day, so it's counted, and never faster than the service allows
  function allowed() {
    const now = Date.now();
    if (now < restBackup) return false;
    recent = recent.filter((t) => now - t < 60000);
    if (recent.length >= 15) return false;
    let used = {};
    try { used = JSON.parse(localStorage.getItem('jarvis.ears.used') || '{}'); } catch {}
    // the free questions start again at midnight in London (7 PM in Florida), so this count does too
    const day = new Date().toISOString().slice(0, 10);
    if (used.day !== day) used = { day, n: 0 };
    if (used.n >= 600) {
      const back = new Date(Date.UTC(...day.split('-').map((v, i) => Number(v) - (i === 1)), ) + 86400000)
        .toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
      show(`My always-on listening is used up until ${back}. Say "hey Jarvis", clap, hold SPACE or type.`, true);
      return false;
    }
    localStorage.setItem('jarvis.ears.used', JSON.stringify({ day, n: used.n + 1 }));
    recent.push(now);
    return true;
  }
  // note-taking: only after "start taking notes", with a red light on screen the whole time
  let badge = null, badgeTimer = null;
  function notes(onNow) {
    clearTimeout(badgeTimer);
    if (!onNow) { badge?.remove(); badge = null; return; }
    if (!badge) {
      badge = document.createElement('div');
      badge.textContent = '\u25cf Taking notes. Say \u201cstop taking notes\u201d';
      badge.style.cssText = 'position:fixed;top:12px;left:50%;transform:translateX(-50%);z-index:9999;padding:8px 16px;border-radius:99px;background:#b3121d;color:#fff;font-weight:700;pointer-events:none';
      document.body.append(badge);
    }
    badgeTimer = setTimeout(() => notes(false), 3600000);
  }
  function jot(words) {
    if (!badge) return;
    fetch('/api/action', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: 'overheard', words }) })
      .then((r) => r.json()).then((d) => { if (d.on === false) notes(false); }).catch(() => {});
  }
  function heard(text, during) {
    if (window.dictating) { if (during !== 'speaking' && state !== 'speaking') Dictate.take(text); return; }
    show(`Heard: ${text.slice(-70)}`);
    report('backup ears heard words', 'words');
    if (Date.now() < expectUntil && command(text) === null && !echo(text)) { text = `jarvis ${text}`; autoFollow = true; } // said just after his name
    if (during === 'speaking' || state === 'speaking') {
      if (state === 'speaking' && hush(text)) return;
      if (!NAME.test(text) || NAME.test(speakingText)) return; // most likely his own voice
    }
    if (onCall(text)) return;
    // during his own listening turn, a request that was already on its way here still counts (finish() hands it over)
    if (!canListen() && !(listening && !busy && command(text) !== null)) return;
    if (!held && command(text) === null) { before = { words: trim(text), at: Date.now() }; jot(text); return; }
    report('heard my name', 'name');
    held = trim(`${held} ${text}`);
    clearTimeout(holdTimer);
    const said = command(sentence());
    const bare = said === 'hey jarvis' || (said === HOMECOMING && !/\b(?:home|back)\b/i.test(sentence()));
    if (!bare) { finish(); return; }
    const wait = (ms) => {
      holdTimer = setTimeout(() => (backup?.take || sending ? wait(400) : finish()), ms);
    };
    wait(250);
  }
  async function understand(take, rate, seconds) {
    if (state === 'speaking' && seconds > 3.5) return; // a long stretch while he talks is his own voice
    if (sending) { waiting = [take, rate, seconds]; return; }
    if (!allowed()) return;
    sending = true;
    const during = state;
    try {
      const r = await fetch('/api/listen', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ audio: Ears.base64(Ears.wav(take, rate)) }), signal: AbortSignal.timeout(20000) });
      const data = await r.json();
      if (data.error) { // used up for today: rest until the free questions come back at midnight in London
        const now = new Date();
        restBackup = data.out ? Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() + 1) + 5000 : Date.now() + 15000;
        show(data.error, true);
        report(data.out ? 'free listening is used up for today' : 'backup ears are busy');
        if (data.out && retryAt) retryAt = Math.min(retryAt, Date.now() + 20000); // all the more reason to go back
      }
      else if (data.text) heard(data.text, during);
    } catch {
      show('I can’t reach my backup ears. Check the internet.', true);
    }
    sending = false;
    if (waiting) { const next = waiting; waiting = null; understand(...next); }
  }
  async function startBackup() {
    const mine = backup = { take: null };
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    } catch {
      backup = null;
      restBackup = Date.now() + 15000;
      show('I can’t hear you: the microphone is blocked.', true);
      report('backup ears: the microphone is blocked');
      return;
    }
    const ctx = new AudioContext();
    ctx.resume().catch(() => {});
    const tap = ctx.createScriptProcessor(2048, 1, 1);
    const block = 2048 / ctx.sampleRate; // seconds in each piece
    const lead = []; // the moment just before you started, so the first word isn't cut off
    let floor = 0.006, loud = 0;
    tap.onaudioprocess = (e) => {
      const data = new Float32Array(e.inputBuffer.getChannelData(0));
      let sum = 0;
      for (const v of data) sum += v * v;
      const level = Math.sqrt(sum / data.length);
      const voice = level > Math.max(0.012, floor * 3) * (window.songPlaying ? 2.5 : 1);
      // nothing is sent while he's busy, or while a game or video fills the screen ("hey Jarvis" still works)
      if (busy || listening || Ears.on || window.gaming) { mine.take = null; lead.length = 0; loud = 0; return; }
      if (!mine.take) {
        lead.push(data);
        if (lead.length * block > 0.45) lead.shift();
        if (!voice) { loud = 0; floor = floor * 0.97 + level * 0.03; return; }
        if (++loud * block < 0.08) return;
        mine.take = { pieces: [...lead], voiced: loud, quiet: 0 };
        lead.length = 0;
        show('Hearing you…');
        return;
      }
      const take = mine.take;
      take.pieces.push(data);
      if (voice) { take.voiced += 1; take.quiet = 0; } else take.quiet += 1;
      const seconds = take.pieces.length * block;
      if (take.quiet * block < 0.5 && seconds < (window.songPlaying ? 6 : 12)) return;
      mine.take = null;
      loud = 0;
      if (seconds >= 12) floor = Math.max(floor, level * 0.8); // constant noise: get used to it
      if (take.voiced * block >= 0.25) understand(take.pieces, ctx.sampleRate, seconds); // claps and clicks are shorter
    };
    ctx.createMediaStreamSource(stream).connect(tap);
    tap.connect(ctx.destination);
    mine.close = () => { tap.onaudioprocess = null; stream.getTracks().forEach((t) => t.stop()); ctx.close(); };
    report('backup ears are listening');
    show('Listening with my backup ears. Say “Jarvis” or “wake up”.');
  }
  function stopBackup() {
    backup?.close?.();
    backup = null;
  }

  // ---------------------------------------------------------------- JARVIS's own ears on this PC
  // On a computer with a graphics card the core hears the microphone itself (Whisper, in about a third of a second)
  // and what's said arrives here to be checked like any other words. Nothing goes online and there's no daily limit.
  let coreWait = true; // until we know whether his own ears are coming, nothing is sent to an online speech service
  setTimeout(() => { if (coreWait === true) coreWait = false; }, 8000); // no word from the core: carry on without it
  let local = false, talkingNow = false, talkingId = 0, spokeUntil = 0, greetTimer = null, chimedAt = 0, greeting = 0;
  function useLocal(value) {
    if (value === local) return;
    local = value;
    talkingNow = false;
    if (local) {
      pause();
      stopBackup();
      useBackup = false;
      useEars = false;
      retryAt = 0;
      show('');
      report('using my own ears on this computer', 'local');
    } else report('my own ears stopped, so the screen listens again', 'local-off');
  }
  const post = (body) => fetch('/api/action', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).catch(() => {});
  // the core heard someone start talking, some words so far, or a finished sentence
  function fromCore(ev) {
    useLocal(true);
    if (ev.what === 'start') {
      talkingNow = true; talkingId = ev.id; spokeAt = ev.onset || ev.t0; clearTimeout(greetTimer);
      // you carried on while he said "Yes, sir?": he stops, and what you're saying is the request
      if (Date.now() < greeting && state === 'speaking') { greeting = 0; stopSpeaking(); setState('idle'); spokeUntil = 0; expectUntil = Date.now() + 9000; }
      window.localTurn?.started?.();
      return;
    }
    const text = trim(String(ev.text || '').replace(/’/g, "'"));
    if (ev.what === 'partial') {
      if (!text || !on) return;
      lastResult = Date.now();
      if (window.dictating) { if (state !== 'speaking') Dictate.hearing(text.slice(-80)); return; }
      if (state === 'speaking') { if (!echo(text)) hush(text); return; } // "stop" cuts him off without waiting
      if (listening && window.localTurn) { showExchange(text, ''); return; }
      const said = command(text);
      if (said === null || state !== 'idle' || busy) return;
      nameAt = nameAt || Date.now();
      if (Date.now() - chimedAt > 3000) { chimedAt = Date.now(); window.chimedAt = performance.now(); wakeUp(); Sfx.play('listen'); } // he's heard his name: a chime while you carry on
      if (said !== 'hey jarvis' && said !== HOMECOMING) showExchange(said, '');
      return;
    }
    if (ev.what !== 'final') return;
    if (ev.id >= talkingId) talkingNow = false; // an earlier sentence finishing doesn't mean you've stopped
    if (!text || !on) { window.localTurn?.nothing?.(); return; }
    lastResult = Date.now();
    // he was still talking when this began: probably his own voice coming back through the microphone
    const mouth = state === 'speaking' ? Date.now() : spokeUntil;
    heardHere(text, (ev.onset || ev.t0) < mouth - 150 ? 'speaking' : state);
  }
  function heardHere(text, during) {
    if (window.dictating) { if (during !== 'speaking' && state !== 'speaking') Dictate.take(text); return; }
    report('words are arriving from the microphone', 'words');
    // his own listening turn (after a question, in a conversation, Space held): no name needed
    if (listening && window.localTurn) {
      if ((during === 'speaking' && !NAME.test(text)) || echo(text)) return;
      const said = command(text);
      if (said === 'hey jarvis') { window.localTurn.started?.(); return; } // just his name: he's listening already
      window.localTurn.take(said ?? text);
      return;
    }
    if (during === 'speaking') {
      if (state === 'speaking' && hush(text)) return;
      if (!NAME.test(text) || NAME.test(speakingText)) return; // most likely his own voice
    }
    if (onCall(text)) return;
    if (Date.now() < expectUntil && command(text) === null && !echo(text)) { text = `jarvis ${text}`; autoFollow = true; } // said just after his name
    if (command(text) === null) { before = { words: text, at: Date.now() }; jot(text); return; }
    report('heard my name', 'name');
    nameAt = nameAt || Date.now();
    if (!canListen()) return; // he's busy with the last thing you asked
    held = text;
    if (command(sentence()) === 'hey jarvis') { bareName(); return; }
    finish();
  }
  // just his name: a chime and he listens for the rest. If you don't carry on, he answers ("Yes, sir?") and listens.
  function bareName() {
    drop();
    before = { words: '', at: 0 };
    lastWake = Date.now();
    nameAt = 0;
    if (document.hidden && !window.buddyOn) { window.buddyOn = true; post({ action: 'buddy_summon' }); } // the little guy comes out
    startListening(true);
    clearTimeout(greetTimer);
    greetTimer = setTimeout(() => {
      if (talkingNow || !listening || !window.localTurn) return;
      abortListening();
      greeting = Date.now() + 5000;
      expectUntil = Date.now() + 9000;
      send('hey jarvis', 'wake', true);
    }, 2000);
  }

  let stuck = 0;
  setInterval(() => {
    if (VIEW || !IS_APP) return;
    if (state === 'speaking') spokeUntil = Date.now();
    if (!on) report('name listening is switched off', 'off');
    // a listening turn that never ends would leave him deaf: end it
    stuck = listening && !Ears.on ? stuck + 1 : 0;
    if (stuck > 100) { stuck = 0; report('a listening turn got stuck, so I ended it'); abortListening(); }
    if (local || coreWait) return; // the core is listening (or its ears are still loading): no browser speech, no backup ears
    if (useBackup && retryAt && Date.now() > retryAt && !backup?.take && !sending && canListen()) {
      retryAt = 0;
      useBackup = useEars = false;
      stopBackup();
      show('');
      report('trying the speech service again', 'retry');
    }
    if (useBackup) {
      useEars = true; // holding SPACE and replies use the backup too
      if (on && !backup && Date.now() > restBackup) startBackup();
      else if (!on && backup) stopBackup();
      return;
    }
    if (!canListen()) restAfter = Math.max(restAfter, Date.now() + 250);
    if (session && (!on || !canListen())) pause();
    // a fresh one now and then (old ones can go deaf), only in a quiet moment and with no pause before it starts again
    else if (session && !held && !talking && Date.now() - born > 240000 && Date.now() - lastResult > 10000) { pause(); restAfter = Date.now(); }
    else if (!session && on && Date.now() > restAfter && canListen()) begin();
  }, 250);

  if (IS_APP && !VIEW) setTimeout(() => post({ action: 'ears_switch', on }), 1500);

  return {
    command, pause, notes, fromCore,
    woke() { lastWake = Date.now(); expectUntil = lastWake + 7000; drop(); },
    quiet() { expectUntil = 0; lastWake = 0; clearTimeout(greetTimer); drop(); }, // told to be quiet: what's said next isn't for him
    core(status) { // what /api/state says about his own ears
      coreWait = status === 'loading' ? 'loading' : false;
      if (coreWait) { pause(); stopBackup(); }
      if (status === 'on') useLocal(true);
      else if (local) useLocal(false);
    },
    get local() { return local; },
    get talkingNow() { return local && talkingNow; },
    get hasWords() { return !!held || !!talking || (local && talkingNow); },
    get active() { return !!session || !!held || !!backup || local; },
    get holding() { return !!held || !!talking || !!backup?.take || sending || (local && talkingNow); },
    get usingBackup() { return useBackup; },
    set(value) {
      on = value; failures = 0; restAfter = 0; localStorage.setItem('jarvis.listen', value ? 'on' : 'off');
      post({ action: 'ears_switch', on: value });
      if (!value) { pause(); stopBackup(); show('Name listening is off. Say “listening on”.', true); }
    },
    get on() { return on; },
  };
})();
