import assert from 'node:assert/strict';
import { after, test } from 'node:test';
import { createPinia, getActivePinia, setActivePinia } from 'pinia';
import { createRenderer } from 'vue';
import { createMemoryHistory, createRouter } from 'vue-router';
import { closeFrontendHarness, createScriptedPyWebViewBridge, loadFrontendModule } from './scripted-pywebview-bridge.mjs';

after(closeFrontendHarness);

async function navigation() {
  setActivePinia(createPinia());
  const router = createRouter({ history: createMemoryHistory(), routes: [
    { path: '/', component: {} }, { path: '/editor', component: {} },
    { path: '/ai-creation/settings', component: {} },
  ] });
  await router.push('/');
  const { createAgentNavigator } = await loadFrontendModule('/src/agent-navigation.ts');
  return { router, navigate: createAgentNavigator(router) };
}

test('agent resize refreshes the saved candidate in history and detail without navigating or changing drafts', async t => {
  const before = {
    local_id: 'batch', updated_at: '2026-01-01', created_at: '2026-01-01',
    attempts: [{ index: 1, updated_at: '2026-01-01', image_url: '/seedream-media/batch/image/1' }],
  };
  const saved = {
    ...before.attempts[0], image_url: '/seedream-media/batch/image/1?v=123',
    generation_layout: { target_height: 480, bottom_distance: 40 },
  };
  const { calls } = createScriptedPyWebViewBridge({
    seedream_get_batch: [{ resolve: { success: true, batch: { ...before, attempts: [saved] } } },
      { resolve: { success: true, batch: before } }],
    agent_acknowledge: [{ resolve: true }, { resolve: true }],
  });
  const { router } = await navigation();
  const { useAgentControl } = await loadFrontendModule('/src/composables/useAgentControl.ts');
  const { useSeedreamStore } = await loadFrontendModule('/src/stores/seedream.ts');
  const { useAICreationStore } = await loadFrontendModule('/src/stores/aiCreation.ts');
  const store = useSeedreamStore();
  store.upsertBatch(before);
  store.currentBatch = before;
  useAICreationStore().videoDraft.prompt = 'in progress';
  const renderer = createRenderer({ createComment: () => ({}), insert() {}, remove() {} });
  const app = renderer.createApp({ setup: useAgentControl, render: () => null });
  app.use(getActivePinia()).use(router).mount({});
  t.after(() => app.unmount());
  const resize = id => window.dispatchEvent(new CustomEvent('agent-operation', {
    detail: { operation: 'seedream.resize', request_id: id, payload: { local_id: 'batch', attempt_index: 1 } },
  }));
  const receipts = () => calls.filter(call => call.method === 'agent_acknowledge');
  resize('resized');
  await t.waitFor(() => assert.equal(receipts().length, 1));
  assert.deepEqual(calls[0].args, ['batch']);
  assert.equal(receipts()[0].args[1].ok, true);
  assert.deepEqual(store.currentBatch.attempts[0], saved);
  assert.deepEqual(store.batches[0].attempts[0], saved);
  assert.equal(router.currentRoute.value.path, '/');
  assert.equal(useAICreationStore().videoDraft.prompt, 'in progress');
  resize('missing-layout');
  await t.waitFor(() => assert.equal(receipts().length, 2));
  assert.equal(receipts()[1].args[1].ok, false);
});

test('settings navigation confirms the actual route without resetting drafts', async () => {
  createScriptedPyWebViewBridge();
  const { router, navigate } = await navigation();
  const { useAICreationStore } = await loadFrontendModule('/src/stores/aiCreation.ts');
  useAICreationStore().videoDraft.prompt = 'keep';
  const result = await navigate({ target: 'settings' });
  assert.equal(result.path, '/ai-creation/settings');
  assert.equal(router.currentRoute.value.path, '/ai-creation/settings');
  assert.equal(useAICreationStore().videoDraft.prompt, 'keep');
});


test('missing project preserves route and existing project', async () => {
  createScriptedPyWebViewBridge({ get_project: [{ resolve: null }] });
  const { router, navigate } = await navigation();
  const { useProjectStore } = await loadFrontendModule('/src/stores/project.ts');
  useProjectStore().setCurrentProject({ id: 'existing' });
  await assert.rejects(navigate({ target: 'editor', project_id: 'missing', step: 2 }), /PROJECT_NOT_FOUND/);
  assert.equal(router.currentRoute.value.path, '/');
  assert.equal(useProjectStore().currentProject.id, 'existing');
});

test('target step opens with saved parameters and same-page requests succeed', async () => {
  createScriptedPyWebViewBridge({ get_project: [{ resolve: { id: 'hero/idle', steps: { '1': { completed: true } } } }],
    get_step_params: [{ resolve: { alpha_matting: false, alpha_matting_erode_size: 7 } }] });
  const { router, navigate } = await navigation();
  const { useProcessStore } = await loadFrontendModule('/src/stores/process.ts');
  const operation = navigate({ target: 'editor', project_id: 'hero/idle', step: 2 });
  await new Promise(resolve => setTimeout(resolve, 10));
  window.dispatchEvent(new CustomEvent('agent-editor-ready', { detail: { project_id: 'hero/idle', step: 2 } }));
  await operation;
  assert.equal(router.currentRoute.value.path, '/editor');
  assert.equal(useProcessStore().currentStep, 2);
  assert.equal(useProcessStore().s2Params.alpha_matting_erode_size, 7);
  await navigate({ target: 'settings' });
  await navigate({ target: 'settings' });
});


test('loading extraction parameters does not overwrite active step preview fps', async () => {
  createScriptedPyWebViewBridge();
  setActivePinia(createPinia());
  const { useProcessStore } = await loadFrontendModule('/src/stores/process.ts');
  const { usePlayerStore } = await loadFrontendModule('/src/stores/player.ts');
  const process = useProcessStore();
  process.currentStep = 2;
  process.applyStepParams(2, { fps: 24 });
  process.applyStepParams(1, { fps: 30 });
  assert.equal(usePlayerStore().playbackFps, 24);
});
