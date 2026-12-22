import { reactive } from 'vue';
import type { LayerSplitRequest, LayerSplitResult } from '@/types';

/** 平台用户每帧预扣积分（1 输入 + 2 输出，≤261万像素档）。 */
export const LAYER_SPLIT_PRECHARGE_CREDITS = 60;

export interface LayerSplitFrameTarget {
  path: string;
  filename: string;
}

export interface LayerSplitRunnerDeps {
  splitFrame: (request: LayerSplitRequest) => Promise<LayerSplitResult>;
}

/**
 * 步骤 2 AI 拆层的逐帧执行器：顺序提交、可取消、累计实结积分。
 * 失败即停并报告帧名；已完成的帧保留在磁盘上。
 */
export function useLayerSplit(deps: LayerSplitRunnerDeps) {
  const state = reactive({
    running: false,
    stopping: false,
    current: 0,
    total: 0,
    settledCredits: 0,
    completed: false,
    cancelled: false,
    error: null as string | null,
  });

  async function run(frames: LayerSplitFrameTarget[], outDirFor: (frame: LayerSplitFrameTarget) => string, prompt: string) {
    if (state.running || frames.length === 0) return;
    Object.assign(state, {
      running: true,
      stopping: false,
      current: 0,
      total: frames.length,
      settledCredits: 0,
      completed: false,
      cancelled: false,
      error: null,
    });
    for (const frame of frames) {
      if (state.stopping) break;
      try {
        const result = await deps.splitFrame({ image_path: frame.path, out_dir: outDirFor(frame), prompt });
        if (!result.success) {
          state.error = `${frame.filename}: ${result.error.message}`;
          break;
        }
        state.settledCredits += result.billing.settled_credits;
      } catch (error) {
        state.error = `${frame.filename}: ${error instanceof Error ? error.message : String(error)}`;
        break;
      }
      state.current += 1;
    }
    state.running = false;
    state.cancelled = state.stopping && state.error === null;
    state.completed = state.error === null && !state.stopping;
    state.stopping = false;
  }

  function cancel() {
    if (state.running) state.stopping = true;
  }

  return { state, run, cancel };
}
