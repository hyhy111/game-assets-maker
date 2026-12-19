<template>
  <div class="p-4 space-y-6">
    <div>
      <h2 class="text-lg font-semibold text-white mb-1">
        {{ t('step2.title') }}
      </h2>
      <p class="text-sm text-gray-500">
        {{ t('step2.description') }}
      </p>
    </div>

    <div class="space-y-2">
      <span class="block text-sm font-medium text-gray-300">{{ t('step2.model') }}</span>
      <div
        class="grid grid-cols-3 gap-1 rounded-xl bg-black/15 p-1"
        role="group"
        :aria-label="t('step2.model')"
      >
        <button
          v-for="option in modelOptions"
          :key="option.value"
          type="button"
          class="rounded-lg px-2 py-2 text-xs transition-colors disabled:cursor-not-allowed disabled:opacity-30"
          :class="selectedModel === option.value
            ? 'bg-primary/20 text-primary-200 shadow-sm'
            : 'text-gray-400 hover:bg-white/[0.05] hover:text-gray-200'"
          :disabled="isProcessing || aiSplitState.running"
          :aria-pressed="selectedModel === option.value"
          :data-test="`background-model-${option.value}`"
          @click="setModel(option.value)"
        >
          {{ option.label }}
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
      <div class="flex gap-2">
        <button
          v-for="(colorValue, colorKey) in playerStore.canvasBgColors"
          :key="colorKey"
          :class="[
            'w-8 h-8 rounded-lg border-2 transition-all',
            playerStore.canvasBgColor === colorKey ? 'border-primary scale-110' : 'border-dark-border hover:border-gray-500'
          ]"
          :style="{ backgroundColor: colorValue }"
          :aria-label="colorKey"
          @click="playerStore.setCanvasBgColor(colorKey)"
        />
      </div>
      <p class="text-xs text-gray-500">
        {{ t('step2.previewBgHint') }}
      </p>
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

    <!-- Processing Progress -->
    <div
      v-if="isProcessing"
      class="space-y-2"
    >
      <div class="flex justify-between items-center text-sm">
        <span class="text-gray-300">{{ t('step2.processingProgress') }}</span>
        <span class="text-primary font-medium">{{ Math.round(progress) }}%</span>
      </div>
      <div class="w-full h-2 bg-dark-border rounded-full overflow-hidden">
        <div
          class="h-full bg-primary transition-all duration-300 ease-out"
          :style="{ width: `${progress}%` }"
        />
      </div>
      <p class="text-xs text-gray-500">
        {{ t('step2.processedFrames', { current: taskStatus?.current ?? 0, total: taskStatus?.total ?? 0 }) }}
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
      v-else-if="!isAiModel && isStepCompleted"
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

    <!-- Action buttons -->
    <div
      v-if="!isAiModel"
      class="space-y-3 pt-4"
    >
      <p
        v-if="isStepCompleted && !isProcessing"
        class="text-xs text-gray-400"
      >
        {{ t(projectStore.isStepCompleted(3) ? 'step2.replaceWithPostProcess' : 'step2.replaceResult') }}
      </p>
      <Button
        block
        :loading="isProcessing"
        :disabled="!canProcess"
        :tooltip="isStepCompleted ? t('buttonHints.reBackground') : t('buttonHints.background')"
        @click="startProcessing"
      >
        <Wand2 class="w-4 h-4 mr-2" />
        {{ isStepCompleted ? t('step2.reProcess') : t('step2.startProcessing') }}
      </Button>
      <p
        v-if="step1Completed && !canProcess && !isProcessing"
        class="text-center text-xs text-gray-500"
      >
        {{ t('modelStatus.step2Blocked') }}
      </p>

      <Button
        v-if="isProcessing"
        variant="danger"
        block
        @click="cancelProcessing"
      >
        <Square
          class="mr-2 h-4 w-4"
          aria-hidden="true"
        />
        {{ t('common.cancelProcessing') }}
      </Button>
    </div>

    <div
      v-if="isAiModel && aiSplitOpen"
      class="space-y-3 pt-4 border-t border-dark-border"
      data-test="ai-split-panel"
    >
      <div
        v-if="aiResults.length"
        class="space-y-2 rounded-lg bg-dark-bg p-3"
      >
        <label class="block text-sm font-medium text-gray-300">{{ t('step2.aiSplit.history') }}</label>
        <select
          :value="selectedAiResult"
          class="w-full rounded-lg border border-dark-border bg-dark-surface px-2 py-2 text-sm text-gray-100"
          data-test="ai-result-history"
          @change="onAiHistoryChange"
        >
          <option
            v-for="result in aiResults"
            :key="result.result_id"
            :value="result.result_id"
          >
            {{ result.name ? result.name + ' · ' : '' }}{{ result.result_id }} · {{ formatAiResultTime(result.created_at) }} · {{ result.frame_count }} {{ t('step2.aiSplit.frames') }}<template v-if="!result.source_matches">
              · {{ t('step2.aiSplit.previousResult') }}
            </template>
          </option>
        </select>
        <LayerResultTools
          v-if="selectedAiResultRecord && projectStore.currentProject"
          :key="selectedAiResultRecord.path"
          :project-path="projectStore.currentProject.path"
          :current="selectedAiResultRecord"
          :results="aiResults"
          :frame="aiPreviewFrame"
          @rename="selectedAiResultRecord.name = $event"
          @preview="previewCalibrationFrame"
        />
        <Button
          variant="secondary"
          :disabled="!selectedAiResult || aiSplitState.running"
          data-test="ai-result-restore"
          @click="restoreSelectedAiResult"
        >
          {{ t('step2.aiSplit.restore') }}
        </Button>
        <div
          v-if="selectedAiResultRecord"
          class="grid grid-cols-2 gap-2"
        >
          <select
            v-model="aiPreviewFrame"
            :aria-label="t('step2.aiSplit.previewFrame')"
            class="rounded-lg border border-dark-border bg-dark-surface px-2 py-1.5 text-xs text-gray-100"
          >
            <option
              v-for="filename in selectedAiResultRecord.frames"
              :key="filename"
              :value="filename"
            >
              {{ filename }}
            </option>
          </select>
          <select
            v-model="aiLayerKind"
            :aria-label="t('step2.aiSplit.previewLayer')"
            class="rounded-lg border border-dark-border bg-dark-surface px-2 py-1.5 text-xs text-gray-100"
          >
            <option value="foreground">
              {{ t('step2.aiSplit.composite') }}
            </option>
            <option value="layer">
              {{ t('step2.aiSplit.foregroundLayer') }}
            </option>
            <option value="base">
              {{ t('step2.aiSplit.baseLayer') }}
            </option>
          </select>
          <img
            v-if="aiLayerUrl"
            :src="aiLayerUrl"
            :alt="t('step2.aiSplit.previewLayer')"
            class="col-span-2 max-h-48 w-full rounded-lg bg-black/20 object-contain"
            data-test="ai-layer-preview"
          >
        </div>
      </div>

      <template v-if="!batchBusy">
        <div
          v-for="batch in pendingBatches"
          :key="batch.batch_id"
          class="space-y-2 rounded-lg border border-dark-border bg-dark-bg p-3 text-xs text-gray-300"
          data-test="ai-pending-batch"
        >
          <p class="font-medium text-gray-100">
            {{ t('step2.aiSplit.unfinished', { id: batch.batch_id, done: batch.completed_count, total: batch.completed_count + batch.remaining.length }) }}
          </p>
          <p
            class="line-clamp-2 break-words text-gray-400"
            :title="batch.prompt"
          >
            {{ batch.prompt }}
          </p>
          <p
            v-if="batch.unknown_frame"
            class="break-all text-warning-400"
          >
            {{ t('step2.aiSplit.unknown', { frame: batch.unknown_frame }) }}
          </p>
          <template v-else>
            <p>{{ t('step2.aiSplit.remaining', { count: paidFrames(batch), credits: paidFrames(batch) * (isPlatformSource ? (platformSplit.quote ?? prechargeCredits) : prechargeCredits) }) }}</p>
            <Button
              :disabled="resumeBatchDisabled(batch)"
              data-test="ai-resume"
              @click="resumeBatch(batch)"
            >
              {{ t(batch.remaining.length ? 'step2.aiSplit.resume' : 'step2.aiSplit.publishOnly') }}
            </Button>
          </template>
        </div>
        <p
          v-if="pendingBatches.length"
          class="text-xs text-gray-400"
        >
          {{ t('step2.aiSplit.fresh') }}
        </p>
      </template>
      <div class="space-y-2" data-test="ai-split-source-group">
        <span class="block text-xs font-medium text-gray-300">{{ t('aiCreation.generationSource') }}</span>
        <div
          class="grid grid-cols-2 gap-1 rounded-xl bg-black/15 p-1"
          role="group"
          :aria-label="t('aiCreation.generationSource')"
        >
          <button
            v-for="option in aiSplitSourceOptions"
            :key="option.value"
            type="button"
            class="rounded-lg px-2 py-2 text-xs transition-colors disabled:cursor-not-allowed disabled:opacity-40"
            :class="aiSplitSource === option.value
              ? 'bg-primary/20 text-primary-200 shadow-sm'
              : 'text-gray-400 hover:bg-white/[0.05] hover:text-gray-200'"
            :disabled="aiSplitState.running || batchBusy"
            :aria-pressed="aiSplitSource === option.value"
            :data-test="`ai-split-source-${option.value}`"
            @click="selectAiSplitSource(option.value)"
          >
            {{ option.label }}
          </button>
        </div>
      </div>
      <template v-if="!isPlatformSource">
        <p
          class="text-sm text-gray-300"
          data-test="ai-split-estimate"
        >
          {{ t('step2.aiSplit.estimate', { count: aiSplitFrames.length, credits: aiSplitFrames.length * prechargeCredits }) }}
        </p>
        <p class="text-xs text-gray-500" data-test="ai-split-custom-key-note">
          {{ t('step2.aiSplit.customKeyNote') }}
        </p>
        <div
          v-if="showCustomKeyRequired"
          class="space-y-2 rounded-lg border border-warning-400/30 bg-warning-400/5 p-2.5"
          data-test="ai-split-key-required-box"
        >
          <p class="text-xs text-warning-400" data-test="ai-split-key-required-hint">
            {{ t('step2.aiSplit.keyRequired') }}
          </p>
          <Button size="sm" variant="secondary" data-test="ai-split-go-settings" @click="goToApiKeySettings">
            {{ t('step2.aiSplit.goSettingsKey') }}
          </Button>
        </div>
      </template>
      <template v-else>
        <div
          v-if="platformLoginRequired"
          class="space-y-2 rounded-lg border border-warning-400/30 bg-warning-400/5 p-2.5"
          data-test="ai-split-platform-login-box"
        >
          <p class="text-xs text-warning-400" data-test="ai-split-platform-login-hint">
            {{ t('step2.aiSplit.platformLoginHint') }}
          </p>
          <Button size="sm" variant="secondary" data-test="ai-split-go-login" @click="goToPlatformLogin">
            {{ t('step2.aiSplit.goLogin') }}
          </Button>
        </div>
        <template v-else>
        <div class="grid grid-cols-2 gap-2">
          <div class="space-y-1">
            <label class="block text-xs text-gray-400">{{ t('step2.model') }}</label>
            <select
              :value="platformSplit.selectedModel"
              class="w-full rounded-lg border border-dark-border bg-dark-surface px-2 py-2 text-xs text-gray-100"
              :disabled="aiSplitState.running || platformSplit.models.length === 0"
              data-test="ai-split-platform-model"
              @change="platformSplit.setModel(($event.target as HTMLSelectElement).value)"
            >
              <option
                v-for="item in platformSplit.models"
                :key="item.model"
                :value="item.model"
              >
                {{ item.displayName || item.model }}
              </option>
            </select>
          </div>
          <div class="space-y-1">
            <label class="block text-xs text-gray-400">{{ t('step2.aiSplit.sizeLabel') }}</label>
            <select
              :value="platformSplit.size"
              class="w-full rounded-lg border border-dark-border bg-dark-surface px-2 py-2 text-xs text-gray-100"
              :disabled="aiSplitState.running || platformSplit.models.length === 0"
              data-test="ai-split-platform-size"
              @change="platformSplit.setSize(($event.target as HTMLSelectElement).value)"
            >
              <option
                v-for="sizeOption in platformSplit.sizesForCurrentModel()"
                :key="sizeOption"
                :value="sizeOption"
              >
                {{ sizeLabelText(sizeOption) }}
              </option>
            </select>
          </div>
        </div>
        <p
          class="text-sm text-gray-300"
          data-test="ai-split-platform-estimate"
        >
          {{ t('step2.aiSplit.estimate', { count: aiSplitFrames.length, credits: platformSplit.quote === null ? '-' : aiSplitFrames.length * platformSplit.quote }) }}
        </p>
        <p
          class="text-xs text-gray-400"
          data-test="ai-split-platform-billing-notice"
        >
          {{ platformSplit.billingNotice }}
        </p>
        </template>
      </template>
      <p
        v-if="aiSplitDisabledHint"
        class="text-xs text-warning-400"
        data-test="ai-split-disabled-hint"
      >
        {{ aiSplitDisabledHint }}
      </p>
      <textarea
        v-model="aiSplitPrompt"
        rows="3"
        class="w-full px-3 py-2 bg-dark-surface border border-dark-border rounded-lg text-sm text-gray-100 placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
        :disabled="aiSplitState.running"
        data-test="ai-split-prompt"
      />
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
      <div
        v-if="aiSplitState.error"
        class="p-2 text-xs text-danger-500 bg-danger-500/10 border border-danger-500/30 rounded-lg break-all"
      >
        {{ aiSplitState.error }}
      </div>
      <div
        v-else-if="aiSplitState.completed"
        class="p-2 text-xs text-success-500 bg-success-500/10 border border-success-500/30 rounded-lg"
      >
        {{ t('step2.aiSplit.published', { result: selectedAiResult }) }}
      </div>
      <div
        v-else-if="aiSplitState.cancelled"
        class="p-2 text-xs text-warning-400 bg-warning-400/10 border border-warning-400/30 rounded-lg"
      >
        {{ t('step2.aiSplit.cancelled', { current: aiSplitState.current, total: aiSplitState.total }) }}
      </div>
      <div class="flex gap-2">
        <Button
          :loading="batchBusy"
          :disabled="batchBusy || aiSplitDisabled || !aiSplitPrompt.trim() || aiSplitFrames.length === 0"
          data-test="ai-split-confirm"
          @click="startAiSplit()"
        >
          {{ t('step2.aiSplit.confirm') }}
        </Button>
        <Button
          v-if="aiSplitState.running"
          variant="danger"
          @click="cancelAiSplit"
        >
          {{ t('common.cancelProcessing') }}
        </Button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { storeToRefs } from 'pinia';
import { useI18n } from 'vue-i18n';
import { Wand2, CheckCircle, X, RotateCcw, Square } from 'lucide-vue-next';
import { api } from '@/api';
import LayerResultTools from './LayerResultTools.vue';
import { useProjectStore } from '@/stores/project';
import { useProcessStore, step2Defaults } from '@/stores/process';
import { usePlayerStore } from '@/stores/player';
import Button from '@/components/common/Button.vue';
import Switch from '@/components/common/Switch.vue';
import Input from '@/components/common/Input.vue';
import ModelStatusCard from '@/components/editor/ModelStatusCard.vue';
import GpuRuntimeCard from '@/components/editor/GpuRuntimeCard.vue';
import { useConfigStore } from '@/stores/config';
import { useAuthStore } from '@/stores/auth';
import { useRoute, useRouter } from 'vue-router';
import { LAYER_SPLIT_PRECHARGE_CREDITS, useLayerSplit } from '@/composables/useLayerSplit';
import {
  buildLayerSplitFramePayload,
  sizeLabelText,
  usePlatformLayerSplit,
} from '@/composables/usePlatformLayerSplit';
import type { Frame, LayerResultRecord, PendingLayerBatch } from '@/types';
import { backgroundModelName, canStartStep2, isBiRefNet } from '@/model-status';

const projectStore = useProjectStore();
const processStore = useProcessStore();
const { t } = useI18n();
const playerStore = usePlayerStore();

const { s2Params, isProcessing, progress, taskStatus, modelStatus, selectedModel } = storeToRefs(processStore);

const isStepCompleted = computed(() => projectStore.isStepCompleted(2));

const step1Completed = computed(() => projectStore.isStepCompleted(1));
const stepStatus = computed(() => projectStore.currentProject?.steps?.['2']);
const configStore = useConfigStore();
const modelOptions = computed(() => [
  ...(configStore.config?.background_models ?? ['u2net', 'birefnet-comfy'])
    .reverse()
    .map(value => ({ value, label: backgroundModelName(value) })),
  { value: 'ai-layer-split', label: t('step2.aiSplit.title') },
]);
const isAiModel = computed(() => selectedModel.value === 'ai-layer-split');

async function setModel(value: string | number) {
  if (!modelOptions.value.some(option => option.value === value)) return;
  s2Params.value.model = value as typeof selectedModel.value;
  const project = projectStore.currentProject;
  if (!project) return;
  await api.process.saveStepParams(project.id, 2, { model: value as typeof s2Params.value.model });
  await projectStore.loadProject(project.id);
}

const canProcess = computed(() => !isAiModel.value && !isProcessing.value && visibleParamsValid.value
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

async function cancelProcessing() {
  await processStore.cancelProcessing();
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

// AI layer split (Seedream 5.5): per-frame base + foreground layers.
type AiSplitSource = 'api-key' | 'forfuner-ai';
const router = useRouter();
const route = useRoute();
const authStore = useAuthStore();
// 拆层来源独立于创作页草稿：Step 2 默认自定义 API Key，绝不通过 aiCreation.setGenerationSource 改创作页模型。
const aiSplitSource = ref<AiSplitSource>('api-key');
const customKeyRejected = ref(false);
const platformNeedsLogin = ref(false);
const activeBatchId = ref('');
const pendingBatches = ref<PendingLayerBatch[]>([]);
const batchBusy = ref(false);
let batchProjectPath = '';
let firstResumePath: string | undefined;
let localFrames = new Set<string>();

function paidFrames(batch: PendingLayerBatch) {
  return batch.remaining.length - batch.local_frames.length;
}
const isPlatformSource = computed(() => aiSplitSource.value === 'forfuner-ai');
const aiSplitSourceOptions = computed(() => [
  { value: 'api-key' as AiSplitSource, label: t('aiCreation.customApiKey') },
  { value: 'forfuner-ai' as AiSplitSource, label: t('aiCreation.forfunerAI') },
]);
const platformSplit = usePlatformLayerSplit({
  fetchCapabilities: () => api.seedream.layerSplitCapabilities(),
  quoteSplit: (body) => api.seedream.quoteLayerSplit(body),
});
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
    if (isPlatformSource.value) {
      // 平台源绝不静默回退自定义 Key：来源参数缺失或登录态无效时直接中止，不发请求。
      if (platformLoginRequired.value) throw new Error(t('step2.aiSplit.platformLoginHint'));
      const extra = platformSplit.frameRequestExtra();
      if (!extra || extra.source !== 'forfuner-ai') throw new Error(platformSplit.unavailableText);
      payload = buildLayerSplitFramePayload(base, extra);
    } else {
      payload = buildLayerSplitFramePayload(base, null);
    }
    const result = await api.seedream.processLayerFrame(payload);
    if (!result.success) {
      const code = result.error?.code;
      if (!isPlatformSource.value && code === 'API_KEY_NOT_CONFIGURED') {
        customKeyRejected.value = true;
        return { ...result, error: { ...result.error, message: t('step2.aiSplit.keyRequired') } };
      }
      if (isPlatformSource.value && (code === 'UNAUTHORIZED' || code === 'PLATFORM_NOT_CONFIGURED')) {
        platformNeedsLogin.value = true;
        return { ...result, error: { ...result.error, message: t('step2.aiSplit.platformLoginHint') } };
      }
    }
    return result;
  },
});
const aiSplitOpen = ref(false);
const aiSplitFrames = ref<Frame[]>([]);
const aiSplitResolution = ref('');
const aiSplitPrompt = ref(t('step2.aiSplit.defaultPrompt'));
const aiResults = ref<LayerResultRecord[]>([]);
const selectedAiResult = ref('');
const aiPreviewFrame = ref('');
const aiLayerKind = ref('foreground');
const aiLayerUrl = ref('');
const selectedAiResultRecord = computed(() => (
  aiResults.value.find(result => result.result_id === selectedAiResult.value)
));
const prechargeCredits = LAYER_SPLIT_PRECHARGE_CREDITS;

function formatAiResultTime(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleString();
}

const customKeyConfigured = computed(() => configStore.config?.seedance?.api_key_configured === true);
const showCustomKeyRequired = computed(() => !customKeyConfigured.value || customKeyRejected.value);
const aiSplitDisabled = computed(() => (isPlatformSource.value
  ? platformLoginRequired.value || !platformSplit.canStart || !!platformCreditBlockMessage(aiSplitFrames.value.length)
  : showCustomKeyRequired.value));
const aiSplitDisabledHint = computed(() => {
  if (isPlatformSource.value) {
    if (platformSplit.state.loading || platformLoginRequired.value) return '';
    if (platformSplit.unavailable) return platformSplit.unavailableText;
    if (platformSplit.state.error) return platformSplit.state.error;
    const creditHint = platformCreditBlockMessage(aiSplitFrames.value.length);
    if (creditHint) return creditHint;
    if (!platformSplit.canStart) return platformSplit.state.message || '';
    return '';
  }
  if (showCustomKeyRequired.value) return t('step2.aiSplit.keyRequired');
  return '';
});

function selectAiSplitSource(source: AiSplitSource) {
  if (aiSplitState.running || batchBusy.value) return;
  aiSplitSource.value = source;
  customKeyRejected.value = false;
  platformNeedsLogin.value = false;
  if (source === 'forfuner-ai') {
    if (authStore.isLoggedIn) void platformSplit.refreshCapabilities();
  } else {
    platformSplit.reset();
  }
}

async function goToApiKeySettings() {
  await router.push('/ai-creation/settings');
}

async function goToPlatformLogin() {
  await router.push({ path: '/login', query: { redirect: route.fullPath || '/editor' } });
}

function onAiHistoryChange(event: Event) {
  void selectAiResult((event.target as HTMLSelectElement).value);
}

function previewCalibrationFrame(name: string) {
  aiLayerKind.value = 'foreground';
  aiPreviewFrame.value = name;
  const index = playerStore.frames.findIndex(frame => frame.filename === name);
  if (index >= 0) {
    playerStore.pause();
    void playerStore.goToFrame(index);
  }
}

let previewRequest = 0;
async function updateAiLayerPreview() {
  const request = ++previewRequest;
  const result = selectedAiResultRecord.value;
  const project = projectStore.currentProject;
  const filename = aiPreviewFrame.value;
  if (!result || !project || !filename) {
    aiLayerUrl.value = '';
    return;
  }
  const stem = filename.replace(/\.png$/i, '');
  const path = aiLayerKind.value === 'base'
    ? `${project.path}/output/02_layers/batches/${result.batch_id}/${stem}/layer-00.png`
    : aiLayerKind.value === 'layer'
      ? `${result.path}/layers/${stem}/layer-01.png`
      : `${result.path}/${filename}`;
  const url = await api.frame.getFrameUrl(path);
  if (request === previewRequest) aiLayerUrl.value = url;
}

async function loadAiResults(selectLatest = false) {
  const project = projectStore.currentProject;
  if (!project) return;
  const response = await api.seedream.listLayerResults(project.path);
  if (!response.success) {
    aiSplitState.error = response.error.message;
    return;
  }
  if (projectStore.currentProject?.path !== project.path) return;
  pendingBatches.value = response.data.pending_batches ?? [];
  aiResults.value = response.data.results;
  const active = s2Params.value.active_layer_result;
  const latest = aiResults.value[aiResults.value.length - 1]?.result_id;
  const selected = selectLatest
    ? latest
    : aiResults.value.some(result => result.result_id === active)
      ? active
      : latest;
  selectedAiResult.value = selected ?? '';
  if (selected && (selectLatest || active !== selected)) await selectAiResult(selected);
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

async function restoreSelectedAiResult() {
  const project = projectStore.currentProject;
  if (!project || !selectedAiResult.value) return;
  const response = await api.seedream.restoreLayerResult(project.path, selectedAiResult.value);
  if (!response.success) {
    aiSplitState.error = response.error.message;
    return;
  }
  await loadAiResults(true);
  await projectStore.loadProject(project.id);
}

async function openAiSplit() {
  aiSplitOpen.value = true;
  customKeyRejected.value = false;
  try {
    const fresh = await api.config.getConfig();
    if (fresh && fresh.seedance) configStore.config = fresh;
  } catch {
    // 桥未就绪或测试桩未提供 get_config 时沿用当前 store 配置
  }
  const project = projectStore.currentProject;
  if (!project) return;
  aiSplitFrames.value = [];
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
  aiSplitFrames.value = frames;
  aiSplitResolution.value = '';
  const firstUrl = frames.find((frame) => frame.url)?.url;
  if (firstUrl) {
    const probe = new Image();
    probe.onload = () => {
      aiSplitResolution.value = `${probe.naturalWidth}x${probe.naturalHeight}`;
    };
    probe.src = firstUrl;
  }
  await loadAiResults();
}

function resumeBatchDisabled(batch: PendingLayerBatch): boolean {
  if (!aiSplitFrames.value.length) return true;
  if (paidFrames(batch) <= 0) return false;
  if (!isPlatformSource.value) return showCustomKeyRequired.value;
  return platformLoginRequired.value || !platformSplit.canStart || !!platformCreditBlockMessage(paidFrames(batch));
}

async function resumeBatch(batch: PendingLayerBatch) {
  if (batch.unknown_frame || resumeBatchDisabled(batch)) return;
  await startAiSplit(batch);
}

async function startAiSplit(batch?: PendingLayerBatch) {
  const project = projectStore.currentProject;
  if (!project || !aiSplitFrames.value.length || batchBusy.value) return;
  const remaining = new Set(batch?.remaining);
  const frames = batch
    ? aiSplitFrames.value.filter(frame => remaining.has(frame.filename))
    : aiSplitFrames.value;
  if (batch && (frames.length !== batch.remaining.length || frames.length + batch.completed_count !== aiSplitFrames.value.length)) {
    aiSplitState.error = t('step2.aiSplit.incomplete');
    return;
  }
  const nextLocalFrames = new Set(frames.filter(frame => batch?.local_frames.includes(frame.filename)).map(frame => frame.path));
  const payCount = frames.filter(frame => !nextLocalFrames.has(frame.path)).length;
  if (payCount > 0 && !isPlatformSource.value) {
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
  if (payCount > 0 && isPlatformSource.value) {
    if (platformLoginRequired.value) {
      aiSplitState.error = t('step2.aiSplit.platformLoginHint');
      return;
    }
    const creditHint = platformCreditBlockMessage(payCount);
    if (!platformSplit.canStart || creditHint) {
      aiSplitState.error = creditHint || platformSplit.state.error
        || (platformSplit.unavailable ? platformSplit.unavailableText : t('step2.aiSplit.platformInsufficientGeneric'));
      return;
    }
  }
  playerStore.pause();
  batchBusy.value = true;
  batchProjectPath = project.path;
  firstResumePath = batch ? frames[0]?.path : undefined;
  localFrames = nextLocalFrames;
  Object.assign(aiSplitState, { completed: false, cancelled: false, error: null });
  const prompt = batch?.prompt ?? aiSplitPrompt.value.trim();
  try {
    if (batch) {
      activeBatchId.value = batch.batch_id;
    } else {
      const started = await api.seedream.beginLayerBatch({
        project_path: project.path,
        frame_paths: frames.map(frame => frame.path),
        prompt,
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
    await loadAiResults(true);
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
    }
  }
}

watch(selectedAiResultRecord, (result) => {
  aiPreviewFrame.value = result?.available_frames?.[0] ?? result?.frames[0] ?? '';
  void updateAiLayerPreview();
}, { immediate: true });
watch([aiPreviewFrame, aiLayerKind], () => void updateAiLayerPreview());

watch(isAiModel, (enabled) => {
  if (enabled) void openAiSplit();
}, { immediate: true });

watch([isAiModel, isPlatformSource, () => authStore.isLoggedIn], ([ai, platform, loggedIn]) => {
  if (ai && platform && loggedIn) void platformSplit.refreshCapabilities();
}, { immediate: true });

watch(() => configStore.config?.seedance?.api_key_configured, (configured) => {
  if (configured === true) customKeyRejected.value = false;
});
</script>
