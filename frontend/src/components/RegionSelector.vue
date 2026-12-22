<template>
  <div class="mb-4 space-y-1.5">
    <label class="block space-y-1.5">
      <span class="block text-sm text-gray-300">{{ t('auth.region') }}</span>
      <Select
        :model-value="conflict ? '' : currentRegion"
        :options="options"
        :aria-label="t('auth.region')"
        :placeholder="t('auth.selectRegion')"
        :disabled="auth.loading || auth.restoring || !!auth.token"
        @update:model-value="choose"
      />
    </label>
    <p class="flex items-start gap-1.5 text-xs leading-5 text-gray-300">
      <Info
        class="mt-0.5 h-4 w-4 shrink-0 text-primary"
        aria-hidden="true"
      />
      {{ t('auth.regionNotice') }}
    </p>
    <button
      v-if="auth.token && !auth.restoring && !auth.isLoggedIn"
      type="button"
      class="text-xs text-primary"
      @click="auth.logout()"
    >
      {{ t('auth.logout') }}
    </button>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { Info } from 'lucide-vue-next';
import Select from '@/components/common/Select.vue';
import { useI18n } from 'vue-i18n';
import { useAuthStore } from '@/stores/auth';
import { conflict, currentRegion, recommended, rememberRegion } from '@/region';

const { t } = useI18n();
const auth = useAuthStore();
const regions = ['CN', 'US'] as const;
const options = computed(() => regions.map(value => ({
  value,
  label: t('auth.' + value) + (recommended.value === value ? t('auth.recommended') : ''),
})));

function choose(value: string | number) {
  if (!auth.token && !auth.restoring && !auth.loading && (value === 'CN' || value === 'US')) {
    rememberRegion(value);
  }
}
</script>
