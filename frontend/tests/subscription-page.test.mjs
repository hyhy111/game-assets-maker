import assert from 'node:assert/strict';
import { after, beforeEach, test } from 'node:test';

import {
  closeFrontendHarness,
  createScriptedPyWebViewBridge,
  loadFrontendModule,
} from './scripted-pywebview-bridge.mjs';

after(closeFrontendHarness);

beforeEach(() => {
  const storage = new Map([['gam:auth:token', 'test+token&value']]);
  globalThis.localStorage = {
    getItem: (key) => storage.get(key) ?? null,
    setItem: (key, value) => storage.set(key, String(value)),
    removeItem: (key) => storage.delete(key),
  };
  globalThis.fetch = async () => ({
    status: 200,
    json: async () => ({ code: 200, url: 'https://example.com/subscription' }),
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
      url: 'https://example.com/subscription?campaign=launch&lang=zh#section=plans',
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
      args: ['https://example.com/subscription?campaign=launch&lang=en#section=plans&token=test%2Btoken%26value'],
    },
    {
      method: 'open_subscription_window',
      args: ['https://example.com/subscription?campaign=launch&lang=zh#section=plans&token=test%2Btoken%26value'],
    },
  ]);
});

test('English checkout uses the official website for the configured production subscription page', async () => {
  globalThis.fetch = async () => ({
    status: 200,
    json: async () => ({
      code: 200,
      url: 'https://ffnapp.forfunerai.com/subscription/index.html?campaign=launch',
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

  assert.deepEqual(calls.map(({ args }) => args[0]), [
    'https://www.forfunerai.com/subscription/index.html?campaign=launch&lang=en#token=test%2Btoken%26value',
    'https://ffnapp.forfunerai.com/subscription/index.html?campaign=launch&lang=zh#token=test%2Btoken%26value',
  ]);
});
