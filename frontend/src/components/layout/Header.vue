<template>
  <header
    :class="[
      'relative z-30 bg-dark-surface border-b border-dark-border',
      sticky ? 'sticky top-0 z-30' : '',
    ]"
  >
    <div
      :class="[
        fullWidth ? 'w-full' : pageAligned ? 'mx-auto w-full max-w-[1320px] sm:px-6' : 'container mx-auto',
        'flex items-center justify-between px-4',
        sticky ? 'h-16 gap-6' : 'h-14',
      ]"
    >
      <div
        v-if="!minimal"
        class="flex items-center gap-4"
      >
        <h1
          class="flex items-end gap-2 text-lg font-semibold leading-none text-white"
          aria-label="Game Assets Maker"
        >
          <img
            :src="logoUrl"
            alt=""
            aria-hidden="true"
            class="h-5 w-5 object-contain"
          >
          <span>Game Assets Maker</span>
        </h1>

        <div
          v-if="projectStore.currentProject"
          class="flex items-center gap-2 text-sm text-gray-400"
        >
          <span class="text-gray-600">/</span>
          <span class="text-gray-300">{{ projectStore.currentProject.role }} / {{ projectStore.currentProject.action || projectStore.currentProject.name }}</span>
        </div>
      </div>
      <div v-else />

      <div class="ml-auto flex items-center gap-2">
        <!-- 会话失效被打回游客态（非主动登出/未登录）：给一句提示，否则用户会莫名。
             恢复进行中不亮这句——静默重登马上会把它翻回登录态，先亮就是误导 -->
        <span
          v-if="!isLoggedIn && sessionExpired && !restoring"
          class="text-xs text-amber-400 whitespace-nowrap"
          data-test="session-expired"
        >
          {{ t('header.sessionExpired') }}
        </span>

        <!-- 启动登录恢复中：头像位 + 三点"登录中"动画，替代登录入口，避免先闪成未登录。
             圆点绝对定位挂在头像下方，头像本身与同行其他图标保持同一水平线 -->
        <div
          v-if="restoring && !isLoggedIn"
          class="relative flex items-center justify-center"
          data-test="auth-restoring"
          :aria-label="t('auth.loggingIn')"
        >
          <div class="w-8 h-8 rounded-full bg-primary/20 text-primary/70 flex items-center justify-center">
            <CircleUserRound class="h-5 w-5" />
          </div>
          <div class="auth-restoring-dots absolute left-1/2 top-full mt-0.5 -translate-x-1/2">
            <span /><span /><span />
          </div>
        </div>

        <!-- Auth entry / user menu -->
        <button
          v-else-if="!isLoggedIn"
          type="button"
          class="control-tooltip control-tooltip--below rounded-lg p-2 text-[#ffbd5c] transition-colors enabled:hover:bg-dark-border enabled:hover:text-[#ffd08a] disabled:opacity-40 disabled:cursor-not-allowed"
          :aria-label="t('header.login')"
          :disabled="cloudBusy"
          @click="goLogin"
        >
          <CircleUserRound class="h-5 w-5" />
        </button>

        <CreditDetailPopover
          v-else
          :email="userInfo?.email || ''"
          :user-initial="userInitial"
          :subscribe-label="subscribeLabel"
          :subscribe-title="subscribeTitle"
          :expiry-text="expiryText"
          :subscribe-error="subscribeError"
          :can-purchase="canPurchase"
          :checking-purchase="checking"
          @open="refreshAvailability"
          @subscribe="goSubscribe"
          @logout="handleLogout"
        />

        <LanguageMenu />

        <button
          v-if="projectStore.currentProject && router.currentRoute.value.path !== '/editor'"
          :disabled="isProcessing"
          :class="[
            'control-tooltip control-tooltip--below p-2 rounded-lg transition-colors',
            isProcessing
              ? 'text-gray-600 cursor-not-allowed'
              : 'hover:bg-dark-border text-gray-400 hover:text-white'
          ]"
          :aria-label="isProcessing ? t('common.processing') : t('header.openFolder')"
          @click="openProjectFolder"
        >
          <FolderOpen class="w-5 h-5" />
        </button>

        <button
          :disabled="navigationBusy"
          :class="[
            'control-tooltip control-tooltip--below p-2 rounded-lg transition-colors',
            navigationBusy
              ? 'text-gray-600 cursor-not-allowed'
              : 'hover:bg-dark-border text-gray-400 hover:text-white'
          ]"
          :aria-label="updateStore.hasUpdate ? t('updates.notification') : t('header.settings')"
          :data-tooltip="navigationBusy ? t('common.processing') : undefined"
          class="relative"
          @click="openSettings"
        >
          <Settings class="w-5 h-5" />
          <span
            v-if="updateStore.hasUpdate"
            class="pointer-events-none absolute right-0.5 top-0.5 h-2 w-2 rounded-full bg-primary ring-2 ring-dark-bg"
            :aria-label="t('updates.notification')"
            role="status"
            data-test="app-update-dot"
          />
        </button>

        <button
          :disabled="navigationBusy"
          :class="[
            'control-tooltip control-tooltip--below control-tooltip--end p-2 rounded-lg transition-colors',
            navigationBusy
              ? 'text-gray-600 cursor-not-allowed'
              : 'hover:bg-dark-border text-gray-400 hover:text-white'
          ]"
          :aria-label="t('header.backToProjects')"
          :data-tooltip="navigationBusy ? t('common.processing') : undefined"
          @click="goHome"
        >
          <Home class="w-5 h-5" />
        </button>
      </div>
    </div>
  </header>
</template>

<script setup lang="ts">
import { useRouter } from 'vue-router';
import { storeToRefs } from 'pinia';
import { useI18n } from 'vue-i18n';
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { CircleUserRound, FolderOpen, Settings, Home } from 'lucide-vue-next';
import { useProjectStore } from '@/stores/project';
import { useProcessStore } from '@/stores/process';
import { useAuthStore } from '@/stores/auth';
import { useBillingStore } from '@/stores/billing';
import { useUpdateStore } from '@/stores/updates';
import { api } from '@/api';
import LanguageMenu from './LanguageMenu.vue';
import { NETWORK_ERROR } from '@/api/http';
import { openSubscriptionPage, PURCHASE_UNAVAILABLE, useSubscriptionAvailability } from '@/composables/useSubscriptionPage';
import { session } from '@/region';
import { decideActivationRefresh } from '@/window-activation';
import CreditDetailPopover from './CreditDetailPopover.vue';

const props = defineProps<{
  cloudBusy?: boolean;
  minimal?: boolean;
  fullWidth?: boolean;
  pageAligned?: boolean;
  /** 创作页变体：吸顶 + 更高栏 */
  sticky?: boolean;
}>();

const router = useRouter();
const projectStore = useProjectStore();
const processStore = useProcessStore();
const authStore = useAuthStore();
const billingStore = useBillingStore();
const updateStore = useUpdateStore();
const { t } = useI18n();

const { currentProject } = storeToRefs(projectStore);
const { isProcessing } = storeToRefs(processStore);
const navigationBusy = computed(() => isProcessing.value || props.cloudBusy);
const { isLoggedIn, userInfo, sessionExpired, restoring } = storeToRefs(authStore);
const logoUrl = new URL('../../assets/logo-2.png', import.meta.url).href;

const userInitial = computed(() => (userInfo.value?.email?.[0] || '?').toUpperCase());

// ---------- 订阅入口状态化 ----------
/** 到期时间：统一 yyyy-MM-dd（同年也不省略年份，避免续费场景下与跨年混淆） */
function fmtDate(s?: string | null): string {
  if (!s) return '';
  const d = new Date(String(s).replace(' ', 'T'));
  if (isNaN(d.getTime())) return '';
  const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

const subscribeLabel = computed(() =>
  billingStore.subscriptionStatus?.hasSubscription ? t('header.renew') : t('header.subscribe')
);

/** 到期文本取队列末端（续费锚点），无则当前段到期 */
const expiryText = computed(() => {
  const st = billingStore.subscriptionStatus;
  if (!st?.hasSubscription) return '';
  const date = fmtDate(st.queueEnd ?? st.currentPeriodEnd);
  return date ? t('header.expiresAt', { date }) : '';
});

const subscribeTitle = computed(() =>
  expiryText.value ? `${subscribeLabel.value} · ${expiryText.value}` : subscribeLabel.value
);

// ---------- 账户数据（billing store：登录拉取 / 登出清零） ----------
watch(isLoggedIn, (val) => {
  if (val) {
    billingStore.refreshAll();
  } else {
    billingStore.reset();
  }
}, { immediate: true });

// 窗口重新激活即刷新账户数据：桌面端"用户切走又切回"是最可靠的"可能需要新数据"信号。
// focus 与 visibilitychange 都监听 —— pywebview 在 Windows 上关闭了 devtools
// （backend/main.py 注释：debug=True 会卡死 WebView2），无法直接观察"最小化→恢复"
// 到底触发哪个，两个都听最稳；重复由 store 的节流挡掉，不会产生多余请求。
const subOpenedAt = ref(0);

function handleWindowActivated(source: 'focus' | 'visibilitychange') {
  const decision = decideActivationRefresh({
    isLoggedIn: isLoggedIn.value,
    visibilityState: document.visibilityState,
    subOpenedAt: subOpenedAt.value,
    now: Date.now(),
  });
  if (!decision.refresh) return;

  if (decision.force) subOpenedAt.value = 0;
  billingStore.refreshOnActivation({ force: decision.force, source });
}

const onFocus = () => handleWindowActivated('focus');
const onVisibilityChange = () => handleWindowActivated('visibilitychange');

onMounted(() => {
  window.addEventListener('focus', onFocus);
  document.addEventListener('visibilitychange', onVisibilityChange);
});
onUnmounted(() => {
  window.removeEventListener('focus', onFocus);
  document.removeEventListener('visibilitychange', onVisibilityChange);
});

const { canPurchase, checking, refreshAvailability, invalidate } = useSubscriptionAvailability();
const subscribeError = ref('');
let openingEpoch: number | null = null;
let subscribeErrorTimer: ReturnType<typeof setTimeout> | null = null;

watch(session, () => {
  subscribeError.value = '';
  subOpenedAt.value = 0;
});

function showSubscribeError(msg: string) {
  subscribeError.value = msg;
  if (subscribeErrorTimer) clearTimeout(subscribeErrorTimer);
  subscribeErrorTimer = setTimeout(() => { subscribeError.value = ''; }, 5000);
}

async function goSubscribe() {
  const epoch = session.value;
  if (!canPurchase.value || openingEpoch === epoch) return;
  openingEpoch = epoch;
  try {
    await openSubscriptionPage();
    if (session.value !== epoch) return;
    subscribeError.value = '';
    // 记录开窗时间；用户付完款关窗回来后 focus 刷新余额与订阅状态
    subOpenedAt.value = Date.now();
  } catch (e) {
    if (session.value !== epoch) return;
    const msg = e instanceof Error ? e.message : String(e);
    if (msg === PURCHASE_UNAVAILABLE) {
      invalidate();
      subscribeError.value = '';
      return;
    }
    showSubscribeError(msg === NETWORK_ERROR ? t('auth.networkError') : t('auth.requestFailed'));
  } finally {
    if (openingEpoch === epoch) openingEpoch = null;
  }
}

function goLogin() {
  router.push({ path: '/login', query: { redirect: router.currentRoute.value.fullPath } });
}

async function handleLogout() {
  await authStore.logout();
  if (['/login', '/register'].includes(router.currentRoute.value.path)) {
    router.push('/');
  }
}

function openSettings() {
  if (navigationBusy.value) return;
  router.push('/video-generation/settings');
}

async function openProjectFolder() {
  if (isProcessing.value) {
    return; // Prevent opening folder during processing
  }
  if (currentProject.value) {
    await api.system.openProjectFolder(currentProject.value.path);
  }
}

async function goHome() {
  if (navigationBusy.value) {
    return; // Prevent navigation during processing
  }
  const failure = await router.push('/');
  if (!failure) projectStore.setCurrentProject(null);
}
</script>

<style scoped>
/* "Logging in" three-dot animation, typing style (iMessage): small rise + light up */
.auth-restoring-dots {
  display: flex;
  gap: 3px;
  height: 10px;
  align-items: center;
  justify-content: center;
}
.auth-restoring-dots span {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: #ffbd5c; /* primary */
  animation: auth-restoring-typing 1.3s infinite;
}
.auth-restoring-dots span:nth-child(2) {
  animation-delay: 0.15s;
}
.auth-restoring-dots span:nth-child(3) {
  animation-delay: 0.3s;
}
@keyframes auth-restoring-typing {
  0%, 60%, 100% {
    transform: translateY(0);
    opacity: 0.45;
  }
  30% {
    transform: translateY(-45%);
    opacity: 1;
  }
}
</style>
