/**
 * Unified account capsule and popover for the shared header.
 *
 * The collapsed control shows only the avatar and available credit balance.
 * Account, subscription, credit details, and logout live inside the popover.
 * Opening the panel refreshes the billing store so returned payments and recent
 * consumption are reflected without adding another visible header control.
 */
<script setup lang="ts">
import { currentRegion } from '@/region';
import { computed } from 'vue';
import { Popover, PopoverButton, PopoverPanel } from '@headlessui/vue';
import { useI18n } from 'vue-i18n';
import { ChevronDown, Coins, LogOut } from 'lucide-vue-next';
import { useBillingStore } from '@/stores/billing';
import CreditBucketRow from './CreditBucketRow.vue';
import { useCreditUsageStore } from '@/stores/creditUsage';

const props = withDefaults(defineProps<{
  canPurchase: boolean;
  checkingPurchase: boolean;
  email?: string;
  userInitial?: string;
  subscribeLabel?: string;
  subscribeTitle?: string;
  expiryText?: string;
  subscribeError?: string;
}>(), {
  email: '',
  userInitial: '?',
  subscribeLabel: '',
  subscribeTitle: '',
  expiryText: '',
  subscribeError: '',
});

const emit = defineEmits<{
  (e: 'open'): void;
  (e: 'subscribe'): void;
  (e: 'logout'): void;
}>();

const { locale, t } = useI18n();
const billingStore = useBillingStore();
const creditUsage = useCreditUsageStore();

const buckets = computed(() => billingStore.buckets);
const isEmpty = computed(() => buckets.value.length === 0);
const hasBonus = computed(() => creditUsage.ready && (creditUsage.data?.account.bonusAvailable ?? 0) > 0);
const availableLabel = computed(() => billingStore.totalAvailable === null
  ? '-'
  : billingStore.totalAvailable.toLocaleString(locale.value));
const subscriptionActionLabel = computed(() => props.subscribeLabel || t('header.subscribe'));
const subscriptionActionTitle = computed(() => props.subscribeTitle || subscriptionActionLabel.value);
const purchaseStatus = computed(() => props.checkingPurchase ? t('common.loading') : t('auth.purchaseUnavailable'));
const accountAriaLabel = computed(() => [
  props.email || t('auth.loggedInAs'),
  `${t('header.creditBalance')} ${availableLabel.value}`,
  props.canPurchase ? subscriptionActionTitle.value : '',
].filter(Boolean).join(' · '));

function bonusDetail(bucketId: string) {
  return creditUsage.ready ? creditUsage.data?.account.buckets.find(row => row.bucket.bucketId === bucketId && row.bucket.creditClass === 'BONUS' && row.bucket.remainAmount > 0) : undefined;
}

function onOpen() {
  emit('open');
  billingStore.refreshAccount();
  void creditUsage.refresh();
}

function onSubscribe() {
  emit('subscribe');
}

function onLogout() {
  emit('logout');
}
</script>

<template>
  <Popover class="relative">
    <PopoverButton
      v-slot="{ open }"
      type="button"
      class="group flex h-10 items-center gap-2 rounded-xl border border-dark-border bg-dark-surface p-1 pr-2 text-sm text-gray-300 shadow-sm transition-colors hover:border-primary/40 hover:bg-dark-border/60 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/60"
      :aria-label="accountAriaLabel"
      data-test="account-capsule"
    >
      <span
        class="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-semibold text-dark-bg"
        data-test="user-avatar"
        aria-hidden="true"
      >
        {{ userInitial }}
      </span>
      <span
        class="h-4 w-px shrink-0 bg-dark-border"
        aria-hidden="true"
      />
      <Coins
        class="h-4 w-4 shrink-0 text-primary"
        aria-hidden="true"
      />
      <span
        class="min-w-0 text-sm font-semibold tabular-nums text-gray-200"
        data-test="credit-balance-value"
      >
        {{ availableLabel }}
      </span>
      <ChevronDown
        class="h-3.5 w-3.5 shrink-0 text-gray-500 transition-transform group-hover:text-primary"
        :class="open ? 'rotate-180 text-primary' : ''"
        aria-hidden="true"
      />
    </PopoverButton>

    <transition
      enter-active-class="transition duration-150 ease-out"
      enter-from-class="opacity-0 translate-y-1"
      enter-to-class="opacity-100 translate-y-0"
      leave-active-class="transition duration-100 ease-in"
      leave-from-class="opacity-100 translate-y-0"
      leave-to-class="opacity-0 translate-y-1"
    >
      <PopoverPanel
        class="absolute right-0 z-50 mt-2 max-h-[calc(100vh-5rem)] w-[350px] max-w-[calc(100vw-1rem)] origin-top-right overflow-y-auto rounded-xl border border-dark-border bg-dark-surface shadow-lg shadow-black/50 focus:outline-none"
      >
        <div
          class="flex items-center gap-3 border-b border-dark-border px-4 py-3"
          @vue:mounted="onOpen"
        >
          <span
            class="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary text-sm font-semibold text-dark-bg"
            aria-hidden="true"
          >
            {{ userInitial }}
          </span>
          <div class="min-w-0">
            <p class="text-xs text-gray-500">
              {{ t('auth.loggedInAs') }} · {{ t('auth.' + currentRegion) }}
            </p>
            <p class="truncate text-sm text-gray-200">
              {{ email || '-' }}
            </p>
          </div>
        </div>

        <div class="border-b border-dark-border px-4 py-3">
          <div class="flex items-baseline justify-between gap-4">
            <p class="text-sm font-semibold text-white">
              {{ t('billing.title') }}
            </p>
            <p class="shrink-0 text-primary tabular-nums">
              <strong class="text-xl font-semibold">{{ availableLabel }}</strong>
              <span class="ml-1 text-[11px] font-normal text-primary/70">{{ t('header.creditUnit') }}</span>
            </p>
          </div>
          <p
            v-if="hasBonus"
            class="mt-1 text-xs text-gray-300"
          >
            {{ t('creditUsage.balance', { general: creditUsage.data?.account.generalAvailable, bonus: creditUsage.data?.account.bonusAvailable }) }}
          </p>
        </div>

        <div class="mx-3 mt-3 rounded-lg border border-primary/20 bg-primary/5 p-3">
          <div class="flex items-center justify-between gap-3">
            <div class="min-w-0">
              <p class="text-xs font-medium text-gray-200">
                {{ t('header.subscription') }}
              </p>
              <p
                v-if="expiryText"
                class="mt-1 text-[11px] text-primary/80 tabular-nums"
                data-test="subscribe-expiry"
              >
                {{ expiryText }}
              </p>
            </div>
            <span
              v-if="!canPurchase"
              class="text-xs text-gray-400"
            >{{ purchaseStatus }}</span>
            <button
              v-else
              type="button"
              class="shrink-0 rounded-lg border border-primary/40 px-3 py-1.5 text-xs font-medium text-primary transition-colors hover:bg-primary/10"
              :aria-label="subscriptionActionTitle"
              data-test="subscribe-button"
              @click="onSubscribe"
            >
              {{ subscriptionActionLabel }}
            </button>
          </div>
          <p
            v-if="subscribeError"
            class="mt-2 text-xs leading-5 text-red-400"
            data-test="subscribe-error"
          >
            {{ subscribeError }}
          </p>
        </div>

        <div
          v-if="isEmpty"
          class="px-4 py-8 text-center"
        >
          <p class="text-sm text-gray-500">
            {{ t('billing.empty') }}
          </p>
          <button
            v-if="canPurchase"
            type="button"
            class="mt-3 rounded-lg border border-primary/40 px-4 py-1.5 text-xs text-primary transition-colors hover:bg-primary/10"
            data-test="credit-empty-subscribe"
            @click="onSubscribe"
          >
            {{ t('billing.emptyAction') }}
          </button>
        </div>

        <div
          v-else
          class="mt-3 flex max-h-72 flex-col gap-2.5 overflow-y-auto px-3 pb-3"
        >
          <div
            v-for="b in buckets"
            :key="b.bucketId"
          >
            <CreditBucketRow
              :bucket="b"
              :scope="bonusDetail(b.bucketId)?.usageSummary"
              :scope-message="bonusDetail(b.bucketId)?.message"
            />
          </div>
        </div>

        <div class="flex justify-end border-t border-dark-border px-3 py-2">
          <button
            type="button"
            class="flex items-center gap-2 rounded-lg px-3 py-2 text-xs text-gray-400 transition-colors hover:bg-dark-border hover:text-white"
            data-test="logout-button"
            @click="onLogout"
          >
            <LogOut class="h-4 w-4" />
            {{ t('auth.logout') }}
          </button>
        </div>
      </PopoverPanel>
    </transition>
  </Popover>
</template>
