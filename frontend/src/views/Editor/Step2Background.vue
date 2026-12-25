<template>
  <StepPanel>
    <div>
      <h2 class="text-lg font-semibold text-white mb-1">
        {{ t('step2.title') }}
      </h2>
      <p class="text-sm text-gray-500">
        {{ t('step2.description') }}
      </p>
    </div>

    <div class="space-y-2">
      <span
        class="block text-sm font-medium text-gray-300"
        :class="{ 'pr-44': isAiModel && cloudModelName }"
      >{{ t('step2.method') }}</span>
      <div
        class="flex gap-1.5"
        role="group"
        :aria-label="t('step2.method')"
      >
        <button
          v-for="option in modelOptions"
          :key="option.value"
          type="button"
          class="relative flex min-w-0 flex-1 flex-col items-center gap-1.5 rounded-lg border px-1 py-2 text-xs transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white disabled:cursor-not-allowed disabled:opacity-30"
          :class="selectedModel === option.value
            ? 'border-primary bg-primary/15 text-primary-200'
            : 'border-white/15 bg-dark-bg text-gray-300 hover:border-white/30 hover:bg-white/5 hover:text-white'"
          :disabled="isProcessing || batchBusy"
          :aria-pressed="selectedModel === option.value"
          :data-test="`background-model-${option.value}`"
          @click="setModel(option.value)"
        >
          <component
            :is="option.icon"
            class="size-5"
            aria-hidden="true"
          />
          <span class="max-w-full break-words text-balance">{{ option.label }}</span>
          <Check
            v-if="selectedModel === option.value"
            class="absolute right-1 top-1 size-3.5 rounded-full bg-primary p-0.5 text-dark-bg"
            :stroke-width="3"
            aria-hidden="true"
          />
          <span
            v-if="option.value === 'ai-layer-split' && isAiModel && cloudModelName"
            :key="modelCue"
            class="pointer-events-none absolute bottom-full right-4 flex w-max items-start gap-1 font-normal text-primary"
            :class="{ 'model-cue': modelCue > 0 }"
          >
            <span
              class="-mt-0.5 max-w-28 truncate"
              data-test="cloud-model-name"
            >{{ cloudModelName }}</span>
            <svg
              class="h-7 w-[34px] shrink-0"
              viewBox="0 0 34 28"
              fill="none"
              stroke="currentColor"
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="1.7"
              aria-hidden="true"
            >
              <path
                pathLength="1"
                d="M31 26 C29 14 18 4.5 3 6"
              />
              <path
                pathLength="1"
                d="M11 1.5 Q7 4.5 2.5 6 Q6.5 8 10 12"
              />
            </svg>
          </span>
        </button>
      </div>
    </div>

    <ModelStatusCard
      v-if="!isAiModel && shouldShowModelStatus"
      :key="selectedModel"
      :status="modelStatus"
      @retry="processStore.retryModel($event)"
      @cancel="processStore.cancelModelDownload()"
    />

    <GpuRuntimeCard
      v-if="selectedModel.endsWith('-onnx')"
      :model="selectedModel"
      :model-ready="modelStatus.phase === 'ready'"
      :cpu-running="taskStatus?.step === 2 && taskStatus.status === 'running' && taskStatus.execution_device === 'cpu'"
    />

    <!-- Canvas Background Color Selector -->
    <div class="space-y-2">
      <label class="block text-sm font-medium text-gray-300">{{ t('step2.previewBgColor') }}</label>
      <PreviewColors />
      <LayerResultTools
        v-if="currentToolResult"
        :key="currentToolResult.path"
        :current="currentToolResult"
        :results="comparisonResults"
      />
    </div>

    <!-- Alpha Matting toggle -->
    <div
      v-if="selectedModel === 'u2net'"
      class="flex items-center justify-between"
    >
      <label class="text-sm font-medium text-gray-300">{{ t('step2.alphaMatting') }}</label>
      <div class="flex items-center gap-2">
        <button
          v-if="s2Params.alpha_matting"
          type="button"
          class="text-xs text-gray-400 hover:text-primary transition-colors flex items-center gap-1 icon-button control-tooltip"
          :aria-label="t('buttonHints.resetMatting')"
          :data-tooltip="t('buttonHints.resetMatting')"
          data-test="reset-alpha-matting"
          @click="resetAlphaMattingParams"
        >
          <RotateCcw
            class="h-5 w-5"
            aria-hidden="true"
          />
        </button>
        <Switch
          v-model="s2Params.alpha_matting"
          :aria-label="t('step2.alphaMatting')"
        />
      </div>
    </div>

    <!-- Alpha Matting settings (conditional) -->
    <div
      v-if="selectedModel === 'u2net' && s2Params.alpha_matting"
      class="space-y-4 pl-4 border-l-2 border-dark-border"
    >
      <!-- Alpha matting erode size -->
      <div class="space-y-2">
        <div class="flex justify-between items-center">
          <label class="block text-sm font-medium text-gray-400">{{ t('step2.erodeSize') }}</label>
          <Input
            v-model.number="s2Params.alpha_matting_erode_size"
            :aria-label="t('step2.erodeSize')"
            type="number"
            min="0"
            max="20"
            class="w-20"
            @keydown="onInputKeydown"
          />
        </div>
        <input
          v-model.number="s2Params.alpha_matting_erode_size"
          :aria-label="t('step2.erodeSize')"
          type="range"
          min="0"
          max="20"
          step="1"
          class="w-full h-2 bg-dark-border rounded-lg appearance-none cursor-pointer [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:w-4 [&::-webkit-slider-thumb]:h-4 [&::-webkit-slider-thumb]:bg-primary [&::-webkit-slider-thumb]:rounded-full"
        >
        <p class="text-xs text-gray-500">
          {{ t('step2.erodeHint') }}
        </p>
      </div>

      <!-- Background threshold -->
      <div class="space-y-2">
        <div class="flex justify-between items-center">
          <label class="block text-sm font-medium text-gray-400">{{ t('step2.bgThreshold') }}</label>
          <Input
            v-model.number="s2Params.alpha_matting_background_threshold"
            :aria-label="t('step2.bgThreshold')"
            type="number"
            min="0"
            max="255"
            class="w-20"
            @keydown="onInputKeydown"
          />
        </div>
        <input
          v-model.number="s2Params.alpha_matting_background_threshold"
          :aria-label="t('step2.bgThreshold')"
          type="range"
          min="0"
          max="255"
          step="1"
          class="w-full h-2 bg-dark-border rounded-lg appearance-none cursor-pointer [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:w-4 [&::-webkit-slider-thumb]:h-4 [&::-webkit-slider-thumb]:bg-primary [&::-webkit-slider-thumb]:rounded-full"
        >
        <p class="text-xs text-gray-500">
          {{ t('step2.bgThresholdHint') }}
        </p>
      </div>

      <!-- Foreground threshold -->
      <div class="space-y-2">
        <div class="flex justify-between items-center">
          <label class="block text-sm font-medium text-gray-400">{{ t('step2.fgThreshold') }}</label>
          <Input
            v-model.number="s2Params.alpha_matting_foreground_threshold"
            :aria-label="t('step2.fgThreshold')"
            type="number"
            min="100"
            max="250"
            class="w-20"
            @keydown="onInputKeydown"
          />
        </div>
        <input
          v-model.number="s2Params.alpha_matting_foreground_threshold"
          :aria-label="t('step2.fgThreshold')"
          type="range"
          min="100"
          max="250"
          step="5"
          class="w-full h-2 bg-dark-border rounded-lg appearance-none cursor-pointer [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:w-4 [&::-webkit-slider-thumb]:h-4 [&::-webkit-slider-thumb]:bg-primary [&::-webkit-slider-thumb]:rounded-full"
        >
        <p class="text-xs text-gray-500">
          {{ t('step2.fgThresholdHint') }}
        </p>
      </div>
    </div>

    <!-- Edge Defringe -->
    <div
      v-if="isBiRefNet(selectedModel)"
      class="space-y-4"
    >
      <div class="flex items-center justify-between">
        <label class="text-sm font-medium text-gray-300">{{ t('step2.defringe') }}</label>
        <Switch
          v-model="s2Params.defringe_enabled"
          :aria-label="t('step2.defringe')"
        />
      </div>
      <div
        v-if="s2Params.defringe_enabled"
        class="space-y-4 pl-4 border-l-2 border-dark-border"
      >
        <label
          v-for="field in defringeFields"
          :key="field.key"
          class="flex items-center justify-between gap-3 text-sm text-gray-400"
        >
          <span>{{ t(field.label) }}</span>
          <input
            v-model.number="s2Params[field.key]"
            type="number"
            :min="field.min"
            :max="field.max"
            :step="field.step"
            :aria-label="t(field.label)"
            class="w-20 rounded-lg border border-dark-border bg-dark-surface px-2 py-1.5 text-center text-gray-100"
            @keydown="onInputKeydown"
          >
        </label>
      </div>
      <p class="text-xs text-gray-500">
        {{ t('step2.defringeHint') }}
      </p>
    </div>

    <div
      v-if="taskStatus?.step === 2 && taskStatus.gpu_fallback"
      role="status"
      class="p-3 text-sm text-warning-400 border border-warning-400/30 rounded-lg"
    >
      <p>{{ t(`gpuTask.${taskStatus.gpu_fallback.code}`, t('gpuTask.unknown')) }}</p>
      <p>{{ t(`gpuTask.${taskStatus.status === 'pending' ? 'running' : taskStatus.status}`) }}</p>
    </div>

    <!-- Error Message -->
    <div
      v-if="taskStatus?.step === 2 && taskStatus.error"
      class="p-3 bg-danger-500/10 border border-danger-500/30 rounded-lg"
    >
      <div class="flex items-start gap-2 text-danger-500">
        <X class="w-5 h-5 mt-0.5 flex-shrink-0" />
        <div class="text-sm break-all">
          {{ taskStatus.error }}
        </div>
      </div>
    </div>

    <!-- Status -->
    <div
      v-else-if="!isAiModel && isStepCompleted && !previewUnavailable"
      class="p-3 bg-success-500/10 border border-success-500/30 rounded-lg"
    >
      <div class="flex items-center gap-2 text-success-500">
        <CheckCircle class="w-5 h-5" />
        <span class="text-sm">{{ t('step2.completed') }}</span>
      </div>
      <p class="text-xs text-gray-500 mt-1">
        {{ t('step2.resultCount', { count: stepStatus?.count ?? 0, model: backgroundModelName(stepStatus?.result_model ?? 'u2net') }) }}{{ processingTimeText }}
      </p>
    </div>

    <p
      v-if="stepStatus?.count && stepStatus.source_matches === false && !isProcessing && !batchBusy"
      class="text-xs text-warning-400"
    >
      {{ t('step2.outdatedCutout') }}
    </p>

    <div
      v-if="isAiModel"
      class="space-y-3"
      data-test="ai-split-panel"
    >
      <div
        v-if="aiResults.length"
        class="space-y-2"
      >
        <span class="block text-sm font-medium text-gray-300">{{ t('step2.aiSplit.history') }}</span>
        <Select
          :model-value="selectedAiResult"
          :options="historyOptions"
          :disabled="batchBusy"
          :aria-label="t('step2.aiSplit.history')"
          data-test="ai-result-history"
          @update:model-value="selectAiResult(String($event))"
        />
      </div>

      <div class="space-y-2">
        <span class="block text-sm font-medium text-gray-300">{{ t('aiCreation.generationSource') }}</span>
        <Select
          :model-value="generationSource"
          :options="sourceOptions"
          :disabled="batchBusy"
          :aria-label="t('aiCreation.generationSource')"
          data-test="ai-split-source"
          @update:model-value="selectSource"
        />
      </div>

      <template v-if="!batchBusy">
        <div
          v-for="batch in visiblePendingBatches"
          :key="batch.batch_id"
          class="space-y-2 rounded-lg border border-dark-border bg-dark-bg p-3 text-xs text-gray-300"
          data-test="ai-pending-batch"
        >
          <div class="flex items-start justify-between gap-2">
            <p class="min-w-0 font-medium text-gray-100">
              {{ t('step2.aiSplit.unfinished', { id: batch.batch_id, done: batch.completed_count, total: batch.completed_count + batch.remaining.length }) }}
              <span
                v-if="batch.retry_frame"
                class="block break-all"
              >{{ batch.retry_frame }}</span>
            </p>
            <button
              v-if="batch.unknown_frame"
              type="button"
              class="-my-1 -mr-1 grid h-6 w-6 shrink-0 place-items-center rounded text-gray-400 hover:bg-white/10 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              :aria-label="`${t('step2.aiSplit.close')} ${batch.batch_id}`"
              :title="t('step2.aiSplit.close')"
              data-test="ai-dismiss-warning"
              @click="dismissBatchWarning(batch)"
            >
              <X
                class="h-4 w-4"
                aria-hidden="true"
              />
            </button>
          </div>
          <p
            v-if="batch.unknown_frame"
            class="break-all text-warning-400"
          >
            {{ t('step2.aiSplit.unknown', { frame: batch.unknown_frame }) }}
          </p>
          <template v-else>
            <p v-if="paidFrames(batch)">
              {{ costLabel(paidFrames(batch)) }}
            </p>
            <Button
              :disabled="resumeBatchDisabled(batch)"
              data-test="ai-resume"
              @click="resumeBatch(batch)"
            >
              {{ t(!batch.remaining.length ? 'step2.aiSplit.publishOnly' : isKeySource && paidFrames(batch) ? 'step2.aiSplit.resumeKey' : 'step2.aiSplit.resume') }}
            </Button>
          </template>
        </div>
        <p
          v-if="visiblePendingBatches.length"
          class="text-xs text-gray-400"
        >
          {{ t('step2.aiSplit.fresh') }}
        </p>
      </template>
    </div>

    <template
      v-if="!isAiModel"
      #actions
    >
      <p
        v-if="isStepCompleted"
        class="text-xs text-gray-400"
      >
        {{ t(projectStore.isStepCompleted(3) ? 'step2.replaceWithPostProcess' : 'step2.replaceResult') }}
      </p>
      <p
        v-if="hiddenFrames?.length && visibleFrameCount && !visibilityUpdating"
        class="text-xs text-gray-300"
      >
        {{ t('step2.visibleInputCount', { count: visibleFrameCount }) }}
      </p>
      <p
        v-if="step1Completed && !canProcess && !inputBlocked"
        class="text-center text-xs text-gray-500"
      >
        {{ t('modelStatus.step2Blocked') }}
      </p>
      <Button
        block
        :disabled="!canProcess"
        :tooltip="isStepCompleted ? t('buttonHints.reBackground') : t('buttonHints.background')"
        @click="startProcessing"
      >
        <Wand2 class="w-4 h-4 mr-2" />
        {{ isStepCompleted ? t('step2.reProcess') : t('step2.startProcessing') }}
      </Button>
    </template>
    <template
      v-else
      #actions
    >
      <template v-if="!batchBusy && (aiSplitFrames.length || !sourceFrames.length)">
        <Button
          v-if="retryTarget"
          block
          size="sm"
          variant="secondary"
          class="gap-2 !whitespace-normal"
          :disabled="!canSubmit(1)"
          :tooltip="t('step2.aiSplit.retryHint')"
          data-test="ai-split-retry-frame"
          @click="retryCurrentFrame"
        >
          <RotateCcw
            class="h-4 w-4 shrink-0"
            aria-hidden="true"
          />
          {{ t('step2.aiSplit.retryFrame') }}
          <span
            v-if="isKeySource"
            class="text-xs text-gray-400"
          >{{ t('aiCreation.customApiKey') }}</span>
          <span
            v-else-if="platformSplit.quote"
            class="text-xs text-primary-200"
          >
            {{ t('step2.aiSplit.retryCredits', { credits: platformSplit.quote }) }}
          </span>
        </Button>
        <p
          v-if="!isKeySource && platformLoginRequired"
          class="flex items-center justify-between gap-2 text-xs text-gray-300"
          data-test="ai-split-platform-login-box"
        >
          {{ t('step2.aiSplit.platformLoginHint') }}
          <Button
            size="sm"
            variant="secondary"
            data-test="ai-split-go-login"
            @click="goToPlatformLogin"
          >
            {{ t('step2.aiSplit.goLogin') }}
          </Button>
        </p>
        <button
          v-else-if="isKeySource && showCustomKeyRequired"
          type="button"
          class="text-xs text-primary-200 hover:underline"
          data-test="ai-split-configure-key"
          @click="router.push('/ai-creation/settings')"
        >
          {{ t('aiCreation.configureApiKey') }}
        </button>
        <p
          v-else-if="aiSplitFrames.length"
          class="text-center text-sm text-gray-300"
          data-test="ai-split-estimate"
        >
          {{ costLabel(aiSplitFrames.length) }}
        </p>
        <p
          v-if="aiSplitDisabledHint"
          class="text-xs text-warning-400"
          data-test="ai-split-disabled-hint"
        >
          {{ aiSplitDisabledHint }}
        </p>
      </template>
      <div
        v-if="aiSplitState.running"
        class="space-y-2"
      >
        <div class="w-full h-2 bg-dark-border rounded-full overflow-hidden">
          <div
            class="h-full bg-primary transition-all duration-300 ease-out"
            :style="{ width: `${aiSplitState.total ? (aiSplitState.current / aiSplitState.total) * 100 : 0}%` }"
          />
        </div>
        <p class="text-xs text-gray-500">
          {{ t('step2.aiSplit.progress', { current: aiSplitState.current, total: aiSplitState.total }) }}
        </p>
      </div>
      <p
        v-if="batchBusy"
        class="text-xs text-gray-300"
        role="status"
      >
        {{ t(aiSplitState.stopping ? 'step2.aiSplit.stopping' : 'step2.aiSplit.navigationLocked') }}
      </p>
      <div
        v-if="aiSplitState.error"
        class="max-h-24 overflow-y-auto p-2 text-xs text-danger-100 bg-danger-500/10 border border-danger-500/30 rounded-lg break-all"
      >
        {{ aiSplitState.error }}
      </div>
      <div
        v-else-if="aiSplitState.completed"
        class="p-2 text-xs text-success-500 bg-success-500/10 border border-success-500/30 rounded-lg"
      >
        {{ t('step2.aiSplit.published') }}
      </div>
      <div
        v-else-if="aiSplitState.cancelled"
        class="p-2 text-xs text-warning-400 bg-warning-400/10 border border-warning-400/30 rounded-lg"
      >
        {{ t('step2.aiSplit.cancelled', { current: aiSplitState.current, total: aiSplitState.total }) }}
      </div>
      <div class="flex flex-col gap-2">
        <Button
          :loading="batchBusy"
          block
          :disabled="batchBusy || aiSplitDisabled"
          data-test="ai-split-confirm"
          @click="startAiSplit()"
        >
          {{ t(retryingFrame ? 'step2.aiSplit.retryFrame' : isKeySource ? 'step2.aiSplit.confirmKey' : 'step2.aiSplit.confirm') }}
        </Button>
        <Button
          v-if="aiSplitState.running"
          block
          variant="secondary"
          :loading="aiSplitState.stopping"
          @click="cancelAiSplit"
        >
          {{ t(aiSplitState.stopping ? 'step2.aiSplit.stopPending' : 'common.cancelProcessing') }}
        </Button>
      </div>
    </template>
  </StepPanel>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { storeToRefs } from 'pinia';
import { useI18n } from 'vue-i18n';
import { Check, CheckCircle, Cloud, Layers, RotateCcw, ScanLine, Wand2, X } from 'lucide-vue-next';
import { api } from '@/api';
import LayerResultTools from './LayerResultTools.vue';
import PreviewColors from './PreviewColors.vue';
import { useProjectStore } from '@/stores/project';
import { useProcessStore, step2Defaults } from '@/stores/process';
import { usePlayerStore } from '@/stores/player';
import Button from '@/components/common/Button.vue';
import StepPanel from './StepPanel.vue';
import Select from '@/components/common/Select.vue';
import Switch from '@/components/common/Switch.vue';
import Input from '@/components/common/Input.vue';
import ModelStatusCard from '@/components/editor/ModelStatusCard.vue';
import GpuRuntimeCard from '@/components/editor/GpuRuntimeCard.vue';
import { useConfigStore } from '@/stores/config';
import { useAuthStore } from '@/stores/auth';
import { useRoute, useRouter } from 'vue-router';
import { useLayerSplit } from '@/composables/useLayerSplit';
import {
  buildLayerSplitFramePayload,
  usePlatformLayerSplit,
} from '@/composables/usePlatformLayerSplit';
import type { ComparisonResult, Frame, LayerResultRecord, PendingLayerBatch } from '@/types';
import { backgroundModelName, canStartStep2, isBiRefNet } from '@/model-status';
import { isSeedream55Model, SEEDREAM_55 } from '@/seedream-ui';
import { BYTEPLUS_MODELS } from '@/custom-key-models';

const props = defineProps<{ previewUnavailable?: boolean; hiddenFrames?: string[]; visibilityUpdating?: boolean; visibleFrameCount?: number }>();
const emit = defineEmits<{ cloudBusy: [busy: boolean, retryFrame?: string] }>();
const projectStore = useProjectStore();
const processStore = useProcessStore();
const { t } = useI18n();
const playerStore = usePlayerStore();

const { s2Params, isProcessing, taskStatus, modelStatus, selectedModel } = storeToRefs(processStore);

const isStepCompleted = computed(() => projectStore.isStepCompleted(2));

const step1Completed = computed(() => projectStore.isStepCompleted(1));
const stepStatus = computed(() => projectStore.currentProject?.steps?.['2']);
const configStore = useConfigStore();
const modelOptions = computed(() => [
  ...[...(configStore.config?.background_models ?? ['u2net', 'birefnet-comfy'])]
    .sort((a, b) => Number(a === 'u2net') - Number(b === 'u2net'))
    .map(value => ({
      value,
      label: isBiRefNet(value) ? 'BiRefNet' : backgroundModelName(value),
      icon: value === 'u2net' ? ScanLine : Layers,
    })),
  { value: 'ai-layer-split', label: t('step2.aiSplit.title'), icon: Cloud },
]);
const isAiModel = computed(() => selectedModel.value === 'ai-layer-split');
const modelCue = ref(0);

async function setModel(value: string | number) {
  if (!modelOptions.value.some(option => option.value === value)) return;
  if (value === 'ai-layer-split') {
    modelCue.value++;
    if (isAiModel.value) return;
  }
  s2Params.value.model = value as typeof selectedModel.value;
  const project = projectStore.currentProject;
  if (!project) return;
  await api.process.saveStepParams(project.id, 2, { model: value as typeof s2Params.value.model });
  await projectStore.loadProject(project.id);
}

const inputBlocked = computed(() => props.visibilityUpdating || props.visibleFrameCount === 0);
const canProcess = computed(() => !isAiModel.value && !isProcessing.value && !inputBlocked.value && visibleParamsValid.value
  && canStartStep2(step1Completed.value, modelStatus.value, selectedModel.value));
const shouldShowModelStatus = computed(() => !isProcessing.value && modelStatus.value.phase !== 'ready');

const defringeFields = [
  { key: 'defringe_px', label: 'step2.defringePx', min: 0, max: 20, step: 1 },
  { key: 'defringe_amount', label: 'step2.defringeAmount', min: 0, max: 1, step: 0.05 },
] as const;

const visibleParamsValid = computed(() => {
  if (selectedModel.value === 'u2net') return true;
  const p = s2Params.value;
  return Number.isInteger(p.defringe_px) && p.defringe_px >= 0 && p.defringe_px <= 20
    && Number.isFinite(p.defringe_amount) && p.defringe_amount >= 0 && p.defringe_amount <= 1;
});

watch(selectedModel, (model) => {
  if (model !== 'ai-layer-split') void processStore.preloadModel(model);
}, { immediate: true });

// Format processing time for display
const processingTimeText = computed(() => {
  const time = s2Params.value.processing_time;
  if (!time || time <= 0) return '';
  if (time < 60) return t('step2.processingTime', { seconds: Math.round(time) });
  const minutes = Math.floor(time / 60);
  const seconds = Math.round(time % 60);
  return t('step2.processingTimeMinutes', { minutes, seconds });
});

async function startProcessing() {
  if (!projectStore.currentProject || !canProcess.value) return;

  // Stop playback before processing
  playerStore.pause();

  // Pass all step 2 parameters
  const params = {
    model: selectedModel.value,
    alpha_matting: s2Params.value.alpha_matting,
    alpha_matting_erode_size: s2Params.value.alpha_matting_erode_size,
    alpha_matting_background_threshold: s2Params.value.alpha_matting_background_threshold,
    alpha_matting_foreground_threshold: s2Params.value.alpha_matting_foreground_threshold,
    alpha_contrast: s2Params.value.alpha_contrast,
    alpha_threshold: s2Params.value.alpha_threshold,
    defringe_enabled: s2Params.value.defringe_enabled,
    defringe_px: s2Params.value.defringe_px,
    defringe_amount: s2Params.value.defringe_amount,
    min_foreground_area: s2Params.value.min_foreground_area,
    fill_holes_max_size: s2Params.value.fill_holes_max_size,
    fps: s2Params.value.fps,
    processed: true
  };

  // Hidden controls must not leak stale development-session values into processing.
  params.alpha_contrast = step2Defaults.alpha_contrast;
  params.alpha_threshold = step2Defaults.alpha_threshold;
  params.min_foreground_area = step2Defaults.min_foreground_area;
  params.fill_holes_max_size = step2Defaults.fill_holes_max_size;
  if (isBiRefNet(selectedModel.value)) {
    params.alpha_matting = step2Defaults.alpha_matting;
    params.alpha_matting_erode_size = step2Defaults.alpha_matting_erode_size;
    params.alpha_matting_background_threshold = step2Defaults.alpha_matting_background_threshold;
    params.alpha_matting_foreground_threshold = step2Defaults.alpha_matting_foreground_threshold;
  } else {
    params.defringe_enabled = step2Defaults.defringe_enabled;
    params.defringe_px = step2Defaults.defringe_px;
    params.defringe_amount = step2Defaults.defringe_amount;
  }

  await processStore.startProcessing(projectStore.currentProject.id, 2, params);
}

function onInputKeydown(event: KeyboardEvent) {
  // Blur input on Enter key to confirm input
  if (event.key === 'Enter') {
    const target = event.target as HTMLInputElement;
    target.blur();
  }
}

function resetAlphaMattingParams() {
  // Reset to default values
  s2Params.value.alpha_matting_erode_size = 5;
  s2Params.value.alpha_matting_background_threshold = 120;
  s2Params.value.alpha_matting_foreground_threshold = 240;
}

const router = useRouter();
const route = useRoute();
const authStore = useAuthStore();
const customKeyRejected = ref(false);
const platformNeedsLogin = ref(false);
const activeBatchId = ref('');
const pendingBatches = ref<PendingLayerBatch[]>([]);
const dismissedWarnings = ref(new Set<string>());
const visiblePendingBatches = computed(() => pendingBatches.value.filter(batch => {
  if (!batch.unknown_frame) return !batch.base_result_id || batch.base_result_id === selectedAiResult.value;
  const key = batchWarningKey(batch);
  if (dismissedWarnings.value.has(key)) return false;
  try {
    return !batch.created_at || localStorage.getItem(key) !== '1';
  } catch {
    return true;
  }
}));

function batchWarningKey(batch: PendingLayerBatch) {
  // Batch numbers can be reused when a project is recreated.
  const identity = [projectStore.currentProject?.path, batch.batch_id, batch.created_at, batch.unknown_frame];
  return `gam:dismissed-layer-warning:${JSON.stringify(identity)}`;
}

function dismissBatchWarning(batch: PendingLayerBatch) {
  if (!batch.unknown_frame) return;
  const key = batchWarningKey(batch);
  dismissedWarnings.value.add(key);
  try {
    if (batch.created_at) localStorage.setItem(key, '1');
  } catch {
    // Keep the warning dismissed in this editor when storage is unavailable.
  }
}

const batchBusy = ref(false);
const retryingFrame = ref<string>();
let batchProjectPath = '';
let firstResumePath: string | undefined;
let localFrames = new Set<string>();

function paidFrames(batch: PendingLayerBatch) {
  return batch.remaining.length - batch.local_frames.length;
}
const platformSplit = usePlatformLayerSplit({
  fetchCapabilities: () => api.seedream.layerSplitCapabilities(),
  quoteSplit: (body) => api.seedream.quoteLayerSplit(body),
});
let batchPlatform: ReturnType<typeof platformSplit.frameRequestExtra> = null;
const platformLoginRequired = computed(
  () => !authStore.isLoggedIn || platformSplit.unauthorized || platformNeedsLogin.value,
);
const platformUsableCredits = computed(() => {
  const general = platformSplit.state.generalAvailable;
  const bonus = platformSplit.state.bonusAvailable;
  return typeof general === 'number' && typeof bonus === 'number' ? general + bonus : null;
});

/**
 * 校验平台拆层积分是否够支付 payCount 个付费帧（0 表示只复用本地图层/纯发布，无需扣费）。
 * 同时检查服务端单帧 canSubmit 与整批总额 <= 拆层可用余额（quotePreview 返回的 generalAvailable+bonusAvailable）。
 */
function platformCreditBlockMessage(payCount: number): string {
  if (payCount <= 0) return '';
  const quote = platformSplit.quote;
  if (quote === null || quote <= 0) return '';
  if (!platformSplit.canSubmit) {
    return platformSplit.state.message || t('step2.aiSplit.platformInsufficientGeneric');
  }
  const usable = platformUsableCredits.value;
  if (usable !== null && usable < quote * payCount) {
    return t('step2.aiSplit.platformInsufficientBatch', {
      count: payCount,
      need: quote * payCount,
      available: usable,
      shortfall: quote * payCount - usable,
    });
  }
  return '';
}

const { state: aiSplitState, run: runAiSplit, cancel: cancelAiSplit } = useLayerSplit({
  splitFrame: async (request) => {
    const project = projectStore.currentProject;
    if (!project || project.path !== batchProjectPath) throw new Error('Project changed');
    const base = {
      project_path: project.path,
      batch_id: activeBatchId.value,
      image_path: request.image_path,
      resume: firstResumePath === request.image_path,
      local_only: localFrames.has(request.image_path),
    };
    let payload: Parameters<typeof api.seedream.processLayerFrame>[0];
    if (batchPlatform) {
      if (platformLoginRequired.value) throw new Error(t('step2.aiSplit.platformLoginHint'));
      payload = buildLayerSplitFramePayload(base, batchPlatform);
    } else {
      payload = buildLayerSplitFramePayload(base, null);
    }
    const result = await api.seedream.processLayerFrame(payload);
    if (!result.success) {
      const code = result.error?.code;
      if (!batchPlatform && code === 'API_KEY_NOT_CONFIGURED') {
        customKeyRejected.value = true;
        return { ...result, error: { ...result.error, message: t('step2.aiSplit.keyRequired') } };
      }
      if (batchPlatform && (code === 'UNAUTHORIZED' || code === 'PLATFORM_NOT_CONFIGURED')) {
        platformNeedsLogin.value = true;
        return { ...result, error: { ...result.error, message: t('step2.aiSplit.platformLoginHint') } };
      }
    }
    return result;
  },
});
const sourceFrames = ref<Frame[]>([]);
const aiSplitFrames = computed(() => {
  const hidden = new Set(props.hiddenFrames);
  return sourceFrames.value.filter(frame => !hidden.has(frame.filename));
});
const aiResults = ref<LayerResultRecord[]>([]);
const localResult = ref<ComparisonResult | null>(null);
const comparisonResults = computed(() => localResult.value ? [localResult.value, ...aiResults.value] : aiResults.value);
const selectedAiResult = ref('');
const selectedResult = computed(() => aiResults.value.find(result => result.result_id === selectedAiResult.value));
const currentToolResult = computed(() => {
  if (!isAiModel.value) return !isProcessing.value && aiResults.value.length ? localResult.value : null;
  if (batchBusy.value) return null;
  return selectedResult.value;
});
const retryTarget = computed(() => {
  const result = selectedResult.value;
  const preview = playerStore.currentFrame;
  if (!isAiModel.value || isProcessing.value || batchBusy.value || props.previewUnavailable || playerStore.comparison
    || !result?.source_matches || !preview || !result.frames.includes(preview.filename)
    || (stepStatus.value?.result_id && stepStatus.value.result_id !== result.result_id)) return null;
  // The previous preview can still be visible while a version or model switch is loading.
  if (preview.path.replace(/\\/g, '/') !== result.path.replace(/\\/g, '/') + '/' + preview.filename) return null;
  // Hidden frames make the player index different from the Step 1 index.
  const frame = aiSplitFrames.value.find(item => item.filename === preview.filename);
  return frame ? { frame, resultId: result.result_id } : null;
});
const historyOptions = computed(() => aiResults.value.map(result => ({
  value: result.result_id,
  label: [
    result.name || formatAiResultTime(result.created_at) || result.result_id,
    `${result.frame_count} ${t('step2.aiSplit.frames')}`,
    result.source_matches ? '' : t('step2.aiSplit.previousResult'),
  ].filter(Boolean).join(' · '),
})));

function formatAiResultTime(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleString();
}

const customKeyConfigured = computed(() => configStore.config?.seedance?.api_key_configured === true);
const showCustomKeyRequired = computed(() => !customKeyConfigured.value || customKeyRejected.value);
const sourceOptions = computed(() => [
  { value: 'forfuner-ai', label: t('aiCreation.forfunerAI') },
  { value: 'api-key', label: t('aiCreation.customApiKey') },
]);
const manualSource = ref<'forfuner-ai' | 'api-key'>();
const generationSource = computed(() => {
  if (manualSource.value) return manualSource.value;
  const preferKey = authStore.status === 'guest' || creditShortfall(aiSplitFrames.value.length) > 0;
  return preferKey && !showCustomKeyRequired.value ? 'api-key' : 'forfuner-ai';
});
const isKeySource = computed(() => generationSource.value === 'api-key');

function selectSource(value: string | number) {
  if (batchBusy.value || (value !== 'forfuner-ai' && value !== 'api-key')) return;
  manualSource.value = value;
}

const cloudModelName = computed(() => {
  const model = platformSplit.selectedModel;
  if (isKeySource.value && configStore.config?.seedance?.api_key_provider === 'byteplus') {
    return BYTEPLUS_MODELS[SEEDREAM_55].label;
  }
  if (!model || isKeySource.value || isSeedream55Model(model)) {
    return t('seedream.models.seedream55');
  }
  return platformSplit.models.find(item => item.model === model)?.displayName;
});

function creditShortfall(count: number) {
  if (!count || platformLoginRequired.value || platformSplit.state.loading || !platformSplit.quote) return 0;
  const available = platformUsableCredits.value;
  return Math.max(0, platformSplit.state.shortfall, available === null ? 0 : platformSplit.quote * count - available);
}

function costLabel(count: number) {
  if (isKeySource.value) {
    if (showCustomKeyRequired.value) return t('step2.aiSplit.keyRequired');
    const provider = configStore.config?.seedance?.api_key_provider === 'byteplus'
      ? t('seedance.settings.byteplus') : t('seedance.settings.volcengine');
    return t('step2.aiSplit.customKeyNote', { count, provider });
  }
  if (platformLoginRequired.value) return t('step2.aiSplit.platformLoginHint');
  if (platformSplit.unavailable || platformSplit.state.error) return t('step2.aiSplit.platformUnavailable');
  if (!platformSplit.quote) return t('step2.aiSplit.quoting');
  return t('step2.aiSplit.estimate', { count, credits: platformSplit.quote * count });
}

function canSubmit(count: number) {
  if (inputBlocked.value) return false;
  if (count === 0) return true;
  if (isKeySource.value) return !showCustomKeyRequired.value;
  return !platformLoginRequired.value && platformSplit.canStart && !platformCreditBlockMessage(count);
}

const aiSplitDisabled = computed(() => !aiSplitFrames.value.length || !canSubmit(aiSplitFrames.value.length));
const aiSplitDisabledHint = computed(() => {
  const count = aiSplitFrames.value.length;
  if (platformLoginRequired.value || !count) return '';
  if (isKeySource.value) {
    return manualSource.value ? '' : t('step2.aiSplit.keyFallback', { shortfall: creditShortfall(count) });
  }
  return platformCreditBlockMessage(count);
});

async function goToPlatformLogin() {
  await router.push({ path: '/login', query: { redirect: route.fullPath || '/editor' } });
}

async function loadAiResults() {
  const project = projectStore.currentProject;
  if (!project) return;
  const cloud = isAiModel.value;
  const response = await api.seedream.listLayerResults(project.path);
  if (projectStore.currentProject?.path !== project.path || isAiModel.value !== cloud) return;
  if (!response.success) {
    if (cloud) aiSplitState.error = response.error.message;
    return;
  }
  localResult.value = response.data.local_result ?? null;
  aiResults.value = response.data.results;
  if (!cloud) return;
  pendingBatches.value = response.data.pending_batches ?? [];
  const active = s2Params.value.active_layer_result;
  const latest = aiResults.value[aiResults.value.length - 1]?.result_id;
  const selected = aiResults.value.some(result => result.result_id === active) ? active : latest;
  selectedAiResult.value = selected ?? '';
  if (selected && active !== selected) await selectAiResult(selected);
}

async function selectAiResult(resultId: string) {
  const project = projectStore.currentProject;
  if (!project || !resultId) return;
  const response = await api.seedream.selectLayerResult(project.path, resultId);
  if (!response.success) {
    aiSplitState.error = response.error.message;
    return;
  }
  selectedAiResult.value = resultId;
  s2Params.value.active_layer_result = resultId;
  s2Params.value.processed = response.data.source_matches;
  await projectStore.loadProject(project.id);
}

async function openAiSplit() {
  customKeyRejected.value = false;
  try {
    const fresh = await api.config.getConfig();
    if (fresh && fresh.seedance) configStore.config = fresh;
  } catch {
    // 桥未就绪或测试桩未提供 get_config 时沿用当前 store 配置
  }
  const project = projectStore.currentProject;
  if (!project) return;
  sourceFrames.value = [];
  const frames: Frame[] = [];
  let page = 1;
  let totalPages = 1;
  while (page <= totalPages) {
    // Split must read the real step-1 output, not the possibly stale preview cache.
    const result = await api.frame.getFrames(project.id, 1, page, 200, false);
    if (!result.success) {
      aiSplitState.error = t('step2.aiSplit.incomplete');
      return;
    }
    frames.push(...result.frames);
    totalPages = result.total_pages;
    page += 1;
  }
  if (projectStore.currentProject?.path !== project.path) return;
  sourceFrames.value = frames;
  await loadAiResults();
}

function resumeBatchDisabled(batch: PendingLayerBatch): boolean {
  return !aiSplitFrames.value.length || !canSubmit(paidFrames(batch))
    || (!!batch.base_result_id && batch.base_result_id !== selectedAiResult.value);
}

async function resumeBatch(batch: PendingLayerBatch) {
  if (batch.unknown_frame || resumeBatchDisabled(batch)) return;
  await startAiSplit({ batch });
}

async function retryCurrentFrame() {
  const retry = retryTarget.value;
  if (!retry || !canSubmit(1)) return;
  playerStore.pause();
  await startAiSplit({ retry });
}

async function startAiSplit({ batch, retry }: {
  batch?: PendingLayerBatch;
  retry?: { frame: Frame; resultId: string };
} = {}) {
  const project = projectStore.currentProject;
  if (!project || !aiSplitFrames.value.length || batchBusy.value || inputBlocked.value) return;
  const input = aiSplitFrames.value;
  const remaining = new Set(batch?.remaining);
  const frames = retry ? [retry.frame] : batch ? input.filter(frame => remaining.has(frame.filename)) : input;
  const expectedCount = batch?.retry_frame ? 1 : input.length;
  if (batch && (frames.length !== batch.remaining.length || frames.length + batch.completed_count !== expectedCount)) {
    aiSplitState.error = t('step2.aiSplit.incomplete');
    return;
  }
  const nextLocalFrames = new Set(frames.filter(frame => batch?.local_frames.includes(frame.filename)).map(frame => frame.path));
  const payCount = frames.filter(frame => !nextLocalFrames.has(frame.path)).length;
  const useKey = payCount > 0 && isKeySource.value;
  if (useKey) {
    // 自定义 Key：开跑前读一次真实配置，防止 store 缓存过期导致跑到第一帧才报英文错。
    let verifiedConfigured: boolean | null = null;
    try {
      const fresh = await api.config.getConfig();
      if (fresh && fresh.seedance) {
        verifiedConfigured = fresh.seedance.api_key_configured === true;
        configStore.config = fresh;
      }
    } catch {
      verifiedConfigured = null;
    }
    if (projectStore.currentProject?.path !== project.path) return;
    if (verifiedConfigured !== null) customKeyRejected.value = !verifiedConfigured;
    if (verifiedConfigured === false || (verifiedConfigured === null && showCustomKeyRequired.value)) {
      aiSplitState.error = t('step2.aiSplit.keyRequired');
      return;
    }
  }
  if (batchBusy.value || inputBlocked.value || (payCount > 0 && useKey !== isKeySource.value)) return;
  if (retry) {
    const current = retryTarget.value;
    if (current?.resultId !== retry.resultId || current.frame.path !== retry.frame.path) return;
  } else if (input !== aiSplitFrames.value) return;
  batchPlatform = null;
  if (payCount > 0 && !useKey) {
    if (platformLoginRequired.value) {
      aiSplitState.error = t('step2.aiSplit.platformLoginHint');
      return;
    }
    const creditHint = platformCreditBlockMessage(payCount);
    if (!platformSplit.canStart || creditHint) {
      aiSplitState.error = creditHint || platformSplit.state.error
        || (platformSplit.unavailable ? t('step2.aiSplit.platformUnavailable') : t('step2.aiSplit.platformInsufficientGeneric'));
      return;
    }
    batchPlatform = platformSplit.frameRequestExtra();
    if (!batchPlatform) return;
  }
  playerStore.pause();
  batchBusy.value = true;
  retryingFrame.value = retry?.frame.filename ?? batch?.retry_frame ?? undefined;
  emit('cloudBusy', true, retryingFrame.value);
  batchProjectPath = project.path;
  firstResumePath = batch ? frames[0]?.path : undefined;
  localFrames = nextLocalFrames;
  Object.assign(aiSplitState, { total: 0, completed: false, cancelled: false, error: null });
  const prompt = batch?.prompt ?? t('step2.aiSplit.defaultPrompt');
  try {
    if (batch) {
      activeBatchId.value = batch.batch_id;
    } else {
      const started = await api.seedream.beginLayerBatch({
        project_path: project.path,
        frame_paths: frames.map(frame => frame.path),
        prompt,
        ...(retry && { base_result_id: retry.resultId }),
      });
      if (!started.success) {
        aiSplitState.error = started.error.message;
        return;
      }
      activeBatchId.value = started.data.batch_id;
    }
    if (frames.length) {
      await runAiSplit(frames, () => '', prompt);
      if (!aiSplitState.completed) return;
      aiSplitState.completed = false;
    }
    const published = await api.seedream.publishLayerBatch({
      project_path: project.path,
      batch_id: activeBatchId.value,
    });
    if (!published.success) {
      aiSplitState.error = published.error.message;
      return;
    }
    if (projectStore.currentProject?.path !== project.path) return;
    aiSplitState.completed = true;
    s2Params.value.active_layer_result = published.data.result_id;
    s2Params.value.processed = true;
    await loadAiResults();
    await projectStore.loadProject(project.id);
  } catch (error) {
    aiSplitState.error = String(error);
  } finally {
    try {
      if (!aiSplitState.completed && projectStore.currentProject?.path === project.path) {
        const response = await api.seedream.listLayerResults(project.path);
        pendingBatches.value = response.success ? response.data.pending_batches ?? [] : [];
      }
    } catch {
      pendingBatches.value = [];
    } finally {
      batchBusy.value = false;
      retryingFrame.value = undefined;
      emit('cloudBusy', false);
      if (batchPlatform && aiSplitState.total && authStore.isLoggedIn) void platformSplit.refreshCapabilities();
    }
  }
}

onBeforeUnmount(() => {
  cancelAiSplit();
  platformSplit.reset();
  emit('cloudBusy', false);
});

watch(() => props.hiddenFrames, (next, previous) => {
  if (isAiModel.value && !batchBusy.value && next?.join() !== previous?.join()) {
    aiSplitState.completed = false;
    void loadAiResults();
  }
});

watch(() => !isAiModel.value && !isProcessing.value && stepStatus.value?.count
  ? projectStore.currentProject?.path : undefined, (path) => {
  localResult.value = null;
  if (path) void loadAiResults();
}, { immediate: true });

watch(isAiModel, (enabled) => {
  if (enabled) void openAiSplit();
}, { immediate: true });

watch([isAiModel, () => authStore.isLoggedIn], ([ai, loggedIn]) => {
  platformNeedsLogin.value = false;
  platformSplit.reset();
  if (ai && loggedIn) void platformSplit.refreshCapabilities();
}, { immediate: true });

watch(() => configStore.config?.seedance?.api_key_configured, (configured) => {
  if (configured === true) customKeyRejected.value = false;
});
</script>

<style scoped>
@media (prefers-reduced-motion: no-preference) {
  .model-cue path {
    stroke-dasharray: 1;
    animation: draw-arrow 310ms ease-out both;
  }

  .model-cue path + path {
    animation-delay: 245ms;
    animation-duration: 145ms;
  }

  .model-cue > span {
    transform-origin: right center;
    animation: highlight-model 490ms 260ms ease-out both;
  }
}

@keyframes draw-arrow {
  from { stroke-dashoffset: 1; opacity: 0; }
  10% { opacity: 1; }
  to { stroke-dashoffset: 0; opacity: 1; }
}

@keyframes highlight-model {
  0% { opacity: 0.65; transform: translateX(3px); }
  40% { color: theme('colors.primary.200'); transform: translateY(-2px) scale(1.06); }
  100% { opacity: 1; transform: none; }
}
</style>
