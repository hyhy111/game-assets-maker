import { computed, ref } from 'vue';
import { fetchSubscriptionPageConfig, type SubscriptionPageUrlResult } from '@/api/billing';
import { isLoggedOut } from '@/api/credentialVault';
import { apiBase, currentRegion, session } from '@/region';
import { getToken } from '@/api/http';
import { isApiAvailable } from '@/api';
import { subscriptionLanguage } from '@/locales/preferences';
import { getLocale } from '@/locales';

const US_SUBSCRIPTION_URL = 'https://us.forfunerai.com/subscription/index.html';
export const PURCHASE_UNAVAILABLE = 'Purchases unavailable';

function usCheckoutEnabled(config: SubscriptionPageUrlResult) {
  return config.purchaseEnabled === true && config.url === US_SUBSCRIPTION_URL;
}

function checkoutSession() {
  const epoch = session.value;
  const region = currentRegion.value;
  const token = getToken();
  if (!token || isLoggedOut()) throw new Error('Session changed');
  return {
    epoch,
    region,
    currentToken() {
      if (epoch !== session.value || region !== currentRegion.value || token !== getToken() || isLoggedOut()) {
        throw new Error('Session changed');
      }
      return token;
    },
  };
}

/** Check each time the account menu opens. Only its latest request may enable the buttons. */
export function useSubscriptionAvailability() {
  const enabledEpoch = ref<number | null>(null);
  const checkingEpoch = ref<number | null>(null);
  const canPurchase = computed(() => currentRegion.value === 'CN' || enabledEpoch.value === session.value);
  const checking = computed(() => checkingEpoch.value === session.value);
  let request = 0;

  function invalidate() {
    request++;
    enabledEpoch.value = null;
    checkingEpoch.value = null;
  }

  async function refreshAvailability() {
    invalidate();
    if (currentRegion.value !== 'US') return;
    const id = request;
    try {
      const checkout = checkoutSession();
      checkingEpoch.value = checkout.epoch;
      const config = await fetchSubscriptionPageConfig();
      checkout.currentToken();
      if (id === request && usCheckoutEnabled(config)) enabledEpoch.value = checkout.epoch;
    } catch {
      // The US entry stays disabled until the node explicitly enables it.
    } finally {
      if (id === request) checkingEpoch.value = null;
    }
  }

  return { canPurchase, checking, refreshAvailability, invalidate };
}

/** The isolated window exposes only its close action. Header refreshes billing on focus. */
async function callOpenWindow(url: string): Promise<void> {
  if (!isApiAvailable()) {
    throw new Error('PyWebView bridge not available');
  }
  const w = window as unknown as {
    pywebview?: { api?: Record<string, (...args: unknown[]) => Promise<unknown>> };
  };
  const api = w.pywebview?.api;
  const fn = api?.['open_subscription_window'];
  if (typeof fn !== 'function') {
    throw new Error('open_subscription_window not exposed by backend');
  }
  const opened = await fn(url);
  if (opened !== true) {
    throw new Error('订阅窗口打开失败');
  }
}

function cnSubscriptionTarget(url: string, language: string): URL {
  if (!url) {
    throw new Error('订阅页地址未配置');
  }
  const target = new URL(url);
  const trusted = ['https://ffnapp.forfunerai.com', 'https://cn.forfunerai.com', 'https://www.forfunerai.com'];
  if (!trusted.includes(target.origin) || target.username || target.password
    || !/^\/subscription(?:\/[a-zA-Z0-9_-]+(?:\.html)?)?\/?$/.test(target.pathname)
    || (target.hash && !/^#section=[\w-]+$/.test(target.hash)) || target.searchParams.has('token')) {
    throw new Error('Untrusted subscription URL');
  }
  // Only migrate legacy checkout links for sessions using the new CN API.
  if (apiBase() === 'https://cn.forfunerai.com/api' && target.origin === 'https://ffnapp.forfunerai.com') {
    target.hostname = 'cn.forfunerai.com';
  } else if (language === 'en'
    && target.origin === 'https://ffnapp.forfunerai.com'
    && ['/subscription/', '/subscription/index.html'].includes(target.pathname)) {
    // The official website proxies checkout and serves its English dictionary.
    target.hostname = 'www.forfunerai.com';
  }
  return target;
}

/** Recheck the node at click time, even when the menu already showed an enabled button. */
export async function openSubscriptionPage(): Promise<void> {
  const checkout = checkoutSession();
  const config = await fetchSubscriptionPageConfig();
  const token = checkout.currentToken();
  const us = checkout.region === 'US';
  if (us && !usCheckoutEnabled(config)) throw new Error(PURCHASE_UNAVAILABLE);
  const language = us ? 'en' : subscriptionLanguage(getLocale());
  const target = us ? new URL(US_SUBSCRIPTION_URL) : cnSubscriptionTarget(config.url, language);
  target.searchParams.set('lang', language);
  if (us) target.searchParams.set('desktop', '1');
  // Keep the token in the fragment so it is absent from the HTTP request.
  target.hash = (target.hash ? target.hash + '&' : '') + 'token=' + encodeURIComponent(token);
  await callOpenWindow(target.href);
}
