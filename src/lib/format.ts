const nf0 = new Intl.NumberFormat('es-AR', { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat('es-AR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const nf2 = new Intl.NumberFormat('es-AR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const nf3 = new Intl.NumberFormat('es-AR', { minimumFractionDigits: 3, maximumFractionDigits: 3 });

export const NA = '—';
type N = number | null | undefined;
const ok = (v: N): v is number => v !== null && v !== undefined && Number.isFinite(v);

const sgn = (r: number) => (r > 0 ? '+' : r < 0 ? '−' : '±');

export const int = (v: N) => (ok(v) ? nf0.format(v) : NA);
export const dec1 = (v: N) => (ok(v) ? nf1.format(v) : NA);
export const dec2 = (v: N) => (ok(v) ? nf2.format(v) : NA);
export const dec3 = (v: N) => (ok(v) ? nf3.format(v) : NA);
export const pct = (v: N) => (ok(v) ? `${nf1.format(v)} %` : NA);
export const pct2 = (v: N) => (ok(v) ? `${nf2.format(v)} %` : NA);
/** % con signo: +0,25 % */
export const signedPct = (v: N, digits = 2) =>
  ok(v) ? `${sgn(+v.toFixed(digits))}${(digits === 3 ? nf3 : nf2).format(Math.abs(v))} %` : NA;
export const signed = (v: N) => {
  if (!ok(v)) return NA;
  const r = Math.round(v * 10) / 10;
  return `${sgn(r)}${nf1.format(Math.abs(r))}`;
};
export const signedInt = (v: N) => (ok(v) ? `${sgn(Math.round(v))}${nf0.format(Math.abs(Math.round(v)))}` : NA);

/** 81786 -> 1:21,786 */
export function lap(ms: N): string {
  if (!ok(ms)) return NA;
  const m = Math.floor(ms / 60000);
  const s = (ms % 60000) / 1000;
  return `${m}:${nf3.format(s).padStart(6, '0')}`;
}

/** 6675281 -> 1h 51m 15s */
export function duration(ms: N): string {
  if (!ok(ms)) return NA;
  const t = Math.round(ms / 1000);
  const h = Math.floor(t / 3600);
  const m = Math.floor((t % 3600) / 60);
  const s = t % 60;
  return h ? `${h} h ${String(m).padStart(2, '0')} m ${String(s).padStart(2, '0')} s` : `${m} m ${String(s).padStart(2, '0')} s`;
}

export const secs = (ms: N) => (ok(ms) ? `${nf3.format(ms / 1000)} s` : NA);
export const secs1 = (ms: N) => (ok(ms) ? `${nf1.format(ms / 1000)} s` : NA);

const FLAGS: Record<string, string> = {};
/** Código ISO-3 -> bandera emoji (sólo los más comunes; fallback al código) */
const ISO3: Record<string, string> = {
  ARG: 'AR', AUS: 'AU', AUT: 'AT', AZE: 'AZ', BEL: 'BE', BHR: 'BH', BRA: 'BR', CAN: 'CA', CHE: 'CH',
  CHL: 'CL', CHN: 'CN', COL: 'CO', CZE: 'CZ', DEU: 'DE', DNK: 'DK', ESP: 'ES', FIN: 'FI', FRA: 'FR',
  GBR: 'GB', HUN: 'HU', IDN: 'ID', IND: 'IN', IRL: 'IE', ITA: 'IT', JPN: 'JP', KOR: 'KR', LIE: 'LI',
  MAR: 'MA', MCO: 'MC', MEX: 'MX', MYS: 'MY', NLD: 'NL', NZL: 'NZ', POL: 'PL', PRT: 'PT', QAT: 'QA',
  RHO: 'ZW', RUS: 'RU', SAU: 'SA', SGP: 'SG', SWE: 'SE', THA: 'TH', TUR: 'TR', UAE: 'AE', ARE: 'AE',
  USA: 'US', URY: 'UY', VEN: 'VE', ZAF: 'ZA', ZWE: 'ZW', CHI: 'CL', NED: 'NL', GER: 'DE', SUI: 'CH',
  POR: 'PT', MAS: 'MY', RSA: 'ZA', EAK: 'KE', HKG: 'HK', ISR: 'IL', EST: 'EE', UKR: 'UA',
};
export function flag(cc: string | null | undefined): string {
  if (!cc) return '';
  if (FLAGS[cc] !== undefined) return FLAGS[cc];
  const a2 = cc.length === 2 ? cc : ISO3[cc];
  const out = a2 ? String.fromCodePoint(...[...a2.toUpperCase()].map((c) => 0x1f1e6 + c.charCodeAt(0) - 65)) : '';
  FLAGS[cc] = out;
  return out;
}

const regionNames = typeof Intl.DisplayNames === 'function' ? new Intl.DisplayNames(['es'], { type: 'region' }) : null;
/** Código ISO-3 -> nombre del país en español */
export function country(cc: string | null | undefined): string {
  if (!cc) return '';
  const a2 = cc.length === 2 ? cc : ISO3[cc];
  try {
    return (a2 && regionNames?.of(a2)) || cc;
  } catch {
    return cc;
  }
}
