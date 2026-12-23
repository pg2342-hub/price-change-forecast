// The same steps as forecast/model.py, so the page answers for any price. tests/test_page.py checks they agree.
const logit = (p) => Math.log(p / (1 - p));
const sigmoid = (x) => 1 / (1 + Math.exp(-x));
function fee(minutes, crosses, s) {
  const full = minutes * s.rate;
  return s.cap !== null && minutes <= 45 && (s.all || crosses) ? Math.min(full, s.cap) : full;
}
function at(c, dollars) {
  const F = D.fees, x = Math.min(Math.max(dollars, F[0]), F[F.length - 1]);
  let i = 0;
  while (i < F.length - 2 && x >= F[i + 1]) i++;
  const y = (j) => logit(Math.min(Math.max(c.d[j], 1), 99) / 100);
  return y(i) + (Math.log(x / F[i]) / Math.log(F[i + 1] / F[i])) * (y(i + 1) - y(i));
}
function chance(c, s) {
  const then = at(c, fee(c.m, c.x, D.base));
  return sigmoid(then + D.shift[c.g] + D.strength * (at(c, fee(c.m, c.x, s)) - then));
}
function totals(s) {
  const out = D.real.map(() => ({ ebike: 0, classic: 0, transit: 0, car: 0, stay: 0, fees: 0, n: 0 }));
  for (const c of D.riders.flat()) {
    const p0 = chance(c, D.base), p = chance(c, s), w = 1 / (p0 + (1 - p0) * c.o[0]), t = out[c.g];
    t.n++;
    t.ebike += w * p;
    t.fees += w * p * fee(c.m, c.x, s);
    ["classic", "transit", "car", "stay"].forEach((k, i) => (t[k] += w * (1 - p) * c.o[i]));
  }
  out.forEach((t, g) => {
    for (const k in t) if (k !== "n") t[k] *= D.real[g] / t.n;
  });
  return out;
}
