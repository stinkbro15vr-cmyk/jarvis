// Now Playing: like the Spotify phone app. Big cover on a background tinted from it, the song, a progress bar,
// controls, lyrics that light up line by line with the song, and a few words about it.
// The sound itself comes from a hidden YouTube player (the whole song), or Apple's 30 second preview.
'use strict';
const NowPlaying = (() => {
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
  const clock = (s) => (Number.isFinite(s) && s >= 0 ? `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}` : '0:00');
  const ICON = {
    play: '<svg viewBox="0 0 24 24"><path d="M8 5v14l11-7z"/></svg>',
    pause: '<svg viewBox="0 0 24 24"><path d="M7 5h4v14H7zM13 5h4v14h-4z"/></svg>',
    back: '<svg viewBox="0 0 24 24"><path d="M6 6h2v12H6zM9.5 12 18 6v12z"/></svg>',
    next: '<svg viewBox="0 0 24 24"><path d="M16 6h2v12h-2zM6 18V6l8.5 6z"/></svg>',
  };
  const iconButton = (cls, icon, label, run) => {
    const b = el('button', 'np-btn ' + cls);
    b.type = 'button';
    b.innerHTML = ICON[icon];
    b.setAttribute('aria-label', label);
    b.addEventListener('click', () => { Sfx.play('click'); run(b); });
    return b;
  };
  // "[01:02.50] words" -> [{t: 62.5, words}]
  function timed(lrc) {
    const out = [];
    for (const line of (lrc || '').split('\n')) {
      const m = line.match(/^\[(\d+):(\d+(?:\.\d+)?)\](.*)$/);
      if (m) out.push({ t: Number(m[1]) * 60 + Number(m[2]), words: m[3].trim() || '♪' });
    }
    return out;
  }
  // the cover's main colour, darkened so white words always read well on it
  function tint(img, win) {
    try {
      const c = document.createElement('canvas');
      c.width = c.height = 24;
      const x = c.getContext('2d');
      x.drawImage(img, 0, 0, 24, 24);
      const px = x.getImageData(0, 0, 24, 24).data;
      let r = 0, g = 0, b = 0, n = 0;
      for (let i = 0; i < px.length; i += 4) {
        const hi = Math.max(px[i], px[i + 1], px[i + 2]), lo = Math.min(px[i], px[i + 1], px[i + 2]);
        const weight = 1 + (hi - lo) / 40; // colourful pixels count more than grey ones
        r += px[i] * weight; g += px[i + 1] * weight; b += px[i + 2] * weight; n += weight;
      }
      const k = Math.min(1, 150 / Math.max(r / n, g / n, b / n, 1));
      win.style.setProperty('--np', `${Math.round(r / n * k)}, ${Math.round(g / n * k)}, ${Math.round(b / n * k)}`);
    } catch { /* the cover can't be read: the default colour stays */ }
  }

  function show(d, { frame, close, isOpen, action, button }) {
    const { win, body } = frame('music', 'Now playing', 420);
    win.classList.add('np');
    const np = el('div', 'np-wrap');
    // top: where it's playing from
    const head = el('div', 'np-head');
    head.append(el('small', '', 'PLAYING FROM SEARCH'), el('b', '', d.album || d.title));
    // the cover
    const art = el('div', 'np-art');
    if (d.art) {
      const img = el('img');
      img.crossOrigin = 'anonymous';
      img.alt = '';
      img.onload = () => tint(img, win);
      img.src = d.art;
      art.append(img);
    } else art.append(el('div', 'np-noart', '♪'));
    // name and artist
    const names = el('div', 'np-names');
    const title = el('h3', '', d.title);
    if (d.explicit) title.append(el('span', 'np-e', 'E'));
    names.append(title, el('p', '', d.artist || ''));
    // progress
    const bar = el('div', 'np-bar');
    const fill = el('i');
    bar.append(fill);
    const times = el('div', 'np-times');
    const now = el('span', '', '0:00'), total = el('span', '', clock(d.length || 0));
    times.append(now, total);
    // controls
    const controls = el('div', 'np-controls');
    let playing = true;
    const toggle = iconButton('big', 'pause', 'Pause', () => win.control(playing ? 'pause' : 'play'));
    controls.append(iconButton('', 'back', 'Start again', () => seek(0)),
      toggle, iconButton('', 'next', 'Another song by them', () => window.send?.('play another song by them')));
    // lyrics and about, filled in a moment later
    const lyrics = el('section', 'np-card np-lyrics');
    lyrics.append(el('h4', '', 'Lyrics'), el('p', 'np-wait', 'Finding the lyrics…'));
    const about = el('section', 'np-card np-about');
    about.append(el('h4', '', 'About the song'));
    const facts = [d.album, d.year, d.genre].filter((x) => x && x !== 'None');
    if (facts.length) about.append(el('p', 'np-facts', facts.join(' · ')));
    const row = el('div', 'pop-row');
    np.append(head, art, names, bar, times, controls, lyrics, about, row);
    body.append(np);

    // ---- the sound
    let position = 0, length = d.length || 0, lines = [], current = -1, tickAt = performance.now(), base = 0;
    let tell = () => {}, seek = () => {};
    if (d.video && /^[\w-]{11}$/.test(d.video)) {
      const player = el('iframe', 'np-player');
      player.allow = 'autoplay; encrypted-media';
      player.referrerPolicy = 'strict-origin-when-cross-origin';
      tell = (func, args = []) => player.contentWindow?.postMessage(JSON.stringify({ event: 'command', func, args }), '*');
      seek = (s) => { tell('seekTo', [s, true]); base = s; tickAt = performance.now(); };
      const hear = (e) => {
        if (e.source !== player.contentWindow) return;
        let data; try { data = typeof e.data === 'string' ? JSON.parse(e.data) : e.data; } catch { return; }
        const info = data?.info;
        if (!info) return;
        if (Number.isFinite(info.currentTime)) { base = info.currentTime; tickAt = performance.now(); }
        if (info.duration > 0) { length = info.duration; total.textContent = clock(length); }
        if (info.playerState === 1 || info.playerState === 2) { playing = info.playerState === 1; toggle.innerHTML = ICON[playing ? 'pause' : 'play']; }
      };
      addEventListener('message', hear);
      player.addEventListener('load', () => player.contentWindow?.postMessage(JSON.stringify({ event: 'listening', id: 1, channel: 'widget' }), '*'));
      const wait = d.at ? 0 : 2600; // let JARVIS say the name first
      const startAt = Math.max(0, Number(d.at) || 0);
      const load = setTimeout(() => {
        player.src = `https://www.youtube-nocookie.com/embed/${d.video}?autoplay=1&enablejsapi=1&rel=0&playsinline=1&start=${startAt}&origin=${encodeURIComponent(location.origin)}`;
        base = startAt; tickAt = performance.now();
      }, wait);
      np.append(player);
      win.volume = (v) => tell('setVolume', [v]);
      win.cleanup = () => { clearTimeout(load); removeEventListener('message', hear); cancelAnimationFrame(frameId); window.songPlaying = false; };
      window.songPlaying = true;
      row.append(button('Open in Spotify', () => { win.control('pause'); action({ action: 'spotify', query: d.search || d.query }); }),
        button('YouTube', () => { win.control('pause'); window.open(`https://www.youtube.com/watch?v=${d.video}`, '_blank', 'noopener'); }));
      win.control = (what) => {
        if (what === 'stop') { close('music'); return; }
        playing = what === 'play';
        tell(playing ? 'playVideo' : 'pauseVideo');
        toggle.innerHTML = ICON[playing ? 'pause' : 'play'];
        base = position; tickAt = performance.now();
      };
    } else if (d.preview) {
      const audio = new Audio(d.preview);
      audio.volume = 0.8;
      win.audio = audio;
      length = 30;
      total.textContent = '0:30';
      seek = (s) => { audio.currentTime = s; };
      audio.onplay = () => { playing = true; toggle.innerHTML = ICON.pause; };
      audio.onpause = () => { playing = false; toggle.innerHTML = ICON.play; };
      audio.ontimeupdate = () => { base = audio.currentTime; tickAt = performance.now(); };
      win.control = (what) => { if (what === 'stop') { close('music'); return; } if (what === 'play') audio.play(); else audio.pause(); };
      win.cleanup = () => { audio.pause(); cancelAnimationFrame(frameId); };
      setTimeout(() => { if (isOpen(win)) audio.play().catch(() => audio.onpause()); }, 3200);
      row.append(button('Open in Spotify', () => { audio.pause(); action({ action: 'spotify', query: d.search || d.query }); }));
      names.append(el('small', 'np-note', 'Preview · say "on Spotify" for the whole song'));
    } else {
      playing = false;
      toggle.innerHTML = ICON.play;
      row.append(button('Open in Spotify', () => action({ action: 'spotify', query: d.search || d.query })));
    }
    bar.addEventListener('click', (e) => {
      if (!length) return;
      const r = bar.getBoundingClientRect();
      seek(Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * length);
    });

    // ---- moving along: the bar, the clock and the lit-up lyric line
    let frameId = 0;
    const box = lyrics;
    (function tick() {
      if (!win.isConnected) return;
      position = playing ? base + (performance.now() - tickAt) / 1000 : base;
      if (length) position = Math.min(position, length);
      fill.style.width = length ? `${(position / length) * 100}%` : '0%';
      now.textContent = clock(position);
      if (lines.length) {
        let at = -1;
        for (let i = 0; i < lines.length && lines[i].t <= position + 0.25; i++) at = i;
        if (at !== current) {
          current = at;
          lines.forEach((l, i) => { l.node.classList.toggle('past', i < at); l.node.classList.toggle('now', i === at); });
          const line = lines[at]?.node;
          if (line) box.scrollTo({ top: line.offsetTop - box.clientHeight * 0.35, behavior: 'smooth' });
        }
      }
      frameId = requestAnimationFrame(tick);
    })();

    // ---- lyrics and the words about it
    action({ action: 'song_extra', title: d.title, artist: d.artist, album: d.album, length: d.length || 0 }).then((x) => {
      if (!win.isConnected) return;
      lyrics.querySelector('.np-wait')?.remove();
      const synced = timed(x.synced);
      if (synced.length && (d.video || !d.preview)) { // a preview is a clip from the middle, so its lyrics can't follow along
        lyrics.classList.add('synced');
        lines = synced.map((l) => {
          const node = el('p', 'np-line', l.words);
          node.addEventListener('click', () => seek(Math.max(0, l.t - 0.2)));
          lyrics.append(node);
          return { t: l.t, node };
        });
      } else if (x.lyrics) {
        x.lyrics.split('\n').forEach((w) => lyrics.append(el('p', 'np-line plain', w.trim() || ' ')));
      } else lyrics.append(el('p', 'np-wait', 'No lyrics found for this one.'));
      if (x.about) {
        about.append(el('p', '', x.about));
        if (x.link) {
          const more = el('a', 'np-more', 'Read more');
          more.href = x.link;
          more.target = '_blank';
          more.rel = 'noopener';
          about.append(more);
        }
      } else if (!facts.length) about.remove();
    });
  }
  return { show };
})();
