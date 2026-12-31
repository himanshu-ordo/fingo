export const FISH = 7
export const RIPPLES = 5

export const VERTEX = `
attribute vec2 a;
void main() { gl_Position = vec4(a, 0.0, 1.0); }
`

// Works in CSS pixels, y pointing down. Everything above the waterline stays
// transparent except the letters, so the page there is calm.
export const FRAGMENT = `
precision highp float;

uniform vec2 uSize;       // viewport
uniform float uScale;     // canvas pixels per CSS pixel
uniform float uTime;
uniform float uNight;     // 0 day, 1 night
uniform float uBurst;     // plankton swirl while day turns to night
uniform float uLine;      // y of the waterline, negative once scrolled past
uniform float uDepth;     // water depth, from the line to the end of the page
uniform float uFloor;     // y of the seabed
uniform vec4 uRipples[${RIPPLES}]; // x, y, age, strength
uniform vec4 uFish[${FISH}];       // x, y, direction, size
uniform sampler2D uText;  // red: letter fill, green: outline
uniform vec4 uTextBox;    // x, y, width, height

float hash(vec2 p) {
  p = fract(p * vec2(123.34, 456.21));
  p += dot(p, p + 45.32);
  return fract(p.x * p.y);
}

float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x),
             mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}

float fbm(vec2 p) {
  return 0.55 * noise(p) + 0.3 * noise(p * 2.1 + 7.3) + 0.15 * noise(p * 4.3 + 2.9);
}

vec3 tone(vec3 day, vec3 night) { return mix(day, night, uNight); }

// Flat patches of colour with inked edges, like cut paper on moving water.
vec3 patches(vec2 q, float soft) {
  float t = uTime * 0.13;
  vec2 warp = vec2(noise(q * 0.9 + t), noise(q * 0.9 + 31.0 - t));
  float n = fbm(q + warp * 1.7);
  float region = noise(q * 0.23 + 11.0 + t * 0.3);

  vec3 blue = tone(vec3(0.10, 0.55, 0.75), vec3(0.12, 0.18, 0.50));
  vec3 aqua = tone(vec3(0.25, 0.75, 0.80), vec3(0.18, 0.42, 0.78));
  vec3 teal = tone(vec3(0.13, 0.55, 0.52), vec3(0.22, 0.17, 0.55));
  vec3 rare = mix(tone(vec3(0.70, 0.86, 0.32), vec3(0.25, 0.80, 0.90)),
                  tone(vec3(0.96, 0.60, 0.50), vec3(0.58, 0.42, 0.92)),
                  smoothstep(0.48, 0.54, region));
  vec3 foam = tone(vec3(0.96, 0.95, 0.86), vec3(0.72, 0.80, 1.0));

  vec3 c = mix(teal, blue, smoothstep(0.36 - soft, 0.36 + soft, n));
  c = mix(c, aqua, smoothstep(0.52 - soft, 0.52 + soft, n));
  c = mix(c, rare, smoothstep(0.62 - soft, 0.62 + soft, n));
  c = mix(c, foam, smoothstep(0.71 - soft, 0.71 + soft, n));
  float ink = smoothstep(0.012, 0.0, abs(n - 0.52)) + smoothstep(0.012, 0.0, abs(n - 0.62));
  return mix(c, tone(vec3(0.03, 0.33, 0.45), vec3(0.05, 0.06, 0.28)), clamp(ink, 0.0, 1.0) * 0.5);
}

float caustics(vec2 q) {
  float t = uTime * 0.35;
  float a = noise(q + vec2(t, 0.4 * t)), b = noise(q * 1.25 + vec2(9.0 - t, 0.6 * t));
  return pow(1.0 - abs(a - b), 12.0);
}

float surface(float x) {
  float t = uTime;
  return uLine + 9.0 * sin(x * 0.006 + t * 0.8) + 5.0 * sin(x * 0.017 - t * 0.95)
    + 9.0 * (noise(vec2(x * 0.03, t * 0.5)) - 0.5);
}

vec3 kelp(vec3 c, vec2 p) {
  for (int i = 0; i < 12; i++) {
    float n = float(i), r = hash(vec2(n, 3.7));
    float side = mod(n, 2.0);
    float reach = min(uSize.x * 0.24, 330.0) * pow(r, 0.8);
    float x = mix(reach, uSize.x - reach, side);
    float h = 120.0 + 190.0 * hash(vec2(n, 8.1)) * (1.0 - r * 0.5);
    float up = (uFloor + 46.0 - p.y) / h;
    if (up < 0.0 || up > 1.0) continue;
    float bend = up * up * 34.0 * sin(uTime * 0.85 + n * 1.3 - up * 2.2);
    float leaf = (1.0 - up * up) * (6.0 + 5.0 * abs(sin(up * 15.0 + n)));
    float d = abs(p.x - x - bend) - leaf;
    vec3 green = mix(tone(vec3(0.06, 0.42, 0.42), vec3(0.09, 0.12, 0.36)),
                     tone(vec3(0.52, 0.74, 0.30), vec3(0.16, 0.50, 0.66)), up * hash(vec2(n, 5.5)));
    c = mix(c, green * (d > -2.0 ? 0.72 : 1.0), smoothstep(0.8, -0.8, d));
  }
  return c;
}

vec3 seabed(vec3 c, vec2 p) {
  float x = p.x;
  float far = uFloor - 30.0 - 70.0 * noise(vec2(x * 0.0028, 4.0));
  vec3 hill = tone(vec3(0.16, 0.52, 0.66), vec3(0.09, 0.12, 0.38));
  c = mix(c, hill, smoothstep(-1.0, 1.0, p.y - far) * 0.75);
  c = kelp(c, p);

  float near = uFloor + 30.0 - 34.0 * noise(vec2(x * 0.0042, 9.0));
  float down = p.y - near;
  if (down > -1.0) {
    vec2 q = vec2((x - uSize.x * 0.5) / (90.0 + down), 60.0 / (22.0 + down));
    float light = caustics(q * vec2(3.2, 5.0));
    vec3 sand = mix(tone(vec3(0.62, 0.76, 0.74), vec3(0.17, 0.20, 0.48)),
                    tone(vec3(0.45, 0.66, 0.72), vec3(0.10, 0.12, 0.36)),
                    step(0.5, noise(vec2(x * 0.012, down * 0.05))));
    sand = mix(sand, tone(vec3(1.0, 0.96, 0.84), vec3(0.45, 0.62, 0.95)), smoothstep(0.55, 0.8, light));
    c = mix(c, sand, smoothstep(-1.0, 1.0, down));
  }

  // Low mounds of coral, half buried.
  for (int i = 0; i < 6; i++) {
    float n = float(i);
    float cx = uSize.x * (0.5 + (mod(n, 2.0) * 2.0 - 1.0) * (0.2 + 0.26 * hash(vec2(n, 1.9))));
    float r = (20.0 + 26.0 * hash(vec2(n, 6.6))) * clamp(uSize.x / 900.0, 0.6, 1.0);
    vec2 q = p - vec2(cx, uFloor + 24.0);
    float bumps = 5.0 * sin(atan(q.y, q.x) * 9.0 + n * 2.0);
    float d = max(length(q) - r - bumps, q.y - 10.0);
    vec3 col = mix(tone(vec3(0.95, 0.55, 0.45), vec3(0.50, 0.32, 0.78)),
                   tone(vec3(0.99, 0.80, 0.68), vec3(0.72, 0.56, 0.98)),
                   step(0.0, -q.y - r * 0.45 + 5.0 * sin(q.x * 0.3)));
    c = mix(c, col, smoothstep(1.0, -1.0, d));
  }
  return c;
}

vec3 school(vec3 c, vec2 p) {
  for (int i = 0; i < ${FISH}; i++) {
    vec4 f = uFish[i];
    vec2 q = p - f.xy;
    if (abs(q.x) > f.w * 2.4 || abs(q.y) > f.w * 1.4) continue;
    q.x *= f.z;
    q /= f.w;
    float wag = sin(uTime * 7.0 + float(i) * 1.7);
    q.y += 0.10 * wag * smoothstep(0.5, -1.6, q.x);
    float body = length(vec2(q.x * 0.72, q.y * 1.75)) - 0.82;
    vec2 t = q - vec2(-1.05, 0.0);
    float tail = max(abs(t.y) - 0.16 + t.x * 0.75, max(t.x - 0.15, -t.x - 0.55));
    float d = min(body, tail);
    bool lead = i == 0;
    vec3 skin = lead ? tone(vec3(0.98, 0.52, 0.40), vec3(1.0, 0.62, 0.55))
                     : tone(vec3(0.98, 0.90, 0.72), vec3(0.45, 0.85, 0.98));
    skin = mix(skin, vec3(1.0, 0.97, 0.90), smoothstep(0.02, 0.10, q.y) * 0.75);
    if (d > -0.09) skin *= 0.62;
    if (length(q - vec2(0.68, -0.08)) < 0.10) skin = vec3(0.04, 0.12, 0.2);
    c = mix(c, skin, smoothstep(0.05, -0.02, d));
  }
  return c;
}

float bubbles(vec2 p) {
  float sum = 0.0;
  for (int i = 0; i < 2; i++) {
    float cell = i == 0 ? 130.0 : 74.0;
    // Each column rises at its own pace, so no rows or grid can be seen.
    float column = floor(p.x / cell), pace = 0.7 + 0.6 * hash(vec2(column, 4.4));
    vec2 q = vec2(p.x, p.y + uTime * pace * (i == 0 ? 26.0 : 15.0) + column * 61.0) / cell;
    vec2 id = floor(q);
    float r = hash(id + float(i) * 17.0);
    if (r < 0.74) continue;
    vec2 at = vec2(0.5 + 0.3 * sin(uTime * 0.8 + r * 40.0), 0.25 + 0.5 * fract(r * 91.0));
    float d = length((fract(q) - at) * cell), size = 1.5 + 5.0 * fract(r * 57.0);
    sum += smoothstep(1.4, 0.0, abs(d - size)) * 0.75 + smoothstep(size, 0.0, d) * 0.16;
  }
  return sum;
}

float sparkles(vec2 p) {
  vec2 q = p / 92.0, id = floor(q);
  float r = hash(id + 3.0);
  if (r < 0.7) return 0.0;
  vec2 d = abs((fract(q) - 0.5 - 0.25 * vec2(sin(r * 90.0), cos(r * 70.0))) * 92.0);
  float beat = pow(max(0.0, sin(uTime * 0.9 + r * 60.0)), 6.0);
  return beat * smoothstep(1.0, 0.0, (d.x * d.y) / 5.0 + (d.x + d.y) / 17.0);
}

// Glowing specks that spiral out from the top centre as night falls.
float plankton(vec2 p) {
  vec2 v = p - vec2(uSize.x * 0.5, max(uLine, 0.0));
  float radius = length(v), angle = atan(v.y, v.x) + uTime * 0.25 + uBurst * 5.0 * exp(-radius / 420.0);
  vec2 q = vec2(angle * 9.0, radius / 46.0 - uBurst * 4.0), id = floor(q);
  float r = hash(id + 51.0);
  float dotted = smoothstep(0.22, 0.0, length(fract(q) - 0.5 - 0.2 * vec2(sin(r * 50.0), cos(r * 80.0))));
  return dotted * step(0.8, r) * (0.55 + 0.45 * sin(uTime * 1.1 + r * 30.0));
}

void main() {
  vec2 p = vec2(gl_FragCoord.x, uSize.y * uScale - gl_FragCoord.y) / uScale;
  float line = surface(p.x);
  // A ragged edge, as if the surface were cut with scissors.
  float s = p.y - line + 15.0 * (fbm(vec2(p.x * 0.035, p.y * 0.05 - uTime * 0.35)) - 0.5);
  float wet = smoothstep(-0.8, 0.8, s);

  vec2 bent = p;
  float rings = 0.0;
  if (s > 0.0) {
    bent += vec2(sin(p.y * 0.055 + uTime * 1.3), 0.6 * cos(p.x * 0.035 + uTime)) * min(s * 0.06, 2.6);
    for (int i = 0; i < ${RIPPLES}; i++) {
      vec4 r = uRipples[i];
      if (r.w <= 0.0) continue;
      vec2 v = p - r.xy;
      float d = length(v * vec2(1.0, 1.5)), front = r.z * 150.0;
      float ring = sin((d - front) * 0.16) * exp(-abs(d - front) / 26.0) * r.w * exp(-r.z * 1.7);
      bent += normalize(v + 0.001) * ring * 11.0;
      rings += max(ring, 0.0);
    }
  }

  vec2 at = (bent - uTextBox.xy) / uTextBox.zw;
  vec2 letter = vec2(0.0);
  if (at.x > 0.0 && at.x < 1.0 && at.y > 0.0 && at.y < 1.0) letter = texture2D(uText, at).rg;
  vec3 letterInk = tone(vec3(0.03, 0.32, 0.40), vec3(0.45, 0.62, 0.98));
  vec3 letterFill = letter.r > 0.0 ? patches(bent * vec2(0.0095, 0.0075) + vec2(uTime * 0.03, 0.0), 0.015) : vec3(0.0);

  vec3 c = vec3(0.0);
  if (wet > 0.0) {
    float down = clamp(s / uDepth, 0.0, 1.0), h = uSize.y;
    vec3 high = tone(vec3(0.09, 0.56, 0.74), vec3(0.10, 0.16, 0.47));
    vec3 mid = tone(vec3(0.03, 0.41, 0.58), vec3(0.075, 0.10, 0.36));
    vec3 low = tone(vec3(0.02, 0.29, 0.45), vec3(0.04, 0.05, 0.22));
    c = mix(high, mid, smoothstep(0.0, 0.28, down));
    c = mix(c, low, smoothstep(0.25, 1.0, down));

    // The surface seen from below, receding towards a horizon.
    float horizon = h * 0.30;
    if (s < horizon) {
      float z = 1.0 / (1.04 - s / horizon);
      vec2 q = vec2((bent.x - uSize.x * 0.5) * z * 0.0105, z * 3.6 + bent.y * 0.006);
      c = mix(patches(q, 0.02 + 0.02 * z), c, smoothstep(0.12, 0.92, s / horizon));
    }

    vec2 lamp = vec2(uSize.x * 0.5, uLine);
    vec3 light = tone(vec3(0.62, 0.96, 0.98), vec3(0.50, 0.70, 1.0));
    vec3 glow = light * 0.34 * exp(-dot((p - lamp) / vec2(uSize.x * 0.30, h * 0.34), (p - lamp) / vec2(uSize.x * 0.30, h * 0.34)));

    // Rays fan out from one lamp high above the top centre.
    vec2 v = p - vec2(uSize.x * 0.5, uLine - h * 0.55);
    float a = v.x / max(v.y, 1.0);
    float ray = noise(vec2(a * 15.0 + uTime * 0.10, uTime * 0.16)) * noise(vec2(a * 41.0 - uTime * 0.13, 5.0));
    ray = smoothstep(0.30, 0.62, ray) * smoothstep(0.0, 90.0, s) * exp(-s / (h * 0.85));
    glow += tone(vec3(0.95, 0.93, 0.75), vec3(0.42, 0.55, 1.0)) * ray * 0.26;
    // Screened rather than added, so light on light never burns out to white.
    c = 1.0 - (1.0 - c) * (1.0 - clamp(glow, 0.0, 1.0));

    // Deeper water behind the tagline and buttons, so white text stays readable.
    vec2 k = (p - vec2(uSize.x * 0.5, uLine + h * 0.27)) / vec2(max(uSize.x * 0.42, 240.0), h * 0.21);
    c *= 1.0 - tone(vec3(0.36, 0.30, 0.26), vec3(0.12)) * exp(-dot(k, k) * dot(k, k));

    if (p.y > uFloor - 330.0) c = seabed(c, bent);
    c = school(c, bent);
    c += light * (bubbles(p) * smoothstep(20.0, 120.0, s) * 0.42 + rings * 0.22);
    c += vec3(1.0, 0.98, 0.9) * sparkles(p) * exp(-s / (h * 0.32));
    if (uNight > 0.01) c += vec3(0.35, 0.95, 1.0) * plankton(p) * (0.35 * uNight + 1.1 * uBurst);

    float sunk = 0.8 * exp(-max(s, 0.0) / 46.0);
    c = mix(c, mix(letterFill, letterInk, letter.g), max(letter.r, letter.g) * sunk);
    // Foam where the water meets the air.
    c = mix(c, tone(vec3(0.99, 1.0, 0.97), vec3(0.70, 0.82, 1.0)), smoothstep(5.0, 1.0, s) * 0.9);
  }

  vec3 dry = mix(letterFill, letterInk, letter.g);
  float dryAlpha = max(letter.r, letter.g);
  float alpha = mix(dryAlpha, 1.0, wet);
  gl_FragColor = vec4(mix(dry * dryAlpha, c, wet), alpha);
}
`
