<template>
  <div class="min-h-screen bg-dark-bg">
    <Header
      sticky
      page-aligned
    />
    <main class="mx-auto w-full max-w-[1320px] px-4 py-6 sm:px-6">
      <div
        class="creation-frame w-full rounded-[24px] border border-[#3b3b3b] bg-[#1f1f1f]"
        :class="{ 'mode-switched': modeSwitched }"
        :data-mode="workspace.activeMode"
        data-test="ai-creation-work-area"
      >
        <KeepAlive>
          <SeedreamCreate
            v-if="workspace.activeMode === 'image'"
            embedded
            :show-batch-list="false"
            :creation-mode="workspace.activeMode"
            @change-mode="workspace.activeMode = $event"
          />
          <SeedanceCreate
            v-else
            embedded
            :show-task-list="false"
            :creation-mode="workspace.activeMode"
            @change-mode="workspace.activeMode = $event"
          />
        </KeepAlive>
      </div>

      <RecentGenerations />
    </main>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onMounted, ref, watch } from 'vue';
import { onBeforeRouteLeave, useRoute } from 'vue-router';
import Header from '@/components/layout/Header.vue';
import RecentGenerations from '@/components/ai-creation/RecentGenerations.vue';
import { useAICreationStore } from '@/stores/aiCreation';
import { useAuthStore } from '@/stores/auth';
import SeedanceCreate from './SeedanceCreate.vue';
import SeedreamCreate from './SeedreamCreate.vue';

const route = useRoute();
const workspace = useAICreationStore();
const auth = useAuthStore();
const modeSwitched = ref(false);
if (route.query.mode === 'video') workspace.activeMode = 'video';
if (route.query.mode === 'image') workspace.activeMode = 'image';

watch(
  () => workspace.activeMode,
  () => { modeSwitched.value = true; },
  { once: true },
);

watch(() => auth.isLoggedIn, (loggedIn) => {
  workspace.setGenerationSource(loggedIn ? 'forfuner-ai' : 'api-key');
}, { immediate: true });

onMounted(async () => {
  await nextTick();
  window.scrollTo({ top: workspace.workspaceScrollY, behavior: 'auto' });
});

onBeforeRouteLeave(() => {
  workspace.rememberWorkspaceScroll(window.scrollY);
});
</script>

<style scoped>
/* Keep the slider position on the persistent frame across cached form swaps. */
@property --creation-mode-position {
  syntax: '<percentage>';
  inherits: true;
  initial-value: 0%;
}

.creation-frame {
  --creation-mode-position: 0%;
  --content-offset: -6px;
}

.creation-frame[data-mode="video"] {
  --creation-mode-position: 100%;
  --content-offset: 6px;
}

.creation-frame :deep(.creation-mode-indicator) {
  transform: translateX(var(--creation-mode-position));
  transition: none;
}

@media (prefers-reduced-motion: no-preference) {
  .creation-frame {
    transition: --creation-mode-position 200ms ease-out;
  }

  .mode-switched :deep(.creation-prompt),
  .mode-switched :deep(.creation-controls > :not(:first-child, :last-child)) {
    animation: creation-content-in 180ms cubic-bezier(0.22, 1, 0.36, 1);
  }
}

@keyframes creation-content-in {
  from {
    opacity: 0.5;
    transform: translateX(var(--content-offset));
  }
}
</style>
