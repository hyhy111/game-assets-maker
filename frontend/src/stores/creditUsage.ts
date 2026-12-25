import { defineStore } from 'pinia';
import { computed, ref, shallowReactive, watch } from 'vue';
import { httpGet, httpPost } from '@/api/http';
import { currentRegion, session } from '@/region';
import { useAuthStore } from '@/stores/auth';
import { useBillingStore } from '@/stores/billing';

export interface CreditCombination {
  context: { platform: string; mediaType: string; model: string; resolution: string | null; durationSec: number | null; sizeLabel: string | null };
  quote: number;
  generalAvailable: number;
  bonusAvailable: number;
  message: string;
  canSubmit: boolean;
}
export interface CreditUsageAccount {
  generalAvailable: number;
  bonusAvailable: number;
  totalAvailable: number;
  buckets: {
    bucket: { bucketId: string; remainAmount: number; creditClass?: string; usageMode?: string; effectiveFrom?: string; expireTime?: string };
    usageSummary: string;
    message?: string;
    rules?: CreditCombination['context'][];
    capabilityAvailable?: boolean;
  }[];
}
interface Availability {
  combinations: CreditCombination[];
  account: CreditUsageAccount;
  asOf: string;
  refreshAt: string;
}
interface CreditQuote {
  quote: number;
  canSubmit: boolean;
  message?: string;
  bonusPayment?: number;
  generalPayment?: number;
  reasonCode?: string;
  reasonCodes?: string[];
}
interface PriceSpec {
  model: string;
  size?: string;
  resolution?: string;
  duration?: number;
  ratio?: string;
  generate_audio?: boolean;
}
type QuoteRequest = PriceSpec & Record<string, unknown>;
type CachedPrice = { quote: number; expiresAt: number };
const PRICE_TTL_MS = 10 * 60_000;
const MAX_SAVED_PRICES = 128;

// Persist only pricing dimensions. Drafts and requests may also contain prompts or media.
function priceKey(media: 'image' | 'video', spec: PriceSpec) {
  return JSON.stringify(media === 'image'
    ? [media, spec.model, spec.size ?? spec.resolution]
    : [media, spec.model, spec.resolution, spec.duration, spec.ratio, spec.generate_audio]);
}

/** Server-calculated eligibility, isolated by account and bounded by expiry. */
export const useCreditUsageStore = defineStore('credit-usage', () => {
  const auth = useAuthStore();
  const billing = useBillingStore();
  const data = ref<Availability | null>(null);
  const loading = ref(false);
  const error = ref('');
  const expired = ref(true);
  // Quote responses include payment eligibility. Reuse them only within one availability snapshot.
  const quotes = new Map<string, Promise<CreditQuote>>();
  const prices = shallowReactive(new Map<string, CachedPrice>());
  const storageKey = computed(() => {
    const owner = String(auth.userInfo?.userId ?? '');
    return auth.isLoggedIn && owner
      ? `gam:credit-prices:v1:${currentRegion.value}:${owner}` : null;
  });
  function restorePrices() {
    if (!storageKey.value) return;
    try {
      const rows = JSON.parse(localStorage.getItem(storageKey.value) ?? '[]');
      if (!Array.isArray(rows)) return;
      const latestExpiry = Date.now() + PRICE_TTL_MS;
      for (const row of rows.slice(-MAX_SAVED_PRICES)) {
        if (!Array.isArray(row)) continue;
        const [key, quote, expiresAt] = row;
        if (typeof key !== 'string' || !Number.isSafeInteger(quote) || quote < 0
          || !Number.isSafeInteger(expiresAt) || expiresAt <= 0 || expiresAt > latestExpiry) continue;
        prices.set(key, { quote, expiresAt });
      }
    } catch {
      // Missing, corrupt or inaccessible storage is a cache miss.
    }
  }
  function savePrices() {
    if (!storageKey.value) return;
    try {
      const rows = [...prices].slice(-MAX_SAVED_PRICES).map(([key, price]) => [key, price.quote, price.expiresAt]);
      localStorage.setItem(storageKey.value, JSON.stringify(rows));
    } catch {
      // Keep the in-memory cache if the WebView cannot write local storage.
    }
  }
  let revision = 0;
  let pending: Promise<void> | null = null;
  let refreshQueued = false;
  let timer: ReturnType<typeof setTimeout> | null = null;
  let nextRefreshAt = 0;
  const ready = computed(() => !!data.value && !expired.value && !error.value);
  function reset() {
    revision += 1;
    quotes.clear();
    prices.clear();
    pending = null;
    refreshQueued = false;
    data.value = null;
    expired.value = true;
    error.value = '';
    loading.value = false;
    if (timer) clearTimeout(timer);
    timer = null;
  }
  function scheduleRefresh(delay: number) {
    if (timer) clearTimeout(timer);
    nextRefreshAt = Date.now() + delay;
    timer = setTimeout(() => { void refresh(); }, delay);
  }
  async function refresh(): Promise<void> {
    if (!auth.isLoggedIn) { reset(); return; }
    if (pending) return pending;
    const id = ++revision;
    quotes.clear();
    const token = auth.token;
    loading.value = true;
    expired.value = true;
    error.value = '';
    pending = (async () => {
      try {
        const result = await httpGet<{ data: Availability }>('/app/credit/v2/availability');
        if (id !== revision || token !== auth.token || refreshQueued) return;
        data.value = result.data;
        expired.value = false;
        const now = Date.now();
        for (const [key, price] of prices) {
          if (price.expiresAt <= now) prices.delete(key);
        }
        const asOf = new Date(result.data.asOf).getTime();
        const next = new Date(result.data.refreshAt).getTime();
        const delay = Math.min(60_000, Math.max(250, Number.isFinite(next - asOf) ? next - asOf : 30_000));
        scheduleRefresh(delay);
      } catch (e) {
        if (id !== revision || refreshQueued) return;
        expired.value = true;
        error.value = e instanceof Error ? e.message : '积分可用范围加载失败';
      } finally {
        if (id === revision) {
          loading.value = false;
          pending = null;
          if (refreshQueued) {
            refreshQueued = false;
            void refresh();
          }
        }
      }
    })();
    return pending;
  }
  function invalidate() {
    expired.value = true;
    if (!auth.isLoggedIn) return;
    // A balance change must not be satisfied by an older in-flight snapshot.
    if (pending) refreshQueued = true;
    else void refresh();
  }
  function eligibleAtPrice(media: 'image' | 'video', request: QuoteRequest, price: number) {
    const size = media === 'image' ? request.size : request.resolution;
    if (!size || (media === 'video' && request.duration === undefined)) return false;
    const rows = matching(media, request.model, size, media === 'video' ? request.duration : undefined);
    const row = rows[0];
    return rows.length === 1 && row.canSubmit === true && row.quote === price
      && row.generalAvailable + row.bonusAvailable >= price;
  }
  async function quote(media: 'image' | 'video', request: QuoteRequest): Promise<CreditQuote> {
    if (!ready.value || !auth.isLoggedIn) throw new Error('积分可用范围加载失败');
    const key = priceKey(media, request);
    const id = revision;
    const token = auth.token;
    const now = Date.now();
    const price = prices.get(key);
    if (price && price.expiresAt <= now) quotes.delete(key);
    let result = quotes.get(key);
    if (!result) {
      // Only the price survives a refresh. Require the new snapshot to confirm both price and eligibility.
      if (price && price.expiresAt > now && eligibleAtPrice(media, request, price.quote)) {
        // Keep an open composer current even when focus events shift the account refresh timer.
        if (price.expiresAt < nextRefreshAt) scheduleRefresh(price.expiresAt - now);
        result = Promise.resolve({ quote: price.quote, canSubmit: true });
      } else {
        prices.delete(key);
        result = httpPost<{ data: CreditQuote }>(`/app/credit/v2/quote/${media}`, request).then(response => response.data);
      }
      quotes.set(key, result);
    }
    try {
      const data = await result;
      if (id !== revision || token !== auth.token || !ready.value) throw new Error('登录状态已变化，请重新获取报价');
      if (!Number.isSafeInteger(data?.quote) || data.quote < 0 || typeof data.canSubmit !== 'boolean') {
        throw new Error('报价响应无法读取');
      }
      if (data.canSubmit && !prices.has(key)) {
        prices.set(key, { quote: data.quote, expiresAt: Date.now() + PRICE_TTL_MS });
        savePrices();
      }
      return data;
    } catch (error) {
      if (quotes.get(key) === result) quotes.delete(key);
      throw error;
    }
  }
  function bonusNotApplicable(quote: CreditQuote) {
    return !quote.canSubmit
      && (quote.reasonCode === 'BONUS_NOT_APPLICABLE' || quote.reasonCodes?.includes('BONUS_NOT_APPLICABLE') === true)
      && quote.generalPayment === 0 && quote.bonusPayment === 0;
  }
  function matching(media: string, model: string, resolution?: string, duration?: number) {
    return (data.value?.combinations ?? []).filter(row => {
      const c = row.context;
      return c.mediaType === media && c.model === model
        && (!resolution || (media === 'image' ? c.sizeLabel : c.resolution) === resolution)
        && (duration === undefined || c.durationSec === duration);
    });
  }
  // The last server price is useful during refresh, but cannot authorize payment.
  function estimatedUnitPrice(media: 'image' | 'video', spec: PriceSpec) {
    if (!auth.isLoggedIn || error.value || !spec.resolution) return null;
    // Before the first live snapshot, even an expired price can serve as a display-only estimate.
    if (!data.value) return prices.get(priceKey(media, spec))?.quote ?? null;
    const rows = matching(media, spec.model, spec.resolution, media === 'video' ? spec.duration : undefined);
    const price = rows[0]?.quote;
    return Number.isSafeInteger(price) && price >= 0 && rows.every(row => row.quote === price) ? price : null;
  }
  function canPay(media: string, model: string, resolution?: string, duration?: number, count = 1, unitPrice?: number) {
    return ready.value && matching(media, model, resolution, duration).some(row =>
      row.generalAvailable + row.bonusAvailable >= (unitPrice ?? row.quote) * count);
  }
  function canSelectModel(media: string, model: string) {
    if (!ready.value || !data.value) return false;
    const rows = matching(media, model);
    if (!rows.length) return false;
    if (rows.some(row => row.generalAvailable > 0 || row.bonusAvailable > 0)) return true;
    const { account, asOf } = data.value;
    // Funded accounts use current eligibility; empty historical buckets must not widen their scope.
    if (account.generalAvailable + account.bonusAvailable > 0) return false;
    const now = new Date(asOf).getTime();
    const effectiveBuckets = account.buckets.filter(({ bucket }) => (
      (!bucket.effectiveFrom || new Date(bucket.effectiveFrom.replace(' ', 'T')).getTime() <= now)
      && (!bucket.expireTime || new Date(bucket.expireTime.replace(' ', 'T')).getTime() > now)
    ));
    // Accounts without an effective bucket can browse prices before acquiring credits.
    if (!effectiveBuckets.length) return true;
    // Keep the declared scope of effective buckets even when their credits are exhausted.
    return effectiveBuckets.some(({ bucket, rules, capabilityAvailable }) => {
      if (capabilityAvailable === false) return false;
      if (bucket.usageMode === 'UNRESTRICTED') return true;
      return bucket.usageMode === 'RESTRICTED' && (rules ?? []).some(rule => rows.some(({ context }) => (
        (['platform', 'mediaType', 'model', 'resolution', 'durationSec', 'sizeLabel'] as const)
          .every(key => (rule[key] ?? null) === (context[key] ?? null))
      )));
    });
  }
  const identity = [session, () => auth.token, () => auth.isLoggedIn, storageKey];
  // Clear immediately, then fetch once after the session and token have both settled.
  watch(identity, reset, { flush: 'sync' });
  watch(identity, () => {
    if (!auth.isLoggedIn) return;
    restorePrices();
    void refresh();
  }, { immediate: true });
  // Polling may replace the account object without changing its balance or buckets.
  watch(() => JSON.stringify(billing.account), invalidate);
  if (typeof window !== 'undefined' && typeof document !== 'undefined') {
    window.addEventListener('focus', () => { if (auth.isLoggedIn) void refresh(); });
    document.addEventListener('visibilitychange', () => { if (!document.hidden && auth.isLoggedIn) void refresh(); });
    const states = new Map<string, string>();
    const generationChanged = (event: Event) => {
      const item = (event as CustomEvent<{ source?: string; request?: { source?: string }; local_id?: string; status?: string; remote_status?: string; updated_at?: string }>).detail;
      if (!item || (item.source ?? item.request?.source) !== 'forfuner-ai' || !item.local_id) return;
      const status = item.status ?? item.remote_status;
      const fingerprint = `${status}:${item.updated_at}`;
      if (states.get(item.local_id) === fingerprint) return;
      states.set(item.local_id, fingerprint);
      if (states.size > 500) states.delete(states.keys().next().value!);
      expired.value = true;
      void billing.refreshAccount();
      void refresh();
      // Video refunds can follow the terminal status in the money projector.
      if (['completed', 'succeeded', 'failed', 'cancelled', 'expired'].includes(String(status).toLowerCase())) {
        setTimeout(() => { if (auth.isLoggedIn) { void billing.refreshAccount(); void refresh(); } }, 6000);
      }
    };
    window.addEventListener('seedance-task-updated', generationChanged);
    window.addEventListener('seedream-batch-updated', generationChanged);
  }
  return { data, loading, error, ready, refresh, reset, quote, bonusNotApplicable, matching, estimatedUnitPrice, canPay, canSelectModel };
});
