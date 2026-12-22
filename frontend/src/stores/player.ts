/**
 * Player Store - Manages frame player state
 */
import { defineStore } from 'pinia';
import { ref, computed } from 'vue';
import { useProcessStore } from './process';
import { api } from '@/api';
import type { ComparisonResult, Frame } from '@/types';
import { createNavigationGuard } from '@/utils/navigation-guard';
import { extractionFrameIndices } from '@/components/player/timelineMath';

type PlayerFrame = Frame & { comparisonPaths?: string[]; sourceTimelineIndex?: number };
type ComparisonLoad = { images: Promise<(HTMLImageElement | null)[]>; ready: boolean };
const comparisonCacheLimit = 12;

export const usePlayerStore = defineStore('player', () => {
  const navigation = createNavigationGuard();

  // State
  const frames = ref<PlayerFrame[]>([]);
  const comparison = ref<{
    current: ComparisonResult;
    results: ComparisonResult[];
    original: Frame[];
    index: number;
    zoom: number;
    panX: number;
    panY: number;
  } | null>(null);
  const currentIndex = ref(0);
  const isPlaying = ref(false);
  const zoom = ref(1);
  const panX = ref(0);
  const panY = ref(0);
  const useNearest = ref(true); // true = NEAREST (pixel), false = LANCZOS (smooth)
  const isDragging = ref(false);
  const currentImage = ref<string>('');

  // Canvas background color for transparent image preview
  const canvasBgColor = ref<string>('gray'); // gray, green, magenta, white
  const canvasBgColors: Record<string, string> = {
    gray: '#808080',
    green: '#00FF00',
    magenta: '#FF00FF',
    white: '#FFFFFF',
    black: '#000000'
  };

  // Playback settings
  const playbackFps = ref(30);
  let rafId: number | null = null;
  let playStartTime = 0;
  let playStartIndex = 0;

  // 音画同步（票 04）：连续播放（tick）实际推进帧时的回调 hook。
  // 仅 tick() 调用；goToFrame/nextFrame/prevFrame 不触发，故 scrub/步进静音。
  // null = 未注册（默认），不影响既有播放行为。
  let onFrameAdvance: ((prevIndex: number, nextIndex: number) => void) | null = null;

  function setFrameAdvanceHook(fn: ((prevIndex: number, nextIndex: number) => void) | null): void {
    onFrameAdvance = fn;
  }

  // Playback range (from Step1)
  const startFrame = ref(0);
  const endFrame = ref(0);
  const frameInterval = ref(1);
  const playbackFrameIndices = computed(() => {
    const process = useProcessStore();
    return extractionFrameIndices(
      frames.value.length, startFrame.value, endFrame.value, frameInterval.value,
      process.currentStep === 1 ? process.s1Params.frame_overrides : undefined,
    );
  });

  // Image cache for frame playback
  const imageElementCache = new Map<string, HTMLImageElement>();
  const loadingPaths = new Set<string>();
  let imageLoadGeneration = 0;

  // Getters
  const currentFrame = computed(() => frames.value[currentIndex.value]);
  const totalFrames = computed(() => frames.value.length);
  const progress = computed(() =>
    totalFrames.value > 0 ? (currentIndex.value / (totalFrames.value - 1)) * 100 : 0
  );

  // Within range navigation
  const canGoNext = computed(() => currentIndex.value + frameInterval.value <= endFrame.value && currentIndex.value + frameInterval.value < frames.value.length);
  const canGoPrev = computed(() => currentIndex.value - frameInterval.value >= startFrame.value && currentIndex.value - frameInterval.value >= 0);

  // Keep both images tied to one timeline entry, including gaps and failed decodes.
  const comparisonLoads = new Map<PlayerFrame, ComparisonLoad>();

  function loadComparisonPair(frame: PlayerFrame) {
    const cached = comparisonLoads.get(frame);
    if (cached) return cached.images;
    // Limit decoded pairs to a small window even during long playback loops.
    if (comparisonLoads.size >= comparisonCacheLimit) {
      const oldest = comparisonLoads.keys().next().value;
      if (oldest) comparisonLoads.delete(oldest);
    }
    const images = Promise.all((frame.comparisonPaths ?? []).map(async path => {
      if (!path) return null;
      try {
        const image = new Image();
        image.src = await api.frame.getFrameUrl(path);
        await image.decode();
        return image;
      } catch {
        return null;
      }
    }));
    const entry = { images, ready: false };
    comparisonLoads.set(frame, entry);
    void images.then(() => { entry.ready = true; });
    return images;
  }

  // Cache helpers
  async function preloadFrame(frame: Frame) {
    const path = frame.path;
    if (imageElementCache.has(path) || loadingPaths.has(path)) return;
    loadingPaths.add(path);
    const generation = imageLoadGeneration;
    try {
      const url = frame.url || await api.frame.getFrameUrl(path);
      if (generation !== imageLoadGeneration) return;
      const img = new Image();
      img.crossOrigin = 'anonymous';
      await new Promise<void>((resolve, reject) => {
        img.onload = () => resolve();
        img.onerror = () => reject();
        img.src = url;
      });
      if (generation === imageLoadGeneration) imageElementCache.set(path, img);
    } catch {
      // ignore preload errors
    } finally {
      if (generation === imageLoadGeneration) loadingPaths.delete(path);
    }
  }

  async function preloadFrames(framesToLoad: PlayerFrame[], concurrency = 3) {
    const generation = imageLoadGeneration;
    let idx = 0;
    const running = new Set<Promise<unknown>>();

    while (idx < framesToLoad.length || running.size > 0) {
      if (generation !== imageLoadGeneration) return;
      while (running.size < concurrency && idx < framesToLoad.length) {
        const frame = framesToLoad[idx++];
        if (frame.comparisonPaths ? comparisonLoads.get(frame)?.ready
          : imageElementCache.has(frame.path) || loadingPaths.has(frame.path)) continue;
        const task = frame.comparisonPaths ? loadComparisonPair(frame) : preloadFrame(frame);
        running.add(task);
        task.then(() => running.delete(task));
      }
      if (running.size > 0) {
        await Promise.race(running);
      }
    }
  }

  function isFrameCached(path: string) {
    return imageElementCache.has(path);
  }

  // Actions
  function startComparison(current: ComparisonResult, results: ComparisonResult[]) {
    if (comparison.value || results.length < 2) return;
    pause();
    comparison.value = {
      current, results, original: frames.value, index: currentIndex.value,
      zoom: zoom.value, panX: panX.value, panY: panY.value,
    };
  }

  function setComparisonFrames(sequence: PlayerFrame[], index: number) {
    if (!comparison.value) return;
    pause();
    imageLoadGeneration++;
    comparisonLoads.clear();
    imageElementCache.clear();
    loadingPaths.clear();
    frames.value = sequence;
    currentImage.value = '';
    setPlaybackRange(0, sequence.length - 1);
    currentIndex.value = index;
  }

  function closeComparison() {
    const saved = comparison.value;
    if (!saved) return;
    loadFrames(saved.original);
    setPlaybackRange(0, saved.original.length - 1);
    currentIndex.value = saved.index;
  }

  function loadFrames(newFrames: Frame[]) {
    if (comparison.value) {
      pause();
      setZoom(comparison.value.zoom);
      setPan(comparison.value.panX, comparison.value.panY);
      comparisonLoads.clear();
      comparison.value = null;
    }
    // Pending image loads from the previous frame set must not overwrite edited frames.
    imageLoadGeneration += 1;
    imageElementCache.clear();
    loadingPaths.clear();
    frames.value = newFrames;
    currentIndex.value = 0;
    currentImage.value = '';
    // Enter project and immediately preload first 12 frames in background
    if (newFrames.length > 0) {
      const silent = newFrames.slice(0, 12);
      preloadFrames(silent, 3);
    }
  }

  function tick() {
    if (!isPlaying.value) return;
    const elapsed = performance.now() - playStartTime;
    const stepDuration = 1000 / playbackFps.value;
    const selected = playbackFrameIndices.value;
    if (!selected.length) {
      pause();
      return;
    }
    const nextStep = selected.findIndex(frame => frame > playStartIndex);
    const baseStep = nextStep < 0 ? selected.length - 1 : Math.max(0, nextStep - 1);
    const stepCount = baseStep + Math.floor(elapsed / stepDuration);
    const loopedStep = stepCount % selected.length;
    const targetIndex = selected[loopedStep];

    const target = frames.value[targetIndex];
    if (target && (target.comparisonPaths ? comparisonLoads.get(target)?.ready : imageElementCache.has(target.path))) {
      // Target frame is cached, so it is safe to advance.
      const prevIndex = currentIndex.value;
      currentIndex.value = targetIndex;
      // 音画同步 hook：仅在连续播放（tick）实际推进帧时触发。
      if (onFrameAdvance && targetIndex !== prevIndex) {
        onFrameAdvance(prevIndex, targetIndex);
      }
    } else if (targetIndex === currentIndex.value) {
      // Playback is already on the target frame.
    } else {
      if (target?.comparisonPaths) void loadComparisonPair(target);
      // Target frame is not cached; consume a small time slice to avoid severe lag.
      playStartTime += stepDuration;
    }

    rafId = requestAnimationFrame(tick);
  }

  async function play() {
    if (isPlaying.value) return;
    const generation = imageLoadGeneration;
    if (!await navigation.check() || generation !== imageLoadGeneration) return;
    // Hard guard: don't auto-play while any processing task is running
    const processStore = useProcessStore();
    if (processStore.isProcessing) return;
    // Discard any preview image so playback shows actual frames
    currentImage.value = '';

    // Urgent preload: ensure current frame and next 5 frames are cached before starting tick
    const urgent: PlayerFrame[] = [];
    const maxIdx = Math.min(currentIndex.value + 5, frames.value.length - 1, endFrame.value);
    for (let i = currentIndex.value; i <= maxIdx; i++) {
      urgent.push(frames.value[i]);
    }
    if (urgent.length > 0) {
      await preloadFrames(urgent, 3);
    }

    if (generation !== imageLoadGeneration || isPlaying.value) return;
    playStartTime = performance.now();
    playStartIndex = currentIndex.value;
    isPlaying.value = true;
    tick();
  }

  function clearPlayTimer() {
    if (rafId !== null) {
      cancelAnimationFrame(rafId);
      rafId = null;
    }
  }

  function pause() {
    isPlaying.value = false;
    clearPlayTimer();
  }

  function togglePlay() {
    if (isPlaying.value) {
      pause();
    } else {
      play();
    }
  }

  function stop() {
    pause();
    currentIndex.value = playbackFrameIndices.value[0] ?? startFrame.value;
  }

  function goToFrame(index: number) {
    return navigation.run(() => {
      // Manual navigation should preempt any scheduled auto-play frame
      pause();
      // Clamp to valid range and playback range
      const clamped = Math.max(startFrame.value, Math.min(endFrame.value, index));
      if (clamped >= 0 && clamped < frames.value.length) {
        currentIndex.value = clamped;
        // Clear preview image when switching frames
        currentImage.value = '';
      }
    });
  }

  function nextFrame() {
    return navigation.run(() => {
      pause();
      const next = currentIndex.value + 1;
      if (next <= endFrame.value && next < frames.value.length) {
        currentIndex.value = next;
      } else {
        currentIndex.value = startFrame.value;
      }
      // Clear preview image
      currentImage.value = '';
    });
  }

  function prevFrame() {
    return navigation.run(() => {
      pause();
      const prev = currentIndex.value - 1;
      if (prev >= startFrame.value && prev >= 0) {
        currentIndex.value = prev;
      } else {
        currentIndex.value = endFrame.value;
      }
      // Clear preview image
      currentImage.value = '';
    });
  }

  function replaceFrameImage(filename: string, imageDataUrl: string) {
    imageLoadGeneration += 1;
    imageElementCache.clear();
    loadingPaths.clear();
    frames.value = frames.value.map(frame => frame.filename === filename ? { ...frame, url: imageDataUrl } : frame);
    currentImage.value = '';
    void preloadFrames(frames.value.slice(currentIndex.value, currentIndex.value + 6), 3);
  }

  function setZoom(newZoom: number) {
    zoom.value = Math.max(0.1, Math.min(newZoom, 5));
  }

  function zoomIn() {
    setZoom(zoom.value * 1.2);
  }

  function zoomOut() {
    setZoom(zoom.value / 1.2);
  }

  function setPan(x: number, y: number) {
    panX.value = x;
    panY.value = y;
  }

  function resetView() {
    zoom.value = 1;
    panX.value = 0;
    panY.value = 0;
  }

  function setDragging(dragging: boolean) {
    isDragging.value = dragging;
  }

  function setCurrentImage(base64Image: string) {
    currentImage.value = base64Image;
  }

  function setPlaybackFps(fps: number) {
    playbackFps.value = Math.max(1, Math.min(fps, 60));
    // Restart RAF so new FPS takes effect immediately without resetting position
    if (isPlaying.value) {
      clearPlayTimer();
      playStartIndex = currentIndex.value;
      playStartTime = performance.now();
      tick();
    }
  }

  function setInterpolation(nearest: boolean) {
    useNearest.value = nearest;
  }

  function setPlaybackRange(start: number, end: number, interval: number = 1) {
    const maxIdx = Math.max(0, frames.value.length - 1);
    let s = Math.max(0, Math.min(start, maxIdx));
    let e = Math.max(0, Math.min(end, maxIdx));
    // 防御：start > end（如切换步骤后加载到 output 而 s1Params 仍是源帧空间，或 end 被压到 start 之下）
    // 时回退到播放全部已加载帧，避免非法范围导致 tick 的 totalStepsInRange 为负、无法播放。
    if (s > e) {
      s = 0;
      e = maxIdx;
    }
    startFrame.value = s;
    endFrame.value = e;
    frameInterval.value = Math.max(1, interval);

    // Reset to start of range
    currentIndex.value = playbackFrameIndices.value[0] ?? s;
  }

  function setCanvasBgColor(color: string) {
    if (canvasBgColors[color]) {
      canvasBgColor.value = color;
    }
  }

  const canvasBgColorValue = computed(() => canvasBgColors[canvasBgColor.value]);

  return {
    // State
    frames,
    currentIndex,
    isPlaying,
    zoom,
    panX,
    panY,
    useNearest,
    isDragging,
    currentImage,
    playbackFps,
    startFrame,
    endFrame,
    frameInterval,
    playbackFrameIndices,
    canvasBgColor,
    canvasBgColors,
    // Cache (exposed for FramePlayer rendering)
    imageElementCache,
    loadingPaths,
    preloadFrames,
    isFrameCached,
    // Getters
    currentFrame,
    totalFrames,
    progress,
    canGoNext,
    canGoPrev,
    canvasBgColorValue,
    // Actions
    comparison,
    startComparison,
    setComparisonFrames,
    closeComparison,
    loadComparisonPair,
    loadFrames,
    play,
    pause,
    togglePlay,
    stop,
    goToFrame,
    nextFrame,
    prevFrame,
    setZoom,
    zoomIn,
    zoomOut,
    setPan,
    resetView,
    setDragging,
    setCurrentImage,
    setPlaybackFps,
    setInterpolation,
    setPlaybackRange,
    setCanvasBgColor,
    clearPlayTimer,
    setFrameAdvanceHook,
    replaceFrameImage,
    setNavigationGuard: navigation.set
  };
});
