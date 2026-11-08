// Display-only text normalisation for names typed at the kiosk or imported from the old system.
// Stored values are never changed; the cell components call these when they render.

const PARTICLES = new Set(["bin", "binti", "van", "der", "de"]);
const LEGAL_PREFIX = /^(p\.?\s?t|c\.?\s?v|u\.?\s?d|p\.?\s?d)\.?\s+/i;
const looksLikeCode = (s: string) => /[@\d]/.test(s);
const isMixed = (w: string) => w !== w.toUpperCase() && w !== w.toLowerCase();
// Capitalise after the start, a hyphen or an apostrophe: "o'neil-smith" -> "O'Neil-Smith".
const title = (w: string) => w.toLowerCase().replace(/(^|[-'’(])\p{L}/gu, (m) => m.toUpperCase());

/** "BUDI BIN SANTOSO" -> "Budi bin Santoso". Mixed-case words ("McDonald") are kept as typed. */
export function personName(s: string): string {
  if (looksLikeCode(s)) return s;
  return s
    .trim()
    .split(/\s+/)
    .map((w, i) => (i > 0 && PARTICLES.has(w.toLowerCase()) ? w.toLowerCase() : isMixed(w) ? w : title(w)))
    .join(" ");
}

/** "PT. jmp" -> "PT JMP", "cv maju jaya" -> "CV Maju Jaya", "PT BANK RAKYAT INDONESIA" -> "PT Bank Rakyat Indonesia". */
export function companyName(s: string): string {
  let rest = s.trim().replace(/\s+/g, " ");
  const prefix = rest.match(LEGAL_PREFIX)?.[1].replace(/[.\s]/g, "").toUpperCase();
  if (prefix) rest = rest.replace(LEGAL_PREFIX, "");
  rest = rest.replace(/,?\s*tbk\.?$/i, ", Tbk");
  if (!isMixed(rest.replace(/, Tbk$/, ""))) {
    rest = rest
      .split(" ")
      .map((w) => {
        if (w === "Tbk") return w;
        if (/^\p{L}+$/u.test(w) && !/[aeiou]/i.test(w)) return w.toUpperCase(); // no vowel: an acronym ("JMP", "BPKP")
        if (w.length <= 3 && w === w.toUpperCase() && /\p{L}/u.test(w)) return w; // short all-caps word: keep ("DJP", "BRI")
        return title(w);
      })
      .join(" ");
  }
  return prefix ? `${prefix} ${rest}` : rest;
}
