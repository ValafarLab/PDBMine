// Kernel density on a torus: an angle of 180 is the same as -180, so the smoothing wraps around both edges.

// counts: n rows of n columns, both from -180. Returns n*n densities that add up to 1.
export function smooth(counts, sigma) {
  const n = counts.length, s = sigma * n / 360, reach = Math.min(Math.ceil(5 * s), Math.floor(n / 2) - 1);
  const k = Float64Array.from({ length: 2 * reach + 1 }, (_, i) => Math.exp(-0.5 * ((i - reach) / s) ** 2));
  const sum = k.reduce((a, b) => a + b, 0);
  let total = 0;
  const a = new Float64Array(n * n), b = new Float64Array(n * n);
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    const v = counts[y][x];
    if (!v) continue;
    total += v;
    for (let i = 0; i < k.length; i++) a[y * n + (x + i - reach + n) % n] += v * k[i];
  }
  if (!total) return b;
  const scale = 1 / (total * sum * sum);
  for (let y = 0; y < n; y++) for (let i = 0; i < k.length; i++) {
    const to = (y + i - reach + n) % n * n, w = k[i] * scale;
    for (let x = 0; x < n; x++) b[to + x] += a[y * n + x] * w;
  }
  return b;
}

// The density at the edge of the smallest region that holds each share, e.g. [0.5, 0.8, 0.95]
export function levels(density, shares) {
  const v = Float64Array.from(density).sort(), out = [];
  let i = v.length, held = 0;
  for (const share of shares) {
    while (i > 0 && held < share - 1e-12) held += v[--i];
    out.push(v[Math.min(i, v.length - 1)]);
  }
  return out;
}

// Line segments [x1, y1, x2, y2] in degrees along one level, by marching squares between bin centers
export function outline(density, level) {
  const n = Math.sqrt(density.length), step = 360 / n, out = [], at = (x, y) => density[((y + n) % n) * n + (x + n) % n];
  const deg = i => (i + 0.5) * step - 180;
  for (let y = -1; y < n; y++) for (let x = -1; x < n; x++) {
    const c = [at(x, y), at(x + 1, y), at(x + 1, y + 1), at(x, y + 1)], up = c.map(v => v >= level);
    if (up[0] === up[1] && up[1] === up[2] && up[2] === up[3]) continue;
    const cut = (i, j) => (level - c[i]) / (c[j] - c[i]);
    const edge = [() => [deg(x + cut(0, 1)), deg(y)], () => [deg(x + 1), deg(y + cut(1, 2))], () => [deg(x + cut(3, 2)), deg(y + 1)], () => [deg(x), deg(y + cut(0, 3))]];
    const cross = [0, 1, 2, 3].filter(i => up[i] !== up[(i + 1) % 4]);
    if (cross.length === 2) out.push([...edge[cross[0]](), ...edge[cross[1]]()]);
    else {                    // a saddle: join the corners that the middle belongs with
      const mid = (c[0] + c[1] + c[2] + c[3]) / 4 >= level;
      for (const [i, j] of mid === up[0] ? [[0, 1], [2, 3]] : [[3, 0], [1, 2]]) out.push([...edge[i](), ...edge[j]()]);
    }
  }
  return out;
}

// Density anywhere, from the four nearest bin centers
export function sample(density, x, y) {
  const n = Math.sqrt(density.length), fx = (x + 180) / 360 * n - 0.5, fy = (y + 180) / 360 * n - 0.5;
  const x0 = Math.floor(fx), y0 = Math.floor(fy), u = fx - x0, v = fy - y0, w = i => ((i % n) + n) % n;
  const a = w(y0) * n, b = w(y0 + 1) * n, l = w(x0), r = w(x0 + 1);
  return (density[a + l] * (1 - u) + density[a + r] * u) * (1 - v) + (density[b + l] * (1 - u) + density[b + r] * u) * v;
}
