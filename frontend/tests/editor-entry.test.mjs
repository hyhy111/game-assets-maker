import assert from 'node:assert/strict';
import test from 'node:test';
import { readFile } from 'node:fs/promises';
import ts from 'typescript';

test('opening an editor resets its step and ignores stale frame-load results', async () => {
  const editor = await readFile(
    new URL('../src/views/Editor/EditorLayout.vue', import.meta.url),
    'utf8',
  );

  assert.match(editor, /processStore\.goToStep\(1\);/);
  assert.match(editor, /const requestId = \+\+frameLoadRequestId;/);
  assert.match(editor, /currentProject\.value\?\.id === project\.id/);
  assert.match(editor, /await loadFramesForStep\(currentStep\.value\);/);
});

test('the editor loads source frames beyond the first 500 and discards stale later pages', async () => {
  const source = await readFile(new URL('../src/views/Editor/EditorLayout.vue', import.meta.url), 'utf8');
  const method = source.slice(source.indexOf('async function loadFramesForStep('), source.indexOf('function hideCurrentFrame('));
  const javascript = ts.transpileModule(method, { compilerOptions: { target: ts.ScriptTarget.ES2022 } }).outputText;
  for (const stale of [false, true]) {
    const project = { value: { id: 'hero/idle' } };
    const calls = [];
    let loaded = [];
    let range;
    const frames = Array.from({ length: 550 }, (_, index) => ({ index }));
    const load = new Function('api', 'playerStore', 'currentProject', 'currentStep', 'hiddenFrames', 'hiddenFramePreviews',
      'timelineFrameCount', 's1Params', 'projectStore', 'logEvent', 'previewState',
      `let frameLoadRequestId = 0; ${javascript}; return loadFramesForStep;`)(
      { frame: { async getFrames(_id, _step, page, _size, _useCache, rebuild = false) {
        calls.push([page, rebuild]);
        if (page === 2 && stale) project.value = { id: 'hero/run' };
        return { success: true, total: 550, total_pages: 2, frames: frames.slice((page - 1) * 500, page * 500) };
      } } },
      { loadFrames(value) { loaded = value; }, setPlaybackRange(...args) { range = args; } },
      project, { value: 1 }, { value: [] }, { value: [] }, { value: 0 },
      { value: { start_frame: 0, end_frame: 549, frame_interval: 3 } }, {}, () => {}, { value: false },
    );
    assert.equal(await load(1), !stale);
    assert.deepEqual(calls, [[1, true], [2, false]]);
    assert.equal(loaded.length, stale ? 0 : 550);
    assert.deepEqual(range, stale ? undefined : [0, 549, 3]);
  }
});

test('before cutout, Step 2 filters extracted frames and restores original timeline slots', async () => {
  const source = await readFile(new URL('../src/views/Editor/EditorLayout.vue', import.meta.url), 'utf8');
  const method = source.slice(source.indexOf('async function loadFramesForStep('), source.indexOf('function hideCurrentFrame('));
  const js = ts.transpileModule(method, { compilerOptions: { target: ts.ScriptTarget.ES2022 } }).outputText;
  const frames = [0, 1, 2].map(index => ({ filename: index + '.png', url: 'image:' + index, timeline_index: index }));
  let hidden = ['1.png'];
  const previews = { value: [] };
  const timeline = { value: 0 };
  const player = {
    loadFrames(value) { this.frames = value; },
    setPlaybackRange(...value) { this.range = value; },
  };
  const api = { frame: {
    getHiddenFrames: async () => hidden,
    async getFrames(id, step, page, size, useCache) {
      assert.equal(step, 1);
      assert.equal(useCache, false);
      return { success: true, total: 3, total_pages: 1, frames };
    },
  } };
  const load = new Function('api', 'playerStore', 'currentProject', 'currentStep', 'hiddenFrames', 'hiddenFramePreviews',
    'timelineFrameCount', 'projectStore', 'logEvent', 'previewState',
    `let frameLoadRequestId = 0; ${js}; return loadFramesForStep;`)(
    api, player, { value: { id: 'hero/run' } }, { value: 2 }, { value: [] }, previews,
    timeline, { isStepCompleted: n => n === 1 }, () => {}, { value: false },
  );
  assert.equal(await load(2), true);
  assert.deepEqual(player.frames, [frames[0], frames[2]]);
  assert.deepEqual(previews.value, [frames[1]]);
  assert.deepEqual(player.range, [0, 1, 1]);
  assert.equal(timeline.value, 3);
  hidden = [];
  assert.equal(await load(2), true);
  assert.deepEqual(player.frames, frames);
  assert.deepEqual(previews.value, []);
});

test('a published single-frame cutout restores the same visible filename after reloading the player', async () => {
  const source = await readFile(new URL('../src/views/Editor/EditorLayout.vue', import.meta.url), 'utf8');
  const method = source.slice(source.indexOf('async function loadFramesForStep('), source.indexOf('function hideCurrentFrame('));
  const js = ts.transpileModule(method, { compilerOptions: { target: ts.ScriptTarget.ES2022 } }).outputText;
  const frames = [1, 3, 4].map(index => ({ filename: index + '.png', path: 'result-002/' + index + '.png' }));
  const player = {
    loadFrames(value) { this.frames = value; this.index = 0; },
    setPlaybackRange() { this.index = 0; },
    goToFrame(index) { this.index = index; },
  };
  const api = { frame: {
    getHiddenFrames: async () => ['2.png'],
    getFrames: async () => ({ success: true, total: 3, total_pages: 1, frames }),
  } };
  const load = new Function('api', 'playerStore', 'currentProject', 'currentStep', 'hiddenFrames', 'hiddenFramePreviews',
    'timelineFrameCount', 'projectStore', 'logEvent', 'previewState',
    `let frameLoadRequestId = 0; ${js}; return loadFramesForStep;`)(
    api, player, { value: { id: 'hero/run' } }, { value: 2 }, { value: [] }, { value: [] },
    { value: 0 }, { isStepCompleted: () => true }, () => {}, { value: null },
  );
  assert.equal(await load(2, '3.png'), true);
  assert.equal(player.frames[player.index].path, 'result-002/3.png');
});

test('frame errors, absent output and all-hidden timelines are distinct and retryable', async () => {
  const source = await readFile(new URL('../src/views/Editor/EditorLayout.vue', import.meta.url), 'utf8');
  const method = source.slice(source.indexOf('async function loadFramesForStep('), source.indexOf('function hideCurrentFrame('));
  const js = ts.transpileModule(method, { compilerOptions: { target: ts.ScriptTarget.ES2022 } }).outputText;
  const preview = { value: null };
  const currentStep = { value: 2 };
  const projectStore = { isStepCompleted: () => true };
  let response;
  let calls = 0;
  const api = { frame: {
    getHiddenFrames: async () => ['hidden.png'],
    async getFrames() {
      calls++;
      if (response instanceof Error) throw response;
      return response;
    },
  } };
  const player = { loadFrames(frames) { this.frames = frames; }, setPlaybackRange() {} };
  const load = new Function('api', 'playerStore', 'currentProject', 'currentStep', 'hiddenFrames', 'hiddenFramePreviews',
    'timelineFrameCount', 'projectStore', 'logEvent', 'previewState', 's1Params',
    `let frameLoadRequestId = 0; ${js}; return loadFramesForStep;`)(
    api, player, { value: { id: 'hero/idle' } }, currentStep, { value: [] }, { value: [] },
    { value: 0 }, projectStore, () => {}, preview, { value: null },
  );
  for (const step of [1, 2, 3]) {
    currentStep.value = step;
    for (response of [{ success: false, error: 'I/O' }, new Error('offline')]) {
      assert.equal(await load(step), false);
      assert.deepEqual(preview.value, { status: 'failed', source: step });
    }
    response = { success: true, total_pages: 0, total: 0, frames: [], timeline_total: 0 };
    assert.equal(await load(step), false);
    assert.equal(preview.value.status, 'missing');
    if (step > 1) {
      response.timeline_total = 1;
      response.hidden_previews = [{ filename: 'hidden.png', timeline_index: 0 }];
      assert.equal(await load(step), true);
      assert.equal(preview.value.status, 'hidden');
    }
    response = { success: true, total_pages: 1, total: 1, frames: [{ filename: 'visible.png' }] };
    const before = calls;
    assert.equal(await load(step), true);
    assert.equal(calls, before + 1);
    assert.equal(preview.value.status, 'ready');
    assert.equal(player.frames.length, 1);
  }
  projectStore.isStepCompleted = () => false;
  response = { success: true, total_pages: 0, total: 0, frames: [] };
  assert.equal(await load(3), false);
  assert.deepEqual(preview.value, { status: 'empty', source: 2 });
  response = { success: false, error: 'Step 2 output requires reprocessing.' };
  assert.equal(await load(3), false);
  assert.equal(preview.value.status, 'outdated');
});
