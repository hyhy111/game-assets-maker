<template>
  <div class="min-h-screen bg-dark-bg">
    <Header page-aligned />

    <main class="container mx-auto px-4 py-5 max-w-3xl">
      <!-- Page title -->
      <div class="mb-1 flex flex-row-reverse items-center gap-4">
        <button
          class="mb-4 ml-auto flex w-fit items-center gap-1 text-gray-400 transition-colors hover:text-white icon-button control-tooltip"
          :aria-label="t('common.back')"
          :data-tooltip="t('common.back')"
          :disabled="creating"
          @click="goBack"
        >
          <ArrowLeft
            class="h-5 w-5"
            aria-hidden="true"
          />
        </button>
        <h1 class="mb-4 text-2xl font-bold text-white">
          {{ t('projectCreate.title') }}
        </h1>
      </div>

      <Card class="!overflow-visible">
        <ProjectVideoPicker
          :videos="videos"
          :selected="selectedVideo"
          :local-path="form.videoPath"
          :loading="loadingVideos"
          :failed="videosFailed"
          :disabled="creating || choosingFile"
          @select="selectFromLibrary"
          @browse="selectVideo"
          @reload="loadVideos"
        />

        <div
          v-if="validation.info?.success"
          class="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-sm text-gray-300"
        >
          <span>{{ t('projectCreate.resolution') }} {{ validation.info.width }} × {{ validation.info.height }}</span>
          <span>{{ t('projectCreate.fps') }} {{ Math.round(validation.info.fps || 0) }}</span>
          <span>{{ t('projectCreate.totalFrames') }} {{ validation.info.frame_count }}</span>
          <span>{{ t('projectCreate.duration') }} {{ validation.info.duration_formatted }}</span>
        </div>
        <p
          v-if="validation.errors?.length"
          class="mb-3 text-sm text-danger"
          role="alert"
        >
          {{ validation.errors.join(' · ') }}
        </p>
        <p
          v-if="validation.warnings?.length"
          class="mb-3 text-sm text-warning"
        >
          {{ validation.warnings.join(' · ') }}
        </p>

        <div class="grid items-start gap-4 border-t border-dark-border pt-4 sm:grid-cols-2">
          <Combobox
            v-slot="{ open }"
            :model-value="form.role.trim() ? form.role : null"
            :disabled="creating"
            nullable
            @update:model-value="selectRole"
          >
            <div class="min-w-0 space-y-2">
              <ComboboxLabel class="block text-sm font-medium text-gray-300">
                {{ t('projectCreate.roleName') }}
              </ComboboxLabel>
              <!-- Let blur clear an empty field before the combobox can commit its first option on Tab. -->
              <div
                ref="roleMenuContainer"
                class="relative"
                @keydown.tab.capture="!form.role.trim() && $event.stopPropagation()"
                @focusin="positionRoleMenu"
                @pointerdown="positionRoleMenu"
              >
                <ComboboxInput
                  required
                  :placeholder="t('projectCreate.roleNamePlaceholder')"
                  class="w-full px-3 py-2 pr-10 bg-dark-surface border border-dark-border rounded-lg text-gray-100 placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
                  @click="!open && roleMenuButton?.$el.click()"
                  @change="editRole"
                  @blur="roleQuery = ''"
                />
                <ComboboxButton
                  ref="roleMenuButton"
                  :aria-label="t('projectCreate.chooseRole')"
                  class="absolute inset-y-0 right-0 px-3 flex items-center text-gray-400 hover:text-white"
                >
                  <ChevronDown class="w-4 h-4" />
                </ComboboxButton>
                <ComboboxOptions
                  v-if="roleOptions.length"
                  class="absolute z-50 w-full py-1 bg-dark-surface border border-dark-border rounded-lg shadow-lg overflow-auto"
                  :class="menuAbove ? 'bottom-full mb-1' : 'top-full mt-1'"
                  :style="{ maxHeight: menuHeight + 'px' }"
                >
                  <ComboboxOption
                    v-for="option in roleOptions"
                    :key="option.name"
                    v-slot="{ active, selected }"
                    :value="option.name"
                    as="template"
                  >
                    <li
                      class="px-3 py-2 text-sm cursor-pointer break-words"
                      :class="[active ? 'bg-primary/20 text-white' : 'text-gray-300', selected && 'text-primary']"
                    >
                      {{ option.create ? t('projectCreate.newRole', { name: option.name }) : option.name }}
                    </li>
                  </ComboboxOption>
                </ComboboxOptions>
              </div>
            </div>
          </Combobox>

          <div class="min-w-0 space-y-2">
            <Input
              v-model="form.action"
              :label="t('projectCreate.actionName')"
              :disabled="creating"
              :error="duplicateAction ? t('projectManager.renameErrors.RENAME_CONFLICT') : undefined"
            />
            <AnimationNamePresets
              v-model="form.action"
              :disabled="creating"
            />
          </div>
        </div>

        <p
          v-if="projectStore.error"
          class="mt-3 break-words rounded-lg border border-danger/30 bg-danger/10 p-3 text-sm text-danger"
          role="alert"
        >
          {{ projectStore.error }}
        </p>
        <div class="mt-5 flex flex-wrap justify-end gap-3">
          <Button
            variant="secondary"
            :disabled="creating"
            @click="goBack"
          >
            {{ t('common.cancel') }}
          </Button>
          <Button
            :loading="creating"
            :disabled="!canCreate"
            @click="createProject"
          >
            {{ t('projectCreate.createProject') }}
          </Button>
        </div>
      </Card>
    </main>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, reactive, onMounted, onBeforeUnmount, watch } from 'vue';
import { Combobox, ComboboxButton, ComboboxInput, ComboboxLabel, ComboboxOption, ComboboxOptions } from '@headlessui/vue';
import { useRoute, useRouter } from 'vue-router';
import { useI18n } from 'vue-i18n';
import { ArrowLeft, ChevronDown } from 'lucide-vue-next';
import { api } from '@/api';
import { useProjectStore } from '@/stores/project';
import { useSeedanceStore } from '@/stores/seedance';
import { platformReady, session } from '@/region';
import { collectProjectVideos } from '@/project-videos';
import type { SourceMedia, VideoValidation } from '@/types';
import ProjectVideoPicker from '@/components/project-manager/ProjectVideoPicker.vue';
import AnimationNamePresets from '@/components/common/AnimationNamePresets.vue';
import Card from '@/components/common/Card.vue';
import Button from '@/components/common/Button.vue';
import Input from '@/components/common/Input.vue';
import Header from '@/components/layout/Header.vue';

const router = useRouter();
const route = useRoute();
const projectStore = useProjectStore();
const seedance = useSeedanceStore();
const { t } = useI18n();

const form = reactive({
  role: typeof route.query.role === 'string' ? route.query.role : '',
  action: '',
  videoPath: ''
});

const validation = ref<VideoValidation>({ success: false });
const creating = ref(false);
const choosingFile = ref(false);
const media = ref<SourceMedia[]>([]);
const loadingVideos = ref(false);
const videosFailed = ref(false);
const videos = computed(() => collectProjectVideos(seedance.tasks, media.value));
const selectedKey = ref('');
const selectedVideo = computed(() => videos.value.find(video => video.key === selectedKey.value));
let loadId = 0;

async function loadVideos() {
  const request = ++loadId;
  loadingVideos.value = true;
  videosFailed.value = false;
  const [local] = await Promise.allSettled([api.sourceMedia.list(), seedance.loadTasks()]);
  if (request !== loadId) return;
  if (local.status === 'fulfilled') media.value = local.value;
  videosFailed.value = local.status === 'rejected' || !!seedance.error;
  loadingVideos.value = false;
}

watch(session, () => {
  media.value = [];
  void loadVideos();
});
watch(platformReady, ready => {
  if (ready !== false) void loadVideos();
});
watch(() => form.action, projectStore.clearError);

const roleQuery = ref('');
const roleMenuContainer = ref<HTMLElement | null>(null);
const roleMenuButton = ref<InstanceType<typeof ComboboxButton> | null>(null);
const menuAbove = ref(false);
const menuHeight = ref(240);
const roleOptions = computed(() => {
  const query = roleQuery.value.trim().toLowerCase();
  const options = projectStore.roles
    .filter(role => role.name.trim() && role.name.toLowerCase().includes(query))
    .map(role => ({ name: role.name, create: false }));
  const name = form.role.trim();
  if (name && !projectStore.libraryFailed && !projectStore.roles.some(role => role.name.toLowerCase() === name.toLowerCase())) {
    options.unshift({ name, create: true });
  }
  return options;
});

function positionRoleMenu() {
  const rect = roleMenuContainer.value?.getBoundingClientRect();
  if (!rect) return;
  const below = window.innerHeight - rect.bottom;
  menuAbove.value = below < 252 && rect.top > below;
  menuHeight.value = Math.max(48, Math.min(240, Math.max(rect.top, below) - 12));
}

function editRole(event: Event) {
  roleQuery.value = (event.target as HTMLInputElement).value;
  form.role = roleQuery.value;
  projectStore.clearError();
}

onMounted(() => {
  window.addEventListener('resize', positionRoleMenu);
  window.addEventListener('scroll', positionRoleMenu, { passive: true });
  void projectStore.loadProjects();
  void loadVideos();
});

onBeforeUnmount(() => {
  window.removeEventListener('resize', positionRoleMenu);
  window.removeEventListener('scroll', positionRoleMenu);
});

const duplicateAction = computed(() => {
  const role = form.role.trim().toLowerCase();
  const action = form.action.trim().toLowerCase();
  return !!role && !!action && projectStore.projects.some(project =>
    !project.legacy && project.role.toLowerCase() === role && project.action.toLowerCase() === action);
});
const canCreate = computed(() => Boolean(
  !creating.value && !choosingFile.value && !duplicateAction.value && form.role.trim() && form.action.trim()
  && (selectedVideo.value || (form.videoPath && validation.value.success && !validation.value.errors?.length))
));

function selectFromLibrary(key: string) {
  selectedKey.value = key;
  form.videoPath = '';
  validation.value = { success: false };
  projectStore.clearError();
}

async function selectVideo() {
  if (choosingFile.value || creating.value) return;
  choosingFile.value = true;
  try {
    const path = await api.system.selectVideoFile();
    if (!path) return;
    selectedKey.value = '';
    form.videoPath = path;
    projectStore.clearError();
    validation.value = { success: false };
    const result = await api.video.validateVideo(path);
    validation.value = result;
    if (!result.success && !result.errors?.length) {
      projectStore.error = result.error || t('projectCreate.validationFailed');
    }
  } catch (error) {
    projectStore.error = error instanceof Error ? error.message : t('projectCreate.validationFailed');
  } finally {
    choosingFile.value = false;
  }
}

function selectRole(role: string | null) {
  form.role = role ?? '';
  roleQuery.value = '';
  projectStore.clearError();
}

async function createProject() {
  if (!canCreate.value) return;
  const video = selectedVideo.value;
  const role = form.role.trim();
  const action = form.action.trim();
  creating.value = true;
  projectStore.clearError();
  try {
    if (video?.via === 'task') {
      const result = await seedance.handoff(video.id, role, action);
      if (!result?.success) {
        projectStore.error = seedance.error?.message || t('seedance.handoff.failed');
        return;
      }
      if (!await projectStore.loadProject(result.project_id)) return;
    } else if (video) {
      const project = await api.sourceMedia.createProject(video.id, role, action);
      projectStore.setCurrentProject(project);
    } else {
      await projectStore.createProject({ role, action, video_path: form.videoPath, frame_interval: 1 });
    }
    await router.push('/editor');
  } catch (error) {
    projectStore.error = error instanceof Error ? error.message : t('seedance.handoff.failed');
  } finally {
    creating.value = false;
  }
}

function goBack() {
  router.push('/');
}
</script>
