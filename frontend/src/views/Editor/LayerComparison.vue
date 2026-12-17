<template>
  <dialog
    ref="dialog"
    class="m-auto w-[min(94vw,1100px)] rounded-xl border border-dark-border bg-dark-surface p-5 text-gray-100 shadow-xl backdrop:bg-black/75"
    :aria-label="t('step2.aiSplit.compare')"
    @close="emit('close')"
    @keydown.stop
  >
    <div class="flex items-center justify-between gap-4">
      <h3 class="text-base font-semibold">
        {{ t('step2.aiSplit.compare') }}
      </h3>
      <Button
        variant="ghost"
        size="sm"
        @click="dialog?.close()"
      >
        {{ t('step2.aiSplit.closeCompare') }}
      </Button>
    </div>
    <div
      class="my-3 flex gap-2 overflow-x-auto"
      :aria-label="t('step2.aiSplit.chooseCompare')"
    >
      <button
        v-for="item in alternatives"
        :key="item.result_id"
        class="flex max-w-56 shrink-0 items-center gap-2 rounded-lg border bg-dark-bg px-2 py-1 text-sm"
        :class="other === item ? 'border-primary text-white' : 'border-dark-border text-gray-400'"
        :aria-pressed="other === item"
        @click="choose(item)"
      >
        <img
          v-if="thumbs[item.result_id]"
          :src="thumbs[item.result_id]"
          class="size-10 object-contain"
          alt=""
        >
        <span class="truncate">{{ label(item) }}</span>
      </button>
    </div>
    <p
      v-if="other && other.source_fingerprint !== current.source_fingerprint"
      class="mb-3 text-sm text-warning-400"
    >
      {{ t('step2.aiSplit.differentSource') }}
    </p>
    <div class="grid grid-cols-2 gap-3">
      <figure
        v-for="(item, side) in pair"
        :key="item.result_id"
        class="min-w-0"
      >
        <figcaption class="mb-2 truncate text-sm">
          <span class="mr-2 text-gray-400">{{ t(side ? 'step2.aiSplit.otherVersion' : 'step2.aiSplit.currentVersion') }}</span>
          {{ label(item) }}
        </figcaption>
        <div class="grid h-[min(50vh,440px)] place-items-center rounded-lg bg-dark-bg">
          <img
            v-if="urls[side]"
            :src="urls[side]"
            :alt="label(item)"
            class="h-full min-h-0 w-full object-contain"
          >
          <span
            v-else-if="!loading"
            class="text-warning-400"
          >{{ t('step2.aiSplit.missingFrame') }}</span>
        </div>
      </figure>
    </div>
    <div class="mt-4 flex flex-wrap items-center justify-center gap-2">
      <Button
        variant="secondary"
        size="sm"
        @click="move(-1)"
      >
        {{ t('step2.aiSplit.prevFrame') }}
      </Button>
      <Button
        size="sm"
        :disabled="timeline.length < 2"
        @click="toggle"
      >
        {{ t(playing ? 'step2.aiSplit.pause' : 'step2.aiSplit.play') }}
      </Button>
      <Button
        variant="secondary"
        size="sm"
        @click="move(1)"
      >
        {{ t('step2.aiSplit.nextFrame') }}
      </Button>
      <input
        class="min-w-24 flex-1 accent-primary"
        type="range"
        min="0"
        :max="Math.max(0, timeline.length - 1)"
        :value="index"
        :aria-label="t('step2.aiSplit.previewFrame')"
        @input="seek(Number(($event.target as HTMLInputElement).value))"
      >
      <span class="text-xs tabular-nums text-gray-300">{{ filename }} · {{ index + 1 }}/{{ timeline.length }}</span>
    </div>
  </dialog>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@/components/common/Button.vue';
import { api } from '@/api';
import type { LayerResultRecord } from '@/types';

const props = defineProps<{ current: LayerResultRecord; results: LayerResultRecord[]; start: string; fps: number }>();
const emit = defineEmits<{ close: [] }>();
const { t } = useI18n();
const dialog = ref<HTMLDialogElement>();
const alternatives = computed(() => props.results.filter(item => item.result_id !== props.current.result_id));
const selected = ref(alternatives.value[alternatives.value.length - 1]?.result_id);
const other = computed(() => alternatives.value.find(item => item.result_id === selected.value));
const pair = computed(() => other.value ? [props.current, other.value] : [props.current]);
const timeline = computed(() => [...new Set(pair.value.flatMap(item => item.frames))].sort());
const index = ref(Math.max(0, timeline.value.indexOf(props.start)));
const filename = computed(() => timeline.value[index.value]);
const playing = ref(false);
const loading = ref(false);
const thumbs = ref<Record<string, string>>({});
const urls = ref<string[]>([]);
let generation = 0;
let timer: ReturnType<typeof setTimeout> | undefined;

function label(item: LayerResultRecord) {
  return [item.name, item.result_id].filter(Boolean).join(' · ');
}

async function frameUrl(item: LayerResultRecord, name: string) {
  if (!(item.available_frames ?? item.frames).includes(name)) return '';
  try {
    const url = await api.frame.getFrameUrl(`${item.path}/${name}`);
    const image = new Image();
    image.src = url;
    await image.decode();
    return url;
  } catch {
    return '';
  }
}

function schedule() {
  clearTimeout(timer);
  if (playing.value && !loading.value) {
    timer = setTimeout(() => {
      index.value = (index.value + 1) % timeline.value.length;
    }, 1000 / (props.fps || 10));
  }
}

async function refresh() {
  const request = ++generation;
  loading.value = true;
  clearTimeout(timer);
  const both = await Promise.all(pair.value.map(item => frameUrl(item, filename.value)));
  if (request !== generation) return;
  urls.value = both;
  loading.value = false;
  schedule();
}

function toggle() {
  playing.value = !playing.value;
  schedule();
}

function seek(value: number) {
  playing.value = false;
  clearTimeout(timer);
  index.value = value;
}

function move(delta: number) {
  seek((index.value + delta + timeline.value.length) % timeline.value.length);
}

function choose(item: LayerResultRecord) {
  const name = filename.value;
  selected.value = item.result_id;
  seek(Math.max(0, timeline.value.indexOf(name)));
}

onMounted(() => {
  dialog.value?.showModal();
  void refresh();
  for (const item of alternatives.value) {
    const first = (item.available_frames ?? item.frames)[0];
    if (first) void frameUrl(item, first).then(url => { thumbs.value[item.result_id] = url; });
  }
});
watch([filename, other], () => void refresh());
onUnmounted(() => {
  generation++;
  clearTimeout(timer);
});
</script>
