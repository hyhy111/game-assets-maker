<template>
  <Dialog
    :open="true"
    class="relative z-50"
    @close="close"
  >
    <div class="fixed inset-0 bg-black/60 backdrop-blur-sm" />
    <div class="fixed inset-0 flex items-center justify-center p-4">
      <DialogPanel
        class="max-h-full w-full overflow-y-auto rounded-2xl border border-white/15 bg-dark-surface text-sm text-white shadow-2xl"
        :class="step ? 'max-w-6xl' : 'max-w-2xl'"
        data-test="trim-options"
      >
        <header class="flex items-center justify-between gap-3 border-b border-white/10 px-5 py-4">
          <DialogTitle class="text-base font-semibold">
            {{ t('projectManager.trimExport') }}
          </DialogTitle>
          <TrimSteps
            v-if="step"
            :step="step"
          />
          <button
            :aria-label="t('projectManager.close')"
            :disabled="busy"
            class="grid size-8 shrink-0 place-items-center rounded-lg text-gray-400 hover:bg-dark-border hover:text-white focus-visible:ring-2 focus-visible:ring-primary"
            @click="close"
          >
            <X class="h-5 w-5" />
          </button>
        </header>
        <div
          v-if="!step && (total === null || unavailableIds.length)"
          class="space-y-4 p-5"
        >
          <template v-if="unavailableIds.length">
            <p role="alert">
              {{ t('batchTrim.unavailableSelection') }}
            </p>
            <ul class="max-h-48 space-y-1 overflow-y-auto rounded-lg bg-dark-bg p-3 text-gray-300">
              <li
                v-for="id in unavailableIds"
                :key="id"
                class="break-all"
              >
                {{ id }}
              </li>
            </ul>
            <div class="flex justify-end">
              <Button @click="close">
                {{ t('batchTrim.reselect') }}
              </Button>
            </div>
          </template>
          <div
            v-else-if="checkFailed"
            class="flex items-center justify-between gap-3"
          >
            <p role="alert">
              {{ t('batchTrim.checkFailed') }}
            </p>
            <Button @click="checkSelection">
              {{ t('common.refresh') }}
            </Button>
          </div>
          <p
            v-else
            role="status"
            class="text-gray-300"
          >
            {{ t('common.loading') }}
          </p>
        </div>
        <div
          v-else-if="!step"
          class="space-y-4 p-5"
        >
          <p class="break-all">
            {{ roleName }}　·　{{ t('calibration.count', { count: projectIds.length }) }}
            <span>　·　{{ t('calibration.frames', { count: total }) }}</span>
          </p>
          <button
            class="choice border-primary/50 bg-primary/10 text-primary"
            data-test="trim-match"
            :disabled="busy"
            @click="start"
          >
            <Palette class="h-5 w-5" />
            <span>{{ t('calibration.color') }}<small>{{ t('calibration.colorHint') }}</small></span>
          </button>
          <button
            class="choice border-white/15 bg-white/5"
            data-test="trim-direct"
            :disabled="busy"
            @click="emit('export')"
          >
            <FolderOutput class="h-5 w-5" />
            <span>{{ busy ? t('calibration.exporting') : t('calibration.direct') }}<small>{{ t('calibration.directHint') }}</small></span>
          </button>
        </div>

        <template v-else>
          <div
            v-if="loading || loadFailed || !current"
            class="flex min-h-64 items-center justify-center gap-3 text-gray-300"
          >
            <Loader2
              v-if="loading"
              class="h-5 w-5 animate-spin"
            />
            {{ t(loading ? 'common.loading' : loadFailed ? 'calibration.loadError' : 'calibration.unavailable') }}
            <Button
              v-if="loadFailed"
              variant="secondary"
              @click="start"
            >
              {{ t('calibration.retry') }}
            </Button>
          </div>
          <div
            v-else
            :inert="busy || undefined"
            class="grid md:grid-cols-[minmax(0,1.6fr)_minmax(330px,1fr)]"
          >
            <div class="flex min-w-0 flex-col bg-dark-bg">
              <div class="flex items-center justify-between gap-3 px-4 py-3">
                <h3 class="truncate">
                  {{ step === 1 ? referenceLabel : current.name }}
                </h3>
                <button
                  :aria-label="t('calibration.background')"
                  class="rounded bg-white/10 p-1.5"
                  @click="background = (background + 1) % 3"
                >
                  <Contrast class="h-4 w-4" />
                </button>
              </div>
              <div
                class="stage relative flex-1 overflow-hidden"
                :class="['checker', 'bg-black', 'bg-gray-100'][background]"
              >
                <img
                  v-if="step === 1"
                  :src="referenceUrl"
                  :alt="referenceLabel"
                >
                <template v-else-if="preview">
                  <div
                    class="absolute inset-0"
                    :style="{ clipPath: 'inset(0 ' + (100 - divider) + '% 0 0)' }"
                  >
                    <img
                      :src="preview.original"
                      :alt="t('calibration.original')"
                    >
                  </div>
                  <div
                    class="absolute inset-0"
                    :style="{ clipPath: 'inset(0 0 0 ' + divider + '%)' }"
                  >
                    <img
                      :src="preview.adjusted"
                      :alt="t('calibration.after')"
                    >
                  </div>
                </template>
                <template v-if="step === 2 && preview">
                  <span
                    class="tag"
                    :class="{ 'text-primary': comparisonTag.adjusted }"
                    :style="{ opacity: comparisonTag.opacity }"
                  >
                    {{ t(comparisonTag.adjusted ? 'calibration.after' : 'calibration.original') }}
                  </span>
                  <div
                    class="absolute inset-y-0 w-px bg-white"
                    :style="{ left: divider + '%' }"
                  >
                    <ChevronsLeftRight class="absolute top-1/2 h-8 w-8 -translate-x-1/2 -translate-y-1/2 rounded-full border border-white/50 bg-dark-surface p-1" />
                  </div>
                  <input
                    v-model.number="divider"
                    class="absolute inset-0 h-full w-full cursor-ew-resize opacity-0"
                    type="range"
                    min="0"
                    max="100"
                    :aria-label="t('calibration.slide')"
                  >
                </template>
                <div
                  v-if="previewFailed"
                  class="absolute inset-0 grid place-content-center gap-3 bg-dark-bg/90 p-5 text-center"
                >
                  {{ t('calibration.previewError') }}
                  <Button
                    variant="secondary"
                    @click="retry++"
                  >
                    {{ t('calibration.retry') }}
                  </Button>
                </div>
                <Loader2
                  v-else-if="pending && !previewReady"
                  class="absolute bottom-3 right-3 h-5 w-5 animate-spin text-primary"
                />
              </div>
              <div
                v-if="step === 2"
                class="flex items-center justify-center gap-4 p-3"
              >
                <button
                  :aria-label="t('calibration.prev')"
                  class="control-tooltip"
                  :data-tooltip="t('player.previousFrame')"
                  aria-keyshortcuts="ArrowLeft"
                  @click="move(-1)"
                >
                  <SkipBack class="h-4 w-4" />
                </button>
                <button
                  :aria-label="t(playing ? 'calibration.pause' : 'calibration.play')"
                  class="control-tooltip rounded-full bg-white/10 p-2"
                  :data-tooltip="t(playing ? 'player.pause' : 'player.play')"
                  aria-keyshortcuts="Space"
                  @click="playing = !playing"
                >
                  <Pause
                    v-if="playing"
                    class="h-4 w-4"
                  /><Play
                    v-else
                    class="h-4 w-4"
                  />
                </button>
                <button
                  :aria-label="t('calibration.nextFrame')"
                  class="control-tooltip"
                  :data-tooltip="t('player.nextFrame')"
                  aria-keyshortcuts="ArrowRight"
                  @click="move(1)"
                >
                  <SkipForward class="h-4 w-4" />
                </button>
                <span class="text-xs tabular-nums text-gray-300">{{ frameIndex + 1 }} / {{ current.frames.length }}</span>
                <input
                  v-model.number="frameIndex"
                  :max="current.frames.length - 1"
                  min="0"
                  type="range"
                  :aria-label="t('calibration.frame')"
                  class="w-1/3 accent-primary"
                  @input="playing = false"
                >
              </div>
            </div>

            <section
              v-if="step === 1"
              class="options"
            >
              <h2 class="text-lg font-semibold">
                {{ t('calibration.which') }}
              </h2>
              <div class="flex flex-wrap gap-2">
                <button
                  class="chip"
                  :class="{ active: useSeed }"
                  :disabled="!seeds.length"
                  @click="useSeed = true"
                >
                  {{ t('calibration.seed') }} · {{ seeds.length }}
                </button>
                <button
                  class="chip"
                  :class="{ active: !useSeed }"
                  @click="useSeed = false"
                >
                  {{ t('calibration.frame') }}
                </button>
              </div>
              <div
                v-if="useSeed"
                class="space-y-2"
              >
                <button
                  v-for="(seed, index) in seeds"
                  :key="seed.key"
                  class="chip flex w-full items-center gap-3 text-left"
                  :class="{ active: seedIndex === index }"
                  @click="seedIndex = index"
                >
                  <img
                    class="checker h-16 w-28 flex-none rounded object-contain"
                    :src="seed.url"
                    :alt="seed.actions.join(', ')"
                  >
                  <span class="break-words">{{ seed.actions.join(' · ') }}<small class="mt-1 block text-gray-400">{{ seed.width }} × {{ seed.height }}</small></span>
                </button>
              </div>
              <template v-else>
                <p
                  v-if="!seeds.length"
                  class="text-xs text-gray-400"
                >
                  {{ t('calibration.missing') }}
                </p>
                <div class="flex flex-wrap gap-2">
                  <button
                    v-for="action in available"
                    :key="action.projectId"
                    class="chip"
                    :class="{ active: source === action }"
                    @click="selectSource(action)"
                  >
                    {{ action.name }}
                  </button>
                </div>
                <div class="grid grid-cols-4 gap-2">
                  <button
                    v-for="(frame, index) in source.frames"
                    :key="frame.key"
                    class="checker relative overflow-hidden rounded-md border-2"
                    :class="index === sourceIndex ? 'border-primary' : 'border-transparent'"
                    @click="sourceIndex = index"
                  >
                    <img
                      class="h-20 w-full object-contain"
                      loading="lazy"
                      :src="frame.url"
                      :alt="t('calibration.current', { n: index + 1 })"
                    >
                    <span class="absolute bottom-0 left-0 bg-black/70 px-1 text-xs">{{ index + 1 }}</span>
                  </button>
                </div>
              </template>
              <p class="text-xs leading-5 text-gray-400">
                {{ t('calibration.hint') }}
              </p>
            </section>

            <section
              v-else
              class="options"
            >
              <h2 class="text-lg font-semibold">
                {{ t('calibration.slide') }}
              </h2>
              <div class="flex items-center gap-3">
                <img
                  class="checker h-14 w-20 rounded object-contain"
                  :src="referenceUrl"
                  :alt="referenceLabel"
                >
                <div class="min-w-0 flex-1 truncate">
                  {{ referenceLabel }}
                </div>
                <button
                  class="text-primary"
                  @click="back"
                >
                  {{ t('calibration.change') }}
                </button>
              </div>
              <Slider
                v-model="strength"
                :label="t('calibration.strength')"
                :value-formatter="n => n + '%'"
              />
              <div>
                <h3 class="mb-2">
                  {{ t('calibration.apply') }}
                </h3>
                <div
                  v-for="action in actions"
                  :key="action.projectId"
                  class="flex items-center gap-3 rounded-md px-3"
                  :class="current === action ? 'bg-primary/10 text-primary' : 'text-gray-300'"
                >
                  <input
                    v-model="enabled"
                    :value="action.projectId"
                    :aria-label="action.name"
                    :disabled="!action.frames.length"
                    type="checkbox"
                    class="h-4 w-4 accent-primary"
                  >
                  <button
                    class="flex min-w-0 flex-1 items-center justify-between gap-2 py-2 text-left"
                    :disabled="!action.frames.length"
                    @click="selectAction(action)"
                  >
                    <span class="truncate">{{ action.name }}</span>
                    <small class="flex-none text-gray-400">{{ action.frames.length ? t('calibration.frames', { count: action.frames.length }) : t('calibration.noFrames') }}</small>
                  </button>
                </div>
              </div>
              <p class="text-xs leading-5 text-gray-400">
                {{ t('calibration.skipHint') }}
              </p>
            </section>
          </div>

          <footer class="flex items-center justify-between gap-3 border-t border-white/10 px-5 py-4">
            <Button
              variant="secondary"
              :disabled="busy"
              @click="back"
            >
              {{ t('calibration.back') }}
            </Button>
            <span class="truncate text-xs text-gray-400">{{ roleName }}　·　{{ t(mode === 'global' ? 'batchTrim.uniformSize' : 'batchTrim.tightCrop') }}</span>
            <Button
              v-if="step === 1"
              :disabled="!current || loading || loadFailed"
              @click="compare"
            >
              {{ t('calibration.next') }}
            </Button>
            <Button
              v-else
              :loading="busy"
              :disabled="!previewReady || !enabled.length || !strength"
              @click="submit"
            >
              {{ t(busy ? 'calibration.exporting' : 'calibration.output') }}
            </Button>
          </footer>
        </template>
      </DialogPanel>
    </div>
  </Dialog>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { Dialog, DialogPanel, DialogTitle } from '@headlessui/vue';
import { ChevronsLeftRight, Contrast, FolderOutput, Loader2, Palette, Pause, Play, SkipBack, SkipForward, X } from 'lucide-vue-next';
import { useI18n } from 'vue-i18n';
import { api } from '@/api';
import Button from '@/components/common/Button.vue';
import Slider from '@/components/common/Slider.vue';
import type { TrimCalibration, TrimPreview, TrimReferences } from '@/types';
import TrimSteps from './TrimSteps.vue';

type Action = TrimReferences['actions'][number];
const props = defineProps<{ roleName: string; projectIds: string[]; mode: 'global' | 'individual'; busy: boolean }>();
const emit = defineEmits<{ close: []; export: [calibration?: TrimCalibration] }>();
const { t } = useI18n();
const step = ref(0);
const total = ref<number | null>(null);
const checkFailed = ref(false);
const unavailableIds = ref<string[]>([]);
const loading = ref(false);
const loadFailed = ref(false);
const actions = ref<Action[]>([]);
const available = computed(() => actions.value.filter(action => action.frames.length));
const seeds = ref<TrimReferences['seeds']>([]);
const useSeed = ref(false);
const seedIndex = ref(0);
const sourceAction = ref(0);
const source = computed(() => available.value[sourceAction.value]);
const sourceIndex = ref(0);
const actionIndex = ref(0);
const current = computed(() => available.value[actionIndex.value]);
const frameIndex = ref(0);
const enabled = ref<string[]>([]);
const strength = ref(100);
const background = ref(0);
const divider = ref(50);
const playing = ref(false);
const pending = ref(false);
const preview = ref<TrimPreview & { calibrationKey: string }>();
const previewFailed = ref(false);
const retry = ref(0);

const selectedSeed = computed(() => seeds.value[seedIndex.value]);
const referenceUrl = computed(() => useSeed.value ? selectedSeed.value.url : source.value.frames[sourceIndex.value].url);
const referenceLabel = computed(() => useSeed.value
  ? selectedSeed.value.actions.join(' · ')
  : source.value.name + ' · ' + t('calibration.current', { n: sourceIndex.value + 1 }));
const isSkipped = computed(() => !enabled.value.includes(current.value.projectId));
const comparisonTag = computed(() => {
  if (isSkipped.value || !strength.value) return { adjusted: false, opacity: 1 };
  // Swap the single label at zero opacity as the divider crosses the midpoint.
  const distance = divider.value - 50;
  return { adjusted: distance < 0, opacity: Math.min(1, Math.abs(distance) / 15) };
});
const calibration = computed<TrimCalibration>(() => ({
  projectIds: props.projectIds,
  reference: useSeed.value
    ? { kind: 'seed', projectId: selectedSeed.value.projectId, key: selectedSeed.value.key }
    : { kind: 'frame', projectId: source.value.projectId, key: source.value.frames[sourceIndex.value].key },
  strength: strength.value / 100,
  skipped: props.projectIds.filter(id => !enabled.value.includes(id)),
}));
// Another frame can load in the background while the displayed calibration is still valid.
const calibrationKey = computed(() => JSON.stringify(calibration.value));
const previewReady = computed(() => !!preview.value && preview.value.calibrationKey === calibrationKey.value);

async function checkSelection() {
  total.value = null;
  unavailableIds.value = [];
  checkFailed.value = false;
  try {
    const statuses = await api.batchTrim.checkProjects(props.projectIds);
    const usable = new Set(statuses
      .filter(item => (item.status === 'available' || item.status === 'fallback') && item.frameCount > 0)
      .map(item => item.projectId));
    unavailableIds.value = props.projectIds.filter(id => !usable.has(id));
    total.value = statuses.reduce((sum, item) => sum + item.frameCount, 0);
  } catch {
    checkFailed.value = true;
  }
}

onMounted(() => {
  void checkSelection();
  window.addEventListener('keydown', onPreviewKeydown);
});
onBeforeUnmount(() => window.removeEventListener('keydown', onPreviewKeydown));

async function start() {
  step.value = 1;
  if (actions.value.length && available.value.length) return;
  loading.value = true;
  loadFailed.value = false;
  try {
    const data = await api.batchTrim.references(props.projectIds);
    actions.value = data.actions;
    seeds.value = data.seeds;
    useSeed.value = seeds.value.length > 0;
    enabled.value = available.value.map(action => action.projectId);
  } catch {
    loadFailed.value = true;
  } finally {
    loading.value = false;
  }
}

function selectSource(action: Action) {
  sourceAction.value = available.value.indexOf(action);
  sourceIndex.value = 0;
}

function selectAction(action: Action) {
  playing.value = false;
  actionIndex.value = available.value.indexOf(action);
  frameIndex.value = 0;
}

function move(delta: number) {
  playing.value = false;
  const count = current.value.frames.length;
  frameIndex.value = (frameIndex.value + delta + count) % count;
}

function onPreviewKeydown(event: KeyboardEvent) {
  if (step.value !== 2 || props.busy || !current.value || event.defaultPrevented || event.isComposing
    || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  const target = event.target;
  if (target && target instanceof Element && target.closest('input, textarea, select, [contenteditable="true"]')) {
    // Keep arrow keys on the slider, but allow playback after dragging it.
    if (event.key !== ' ' || !target.matches('input[type="range"]')) return;
  }
  if (event.key === ' ') {
    event.preventDefault();
    if (!event.repeat) playing.value = !playing.value;
  } else if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
    event.preventDefault();
    move(event.key === 'ArrowLeft' ? -1 : 1);
  }
}

function close() {
  if (!props.busy) emit('close');
}

function back() {
  if (!props.busy) {
    playing.value = false;
    step.value--;
  }
}

function compare() {
  if (!useSeed.value && current.value === source.value && available.value.length > 1) {
    selectAction(available.value.find(action => action !== source.value)!);
  }
  step.value = 2;
}

function submit() {
  playing.value = false;
  emit('export', calibration.value);
}

// Render at export strength. Ignore obsolete frames after scrubbing or changing reference.
watch([step, actionIndex, frameIndex, strength, enabled, retry], (_, previous, cleanup) => {
  if (step.value !== 2 || props.busy) return;
  const action = current.value;
  const key = action.frames[frameIndex.value].key;
  const options = calibration.value;
  const optionsKey = calibrationKey.value;
  let stale = false;
  previewFailed.value = false;
  pending.value = true;
  if (previous[0] !== step.value || previous[1] !== actionIndex.value) preview.value = undefined;
  const timer = window.setTimeout(async () => {
    try {
      const result = await api.batchTrim.previewColor(action.projectId, key, options);
      if (!stale) preview.value = { ...result, calibrationKey: optionsKey };
    } catch {
      if (!stale) {
        preview.value = undefined;
        previewFailed.value = true;
        playing.value = false;
      }
    } finally {
      if (!stale) pending.value = false;
    }
  }, previous[3] !== strength.value ? 120 : 0);
  cleanup(() => { stale = true; clearTimeout(timer); });
});

watch([playing, pending], (_, __, cleanup) => {
  if (!playing.value || pending.value || step.value !== 2) return;
  const timer = window.setTimeout(() => {
    frameIndex.value = (frameIndex.value + 1) % current.value.frames.length;
  }, 125);
  cleanup(() => clearTimeout(timer));
});
</script>

<style scoped>
.choice {
  @apply flex w-full items-center gap-3 rounded-lg border px-4 py-3 text-left font-medium transition-colors hover:border-primary;
}
.choice small {
  @apply mt-1 block text-sm font-normal text-gray-400;
}
.options {
  @apply space-y-4 overflow-y-auto p-5;
  max-height: min(64vh, 620px);
}
.stage {
  min-height: clamp(235px, 48vh, 490px);
}
.tag {
  @apply pointer-events-none absolute right-3 top-3 z-10 rounded bg-black/75 px-2 py-1 text-xs;
}
.stage img {
  @apply absolute inset-0 h-full w-full object-contain;
}
.checker {
  background: repeating-conic-gradient(#303033 0 25%, #29292c 0 50%) 0 0 / 24px 24px;
}
.chip {
  @apply max-w-full break-all rounded-lg border border-white/15 px-3 py-2 text-gray-300 hover:border-primary/70 disabled:opacity-40;
}
.chip.active {
  @apply border-primary/60 bg-primary/10 text-primary;
}
</style>
