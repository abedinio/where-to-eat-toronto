// Minimal OpenStreetMap opening_hours evaluator for the common forms:
//   "Mo-Fr 11:00-22:00; Sa,Su 12:00-23:30", "24/7", "Tu-Su 17:00-02:00", "Mo off", "PH off".
// Returns true / false, or null when the string is missing or uses syntax we don't parse.
window.Hours = (() => {
  const DAYS = ["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"];
  const idx = (d) => DAYS.indexOf(d);

  function expandDays(spec) {
    const out = new Set();
    for (const part of spec.split(",")) {
      const m = part.trim().match(/^(Mo|Tu|We|Th|Fr|Sa|Su)(?:-(Mo|Tu|We|Th|Fr|Sa|Su))?$/);
      if (!m) return null;
      let a = idx(m[1]); const b = m[2] ? idx(m[2]) : a;
      out.add(a);
      while (a !== b) { a = (a + 1) % 7; out.add(a); }
    }
    return out;
  }
  const mins = (t) => { const [h, m] = t.split(":").map(Number); return h * 60 + m; };

  // -> array of 7 arrays of [start,end) minute intervals, possibly end > 1440 (past midnight)
  function parse(str) {
    if (!str) return null;
    str = str.trim();
    if (str === "24/7") return Array.from({ length: 7 }, () => [[0, 1440]]);
    const week = Array.from({ length: 7 }, () => []);
    let any = false;
    for (let rule of str.split(";")) {
      rule = rule.trim();
      if (!rule || /^PH\b|^SH\b/.test(rule)) continue;
      let m = rule.match(/^((?:(?:Mo|Tu|We|Th|Fr|Sa|Su)(?:-(?:Mo|Tu|We|Th|Fr|Sa|Su))?,?)+)\s+(.*)$/);
      let days, times;
      if (m) { days = expandDays(m[1].replace(/,$/, "")); times = m[2]; }
      else if (/^\d/.test(rule)) { days = new Set([0, 1, 2, 3, 4, 5, 6]); times = rule; }
      else return null;
      if (!days) return null;
      if (/^(off|closed)$/i.test(times)) { for (const d of days) week[d] = []; any = true; continue; }
      const iv = [];
      for (const span of times.split(",")) {
        const t = span.trim().match(/^(\d{1,2}:\d{2})-(\d{1,2}:\d{2})\+?$/);
        if (!t) return null;
        let a = mins(t[1]), b = mins(t[2]);
        if (b <= a) b += 1440;
        iv.push([a, b]);
      }
      for (const d of days) week[d] = iv;   // later rules override earlier ones for those days
      any = true;
    }
    return any ? week : null;
  }

  function isOpen(str, when = new Date()) {
    const w = parse(str);
    if (!w) return null;
    const d = when.getDay(), t = when.getHours() * 60 + when.getMinutes();
    if (w[d].some(([a, b]) => t >= a && t < b)) return true;
    const prev = (d + 6) % 7;                      // spill-over from yesterday past midnight
    if (w[prev].some(([a, b]) => b > 1440 && t + 1440 < b)) return true;
    return false;
  }

  // stays open until 23:00 or later on at least one day
  function lateNight(str) {
    const w = parse(str);
    if (!w) return null;
    return w.some((iv) => iv.some(([, b]) => b >= 23 * 60));
  }

  function pretty(str) {
    return (str || "").replace(/;\s*/g, "\n");
  }

  return { parse, isOpen, lateNight, pretty };
})();
