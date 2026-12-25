<template>
  <div class="flex h-full flex-col">
    <div class="min-h-0 flex-1 space-y-6 overflow-y-auto p-4">
      <slot />
    </div>
    <!-- Match the player's bottom padding and border rounding at fractional display scales. -->
    <div
      class="flex shrink-0 flex-col gap-3 border-y border-t-dark-border border-b-transparent px-4 pt-4 pb-7 [&_button.w-full]:h-10"
      data-test="step-actions"
    >
      <template v-if="process.isProcessing">
        <div class="flex items-center justify-between text-sm text-gray-300">
          <span>{{ t('step2.processingProgress') }}</span>
          <span class="font-medium text-primary">{{ Math.round(process.progress) }}%</span>
        </div>
        <div class="h-2 overflow-hidden rounded-full bg-dark-border">
          <div
            class="h-full bg-primary transition-all duration-300 ease-out"
            :style="{ width: `${process.progress}%` }"
          />
        </div>
        <p
          v-if="process.taskStatus?.total"
          class="text-xs text-gray-400"
        >
          {{ t('step2.processedFrames', { current: process.taskStatus.current, total: process.taskStatus.total }) }}
        </p>
        <Button
          variant="secondary"
          block
          @click="process.cancelProcessing()"
        >
          <Square
            class="mr-2 h-4 w-4"
            aria-hidden="true"
          />
          {{ t('common.cancelProcessing') }}
        </Button>
      </template>
      <slot
        v-else
        name="actions"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { Square } from 'lucide-vue-next';
import { useI18n } from 'vue-i18n';
import Button from '@/components/common/Button.vue';
import { useProcessStore } from '@/stores/process';

const process = useProcessStore();
const { t } = useI18n();
</script>
