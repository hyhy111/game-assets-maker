import assert from 'node:assert/strict';
import { after, test } from 'node:test';
import { closeSfcRenderer, renderSfc } from './vue-render-helper.mjs';
import { closeFrontendHarness, createScriptedPyWebViewBridge } from './scripted-pywebview-bridge.mjs';

after(closeSfcRenderer);
after(closeFrontendHarness);

test('preview FPS follows the active step and saves only the edited FPS', async () => {
  const bridge = createScriptedPyWebViewBridge({
    save_step_params: [{ resolve: true }, { resolve: true }, { resolve: true }],
  });
  let controls;
  await renderSfc('components/player/PlayerControls.vue', {
    configureSetup(value) { controls = value; },
  });
  const { processStore: store, playerStore, projectStore } = controls;
  projectStore.currentProject = { id: 'hero/idle', steps: {} };
  store.applyStepParams(1, { fps: 24 });
  store.applyStepParams(2, { fps: 10 });
  store.applyStepParams(3, { fps: 10 });
  function edit(value) {
    const event = { target: { value: String(value) } };
    controls.onFpsInput(event);
    controls.onFpsBlur(event);
  }
  store.goToStep(2);
  assert.equal(playerStore.playbackFps, 10);
  edit(12);
  store.goToStep(3);
  assert.equal(playerStore.playbackFps, 12);
  edit(15);
  store.goToStep(1);
  assert.equal(playerStore.playbackFps, 24);
  edit(20);
  store.goToStep(2);
  assert.equal(playerStore.playbackFps, 15);
  assert.deepEqual([store.s1Params.fps, store.s2Params.fps, store.s3Params.fps], [20, 15, 15]);
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(bridge.calls.map(call => call.args), [
    ['hero/idle', 2, { fps: 12 }],
    ['hero/idle', 3, { fps: 15 }],
    ['hero/idle', 1, { fps: 20 }],
  ]);
});

test('only the first successful extraction resets both FPS settings', async () => {
  const project = { id: 'hero/idle', steps: { 1: { completed: true } } };
  const bridge = createScriptedPyWebViewBridge({
    get_project: [{ resolve: project }, { resolve: project }],
  });
  let panel;
  await renderSfc('views/Editor/Step1Extract.vue', {
    configureSetup(value) { panel = value; },
  });
  const { processStore: store, playerStore, projectStore } = panel;
  projectStore.currentProject = { id: 'hero/idle', steps: { 1: { completed: false } } };
  store.initProgressListeners();
  async function complete(id) {
    store.currentTask = id;
    store.taskStatus = { step: 1, status: 'running' };
    bridge.window.dispatchEvent(new CustomEvent('task-complete', { detail: { taskId: id, success: true } }));
    await new Promise(resolve => setImmediate(resolve));
  }
  store.applyStepParams(1, { fps: 24 });
  store.applyStepParams(2, { fps: 15 });
  await complete('first');
  assert.equal(playerStore.playbackFps, 10);
  assert.deepEqual([store.s1Params.fps, store.s2Params.fps, store.s3Params.fps], [10, 10, 10]);
  store.applyStepParams(1, { fps: 18 });
  store.applyStepParams(3, { fps: 15 });
  await complete('second');
  assert.deepEqual([store.s1Params.fps, store.s2Params.fps, store.s3Params.fps], [18, 15, 15]);
});
