import { ref } from 'vue';

export type Region = 'CN' | 'US';
const preference = 'gam:region:v1';
export function authKey(key: string, region: Region = currentRegion.value) {
  const legacy = key.startsWith('gam:auth:') ? key : `gam:auth:${key}`;
  return region === 'US' ? legacy.replace('gam:auth:', 'gam:us:v1:auth:') : legacy;
}

export function initialRegion(storage?: Pick<Storage, 'getItem'>) {
  const read = (key: string) => storage?.getItem(key);
  const active = (r: Region) => read(authKey('logged-out', r)) !== '1' && !!read(authKey('token', r));
  const cn = active('CN');
  const us = active('US');
  const saved = read(preference);
  const legacy = ['token', 'credentials', 'logged-out'].some(k => !!read(authKey(k, 'CN')));
  const region: Region = cn ? 'CN' : us ? 'US' : saved === 'US' ? 'US' : 'CN';
  return { region, conflict: cn && us, known: legacy || us || saved === 'CN' || saved === 'US' };
}

const initial = initialRegion(globalThis.localStorage);
export const currentRegion = ref<Region>(initial.region);
export const conflict = ref(initial.conflict);
export const recommended = ref<Region | null>(null);
export const session = ref(0);
export const platformReady = ref<boolean | undefined>();
let known = initial.known;
let discovery = 0;

const legacyCN = 'https://ffnapp.forfunerai.com';
const currentCN = 'https://cn.forfunerai.com/api';

export function apiBase(region = currentRegion.value) {
  if (region === 'US') return 'https://us.forfunerai.com/api';
  const configured = import.meta.env.VITE_APP_API_BASE_URL
    ?? (import.meta.env.MODE === 'remote' ? currentCN : 'http://localhost:8081');
  if (configured !== currentCN && configured !== legacyCN) return configured;

  // Pre-migration clients saved a CN token without recording its issuer.
  const read = (key: string) => globalThis.localStorage?.getItem(authKey(key, 'CN'));
  const legacy = !conflict.value && read('logged-out') !== '1'
    && read('token') && read('issuer') !== currentCN;
  return legacy ? legacyCN : currentCN;
}

export function cancelDiscovery() { discovery++; }

export function rememberRegion(region: Region) {
  cancelDiscovery();
  localStorage.setItem(preference, region);
  known = true;
  if (conflict.value) {
    for (const r of ['CN', 'US'] as const) {
      localStorage.setItem(authKey('logged-out', r), '1');
      localStorage.removeItem(authKey('token', r));
      localStorage.removeItem(authKey('issuer', r));
    }
    conflict.value = false;
  }
  if (region !== currentRegion.value) {
    session.value++;
    currentRegion.value = region;
  }
}

export async function discoverRegion() {
  if (known || recommended.value || conflict.value) return;
  const id = ++discovery;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 2000);
  try {
    const response = await fetch('https://region.forfunerai.com/region.json', {
      credentials: 'omit', redirect: 'error', cache: 'no-store', signal: controller.signal,
    });
    if (!response.ok) return;
    const { region } = await response.json();
    if (id !== discovery || controller.signal.aborted || (region !== 'CN' && region !== 'US')) return;
    recommended.value = region;
    if (region !== currentRegion.value) {
      session.value++;
      currentRegion.value = region;
    }
  } catch {
    // Keep the editable default when offline.
  } finally {
    clearTimeout(timer);
  }
}
