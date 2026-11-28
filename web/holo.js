// Holo Desktop: you on camera behind the interface, an app dock, and hand tracking.
// Pinch (thumb to finger) to press and drag. Hold an open hand still to open the ring menu.
'use strict';
const Holo = (() => {
  const TAU = Math.PI * 2;
  const ICON = {
    Talk: 'M4 5h16v11H9l-5 4zM8 10h8', Music: 'M9 18V5l11-2v13M9 18a3 3 0 11-6 0 3 3 0 016 0zM20 16a3 3 0 11-6 0 3 3 0 016 0z',
    Inbox: 'M3 6h18v12H3zM3 7l9 7 9-7', Weather: 'M7 18a5 5 0 110-10 6 6 0 0111 2 4 4 0 01-1 8z', News: 'M4 5h16v14H4zM8 9h8M8 13h8M8 16h5',
    System: 'M3 13h4l2-6 4 12 3-9 2 3h3', Brief: 'M12 3v2M12 19v2M3 12h2M19 12h2M12 8a4 4 0 100 8 4 4 0 000-8z',
    Draw: 'M4 20l4-1L19 8l-3-3L5 16zM14 7l3 3', Globe: 'M12 3a9 9 0 100 18 9 9 0 000-18zM3 12h18M12 3c4 4 4 14 0 18M12 3c-4 4-4 14 0 18',
    Clear: 'M5 7h14M9 7V4h6v3M7 7l1 13h8l1-13', Earth: 'M12 3a9 9 0 100 18 9 9 0 000-18zM6 7l4 1 1 3-3 2 1 4M15 5l-1 3 4 3-2 5', Notes: 'M6 3h9l4 4v14H6zM9 10h7M9 14h7M9 17h4',
    Create: 'M12 2l9 5v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10',
    More: 'M4 11h3v3H4zM10.500 11h3v3h-3zM17 11h3v3h-3z', Help: 'M9 9a3 3 0 115 2c-1.500 1-2 1.500-2 3M12 18v.100',
    Memory: 'M12 4a4 4 0 00-4 4 4 4 0 00-2 7 4 4 0 006 4 4 4 0 006-4 4 4 0 00-2-7 4 4 0 00-4-4zM12 4v15',
  };
  const DOCK = [['Talk', 'pull up talk'], ['Create', 'open the workshop'], ['Music', 'local:music'], ['Inbox', 'check my email'], ['Weather', 'pull up weather'],
    ['News', 'pull up news'], ['System', 'pull up system'], ['Notes', 'pull up notes'], ['Brief', 'brief me'], ['Memory', 'pull up memory'],
    ['Earth', 'show me the earth'], ['Globe', 'local:globe'], ['Draw', 'local:draw'], ['Clear', 'local:clear']];
  const WHEEL = ['Talk', 'Create', 'Music', 'Weather', 'Notes', 'Draw']; // what sits around an open hand
  let root = null, canvas = null, stream = null, tracker = null, running = false;
  let seen = [], drawing = false, strokes = [], bursts = [], two = null;
  const globe = { show: true, x: 0, y: 0, size: 1, spin: 0, tilt: .35, speed: .004 };
  const hands = [];
  const plugins = [];
  let ink = '190,245,255';
  let painted = 0;

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const note = (text) => { if (root) root.querySelector('.holo-note').textContent = text; };
  const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
  const isLite = () => document.body.classList.contains('lite');
  const radius = () => Math.min(innerWidth, innerHeight) * .17 * globe.size;
  const onGlobe = (x, y) => globe.show && Math.hypot(x - globe.x, y - globe.y) < radius() * 1.15;

  function run(say) {
    closeRing();
    if (say === 'local:more' || say === 'local:help') { root.classList.toggle(say.slice(6)); return; }
    root.classList.remove('more');
    if (say === 'local:music') Panels.show({ type: 'findsong' });
    else if (say === 'local:globe') globe.show = !globe.show;
    else if (say === 'local:draw') {
      drawing = !drawing;
      root.classList.toggle('drawing', drawing);
      note(drawing ? 'Air draw is on. Pinch and move to draw. Press Draw again to stop.' : 'Air draw is off.');
    } else if (say === 'local:clear') { strokes = []; Panels.closeAll(); }
    else send(say);
  }
  const item = ([label, say], cls) => {
    const b = el('button', cls);
    b.type = 'button';
    b.dataset.holo = say;
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', ICON[label]);
    svg.append(path);
    b.append(svg, el('span', '', label));
    b.addEventListener('click', () => { Sfx.play('click'); run(say); });
    return b;
  };

  function closeRing() { root?.querySelector('.ring-menu')?.remove(); }
  function openRing(x, y) {
    if (!root) return;
    closeRing();
    const ring = el('div', 'ring-menu');
    ring.style.left = Math.max(165, Math.min(innerWidth - 165, x)) + 'px';
    ring.style.top = Math.max(165, Math.min(innerHeight - 165, y)) + 'px';
    DOCK.slice(0, 8).forEach((d, i) => {
      const b = item(d, 'ring-item');
      const a = (i / 8) * TAU - Math.PI / 2;
      b.style.setProperty('--x', Math.cos(a) * 125 + 'px');
      b.style.setProperty('--y', Math.sin(a) * 125 + 'px');
      b.style.animationDelay = i * .035 + 's';
      ring.append(b);
    });
    root.append(ring);
    Sfx.play('listen');
    setTimeout(() => ring.remove(), 7000);
  }

  // ---- a wheel of apps around each open hand, pressed by pinching it with the other hand
  const wheels = [];
  function wheel(i, centre, size) {
    let w = wheels[i];
    if (!w?.node.isConnected) {
      const node = el('div', 'hand-wheel');
      WHEEL.forEach((name, k) => {
        const b = item(DOCK.find((d) => d[0] === name), 'ring-item');
        b.style.setProperty('--k', k);
        node.append(b);
      });
      root.append(node);
      w = wheels[i] = { node };
      Sfx.play('listen');
    }
    const radius = Math.max(95, Math.min(170, size * 1.25));
    [...w.node.children].forEach((b, k) => {
      const a = -Math.PI * 1.08 + (k / (WHEEL.length - 1)) * Math.PI * 1.16; // an arc over the fingers
      b.style.translate = `${Math.cos(a) * radius}px ${Math.sin(a) * radius}px`;
    });
    w.node.style.left = centre.x + 'px';
    w.node.style.top = centre.y + 'px';
    w.until = performance.now() + 1400; // lingers while the other hand reaches over
  }
  function sweepWheels() {
    wheels.forEach((w, i) => { if (w && performance.now() > w.until) { w.node.remove(); wheels[i] = null; } });
  }

  // ---- holding a window: it lights up, and a close target appears
  function hold(win, on) {
    if (!win) return;
    win.classList.toggle('grabbed', on);
    root?.classList.toggle('holding', on);
  }
  const overClose = (x, y) => Math.hypot(x - innerWidth / 2, y - 70) < 90;
  function drop(win, x, y) {
    hold(win, false);
    if (!win) return;
    // let go on the close target, or fling it off the side
    if (overClose(x, y) || x < 30 || x > innerWidth - 30) { win.querySelector('.pop-bar button')?.click(); Sfx.play('sleep'); note('Closed.'); }
  }

  // ---- two open hands together, then pulled apart: the desk opens up
  let joined = 0;
  function spread(a, b) {
    const gap = dist(a, b), now = performance.now();
    if (gap < innerWidth * .14) joined = now;
    else if (joined && now - joined < 1200 && gap > innerWidth * .42) {
      joined = 0;
      Object.assign(globe, { show: true, size: 1.35, speed: .07 });
      Panels.show({ type: 'system' });
      Panels.show({ type: 'lists' });
      Sfx.play('boot');
      note('Holo desk is open.');
    }
  }

  // ---- mouse does everything hands do
  function mouse() {
    let grab = null;
    root.addEventListener('pointerdown', (e) => {
      if (e.button || e.target.closest('button, .pop')) return;
      grab = { x: e.clientX, y: e.clientY, what: drawing ? 'draw' : onGlobe(e.clientX, e.clientY) ? 'globe' : '' };
      if (grab.what === 'draw') strokes.push([{ x: e.clientX, y: e.clientY }]);
      root.setPointerCapture(e.pointerId);
    });
    root.addEventListener('pointermove', (e) => {
      if (!grab) return;
      if (grab.what === 'draw') strokes.at(-1)?.push({ x: e.clientX, y: e.clientY });
      if (grab.what === 'globe') spinGlobe(e.clientX - grab.x, e.clientY - grab.y);
      grab.x = e.clientX;
      grab.y = e.clientY;
    });
    root.addEventListener('pointerup', () => { grab = null; });
    let carried = null;
    document.addEventListener('pointerdown', (e) => {
      const bar = root && e.target.closest?.('.pop-bar');
      if (bar && !e.target.closest('button')) { carried = bar.closest('.pop'); hold(carried, true); }
    });
    document.addEventListener('pointerup', (e) => { if (carried && root) drop(carried, e.clientX, e.clientY); carried = null; });
    root.addEventListener('wheel', (e) => { if (onGlobe(e.clientX, e.clientY)) globe.size = Math.max(.5, Math.min(2.4, globe.size - e.deltaY * .001)); }, { passive: true });
    root.addEventListener('contextmenu', (e) => { e.preventDefault(); openRing(e.clientX, e.clientY); });
  }
  function spinGlobe(dx, dy) {
    globe.spin += dx * .008;
    globe.speed = Math.max(-.08, Math.min(.08, dx * .002)); // flick it and it keeps going
    globe.tilt = Math.max(-1.2, Math.min(1.2, globe.tilt + dy * .006));
  }

  async function start() {
    if (root) return;
    document.body.classList.add('holo');
    root = el('div', 'holo-layer');
    const video = el('video', 'holo-video');
    video.autoplay = true;
    video.muted = true;
    video.playsInline = true;
    const dock = el('nav', 'dock');
    const main = ['Talk', 'Create', 'Draw', 'Music'];
    const drawer = el('div', 'holo-more');
    for (const d of DOCK) (main.includes(d[0]) ? dock : drawer).append(item(d, 'dock-item'));
    dock.append(item(['More', 'local:more'], 'dock-item'), item(['Help', 'local:help'], 'dock-item'));
    drawer.addEventListener('click', (e) => { if (e.target.closest('button')) setTimeout(() => root?.classList.remove('more'), 0); });
    canvas = el('canvas', 'holo-hands');
    const exit = el('button', 'holo-exit', '× Exit');
    exit.type = 'button';
    exit.addEventListener('click', () => stop());
    const title = el('div', 'holo-title');
    title.append(el('b', '', 'HOLO DESK'), el('span', 'holo-clock'), el('span', 'holo-count', 'MOUSE CONTROL'));
    const guide = el('ul', 'holo-guide');
    for (const [move, does] of [['Pinch', 'press and drag'], ['Pinch the brain', 'spin it'], ['Two pinches', 'resize a window or the brain'],
      ['Open your hand', 'app wheel (pinch it with the other)'], ['Hands together, pull apart', 'open the desk'],
      ['Drop a window up top', 'close it'], ['Swipe fast', 'clear everything'], ['Thumbs up or down', 'volume'],
      ['Rock sign', 'play or pause'], ['Three fingers', 'next song'], ['Peace sign', 'take a photo'], ['Fist', 'hide or show windows'],
      ['Say bigger hands', 'or smaller hands'], ['Say center my hands', 'if they sit off to one side']]) {
      const li = el('li');
      li.append(el('b', '', move), el('span', '', does));
      guide.append(li);
    }
    root.append(video, el('div', 'holo-grid'), el('div', 'holo-close', 'DROP HERE TO CLOSE'), canvas, title, guide, el('div', 'holo-note', 'Starting camera...'), dock, exit);
    mouse();
    document.body.append(root);
    plugins.forEach((p) => p.build(root));
    const powers = root.querySelector('.powers');
    if (powers) drawer.append(powers); // the tools live in More too
    root.append(drawer);
    if (innerWidth > 1100 && innerHeight > 760) { // the how-to shows for a moment, then gets out of the way
      const mine = root;
      mine.classList.add('help');
      setTimeout(() => mine.classList.remove('help'), 12000);
    }
    Object.assign(globe, { show: true, x: innerWidth / 2, y: innerHeight * .44, size: 1 });
    seen = [];
    drawing = false;
    Sfx.play('boot');
    paint(root);
    await camera(video);
  }

  async function camera(video) {
    const mine = root;
    let got;
    try {
      got = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: isLite() ? 640 : 1280 }, height: { ideal: isLite() ? 360 : 720 }, frameRate: { ideal: 30 }, facingMode: 'user' } });
    } catch (err) {
      if (root !== mine) return;
      root.classList.add('no-camera');
      note(err.name === 'NotAllowedError'
        ? 'The camera is blocked. Allow it from the icon at the top of the window. On a Mac, also check System Settings, Privacy, Camera, and tick Chrome.'
        : 'No camera here. The mouse works instead: drag the globe and windows, or right-click for the ring menu.');
      const retry = el('button', 'holo-get', 'Try the camera again');
      retry.addEventListener('click', () => { retry.remove(); root.classList.remove('no-camera'); note('Starting camera...'); camera(video); });
      root.append(retry);
      return;
    }
    if (root !== mine) { got.getTracks().forEach((t) => t.stop()); return; } // closed while we waited
    stream = got;
    video.srcObject = stream;
    video.play().catch(() => {});
    const status = await fetch('/api/status').then((r) => r.json()).catch(() => ({}));
    if (root !== mine) return;
    if (!status.hands) {
      note('Camera on. Hand tracking needs a one-time download (about 20 MB from Google).');
      const get = el('button', 'holo-get', 'Download hand tracking');
      get.addEventListener('click', async () => {
        get.disabled = true;
        note('Downloading hand tracking...');
        const r = await Panels.action({ action: 'get_hands' });
        get.remove();
        if (r.ok) track(video); else note('The download failed. Check the internet, close Holo Desktop and open it again.');
      });
      root.append(get);
      return;
    }
    track(video);
  }

  async function track(video) {
    const mine = root;
    try {
      const vision = await import('/vendor/vision_bundle.mjs');
      const files = await vision.FilesetResolver.forVisionTasks('/vendor/wasm');
      const make = (delegate) => vision.HandLandmarker.createFromOptions(files, {
        baseOptions: { modelAssetPath: '/vendor/hand_landmarker.task', delegate }, runningMode: 'VIDEO', numHands: 2,
        minHandDetectionConfidence: 0.45, minHandPresenceConfidence: 0.4, minTrackingConfidence: 0.4,
      });
      const first = localStorage.getItem('jarvis.hands') === 'cpu' ? 'CPU' : 'GPU';
      const made = await make(first).catch(() => make(first === 'GPU' ? 'CPU' : 'GPU'));
      if (root !== mine) { made.close(); return; }
      tracker = made;
    } catch (err) {
      console.error(err);
      note('Hand tracking could not start on this computer. The mouse still works.');
      return;
    }
    note('Hands ready. Show me your hand.');
    running = true;
    Tracking.reset();
    let last = -1, looked = 0, cost = 40, drawn = performance.now(), looks = [], tried = false;
    (function loop() {
      if (!running || root !== mine) return;
      requestAnimationFrame(loop);
      const now = performance.now();
      // look as often as this computer can manage while still leaving time to draw
      // light mode leaves half the time free, and looks less often when no hand is in view
      const wait = !isLite() ? Math.max(33, cost * 1.35) : now - (looks.found || 0) > 2500 ? Math.max(220, cost * 3) : Math.max(75, cost * 2.2);
      if (video.readyState >= 2 && video.currentTime !== last && now - looked > wait) {
        last = video.currentTime;
        looked = now;
        const found = tracker.detectForVideo(video, now).landmarks || [];
        cost = cost * 0.85 + (performance.now() - now) * 0.15;
        const raw = found.map((marks) => marks.map((m) => toScreen(m, video)));
        learn(raw, now);
        if (raw.length) lastRaw = raw;
        Tracking.add(raw.map((pts) => pts.map(reach)), now);
        const seenAt = found.length ? now : looks.found || 0;
        looks = [...looks.filter((x) => now - x < 1000), now];
        looks.found = seenAt;
        // if the graphics chip turns out slow, try the processor once instead
        if (!tried && cost > 75 && looks.length > 4 && localStorage.getItem('jarvis.hands') !== 'cpu') {
          tried = true;
          localStorage.setItem('jarvis.hands', 'cpu');
          note('Switching hand tracking to a faster setting...');
          running = false;
          tracker.close();
          tracker = null;
          track(video);
          return;
        }
      }
      const frame = performance.now() - drawn;
      if (frame < 30 && isLite()) return;
      drawn = performance.now();
      feed(Tracking.points(drawn, frame));
      const count = root.querySelector('.holo-count');
      if (seen.length) count.textContent = `${seen.length} HAND${seen.length > 1 ? 'S' : ''} \u00b7 ${looks.length}/S`;
      // a hand that fills the picture leaves no room for the other one
      const close = seen.some((p) => dist(p[0], p[9]) > innerHeight * .3 * REACH);
      if (close && !root.dataset.close) note('Sit back a little, so both hands fit in the picture.');
      root.dataset.close = close ? '1' : '';
    })();
  }

  // Where your hands rest decides the middle of the screen. A laptop camera looks down at you, so hands held
  // comfortably show up low in its picture, and spread apart they'd sit in the bottom corners. JARVIS keeps
  // learning where you hold them (slowly, so pointing around doesn't move it) and treats that spot as the
  // screen's middle, then stretches the space around it so small moves reach every edge.
  // "Center my hands" sets it at once from where your hands are now.
  const REACH = 1.45;
  let rest = null;
  try { rest = JSON.parse(localStorage.getItem('jarvis.handrest') || 'null'); } catch { rest = null; }
  let restSaved = 0, learnt = 0;
  function middleOf(raw) {
    const palms = raw.map((pts) => pts[9]);
    return { x: palms.reduce((s, p) => s + p.x, 0) / palms.length / innerWidth, y: palms.reduce((s, p) => s + p.y, 0) / palms.length / innerHeight };
  }
  function learn(raw, now) {
    if (!raw.length) return;
    const m = middleOf(raw);
    if (!rest) rest = { x: .5, y: .62 }; // a first guess: a little low, where most people hold their hands
    // quick to learn the first time (about the first ten seconds), then slow, so reaching for the top of the
    // screen doesn't drag the middle along with it. Two hands say more about where the middle is than one.
    learnt += 1;
    const pull = (learnt < 250 && !rest.sure ? .03 : .0025) * (raw.length > 1 ? 1.6 : 1);
    if (learnt >= 250) rest.sure = true;
    rest.x += (Math.min(.75, Math.max(.25, m.x)) - rest.x) * pull;
    rest.y += (Math.min(.85, Math.max(.3, m.y)) - rest.y) * pull;
    if (now - restSaved > 5000) { restSaved = now; localStorage.setItem('jarvis.handrest', JSON.stringify(rest)); }
  }
  function centre() {
    const last = lastRaw;
    if (!last?.length) { note('Show me your hands first, then say center my hands.'); return; }
    rest = { ...middleOf(last), sure: true };
    localStorage.setItem('jarvis.handrest', JSON.stringify(rest));
    note('Hands centred. Where they are now is the middle of the screen.');
  }
  let lastRaw = [];
  // camera point -> screen point, stretched around where your hands rest
  function reach(p) {
    const r = rest || { x: .5, y: .62 };
    // below the resting spot there's often only a sliver of camera picture left, so that part stretches more
    // (up to 3x), letting a small dip of the hand still reach the dock at the bottom
    const dy = p.y - r.y * innerHeight;
    const down = Math.max(REACH, Math.min(3, .5 / Math.max(.05, .97 - r.y) / 1.18));
    return { x: innerWidth / 2 + (p.x - r.x * innerWidth) * REACH, y: innerHeight / 2 + dy * (dy > 0 ? down : REACH) };
  }

  // camera point -> screen point (mirrored, matching the "cover" fit of the video)
  function toScreen(p, video) {
    const scale = Math.max(innerWidth / video.videoWidth, innerHeight / video.videoHeight);
    const w = video.videoWidth * scale, h = video.videoHeight * scale;
    const x = (innerWidth - w) / 2 + (1 - p.x) * w, y = (innerHeight - h) / 2 + p.y * h;
    return { x, y };
  }

  // one look at the hands, already in screen points
  function feed(found) {
    if (!root) return;
    seen = found;
    root.classList.toggle('has-hands', found.length > 0); // the help list fades so it never hides your hands
    found.forEach((pts, i) => gesture(hands[i] || (hands[i] = { x: 0, y: 0, down: false, still: 0, cool: 0, path: [] }), pts));
    for (let i = found.length; i < hands.length; i++) release(hands[i]);
    if (found.length > 1 && hands[0].open && hands[1].open) spread(hands[0], hands[1]);
    sweepWheels();
    // two pinches at once: stretch whatever they hold
    const [a, b] = hands;
    if (found.length > 1 && a.down && b.down && !drawing) {
      const gap = dist(a, b);
      if (!two) {
        const win = a.win || b.win;
        two = { gap, win, size: win ? Number(win.dataset.scale || 1) : globe.size };
        a.moved = b.moved = true;
      }
      const size = Math.max(.5, Math.min(2.4, two.size * gap / (two.gap || 1)));
      if (two.win) { two.win.dataset.scale = size; two.win.style.scale = size; } else globe.size = size;
    } else two = null;
    plugins.forEach((p) => p.hands(found, hands));
    root.querySelector('.holo-count').textContent = found.length ? `${found.length} HAND${found.length > 1 ? 'S' : ''} TRACKED` : 'NO HANDS IN VIEW';
  }

  function release(hand) {
    hand.hover?.classList.remove('hand-hover');
    hand.hover = null;
    hand.win?.pinchEnd?.(); // the workshop saves the change when you let go
    if (hand.down && hand.win) drop(hand.win, hand.x, hand.y);
    hand.open = false;
    if (hand.down && hand.target && !hand.moved) hand.target.closest('button')?.click();
    hand.down = false;
    hand.target = null;
    hand.still = 0;
    hand.path = [];
    hand.shape = '';
  }
  // what you meant to press: the thing under the pinch, or a button just beside it
  function pick(x, y) {
    const under = document.elementFromPoint(x, y);
    if (under?.closest('button, .pop')) return under;
    for (const reach of [24, 44]) {
      for (let k = 0; k < 8; k++) {
        const near = document.elementFromPoint(x + Math.cos(k * TAU / 8) * reach, y + Math.sin(k * TAU / 8) * reach);
        if (near?.closest('button')) return near;
      }
    }
    return under;
  }
  // Your hands size themselves to the screen: big enough to see wherever you sit, a little bigger as you
  // come closer. "Bigger hands" and "smaller hands" change it.
  let handSize = Number(localStorage.getItem('jarvis.handsize')) || 1;
  function scaleFor(palm, count = 1) {
    const comfy = Math.min(innerWidth, innerHeight) * .17 * (count > 1 ? .92 : 1);
    const near = Math.max(.82, Math.min(1.22, Math.pow((palm || comfy) / comfy, .3)));
    return Math.max(.2, Math.min(4, comfy * near * handSize / (palm || 1)));
  }
  function resize(step) {
    handSize = step ? Math.max(.5, Math.min(1.8, handSize * (step > 0 ? 1.25 : .8))) : 1;
    localStorage.setItem('jarvis.handsize', handSize);
    note(step ? `Hands ${step > 0 ? 'bigger' : 'smaller'}.` : 'Hands back to automatic size.');
  }
  const drawnPoint = (hand, p) => ({ x: hand.x + (p.x - hand.mid.x) * hand.scale, y: hand.y + (p.y - hand.mid.y) * hand.scale });
  // ---- hand signs: hold one still for a moment and it does something
  const SIGNS = {
    thumbup: { label: 'VOLUME UP', repeat: 900, run: () => media('volume_up') },
    thumbdown: { label: 'VOLUME DOWN', repeat: 900, run: () => media('volume_down') },
    rock: { label: 'PLAY / PAUSE', run: () => media('play') },
    three: { label: 'NEXT SONG', run: () => media('next') },
    peace: { label: 'PHOTO', run: () => window.holoTool('photo') },
    fist: { label: 'HIDE / SHOW WINDOWS', run: () => document.body.classList.toggle('tucked') },
  };
  const media = (what) => Panels.action({ action: 'media', what });
  const curled = (pts, size) => [8, 12, 16, 20].every((k) => dist(pts[0], pts[k]) < size * 1.25);
  function shapeOf(pts, size) {
    const up = (tip, joint) => dist(pts[0], pts[tip]) > Math.max(size * 1.5, dist(pts[0], pts[joint]) * 1.15);
    const down = (tip) => dist(pts[0], pts[tip]) < size * 1.35;
    if (curled(pts, size)) {
      const out = dist(pts[4], pts[17]) > size * 1.3 && dist(pts[4], pts[5]) > size * .6;
      if (out && pts[4].y < pts[0].y - size * .9 && pts[4].y < pts[5].y - size * .35) return 'thumbup';
      if (out && pts[4].y > pts[0].y + size * .45) return 'thumbdown';
      return 'fist';
    }
    const [index, middle, third, little] = [up(8, 6), up(12, 10), up(16, 14), up(20, 18)];
    if (index && middle && down(16) && down(20)) return 'peace';
    if (index && little && down(12) && down(16)) return 'rock';
    if (index && middle && third && down(20)) return 'three';
    return '';
  }
  function sign(hand, shape, moved) {
    const now = performance.now();
    if (shape !== hand.shape || moved > 26 || hand.down || drawing) {
      // a single odd look doesn't restart the count
      if (shape !== hand.shape && moved <= 26 && !hand.down && (hand.odd = (hand.odd || 0) + 1) < 3) return;
      Object.assign(hand, { shape: hand.down || drawing ? '' : shape, shapeAt: now, fired: 0, odd: 0 });
      return;
    }
    hand.odd = 0;
    const found = SIGNS[shape];
    if (!found || now - hand.shapeAt < 750 || now < (hand.cool || 0)) return;
    if (hand.fired && (!found.repeat || now - hand.fired < found.repeat)) return;
    hand.fired = now;
    found.run();
    Sfx.play('click');
    note(found.label.charAt(0) + found.label.slice(1).toLowerCase() + '.');
  }

  function gesture(hand, pts) {
    const size = dist(pts[0], pts[9]) || 1;
    const tip = pts[8], thumb = pts[4];
    const mid = { x: (tip.x + thumb.x) / 2, y: (tip.y + thumb.y) / 2 };
    // a little extra reach, so the dock and side buttons are easy to get to
    const keep = (v, edge) => Math.max(2, Math.min(edge - 2, v)); // the pointer never leaves the screen
    const aim = { x: keep(innerWidth / 2 + (mid.x - innerWidth / 2) * 1.18, innerWidth), y: keep(innerHeight / 2 + (mid.y - innerHeight / 2) * 1.22, innerHeight) };
    // tiny wobbles are damped hard (or ignored), real moves are followed straight away
    const far = Math.hypot(aim.x - hand.x, aim.y - hand.y);
    const follow = far < 2.5 ? 0 : Math.min(.85, .16 + far / 110);
    const x = hand.x + (aim.x - hand.x) * follow, y = hand.y + (aim.y - hand.y) * follow;
    hand.mid = mid;
    const wanted = scaleFor(size, seen.length);
    hand.scale = hand.scale ? hand.scale + (wanted - hand.scale) * .3 : wanted; // glides, never jumps
    const dx = x - hand.x, dy = y - hand.y;
    hand.x = x;
    hand.y = y;
    const gap = dist(tip, thumb) / size;
    // light up what a pinch would press right now
    const aimed = hand.down ? hand.hover : pick(x, y)?.closest?.('button') || null;
    if (aimed !== hand.hover) { hand.hover?.classList.remove('hand-hover'); aimed?.classList.add('hand-hover'); hand.hover = aimed; }
    if (!hand.down && gap < .34 && !curled(pts, size)) { // pinch starts (a closed fist isn't one)
      hand.down = true;
      hand.moved = false;
      hand.travel = 0;
      hand.target = pick(x, y);
      const win = hand.target?.closest('.pop');
      hand.win = win && !hand.target.closest('button') ? win : null;
      hand.globe = !hand.win && !hand.target?.closest('button') && onGlobe(x, y);
      hold(hand.win, true);
      if (drawing && !hand.target?.closest('button')) strokes.push(hand.stroke = []);
      else hand.stroke = null;
      Sfx.play('click');
      bursts.push({ x, y, t: performance.now() });
    } else if (hand.down && gap > .52 && (hand.loose = (hand.loose || 0) + 1) > 1) {
      release(hand);
    } else if (hand.down) {
      if (gap <= .52) hand.loose = 0;
      // fingers opening to let go shouldn't count as dragging, or the press gets lost
      if (gap <= .45) hand.travel += Math.hypot(dx, dy);
      if (hand.travel > 60) hand.moved = true;
      if (hand.stroke) hand.stroke.push({ x, y });
      else if (hand.win?.spinWith?.(x, y, dx, dy)) { /* spinning the Earth */ }
      else if (!two && hand.win) {
        hand.win.style.left = parseFloat(hand.win.style.left || 0) + dx + 'px';
        hand.win.style.top = parseFloat(hand.win.style.top || 0) + dy + 'px';
      } else if (!two && hand.globe) spinGlobe(dx, dy);
    }
    const open = [8, 12, 16, 20].every((k) => dist(pts[0], pts[k]) > size * 1.6) && gap > .6;
    const now = performance.now();
    hand.path = open && !hand.down ? [...hand.path, { x: pts[9].x, t: now }].filter((p) => now - p.t < 260) : [];
    if (hand.path.length > 2 && Math.abs(pts[9].x - hand.path[0].x) > innerWidth * .3 && now > hand.cool) { // swipe
      Panels.closeAll();
      strokes = [];
      closeRing();
      Sfx.play('wake');
      note('Cleared.');
      hand.cool = now + 1500;
      hand.path = [];
    }
    hand.open = open && !hand.down;
    sign(hand, hand.open ? '' : shapeOf(pts, size), Math.hypot(dx, dy));
    // hold a hand open for a moment and its wheel appears, then follows it
    const index = hands.indexOf(hand);
    // only one wheel at a time, so the pressing hand doesn't open its own on top
    if (hand.open && (wheels[index] || (Math.hypot(dx, dy) < 14 && !wheels.some(Boolean)))) {
      hand.since = hand.since || performance.now();
      hand.still = Math.min(10, Math.floor((performance.now() - hand.since) / 45));
      if (index >= 0 && hand.still > 9) wheel(index, drawnPoint(hand, pts[9]), size * hand.scale);
    } else { hand.still = 0; hand.since = 0; }
  }

  // ---- everything drawn over the camera
  function ring(ctx, x, y, r, from, length, width, alpha) {
    ctx.strokeStyle = `rgba(110,225,255,${alpha})`;
    ctx.lineWidth = width;
    ctx.beginPath();
    ctx.arc(x, y, r, from, from + length);
    ctx.stroke();
  }
  function paint(mine) {
    if (root !== mine) return;
    requestAnimationFrame(() => paint(mine));
    if (isLite() && performance.now() - painted < 30) return;
    painted = performance.now();
    if (canvas.width !== innerWidth || canvas.height !== innerHeight) { canvas.width = innerWidth; canvas.height = innerHeight; }
    const ctx = canvas.getContext('2d'), t = performance.now();
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.globalCompositeOperation = 'lighter';
    root.querySelector('.holo-clock').textContent = new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
    if (globe.show) {
      const R = radius(), { x, y } = globe;
      globe.speed += (.004 - globe.speed) * .012;
      globe.spin += globe.speed;
      Scene.brain(ctx, x, y, R, globe.spin, globe.tilt, isLite());
    }
    sweepWheels();
    for (const p of plugins) ink = p.draw(ctx, t, seen) || ink;
    ctx.lineCap = ctx.lineJoin = 'round';
    for (const stroke of strokes) {
      for (const [width, style] of [[14, `rgba(${ink},.2)`], [4, `rgba(${ink},.95)`]]) {
        ctx.lineWidth = width; ctx.strokeStyle = style; ctx.beginPath();
        stroke.forEach((p) => ctx.lineTo(p.x, p.y));
        ctx.stroke();
      }
    }
    bursts = bursts.filter((b) => t - b.t < 420);
    for (const b of bursts) { const age = Math.max(0, (t - b.t) / 420); ring(ctx, b.x, b.y, 12 + age * 46, 0, TAU, 3 * (1 - age) + .5, 1 - age); }
    seen.forEach((raw, i) => {
      const hand = hands[i];
      if (!hand?.mid) return;
      const pts = raw.map((p) => drawnPoint(hand, p));
      const size = dist(pts[0], pts[9]) || 1, thick = Math.max(2.5, size * .035);
      const c = { x: (pts[0].x + pts[9].x) / 2, y: (pts[0].y + pts[9].y) / 2 };
      ctx.fillStyle = 'rgba(70,200,255,.1)';
      ctx.beginPath(); [0, 1, 5, 9, 13, 17].forEach((k) => ctx.lineTo(pts[k].x, pts[k].y)); ctx.fill();
      for (const [wide, style] of [[thick * 3.4, 'rgba(70,190,255,.14)'], [thick, 'rgba(170,238,255,.92)']]) {
        ctx.strokeStyle = style; ctx.lineWidth = wide; ctx.beginPath();
        for (const chain of [[0, 1, 2, 3, 4], [0, 5, 6, 7, 8], [5, 9, 10, 11, 12], [9, 13, 14, 15, 16], [13, 17, 18, 19, 20], [0, 17]]) {
          chain.forEach((k, n) => (n ? ctx.lineTo(pts[k].x, pts[k].y) : ctx.moveTo(pts[k].x, pts[k].y)));
        }
        ctx.stroke();
      }
      ctx.fillStyle = '#f2fdff';
      for (const k of [4, 8, 12, 16, 20]) { ctx.beginPath(); ctx.arc(pts[k].x, pts[k].y, Math.max(3.5, size * .055), 0, TAU); ctx.fill(); }
      // the pointer: an open ring, closing tight when you pinch
      ring(ctx, hand.x, hand.y, hand.down ? Math.max(9, size * .11) : Math.max(16, size * .22), t * .004, hand.down ? TAU : 4.6, hand.down ? 5 : 3, 1);
      if (hand.still > 2 && hand.still <= 9) ring(ctx, c.x, c.y, size * .95, -Math.PI / 2, hand.still / 9 * TAU, 4, 1);
      const holding = SIGNS[hand.shape];
      if (holding && !hand.down) {
        ring(ctx, c.x, c.y, size * 1.05, -Math.PI / 2, Math.min(1, (t - hand.shapeAt) / 750) * TAU, 5, 1);
        ctx.fillStyle = '#e4fbff'; ctx.font = '600 15px Orbitron, sans-serif'; ctx.textAlign = 'center';
        ctx.fillText(holding.label, c.x, c.y + size * 1.4);
      }
      if (hand.open) ring(ctx, c.x, c.y, size * 1.15, t * .0011, 5.2, 1.5, .5); // a halo behind an open hand
    });
  }

  function stop() {
    running = false;
    plugins.forEach((p) => p.leave());
    if (stream) stream.getTracks().forEach((t) => t.stop());
    if (tracker) tracker.close();
    stream = tracker = null;
    if (root) root.remove();
    root = null;
    document.querySelectorAll('.hand-hover').forEach((b) => b.classList.remove('hand-hover'));
    hands.length = 0;
    seen = []; strokes = []; bursts = []; two = null; wheels.length = 0; joined = 0;
    document.body.classList.remove('holo', 'tucked');
  }
  document.addEventListener('keydown', (e) => { if (e.code === 'Escape' && root) stop(); });
  return { start, stop, resize, centre, get on() { return !!root; }, use: (p) => plugins.push(p), gesture, hands, feed, globe, get strokes() { return strokes; } };
})();

// ---------------------------------------------------------------- wake by clap or voice where Windows can't (Mac)
const BrowserWake = (() => {
  let started = false, mic = null, opening = false;
  async function open() {
    opening = true;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
      const ctx = new AudioContext();
      const meter = ctx.createAnalyser();
      meter.fftSize = 512;
      ctx.createMediaStreamSource(stream).connect(meter);
      const data = new Float32Array(meter.fftSize);
      let floor = 0.01, candidate = null, first = 0, loudBefore = false;
      const timer = setInterval(() => {
        meter.getFloatTimeDomainData(data);
        let peak = 0, rough = 0, total = 0;
        for (let i = 0; i < data.length; i++) {
          peak = Math.max(peak, Math.abs(data[i]));
          total += Math.abs(data[i]);
          if (i) rough += Math.abs(data[i] - data[i - 1]);
        }
        const now = performance.now(), loud = peak > Math.max(0.14, floor * 8);
        if (candidate) {
          if (now - candidate.at > 30 && peak < candidate.peak * 0.35) { // died fast: a clap if it was crisp
            if (candidate.crisp > 0.25) {
              if (now - first > 120 && now - first < 800) { first = 0; send('hey jarvis', true); } else first = now;
            }
            candidate = null;
          } else if (now - candidate.at > 150) candidate = null;
        } else if (loud && !loudBefore) candidate = { at: now, peak, crisp: rough / (total || 1) };
        else floor = floor * 0.97 + Math.min(peak, 0.2) * 0.03;
        loudBefore = loud;
      }, 20);
      mic = { close() { clearInterval(timer); stream.getTracks().forEach((t) => t.stop()); ctx.close(); } };
      ctx.resume().catch(() => {});
    } catch { /* no microphone allowed: clapping just does nothing */ }
    opening = false;
  }
  return {
    start(isAsleep) {
      if (started) return;
      started = true;
      setInterval(() => {
        const wanted = isAsleep() && $('clapBtn').getAttribute('aria-pressed') !== 'false';
        if (wanted && !mic && !opening) open();
        else if (!wanted && mic) { mic.close(); mic = null; }
      }, 700);
    },
  };
})();
