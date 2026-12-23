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

test('invalid recommendation, network failure, then US suggestion', async () => {
  const { region } = await setup();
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
});

test('US session never populates old keys or opens checkout, survives restart', async () => {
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

test('same email and ID, independent credits, membership, reset and logout', async () => {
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

test('authentication views share a selector and changing region invalidates old captcha submissions', async () => {
  const { region, auth } = await setup({ 'gam:region:v1': 'CN' });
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
  const mount = async file => {
    const { default: view } = await loadFrontendModule('/src/' + file + '.vue');
    const app = renderer.createApp({ ...view, render: () => null });
    app.use(pinia).use(router).use(createI18n({ legacy:false, locale:'en', messages:{ en:{} } }));
    app.provide(ssrContextKey, { modules:new Set() });
    app.mount({});
    return app;
  };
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
