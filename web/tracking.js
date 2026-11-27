// Makes hand tracking steady on slower computers: a smoothing filter, hands that survive a few
// missed looks, and points that glide between looks.
'use strict';
const Tracking = (() => {
  const KEEP = 280; // how long a lost hand is remembered, in milliseconds
  let hands = [];

  // "one euro" filter: very steady when you hold still, quick when you move
  const alpha = (cutoff, dt) => 1 / (1 + 1 / (2 * Math.PI * cutoff * dt));
  function filter(axis, value, dt) {
    if (axis.x === undefined) { axis.x = value; axis.speed = 0; return value; }
    axis.speed += alpha(1.2, dt) * ((value - axis.x) / dt - axis.speed);
    axis.x += alpha(0.9 + 0.011 * Math.abs(axis.speed), dt) * (value - axis.x); // calmer when you hold still
    return axis.x;
  }

  // one look from the camera: a list of hands, each 21 screen points
  function add(found, now) {
    const free = new Set(hands);
    for (const raw of found) {
      let best = null, reach = 420; // a quick hand can travel a long way between looks
      for (const hand of free) {
        const gap = Math.hypot(hand.aim[0].x - raw[0].x, hand.aim[0].y - raw[0].y);
        if (gap < reach) { best = hand; reach = gap; }
      }
      if (!best) {
        best = { axes: raw.map(() => [{}, {}]), aim: raw, shown: raw.map((p) => ({ x: p.x, y: p.y })), seen: now, born: now + hands.length / 1000 };
        hands.push(best);
      } else free.delete(best);
      const dt = Math.max(0.008, Math.min(0.2, (now - best.seen) / 1000 || 0.033));
      best.aim = raw.map((p, i) => ({ x: filter(best.axes[i][0], p.x, dt), y: filter(best.axes[i][1], p.y, dt) }));
      best.seen = now;
    }
    // the hands seen in this look come first, so a stale copy can never push out a real hand
    hands = hands.filter((h) => now - h.seen < KEEP).sort((a, b) => b.seen - a.seen).slice(0, 2).sort((a, b) => a.born - b.born);
  }

  // where the hands are for this frame
  function points(now, frame = 16) {
    hands = hands.filter((h) => now - h.seen < KEEP);
    const glide = 1 - Math.exp(-frame / 50); // the same smoothness at any frame rate
    return hands.map((hand) => {
      hand.shown.forEach((p, i) => { p.x += (hand.aim[i].x - p.x) * glide; p.y += (hand.aim[i].y - p.y) * glide; });
      return hand.shown;
    });
  }
  return { add, points, reset() { hands = []; } };
})();
