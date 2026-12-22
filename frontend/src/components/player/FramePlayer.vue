<template>
  <div
    ref="containerRef"
    class="relative w-full h-full rounded-lg overflow-hidden select-none [container-type:size]"
    :style="{ backgroundColor: canvasBgColorValue }"
    @wheel="handleWheel"
    @mousedown="handleMouseDown"
    @mousemove="handleMouseMove"
    @mouseup="handleMouseUp"
    @mouseleave="handleMouseUp"
    @auxclick.prevent
  >
    <div class="absolute inset-0 flex">
      <div class="relative min-w-0 flex-1 overflow-hidden">
        <canvas
          v-show="!editing && previewStatus !== 'error' && (!previewing || previewStatus === 'ready') && !missingLeft"
          ref="canvasRef"
          class="absolute top-1/2 left-1/2 max-w-none max-h-none"
          :style="canvasStyle"
          @dragstart.prevent
        />
        <div
          v-if="missingLeft"
          class="missing-frame"
        >
          <span>{{ t('step2.aiSplit.missingFrame') }}</span>
        </div>
      </div>
      <div
        v-if="comparing"
        class="relative min-w-0 flex-1 overflow-hidden"
      >
        <canvas
          v-show="!missingRight"
          ref="rightCanvasRef"
          class="absolute top-1/2 left-1/2 max-w-none max-h-none"
          :style="canvasStyle"
          @dragstart.prevent
        />
        <div
          v-if="missingRight"
          class="missing-frame"
        >
          <span>{{ t('step2.aiSplit.missingFrame') }}</span>
        </div>
      </div>
    </div>
    <div
      v-if="comparing"
      class="pointer-events-none absolute inset-y-0 left-1/2 w-px bg-black/50 shadow-[1px_0_0_rgba(255,255,255,0.4)]"
    />

    <slot />

    <div
      v-if="previewing && previewStatus !== 'ready'"
      class="pointer-events-none absolute inset-0 grid place-items-center"
      role="status"
    >
      <p class="rounded-lg bg-black/80 px-3 py-2 text-sm text-gray-200">
        {{ t(previewStatus === 'error' ? 'step1.candidateUnavailable' : 'step1.candidateLoading') }}
      </p>
    </div>

    <div
      v-else-if="!editing && !comparing && previewStatus === 'error'"
      class="absolute inset-0 grid place-items-center"
      @mousedown.stop
    >
      <div class="rounded-lg bg-black/80 p-4 text-center text-sm text-gray-200">
        <p role="alert">
          {{ t('framePreview.unreadable') }}
        </p>
        <Button
          class="mt-3"
          size="sm"
          data-test="retry-frame-image"
          @click="renderFrame"
        >
          {{ t('framePreview.retry') }}
        </Button>
      </div>
    </div>

    <!-- Info overlay -->
    <div class="pointer-events-none absolute top-4 left-4 z-10 px-3 py-1.5 bg-black/60 rounded-lg text-xs text-gray-300">
      <span>{{ previewFrameIndex ?? currentIndex }} / {{ endFrame }}</span>
      <span class="mx-2">|</span>
      <span>{{ Math.round(zoom * 100) }}%</span>
      <span
        v-if="comparing"
        class="ml-2"
      >{{ currentFrame?.filename }}</span>
    </div>

    <!-- A shared dark surface keeps controls legible over every preview background. -->
    <div
      class="player-tools absolute bottom-4 right-4 z-20 grid gap-2 rounded-xl border border-white/20 bg-black/80 p-1.5 shadow-lg backdrop-blur-sm"
      :class="{ 'with-retouch': retouchEnabled }"
      @mousedown.stop
      @wheel.stop
    >
      <Button
        v-if="retouchEnabled"
        class="control-tooltip control-tooltip--left"
        :variant="activeTool === 'wand' ? 'primary' : 'ghost'"
        size="sm"
        :disabled="toolsDisabled"
        :class="activeTool === 'wand' ? '' : 'text-white hover:bg-white/10 hover:text-white'"
        :data-tooltip="`${t('magicWand.wand')} (W)`"
        :aria-label="t('magicWand.wand')"
        :aria-pressed="activeTool === 'wand'"
        data-test="frame-wand-tool"
        icon-only
        @click="emit('tool', 'wand')"
      >
        <Wand2 class="h-5 w-5" />
      </Button>
      <Button
        v-if="retouchEnabled"
        class="control-tooltip control-tooltip--left"
        :variant="activeTool === 'brush' ? 'primary' : 'ghost'"
        size="sm"
        :disabled="toolsDisabled"
        :class="activeTool === 'brush' ? '' : 'text-white hover:bg-white/10 hover:text-white'"
        :data-tooltip="`${t('magicWand.eraser')} (E)`"
        :aria-label="t('magicWand.eraser')"
        :aria-pressed="activeTool === 'brush'"
        data-test="frame-eraser-tool"
        icon-only
        @click="emit('tool', 'brush')"
      >
        <Eraser class="h-5 w-5" />
      </Button>
      <Button
        class="control-tooltip control-tooltip--left"
        :variant="activeTool === 'browse' ? 'primary' : 'ghost'"
        size="sm"
        :disabled="toolsDisabled"
        :class="activeTool === 'browse' ? '' : 'text-white hover:bg-white/10 hover:text-white'"
        :data-tooltip="t('magicWand.browse')"
        :aria-label="t('magicWand.browse')"
        :aria-pressed="activeTool === 'browse'"
        data-test="frame-browse-tool"
        icon-only
        @click="emit('tool', 'browse')"
      >
        <Hand class="h-5 w-5" />
      </Button>
      <Button
        v-for="control in zoomControls"
        :key="control.action"
        variant="ghost"
        size="sm"
        class="control-tooltip control-tooltip--left text-white hover:bg-white/10 hover:text-white"
        :data-tooltip="t(`magicWand.${control.action}`)"
        :aria-label="t(`magicWand.${control.action}`)"
        icon-only
        @click="control.handler"
      >
        <component
          :is="control.icon"
          class="w-5 h-5"
        />
      </Button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted } from 'vue';
import { storeToRefs } from 'pinia';
import { ZoomIn, ZoomOut, Scan, Wand2, Eraser, Hand } from 'lucide-vue-next';
import { useI18n } from 'vue-i18n';
import { usePlayerStore } from '@/stores/player';
import { api } from '@/api';
import Button from '../common/Button.vue';
import { logEvent } from '@/debug/request-log';

const props = withDefaults(defineProps<{
  keyboardDisabled?: boolean;
  editing?: boolean;
  retouchEnabled?: boolean;
  toolsDisabled?: boolean;
  activeTool?: 'wand' | 'brush' | 'browse';
  previewFrameIndex?: number;
}>(), { activeTool: 'browse' });
const emit = defineEmits<{
  tool: [tool: 'wand' | 'brush' | 'browse'];
  previewStep: [delta: number];
  previewCancel: [];
  previewReady: [frame: number | undefined];
}>();
const { t } = useI18n();
const playerStore = usePlayerStore();
const { currentFrame, zoom, panX, panY, currentIndex, startFrame, endFrame, currentImage, isPlaying, canvasBgColorValue } = storeToRefs(playerStore);
const previewing = computed(() => props.previewFrameIndex !== undefined);
const displayFrame = computed(() => props.previewFrameIndex === undefined
  ? currentFrame.value : playerStore.frames[props.previewFrameIndex]);
const previewStatus = ref<'loading' | 'ready' | 'error'>('loading');

// Refs
const containerRef = ref<HTMLDivElement>();
const canvasRef = ref<HTMLCanvasElement>();
const rightCanvasRef = ref<HTMLCanvasElement>();
const comparing = computed(() => !!displayFrame.value?.comparisonPaths);
const missingLeft = ref(false);
const missingRight = ref(false);
let fitComparison = false;
const isDragging = ref(false);
const dragStart = ref({ x: 0, y: 0 });
const panStart = ref({ x: 0, y: 0 });

// Arrow key repeat for continuous frame stepping
let arrowRepeatTimer: ReturnType<typeof setInterval> | null = null;
let heldArrowKey: string | null = null;

// Canvas style for zoom and pan
const canvasStyle = computed(() => ({
  transform: `translate(-50%, -50%) translate(${panX.value}px, ${panY.value}px) scale(${zoom.value})`,
  imageRendering: 'auto' as const
}));

// Zoom controls
const zoomControls = [
  { action: 'zoomIn', icon: ZoomIn, handler: () => playerStore.zoomIn() },
  { action: 'zoomOut', icon: ZoomOut, handler: () => playerStore.zoomOut() },
  { action: 'reset', icon: Scan, handler: resetCanvasView }
];

function resetCanvasView() {
  playerStore.resetView();
  const container = containerRef.value;
  const left = canvasRef.value;
  const right = rightCanvasRef.value;
  const imageWidth = Math.max(left?.width ?? 0, right?.width ?? 0);
  const imageHeight = Math.max(left?.height ?? 0, right?.height ?? 0);
  if (!container || !imageWidth || !imageHeight) return;
  const { width, height } = container.getBoundingClientRect();
  if (width <= 0 || height <= 0) return;
  // Measure the actual player viewport, excluding the retouch toolbar and playback controls.
  const padding = 32;
  const fitZoom = Math.min(1,
    Math.max(1, (comparing.value ? width / 2 : width) - padding) / imageWidth,
    Math.max(1, height - padding) / imageHeight
  );
  playerStore.setZoom(fitZoom);
}

function drawCachedImage(img: HTMLImageElement, canvas = canvasRef.value) {
  const ctx = canvas?.getContext('2d');
  if (!canvas || !ctx) return;
  if (canvas.width !== img.width) canvas.width = img.width;
  if (canvas.height !== img.height) canvas.height = img.height;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(img, 0, 0);
  previewStatus.value = 'ready';
  if (previewing.value) {
    emit('previewReady', props.previewFrameIndex);
  }
}

// Load and render frame
let renderVersion = 0;
async function renderFrame() {
  const version = ++renderVersion;
  if (!canvasRef.value) return;
  const frame = displayFrame.value;
  previewStatus.value = 'loading';
  if (frame?.comparisonPaths) {
    const [left, right] = await playerStore.loadComparisonPair(frame);
    if (version !== renderVersion || frame !== displayFrame.value || !rightCanvasRef.value) return;
    missingLeft.value = !left;
    missingRight.value = !right;
    if (left) drawCachedImage(left);
    else canvasRef.value.width = canvasRef.value.height = 0;
    if (right) drawCachedImage(right, rightCanvasRef.value);
    else rightCanvasRef.value.width = rightCanvasRef.value.height = 0;
    if (fitComparison && (left || right)) {
      resetCanvasView();
      fitComparison = false;
    }
    return;
  }
  missingLeft.value = missingRight.value = false;
  const canvas = canvasRef.value;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;

  if (previewing.value) {
    emit('previewReady', undefined);
  }

  // If currentImage is set (preview mode), render it
  if (!previewing.value && playerStore.currentImage) {
    renderBase64Image(playerStore.currentImage, undefined, version);
    return;
  }

  if (!frame) return;
  const framePath = frame.path;

  // Fast path: already loaded and cached image element
  const cachedImg = playerStore.imageElementCache.get(framePath);
  if (cachedImg && cachedImg.complete && cachedImg.naturalWidth > 0) {
    drawCachedImage(cachedImg);
    return;
  }

  // Always load the current frame regardless of background preload state.
  // If preload got there first, we load it again to ensure onload triggers canvas draw.
  if (frame.url) {
    playerStore.loadingPaths.add(framePath);
    const img = new Image();
    img.crossOrigin = 'anonymous';
    const frameUrl = frame.url;
    img.onload = () => {
      if (!playerStore.frames.some(frame => frame.path === framePath && frame.url === frameUrl)) return;
      playerStore.imageElementCache.set(framePath, img);
      playerStore.loadingPaths.delete(framePath);
      // Only draw if this frame is still the current one
      if (version === renderVersion && displayFrame.value === frame) {
        drawCachedImage(img);
      }
    };
    img.onerror = () => {
      playerStore.loadingPaths.delete(framePath);
      if (version === renderVersion) void loadFrameViaBase64(version);
    };
    img.src = frameUrl;
  } else void loadFrameViaBase64(version);
}

// Preload surrounding frames so manual stepping is smooth
async function preloadNearbyFrames(centerIndex: number, radius: number) {
  const { frames, frameInterval } = playerStore;
  if (!frames.length) return;
  if (previewing.value) {
    void playerStore.preloadFrames(frames.slice(Math.max(0, centerIndex - 2), centerIndex + 3), 3);
    return;
  }
  const nearby = [];
  for (let offset = 1; offset <= radius; offset++) {
    const next = centerIndex + offset * frameInterval;
    const idx = comparing.value ? next % frames.length : next;
    if (idx < 0 || idx >= frames.length || idx === centerIndex) break;
    const frame = frames[idx];
    if (frame) nearby.push(frame);
  }
  if (nearby.length > 0) {
    playerStore.preloadFrames(nearby, 3);
  }
}

// Fallback: Load frame via base64
async function loadFrameViaBase64(version: number) {
  const framePath = displayFrame.value?.path;
  if (!canvasRef.value || version !== renderVersion) return;
  if (!framePath) {
    previewStatus.value = 'error';
    return;
  }

  try {
    const imageData = await api.frame.getFrameImage(framePath, true);
    renderBase64Image(imageData, framePath, version);
  } catch (e) {
    if (version === renderVersion) previewStatus.value = 'error';
    logEvent(['Failed to load frame via base64:', e].join(' '), 'error');
  }
}

// Render base64 image data
function renderBase64Image(base64Data: string, intendedPath?: string, version = renderVersion) {
  if (version !== renderVersion || !canvasRef.value) return;
  const img = new Image();
  img.onload = () => {
    if (version !== renderVersion || (intendedPath && displayFrame.value?.path !== intendedPath)) return;
    drawCachedImage(img);
  };
  img.onerror = () => {
    if (version !== renderVersion || (intendedPath && displayFrame.value?.path !== intendedPath)) return;
    previewStatus.value = 'error';
    logEvent('Failed to render base64 image', 'error');
  };
  // Ensure proper data URI format
  if (base64Data.startsWith('data:')) {
    img.src = base64Data;
  } else {
    img.src = `data:image/png;base64,${base64Data}`;
  }
}

watch(comparing, active => {
  fitComparison = active;
  if (canvasRef.value) canvasRef.value.width = 0;
}, { immediate: true });

// Watch for frame changes
watch(
  [displayFrame, () => props.previewFrameIndex, currentImage],
  () => {
    renderFrame();
    preloadNearbyFrames(props.previewFrameIndex ?? currentIndex.value, 5);
  },
  { immediate: true }
);

// Watch for playback start to aggressively preload upcoming frames
watch(isPlaying, (playing) => {
  if (playing && !comparing.value) {
    const range = playerStore.frames.slice(startFrame.value, endFrame.value + 1);
    playerStore.preloadFrames(range, 3);
  }
});

// Mouse wheel zoom
function handleWheel(e: WheelEvent) {
  e.preventDefault();
  const container = containerRef.value;
  if (!container || !e.deltaY) return;
  const rect = container.getBoundingClientRect();
  const x = e.clientX - rect.left;
  const center = comparing.value ? (x < rect.width / 2 ? 0.25 : 0.75) : 0.5;
  const pointX = x - rect.width * center;
  const pointY = e.clientY - rect.top - rect.height / 2;
  const oldZoom = zoom.value;
  const delta = e.deltaY > 0 ? 0.9 : 1.1;
  playerStore.setZoom(oldZoom * delta);
  const ratio = zoom.value / oldZoom;
  playerStore.setPan(
    pointX - (pointX - panX.value) * ratio,
    pointY - (pointY - panY.value) * ratio
  );
}

// Drag panning
function handleMouseDown(e: MouseEvent) {
  // Left button or middle button
  if (e.button === 1 || (e.button === 0 && props.activeTool === 'browse')) {
    isDragging.value = true;
    dragStart.value = { x: e.clientX, y: e.clientY };
    panStart.value = { x: panX.value, y: panY.value };
    playerStore.setDragging(true);
    e.preventDefault();
  }
}

function handleMouseMove(e: MouseEvent) {
  if (!isDragging.value) return;

  const dx = e.clientX - dragStart.value.x;
  const dy = e.clientY - dragStart.value.y;

  playerStore.setPan(panStart.value.x + dx, panStart.value.y + dy);
}

function handleMouseUp() {
  isDragging.value = false;
  playerStore.setDragging(false);
}

// Keyboard shortcuts
function startArrowRepeat(key: string) {
  if (arrowRepeatTimer) {
    clearInterval(arrowRepeatTimer);
  }
  heldArrowKey = key;
  arrowRepeatTimer = setInterval(() => {
    if (key === 'ArrowRight') {
      playerStore.nextFrame();
    } else if (key === 'ArrowLeft') {
      playerStore.prevFrame();
    }
  }, 180);
}

function stopArrowRepeat() {
  if (arrowRepeatTimer) {
    clearInterval(arrowRepeatTimer);
    arrowRepeatTimer = null;
  }
  heldArrowKey = null;
}

watch(() => props.keyboardDisabled, (disabled) => { if (disabled) stopArrowRepeat(); });
watch(previewing, (active) => { if (active) stopArrowRepeat(); });

function handleKeydown(e: KeyboardEvent) {
  if (props.keyboardDisabled || e.defaultPrevented || (e.target instanceof Element && e.target.closest('input, textarea, select, [contenteditable="true"]'))) return;
  if (previewing.value && e.key === 'Escape') {
    e.preventDefault();
    emit('previewCancel');
  } else if (previewing.value && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
    e.preventDefault();
    emit('previewStep', e.key === 'ArrowLeft' ? -1 : 1);
  } else if (e.key === ' ') {
    // Keep playback available after a button click, without activating that button again.
    e.preventDefault();
    if (!e.repeat) playerStore.togglePlay();
  } else if (e.key === 'ArrowRight' && !props.editing) {
    e.preventDefault();
    if (heldArrowKey !== 'ArrowRight') {
      playerStore.nextFrame();
      startArrowRepeat('ArrowRight');
    }
  } else if (e.key === 'ArrowLeft' && !props.editing) {
    e.preventDefault();
    if (heldArrowKey !== 'ArrowLeft') {
      playerStore.prevFrame();
      startArrowRepeat('ArrowLeft');
    }
  } else if (props.editing && (e.key === 'ArrowRight' || e.key === 'ArrowLeft')) {
    e.preventDefault();
    if (!e.repeat) {
      if (e.key === 'ArrowRight') playerStore.nextFrame(); else playerStore.prevFrame();
    }
  } else if (e.key === 'ArrowUp') {
    e.preventDefault();
    playerStore.zoomIn();
  } else if (e.key === 'ArrowDown') {
    e.preventDefault();
    playerStore.zoomOut();
  } else if (e.key.toLowerCase() === 'r' && !e.repeat && !e.isComposing
    && !e.ctrlKey && !e.metaKey && !e.altKey && !e.shiftKey && !props.toolsDisabled) {
    e.preventDefault();
    resetCanvasView();
  }
}

function handleKeyup(e: KeyboardEvent) {
  if ((e.key === 'ArrowRight' || e.key === 'ArrowLeft') && heldArrowKey === e.key) {
    stopArrowRepeat();
  }
}

onMounted(() => {
  document.addEventListener('keydown', handleKeydown);
  document.addEventListener('keyup', handleKeyup);
  // Ensure we render the first frame once mounted
  setTimeout(() => {
    renderFrame();
  }, 100);
});

onUnmounted(() => {
  document.removeEventListener('keydown', handleKeydown);
  document.removeEventListener('keyup', handleKeyup);
  stopArrowRepeat();
});
</script>

<style scoped>
/* Reflow the tools when the editing bar or frame list reduces the canvas height. */
@container (height < 326px) {
  .player-tools.with-retouch {
    grid-template-columns: repeat(2, auto);
  }
}

@container (height < 182px) {
  .player-tools {
    grid-auto-flow: column;
  }

  .player-tools.with-retouch {
    grid-template-columns: none;
  }
}

.missing-frame {
  @apply pointer-events-none absolute inset-0 grid place-items-center;
}

.missing-frame span {
  @apply rounded-md bg-black/75 px-3 py-1 text-sm text-white;
}
</style>
