<template>
  <section :aria-label="t('projectCreate.videoFile')">
    <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
      <div
        class="flex flex-wrap gap-1 rounded-lg border border-dark-border bg-dark-bg p-1"
        role="group"
        :aria-label="t('projectCreate.videoFile')"
      >
        <button
          v-for="source in sources"
          :key="source"
          type="button"
          class="rounded-md px-3 py-1.5 text-sm transition-colors focus-visible:ring-2 focus-visible:ring-primary"
          :class="filter === source ? 'bg-primary/15 font-medium text-primary' : 'text-gray-400 hover:text-white'"
          :aria-pressed="filter === source"
          :disabled="disabled"
          @click="setFilter(source)"
        >
          {{ sourceLabel(source) }}
        </button>
      </div>
      <div class="flex items-center gap-2">
        <Button
          icon-only
          variant="ghost"
          :tooltip="t('aiCreation.sourceMedia.refresh')"
          :disabled="loading || disabled"
          @click="emit('reload')"
        >
          <RefreshCw
            class="h-4 w-4"
            :class="{ 'animate-spin': loading }"
            aria-hidden="true"
          />
        </Button>
        <Button
          variant="secondary"
          :disabled="disabled"
          @click="emit('browse')"
        >
          <FolderOpen
            class="mr-2 h-4 w-4"
            aria-hidden="true"
          />
          {{ t('projectCreate.chooseLocal') }}
        </Button>
      </div>
    </div>

    <p
      v-if="failed"
      role="alert"
      class="mb-3 text-sm text-warning"
    >
      {{ t('projectCreate.loadVideosFailed') }}
    </p>
    <div
      v-if="pageVideos.length"
      class="grid grid-cols-2 gap-3 sm:grid-cols-3"
    >
      <div
        v-for="video in pageVideos"
        :key="video.key"
        class="relative min-w-0"
        @mouseenter="hover(video.key)"
        @mouseleave="leave"
      >
        <button
          type="button"
          class="block h-full w-full overflow-hidden rounded-xl border bg-dark-bg text-left transition-colors focus-visible:ring-2 focus-visible:ring-primary"
          :class="selected?.key === video.key ? 'border-primary ring-1 ring-primary' : 'border-dark-border hover:border-gray-500'"
          :aria-pressed="selected?.key === video.key"
          :disabled="disabled"
          @click="emit('select', video.key)"
        >
          <span class="relative block aspect-video overflow-hidden bg-black/30">
            <video
              v-if="preview === video.key"
              :src="video.url"
              :poster="video.poster || undefined"
              class="h-full w-full object-contain"
              muted
              autoplay
              loop
              playsinline
              aria-hidden="true"
              @error="stopPreview"
            />
            <img
              v-else-if="video.poster && !brokenPosters.has(video.url)"
              :src="video.poster"
              class="h-full w-full object-contain"
              alt=""
              draggable="false"
              @error="brokenPosters.add(video.url)"
            >
            <video
              v-else
              :src="video.url"
              class="h-full w-full object-contain"
              muted
              playsinline
              preload="metadata"
              aria-hidden="true"
            />
            <span
              v-if="durationLabel(video.duration)"
              class="absolute bottom-2 right-2 rounded bg-black/70 px-1.5 py-0.5 font-mono text-xs text-white"
            >{{ durationLabel(video.duration) }}</span>
            <span
              v-if="selected?.key === video.key"
              class="absolute right-2 top-2 rounded-full bg-primary p-1 text-dark-bg shadow"
            >
              <Check
                class="h-3.5 w-3.5"
                :stroke-width="3"
                aria-hidden="true"
              />
            </span>
          </span>
          <span
            class="flex flex-wrap items-center justify-between gap-1 px-2.5 py-2 text-xs"
            :class="selected?.key === video.key ? 'bg-primary/10 text-primary' : 'text-gray-300'"
          >
            <span class="inline-flex items-center gap-1">
              <component
                :is="video.source === 'generated' ? Sparkles : Folder"
                class="h-3.5 w-3.5"
                aria-hidden="true"
              />
              {{ sourceLabel(video.source) }}
            </span>
            <time
              class="tabular-nums text-gray-400"
              :datetime="video.date"
            >{{ formatDate(video.date) }}</time>
          </span>
        </button>
        <button
          type="button"
          class="absolute left-2 top-2 grid h-7 w-7 place-items-center rounded-full bg-black/65 text-white hover:bg-black focus-visible:ring-2 focus-visible:ring-primary"
          :aria-label="[t(preview === video.key ? 'calibration.pause' : 'calibration.play'), sourceLabel(video.source), formatDate(video.date)].join(' ')"
          :disabled="disabled"
          @click="togglePreview(video.key)"
        >
          <component
            :is="preview === video.key ? Pause : Play"
            class="h-3.5 w-3.5 fill-current"
            aria-hidden="true"
          />
        </button>
      </div>
    </div>
    <p
      v-else-if="loading || !failed"
      role="status"
      class="rounded-lg border border-dashed border-dark-border px-4 py-8 text-center text-sm text-gray-400"
    >
      {{ t(loading ? 'common.loading' : 'projectCreate.noVideos') }}
    </p>

    <div class="flex flex-wrap items-center justify-between gap-2 py-3 text-xs text-gray-400">
      <div
        class="flex min-w-0 flex-wrap items-center gap-2"
        aria-live="polite"
      >
        <template v-if="localPath">
          <FileVideo
            class="h-4 w-4 shrink-0 text-primary"
            aria-hidden="true"
          />
          <span class="min-w-0 break-all text-gray-200">{{ localPath }}</span>
        </template>
        <template v-else-if="selected">
          <img
            v-if="!selectionVisible && selected.poster && !brokenPosters.has(selected.url)"
            :src="selected.poster"
            class="h-8 w-14 rounded bg-black/30 object-contain"
            alt=""
          >
          <Film
            v-else
            class="h-4 w-4 text-primary"
            aria-hidden="true"
          />
          <template v-if="selectionVisible">
            <span class="text-gray-200">{{ t('projectCreate.selectedVideo') }}</span>
            <span>{{ selectedInfo }}</span>
          </template>
          <template v-else>
            {{ sourceLabel(selected.source) }} · {{ formatDate(selected.date) }}
            <button
              type="button"
              class="py-1 text-primary hover:underline"
              :disabled="disabled"
              @click="locateSelection"
            >
              {{ t('projectCreate.locateSelection') }}
            </button>
          </template>
        </template>
        <span v-else-if="videos.length">{{ t('projectCreate.selectVideo') }}</span>
      </div>
      <nav
        v-if="pageCount > 1"
        class="ml-auto flex flex-wrap items-center gap-1"
        :aria-label="t('projectCreate.videoPagination')"
      >
        <span class="mr-1">{{ t('projectCreate.videoCount', { count: filtered.length }) }}</span>
        <span
          class="sr-only"
          aria-live="polite"
        >{{ t('projectManager.pageStatus', { current: page, total: pageCount }) }}</span>
        <button
          type="button"
          class="page-arrow"
          :disabled="page === 1 || disabled"
          :aria-label="t('projectManager.previousPage')"
          @click="page--"
        >
          <ChevronLeft
            class="h-4 w-4"
            aria-hidden="true"
          />
        </button>
        <button
          v-for="number in pageNumbers"
          :key="number"
          type="button"
          class="h-8 min-w-8 rounded-md px-1.5 tabular-nums"
          :class="page === number ? 'bg-primary/20 font-semibold text-primary' : 'hover:bg-white/5 hover:text-white'"
          :aria-current="page === number ? 'page' : undefined"
          :disabled="disabled"
          @click="page = number"
        >
          {{ number }}
        </button>
        <button
          type="button"
          class="page-arrow"
          :disabled="page === pageCount || disabled"
          :aria-label="t('projectManager.nextPage')"
          @click="page++"
        >
          <ChevronRight
            class="h-4 w-4"
            aria-hidden="true"
          />
        </button>
      </nav>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { Check, ChevronLeft, ChevronRight, FileVideo, Film, Folder, FolderOpen, Pause, Play, RefreshCw, Sparkles } from 'lucide-vue-next';
import type { ProjectVideo } from '@/project-videos';
import Button from '@/components/common/Button.vue';

const props = defineProps<{
  videos: ProjectVideo[];
  selected?: ProjectVideo;
  localPath: string;
  disabled: boolean;
  loading: boolean;
  failed: boolean;
}>();
const emit = defineEmits<{
  select: [key: string];
  browse: [];
  reload: [];
}>();
const { t, locale } = useI18n();
const sources = ['all', 'generated', 'imported'] as const;
type Filter = typeof sources[number];
const filter = ref<Filter>('all');
const page = ref(1);
const pageSize = 6;
const filtered = computed(() => filter.value === 'all'
  ? props.videos
  : props.videos.filter(video => video.source === filter.value));
const pageCount = computed(() => Math.max(1, Math.ceil(filtered.value.length / pageSize)));
const pageVideos = computed(() => filtered.value.slice((page.value - 1) * pageSize, page.value * pageSize));
const pageNumbers = computed(() => {
  const start = Math.max(1, Math.min(page.value - 2, pageCount.value - 4));
  return Array.from({ length: Math.min(pageCount.value, 5) }, (_, i) => start + i);
});
const selectionVisible = computed(() => pageVideos.value.some(video => video.key === props.selected?.key));
const selectedInfo = computed(() => {
  const video = props.selected;
  if (!video) return '';
  const details = [video.resolution, video.fps && `${video.fps} fps`, durationLabel(video.duration)];
  return details.filter(Boolean).join(' · ') || formatDate(video.date);
});

watch(pageCount, count => { page.value = Math.min(page.value, count); });

function setFilter(source: Filter) {
  if (filter.value === source) return;
  filter.value = source;
  page.value = 1;
}

function locateSelection() {
  const video = props.selected;
  if (!video) return;
  if (filter.value !== 'all' && filter.value !== video.source) filter.value = 'all';
  const index = filtered.value.findIndex(item => item.key === video.key);
  if (index >= 0) page.value = Math.floor(index / pageSize) + 1;
}

function sourceLabel(source: Filter) {
  return t(`projectCreate.${source}Videos`);
}

function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleString(locale.value, {
    month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  });
}

function durationLabel(seconds?: number | null) {
  if (!seconds || !Number.isFinite(seconds) || seconds <= 0) return '';
  const total = Math.ceil(seconds);
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`;
}

const brokenPosters = ref(new Set<string>());
const preview = ref('');
let hoverTimer: ReturnType<typeof setTimeout> | undefined;
let pinned = false;

function hover(key: string) {
  if (pinned || props.disabled || !window.matchMedia('(hover: hover) and (prefers-reduced-motion: no-preference)').matches) return;
  hoverTimer = setTimeout(() => { preview.value = key; }, 250);
}

function leave() {
  clearTimeout(hoverTimer);
  if (!pinned) preview.value = '';
}

function togglePreview(key: string) {
  clearTimeout(hoverTimer);
  preview.value = preview.value === key ? '' : key;
  pinned = Boolean(preview.value);
}

function stopPreview() {
  pinned = false;
  leave();
}

watch([page, filter, () => props.disabled], stopPreview);
onBeforeUnmount(stopPreview);
</script>

<style scoped>
.page-arrow {
  @apply grid h-8 w-8 place-items-center rounded-md border border-dark-border hover:bg-white/5 hover:text-white disabled:opacity-40;
}
</style>
