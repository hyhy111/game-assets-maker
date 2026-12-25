<template>
  <div class="seedance-workspace">
    <Header
      sticky
      page-aligned
    />
    <SeedancePageBar
      class="sticky top-[65px] z-20 bg-[var(--seedance-bg)]"
      :title="t('aiCreation.settingsTitle')"
      :subtitle="t('seedance.settings.subtitle')"
    >
      <template #actions>
        <div class="ml-auto flex items-center gap-2">
          <p
            class="text-sm"
            role="status"
          >
            <span
              v-if="saveFailed"
              class="text-danger-100"
            >{{ t('seedance.settings.saveFailed') }}</span>
            <span
              v-else-if="hasUnsavedChanges"
              class="text-primary"
            >{{ t('seedance.settings.unsavedTitle') }}</span>
            <span
              v-else-if="saveFeedback"
              class="text-success"
            >{{ saveFeedback }}</span>
          </p>
          <Button
            type="submit"
            form="seedance-settings-form"
            :loading="saving"
            :disabled="!settingsReady"
          >
            <Save
              v-if="!saving"
              class="mr-2 size-4"
              aria-hidden="true"
            />
            {{ t('settings.saveChanges') }}
          </Button>
        </div>
      </template>
    </SeedancePageBar>

    <main class="seedance-container [&_:focus]:scroll-mt-48">
      <div class="mb-5 grid items-stretch gap-5 lg:grid-cols-2">
        <AppUpdateSettings />
        <GamSkillsSettings />
      </div>
      <p
        v-if="settingsError"
        class="mb-5 rounded-lg border border-danger/30 bg-danger/10 p-3 text-sm text-danger"
      >
        {{ settingsError }}
      </p>
      <SeedancePanel v-if="!settingsReady">
        <div
          class="flex min-h-64 items-center justify-center text-[var(--seedance-muted)]"
          role="status"
        >
          {{ initialLoadComplete ? t('aiCreation.settingsLoadFailed') : t('common.loading') }}
        </div>
      </SeedancePanel>

      <form
        v-else-if="settings"
        id="seedance-settings-form"
        class="seedance-settings-grid grid gap-5 xl:grid-cols-2"
        @submit.prevent="save"
      >
        <SeedancePanel
          :title="t('seedance.settings.apiKey')"
          :description="t('seedance.settings.apiKeyDescription')"
        >
          <label class="block text-sm text-gray-300">
            {{ t('seedance.settings.apiKeyProvider') }}
            <Select
              v-model="draft.api_key_provider"
              class="mt-2"
              :options="providerOptions"
              :disabled="saving || clearingKey"
              :aria-label="t('seedance.settings.apiKeyProvider')"
              data-test="api-key-provider"
            />
          </label>
          <p class="mt-2 text-xs leading-5 text-[var(--seedance-muted)]">
            {{ t('seedance.settings.apiKeyProviderHint') }}
          </p>
          <div class="mt-4 flex items-center gap-2 text-sm">
            <span
              class="h-2 w-2 rounded-full"
              :class="providerConfigured ? 'bg-success' : 'bg-gray-500'"
            />
            <span :class="providerConfigured ? 'text-success' : 'text-gray-400'">
              {{ providerConfigured ? t('seedance.settings.apiKeyConfigured') : t('seedance.ui.keyNotConfigured') }}
            </span>
          </div>
          <input
            v-model="apiKey"
            type="password"
            autocomplete="new-password"
            :disabled="saving || clearingKey"
            class="seedance-control mt-4"
            :placeholder="t('seedance.settings.apiKeyHint')"
          >
          <p class="mt-2 text-xs leading-5 text-[var(--seedance-muted)]">
            {{ t('seedance.settings.apiKeySafeHint') }}
          </p>
          <div class="mt-4 flex flex-wrap gap-2">
            <Button
              type="button"
              variant="secondary"
              :loading="connectionLoading"
              :disabled="saving || clearingKey"
              @click="testConnection"
            >
              {{ t('seedance.settings.testConnection') }}
            </Button>
            <Button
              type="button"
              variant="danger"
              :disabled="saving || !providerConfigured"
              @click="openClearConfirmation"
            >
              {{ t('seedance.ui.clearKey') }}
            </Button>
          </div>
          <p
            v-if="connectionResult"
            class="mt-3 text-sm text-gray-300"
          >
            {{ connectionResult }}
          </p>
        </SeedancePanel>

        <SeedancePanel
          :title="t('seedance.settings.appSettings')"
          :description="t('seedance.settings.appSettingsDescription')"
        >
          <div class="space-y-4">
            <div class="flex flex-wrap items-center gap-3">
              <Switch
                v-model="appDraft.logger_enabled"
                :label="t('settings.enableLogging')"
              />
              <span class="text-xs text-gray-400">{{ t('settings.onSave') }}</span>
            </div>
            <div>
              <div class="flex flex-wrap items-center gap-3">
                <Switch
                  v-model="appDraft.paid_generation_confirmation_enabled"
                  :label="t('settings.paidGenerationConfirmation')"
                />
                <span class="text-xs text-gray-400">{{ t('settings.onSave') }}</span>
              </div>
              <p
                v-if="!appDraft.paid_generation_confirmation_enabled"
                class="mt-2 text-xs text-warning-400"
              >
                {{ t('settings.noPaidConfirmation') }}
              </p>
            </div>
            <div
              v-if="configStore.config?.ark_audit_available"
              data-test="ark-audit-setting"
            >
              <div class="flex flex-wrap items-center gap-3">
                <Switch
                  :model-value="configStore.config.ark_audit_enabled === true"
                  :disabled="auditSaving || saving || executingMigration"
                  :label="t('settings.arkAuditEnabled')"
                  @update:model-value="setArkAuditEnabled"
                />
                <span class="text-xs text-gray-400">{{ t('settings.immediate') }}</span>
              </div>
              <p class="mt-2 text-xs text-[var(--seedance-muted)]">
                {{ t('settings.arkAuditHint') }}
              </p>
              <p
                v-if="auditError"
                class="mt-2 text-sm text-danger"
                role="alert"
              >
                {{ auditError }}
              </p>
            </div>
            <div data-test="cli-generation-setting">
              <div class="flex flex-wrap items-center gap-x-3 gap-y-1">
                <Switch
                  :model-value="configStore.config?.cli_generation_enabled === true"
                  :disabled="cliGenerationSaving || saving || executingMigration"
                  :label="t('settings.cliGenerationEnabled')"
                  @update:model-value="requestCliGenerationEnabled"
                />
                <span class="text-xs text-gray-400">{{ t('settings.cliImmediate') }}</span>
              </div>
              <p class="mt-2 text-xs text-[var(--seedance-muted)]">
                {{ t('settings.cliGenerationHint') }}
              </p>
              <p
                v-if="cliGenerationError"
                role="alert"
                class="mt-2 text-sm text-danger"
              >
                {{ cliGenerationError }}
              </p>
            </div>
          </div>
        </SeedancePanel>

        <div class="grid gap-5 lg:grid-cols-2 xl:col-span-2">
          <SeedancePanel
            :title="t('seedream.settings.defaults')"
            :description="t('seedream.settings.defaultsDescription')"
          >
            <div class="grid gap-4 sm:grid-cols-2">
              <label class="text-sm text-gray-300">
                {{ t('settings.defaultModel') }}
                <Select
                  v-model="seedreamDraft.default_model"
                  class="mt-2"
                  :options="seedreamModelOptions"
                  :aria-label="t('settings.defaultModel')"
                  data-test="seedream-settings-model"
                  @update:model-value="fixSeedreamDefault"
                />
              </label>
              <label class="text-sm text-gray-300">
                {{ t('seedream.create.resolution') }}
                <Select
                  v-model="seedreamDraft.default_resolution"
                  class="mt-2"
                  :options="seedreamResolutionOptions"
                  :aria-label="t('seedream.create.resolution')"
                  data-test="seedream-settings-resolution"
                />
              </label>
              <label class="text-sm text-gray-300">
                {{ t('seedream.create.ratio') }}
                <Select
                  v-model="seedreamDraft.default_ratio"
                  class="mt-2"
                  :options="seedreamRatioOptions"
                  :aria-label="t('seedream.create.ratio')"
                  data-test="seedream-settings-ratio"
                />
              </label>
              <label class="text-sm text-gray-300">
                {{ t('seedream.settings.defaultCount') }}
                <Select
                  v-model="seedreamDraft.default_count"
                  class="mt-2"
                  :options="seedreamCountOptions"
                  :aria-label="t('seedream.settings.defaultCount')"
                  data-test="seedream-settings-count"
                />
              </label>
            </div>
            <p class="mt-3 text-xs leading-5 text-[var(--seedance-muted)]">
              {{ t('seedream.settings.defaultCountHint') }}
            </p>
          </SeedancePanel>

          <SeedancePanel
            :title="t('seedance.settings.defaults')"
            :description="t('seedance.settings.defaultsDescription')"
          >
            <div class="grid gap-4 sm:grid-cols-2">
              <label class="text-sm text-gray-300">
                {{ t('settings.defaultModel') }}
                <Select
                  v-model="draft.default_model"
                  class="mt-2"
                  :options="seedanceModelOptions"
                  :aria-label="t('settings.defaultModel')"
                  @update:model-value="correctDefault"
                />
              </label>
              <label class="text-sm text-gray-300">
                {{ t('seedance.settings.resolution') }}
                <Select
                  v-model="draft.default_resolution"
                  class="mt-2"
                  :options="seedanceResolutionOptions"
                  :aria-label="t('seedance.settings.resolution')"
                />
              </label>
              <label class="text-sm text-gray-300">
                {{ t('seedance.create.ratio') }}
                <Select
                  v-model="draft.default_ratio"
                  class="mt-2"
                  :options="seedanceRatioOptions"
                  :aria-label="t('seedance.create.ratio')"
                />
              </label>
              <label class="text-sm text-gray-300">
                {{ t('seedance.create.duration') }}
                <Select
                  v-model="draft.default_duration"
                  class="mt-2"
                  :options="seedanceDurationOptions"
                  :aria-label="t('seedance.create.duration')"
                />
              </label>
            </div>
            <div class="mt-5 flex flex-wrap gap-6">
              <Switch
                v-model="draft.default_generate_audio"
                :label="t('seedance.create.generateAudio')"
              />
              <Switch
                v-model="draft.default_return_last_frame"
                :label="t('seedance.create.returnLastFrame')"
              />
            </div>
          </SeedancePanel>
        </div>

        <div class="grid gap-5 lg:grid-cols-2 xl:col-span-2">
          <SeedancePanel
            :title="t('storage.title')"
            :description="t('storage.description')"
          >
            <div class="grid gap-4">
              <label class="text-sm text-gray-300">
                {{ t('storage.projectDir') }}
                <span class="mt-2 flex flex-col gap-2 sm:flex-row">
                  <input
                    ref="projectDirectoryInput"
                    :value="projectDisplayPath"
                    class="seedance-control min-w-0 flex-1"
                    readonly
                    data-test="storage-project-dir"
                  >
                  <Button
                    type="button"
                    class="h-[42px] shrink-0"
                    icon-only
                    :aria-label="t('storage.projectDir')"
                    :tooltip="t('storage.projectDir')"
                    @click="selectStorageDirectory('project_dir')"
                  >
                    <FolderOpen
                      class="h-5 w-5"
                      aria-hidden="true"
                    />
                  </Button>
                </span>
                <span class="mt-2 block text-xs text-[var(--seedance-muted)]">
                  {{ t('storage.projectDirHint') }}
                </span>
              </label>
              <label class="text-sm text-gray-300">
                {{ t('storage.aiCacheDir') }}
                <span class="mt-2 flex flex-col gap-2 sm:flex-row">
                  <input
                    :value="cacheDisplayPath"
                    class="seedance-control min-w-0 flex-1"
                    readonly
                    data-test="storage-cache-dir"
                  >
                  <Button
                    type="button"
                    class="h-[42px] shrink-0"
                    icon-only
                    :aria-label="t('storage.aiCacheDir')"
                    :tooltip="t('storage.aiCacheDir')"
                    @click="selectStorageDirectory('cache_dir')"
                  >
                    <FolderOpen
                      class="h-5 w-5"
                      aria-hidden="true"
                    />
                  </Button>
                </span>
                <span class="mt-2 block text-xs text-[var(--seedance-muted)]">
                  {{ t('storage.aiCacheDirHint') }}
                </span>
              </label>
            </div>
            <p
              v-if="migrationError"
              class="mt-3 text-sm text-danger"
              data-test="storage-migration-error"
            >
              {{ t('storage.migrationFailed') }}: {{ migrationError }}
            </p>
          </SeedancePanel>

          <SeedancePanel
            :title="t('settings.processingDefaults')"
            :description="t('settings.processingDefaultsDescription')"
          >
            <label class="block max-w-sm text-sm text-gray-300">
              {{ t('settings.defaultBackgroundModel') }}
              <Select
                v-model="processingDraft.background_model"
                class="mt-2"
                :options="backgroundModelOptions"
                :aria-label="t('settings.defaultBackgroundModel')"
                data-test="processing-background-model"
              />
            </label>
            <p class="mt-3 text-xs leading-5 text-[var(--seedance-muted)]">
              {{ t('settings.defaultBackgroundModelHint') }}
            </p>
          </SeedancePanel>
        </div>

        <ProjectPreviewCleanup
          class="xl:col-span-2"
          :disabled="saving || executingMigration || restartRequired"
        />
      </form>
    </main>

    <div
      v-if="cliGenerationConfirm"
      ref="cliGenerationModalRoot"
      class="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="cli-generation-title"
      aria-describedby="cli-generation-description"
      data-test="cli-generation-confirm"
      @keydown="onCliGenerationKeydown"
      @click.self="cancelCliGeneration"
    >
      <div class="max-w-md rounded-xl border border-dark-border bg-dark-surface p-6">
        <h2
          id="cli-generation-title"
          class="text-lg font-semibold text-white"
        >
          {{ t('settings.cliGenerationConfirmTitle') }}
        </h2>
        <p
          id="cli-generation-description"
          class="mt-3 text-gray-300"
        >
          {{ t('settings.cliGenerationConfirmBody') }}
        </p>
        <div class="mt-5 flex justify-end gap-2">
          <Button
            type="button"
            variant="secondary"
            :disabled="cliGenerationSaving"
            @click="cancelCliGeneration"
          >
            {{ t('common.cancel') }}
          </Button>
          <Button
            type="button"
            :loading="cliGenerationSaving"
            :disabled="cliGenerationSaving"
            @click="saveCliGeneration(true)"
          >
            {{ t('common.confirm') }}
          </Button>
        </div>
      </div>
    </div>

    <div
      v-if="confirmClear"
      ref="clearModalRoot"
      class="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="clear-key-title"
      aria-describedby="clear-key-description"
      @keydown="onClearKeydown"
      @click.self="closeClearConfirmation"
    >
      <div class="max-w-md rounded-xl border border-dark-border bg-dark-surface p-6">
        <h2
          id="clear-key-title"
          class="text-lg font-semibold text-white"
        >
          {{ t('seedance.settings.clearKeyTitle') }} · {{ providerOptions.find(option => option.value === draft.api_key_provider)?.label }}
        </h2>
        <p
          id="clear-key-description"
          class="mt-3 text-gray-300"
        >
          {{ t('seedance.settings.clearKeyConfirmation') }}
        </p>
        <div class="mt-5 flex justify-end gap-2">
          <Button
            type="button"
            variant="secondary"
            @click="closeClearConfirmation"
          >
            {{ t('common.cancel') }}
          </Button>
          <Button
            type="button"
            variant="danger"
            :loading="clearingKey"
            @click="clearKey"
          >
            {{ t('seedance.ui.clearKey') }}
          </Button>
        </div>
      </div>
    </div>

    <div
      v-if="migrationSummary"
      class="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="storage-migration-title"
      aria-describedby="storage-migration-description"
      data-test="storage-migration-confirm"
    >
      <div class="max-w-lg rounded-xl border border-dark-border bg-dark-surface p-6">
        <h2
          id="storage-migration-title"
          class="text-lg font-semibold text-white"
        >
          {{ t('storage.migrationTitle') }}
        </h2>
        <p
          id="storage-migration-description"
          class="mt-3 text-gray-300"
        >
          {{ t('storage.migrationDescription') }}
        </p>
        <ul class="mt-4 space-y-3">
          <li
            v-for="entry in migrationSummary.entries"
            :key="entry.kind"
            class="rounded-lg border border-[var(--seedance-border)] bg-black/15 p-3 text-sm"
          >
            <p class="font-medium text-gray-200">
              {{ entry.kind === 'project' ? t('storage.scopeProject') : t('storage.scopeAiCache') }}
            </p>
            <p class="mt-1 break-all text-gray-400">
              {{ entry.source }} → {{ entry.target }}
            </p>
            <p class="mt-1 text-xs text-[var(--seedance-muted)]">
              {{ entry.file_count }} · {{ formatBytes(entry.total_bytes) }}
            </p>
          </li>
        </ul>
        <p class="mt-4 text-sm text-gray-300">
          {{ t('storage.keepOldNotice') }}
        </p>
        <p class="mt-2 text-sm text-amber-300">
          {{ t('storage.restartNotice') }}
        </p>
        <p
          v-if="migrationProgress"
          class="mt-3 text-sm text-gray-300"
        >
          {{ t('storage.migrationProgress', { copied: migrationProgress.copied, total: migrationProgress.total }) }}
        </p>
        <div class="mt-5 flex justify-end gap-2">
          <Button
            type="button"
            variant="secondary"
            :disabled="executingMigration"
            @click="closeMigrationConfirmation"
          >
            {{ t('common.cancel') }}
          </Button>
          <Button
            type="button"
            variant="danger"
            :loading="executingMigration"
            @click="executeMigration"
          >
            {{ t('storage.migrationConfirm') }}
          </Button>
        </div>
      </div>
    </div>

    <div
      v-if="restartRequired"
      class="fixed inset-0 z-[60] flex items-center justify-center bg-black/80 p-4"
      role="alertdialog"
      aria-modal="true"
      aria-labelledby="storage-restart-title"
      aria-describedby="storage-restart-description"
      data-test="storage-restart-required"
    >
      <div class="max-w-md rounded-xl border border-dark-border bg-dark-surface p-6">
        <h2
          id="storage-restart-title"
          class="text-lg font-semibold text-white"
        >
          {{ t('storage.restartRequiredTitle') }}
        </h2>
        <p
          id="storage-restart-description"
          class="mt-3 text-gray-300"
        >
          {{ t('storage.restartRequiredDescription') }}
        </p>
        <div class="mt-5 flex justify-end gap-2">
          <Button
            type="button"
            variant="secondary"
            @click="closeApp"
          >
            {{ t('storage.closeApp') }}
          </Button>
          <Button
            type="button"
            data-test="storage-restart-now"
            @click="restartNow"
          >
            {{ t('storage.restartNow') }}
          </Button>
        </div>
      </div>
    </div>

    <div
      v-if="confirmLeave"
      ref="leaveModalRoot"
      class="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="unsaved-settings-title"
      aria-describedby="unsaved-settings-description"
      :aria-busy="saving"
      @keydown="onLeaveKeydown"
      @click.self="continueEditing"
    >
      <div class="w-full max-w-xl rounded-xl border border-dark-border bg-dark-surface p-6">
        <h2
          id="unsaved-settings-title"
          class="text-lg font-semibold text-white"
        >
          {{ t('seedance.settings.unsavedTitle') }}
        </h2>
        <p
          id="unsaved-settings-description"
          class="mt-3 text-gray-300"
        >
          {{ t('seedance.settings.unsavedDescription') }}
        </p>
        <p
          v-if="leaveError"
          class="mt-3 text-sm text-danger"
          role="alert"
        >
          {{ leaveError }}
        </p>
        <div class="mt-5 flex flex-wrap justify-end gap-2">
          <Button
            type="button"
            :loading="saving"
            :disabled="!settingsReady"
            data-test="settings-save-and-leave"
            @click="saveAndLeave"
          >
            {{ t('seedance.settings.saveAndLeave') }}
          </Button>
          <Button
            type="button"
            variant="secondary"
            :disabled="saving"
            data-test="settings-continue-editing"
            @click="continueEditing"
          >
            {{ t('seedance.settings.continueEditing') }}
          </Button>
          <Button
            type="button"
            variant="danger"
            :disabled="saving"
            @click="discardAndLeave"
          >
            {{ t('seedance.settings.discardAndLeave') }}
          </Button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Save, FolderOpen } from 'lucide-vue-next';
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { onBeforeRouteLeave, useRouter } from 'vue-router';
import { api } from '@/api';
import Button from '@/components/common/Button.vue';
import Select from '@/components/common/Select.vue';
import Switch from '@/components/common/Switch.vue';
import Header from '@/components/layout/Header.vue';
import AppUpdateSettings from '@/components/layout/AppUpdateSettings.vue';
import GamSkillsSettings from '@/components/settings/GamSkillsSettings.vue';
import ProjectPreviewCleanup from '@/components/settings/ProjectPreviewCleanup.vue';
import SeedancePageBar from '@/components/seedance/SeedancePageBar.vue';
import SeedancePanel from '@/components/seedance/SeedancePanel.vue';
import { trapModalTab } from '@/modal-focus';
import { currentRegion } from '@/region';
import { customKeyModelOptions } from '@/custom-key-models';
import { storageRootForSelection } from '@/storage-paths';
import { correctDuration, correctResolution, DURATION_OPTIONS, formatBytes, MODEL_RESOLUTIONS, validationIssueForApiError } from '@/seedance-ui';
import {
  ALLOWED_COUNTS,
  ALLOWED_RATIOS,
  correctResolution as correctSeedreamResolution,
  DEFAULT_COUNT,
  SEEDREAM_55,
  SEEDREAM_55_ENABLED,
  MODEL_RESOLUTIONS as SEEDREAM_MODEL_RESOLUTIONS,
} from '@/seedream-ui';
import { useConfigStore } from '@/stores/config';
import { useProjectStore } from '@/stores/project';
import { useSeedanceStore } from '@/stores/seedance';
import { useSeedreamStore } from '@/stores/seedream';
import type {
  ApiKeyProvider,
  ProcessingSettings,
  SeedanceSettings,
  SeedreamSettings,
  StorageMigrationProgress,
  StorageMigrationSummary,
  StorageSettings,
  StorageSettingsDraft,
} from '@/types';

const { t } = useI18n();
const router = useRouter();
const store = useSeedanceStore();
const seedreamStore = useSeedreamStore();
const configStore = useConfigStore();
const projectStore = useProjectStore();
const apiKey = ref('');
const connectionResult = ref('');
const confirmClear = ref(false);
const clearModalRoot = ref<HTMLElement | null>(null);
const confirmLeave = ref(false);
const leaveError = ref('');
const leaveModalRoot = ref<HTMLElement | null>(null);
const savedSnapshot = ref('');
const pendingRoute = ref('');
const connectionLoading = ref(false);
let connectionRevision = 0;
const saving = ref(false);
const auditSaving = ref(false);
const auditError = ref('');
const cliGenerationConfirm = ref(false);
const cliGenerationSaving = ref(false);
const cliGenerationError = ref('');
const cliGenerationModalRoot = ref<HTMLElement | null>(null);
let cliGenerationTrigger: HTMLElement | null = null;
const initialLoadComplete = ref(false);
const seedanceSettingsLoaded = ref(Boolean(store.settings));
const clearingKey = ref(false);
const saveFeedback = ref('');
const saveFailed = ref(false);
const allowedCounts = ALLOWED_COUNTS;
let clearTrigger: HTMLElement | null = null;
let leaveTrigger: HTMLElement | null = null;
let allowPendingNavigation = false;
const appDraft = reactive({
  logger_enabled: false,
  paid_generation_confirmation_enabled: true,
});
const processingDraft = reactive<ProcessingSettings>({
  background_model: 'u2net',
});
const seedreamDraft = reactive<SeedreamSettings>({
  default_count: DEFAULT_COUNT,
  default_model: 'pro',
  default_resolution: '2K',
  default_ratio: '16:9',
});
type SeedanceDraft = Omit<SeedanceSettings, 'api_key_configured' | 'configured_providers' | 'retention_days' | 'last_cleanup_at' | 'default_priority' | 'default_expires_after'>;
const draft = reactive<SeedanceDraft & { api_key_provider: ApiKeyProvider }>({
  api_key_provider: 'volcengine',
  cache_dir: '',
  default_model: 'mini',
  default_resolution: '720p',
  default_ratio: '16:9',
  default_duration: 4,
  default_generate_audio: true,
  default_return_last_frame: true,
});
// Storage-location drafts hold the *configured* values; the inputs display
// the resolved absolute paths. Edits stay draft-only until Save is clicked.
const projectDirectoryInput = ref<HTMLInputElement | null>(null);
const storageSettings = ref<StorageSettings | null>(null);
const storageDraft = reactive({ project_dir: '', cache_dir: '' });
const migrationSummary = ref<StorageMigrationSummary | null>(null);
const migrationError = ref('');
const migrationProgress = ref<StorageMigrationProgress | null>(null);
const executingMigration = ref(false);
const restartRequired = ref(false);
const settings = computed(() => store.settings);
const providerOptions = computed(() => [
  { value: 'volcengine', label: t('seedance.settings.volcengine') },
  { value: 'byteplus', label: t('seedance.settings.byteplus') },
]);
const providerConfigured = computed(() => {
  const saved = settings.value;
  if (!saved) return false;
  return saved.configured_providers?.includes(draft.api_key_provider)
    ?? (saved.api_key_configured && (saved.api_key_provider ?? 'volcengine') === draft.api_key_provider);
});
const settingsReady = computed(() => Boolean(
  store.settings
  && !clearingKey.value
  && seedanceSettingsLoaded.value
  && seedreamStore.settings
  && configStore.config
  && !seedreamStore.error
  && !configStore.error
));
const supported = computed(() => MODEL_RESOLUTIONS[draft.default_model]);
const seedanceModelOptions = computed(() => customKeyModelOptions(draft.api_key_provider, [
  { value: 'standard', label: t('seedance.models.standard') },
  { value: 'fast', label: t('seedance.models.fast') },
  { value: 'mini', label: t('seedance.models.mini') },
]));
const seedanceResolutionOptions = computed(() => supported.value.map(value => ({ value, label: value })));
const seedanceRatioOptions = computed(() => [
  { value: 'adaptive', label: t('seedance.create.adaptive') },
  { value: '16:9', label: '16:9' },
  { value: '1:1', label: '1:1' },
  { value: '4:3', label: '4:3' },
]);
const seedanceDurationOptions = computed(() => DURATION_OPTIONS.map(value => ({ value, label: t('seedance.ui.seconds', { value }) })));
const seedreamAllowedRatios = ALLOWED_RATIOS;
const seedreamSupportedResolutions = computed(() => SEEDREAM_MODEL_RESOLUTIONS[seedreamDraft.default_model]);
const seedreamModelOptions = computed(() => customKeyModelOptions(draft.api_key_provider, [
  ...(SEEDREAM_55_ENABLED ? [{ value: SEEDREAM_55, label: t('seedream.models.seedream55') }] : []),
  { value: 'pro', label: t('seedream.models.pro') },
  { value: 'flash', label: t('seedream.models.flash') },
]));
const seedreamResolutionOptions = computed(() => seedreamSupportedResolutions.value.map(value => ({ value, label: value })));
const seedreamRatioOptions = computed(() => seedreamAllowedRatios.map(value => ({ value, label: value })));
const seedreamCountOptions = computed(() => allowedCounts.map(value => ({ value, label: String(value) })));
// Labels mirror backgroundModelName in model-status.ts; kept inline because the
// source-evaluation tests run this setup without module imports.
const backgroundModelOptions = computed(() => [
  { value: 'u2net', label: 'U²-Net' },
  ...(configStore.config?.background_models?.includes('birefnet-lite-onnx')
    ? [{ value: 'birefnet-lite-onnx', label: 'BiRefNet Lite FP16' }]
    : [{ value: 'birefnet-comfy', label: 'BiRefNet' }]),
]);
const currentSnapshot = computed(() => JSON.stringify({
  app: { ...appDraft },
  processing: { ...processingDraft },
  seedance: { ...draft },
  seedream: { ...seedreamDraft },
  storage: { ...storageDraft },
  apiKeyChanged: apiKey.value.length > 0,
}));
// Relative configured values display as the backend-resolved absolute roots;
// a chosen (absolute) directory displays as itself.
const isAbsoluteStoragePath = (value: string) => /^(~|[a-zA-Z]:[\\/]|\\\\|\/)/.test(value.trim());
const storageDisplayPath = (draft: string, resolvedRoot: string | undefined) => (
  isAbsoluteStoragePath(draft) ? draft : resolvedRoot ?? draft
);
const projectDisplayPath = computed(() => storageDisplayPath(storageDraft.project_dir, storageSettings.value?.projects_root));
const cacheDisplayPath = computed(() => storageDisplayPath(storageDraft.cache_dir, storageSettings.value?.ai_cache_root));
// Textual comparison is only an immediate hint for routing the save; the
// backend re-resolves and stays the authority on physical path equality.
const storagePathsChanged = computed(() => Boolean(
  storageSettings.value
  && (storageDraft.project_dir !== storageSettings.value.project_dir
    || storageDraft.cache_dir !== storageSettings.value.cache_dir)
));
const hasUnsavedChanges = computed(() => (
  savedSnapshot.value.length > 0 && currentSnapshot.value !== savedSnapshot.value
));
watch(currentSnapshot, () => {
  saveFailed.value = false;
  if (hasUnsavedChanges.value) saveFeedback.value = '';
});
const settingsError = computed(() => {
  if (store.error) {
    const issue = validationIssueForApiError(store.error);
    const code = /^[A-Z0-9_]{1,64}$/.test(issue.code) ? issue.code : 'UNKNOWN';
    return issue.key === 'seedance.validation.generic' ? `${t(issue.key)} (${code})` : t(issue.key);
  }
  if (seedreamStore.error?.message) return seedreamStore.error.message;
  return configStore.error ?? '';
});

onMounted(async () => {
  seedanceSettingsLoaded.value = false;
  const [settingsLoaded, , , storageResult] = await Promise.all([
    store.loadSettings(),
    configStore.loadConfig(),
    seedreamStore.loadSettings(),
    api.storage.getSettings(),
  ]);
  seedanceSettingsLoaded.value = settingsLoaded;
  initialLoadComplete.value = true;
  if (storageResult.success) {
    storageSettings.value = storageResult.settings;
    storageDraft.project_dir = storageResult.settings.project_dir;
    storageDraft.cache_dir = storageResult.settings.cache_dir;
  }
  if (store.settings) syncSeedanceDraft(store.settings);
  if (configStore.config) syncAppDraft(configStore.config);
  if (seedreamStore.settings) Object.assign(seedreamDraft, seedreamStore.settings);
  markSettingsSaved();
  if (router.currentRoute.value.query.section === 'storage') {
    await nextTick();
    projectDirectoryInput.value?.focus();
  }
});

function syncSeedanceDraft(value: SeedanceSettings) {
  const { api_key_configured, configured_providers, ...defaults } = value;
  // Legacy keys always belong to Volcengine. Region only suggests a first provider.
  const provider = defaults.api_key_provider ?? (api_key_configured ? 'volcengine' : configured_providers?.[0])
    ?? (currentRegion.value === 'US' ? 'byteplus' : 'volcengine');
  Object.assign(draft, defaults, { api_key_provider: provider });
  draft.default_duration = correctDuration(draft.default_duration);
  if (configStore.config) configStore.config.seedance = value;
}

watch(settings, (value) => {
  if (value) {
    syncSeedanceDraft(value);
    // Fallback while the storage endpoint is unavailable: keep the cache
    // directory draft aligned with the Seedance settings.
    if (!storageSettings.value) storageDraft.cache_dir = value.cache_dir;
  }
}, { immediate: true });

watch(() => seedreamStore.settings, (value) => {
  if (value) Object.assign(seedreamDraft, value);
}, { immediate: true });

watch(() => configStore.config, (value) => {
  if (value) {
    syncAppDraft(value);
    if (!storageSettings.value && value.project_dir) storageDraft.project_dir = value.project_dir;
  }
}, { immediate: true });

onBeforeUnmount(() => {
  closeClearConfirmation();
});

onBeforeRouteLeave((to) => {
  // A committed migration makes this runtime stale: the only allowed exits
  // are the one-click restart or closing the app from the blocking overlay.
  if (restartRequired.value) return false;
  if (saving.value) return false;
  if (!hasUnsavedChanges.value || allowPendingNavigation) {
    allowPendingNavigation = false;
    return true;
  }
  pendingRoute.value = to.fullPath;
  openLeaveConfirmation();
  return false;
});

function correctDefault() {
  draft.default_resolution = correctResolution(draft.default_model, draft.default_resolution);
}

function fixSeedreamDefault() {
  seedreamDraft.default_resolution = correctSeedreamResolution(
    seedreamDraft.default_model,
    seedreamDraft.default_resolution
  );
}

function syncAppDraft(config: {
  logger_enabled: boolean;
  paid_generation_confirmation_enabled: boolean;
  processing?: ProcessingSettings;
}) {
  appDraft.logger_enabled = config.logger_enabled;
  appDraft.paid_generation_confirmation_enabled = config.paid_generation_confirmation_enabled !== false;
  if (config.processing) processingDraft.background_model = config.processing.background_model;
}

function markSettingsSaved() {
  savedSnapshot.value = currentSnapshot.value;
}

function openLeaveConfirmation() {
  leaveTrigger = document.activeElement as HTMLElement;
  leaveError.value = '';
  confirmLeave.value = true;
  void nextTick(() => leaveModalRoot.value?.querySelector<HTMLElement>('[data-test="settings-continue-editing"]')?.focus());
}

function continueEditing() {
  if (saving.value) return;
  confirmLeave.value = false;
  pendingRoute.value = '';
  leaveTrigger?.focus();
  leaveTrigger = null;
}

async function discardAndLeave() {
  if (saving.value) return;
  const destination = pendingRoute.value;
  confirmLeave.value = false;
  pendingRoute.value = '';
  allowPendingNavigation = true;
  await router.push(destination);
}

async function saveAndLeave() {
  if (saving.value || !confirmLeave.value) return;
  leaveError.value = '';
  try {
    const saved = await save();
    if (migrationSummary.value) {
      // Storage changes must finish the existing migration and restart flow.
      confirmLeave.value = false;
      pendingRoute.value = '';
      return;
    }
    if (!saved) {
      leaveError.value = settingsError.value || migrationError.value || t('seedance.settings.saveFailed');
      return;
    }
    confirmLeave.value = false;
    pendingRoute.value = '';
    const failure = await router.push('/');
    if (!failure) projectStore.setCurrentProject(null);
  } catch {
    leaveError.value = settingsError.value || migrationError.value || t('seedance.settings.saveFailed');
  }
}

function onLeaveKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    continueEditing();
    return;
  }
  if (leaveModalRoot.value) trapModalTab(event, leaveModalRoot.value);
}

async function selectStorageDirectory(field: 'project_dir' | 'cache_dir') {
  const path = await api.system.selectDirectory();
  if (!path) return;
  const currentRoot = field === 'project_dir'
    ? storageSettings.value?.projects_root
    : storageSettings.value?.ai_cache_root;
  storageDraft[field] = storageRootForSelection(path, field === 'project_dir' ? 'project' : 'cache', currentRoot);
}

watch(() => draft.api_key_provider, () => {
  apiKey.value = '';
}, { flush: 'sync' });

function resetConnection() {
  connectionRevision++;
  connectionResult.value = '';
  connectionLoading.value = false;
}

watch([() => draft.api_key_provider, apiKey], resetConnection, { flush: 'sync' });

async function testConnection() {
  const revision = ++connectionRevision;
  connectionLoading.value = true;
  try {
    const result = await store.testConnection(apiKey.value, draft.api_key_provider);
    if (!result || revision !== connectionRevision) return;
    connectionResult.value = result.success
      ? t('seedance.ui.connectionOk')
      : `${result.error.code}: ${result.error.message}`;
  } finally {
    if (revision === connectionRevision) connectionLoading.value = false;
  }
}

async function openClearConfirmation() {
  clearTrigger = document.activeElement as HTMLElement;
  confirmClear.value = true;
  await nextTick();
  clearModalRoot.value?.querySelector<HTMLElement>('button:not([disabled])')?.focus();
}

function closeClearConfirmation() {
  confirmClear.value = false;
  clearTrigger?.focus();
  clearTrigger = null;
}

function onClearKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    closeClearConfirmation();
    return;
  }
  if (clearModalRoot.value) trapModalTab(event, clearModalRoot.value);
}

async function clearKey() {
  clearingKey.value = true;
  const saved = await store.saveSettings({ api_key_provider: draft.api_key_provider, api_key: null });
  clearingKey.value = false;
  if (saved) {
    apiKey.value = '';
    resetConnection();
    closeClearConfirmation();
    saveFeedback.value = t('seedance.settings.saved');
  }
}

async function save() {
  if (!settingsReady.value) return;
  if (saving.value) return false;
  saving.value = true;
  saveFeedback.value = '';
  saveFailed.value = false;
  migrationError.value = '';
  try {
    const saved = storagePathsChanged.value ? await saveWithMigrationCheck() : await savePlain();
    saveFailed.value = !saved && !migrationSummary.value;
    return saved;
  } catch {
    saveFailed.value = true;
    return false;
  } finally {
    saving.value = false;
  }
}

async function requestCliGenerationEnabled(enabled: boolean) {
  if (cliGenerationSaving.value || saving.value || executingMigration.value) return;
  cliGenerationError.value = '';
  if (!enabled) return saveCliGeneration(false);
  cliGenerationTrigger = document.activeElement as HTMLElement;
  cliGenerationConfirm.value = true;
  await nextTick();
  cliGenerationModalRoot.value?.querySelector<HTMLElement>('button')?.focus();
}

function cancelCliGeneration() {
  if (cliGenerationSaving.value) return;
  cliGenerationConfirm.value = false;
  cliGenerationTrigger?.focus();
}

function onCliGenerationKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    event.preventDefault();
    cancelCliGeneration();
  } else if (cliGenerationModalRoot.value) trapModalTab(event, cliGenerationModalRoot.value);
}

async function saveCliGeneration(enabled: boolean) {
  if (cliGenerationSaving.value || (enabled && !cliGenerationConfirm.value)) return;
  cliGenerationSaving.value = true;
  const saved = await configStore.setCliGenerationEnabled(enabled, enabled);
  cliGenerationSaving.value = false;
  if (!saved) cliGenerationError.value = t('settings.cliGenerationSaveFailed');
  else {
    cliGenerationConfirm.value = false;
    cliGenerationTrigger?.focus();
  }
}

async function setArkAuditEnabled(enabled: boolean) {
  if (auditSaving.value || !configStore.config?.ark_audit_available) return;
  auditSaving.value = true;
  auditError.value = '';
  try {
    const saved = await configStore.setArkAuditEnabled(enabled);
    if (!saved) auditError.value = t('settings.arkAuditSaveFailed');
  } finally {
    auditSaving.value = false;
  }
}

async function savePlain() {
  const appSaved = await configStore.saveConfig({ ...appDraft, processing: { ...processingDraft } });
  const update = { ...draft, ...(apiKey.value.trim() ? { api_key: apiKey.value.trim() } : {}) };
  const seedanceSaved = appSaved ? await store.saveSettings(update) : null;
  const seedreamSaved = seedanceSaved ? await seedreamStore.saveSettings({ ...seedreamDraft }) : null;
  if (seedreamSaved) {
    apiKey.value = '';
    markSettingsSaved();
    saveFeedback.value = t('seedance.settings.saved');
  }
  return Boolean(seedreamSaved);
}

async function saveWithMigrationCheck() {
  // A newly entered API key travels inside the transactional draft: it is
  // committed together with every other setting on execute, and nothing is
  // persisted when the migration fails. After a successful migration the app
  // restarts anyway, so the Seedance manager picks the key up on next launch.
  const combined: StorageSettingsDraft = {
    logger_enabled: appDraft.logger_enabled,
    paid_generation_confirmation_enabled: appDraft.paid_generation_confirmation_enabled,
    processing: { ...processingDraft },
    project_dir: storageDraft.project_dir,
    seedance: {
      ...draft,
      cache_dir: storageDraft.cache_dir,
      ...(apiKey.value.trim() ? { api_key: apiKey.value.trim() } : {}),
    },
    seedream: { ...seedreamDraft },
  };
  const result = await api.storage.saveSettings(combined);
  if (!result.success) {
    migrationError.value = result.error.message;
    return false;
  }
  if (!result.migration_required) {
    // Equivalent paths save immediately. Refresh the active provider and key status.
    if (!await store.loadSettings()) return false;
    apiKey.value = '';
    // The storage endpoint persisted the app-level keys too; mirror the
    // processing defaults so the editor picks them up without a reload.
    if (configStore.config) configStore.config.processing = { ...processingDraft };
    if (storageSettings.value) {
      storageSettings.value = {
        ...storageSettings.value,
        project_dir: storageDraft.project_dir,
        cache_dir: storageDraft.cache_dir,
      };
    }
    markSettingsSaved();
    saveFeedback.value = t('seedance.settings.saved');
    return true;
  }
  migrationSummary.value = result.migration;
  return false;
}

function closeMigrationConfirmation() {
  migrationSummary.value = null;
  migrationProgress.value = null;
}

async function executeMigration() {
  if (!migrationSummary.value) return;
  executingMigration.value = true;
  migrationError.value = '';
  migrationProgress.value = null;
  window.addEventListener('storage-migration-progress', onMigrationProgress);
  try {
    const result = await api.storage.executeMigration(migrationSummary.value.token);
    if (!result.success) {
      // Nothing was committed: keep the draft dirty so the user can retry.
      migrationError.value = result.error.message;
      migrationSummary.value = null;
      return;
    }
    migrationSummary.value = null;
    markSettingsSaved();
    restartRequired.value = true;
  } finally {
    executingMigration.value = false;
    window.removeEventListener('storage-migration-progress', onMigrationProgress);
  }
}

function onMigrationProgress(event: Event) {
  migrationProgress.value = (event as CustomEvent<StorageMigrationProgress>).detail;
}

async function restartNow() {
  // Enter the application close flow immediately: the bridge records the
  // restart intent and destroys the window, so there is no plain-save
  // success message to wait for.
  await api.lifecycle.requestAppRestart();
}

function closeApp() {
  // Route through the backend so the closed event runs the regular cleanup;
  // PyWebView does not reliably route a plain JS window close to the native
  // window.
  api.lifecycle.closeApp();
}
</script>
