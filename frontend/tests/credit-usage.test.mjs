import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { test } from 'node:test';
import { createPinia, setActivePinia } from 'pinia';
import { reactive, nextTick, ref } from 'vue';
import ts from 'typescript';

async function fixture({ userId, region = 'CN', storage } = {}) {
  const auth = reactive({ token: '', isLoggedIn: false, userInfo: userId ? { userId } : null });
  const billing = reactive({ account: null });
  const session = ref(0);
  const requests = [];
  const http = () => new Promise((resolve, reject) => requests.push({ resolve, reject }));
  globalThis.__creditUsageFixture = { auth, billing, http, session, currentRegion: ref(region), localStorage: storage };
  let source = await readFile(new URL('../src/stores/creditUsage.ts', import.meta.url), 'utf8');
  source = source.replace(/from 'pinia'/, `from '${import.meta.resolve('pinia')}'`)
    .replace(/from 'vue'/, `from '${import.meta.resolve('vue')}'`)
    .replace(/import \{ currentRegion, session \} from[^;]+;/, 'const { currentRegion, session, localStorage } = globalThis.__creditUsageFixture;')
    .replace(/import \{ httpGet, httpPost \} from[^;]+;/, 'const httpGet = globalThis.__creditUsageFixture.http; const httpPost = httpGet;')
    .replace(/import \{ useAuthStore \} from[^;]+;/, 'const useAuthStore = () => globalThis.__creditUsageFixture.auth;')
    .replace(/import \{ useBillingStore \} from[^;]+;/, 'const useBillingStore = () => globalThis.__creditUsageFixture.billing;');
  const code = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext } }).outputText;
  const module = await import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}#${Math.random()}`);
  setActivePinia(createPinia());
  const store = module.useCreditUsageStore();
  return { auth, billing, session, requests, store, dispose() { store.reset(); store.$dispose(); } };
}
const response = (general, bonus = 0) => ({ data: {
  asOf: '2026-10-29T00:00:00Z', refreshAt: '2026-10-29T00:01:00Z',
  account: { generalAvailable: general, bonusAvailable: bonus, buckets: [] },
  combinations: [{ context: { mediaType: 'image', model: 'a', sizeLabel: '2K', durationSec: null }, quote: 50, generalAvailable: general, bonusAvailable: bonus }],
} });
async function flush() { await nextTick(); await new Promise(resolve => setImmediate(resolve)); }

test('account switch discards the previous response even if it finishes last', async () => {
  const f = await fixture();
  try {
    f.auth.token = 'account-a'; f.auth.isLoggedIn = true; await flush();
    assert.equal(f.requests.length, 1);
    f.auth.token = 'account-b'; await flush();
    assert.equal(f.requests.length, 2);
    f.requests[1].resolve(response(20)); await flush();
    f.requests[0].resolve(response(900)); await flush();
    assert.equal(f.store.data.account.generalAvailable, 20);
    f.auth.isLoggedIn = false; await flush();
    assert.equal(f.store.data, null); assert.equal(f.store.ready, false);
  } finally { f.dispose(); }
});

test('refresh deduplicates, fails closed while pending and recovers after failure', async () => {
  const f = await fixture();
  try {
    f.auth.token = 'a'; f.auth.isLoggedIn = true; await flush();
    f.requests[0].resolve(response(100)); await flush(); assert.equal(f.store.ready, true);
    const first = f.store.refresh(), second = f.store.refresh();
    assert.equal(f.requests.length, 2); assert.equal(f.store.ready, false);
    f.requests[1].reject(new Error('offline')); await Promise.all([first, second]);
    assert.equal(f.store.ready, false); assert.equal(f.store.canPay('image', 'a', '2K'), false);
    const retry = f.store.refresh(); f.requests[2].resolve(response(100)); await retry;
    assert.equal(f.store.canPay('image', 'a', '2K'), true);
  } finally { f.dispose(); }
});

test('eligibility uses complete combinations and the whole image batch cost', async () => {
  const f = await fixture();
  try {
    f.auth.token = 'a'; f.auth.isLoggedIn = true; await flush();
    f.requests[0].resolve(response(10, 90)); await flush();
    assert.equal(f.store.canPay('image', 'a', '2K', undefined, 2), true);
    assert.equal(f.store.canPay('image', 'a', '2K', undefined, 3), false);
    assert.equal(f.store.canPay('image', 'a', '1K'), false);
    assert.equal(f.store.canPay('image', 'other'), false);
    assert.equal(f.store.canPay('video', 'a', '2K'), false);
  } finally { f.dispose(); }
});

test('a quote from the previous token cannot authorize the next account', async () => {
  const f = await fixture();
  try {
    f.auth.token = 'a'; f.auth.isLoggedIn = true; await flush();
    f.requests[0].resolve(response(100)); await flush();
    const quote = f.store.quote('image', { model: 'a', size: '2K' });
    const rejection = assert.rejects(quote, /登录状态已变化/);
    f.auth.token = 'b'; await flush();
    f.requests[1].resolve({ data: { canSubmit: true, quote: 50 } }); await rejection;
    f.requests[2].resolve(response(0)); await flush();
    assert.equal(f.store.canPay('image', 'a'), false);
  } finally { f.dispose(); }
});

test('duplicate quotes share one request and only valid responses survive within the current snapshot', async () => {
  const f = await fixture();
  try {
    f.auth.token = 'a'; f.auth.isLoggedIn = true; await flush();
    f.requests[0].resolve(response(100)); await flush();
    const image = () => f.store.quote('image', { model: 'a', size: '2K' });
    const first = image(), second = image();
    assert.equal(f.requests.length, 2);
    f.requests[1].resolve({ data: { quote: 50, canSubmit: true } });
    assert.equal((await first).quote, 50);
    assert.equal((await second).quote, 50);
    const hit = image();
    assert.equal(f.requests.length, 2);
    assert.equal((await hit).canSubmit, true);

    const refresh = f.store.refresh();
    assert.equal(f.store.ready, false);
    f.requests[2].resolve(response(0)); await refresh;
    const failed = image();
    assert.equal(f.requests.length, 4);
    f.requests[3].reject(new Error('offline'));
    await assert.rejects(failed, /offline/);
    const retry = image();
    f.requests[4].resolve({ data: { quote: 50, canSubmit: false } });
    assert.equal((await retry).canSubmit, false);
  } finally { f.dispose(); }
});

test('a session switch discards both the price preview and pending quotes for the same model', async () => {
  const f = await fixture();
  try {
    f.auth.token = 'a'; f.auth.isLoggedIn = true; await flush();
    f.requests[0].resolve(response(100)); await flush();
    const image = () => f.store.quote('image', { model: 'a', size: '2K' });
    const old = assert.rejects(image());
    f.session.value++;
    assert.equal(f.store.data, null);
    await flush();
    f.requests[2].resolve(response(0)); await flush();
    const current = image();
    f.requests[1].resolve({ data: { quote: 50, canSubmit: true } }); await old;
    f.requests[3].resolve({ data: { quote: 60, canSubmit: false } });
    assert.equal((await current).canSubmit, false);
    const cached = image();
    assert.equal(f.requests.length, 4);
    assert.equal((await cached).quote, 60);
    f.auth.token = 'b';
    await assert.rejects(image());
  } finally { f.dispose(); }
});

test('a cached price never carries a payment breakdown or transfers across sessions', async () => {
  const f = await fixture();
  try {
    const eligible = response(100);
    eligible.data.combinations[0].canSubmit = true;
    const image = () => f.store.quote('image', { model: 'a', size: '2K' });
    f.auth.token = 'a'; f.auth.isLoggedIn = true; await flush();
    f.requests[0].resolve(eligible); await flush();
    const first = image();
    f.requests[1].resolve({ data: { quote: 50, canSubmit: true, generalPayment: 50, bonusPayment: 0 } });
    await first;
    const refresh = f.store.refresh();
    const changed = response(0, 100);
    changed.data.combinations[0].canSubmit = true;
    f.requests[2].resolve(changed); await refresh;
    const hit = image();
    assert.equal(f.requests.length, 3);
    assert.deepEqual(await hit, { quote: 50, canSubmit: true });
    f.session.value++; await flush();
    f.requests[3].resolve(eligible); await flush();
    const next = image();
    assert.equal(f.requests.length, 5);
    f.requests[4].resolve({ data: { quote: 45, canSubmit: true } });
    assert.equal((await next).quote, 45);
  } finally { f.dispose(); }
});

test('saved unit prices are scoped to the account, region and exact options, and expired prices only preview', async t => {
  const entries = new Map();
  const storage = { getItem: key => entries.get(key), setItem: (key, value) => entries.set(key, value) };
  const spec = { model: 'a', resolution: '720p', duration: 4, ratio: '16:9', generate_audio: true };
  const start = Date.now();
  t.mock.timers.enable({ apis: ['Date'], now: start });
  async function open(userId, region = 'CN') {
    const f = await fixture({ userId, region, storage });
    t.after(f.dispose);
    f.auth.token = 'private-token'; f.auth.isLoggedIn = true; await flush();
    return f;
  }
  const first = await open('person');
  const snapshot = response(100);
  const row = snapshot.data.combinations[0];
  row.context = { mediaType: 'video', model: 'a', resolution: '720p', durationSec: 4 };
  row.canSubmit = true;
  first.requests[0].resolve(snapshot); await flush();
  const quote = first.store.quote('video', { ...spec, content: [{ text: 'private-prompt' }] });
  first.requests[1].resolve({ data: { quote: 50, canSubmit: true, bonusPayment: 50, message: 'private-message' } });
  await quote;
  assert.equal(entries.size, 1);
  assert.doesNotMatch(JSON.stringify([...entries]), /private-|canSubmit|Payment|Available|account|content/);
  for (const [user, region] of [['other', 'CN'], ['person', 'US']]) {
    const other = await open(user, region);
    assert.equal(other.store.estimatedUnitPrice('video', spec), null);
  }
  t.mock.timers.tick(600_001);
  const reopened = await open('person');
  assert.equal(reopened.store.estimatedUnitPrice('video', spec), 50);
  assert.equal(reopened.store.estimatedUnitPrice('video', { ...spec, generate_audio: false }), null);
  assert.equal(reopened.store.estimatedUnitPrice('video', { ...spec, ratio: '9:16' }), null);
  assert.equal(reopened.store.ready, false);
  reopened.requests[0].resolve(snapshot); await flush();
  const updated = reopened.store.quote('video', spec);
  assert.equal(reopened.requests.length, 2);
  reopened.requests[1].resolve({ data: { quote: 40, canSubmit: true } });
  assert.equal((await updated).quote, 40);
  const next = await open('person');
  assert.equal(next.store.estimatedUnitPrice('video', spec), 40);
});

test('invalid saved prices and storage write errors do not prevent live quoting', async () => {
  const storage = { getItem: () => '{broken', setItem() { throw new Error('quota'); } };
  const f = await fixture({ userId: 'person', storage });
  try {
    f.auth.token = 'a'; f.auth.isLoggedIn = true; await flush();
    assert.equal(f.store.estimatedUnitPrice('image', { model: 'a', resolution: '2K' }), null);
    f.requests[0].resolve(response(100)); await flush();
    const quote = f.store.quote('image', { model: 'a', size: '2K' });
    f.requests[1].resolve({ data: { quote: 50, canSubmit: true } });
    assert.equal((await quote).quote, 50);
  } finally { f.dispose(); }
});

test('model selection uses applicable credits rather than the price of a generation', async () => {
  const f = await fixture();
  try {
    f.auth.token = 'a'; f.auth.isLoggedIn = true; await flush();
    const snapshot = response(0, 20);
    snapshot.data.combinations.push({ ...snapshot.data.combinations[0], context: { mediaType: 'image', model: 'other', sizeLabel: '2K' }, bonusAvailable: 0 });
    f.requests[0].resolve(snapshot); await flush();
    assert.equal(f.store.canSelectModel('image', 'a'), true);
    assert.equal(f.store.canPay('image', 'a', '2K'), false);
    assert.equal(f.store.canSelectModel('image', 'other'), false);
    assert.equal(f.store.canSelectModel('video', 'a'), false);
    assert.equal(f.store.canSelectModel('image', 'missing'), false);
    const refresh = f.store.refresh();
    assert.equal(f.store.canSelectModel('image', 'a'), false);
    f.requests[1].reject(new Error('offline')); await refresh;
    assert.equal(f.store.canSelectModel('image', 'a'), false);
  } finally { f.dispose(); }
});

test('exhausted credits preserve only their declared model scope and exclude future buckets', async () => {
  const f = await fixture();
  try {
    f.auth.token = 'a'; f.auth.isLoggedIn = true; await flush();
    const snapshot = response(0);
    snapshot.data.combinations.push({ ...snapshot.data.combinations[0], context: { mediaType: 'image', model: 'other', sizeLabel: '2K' } });
    snapshot.data.account.buckets = [
      { bucket: { bucketId: 'bonus', remainAmount: 0, usageMode: 'RESTRICTED' }, rules: [snapshot.data.combinations[0].context] },
      { bucket: { bucketId: 'future', remainAmount: 100, usageMode: 'UNRESTRICTED', effectiveFrom: '2099-01-01T00:00:00Z' } },
    ];
    f.requests[0].resolve(snapshot); await flush();
    assert.equal(f.store.canSelectModel('image', 'a'), true);
    assert.equal(f.store.canSelectModel('image', 'other'), false);
    assert.equal(f.store.canPay('image', 'a', '2K'), false);
    f.auth.isLoggedIn = false; await flush();
    assert.equal(f.store.canSelectModel('image', 'a'), false);
  } finally { f.dispose(); }
});

test('expired and future buckets do not restrict model browsing at zero balance', async () => {
  const f = await fixture();
  try {
    f.auth.token = 'a'; f.auth.isLoggedIn = true; await flush();
    const snapshot = response(0);
    snapshot.data.account.buckets = [
      { bucket: { bucketId: 'expired', remainAmount: 0, usageMode: 'RESTRICTED', expireTime: '2026-10-28T00:00:00Z' }, rules: [] },
      { bucket: { bucketId: 'future', remainAmount: 100, usageMode: 'RESTRICTED', effectiveFrom: '2026-10-30T00:00:00Z' }, rules: [] },
    ];
    f.requests[0].resolve(snapshot); await flush();
    assert.equal(f.store.canSelectModel('image', 'a'), true);
    assert.equal(f.store.canSelectModel('image', 'missing'), false);
    assert.equal(f.store.canPay('image', 'a', '2K'), false);
  } finally { f.dispose(); }
});

for (const staleFails of [false, true]) {
  test(`balance changes queue a fresh snapshot after an in-flight ${staleFails ? 'failure' : 'success'}`, async () => {
    const f = await fixture();
    try {
      f.auth.token = 'a'; f.auth.isLoggedIn = true; await flush();
      f.billing.account = { totalAvailable: 50 }; await flush();
      f.billing.account = { totalAvailable: 100 }; await flush();
      assert.equal(f.requests.length, 1, 'coalesce balance changes while a request is pending');
      if (staleFails) f.requests[0].reject(new Error('obsolete failure'));
      else f.requests[0].resolve(response(0));
      await flush();
      assert.equal(f.store.ready, false, 'the obsolete snapshot must not authorize or block a selection');
      assert.equal(f.requests.length, 2, 'refresh immediately instead of waiting for the expiry timer');
      f.requests[1].resolve(response(100)); await flush();
      assert.equal(f.store.ready, true);
      assert.equal(f.store.canPay('image', 'a', '2K', undefined, 2), true);
    } finally { f.dispose(); }
  });
}

test('logout cancels a queued balance refresh', async () => {
  const f = await fixture();
  try {
    f.auth.token = 'a'; f.auth.isLoggedIn = true; await flush();
    f.billing.account = { totalAvailable: 100 }; await flush();
    f.auth.isLoggedIn = false; await flush();
    f.requests[0].resolve(response(100)); await flush();
    assert.equal(f.requests.length, 1);
    assert.equal(f.store.data, null);
    assert.equal(f.store.ready, false);
  } finally { f.dispose(); }
});

test('unchanged account refreshes do not keep invalidating an in-flight snapshot', async () => {
  const f = await fixture();
  try {
    f.billing.account = { totalAvailable: 100 }; await flush();
    f.auth.token = 'a'; f.auth.isLoggedIn = true; await flush();
    f.requests[0].resolve(response(100)); await flush();
    const pending = f.store.refresh();
    f.billing.account = { totalAvailable: 100 }; await flush();
    f.requests[1].resolve(response(100)); await pending; await flush();
    assert.equal(f.requests.length, 2);
    assert.equal(f.store.ready, true);
  } finally { f.dispose(); }
});

test('empty unrestricted history cannot widen a funded restricted grant model scope', async () => {
  const f = await fixture();
  try {
    f.auth.token = 'restricted-account'; f.auth.isLoggedIn = true; await flush();
    const mini = { platform: 'volc_ark', mediaType: 'video', model: 'doubao-seedance-2-0-mini', resolution: '720p', durationSec: 4, sizeLabel: null };
    const standard = { ...mini, model: 'doubao-seedance-2-0-standard' };
    const snapshot = { data: {
      asOf: '2026-11-10T00:00:00Z', refreshAt: '2026-11-10T00:01:00Z',
      account: { generalAvailable: 0, bonusAvailable: 1000, totalAvailable: 1000, buckets: [
        { bucket: { bucketId: 'old-general', creditClass: 'GENERAL', remainAmount: 0, usageMode: 'UNRESTRICTED' }, rules: [] },
        { bucket: { bucketId: 'restricted-grant', creditClass: 'BONUS', remainAmount: 1000, usageMode: 'RESTRICTED' }, rules: [mini] },
      ] },
      combinations: [
        { context: mini, quote: 199, generalAvailable: 0, bonusAvailable: 1000, canSubmit: true },
        { context: standard, quote: 560, generalAvailable: 0, bonusAvailable: 0, canSubmit: false },
      ],
    } };
    f.requests[0].resolve(snapshot); await flush();
    assert.equal(f.store.canSelectModel('video', mini.model), true);
    assert.equal(f.store.canPay('video', mini.model, '720p', 4), true);
    assert.equal(f.store.canSelectModel('video', standard.model), false);
    assert.equal(f.store.canPay('video', standard.model, '720p', 4), false);
  } finally { f.dispose(); }
});
