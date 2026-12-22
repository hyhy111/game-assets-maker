import assert from 'node:assert/strict';
import { after, beforeEach, test } from 'node:test';

import {
  closeFrontendHarness,
  createScriptedPyWebViewBridge,
  loadFrontendModule,
} from './scripted-pywebview-bridge.mjs';

const previousBase = process.env.VITE_APP_API_BASE_URL;
process.env.VITE_APP_API_BASE_URL = 'https://cn.forfunerai.com/api';
after(async () => {
  await closeFrontendHarness();
  if (previousBase === undefined) delete process.env.VITE_APP_API_BASE_URL;
  else process.env.VITE_APP_API_BASE_URL = previousBase;
});

beforeEach(() => {
  const storage = new Map([['gam:auth:token', 'test+token&value']]);
  globalThis.localStorage = {
    getItem: (key) => storage.get(key) ?? null,
    setItem: (key, value) => storage.set(key, String(value)),
    removeItem: (key) => storage.delete(key),
  };
  globalThis.fetch = async () => ({
    status: 200,
    json: async () => ({ code: 200, url: 'https://cn.forfunerai.com/subscription' }),
  });
});

test('订阅窗口创建失败时向调用方报告错误', async () => {
  createScriptedPyWebViewBridge({
    open_subscription_window: [{ resolve: false }],
  });

  const { openSubscriptionPage } = await loadFrontendModule('/src/composables/useSubscriptionPage.ts');

  await assert.rejects(openSubscriptionPage(), /订阅窗口打开失败/);
});

test('subscription window follows the current GAM language and retains the login handoff', async () => {
  globalThis.fetch = async () => ({
    status: 200,
    json: async () => ({
      code: 200,
      url: 'https://cn.forfunerai.com/subscription?campaign=launch&lang=zh#section=plans',
    }),
  });
  const { calls } = createScriptedPyWebViewBridge({
    open_subscription_window: [{ resolve: true }, { resolve: true }],
  });
  const { openSubscriptionPage } = await loadFrontendModule('/src/composables/useSubscriptionPage.ts');
  const { setLocale } = await loadFrontendModule('/src/locales/index.ts');

  setLocale('en');
  await openSubscriptionPage();
  setLocale('zh-CN');
  await openSubscriptionPage();

  assert.deepEqual(calls, [
    {
      method: 'open_subscription_window',
      args: ['https://cn.forfunerai.com/subscription?campaign=launch&lang=en#section=plans&token=test%2Btoken%26value'],
    },
    {
      method: 'open_subscription_window',
      args: ['https://cn.forfunerai.com/subscription?campaign=launch&lang=zh#section=plans&token=test%2Btoken%26value'],
    },
  ]);
});

test('Checkout follows the CN session domain independently of language', async () => {
  globalThis.fetch = async () => ({
    status: 200,
    json: async () => ({
      code: 200,
      url: 'https://ffnapp.forfunerai.com/subscription/index.html?campaign=launch',
    }),
  });
  const { calls } = createScriptedPyWebViewBridge({
    open_subscription_window: Array.from({ length: 4 }, () => ({ resolve: true })),
  });
  const { openSubscriptionPage } = await loadFrontendModule('/src/composables/useSubscriptionPage.ts');
  const { setLocale } = await loadFrontendModule('/src/locales/index.ts');

  setLocale('en');
  await openSubscriptionPage();
  setLocale('zh-CN');
  await openSubscriptionPage();

  localStorage.setItem('gam:auth:issuer', 'https://cn.forfunerai.com/api');
  await openSubscriptionPage();
  setLocale('en');
  await openSubscriptionPage();

  assert.deepEqual(calls.map(({ args }) => args[0]), [
    // English sessions check out on the official website (English dictionary).
    'https://www.forfunerai.com/subscription/index.html?campaign=launch&lang=en#token=test%2Btoken%26value',
    'https://ffnapp.forfunerai.com/subscription/index.html?campaign=launch&lang=zh#token=test%2Btoken%26value',
    'https://cn.forfunerai.com/subscription/index.html?campaign=launch&lang=zh#token=test%2Btoken%26value',
    'https://cn.forfunerai.com/subscription/index.html?campaign=launch&lang=en#token=test%2Btoken%26value',
  ]);
});
