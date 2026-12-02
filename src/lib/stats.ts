import { R, type Driver, type RaceRow, type Circuit } from './data';

const isNum = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);

export function median(xs: number[]): number | null {
  if (!xs.length) return null;
  const s = [...xs].sort((a, b) => a - b);
  const m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}
export function mean(xs: number[]): number | null {
  return xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null;
}
const col = (rows: RaceRow[], i: number) => rows.map((r) => r[i]).filter(isNum) as number[];
/** Muestra mínima para que una métrica de ritmo sea representativa */
export const MIN_SAMPLE = 5;
const enough = (xs: number[]) => (xs.length >= MIN_SAMPLE ? xs : []);

export interface CareerStats {
  titles: number; seasons: number; starts: number; wins: number; podiums: number;
  poles: number; fl: number | null; dnf: number; points: number; modern: number;
  winPct: number | null; podPct: number | null; polePct: number | null; dnfPct: number | null;
  avgFinish: number | null; avgGrid: number | null; modernPerStart: number | null;
  pace: number | null; qgap: number | null; cons: number | null; lap1: number | null;
  pit: number | null; tmQwin: number; tmQloss: number; tmQ: number | null; tmPace: number | null;
  paceRaces: number;
}

export function careerStats(d: Driver, from = -Infinity, to = Infinity): CareerStats {
  const rows = d.races.filter((r) => r[R.year] >= from && r[R.year] <= to);
  const started = rows.filter((r) => r[R.started]);
  const n = started.length;
  const wins = rows.filter((r) => r[R.pos] === 1).length;
  const podiums = rows.filter((r) => isNum(r[R.pos]) && (r[R.pos] as number) <= 3).length;
  const poles = rows.reduce((a, r) => a + r[R.pole], 0);
  // La vuelta rápida sólo está registrada desde 2004
  const fl = rows.some((r) => r[R.year] >= 2004) ? rows.reduce((a, r) => a + r[R.fl], 0) : null;
  const dnf = started.filter((r) => r[R.pos] === null).length;
  const seasons = d.seasons.filter((s) => s.y >= from && s.y <= to);
  const modern = rows.reduce((a, r) => a + r[R.modern], 0);
  const tmQ = enough(col(rows, R.tmQ));
  const p = (x: number) => (n ? (x / n) * 100 : null);
  return {
    titles: seasons.filter((s) => s.cp === 1 && s.done).length,
    seasons: seasons.length,
    starts: n, wins, podiums, poles, fl, dnf,
    points: seasons.reduce((a, s) => a + s.pts, 0),
    modern,
    winPct: p(wins), podPct: p(podiums), polePct: p(poles), dnfPct: p(dnf),
    avgFinish: mean(col(started, R.pos)),
    avgGrid: mean(col(started, R.grid).filter((g) => g > 0)),
    modernPerStart: n ? modern / n : null,
    pace: median(enough(col(rows, R.pace))),
    paceRaces: col(rows, R.pace).length,
    qgap: median(enough(col(rows, R.qgap))),
    cons: median(enough(col(rows, R.cons))),
    lap1: mean(enough(col(started, R.lap1))),
    pit: median(enough(col(rows, R.pit))),
    tmQwin: tmQ.filter((x) => x < 0).length,
    tmQloss: tmQ.filter((x) => x > 0).length,
    tmQ: median(tmQ),
    tmPace: median(enough(col(rows, R.tmPace))),
  };
}

export interface SeasonPoint {
  y: number; starts: number; wins: number; cp: number | null; pts: number; done: boolean;
  modernPerStart: number | null; pace: number | null; qgap: number | null; tmQ: number | null;
  teams: string[];
}

export function seasonSeries(d: Driver): SeasonPoint[] {
  const byYear = new Map<number, RaceRow[]>();
  for (const r of d.races) {
    if (!byYear.has(r[R.year])) byYear.set(r[R.year], []);
    byYear.get(r[R.year])!.push(r);
  }
  return d.seasons.map((s) => {
    const rows = byYear.get(s.y) ?? [];
    const starts = rows.filter((r) => r[R.started]).length;
    return {
      y: s.y,
      starts,
      wins: rows.filter((r) => r[R.pos] === 1).length,
      cp: s.cp,
      pts: s.pts,
      done: s.done,
      modernPerStart: starts ? rows.reduce((a, r) => a + r[R.modern], 0) / starts : null,
      pace: median(col(rows, R.pace)),
      qgap: median(col(rows, R.qgap)),
      tmQ: median(col(rows, R.tmQ)),
      teams: s.t.map((t) => d.teams[t]),
    };
  });
}

export type XMode = 'race' | 'age' | 'year';

/** Victorias acumuladas carrera a carrera, con eje X a elección */
export function cumulativeWins(d: Driver, mode: XMode): { x: number; y: number; label: string }[] {
  const birth = d.dob ? new Date(d.dob) : null;
  const birthYear = birth ? birth.getFullYear() + (birth.getMonth() + birth.getDate() / 31) / 12 : null;
  const roundsPerYear = new Map<number, number>();
  for (const r of d.races) roundsPerYear.set(r[R.year], Math.max(roundsPerYear.get(r[R.year]) ?? 0, r[R.round]));
  let wins = 0;
  let n = 0;
  const out: { x: number; y: number; label: string }[] = [];
  for (const r of d.races) {
    if (!r[R.started]) continue;
    n++;
    if (r[R.pos] === 1) wins++;
    const frac = (r[R.round] - 0.5) / Math.max(roundsPerYear.get(r[R.year]) ?? 16, 16);
    const x = mode === 'race' ? n : mode === 'year' ? r[R.year] + frac : birthYear ? r[R.year] + frac - birthYear : n;
    out.push({ x, y: wins, label: `${r[R.year]} · R${r[R.round]}` });
  }
  return out;
}

export interface HeadToHead {
  races: number; aheadA: number; aheadB: number; qA: number; qB: number;
  sameTeam: number;
}

/** Carreras compartidas: quién terminó delante y quién clasificó delante */
export function headToHead(a: Driver, b: Driver): HeadToHead {
  const key = (r: RaceRow) => `${r[R.year]}-${r[R.round]}`;
  const bm = new Map(b.races.map((r) => [key(r), r]));
  const out: HeadToHead = { races: 0, aheadA: 0, aheadB: 0, qA: 0, qB: 0, sameTeam: 0 };
  for (const ra of a.races) {
    const rb = bm.get(key(ra));
    if (!rb || !ra[R.started] || !rb[R.started]) continue;
    out.races++;
    if (ra[R.team] === rb[R.team]) out.sameTeam++;
    const pa = ra[R.pos] ?? 999;
    const pb = rb[R.pos] ?? 999;
    if (pa < pb) out.aheadA++;
    else if (pb < pa) out.aheadB++;
    // Con tiempos de clasificación de ambos comparamos tiempos; si no, la grilla
    const both = isNum(ra[R.qgap]) && isNum(rb[R.qgap]);
    const ga = both ? ra[R.qgap] : (ra[R.grid] ?? 0) > 0 ? ra[R.grid] : null;
    const gb = both ? rb[R.qgap] : (rb[R.grid] ?? 0) > 0 ? rb[R.grid] : null;
    if (ga !== null && gb !== null && ga !== gb) {
      if (ga < gb) out.qA++;
      else out.qB++;
    }
  }
  return out;
}

export interface CircuitStats {
  races: number; first: number; last: number; distinctWinners: number;
  topDrivers: [string, number][]; topTeams: [string, number][];
  poleWinPct: number | null; avgWinGrid: number | null; worstWinGrid: { g: number; y: number; w: string } | null;
  finishRate: number | null; moves: number | null;
  poleRecord: { ms: number; y: number; who: string | null } | null;
  lapRecord: { ms: number; y: number; who: string | null } | null;
}

export function circuitStats(c: Circuit): CircuitStats {
  const rs = c.races;
  const count = <K>(xs: K[]) => {
    const m = new Map<K, number>();
    for (const x of xs) m.set(x, (m.get(x) ?? 0) + 1);
    return [...m.entries()].sort((a, b) => b[1] - a[1]);
  };
  const withPole = rs.filter((r) => r.p && r.w);
  const grids = rs.map((r) => r.wg).filter((g): g is number => isNum(g) && g > 0);
  let worst: CircuitStats['worstWinGrid'] = null;
  for (const r of rs) if (r.wg && r.w && (!worst || r.wg > worst.g)) worst = { g: r.wg, y: r.y, w: r.w };
  let poleRec: CircuitStats['poleRecord'] = null;
  let lapRec: CircuitStats['lapRecord'] = null;
  for (const r of rs) {
    if (r.pt && (!poleRec || r.pt < poleRec.ms)) poleRec = { ms: r.pt, y: r.y, who: r.p };
    if (r.fl && (!lapRec || r.fl < lapRec.ms)) lapRec = { ms: r.fl, y: r.y, who: r.fld };
  }
  const st = rs.reduce((a, r) => a + r.st, 0);
  return {
    races: rs.length,
    first: rs[0]?.y,
    last: rs[rs.length - 1]?.y,
    distinctWinners: new Set(rs.map((r) => r.w).filter(Boolean)).size,
    topDrivers: count(rs.map((r) => r.w).filter(Boolean) as string[]).slice(0, 5),
    topTeams: count(rs.map((r) => r.wt).filter(Boolean) as string[]).slice(0, 5),
    poleWinPct: withPole.length ? (withPole.filter((r) => r.p === r.w).length / withPole.length) * 100 : null,
    avgWinGrid: mean(grids),
    worstWinGrid: worst,
    finishRate: st ? (rs.reduce((a, r) => a + r.fin, 0) / st) * 100 : null,
    moves: mean(rs.map((r) => r.mv).filter(isNum)),
    poleRecord: poleRec,
    lapRecord: lapRec,
  };
}
