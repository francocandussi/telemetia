// Tipos y carga de los JSON generados por scripts/build_data.py

/** [ref, nombre, código, país, desde, hasta, largadas, victorias, podios, poles, títulos, puntos] */
export type MetaDriver = [string, string, string, string, number, number, number, number, number, number, number, number];
/** [ref, nombre, localidad, país, cc, lat, lon, carreras, desde, hasta] */
export type MetaCircuit = [string, string, string, string, string, number, number, number, number, number];
/** [año, ronda, nombre, circuito, tieneVueltas] */
export type MetaRace = [number, number, string, string, number];

export interface Meta {
  built: string;
  source: string;
  seasons: number[];
  completed: number[];
  drivers: MetaDriver[];
  circuits: MetaCircuit[];
  races: MetaRace[];
}

/** Índices de cada fila de carrera de un piloto */
export const R = {
  year: 0, round: 1, circuit: 2, team: 3, grid: 4, pos: 5, detail: 6, pts: 7,
  fl: 8, pole: 9, started: 10, modern: 11, pace: 12, qgap: 13, cons: 14,
  lap1: 15, pit: 16, stops: 17, mate: 18, tmQ: 19, tmPace: 20,
} as const;

export type RaceRow = [
  number, number, string, string, number | null, number | null, string, number,
  0 | 1, 0 | 1, 0 | 1, number, number | null, number | null, number | null,
  number | null, number | null, number | null, string | null, number | null, number | null,
];

export interface Season {
  y: number;
  t: string[];
  cp: number | null;
  pts: number;
  done: boolean;
}

export interface Driver {
  ref: string;
  name: string;
  code: string;
  nat: string;
  cc: string;
  dob: string;
  num: string;
  wiki: string;
  teams: Record<string, string>;
  seasons: Season[];
  races: RaceRow[];
}

export interface CircuitRace {
  y: number; rd: number; n: string; dt: string;
  w: string | null; wt: string | null; wg: number | null;
  p: string | null; pt: number | null; fl: number | null; fld: string | null;
  rt: number | null; laps: number | null; st: number; fin: number; mv: number | null;
}

export interface Circuit {
  ref: string; name: string; loc: string; country: string; cc: string;
  lat: number; lon: number; alt: number | null; wiki: string;
  races: CircuitRace[];
}

export interface RaceDriver {
  r: string; nm: string; c: string; t: string;
  g: number | null; f: number | null; d: string;
  p: (number | null)[]; ms: (number | null)[]; pit: number[]; pace: number | null;
}

export interface RaceData {
  y: number; rd: number; n: string; c: string; cn: string; dt: string;
  drivers: RaceDriver[];
}

const BASE = (import.meta.env.BASE_URL ?? '/').replace(/\/?$/, '/');
const cache = new Map<string, Promise<unknown>>();

export function getJSON<T>(path: string): Promise<T> {
  const url = BASE + path.replace(/^\//, '');
  if (!cache.has(url)) {
    const p = fetch(url).then((r) => {
      if (!r.ok) throw new Error(`No se pudo cargar ${path} (${r.status})`);
      return r.json();
    });
    p.catch(() => cache.delete(url));
    cache.set(url, p);
  }
  return cache.get(url) as Promise<T>;
}

export const getMeta = () => getJSON<Meta>('data/meta.json');
export const getDriver = (ref: string) => getJSON<Driver>(`data/d/${ref}.json`);
export const getCircuit = (ref: string) => getJSON<Circuit>(`data/c/${ref}.json`);
export const getRace = (y: number, rd: number) => getJSON<RaceData>(`data/r/${y}-${rd}.json`);

export function href(path: string): string {
  return BASE + path.replace(/^\//, '');
}

/** Normaliza para búsquedas sin tildes ni mayúsculas */
export function norm(s: string): string {
  return s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
}

/** Lee una lista de la query string (?p=a,b) */
export function readParam(name: string): string[] {
  if (typeof location === 'undefined') return [];
  const v = new URLSearchParams(location.search).get(name);
  return v ? v.split(',').filter(Boolean) : [];
}

export function writeParams(params: Record<string, string | number | null | undefined>) {
  const u = new URL(location.href);
  for (const [k, v] of Object.entries(params)) {
    if (v === null || v === undefined || v === '') u.searchParams.delete(k);
    else u.searchParams.set(k, String(v));
  }
  history.replaceState(null, '', u.toString().replace(/%2C/g, ','));
}

// ---------------------------------------------------------------------------
// Telemetría (scripts/build_telemetry.py)

export interface TelIndexItem { y: number; rd: number; gp: string; c: string; s: ('Q' | 'R')[] }

export interface TelLap {
  n: number; t: number; s1: number | null; s2: number | null; s3: number | null;
  vi1: number | null; vi2: number | null; vfl: number | null; vst: number | null;
  cmp: string | null; life: number | null; qs: string | null;
}

export interface TelDriver {
  c: string; r: string | null; nm: string; tm: string | null; col: string | null;
  lap: TelLap;
  bs: (number | null)[];
  vmax: number | null;
  /** remuestreado cada `step` metros */
  tel: { len: number; t: (number | null)[]; v: (number | null)[]; thr: (number | null)[]; brk: number[]; g: (number | null)[]; drs: number[] } | null;
  /** vuelta de la que sale la telemetría, cuando la más rápida venía incompleta */
  tl?: { n: number; t: number } | null;
}

export interface TelSession {
  y: number; rd: number; gp: string; c: string; s: 'Q'; step: number;
  track: { x: (number | null)[]; y: (number | null)[] };
  corners: { n: number; x: number; y: number }[];
  drivers: TelDriver[];
}

export interface RaceTelDriver {
  c: string; r: string | null; nm: string; tm: string | null; col: string | null;
  st: { cmp: string | null; a: number; b: number; life0: number | null; new: boolean }[];
  /** [tiempo s, vida neumático, s1, s2, s3, trampa de velocidad, entra/sale de boxes] */
  laps: [number | null, number | null, number | null, number | null, number | null, number | null, 0 | 1][];
  vmax: number | null;
  pos: number | null;
}

export interface RaceTel { y: number; rd: number; gp: string; c: string; s: 'R'; drivers: RaceTelDriver[] }

export const getTelIndex = () => getJSON<TelIndexItem[]>('data/t/index.json');
export const getTelQ = (y: number, rd: number) => getJSON<TelSession>(`data/t/${y}-${rd}-Q.json`);
export const getTelR = (y: number, rd: number) => getJSON<RaceTel>(`data/t/${y}-${rd}-R.json`);
