import { test, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { createPinia, setActivePinia } from 'pinia';
import { createScriptedPyWebViewBridge, frontendServer, loadFrontendModule, closeFrontendHarness } from './scripted-pywebview-bridge.mjs';

afterEach(closeFrontendHarness);
const storage = new Map();
globalThis.localStorage = {
  getItem: key => storage.get(key) ?? null,
  setItem: (key, value) => storage.set(key, value),
  removeItem: key => storage.delete(key),
};
const ok = body => ({ status: 200, ok: true, json: async () => ({ code: 200, ...body }) });
async function setup(entries = {}) {
  storage.clear();
  for (const [key, value] of Object.entries(entries)) storage.set(key, value);
  const bridge = createScriptedPyWebViewBridge({
    set_platform_config: Array.from({ length: 15 }, () => ({ resolve: { success: true } })),
    decrypt_credential: [{ resolve: JSON.stringify({ email: 'sample@example.org', password: 'fixture' }) }],
    encrypt_credential: [{ resolve: 'sealed' }],
    open_subscription_window: [{ resolve: true }],
    invalidate_us_subscription_windows: [{ resolve: true }],
  });
  setActivePinia(createPinia());
  const region = await loadFrontendModule('/src/region.ts');
  const { useAuthStore } = await loadFrontendModule('/src/stores/auth.ts');
  return { region, auth: useAuthStore(), bridge };
}

test('default test server ignores inherited developer API settings', async t => {
  const previous = process.env.VITE_APP_API_BASE_URL;
  t.after(() => {
    if (previous === undefined) delete process.env.VITE_APP_API_BASE_URL;
    else process.env.VITE_APP_API_BASE_URL = previous;
  });
  process.env.VITE_APP_API_BASE_URL = 'https://developer.invalid/api';
  const { region } = await setup();
  assert.equal(region.apiBase(), 'http://127.0.0.1:8081');
});

test('CN migration keeps legacy sessions until logout or 401 and remembers new sessions', async () => {
  const cn = 'https://cn.forfunerai.com/api';
  const old = 'https://ffnapp.forfunerai.com';
  await frontendServer(cn);
  const { region, auth } = await setup({ 'gam:auth:token': 'old', 'gam:auth:credentials': 'sealed' });
  const urls = [];
  globalThis.fetch = async url => {
    urls.push(url);
    return urls.length === 1 ? ok({ code: 401 }) : ok({ token: 'new', user: { userId: '7' } });
  };
  assert.equal(region.apiBase(), old);
  await auth.init();
  assert.equal(urls[0], old + '/getInfo');
  assert.equal(urls[1], cn + '/login');
  assert.equal(auth.token, 'new');
  assert.equal(storage.get('gam:auth:issuer'), cn);
  assert.equal(region.apiBase(), cn);
  await auth.logout();
  assert.equal(region.apiBase(), cn);
  assert.equal(storage.has('gam:auth:issuer'), false);
  storage.set('gam:auth:token', 'stale');
  assert.equal(region.apiBase(), cn);
});

// v1.0.4 and v1.0.5 both use these three storage keys and set_platform_config(base_url, token).
for (const scenario of ['valid', 'expired', 'offline', 'signed-out']) {
  test('legacy profile ' + scenario, async () => {
    const { auth, region } = await setup({
      'gam:auth:token': 'old',
      'gam:auth:credentials': 'sealed',
      ...(scenario === 'signed-out' ? { 'gam:auth:logged-out': '1' } : {}),
    });
    const urls = [];
    globalThis.fetch = async url => {
      urls.push(url);
      if (scenario === 'offline') throw Error('offline');
      if (scenario === 'expired' && urls.length === 1) return ok({ code: 401 });
      return ok({ token: 'fresh', user: { userId: '7' } });
    };
    await auth.init();
    await region.discoverRegion();
    assert.equal(region.initialRegion(localStorage).region, 'CN');
    assert.equal(urls.some(url => /us\.forfunerai|region\.forfunerai/.test(url)), false);
    assert.equal(auth.token, scenario === 'signed-out' ? null : scenario === 'expired' ? 'fresh' : 'old');
    if (scenario === 'signed-out') assert.deepEqual(urls, []);
    if (scenario === 'offline') assert.equal(auth.status, 'unknown');
    if (scenario === 'valid' || scenario === 'expired') assert.equal(auth.isLoggedIn, true);
  });
}

test('guest discovery is anonymous and late results cannot override selection', async () => {
  const { region, auth } = await setup();
  const calls = [];
  let resolve;
  globalThis.fetch = (url, opts) => new Promise(done => { calls.push({ url, opts }); resolve = done; });
  await auth.init();
  assert.equal(calls.length, 0);
  const pending = region.discoverRegion();
  assert.equal(calls[0].opts.credentials, 'omit');
  assert.equal(calls[0].opts.redirect, 'error');
  assert.equal(calls[0].opts.headers, undefined);
  region.rememberRegion('CN');
  resolve(ok({ region: 'US' }));
  await pending;
  assert.equal(region.currentRegion.value, 'CN');
});

test('invalid recommendation, network failure, then US suggestion without a label suffix', async t => {
  const { region } = await setup();
  globalThis.window.performance = globalThis.performance;
  const mount = await createViewMount((await loadFrontendModule('/src/locales/en.ts')).default);
  const selector = await mount('components/RegionSelector');
  t.after(() => selector.unmount());
  for (const data of [null, { region: 'https://invalid.example' }, { region: 'CNX' }]) {
    globalThis.fetch = async () => ok(data);
    await region.discoverRegion();
    assert.equal(region.currentRegion.value, 'CN');
  }
  globalThis.fetch = async () => { throw Error('offline'); };
  await region.discoverRegion();
  globalThis.fetch = async () => ok({ region: 'US' });
  await region.discoverRegion();
  assert.equal(region.currentRegion.value, 'US');
  assert.deepEqual(selector._instance.setupState.options, [
    { value: 'CN', label: 'Mainland China' },
    { value: 'US', label: 'International' },
  ]);
});

test('US session keeps its own keys and blocks checkout when the flag is missing', async () => {
  const { auth, region, bridge } = await setup();
  region.rememberRegion('US');
  const calls = [];
  globalThis.fetch = async url => { calls.push(url); return ok({ token: 'sample', user: { userId: '7' } }); };
  await auth.login('sample@example.org', 'fixture', true);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(calls[0], 'https://us.forfunerai.com/api/login');
  assert.equal(calls.every(url => url.startsWith('https://us.forfunerai.com/api/')), true);
  assert.equal(region.initialRegion(localStorage).region, 'US');
  assert.equal([...storage.keys()].some(key => key.startsWith('gam:auth:')), false);
  assert.deepEqual(bridge.calls.filter(c => c.method === 'set_platform_config').at(-1).args,
    ['https://us.forfunerai.com/api', 'sample', '7']);
  const page = await loadFrontendModule('/src/composables/useSubscriptionPage.ts');
  await assert.rejects(page.openSubscriptionPage(), /unavailable/);
  await auth.logout();
  assert.equal(storage.get('gam:us:v1:auth:logged-out'), '1');
  assert.equal(storage.get('gam:us:v1:auth:credentials'), 'sealed');
});

const usCheckout = 'https://us.forfunerai.com/subscription/index.html';
const usConfig = { url: usCheckout, purchaseEnabled: true };
const windowCalls = bridge => bridge.calls.filter(c => c.method === 'open_subscription_window');
const invalidations = bridge => bridge.calls.filter(c => c.method === 'invalidate_us_subscription_windows');

test('CN menu stays available without a flag check and ignores the US gate', async () => {
  const { bridge, auth } = await setup({ 'gam:auth:token': 'cn', 'gam:locale': 'zh-CN' });
  globalThis.fetch = async () => ok({ user: { userId: '7' } });
  await auth.init();
  const page = await loadFrontendModule('/src/composables/useSubscriptionPage.ts');
  const { canPurchase, refreshAvailability } = page.useSubscriptionAvailability();
  let count = 0;
  globalThis.fetch = async () => {
    count++;
    return ok({ url: 'https://cn.forfunerai.com/subscription/', purchaseEnabled: false });
  };
  await refreshAvailability();
  assert.equal(canPurchase.value, true);
  assert.equal(count, 0);
  await page.openSubscriptionPage();
  assert.equal(count, 1);
  assert.deepEqual(windowCalls(bridge)[0].args, ['https://cn.forfunerai.com/subscription/?lang=zh#token=cn']);
});

test('US checkout checks availability twice and opens the isolated English page with a fragment token', async () => {
  const { auth, bridge } = await setup({ 'gam:us:v1:auth:token': 'us+token&value', 'gam:locale': 'zh-CN' });
  globalThis.fetch = async () => ok({ user: { userId: '7' } });
  await auth.init();
  const page = await loadFrontendModule('/src/composables/useSubscriptionPage.ts');
  const { canPurchase, refreshAvailability } = page.useSubscriptionAvailability();
  const requests = [];
  globalThis.fetch = async (url, init) => {
    requests.push([url, init.cache, init.redirect, init.headers.get('Authorization')]);
    return ok(usConfig);
  };
  assert.equal(canPurchase.value, false);
  await refreshAvailability();
  assert.equal(canPurchase.value, true);
  assert.deepEqual(windowCalls(bridge), []);
  await page.openSubscriptionPage();
  assert.deepEqual(requests, Array(2).fill([
    'https://us.forfunerai.com/api/app/config/subscription-page-url', 'no-store', 'error', 'Bearer us+token&value',
  ]));
  assert.deepEqual(windowCalls(bridge), [{
    method: 'open_subscription_window',
    args: [usCheckout + '?lang=en&desktop=1#token=us%2Btoken%26value'],
  }]);
});

for (const expiredAt of ['menu', 'click']) {
  test('US checkout uses the authenticated replay after silent recovery at ' + expiredAt, async () => {
    const { auth, bridge } = await setup({
      'gam:us:v1:auth:token': 'old',
      'gam:us:v1:auth:credentials': 'sealed',
    });
    globalThis.fetch = async () => ok({ user: { userId: '7' } });
    await auth.init();
    const page = await loadFrontendModule('/src/composables/useSubscriptionPage.ts');
    const { canPurchase, refreshAvailability } = page.useSubscriptionAvailability();
    const requests = [];
    globalThis.fetch = async (url, init) => {
      if (url.endsWith('/login')) return ok({ token: 'fresh+token&value' });
      requests.push(init.headers.get('Authorization'));
      return requests.length === (expiredAt === 'menu' ? 1 : 2) ? ok({ code: 401 }) : ok(usConfig);
    };
    await refreshAvailability();
    assert.equal(canPurchase.value, true);
    await page.openSubscriptionPage();
    assert.deepEqual(requests, [
      'Bearer old', expiredAt === 'menu' ? 'Bearer fresh+token&value' : 'Bearer old', 'Bearer fresh+token&value',
    ]);
    assert.deepEqual(windowCalls(bridge)[0].args, [usCheckout + '?lang=en&desktop=1#token=fresh%2Btoken%26value']);
    assert.deepEqual(invalidations(bridge), []);
  });
}

test('a token replaced during the authenticated replay cannot open US checkout', async t => {
  const { bridge } = await setup({
    'gam:us:v1:auth:token': 'old',
    'gam:us:v1:auth:credentials': 'sealed',
  });
  const page = await loadFrontendModule('/src/composables/useSubscriptionPage.ts');
  const replay = Promise.withResolvers();
  let count = 0;
  globalThis.fetch = async url => {
    if (url.endsWith('/login')) return ok({ token: 'fresh' });
    return ++count === 1 ? ok({ code: 401 }) : replay.promise;
  };
  const opening = page.openSubscriptionPage();
  await t.waitFor(() => assert.equal(count, 2));
  storage.set('gam:us:v1:auth:token', 'different');
  replay.resolve(ok(usConfig));
  await assert.rejects(opening, /Session changed/);
  assert.deepEqual(windowCalls(bridge), []);
});

for (const change of ['logout', 'account switch', 'region switch']) {
  test('US windows survive silent recovery and are invalidated on ' + change, async () => {
    const { auth, region, bridge } = await setup({
      'gam:us:v1:auth:token': 'old',
      'gam:us:v1:auth:credentials': 'sealed',
    });
    const page = await loadFrontendModule('/src/composables/useSubscriptionPage.ts');
    globalThis.fetch = async () => ok(usConfig);
    await page.openSubscriptionPage();
    globalThis.fetch = async () => ok({ token: 'fresh', user: { userId: '7' } });
    assert.equal(await auth.silentRelogin(), true);
    assert.deepEqual(invalidations(bridge), []);
    if (change === 'logout') await auth.logout();
    if (change === 'account switch') await auth.login('other@example.org', 'fixture');
    if (change === 'region switch') region.rememberRegion('CN');
    assert.deepEqual(invalidations(bridge).map(call => call.args), [[]]);
  });
}

test('a late US window is retired before the next session opens one', async t => {
  const { auth } = await setup({ 'gam:us:v1:auth:token': 'old' });
  const late = Promise.withResolvers();
  const bridge = createScriptedPyWebViewBridge({
    set_platform_config: Array.from({ length: 6 }, () => ({ resolve: { success: true } })),
    open_subscription_window: [{ resolve: () => late.promise }, { resolve: true }],
    invalidate_us_subscription_windows: [{ resolve: true }, { resolve: true }],
  });
  const page = await loadFrontendModule('/src/composables/useSubscriptionPage.ts');
  globalThis.fetch = async () => ok({ ...usConfig, user: { userId: '8' }, token: 'new' });
  const oldWindow = page.openSubscriptionPage();
  await t.waitFor(() => assert.equal(windowCalls(bridge).length, 1));
  await auth.logout();
  assert.equal(invalidations(bridge).length, 1);
  await auth.login('other@example.org', 'fixture');
  const newWindow = page.openSubscriptionPage();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(windowCalls(bridge).length, 1);
  late.resolve(true);
  await assert.rejects(oldWindow, /Session changed/);
  await newWindow;
  assert.deepEqual(bridge.calls.filter(c => c.method.includes('subscription_window')).map(c => c.method), [
    'open_subscription_window', 'invalidate_us_subscription_windows',
    'invalidate_us_subscription_windows', 'open_subscription_window',
  ]);
  assert.deepEqual(windowCalls(bridge)[1].args, [usCheckout + '?lang=en&desktop=1#token=new']);
});

test('a US checkout queued behind an old window must still belong to the current session', async () => {
  const { auth } = await setup({ 'gam:us:v1:auth:token': 'old' });
  const cleanup = Promise.withResolvers();
  const bridge = createScriptedPyWebViewBridge({
    set_platform_config: Array.from({ length: 8 }, () => ({ resolve: { success: true } })),
    open_subscription_window: [{ resolve: true }],
    invalidate_us_subscription_windows: [{ resolve: () => cleanup.promise }],
  });
  const page = await loadFrontendModule('/src/composables/useSubscriptionPage.ts');
  globalThis.fetch = async () => ok({ ...usConfig, user: { userId: '8' }, token: 'new' });
  await page.openSubscriptionPage();
  await auth.logout();
  await auth.login('other@example.org', 'fixture');
  const queued = page.openSubscriptionPage();
  await new Promise(resolve => setImmediate(resolve));
  await auth.logout();
  cleanup.resolve(true);
  await assert.rejects(queued, /Session changed/);
  await auth.login('other@example.org', 'fixture');
  assert.equal(windowCalls(bridge).length, 1);
  assert.equal(invalidations(bridge).length, 1);
});

test('US logout still works with a legacy bridge that only opens subscription windows', async () => {
  const { auth, bridge } = await setup({ 'gam:us:v1:auth:token': 'old' });
  const page = await loadFrontendModule('/src/composables/useSubscriptionPage.ts');
  bridge.window.pywebview.api = {
    get_app_version: async () => '1.0.5',
    open_subscription_window: async () => true,
    set_platform_config: async () => ({ success: true }),
  };
  globalThis.fetch = async () => ok(usConfig);
  await page.openSubscriptionPage();
  await auth.logout();
  assert.equal(auth.token, null);
});

test('US checkout requires top-level boolean true and the exact same-region HTTPS endpoint', async () => {
  const { bridge } = await setup({ 'gam:us:v1:auth:token': 'us' });
  const page = await loadFrontendModule('/src/composables/useSubscriptionPage.ts');
  const { canPurchase, refreshAvailability } = page.useSubscriptionAvailability();
  const denied = [
    { data: usConfig }, { purchaseEnabled: true }, { url: usCheckout },
    ...[null, 1, false, 'true'].map(purchaseEnabled => ({ ...usConfig, purchaseEnabled })),
    ...[
      'https://cn.forfunerai.com/subscription/index.html',
      'https://www.forfunerai.com/subscription/index.html',
      'https://ffnapp.forfunerai.com/subscription/index.html',
      'https://us.forfunerai.com.invalid.example/subscription/index.html',
      'https://user@us.forfunerai.com/subscription/index.html',
      'http://us.forfunerai.com/subscription/index.html',
      'https://us.forfunerai.com/subscription/',
      usCheckout + '?redirect=elsewhere', usCheckout + '#token=other',
    ].map(url => ({ ...usConfig, url })),
  ];
  for (const config of denied) {
    globalThis.fetch = async () => ok(config);
    await refreshAvailability();
    assert.equal(canPurchase.value, false);
    await assert.rejects(page.openSubscriptionPage(), /unavailable/);
  }
  assert.deepEqual(windowCalls(bridge), []);
});

test('late US availability cannot override a closed gate or authorize a subsequent click', async () => {
  const { bridge } = await setup({ 'gam:us:v1:auth:token': 'us' });
  const page = await loadFrontendModule('/src/composables/useSubscriptionPage.ts');
  const { canPurchase, checking, refreshAvailability } = page.useSubscriptionAvailability();
  let finish;
  globalThis.fetch = () => new Promise(resolve => { finish = resolve; });
  const slow = refreshAvailability();
  assert.equal(checking.value, true);
  globalThis.fetch = async () => ok({ ...usConfig, purchaseEnabled: false });
  await refreshAvailability();
  finish(ok(usConfig));
  await slow;
  assert.equal(checking.value, false);
  assert.equal(canPurchase.value, false);
  globalThis.fetch = async () => ok(usConfig);
  await refreshAvailability();
  assert.equal(canPurchase.value, true);
  globalThis.fetch = async () => ok({ ...usConfig, purchaseEnabled: false });
  await assert.rejects(page.openSubscriptionPage(), /unavailable/);
  globalThis.fetch = async () => { throw Error('offline'); };
  await refreshAvailability();
  assert.equal(canPurchase.value, false);
  assert.deepEqual(windowCalls(bridge), []);
});

for (const change of ['logout', 'account switch', 'region switch and return', 'token replacement']) {
  test('late US checkout is discarded after ' + change, async () => {
    const { auth, region, bridge } = await setup({ 'gam:us:v1:auth:token': 'old-us' });
    const page = await loadFrontendModule('/src/composables/useSubscriptionPage.ts');
    const { canPurchase, refreshAvailability } = page.useSubscriptionAvailability();
    const pending = [];
    globalThis.fetch = () => new Promise(resolve => pending.push(resolve));
    const availability = refreshAvailability();
    const checkout = page.openSubscriptionPage();
    globalThis.fetch = async () => ok({ token: 'new-us', user: { userId: '8' } });
    if (change === 'logout') await auth.logout();
    if (change === 'account switch') await auth.login('new@example.org', 'fixture');
    if (change === 'region switch and return') {
      region.rememberRegion('CN');
      region.rememberRegion('US');
    }
    if (change === 'token replacement') storage.set('gam:us:v1:auth:token', 'different');
    for (const finish of pending) finish(ok(usConfig));
    await assert.rejects(checkout, /Session changed/);
    await availability;
    assert.equal(canPurchase.value, false);
    assert.deepEqual(windowCalls(bridge), []);
    assert.deepEqual(invalidations(bridge), []);
  });
}

test('conflicting tokens stop recovery', async () => {
  const { auth, region } = await setup({ 'gam:auth:token': 'cn', 'gam:us:v1:auth:token': 'us' });
  await auth.init();
  assert.equal(region.conflict.value, true);
  assert.equal(auth.token, null);
  region.rememberRegion('US');
  assert.equal(storage.has('gam:auth:token'), false);
  assert.equal(storage.has('gam:us:v1:auth:token'), false);
});

for (const code of [200, 401]) {
  test('stale ' + code + ' cannot affect an independent account', async () => {
    const { auth, region } = await setup({ 'gam:auth:token': 'old' });
    const http = await loadFrontendModule('/src/api/http.ts');
    let finish;
    globalThis.fetch = () => new Promise(resolve => { finish = resolve; });
    const old = http.httpGet('/app/credit/v2/account');
    auth.toGuest(false);
    region.rememberRegion('US');
    http.setToken('new');
    finish(ok({ code }));
    await assert.rejects(old, /Session changed/);
    assert.equal(http.getToken(), 'new');
  });
}

test('do not send a subscription token to a foreign URL', async () => {
  const { bridge } = await setup({ 'gam:auth:token': 'old' });
  const page = await loadFrontendModule('/src/composables/useSubscriptionPage.ts');
  for (const url of ['https://us.forfunerai.com/subscription/index.html', 'https://invalid.example/subscription/', 'http://cn.forfunerai.com/subscription/']) {
    globalThis.fetch = async () => ok({ url });
    await assert.rejects(page.openSubscriptionPage(), /Untrusted/);
  }
  assert.equal(bridge.calls.some(c => c.method === 'open_subscription_window'), false);
});

test('anonymous detection respects timeout, invalid JSON and CN success', async t => {
  const { region } = await setup();
  t.mock.timers.enable({ apis: ['setTimeout'] });
  globalThis.fetch = (_, { signal }) => new Promise((_, reject) => {
    signal.addEventListener('abort', () => reject(Error('timeout')));
  });
  const pending = region.discoverRegion();
  t.mock.timers.tick(2001);
  await pending;
  assert.equal(region.recommended.value, null);
  globalThis.fetch = async () => ({ ok: true, json: () => JSON.parse('{') });
  await region.discoverRegion();
  assert.equal(region.recommended.value, null);
  globalThis.fetch = async () => ok({ region: 'CN' });
  await region.discoverRegion();
  assert.equal(region.recommended.value, 'CN');
});

test('same email and ID, independent credits, membership, reset and logout', async t => {
  const { region, auth } = await setup({ 'gam:locale': 'en', 'gam:auth:logged-out': '1' });
  const { useBillingStore } = await loadFrontendModule('/src/stores/billing.ts');
  const billing = useBillingStore();
  const account = 'user@example.org';
  globalThis.fetch = async url => {
    const us = url.startsWith('https://us.forfunerai.com/api/');
    return ok({ token: us ? 'us' : 'cn', user: { userId: '7', email: account },
      data: { totalAvailable: us ? 4 : 10, buckets: [], hasSubscription: !us } });
  };
  await auth.login(account, 'fixture', true);
  await billing.refreshAll();
  assert.equal(billing.totalAvailable, 10);
  assert.equal(billing.subscriptionStatus.hasSubscription, true);
  await auth.logout();
  assert.equal(billing.totalAvailable, null);
  assert.equal(billing.subscriptionStatus, null);
  region.rememberRegion('US');
  await auth.login(account, 'fixture', true);
  await billing.refreshAll();
  assert.equal(billing.totalAvailable, 4);
  assert.equal(billing.subscriptionStatus.hasSubscription, false);
  await region.discoverRegion();
  assert.equal(region.currentRegion.value, 'US');
  auth.afterPasswordReset();
  // Finish the guest sync before teardown so retries cannot reach the next test's bridge.
  await t.waitFor(() => assert.equal(region.platformReady.value, undefined));
  assert.equal(storage.has('gam:us:v1:auth:credentials'), false);
  assert.equal(storage.get('gam:auth:credentials'), 'sealed');
  assert.equal(storage.get('gam:locale'), 'en');
});

test('pending subscription and decrypted prefill are discarded on switch', async () => {
  const { auth, region, bridge } = await setup({ 'gam:auth:token': 'cn', 'gam:auth:credentials': 'sealed' });
  const page = await loadFrontendModule('/src/composables/useSubscriptionPage.ts');
  const vault = await loadFrontendModule('/src/api/credentialVault.ts');
  let respond;
  globalThis.fetch = () => new Promise(resolve => { respond = resolve; });
  const checkout = page.openSubscriptionPage();
  const prefill = vault.loadCredentials();
  auth.toGuest(false);
  region.rememberRegion('US');
  respond(ok({ url: 'https://ffnapp.forfunerai.com/subscription/index.html' }));
  assert.equal(await prefill, null);
  await assert.rejects(checkout, /Session changed/);
  assert.equal(bridge.calls.some(c => c.method === 'open_subscription_window'), false);
});

async function createViewMount(en = {}) {
  const { createRenderer, ssrContextKey } = await import('vue');
  const { createI18n } = await import('vue-i18n');
  const { createRouter, createMemoryHistory } = await import('vue-router');
  const { getActivePinia } = await import('pinia');
  const pinia = getActivePinia();
  const renderer = createRenderer({
    createElement: () => ({}), createText: () => ({}), createComment: () => ({}),
    insert() {}, remove() {}, setText() {}, setElementText() {}, patchProp() {},
    parentNode: () => null, nextSibling: () => null,
  });
  const router = createRouter({ history: createMemoryHistory(), routes: [{path:'/', component:{}}] });
  await router.push('/');
  return async file => {
    const { default: view } = await loadFrontendModule('/src/' + file + '.vue');
    const app = renderer.createApp({ ...view, render: () => null });
    app.use(pinia).use(router).use(createI18n({ legacy:false, locale:'en', messages:{ en } }));
    app.provide(ssrContextKey, { modules:new Set() });
    app.mount({});
    return app;
  };
}

async function mountKeySettings(t, saved, script = {}) {
  await setup({ 'gam:region:v1': 'US' });
  const mount = await createViewMount((await loadFrontendModule('/src/locales/en.ts')).default);
  const { calls } = createScriptedPyWebViewBridge({
    seedance_get_settings: [{ resolve: saved }],
    get_config: [{ resolve: { seedance: saved } }],
    seedream_get_settings: [{ resolve: { success: true, settings: {} } }],
    storage_get_settings: [{ resolve: { success: true, settings: { cache_dir: 'cache', project_dir: 'project' } } }],
    ...script,
  });
  globalThis.window.performance = globalThis.performance;
  const app = await mount('views/SeedanceSettings');
  t.after(() => app.unmount());
  const state = app._instance.setupState;
  await t.waitFor(() => assert.equal(state.initialLoadComplete, true));
  return { state, calls };
}

test('an international guest starts with BytePlus and tests only the selected provider, even before saving', async t => {
  const pending = Promise.withResolvers();
  const { state, calls } = await mountKeySettings(t, { api_key_configured: false }, {
    seedance_test_connection: [{ resolve: () => pending.promise }, { resolve: { success: true } }],
  });
  assert.equal(state.draft.api_key_provider, 'byteplus');
  assert.deepEqual(state.providerOptions, [
    { value: 'volcengine', label: 'Volcengine Ark (Mainland China)' },
    { value: 'byteplus', label: 'BytePlus ModelArk (International)' },
  ]);
  assert.equal(state.seedanceModelOptions[0].label, 'Dreamina Seedance 2.0');
  assert.equal(state.seedreamModelOptions.find(option => option.value === 'pro').label, 'Dola Seedream 5.0 Pro');
  state.apiKey = 'draft-intl';
  const check = state.testConnection();
  state.draft.api_key_provider = 'volcengine';
  assert.equal(state.apiKey, '');
  assert.equal(state.seedanceModelOptions[0].label, 'Seedance2.0');
  pending.resolve({ success: true });
  await check;
  assert.equal(state.connectionResult, '');
  await state.testConnection();
  assert.ok(state.connectionResult);
  state.draft.api_key_provider = 'byteplus';
  assert.equal(state.connectionResult, '');
  assert.deepEqual(calls.filter(c => c.method === 'seedance_test_connection').map(c => c.args),
    [['draft-intl', 'byteplus'], ['', 'volcengine']]);
  assert.ok(!calls.some(c => c.method.includes('save')));
});

test('a legacy key stays on Volcengine in the international region and another provider can be saved and cleared', async t => {
  const both = { api_key_configured: true, api_key_provider: 'byteplus', configured_providers: ['volcengine', 'byteplus'] };
  const { state, calls } = await mountKeySettings(t, { api_key_configured: true }, {
    save_config: [{ resolve: true }],
    seedance_save_settings: [
      { resolve: { success: true, settings: both } },
      { resolve: { success: true, settings: { ...both, api_key_configured: false, configured_providers: ['volcengine'] } } },
    ],
    seedream_save_settings: [{ resolve: { success: true, settings: {} } }],
  });
  assert.equal(state.draft.api_key_provider, 'volcengine');
  assert.equal(state.providerConfigured, true);
  state.draft.api_key_provider = 'byteplus';
  assert.equal(state.providerConfigured, false);
  assert.equal(state.hasUnsavedChanges, true);
  state.apiKey = 'draft-intl';
  assert.equal(await state.save(), true);
  assert.equal(state.providerConfigured, true);
  assert.equal(state.configStore.config.seedance.api_key_provider, 'byteplus');
  assert.equal(state.apiKey, '');
  await state.clearKey();
  assert.equal(state.providerConfigured, false);
  state.draft.api_key_provider = 'volcengine';
  assert.equal(state.providerConfigured, true);
  const [saved, cleared] = calls.filter(c => c.method === 'seedance_save_settings').map(c => c.args[0]);
  assert.equal(saved.api_key_provider, 'byteplus');
  assert.equal(saved.api_key, 'draft-intl');
  assert.deepEqual(cleared, { api_key_provider: 'byteplus', api_key: null });
});

test('switching to a stored key with a storage change sends only the provider in one transaction', async t => {
  const saved = { api_key_configured: true, api_key_provider: 'volcengine', configured_providers: ['volcengine', 'byteplus'] };
  const { state, calls } = await mountKeySettings(t, saved, {
    storage_save_settings: [{ resolve: { success: true, migration_required: false } }],
    seedance_get_settings: [{ resolve: saved }, { resolve: { ...saved, api_key_provider: 'byteplus' } }],
  });
  assert.equal(state.draft.api_key_provider, 'volcengine');
  state.draft.api_key_provider = 'byteplus';
  assert.equal(state.providerConfigured, true);
  state.apiKey = '  ';
  state.storageDraft.project_dir = './project';
  assert.equal(await state.save(), true);
  const update = calls.find(c => c.method === 'storage_save_settings').args[0].seedance;
  assert.equal(update.api_key_provider, 'byteplus');
  assert.equal('api_key' in update || 'configured_providers' in update || 'api_key_configured' in update, false);
  assert.ok(!calls.some(c => c.method === 'seedance_save_settings'));
  assert.equal(state.configStore.config.seedance.api_key_provider, 'byteplus');
});

for (const kind of ['image', 'video']) {
  test(`recent ${kind} history refreshes after account sync and ignores a late guest list`, async t => {
    const { auth, bridge } = await setup({ 'gam:auth:token': 'fixture' });
    await t.waitFor(() => assert.ok(bridge.calls.some(c => c.method === 'set_platform_config')));
    const sync = Promise.withResolvers();
    const guest = Promise.withResolvers();
    const method = kind === 'image' ? 'seedream_list_batches' : 'seedance_list_tasks';
    const key = kind === 'image' ? 'batches' : 'tasks';
    const item = {
      local_id: 'saved', source: 'forfuner-ai', request: { prompt: 'test', source: 'forfuner-ai' }, created_at: '2026-01-01',
    };
    const downloaded = { id: 'a'.repeat(32), kind, generated_id: item.local_id, imported_at: item.created_at };
    const later = { id: 'b'.repeat(32), kind, generated_id: 'later', imported_at: '2026-01-02' };
    const local = { local_id: 'local', request: { prompt: 'local', source: 'api-key' }, created_at: '2026-01-03' };
    const { calls } = createScriptedPyWebViewBridge({
      set_platform_config: [{ resolve: () => sync.promise }, { resolve: { success: true } }, { resolve: { success: true } }],
      source_media_list: [{ resolve: [downloaded] }, { resolve: [downloaded, later] }],
      [method]: [
        { resolve: () => guest.promise },
        { resolve: { success: true, [key]: [item] } },
        { resolve: { success: true, [key]: [local] } },
      ],
    });
    globalThis.fetch = async () => ok({ user: { userId: '7' } });
    const { useAICreationStore } = await loadFrontendModule('/src/stores/aiCreation.ts');
    useAICreationStore().setRecentFilter(kind);
    const mount = await createViewMount();
    const app = await mount('components/ai-creation/RecentGenerations');
    t.after(() => app.unmount());
    const state = app._instance.setupState;
    await auth.init();
    assert.equal(calls.filter(c => c.method === method).length, 1);
    await t.waitFor(() => assert.equal(state.visibleItems[0]?.item?.id, downloaded.id));
    sync.resolve({ success: true });
    await t.waitFor(() => assert.equal(state.visibleItems[0]?.kind, kind));
    guest.resolve({ success: true, [key]: [] });
    await t.waitFor(() => assert.equal(state.loading, false));
    assert.equal(state.visibleItems.length, 1);
    assert.equal(state.visibleItems[0].group.items[0].local_id, 'saved');
    assert.equal(calls.filter(c => c.method === 'source_media_list').length, 1);

    auth.toGuest(false);
    await t.waitFor(() => assert.deepEqual(
      state.visibleItems.map(entry => entry.item?.id ?? entry.group.items[0].local_id),
      [local.local_id, later.id, downloaded.id],
    ));
  });
}

test('authentication views share a selector and changing region invalidates old captcha submissions', async () => {
  const { region, auth } = await setup({ 'gam:region:v1': 'CN' });
  const mount = await createViewMount();
  const requests = [];
  globalThis.fetch = async url => { requests.push(url); return ok({ uuid: 'cn-code', captchaEnabled: true }); };
  const selector = await mount('components/RegionSelector');
  const register = await mount('views/Register');
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(register._instance.setupState.captchaUuid, 'cn-code');
  selector._instance.setupState.choose('US');
  await register._instance.setupState.onSendEmailCode();
  assert.equal(requests.length, 1);
  register.unmount();
  const reset = await mount('views/ForgotPassword');
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(requests.at(-1), 'https://us.forfunerai.com/api/captchaImage');
  assert.equal(reset._instance.setupState.form.emailCode, '');
  reset.unmount();
  const login = await mount('views/Login');
  auth.token = 'test';
  selector._instance.setupState.choose({ target: { value:'CN' } });
  assert.equal(region.initialRegion(localStorage).region, 'US');
  login.unmount();
  selector.unmount();
});

test('delayed bridge sync serializes logout ahead of next identity', async t => {
  const { region, auth, bridge } = await setup({ 'gam:auth:token': 'cn' });
  await t.waitFor(() => assert.ok(bridge.calls.some(c => c.method === 'set_platform_config')));
  const pending = Promise.withResolvers();
  const { calls } = createScriptedPyWebViewBridge({
    set_platform_config: [
      { resolve: () => pending.promise },
      ...Array.from({ length: 10 }, () => ({ resolve: { success: true } })),
    ],
  });
  const syncCalls = () => calls.filter(c => c.method === 'set_platform_config').map(c => c.args);
  globalThis.fetch = async () => ok({ user: { userId: '7' }, token: 'us' });
  await auth.init();
  await t.waitFor(() => assert.equal(syncCalls()[0]?.[1], 'cn'));
  await auth.logout();
  region.rememberRegion('US');
  await auth.login('sample@example.org', 'fixture');
  assert.equal(syncCalls().length, 1);
  assert.equal(region.platformReady.value, false);
  pending.resolve({ success: true });
  await t.waitFor(() => assert.equal(region.platformReady.value, true));
  const sync = syncCalls();
  assert.equal(sync[0][1], 'cn');
  assert.equal(sync[1][1], null);
  assert.deepEqual(sync.at(-1), ['https://us.forfunerai.com/api', 'us', '7']);
  assert.equal(sync.every(([base, token]) => !token || base.includes('us.forfunerai.com') === (token === 'us')), true);
  assert.equal(region.platformReady.value, true);
});
