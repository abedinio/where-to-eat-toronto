// Unified Score — browser mirror of pipeline/score.py (SPEC §4). Constants must match config/score.yaml
// (tests/test_score.py checks them). Live crowd data is scored here, in memory, and never stored.
window.Score = (() => {
  const CFG = {
    platforms: {
      google: { mu: 4.3, sigma: 0.35, m: 60, q: 1.0 },
      yelp: { mu: 3.7, sigma: 0.55, m: 25, q: 1.0 },
      tripadvisor: { mu: 4.1, sigma: 0.45, m: 25, q: 0.0 },
    },
    per_review_sd: 1.0,
    mixed_gap: 1.2,
    weights: { crowd: 0.6, critic: 0.3, buzz: 0.1 },
    high_reviews: 300, high_platforms: 2, medium_reviews: 60,
    hidden_gem_min_crowd: 85, hidden_gem_max_reviews: 150, best_value_min_u: 75,
  };

  // Abramowitz–Stegun erf
  function erf(x) {
    const s = Math.sign(x); x = Math.abs(x);
    const t = 1 / (1 + 0.3275911 * x);
    const y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x);
    return s * y;
  }
  const phi = (x) => 0.5 * (1 + erf(x / Math.SQRT2));

  // ratings: {google:[rating,count], yelp:[...], tripadvisor:[...]}
  function crowd(ratings) {
    let num = 0, den = 0, nEff = 0; const zs = {}, used = [];
    for (const [p, v] of Object.entries(ratings || {})) {
      const P = CFG.platforms[p];
      if (!P || !v || v[0] == null || !v[1]) continue;
      const [r, n] = v;
      const rt = (n * r + P.m * P.mu) / (n + P.m);
      const z = (rt - P.mu) / P.sigma;
      const se = CFG.per_review_sd / Math.sqrt(n + P.m) / P.sigma;
      zs[p] = z; nEff += n;
      if (P.q > 0) { num += P.q * z / se ** 2; den += P.q / se ** 2; used.push(p); }
    }
    if (!den) return null;
    const z = num / den, se = den ** -0.5;
    const zv = Object.values(zs);
    return {
      C: 100 * phi(z), lo: 100 * phi(z - 1.645 * se), hi: 100 * phi(z + 1.645 * se),
      z, se, zs, nEff, platforms: used,
      mixed: zv.length > 1 && Math.max(...zv) - Math.min(...zv) > CFG.mixed_gap,
    };
  }

  function unified(C, K, B, w = CFG.weights) {
    let num = 0, den = 0;
    if (C != null && w.crowd > 0) { num += w.crowd * C; den += w.crowd; }
    if (K != null && w.critic > 0) { num += w.critic * K; den += w.critic; }
    if (B != null && w.buzz > 0) { num += w.buzz * B; den += w.buzz; }
    if (!den) return null;
    return { U: num / den, label: C != null ? "Unified Score" : "Open-data score" };
  }

  function confidence(nEff, nPlatforms, criticListed) {
    if ((nEff >= CFG.high_reviews && nPlatforms >= CFG.high_platforms) || criticListed) return "high";
    if (nEff >= CFG.medium_reviews) return "medium";
    return "low";
  }

  return { CFG, phi, crowd, unified, confidence };
})();
