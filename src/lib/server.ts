// Lectura de datos en tiempo de build (sólo en páginas .astro)
import fs from 'node:fs';
import path from 'node:path';
import type { Meta, Driver, Circuit } from './data';

const DIR = path.join(process.cwd(), 'public', 'data');
const read = <T>(p: string): T => JSON.parse(fs.readFileSync(path.join(DIR, p), 'utf-8'));

let meta: Meta | null = null;
export const loadMeta = () => (meta ??= read<Meta>('meta.json'));
export const loadDriver = (ref: string) => read<Driver>(`d/${ref}.json`);
export const loadCircuit = (ref: string) => read<Circuit>(`c/${ref}.json`);
