// The voices game colours (data/games.json colour, contracts/voices.md › Game codes): every pair of games must stay
// distinguishable in both themes, normal and simulated protan / deutan (OKLab ΔE×100), and every colour must read on its
// background (≥3:1 on white / #181b27).
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { REPO_DIR } from '../scripts/lib/importer.mjs';

type Row = { code: string; sources: { voices: boolean }; colour: { slot: number; light: string; dark: string } | null };
const REG: Row[] = JSON.parse(readFileSync(join(REPO_DIR, 'data/games.json'), 'utf8'));

const FLOOR = { normal: 6.4, protan: 3.6, deutan: 3.6 };
const MIN_CONTRAST = 3;
const BG = { light: '#ffffff', dark: '#181b27' } as const;

// Pairs below a floor that predate the floors; the list may only shrink: a listed pair that no longer violates fails too.
// Entry format: "<code> <code> <theme> <normal|protan|deutan>".
const DELTA_EXCEPTIONS: string[] = [];
// "<code> <theme>" colours under 3:1; PTCG's original gold is documented in CLAUDE.md › Event game palette.
const CONTRAST_EXCEPTIONS: string[] = ['PTCG light'];

type V = [number, number, number];
const lin = (h: string): V => [1, 3, 5].map((i) => { const c = parseInt(h.slice(i, i + 2), 16) / 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; }) as V;
const mul = (m: number[][], v: V): V => m.map((r) => r[0] * v[0] + r[1] * v[1] + r[2] * v[2]) as V;
const M1 = [[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566], [0.0883024619, 0.2817188376, 0.6299787005]];
const M2 = [[0.2104542553, 0.793617785, -0.0040720468], [1.9779984951, -2.428592205, 0.4505937099], [0.0259040371, 0.7827717662, -0.808675766]];
const PROTAN = [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]];
const DEUTAN = [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.01182, 0.04294, 0.968881]];
const clip = (v: V): V => v.map((x) => Math.min(1, Math.max(0, x))) as V;
const oklab = (l: V): V => mul(M2, mul(M1, l).map(Math.cbrt) as V);
const dE = (a: V, b: V) => 100 * Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
const lum = (h: string) => { const [r, g, b] = lin(h); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
const contrast = (a: string, b: string) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
const views = (h: string) => ({ normal: oklab(lin(h)), protan: oklab(clip(mul(PROTAN, lin(h)))), deutan: oklab(clip(mul(DEUTAN, lin(h)))) });

const GAMES = REG.filter((g) => g.sources.voices && g.colour);
const FIX = 'change the colour of the later (higher-slot) game in data/games.json and the table in contracts/voices.md; pick it like the other slots (greedy against every earlier slot, both themes)';

describe('voices game palette', () => {
  const under = new Map<string, string>();
  for (const theme of ['light', 'dark'] as const) {
    for (let i = 0; i < GAMES.length; i++) {
      for (let j = i + 1; j < GAMES.length; j++) {
        const [a, b] = [GAMES[i], GAMES[j]];
        const va = views(a.colour![theme]), vb = views(b.colour![theme]);
        for (const k of ['normal', 'protan', 'deutan'] as const) {
          const d = dE(va[k], vb[k]);
          if (d < FLOOR[k]) under.set(`${a.code} ${b.code} ${theme} ${k}`, `${a.code} (${a.colour![theme]}) vs ${b.code} (${b.colour![theme]}) in ${theme}: ${k} ΔE×100 ${d.toFixed(2)} < ${FLOOR[k]}`);
        }
      }
    }
  }
  it('keeps every pair apart, except the listed legacy pairs', () => {
    const fresh = [...under].filter(([key]) => !DELTA_EXCEPTIONS.includes(key)).map(([, m]) => m);
    expect(fresh, FIX).toEqual([]);
    const stale = DELTA_EXCEPTIONS.filter((key) => !under.has(key));
    expect(stale, 'no longer under the floor: delete these entries from DELTA_EXCEPTIONS in api/tests/palette.test.ts').toEqual([]);
  });

  const low = new Map<string, string>();
  for (const g of GAMES) {
    for (const theme of ['light', 'dark'] as const) {
      const c = contrast(g.colour![theme], BG[theme]);
      if (c < MIN_CONTRAST) low.set(`${g.code} ${theme}`, `${g.code} ${theme} ${g.colour![theme]} on ${BG[theme]}: ${c.toFixed(2)}:1 < ${MIN_CONTRAST}:1`);
    }
  }
  it('reads on white (light) and #181b27 (dark), except the listed colours', () => {
    const fresh = [...low].filter(([key]) => !CONTRAST_EXCEPTIONS.includes(key)).map(([, m]) => m);
    expect(fresh, 'darken the light colour / lighten the dark colour in data/games.json until it reaches 3:1').toEqual([]);
    const stale = CONTRAST_EXCEPTIONS.filter((key) => !low.has(key));
    expect(stale, 'no longer under 3:1: delete these entries from CONTRAST_EXCEPTIONS in api/tests/palette.test.ts').toEqual([]);
  });
});
