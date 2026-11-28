// The hologram table: smooth see-through models with glowing edges and grid lines, a lit table of turning rings,
// a beam, drifting light and bloom. Drag to turn, scroll to zoom, tap a part to pick it out, take it apart, print it.
'use strict';
(() => {
  const TAU = Math.PI * 2;
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const button = (label, run, cls) => {
    const b = el('button', cls || '', label);
    b.type = 'button';
    b.addEventListener('click', () => { Sfx.play('click'); run(); });
    return b;
  };
  const view = { spin: false, turn: 0, tilt: 0.3, zoom: 1, apart: 0, want: 0 };

  // "take it apart", "zoom in" and friends, by voice
  window.holoOpen = () => !!Panels.win('holo');
  window.holoView = (what) => {
    if (what === 'next') window.holoStep?.(1);
    if (what === 'prev') window.holoStep?.(-1);
    if (what === 'explode') view.want = 1;
    if (what === 'join') view.want = 0;
    if (what === 'spin') view.spin = true;
    if (what === 'still') view.spin = false;
    if (what === 'in') view.zoom = Math.min(2.6, view.zoom * 1.3);
    if (what === 'out') view.zoom = Math.max(0.5, view.zoom / 1.3);
  };

  // ---------------------------------------------------------------- shaders
  const HEAD = '#version 300 es\nprecision highp float;\n';
  const MODEL_V = `${HEAD}
  in vec3 aPos; in vec3 aNormal; in float aPart; in vec2 aUV; in float aTex;
  uniform mat4 uViewProj, uModel; uniform vec3 uOff[48];
  out vec3 vObj, vWorld, vNormal; out vec2 vUV; flat out int vPart; flat out int vTex;
  void main() {
    vPart = int(aPart + 0.5);
    vTex = int(aTex + 0.5);
    vUV = aUV;
    vec4 w = uModel * vec4(aPos + uOff[vPart], 1.0);
    vObj = aPos; vWorld = w.xyz; vNormal = mat3(uModel) * aNormal;
    gl_Position = uViewProj * w;
  }`;
  const MODEL_F = `${HEAD}
  in vec3 vObj, vWorld, vNormal; in vec2 vUV; flat in int vPart; flat in int vTex;
  uniform sampler2D uSkin0, uSkin1, uSkin2, uSkin3; uniform vec4 uHave;
  uniform mat4 uModel; uniform vec3 uEye; uniform float uTime, uBuilt, uSweep, uGrid, uTall, uBack, uFlicker, uDim; uniform int uPick;
  uniform vec4 uColor[48]; uniform vec3 uMid[48];
  out vec4 colour;
  float lines(float v, float width) { float f = fract(v); return 1.0 - smoothstep(0.0, max(fwidth(v), 1e-5) * width, min(f, 1.0 - f)); }
  void main() {
    if (vObj.z > uBuilt) discard;
    vec3 n = normalize(vNormal), v = normalize(uEye - vWorld);
    float facing = abs(dot(n, v));
    float rim = pow(1.0 - facing, 2.3);
    // contour lines that stick to the surface, in three directions
    vec3 q = vObj / uGrid, flatness = abs(normalize(transpose(mat3(uModel)) * n));
    float gz = lines(q.z, 1.3) * (1.0 - pow(flatness.z, 6.0));
    float gx = lines(q.x, 1.1) * (1.0 - pow(flatness.x, 4.0));
    float gy = lines(q.y, 1.1) * (1.0 - pow(flatness.y, 4.0));
    float grid = max(gz, max(gx, gy) * 0.5);
    float key = max(dot(n, normalize(vec3(-0.55, -0.6, 0.6))), 0.0);
    float scan = 0.84 + 0.16 * sin(gl_FragCoord.y * 1.35 - uTime * 8.0);
    float band = exp(-pow((vObj.z - uSweep) / (uTall * 0.016), 2.0));
    float edge = uBuilt < uTall * 1.2 ? exp(-pow((uBuilt - vObj.z) / (uTall * 0.025), 2.0)) : 0.0;
    bool mine = vPart == uPick;
    vec3 base = mine ? vec3(1.0, 0.52, 0.06) : vec3(0.015, 0.42, 0.95);
    vec3 hot = mine ? vec3(1.0, 0.88, 0.55) : vec3(0.5, 0.93, 1.0);
    vec4 paint = uColor[vPart];
    bool tinted = paint.a > -0.5;
    if (tinted && !mine) { base = paint.rgb; hot = mix(paint.rgb, vec3(1.0), 0.5); }
    vec3 c = base * (0.075 + 0.26 * key * key) + mix(base, hot, rim) * rim * 1.05 + hot * grid * (0.15 + 0.46 * rim + 0.15 * key)
      + hot * pow(key, 18.0) * 0.25 + hot * (band * 0.42 + edge * 1.4);
    if (tinted) { // in its own colours: solid enough to read, glowing at the edges
      float light = max(dot(n, normalize(vec3(-0.45, -0.75, 0.5))), 0.0);
      c = base * (0.2 + 0.62 * light + 0.1 * key) + mix(base, vec3(0.45, 0.85, 1.0), 0.55) * rim * 0.85
        + hot * grid * (0.045 + 0.16 * rim) + hot * pow(light, 14.0) * 0.32 + hot * (band * 0.22 + edge * 1.4);
      if (paint.a > 0.5) { // web lines
        vec3 d = vObj - uMid[vPart];
        float spokes = 16.0;
        float around = paint.a > 1.5 ? atan(d.z - uGrid * 0.2, d.x) : atan(d.y, d.x);
        float far = paint.a > 1.5 ? length(d.xz) : vObj.z + d.x * 0.35;
        float web = max(lines(around * spokes / 6.2831853, 1.5),
          lines((far - abs(sin(around * spokes * 0.5)) * uGrid * 0.7) / (uGrid * (paint.a > 1.5 ? 1.25 : 1.55)), 1.6));
        c *= 1.0 - 0.86 * web;
        c += vec3(0.5, 0.85, 1.0) * web * rim * 0.35;
      }
    }
    if (!tinted) {
      // like the video: a bright solid body in thick glowing bands
      float rows = sin(vObj.z / uTall * 6.2831853 * 24.0 - uTime * 0.8);
      float stripe = smoothstep(-0.55, 0.25, rows);
      float light = max(dot(n, normalize(vec3(-0.35, -0.85, 0.4))), 0.0);
      vec3 cyan = mine ? vec3(1.0, 0.6, 0.12) : vec3(0.08, 0.74, 1.0), white = mine ? vec3(1.0, 0.93, 0.75) : vec3(0.7, 0.97, 1.0);
      float shade = max(dot(n, normalize(vec3(-0.5, -0.7, 0.55))), 0.0), fill = max(dot(n, normalize(vec3(0.7, -0.4, -0.1))), 0.0);
      float body = (0.08 + 0.72 * pow(shade, 1.3) + 0.22 * fill) * (0.45 + 0.55 * stripe); // light and dark show the muscles
      vec3 paint = vec3(-1.0);
      if (vTex == 0 && uHave.x > 0.5) paint = texture(uSkin0, vUV).rgb;
      else if (vTex == 1 && uHave.y > 0.5) paint = texture(uSkin1, vUV).rgb;
      else if (vTex == 2 && uHave.z > 0.5) paint = texture(uSkin2, vUV).rgb;
      else if (vTex == 3 && uHave.w > 0.5) paint = texture(uSkin3, vUV).rgb;
      if (paint.x >= 0.0) { // the suit's markings: dark lines cut into the light, white parts shine
        float lum = dot(paint, vec3(0.3, 0.59, 0.11));
        float spread = smoothstep(0.02, 0.35, lum);
        body *= 0.32 + 0.78 * spread;
        body += pow(lum, 2.2) * 0.9; // white markings (emblem, eyes) shine
      }
      c = cyan * body * 0.9 + mix(cyan, white, 0.5) * pow(1.0 - facing, 1.8) * 0.6 + white * pow(shade, 16.0) * 0.3 * stripe + white * (band * 0.3 + edge * 1.4); // bright edges, like the video
    }
    if (uBack > 0.5) c = (tinted ? base : vec3(0.06, 0.6, 1.0)) * (0.005 + rim * 0.03);
    colour = vec4(c * scan * uFlicker * uDim, 1.0);
  }`;
  const FLOOR_V = `${HEAD}
  in vec2 aPos; uniform mat4 uViewProj; uniform vec3 uPlace; out vec2 vPos;
  void main() { vPos = aPos * 1.55; gl_Position = uViewProj * vec4(vPos * uPlace.z * 0.74 + uPlace.xy, 0.0, 1.0); }`;
  const FLOOR_F = `${HEAD}
  in vec2 vPos; uniform float uTime, uDim; out vec4 colour;
  float band(float r, float at, float wide) { float aa = fwidth(r); return 1.0 - smoothstep(wide - aa, wide + aa, abs(r - at)); }
  float dash(float a, float count, float duty, float speed) { return step(fract((a + uTime * speed) * count), duty); }
  void main() {
    float r = length(vPos), a = atan(vPos.y, vPos.x) / 6.2831853;
    float arc1 = step(fract(a + uTime * 0.05), 0.33) + step(0.5, fract(a + uTime * 0.05)) * step(fract(a + uTime * 0.05), 0.72);
    float arc2 = step(fract(a - uTime * 0.08), 0.55);
    float v = band(r, 1.3, 0.006) * 0.95 + band(r, 1.18, 0.018) * arc1 * 0.8 + band(r, 0.98, 0.006) * arc2 * 0.75
      + band(r, 0.74, 0.004) * 0.5 + band(r, 0.5, 0.012) * step(fract(a * 3.0 + uTime * 0.12), 0.6) * 0.55;
    float glow = exp(-r * r * 3.0) * 0.16 + exp(-pow(r - 1.3, 2.0) * 220.0) * 0.18;
    vec3 c = vec3(0.1, 0.72, 1.0) * (v + glow) * smoothstep(1.36, 1.32, r - 0.0) ;
    colour = vec4(c * uDim, 1.0);
  }`;
  const BEAM_V = `${HEAD}
  in vec2 aPos; uniform mat4 uViewProj; uniform vec3 uPlace; out float vUp, vAround;
  void main() {
    float angle = aPos.x * 6.2831853, wide = mix(0.62, 1.25, aPos.y);
    vUp = aPos.y; vAround = angle;
    gl_Position = uViewProj * vec4(vec2(cos(angle), sin(angle)) * wide * uPlace.z + uPlace.xy, aPos.y * 1.9 * uPlace.z, 1.0);
  }`;
  const BEAM_F = `${HEAD}
  in float vUp, vAround; uniform float uTime, uDim; out vec4 colour;
  void main() {
    float streak = 0.6 + 0.4 * sin(vAround * 31.0 + uTime * 0.7) * sin(vAround * 13.0 - uTime * 1.3);
    colour = vec4(vec3(0.05, 0.5, 1.0) * pow(1.0 - vUp, 2.0) * 0.045 * streak * uDim, 1.0);
  }`;
  const DUST_V = `${HEAD}
  in vec4 aSeed; uniform mat4 uViewProj; uniform vec3 uPlace; uniform float uTime, uSize, uBall; out float vLight;
  void main() {
    vec3 p;
    if (uBall > 0.5) { // while he's designing: a ball of light being woven
      float z = aSeed.z * 2.0 - 1.0, turn = aSeed.x * 6.2831853 + uTime * (0.4 + aSeed.w * 2.0) * (z > 0.0 ? 1.0 : -1.0);
      float wide = sqrt(max(0.0, 1.0 - z * z)), big = 0.5 + 0.04 * sin(uTime * 3.0 + aSeed.y * 20.0);
      p = vec3(cos(turn) * wide, sin(turn) * wide, z) * big + vec3(0.0, 0.0, 0.75);
      vLight = 0.35 + 0.65 * pow(abs(sin(uTime * 2.0 + aSeed.y * 30.0)), 3.0);
    } else {
      float h = fract(aSeed.z + uTime * (0.015 + aSeed.w * 0.05)), turn = aSeed.x * 6.2831853 + uTime * 0.06;
      float out_ = 0.15 + aSeed.y * 1.2;
      p = vec3(cos(turn) * out_, sin(turn) * out_, h * 1.9);
      vLight = sin(h * 3.14159) * (0.2 + 0.7 * aSeed.w);
    }
    gl_Position = uViewProj * vec4(p * uPlace.z + vec3(uPlace.xy, 0.0), 1.0);
    gl_PointSize = uSize * (0.5 + aSeed.w) / gl_Position.w;
  }`;
  const DUST_F = `${HEAD}
  in float vLight; out vec4 colour;
  void main() { float d = length(gl_PointCoord - 0.5); colour = vec4(vec3(0.45, 0.88, 1.0) * smoothstep(0.5, 0.05, d) * vLight * 0.8, 1.0); }`;
  const FULL_V = `${HEAD}
  out vec2 vUv;
  void main() { vUv = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); gl_Position = vec4(vUv * 2.0 - 1.0, 0.0, 1.0); }`;
  const BLUR_F = `${HEAD}
  in vec2 vUv; uniform sampler2D uImage; uniform vec2 uStep; out vec4 colour;
  void main() {
    vec3 c = texture(uImage, vUv).rgb * 0.227;
    c += (texture(uImage, vUv + uStep * 1.385).rgb + texture(uImage, vUv - uStep * 1.385).rgb) * 0.316;
    c += (texture(uImage, vUv + uStep * 3.23).rgb + texture(uImage, vUv - uStep * 3.23).rgb) * 0.0703;
    colour = vec4(c, 1.0);
  }`;
  const MIX_F = `${HEAD}
  in vec2 vUv; uniform sampler2D uScene, uNear, uFar; uniform float uFringe; out vec4 colour;
  void main() {
    vec3 s = texture(uScene, vUv).rgb;
    s.r = mix(s.r, texture(uScene, vUv + vec2(uFringe, 0.0)).r, 0.7);
    s.b = mix(s.b, texture(uScene, vUv - vec2(uFringe, 0.0)).b, 0.5);
    vec3 c = s + texture(uNear, vUv).rgb * 0.55 + texture(uFar, vUv).rgb * 0.7; // a strong halo, like light on glass
    c = vec3(1.0) - exp(-c * 1.35);
    colour = vec4(c, clamp(max(c.r, max(c.g, c.b)), 0.0, 1.0));
  }`;

  const SCAN_V = `${HEAD}
  in vec3 aPos; in vec3 aColor;
  uniform mat4 uViewProj, uModel; uniform float uTime, uBuilt, uSize, uSweep;
  out vec3 vColor;
  void main() {
    vec3 p = aPos;
    p.y += sin(uTime * 2.2 + aPos.z * 26.0) * 0.004;
    float band = exp(-pow((aPos.z - uSweep) / 0.025, 2.0)), edge = exp(-pow((uBuilt - aPos.z) / 0.03, 2.0));
    float scan = 0.86 + 0.14 * sin(aPos.z * 330.0 - uTime * 6.0);
    vColor = (aColor * scan + vec3(0.35, 0.85, 1.0) * (band * 0.5 + edge * 1.2)) * step(aPos.z, uBuilt);
    gl_Position = uViewProj * uModel * vec4(p, 1.0);
    gl_PointSize = uSize / gl_Position.w;
  }`;
  const SCAN_F = `${HEAD}
  in vec3 vColor; uniform float uDim; out vec4 colour;
  void main() { float d = length(gl_PointCoord - 0.5); colour = vec4(vColor * uDim * smoothstep(0.62, 0.28, d), 1.0); }`;

  // turn a photo into points with depth: the background is peeled away if it's plain, and what's left is puffed up
  function scanPhoto(image) {
    const wide = Math.min(250, image.naturalWidth), tall = Math.max(1, Math.min(300, Math.round(wide * image.naturalHeight / image.naturalWidth)));
    const sheet = document.createElement('canvas');
    sheet.width = wide;
    sheet.height = tall;
    const g = sheet.getContext('2d', { willReadFrequently: true });
    g.drawImage(image, 0, 0, wide, tall);
    const px = g.getImageData(0, 0, wide, tall).data, n = wide * tall;
    const edge = [];
    for (let x = 0; x < wide; x++) edge.push(x, (tall - 1) * wide + x);
    for (let y = 0; y < tall; y++) edge.push(y * wide, y * wide + wide - 1);
    const middle = [0, 1, 2].map((k) => edge.map((i) => px[i * 4 + k]).sort((a, b) => a - b)[edge.length >> 1]);
    const off = (i) => Math.abs(px[i * 4] - middle[0]) + Math.abs(px[i * 4 + 1] - middle[1]) + Math.abs(px[i * 4 + 2] - middle[2]);
    const plain = edge.filter((i) => off(i) < 60 || px[i * 4 + 3] < 40).length > edge.length * 0.6;
    const keep = new Uint8Array(n).fill(1);
    if (plain) { // flood in from the edges
      const queue = edge.filter((i) => off(i) < 66 || px[i * 4 + 3] < 40);
      queue.forEach((i) => { keep[i] = 0; });
      while (queue.length) {
        const i = queue.pop(), x = i % wide;
        for (const j of [x > 0 ? i - 1 : -1, x < wide - 1 ? i + 1 : -1, i - wide, i + wide]) {
          if (j >= 0 && j < n && keep[j] && (off(j) < 54 || px[j * 4 + 3] < 40)) { keep[j] = 0; queue.push(j); }
        }
      }
    }
    // how far each point is from the outline: that's how much it bulges
    const far = new Float32Array(n);
    for (let i = 0; i < n; i++) { const x = i % wide, y = (i / wide) | 0; far[i] = keep[i] ? Math.min(x, y, wide - 1 - x, tall - 1 - y, 1e4) + (keep[i] ? 0 : -1) : 0; if (plain && keep[i]) far[i] = 1e4; }
    if (plain) {
      for (let i = 0; i < n; i++) if (keep[i]) { const x = i % wide; far[i] = Math.min(far[i], (x ? far[i - 1] : 0) + 1, (i >= wide ? far[i - wide] : 0) + 1); }
      for (let i = n - 1; i >= 0; i--) if (keep[i]) { const x = i % wide; far[i] = Math.min(far[i], (x < wide - 1 ? far[i + 1] : 0) + 1, (i + wide < n ? far[i + wide] : 0) + 1); }
    }
    const size = Math.min(1.46 / tall, 2.05 / wide);
    const pos = [], col = [];
    for (let i = 0; i < n; i++) {
      if (!keep[i] || px[i * 4 + 3] < 40) continue;
      const x = i % wide, y = (i / wide) | 0;
      const r = px[i * 4], gr = px[i * 4 + 1], b = px[i * 4 + 2], light = (r * 0.3 + gr * 0.6 + b * 0.1) / 255;
      const round = plain ? Math.sqrt(Math.min(1, far[i] / (wide * 0.12))) * 0.2
        : 0.16 * Math.max(0, 1 - ((x / wide - 0.5) ** 2 + (y / tall - 0.5) ** 2) * 2.6);
      const rimmed = plain ? far[i] < 2 : x < 2 || y < 2 || x > wide - 3 || y > tall - 3;
      const colourAt = rimmed ? [60, 210, 255] : [r * 0.8 + 6, gr * 0.84 + 14, b * 0.86 + 30];
      const at = [(x - wide / 2) * size, -(round + (light - 0.5) * 0.08), (tall - 1 - y) * size + 0.04];
      pos.push(...at);
      col.push(...colourAt.map((v) => Math.min(255, v)));
      if (plain && far[i] > 1) { pos.push(at[0], round * 0.7, at[2]); col.push(r * 0.18, gr * 0.22 + 6, b * 0.28 + 18); } // the back
    }
    return { pos: new Float32Array(pos), col: new Uint8Array(col), count: pos.length / 3, spacing: size, tall: tall * size };
  }

  // ---------------------------------------------------------------- a little matrix maths
  const times = (a, b) => { const o = new Float32Array(16); for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) o[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k]; return o; };
  const lens = (fov, wide, near, far) => { const f = 1 / Math.tan(fov / 2); return new Float32Array([f / wide, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) / (near - far), -1, 0, 0, (2 * far * near) / (near - far), 0]); };
  const unit = (v) => { const l = Math.hypot(...v) || 1; return v.map((x) => x / l); };
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const aim = (eye, at) => {
    const z = unit([eye[0] - at[0], eye[1] - at[1], eye[2] - at[2]]), x = unit(cross([0, 0, 1], z)), y = cross(z, x);
    return new Float32Array([x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -dot(x, eye), -dot(y, eye), -dot(z, eye), 1]);
  };
  const bytes = (text) => Uint8Array.from(atob(text || ''), (c) => c.charCodeAt(0));

  // ---------------------------------------------------------------- the renderer
  function renderer(canvas) {
    const gl = canvas.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: false });
    if (!gl) return null;
    const floats = !!gl.getExtension('EXT_color_buffer_float');
    const program = (v, f) => {
      const p = gl.createProgram();
      for (const [type, source] of [[gl.VERTEX_SHADER, v], [gl.FRAGMENT_SHADER, f]]) {
        const s = gl.createShader(type);
        gl.shaderSource(s, source);
        gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
        gl.attachShader(p, s);
      }
      gl.linkProgram(p);
      if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
      const spots = {};
      return { use() { gl.useProgram(p); return this; }, at: (name) => (spots[name] ??= gl.getUniformLocation(p, name)), attribute: (name) => gl.getAttribLocation(p, name) };
    };
    const scan = program(SCAN_V, SCAN_F), model = program(MODEL_V, MODEL_F), floor = program(FLOOR_V, FLOOR_F), beam = program(BEAM_V, BEAM_F),
      dust = program(DUST_V, DUST_F), blur = program(FULL_V, BLUR_F), blend = program(FULL_V, MIX_F);
    const buffer = (data, target = gl.ARRAY_BUFFER) => { const b = gl.createBuffer(); gl.bindBuffer(target, b); gl.bufferData(target, data, gl.STATIC_DRAW); return b; };
    const shape = (prog, attributes, index) => {
      const vao = gl.createVertexArray();
      gl.bindVertexArray(vao);
      const made = [];
      for (const [name, data, size, type, scaled] of attributes) {
        const where = prog.attribute(name);
        made.push(buffer(data));
        if (where < 0) continue;
        gl.enableVertexAttribArray(where);
        gl.vertexAttribPointer(where, size, type || gl.FLOAT, !!scaled, 0, 0);
      }
      if (index) made.push(buffer(index, gl.ELEMENT_ARRAY_BUFFER));
      gl.bindVertexArray(null);
      return { vao, drop() { gl.deleteVertexArray(vao); made.forEach((b) => gl.deleteBuffer(b)); } };
    };
    const quad = shape(floor, [['aPos', new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), 2]]);
    const around = [];
    for (let i = 0; i <= 90; i++) around.push(i / 90, 0, i / 90, 1);
    const cone = shape(beam, [['aPos', new Float32Array(around), 2]]);
    const motes = (count) => shape(dust, [['aSeed', Float32Array.from({ length: count * 4 }, () => Math.random()), 4]]);
    const drifting = motes(260), weaving = motes(2200);

    // the pictures it draws into: the scene (smoothed), then two sizes of soft glow
    let size = [0, 0], targets = [];
    const picture = (w, h) => {
      const texture = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.texImage2D(gl.TEXTURE_2D, 0, floats ? gl.RGBA16F : gl.RGBA8, w, h, 0, gl.RGBA, floats ? gl.HALF_FLOAT : gl.UNSIGNED_BYTE, null);
      for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
      const frame = gl.createFramebuffer();
      gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, 0);
      return { texture, frame, w, h };
    };
    let smooth = null;
    function resize(w, h) {
      if (w === size[0] && h === size[1]) return;
      size = [w, h];
      targets.forEach((t) => { gl.deleteTexture(t.texture); gl.deleteFramebuffer(t.frame); });
      if (smooth) { gl.deleteFramebuffer(smooth.frame); gl.deleteRenderbuffer(smooth.colour); gl.deleteRenderbuffer(smooth.depth); }
      canvas.width = w;
      canvas.height = h;
      const format = floats ? gl.RGBA16F : gl.RGBA8;
      const most = Math.max(0, ...(gl.getInternalformatParameter(gl.RENDERBUFFER, format, gl.SAMPLES) || []));
      const samples = document.body.classList.contains('lite') ? 0 : Math.min(4, most);
      const store = (kind) => { const r = gl.createRenderbuffer(); gl.bindRenderbuffer(gl.RENDERBUFFER, r); gl.renderbufferStorageMultisample(gl.RENDERBUFFER, samples, kind, w, h); return r; };
      smooth = { frame: gl.createFramebuffer(), colour: store(format), depth: store(gl.DEPTH_COMPONENT24) };
      gl.bindFramebuffer(gl.FRAMEBUFFER, smooth.frame);
      gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, smooth.colour);
      gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, smooth.depth);
      targets = [picture(w, h), picture(w >> 1, h >> 1), picture(w >> 1, h >> 1), picture(w >> 3, h >> 3), picture(w >> 3, h >> 3)];
    }

    function loadScan(image) {
      const s = scanPhoto(image);
      return { scan: true, count: s.count, spacing: s.spacing, tall: s.tall, flat: 1, parts: [],
        shape: shape(scan, [['aPos', s.pos, 3], ['aColor', s.col, 3, gl.UNSIGNED_BYTE, true]]) };
    }
    function load(data) {
      if (!data.pos) return null;
      const raw = new Float32Array(bytes(data.pos).buffer), index = new Uint32Array(bytes(data.idx).buffer), part = bytes(data.pid);
      const count = raw.length / 3;
      const low = [1e9, 1e9, 1e9], high = [-1e9, -1e9, -1e9];
      for (let i = 0; i < raw.length; i++) { low[i % 3] = Math.min(low[i % 3], raw[i]); high[i % 3] = Math.max(high[i % 3], raw[i]); }
      const tall = high[2] - low[2], wide = Math.max(high[0] - low[0], high[1] - low[1]);
      const scale = Math.min(1.62 / Math.max(tall, 1), 2.15 / Math.max(wide, 1));
      // stand it on its feet: the middle is where the bottom of the model is, so arms or a cape don't throw the turn off
      const xs = [], ys = [];
      for (let i = 0; i < count; i += Math.max(1, count >> 13)) { xs.push(raw[i * 3]); ys.push(raw[i * 3 + 1]); }
      const median = (a) => a.sort((p, q) => p - q)[a.length >> 1];
      const cx = median(xs.slice()), cy = median(ys.slice()); // the bulk of it, so a stray bit doesn't shift the middle
      // turn it so its widest way (the shoulders) runs across the screen, facing you
      let sxx = 0, syy = 0, sxy = 0;
      // the feet stand side by side, so they show which way is across (the rest of the body can point anywhere)
      const feet = [];
      for (let i = 0; i < count; i++) if (raw[i * 3 + 2] < low[2] + (high[2] - low[2]) * 0.1) feet.push(i);
      const fx = feet.length > 40 ? median(feet.map((i) => raw[i * 3])) : cx, fy = feet.length > 40 ? median(feet.map((i) => raw[i * 3 + 1])) : cy;
      for (const i of feet.length > 40 ? feet : []) { const dx = raw[i * 3] - fx, dy = raw[i * 3 + 1] - fy; sxx += dx * dx; syy += dy * dy; sxy += dx * dy; }
      if (feet.length <= 40) for (let k = 0; k < xs.length; k++) { const dx = xs[k] - cx, dy = ys[k] - cy; sxx += dx * dx; syy += dy * dy; sxy += dx * dy; }
      const ca = 1, sa = 0; // models are made facing forward: keep them that way
      const pos = new Float32Array(raw.length);
      for (let i = 0; i < count; i++) {
        const dx = raw[i * 3] - cx, dy = raw[i * 3 + 1] - cy;
        pos[i * 3] = (dx * ca - dy * sa) * scale;
        pos[i * 3 + 1] = (dx * sa + dy * ca) * scale;
        pos[i * 3 + 2] = (raw[i * 3 + 2] - low[2]) * scale;
      }
      // smooth shading: each corner leans the way the faces around it do, across part joins too
      const same = new Map(), shared = new Int32Array(count);
      for (let i = 0; i < count; i++) {
        const key = `${raw[i * 3]},${raw[i * 3 + 1]},${raw[i * 3 + 2]}`;
        if (!same.has(key)) same.set(key, i);
        shared[i] = same.get(key);
      }
      const lean = new Float32Array(raw.length);
      for (let t = 0; t < index.length; t += 3) {
        const a = index[t] * 3, b = index[t + 1] * 3, c = index[t + 2] * 3;
        const ux = pos[b] - pos[a], uy = pos[b + 1] - pos[a + 1], uz = pos[b + 2] - pos[a + 2];
        const vx = pos[c] - pos[a], vy = pos[c + 1] - pos[a + 1], vz = pos[c + 2] - pos[a + 2];
        const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
        for (let k = 0; k < 3; k++) { const s = shared[index[t + k]] * 3; lean[s] += nx; lean[s + 1] += ny; lean[s + 2] += nz; }
      }
      const normal = new Float32Array(raw.length);
      for (let i = 0; i < count; i++) {
        const s = shared[i] * 3, l = Math.hypot(lean[s], lean[s + 1], lean[s + 2]) || 1;
        normal[i * 3] = lean[s] / l; normal[i * 3 + 1] = lean[s + 1] / l; normal[i * 3 + 2] = lean[s + 2] / l;
      }
      // where each part's middle is, so they can fly apart
      const parts = (data.names || []).slice(0, 48).map((name) => ({ name, mid: [0, 0, 0], n: 0 }));
      for (let i = 0; i < count; i++) { const p = parts[part[i]]; if (!p) continue; for (let k = 0; k < 3; k++) p.mid[k] += pos[i * 3 + k]; p.n++; }
      parts.forEach((p) => { p.mid = p.mid.map((v) => v / (p.n || 1)); });
      const tints = new Float32Array(48 * 4), mids = new Float32Array(48 * 3);
      for (let i = 0; i < 48; i++) {
        const c = [0, 0, 0, -1]; // one colour, like the video
        tints.set([c[0] / 255, c[1] / 255, c[2] / 255, c[3]], i * 4);
        if (parts[i]) mids.set(parts[i].mid, i * 3);
      }
      const uv = data.uv ? new Float32Array(bytes(data.uv).buffer) : new Float32Array(count * 2);
      const tid = data.tid ? bytes(data.tid) : new Uint8Array(count).fill(255);
      const skins = [null, null, null, null];
      (data.images || []).slice(0, 4).forEach((src, k) => {
        const image = new Image();
        image.onload = () => { // shrunk to a size the screen handles easily
          const most = 2048, scale = Math.min(1, most / Math.max(image.width, image.height));
          const sheet = document.createElement('canvas');
          sheet.width = Math.max(1, Math.round(image.width * scale));
          sheet.height = Math.max(1, Math.round(image.height * scale));
          sheet.getContext('2d').drawImage(image, 0, 0, sheet.width, sheet.height);
          const texture = gl.createTexture();
          gl.bindTexture(gl.TEXTURE_2D, texture);
          gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, sheet);
          gl.generateMipmap(gl.TEXTURE_2D);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
          skins[k] = texture;
        };
        image.src = src;
      });
      return {
        skins,
        shape: shape(model, [['aPos', pos, 3], ['aNormal', normal, 3], ['aPart', part, 1, gl.UNSIGNED_BYTE], ['aUV', uv, 2],
          ['aTex', tid, 1, gl.UNSIGNED_BYTE]], index),
        pos, part, parts, count, tints, mids, length: index.length, flat: tall / Math.max(wide, 1), tall: tall * scale, grid: Math.max(tall, wide) * scale / 34,
      };
    }

    function draw(s) {
      const [w, h] = size;
      gl.bindFramebuffer(gl.FRAMEBUFFER, smooth.frame);
      gl.viewport(0, 0, w, h);
      gl.clearColor(0, 0, 0, 0);
      gl.depthMask(true);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE); // it's all light, so it adds up
      gl.disable(gl.DEPTH_TEST);
      gl.depthMask(false);
      for (const stand of s.stands) { // the far ones first, the middle one last
        const place = [stand.x, stand.y, stand.scale];
        gl.disable(gl.DEPTH_TEST);
        gl.depthMask(false);
        floor.use();
        gl.uniformMatrix4fv(floor.at('uViewProj'), false, s.viewProj);
        gl.uniform1f(floor.at('uTime'), s.time + stand.number * 3.7);
        gl.uniform1f(floor.at('uDim'), stand.dim);
        gl.uniform3fv(floor.at('uPlace'), place);
        gl.bindVertexArray(quad.vao);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        const mesh = stand.mesh;
        if (!mesh) { // still being designed: a ball of light being woven
          dust.use();
          gl.uniformMatrix4fv(dust.at('uViewProj'), false, s.viewProj);
          gl.uniform1f(dust.at('uTime'), s.time);
          gl.uniform1f(dust.at('uSize'), h * 0.022 * stand.scale);
          gl.uniform1f(dust.at('uBall'), 1);
          gl.uniform3fv(dust.at('uPlace'), place);
          gl.bindVertexArray(weaving.vao);
          gl.drawArrays(gl.POINTS, 0, 2200);
          continue;
        }
        if (mesh.scan) {
          scan.use();
          gl.uniformMatrix4fv(scan.at('uViewProj'), false, s.viewProj);
          gl.uniformMatrix4fv(scan.at('uModel'), false, stand.model);
          gl.uniform1f(scan.at('uTime'), s.time);
          gl.uniform1f(scan.at('uBuilt'), stand.built);
          gl.uniform1f(scan.at('uSweep'), stand.sweep);
          gl.uniform1f(scan.at('uDim'), stand.dim * s.flicker);
          gl.uniform1f(scan.at('uSize'), mesh.spacing * stand.scale * h * 1.958 * 1.55);
          gl.bindVertexArray(mesh.shape.vao);
          gl.enable(gl.DEPTH_TEST);
          gl.depthMask(true);
          gl.clear(gl.DEPTH_BUFFER_BIT);
          gl.depthFunc(gl.LEQUAL);
          gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_COLOR); // keeps the photo's own colours instead of washing out
          gl.drawArrays(gl.POINTS, 0, mesh.count);
          gl.blendFunc(gl.ONE, gl.ONE);
          continue;
        }
        model.use();
        gl.uniformMatrix4fv(model.at('uViewProj'), false, s.viewProj);
        gl.uniformMatrix4fv(model.at('uModel'), false, stand.model);
        gl.uniform3fv(model.at('uOff'), stand.offsets);
        gl.uniform3fv(model.at('uEye'), s.eye);
        gl.uniform1f(model.at('uTime'), s.time);
        gl.uniform1f(model.at('uBuilt'), stand.built);
        gl.uniform1f(model.at('uSweep'), stand.sweep);
        gl.uniform1f(model.at('uFlicker'), s.flicker);
        gl.uniform1f(model.at('uDim'), stand.dim);
        gl.uniform1f(model.at('uGrid'), mesh.grid);
        gl.uniform1f(model.at('uTall'), mesh.tall);
        gl.uniform1i(model.at('uPick'), stand.pick);
        gl.uniform4fv(model.at('uColor'), mesh.tints);
        mesh.skins.forEach((texture, k) => { gl.activeTexture(gl.TEXTURE4 + k); gl.bindTexture(gl.TEXTURE_2D, texture); gl.uniform1i(model.at(`uSkin${k}`), 4 + k); });
        gl.uniform4f(model.at('uHave'), ...mesh.skins.map((t) => (t ? 1 : 0)));
        gl.activeTexture(gl.TEXTURE0);
        gl.uniform3fv(model.at('uMid'), mesh.mids);
        gl.bindVertexArray(mesh.shape.vao);
        gl.enable(gl.CULL_FACE);
        gl.cullFace(gl.FRONT); // the far side, faintly: you can see into it
        gl.uniform1f(model.at('uBack'), 1);
        gl.drawElements(gl.TRIANGLES, mesh.length, gl.UNSIGNED_INT, 0);
        gl.cullFace(gl.BACK);
        gl.enable(gl.DEPTH_TEST); // first note which surface is nearest, then light only that one
        gl.depthMask(true);
        gl.clear(gl.DEPTH_BUFFER_BIT);
        gl.depthFunc(gl.LESS);
        gl.colorMask(false, false, false, false);
        gl.drawElements(gl.TRIANGLES, mesh.length, gl.UNSIGNED_INT, 0);
        gl.colorMask(true, true, true, true);
        gl.depthMask(false);
        gl.depthFunc(gl.LEQUAL);
        gl.uniform1f(model.at('uBack'), 0);
        gl.drawElements(gl.TRIANGLES, mesh.length, gl.UNSIGNED_INT, 0);
        gl.disable(gl.CULL_FACE);
      }
      gl.disable(gl.DEPTH_TEST);
      gl.depthMask(false);
      // the glow
      const [scene, near, nearB, far, farB] = targets;
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, smooth.frame);
      gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, scene.frame);
      gl.blitFramebuffer(0, 0, w, h, 0, 0, w, h, gl.COLOR_BUFFER_BIT, gl.NEAREST);
      gl.disable(gl.BLEND);
      gl.bindVertexArray(null);
      blur.use();
      gl.uniform1i(blur.at('uImage'), 0);
      gl.activeTexture(gl.TEXTURE0);
      const pass = (from, to, dx, dy) => {
        gl.bindFramebuffer(gl.FRAMEBUFFER, to.frame);
        gl.viewport(0, 0, to.w, to.h);
        gl.bindTexture(gl.TEXTURE_2D, from.texture);
        gl.uniform2f(blur.at('uStep'), dx / to.w, dy / to.h);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
      };
      pass(scene, nearB, 1, 0); pass(nearB, near, 0, 1);
      pass(near, farB, 1.4, 0); pass(farB, far, 0, 1.4); pass(far, farB, 2.2, 0); pass(farB, far, 0, 2.2);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, w, h);
      blend.use();
      [[scene, 'uScene'], [near, 'uNear'], [far, 'uFar']].forEach(([t, name], i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, t.texture); gl.uniform1i(blend.at(name), i); });
      gl.uniform1f(blend.at('uFringe'), 1.4 / w);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.activeTexture(gl.TEXTURE0);
    }
    return { resize, load, loadScan, draw, drop(m) { m?.shape.drop(); m?.skins?.forEach((t) => t && gl.deleteTexture(t)); }, close() { gl.getExtension('WEBGL_lose_context')?.loseContext(); } };
  }

  // ---------------------------------------------------------------- the pop-up
  Panels.custom('holo', (d) => {
    if (d.id === window.holoClosed && !d.asked && !d.confirm) return; // you closed it: late arrivals stay away
    const open = Panels.win('holo');
    if (open?.update) { open.update(d); return; }
    const { win, body } = Panels.frame('holo', 'Hologram', 1400);
    document.body.classList.add('holo-open');
    const stage = el('div', 'holo-stage');
    const canvas = el('canvas', 'hologram'), over = el('canvas', 'holo-over');
    const facts = el('aside', 'holo-info'), shots = el('aside', 'holo-pics'), caption = el('div', 'holo-name'), printer = el('div', 'holo-print');
    printer.hidden = true;
    const heading = el('div', 'holo-title'), bench = el('div', 'holo-machines'), intro = el('div', 'holo-intro');
    intro.hidden = true;
    stage.append(canvas, over, facts, shots, caption, heading, bench, printer, intro);
    const confirm = el('div', 'print-confirm');
    confirm.append(el('b', '', 'SEND TO PRINTER?'), button('Print', () => send('yes, print it')), button('Cancel', () => send('cancel')));
    body.append(stage, confirm);
    win.querySelector('.pop-bar button:last-child')?.addEventListener('click', () => { window.holoClosed = data?.id; });

    let engine = null;
    try { engine = renderer(canvas); } catch (err) { console.error(err); }
    if (!engine) { stage.replaceChildren(el('p', 'meta', 'This computer’s browser can’t draw 3D holograms.')); return; }

    let data = null, picked = -1, slide = 0, now = null, shown = '', shownGroup = null;
    const built = new Map(); // label -> { rev, mesh, born }
    const items = () => data?.items || [];
    const entry = (i) => built.get(items()[i]?.label);
    const here = () => entry(data?.at)?.mesh;
    let held_turn = 0; // a photo sways instead of spinning; this takes the spin back out
    function reset() { view.want = view.apart = 0; view.zoom = 1; view.spin = false; view.turn = 0; held_turn = 0; picked = -1; } // facing you, still, like the video
    function aimAt(mesh) { view.tilt = mesh?.scan ? 0.1 : mesh && mesh.flat < 0.3 ? 0.62 : mesh && mesh.flat < 0.55 ? 0.38 : 0.13; } // low, like the video
    function go(i) {
      const count = items().length;
      if (count < 2 || i < 0) return;
      if (i === data.at + 1 || i === data.at - 1) { // next and previous stay in the tab
        const group = items()[data.at]?.group, row = items().map((x, n) => (x.group === group ? n : -1)).filter((n) => n >= 0);
        i = row[(row.indexOf(data.at) + (i > data.at ? 1 : -1) + row.length) % row.length];
      }
      data.at = ((i % count) + count) % count;
      reset();
      aimAt(here());
      Sfx.play('click');
      Panels.action({ action: 'model', op: 'item', index: data.at });
    }
    // the facts and pictures, drawn once for each subject
    function cards(info) {
      if (info !== 'shown-in-video') return; // the video has no cards
      const key = info ? `${data.id}:${info.title}` : '';
      if (key === shown) return;
      shown = key;
      stage.classList.toggle('with-info', !!info);
      facts.replaceChildren();
      shots.replaceChildren();
      if (!info) return;
      facts.append(el('h4', '', info.title), el('em', '', info.about));
      info.facts.forEach((f, i) => { const p = el('p', '', f); p.style.animationDelay = `${0.15 + i * 0.22}s`; facts.append(p); });
      if (info.related.length) {
        facts.append(el('h5', '', 'Related'));
        const row = el('div', 'holo-links');
        info.related.forEach((r) => row.append(button(r, () => send(`pull up everything about ${r}`))));
        facts.append(row);
      }
      info.pictures.forEach((url, i) => {
        const img = el('img');
        img.src = url;
        img.alt = '';
        img.referrerPolicy = 'no-referrer';
        img.style.animationDelay = `${0.2 + i * 0.18}s`;
        img.addEventListener('error', () => img.remove());
        img.addEventListener('click', () => img.classList.toggle('large'));
        shots.append(img);
      });
    }
    win.update = (next) => {
      const fresh = !data || data.id !== next.id, moved = data && data.at !== next.at;
      if (fresh) { built.forEach((b) => engine.drop(b.mesh)); built.clear(); shown = '-'; }
      data = next;
      for (const item of next.items) {
        const have = built.get(item.label);
        if (item.loading || have?.rev === item.rev || (!item.shape && !item.photo)) continue;
        if (item.photo) { // read the photo, then stand it up as points
          if (have) continue;
          const slot = { rev: item.rev, mesh: null, born: 0 }, mine = next.id, image = new Image();
          built.set(item.label, slot);
          image.crossOrigin = 'anonymous';
          image.referrerPolicy = 'no-referrer';
          image.onload = () => {
            if (!live || data.id !== mine) return;
            try { slot.mesh = engine.loadScan(image); slot.born = performance.now(); } catch (err) { console.error(err); }
            if (items()[data.at]?.label === item.label) aimAt(slot.mesh);
          };
          image.src = item.photo;
          continue;
        }
        if (have?.asked === item.shape) continue; // already on its way
        const slot = { rev: -1, mesh: have?.mesh, born: have?.born ?? 0, asked: item.shape }, mine = next.id;
        built.set(item.label, slot);
        fetch(item.shape).then((r) => (r.ok ? r.json() : null)).then((shape) => {
          if (!shape || !live || data.id !== mine) return;
          engine.drop(slot.mesh);
          slot.mesh = engine.load(shape);
          slot.rev = item.rev;
          slot.born = have ? 0 : performance.now();
          if (items()[data.at]?.label === item.label) aimAt(slot.mesh);
        }).catch(() => { slot.asked = ''; });
      }
      if (fresh) { reset(); shownGroup = null; aimAt(here()); } else if (moved) { reset(); aimAt(here()); }
      cards(next.info);
      confirm.hidden = !next.confirm;
      if (fresh && next.intro) { // the ring lights up first, like in the video
        intro.innerHTML = '<svg viewBox="0 0 300 300"><circle class="a" cx="150" cy="150" r="138"/><circle class="b" cx="150" cy="150" r="118"/><circle class="c" cx="150" cy="150" r="96"/></svg><b>J.A.R.V.I.S.</b><span>● ACTIVE</span>';
        intro.hidden = false;
        built.forEach((b) => { b.born = performance.now() + 1100; });
        setTimeout(() => { intro.hidden = true; }, 1700);
      }
      // the machines, to tap, say, or drag the model onto
      const machines = next.machines || [];
      stage.classList.toggle('choosing', machines.length > 0);
      const groups = [...new Set(next.items.map((i) => i.group).filter(Boolean))];
      heading.classList.toggle('tabs', !machines.length && groups.length > 1);
      if (machines.length || groups.length < 2) heading.textContent = machines.length ? 'Machines available' : next.chip || next.title;
      else heading.replaceChildren(...groups.map((g) => { const b = button(g, () => go(next.items.findIndex((i) => i.group === g))); if (g === next.items[next.at]?.group) b.className = 'on'; return b; }));
      bench.replaceChildren(...machines.map((name, i) => {
        const b = button('', () => send(`use ${name}`), 'holo-machine');
        b.dataset.name = name;
        b.style.animationDelay = `${i * 0.12}s`;
        b.innerHTML = name.startsWith('Save') ? '<svg viewBox="0 0 48 48"><path d="M12 8h20l8 8v24H12z M18 8v10h12V8 M18 40V28h16v12"/></svg>'
          : '<svg viewBox="0 0 48 48"><path d="M9 8h30v32H9z M9 15h30 M24 15v8 M19 23h10l-5 5z M15 34h18"/></svg>';
        b.append(el('span', '', name));
        return b;
      }));
      if (next.sent) window.printShow(next.sent);
      win.querySelector('.pop-bar span').textContent = `Hologram · ${next.title}`;
    };
    win.update(d);

    // "starting", with the printer drawn in a ring, like in the video
    window.printShow = (machine) => {
      printer.innerHTML = '<svg viewBox="0 0 200 200"><circle class="spin" cx="100" cy="100" r="92"/><circle cx="100" cy="100" r="80"/>'
        + '<path d="M60 58h80v84H60z M60 74h80 M70 142v8 M130 142v8 M100 74v18 M92 92h16l-8 9z M74 128h52"/><rect class="job" x="82" y="126" width="36" height="2"/></svg><b>SENDING</b><span></span>';
      printer.querySelector('span').textContent = items()[data.at]?.label || '';
      const saving = String(machine).startsWith('Save');
      printer.hidden = false;
      Sfx.play('scan');
      setTimeout(() => {
        const b = printer.querySelector('b');
        if (!b) return;
        b.textContent = saving ? 'SAVED' : 'STARTING';
        printer.querySelector('span').textContent = saving ? 'In Documents, JARVIS 3D' : `${machine || 'Printer app'} · press print there`;
        Sfx.play('wake');
      }, 1500);
      setTimeout(() => { printer.hidden = true; }, 5200);
    };

    // turning, swiping, zooming and picking
    let held = null, moved = 0, swept = 0, outer = false;
    const turnBy = (dx, dy) => { view.turn += dx * 0.01; view.tilt = Math.max(-0.05, Math.min(1.3, view.tilt + dy * 0.006)); };
    const sideways = (x, r) => items().length > 1 && Math.abs((x - r.left) / r.width - 0.5) > 0.19;
    stage.addEventListener('pointerdown', (e) => {
      if (e.target !== over && e.target !== canvas && e.target !== stage) return; // the cards keep their own clicks
      held = e; moved = swept = 0; outer = sideways(e.clientX, stage.getBoundingClientRect()); stage.setPointerCapture(e.pointerId); e.stopPropagation();
    });
    stage.addEventListener('pointermove', (e) => {
      if (!held) return;
      const dx = e.clientX - held.clientX, dy = e.clientY - held.clientY;
      moved += Math.abs(dx) + Math.abs(dy);
      if (data.machines?.length) { // dragging the model onto a machine
        bench.querySelectorAll('.holo-machine').forEach((m) => m.classList.toggle('over', m === under(e.clientX, e.clientY)));
        if (!outer) turnBy(dx, 0);
      } else if (outer) swept += dx; else turnBy(dx, dy);
      held = e;
    });
    const under = (x, y) => document.elementFromPoint(x, y)?.closest?.('.holo-machine') || null;
    // where a point of the model in the middle lands on the screen
    const onScreen = (p, part) => {
      const o = now.offsets, m = now.mvp, x = p[0] + o[part * 3], y = p[1] + o[part * 3 + 1], z = p[2] + o[part * 3 + 2];
      const deep = m[3] * x + m[7] * y + m[11] * z + m[15];
      return [((m[0] * x + m[4] * y + m[8] * z + m[12]) / deep + 1) * over.clientWidth / 2, (1 - (m[1] * x + m[5] * y + m[9] * z + m[13]) / deep) * over.clientHeight / 2, deep];
    };
    stage.addEventListener('pointerup', (e) => {
      if (!held) return;
      held = null;
      const dropped = data.machines?.length ? under(e.clientX, e.clientY) : null;
      if (dropped) { send(`use ${dropped.dataset.name}`); return; }
      if (outer && Math.abs(swept) > 60) { go(data.at + (swept < 0 ? 1 : -1)); return; }
      if (moved > 6 || !now) return;
      const r = over.getBoundingClientRect(), x = (e.clientX - r.left) * over.clientWidth / r.width, y = (e.clientY - r.top) * over.clientHeight / r.height;
      if (outer) { go(data.at + (x > over.clientWidth / 2 ? 1 : -1)); return; } // a tap on a ring at the side brings it over
      const mesh = here();
      if (!mesh || mesh.scan) return;
      let best = -1, deep = 1e9;
      for (let i = 0; i < mesh.count; i += 2) {
        const p = onScreen(mesh.pos.subarray(i * 3, i * 3 + 3), mesh.part[i]);
        if (p[2] < deep && Math.hypot(p[0] - x, p[1] - y) < 9) { deep = p[2]; best = mesh.part[i]; }
      }
      picked = best === picked ? -1 : best;
      if (picked >= 0) { Sfx.play('click'); Panels.action({ action: 'model', op: 'select', index: picked }); }
    });
    stage.addEventListener('wheel', (e) => { if (e.target.closest('aside')) return; e.preventDefault(); view.zoom = Math.max(0.5, Math.min(2.6, view.zoom * Math.exp(-e.deltaY * 0.0012))); }, { passive: false });
    const arrows = (e) => {
      if (/input|textarea|select/i.test(e.target.tagName) || !['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
      go(data.at + (e.key === 'ArrowRight' ? 1 : -1));
    };
    addEventListener('keydown', arrows);
    let pinching = false, hand = 0, side = false, grip = [0, 0];
    win.spinWith = (x, y, dx, dy) => { // a pinch at the side swipes along the row, in the middle it turns the model
      const r = stage.getBoundingClientRect();
      if (!pinching && (x < r.left || x > r.right || y < r.top || y > r.bottom)) return false;
      if (!pinching) { pinching = true; hand = 0; side = sideways(x, r); }
      grip = [x, y];
      bench.querySelectorAll('.holo-machine').forEach((m) => m.classList.toggle('over', m === under(x, y)));
      if (side) { hand += dx; if (Math.abs(hand) > 110) { go(data.at + (hand < 0 ? 1 : -1)); hand = 0; } } else turnBy(dx, dy);
      return true;
    };
    win.pinchEnd = () => {
      const dropped = pinching && data.machines?.length ? under(...grip) : null;
      pinching = false;
      if (dropped) send(`use ${dropped.dataset.name}`);
    };
    window.holoStep = (by) => go(data.at + by);

    const flat = new Float32Array(48 * 3);
    let live = true, last = performance.now(), zoom = 1, tallNow = 1.2, wideNow = 4.0;
    function frame(t) {
      if (!live) return;
      requestAnimationFrame(frame);
      const lite = document.body.classList.contains('lite');
      if (t - last < (lite ? 40 : 15)) return;
      const step = Math.max(0, Math.min(0.1, (t - last) / 1000));
      last = t;
      const dpr = lite ? 1 : Math.min(1.75, devicePixelRatio || 1), cw = Math.max(64, stage.clientWidth), ch = Math.max(64, stage.clientHeight);
      engine.resize(Math.round(cw * dpr), Math.round(ch * dpr));
      if (view.spin && !held && !pinching) { view.turn += step * 0.42; if (here()?.scan) held_turn += step * 0.42; }
      else if (!held && !pinching) view.turn += (Math.round(view.turn / 6.2831853) * 6.2831853 - view.turn) * Math.min(1, step * 0.8);
      view.apart += (view.want - view.apart) * Math.min(1, step * 4.5);
      zoom += (view.zoom - zoom) * Math.min(1, step * 8);
      const group = items()[data.at]?.group || '';
      const row = items().map((x, n) => (x.group || '') === group ? n : -1).filter((n) => n >= 0), place = new Map(row.map((n, k) => [n, k]));
      if (group !== shownGroup) { shownGroup = group; slide = place.get(data.at) || 0; }
      slide += ((place.get(data.at) || 0) - slide) * Math.min(1, step * 6);
      const time = t / 1000, middle = here(), tall = middle?.tall || 1.2;
      tallNow += (tall - tallNow) * Math.min(1, step * 5);
      const crowded = items().length > 1;
      const need = (tallNow + 0.95) / 0.5; // far enough that nothing is cut off at the top or bottom
      wideNow += (Math.max(crowded ? 4.5 : 4.0, need) - wideNow) * Math.min(1, step * 4);
      const at = [0, 0, Math.max(0.4, tallNow * 0.46) + view.apart * 0.12];
      const far = wideNow / zoom * (1 + view.apart * 0.3) * Math.max(1, 1.5 / (cw / ch));
      const eye = [0, -far * Math.cos(view.tilt), at[2] + far * Math.sin(view.tilt)];
      const viewProj = times(lens(0.5, cw / ch, 0.1, 40), aim(eye, at));
      const gap = Math.min(1.85, 0.74 * (cw / ch));
      const stands = [];
      let offsets = flat, mvp = viewProj;
      items().forEach((item, i) => {
        if (!place.has(i)) return; // another tab
        const away = place.get(i) - slide, near = Math.min(1, Math.abs(away)), past = Math.max(0, Math.abs(away) - 1);
        if (Math.abs(away) > 1.7) return;
        const scale = 1 - 0.36 * near - 0.1 * past, x = Math.sign(away) * (gap * 1.08 * near + 0.6 * past), y = 0.55 * near; // a row, nearly in line
        const b = built.get(item.label), mesh = b?.mesh, age = b ? (t - b.born) / 1000 : 0;
        const turn = mesh?.scan ? Math.sin(time * 0.55 + i) * 0.5 + (i === data.at ? view.turn - 0.55 - held_turn : 0)
          : i === data.at ? view.turn : 0;
        const c = Math.cos(turn) * scale, s = Math.sin(turn) * scale;
        const lift = (0.06 + Math.sin(time * 1.4 + i) * 0.012 + (i === data.at ? view.apart * 0.14 : 0)) * scale;
        const model = new Float32Array([c, s, 0, 0, -s, c, 0, 0, 0, 0, scale, 0, x, y, lift, 1]);
        const off = new Float32Array(48 * 3);
        if (i === data.at && mesh) {
          mesh.parts.forEach((p, n) => {
            const out = view.apart * 0.62;
            off[n * 3] = p.mid[0] * out;
            off[n * 3 + 1] = p.mid[1] * out;
            off[n * 3 + 2] = (p.mid[2] - mesh.tall / 2) * out * 0.6 + (n === picked ? 0.09 : 0);
          });
          offsets = off;
          mvp = times(viewProj, model);
        }
        stands.push({
          number: i, x, y, scale, dim: 1 - 0.58 * near - 0.22 * past, mesh, model, offsets: off, pick: i === data.at ? picked : -1,
          built: age < 1.8 ? (mesh?.tall || 1) * Math.max(0, age / 1.5) ** 1.1 : 99, sweep: (((time + i * 0.4) * 0.34) % 1.5) * (mesh?.tall || 1),
        });
      });
      stands.sort((a, b) => b.y - a.y);
      now = { viewProj, offsets, mvp, eye, time, stands, flicker: Math.random() < 0.012 ? 0.72 : 1 + Math.sin(time * 37) * 0.012 };
      engine.draw(now);
      labels(cw, ch, dpr, time);
    }
    // the words and fine lines on top
    let named = '';
    function labels(cw, ch, dpr, time) {
      if (over.width !== Math.round(cw * dpr) || over.height !== Math.round(ch * dpr)) { over.width = Math.round(cw * dpr); over.height = Math.round(ch * dpr); }
      const g = over.getContext('2d');
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      g.clearRect(0, 0, cw, ch);
      const item = items()[data.at], mesh = here();
      const tag = `${data.id}|${data.at}|${items().length}|${item?.loading}`;
      if (tag !== named) { // the name under the ring, and a dot for each one in the row
        named = tag;
        const dots = el('div', 'holo-dots');
        items().forEach((x, i) => dots.append(el('i', i === data.at ? 'on' : x.loading ? 'wait' : '')));
        caption.replaceChildren(el('b', '', item?.label || ''), el('small', '', item?.loading ? (item.label.endsWith('scan') || !item.size ? 'SCANNING' : 'DESIGNING')
          : item?.photo ? 'SCANNED FROM A REAL PHOTO' : item?.size ? `${item.size.join(' × ')} MM  ·  PRINT READY` : ''), dots);
      }
      g.textAlign = 'center';
      for (const stand of now.stands) { // a name under each ring, letters spaced out like the video
        g.font = `600 ${Math.round(9 + 6 * stand.scale)}px Orbitron, Rajdhani, sans-serif`;
        const m = now.viewProj, x = stand.x, y = stand.y - 1.5 * stand.scale, deep = m[3] * x + m[7] * y + m[15];
        const px = ((m[0] * x + m[4] * y + m[12]) / deep + 1) * cw / 2, py = (1 - (m[1] * x + m[5] * y + m[13]) / deep) * ch / 2;
        g.fillStyle = `rgba(150,230,255,${0.3 + stand.dim * 0.65})`;
        g.shadowColor = '#22b8ff';
        g.shadowBlur = 8;
        g.fillText(String(items()[stand.number]?.label || '').toUpperCase().split('').join('\u2009'), px, Math.min(ch - 18, py + 8 + 14 * stand.scale));
        g.shadowBlur = 0;
      }
    }
    requestAnimationFrame(frame);
    win.cleanup = () => { live = false; document.body.classList.remove('holo-open'); removeEventListener('keydown', arrows); engine.close(); };
  });
})();
