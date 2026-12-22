import assert from 'node:assert/strict';
import { after, test } from 'node:test';
import { closeSfcRenderer, renderSfc } from './vue-render-helper.mjs';
import { closeFrontendHarness, createScriptedPyWebViewBridge } from './scripted-pywebview-bridge.mjs';

after(closeSfcRenderer);
after(closeFrontendHarness);

const project = {
  id: 'hero/idle', role: 'hero', action: 'idle', name: 'idle', path: '/projects/hero/idle',
  video_path: '', frame_interval: 1, created_at: '', modified_at: '',
  steps: {
    '1': { completed: true, data_ready: true, count: 2 },
    '2': { completed: true, data_ready: true, count: 2, result_model: 'ai-layer-split' },
  },
};
const frames = [0, 1].map(index => ({
  path: `/projects/hero/idle/output/01_frames/frame_${index}.png`,
  filename: `frame_${index}.png`,
  url: '',
}));
const result = {
  result_id: 'result-001', batch_id: 'batch-001', created_at: '2026-12-16T00:00:00Z',
  status: 'complete', frame_count: 2, frames: frames.map(frame => frame.filename),
  source_fingerprint: 'source', path: '/projects/hero/idle/output/02_layers/result-001', source_matches: true,
};

test('AI matting processes all frames then publishes one selectable result', async () => {
  const bridge = createScriptedPyWebViewBridge({
    get_frames: [{ resolve: {
      success: true, frames, total: 2, timeline_total: 2, page: 1, page_size: 200, total_pages: 1, hidden_count: 0,
    } }],
    seedream_list_layer_results: [
      { resolve: { success: true, data: { results: [] } } },
      { resolve: { success: true, data: { results: [result] } } },
    ],
    seedream_begin_layer_batch: [{ resolve: { success: true, data: { batch_id: 'batch-001', raw_dir: '/raw', source_fingerprint: 'source' } } }],
    seedream_process_layer_frame: [
      { resolve: { success: true, data: { summary: { usage: {}, layers: [] }, billing: { settled_credits: 60, charged_credits: 0, source: 'api-key' } } } },
      { resolve: { success: true, data: { summary: { usage: {}, layers: [] }, billing: { settled_credits: 60, charged_credits: 0, source: 'api-key' } } } },
    ],
    seedream_publish_layer_batch: [{ resolve: { success: true, data: result } }],
    seedream_select_layer_result: [{ resolve: { success: true, data: result } }],
    get_project: [{ resolve: project }, { resolve: project }],
    get_frame_url: Array.from({ length: 4 }, () => ({ resolve: 'media://layer-preview' })),
  });
  let bindings;
  const html = await renderSfc('views/Editor/Step2Background.vue', {
    piniaState: {
      project: { currentProject: project },
      config: { config: { seedance: { api_key_configured: true } } },
      process: { s2Params: { model: 'ai-layer-split', processed: false } },
    },
    configureSetup(value) { bindings = value; },
  });
  await new Promise(resolve => setImmediate(resolve));

  assert.match(html, /data-test="ai-split-confirm"/);
  assert.equal(bindings.aiSplitFrames.value.length, 2);
  assert.match(bindings.costLabel(2), /火山方舟/);
  await bindings.startAiSplit();

  const methods = bridge.calls.map(call => call.method);
  assert.equal(methods.filter(method => method === 'seedream_process_layer_frame').length, 2);
  assert.equal(methods.filter(method => method === 'seedream_publish_layer_batch').length, 1);
  assert.equal(methods.includes('seedream_split_layers'), false);
  assert.ok(methods.indexOf('seedream_begin_layer_batch') < methods.indexOf('seedream_process_layer_frame'));
  assert.ok(methods.lastIndexOf('seedream_process_layer_frame') < methods.indexOf('seedream_publish_layer_batch'));
  assert.equal(bindings.selectedAiResult.value, 'result-001');
  assert.match(bindings.formatAiResultTime(result.created_at), /2026/);
  assert.equal(bindings.s2Params.value.processed, true);
});

test('resume reuses the original batch and sends only missing frames', async () => {
  const pending = {
    batch_id: 'batch-001', completed_count: 1, remaining: [frames[1].filename],
    local_frames: [], unknown_frame: null, prompt: 'original',
  };
  const bridge = createScriptedPyWebViewBridge({
    get_frames: [{ resolve: { success: true, frames, total: 2, total_pages: 1 } }],
    seedream_list_layer_results: [
      { resolve: { success: true, data: { results: [], pending_batches: [pending] } } },
      { resolve: { success: true, data: { results: [result], pending_batches: [] } } },
    ],
    seedream_process_layer_frame: [{ resolve: { success: true, data: { summary: {}, billing: { settled_credits: 60 } } } }],
    seedream_publish_layer_batch: [{ resolve: { success: true, data: result } }],
    seedream_select_layer_result: [{ resolve: { success: true, data: result } }],
    get_project: [{ resolve: project }, { resolve: project }],
    get_frame_url: Array.from({ length: 4 }, () => ({ resolve: 'media://layer-preview' })),
  });
  let bindings;
  await renderSfc('views/Editor/Step2Background.vue', {
    piniaState: {
      project: { currentProject: project },
      config: { config: { seedance: { api_key_configured: true } } },
      process: { s2Params: { model: 'ai-layer-split', processed: false } },
    },
    configureSetup(value) { bindings = value; },
  });
  await new Promise(resolve => setImmediate(resolve));
  const [batch] = bindings.pendingBatches.value;
  assert.equal(bindings.paidFrames(batch), 1);
  await bindings.resumeBatch({ ...batch, unknown_frame: frames[1].filename });
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_process_layer_frame'));
  await bindings.resumeBatch(batch);
  const sent = bridge.calls.filter(call => call.method === 'seedream_process_layer_frame');
  assert.equal(sent.length, 1);
  assert.equal(sent[0].args[0].image_path, frames[1].path);
  assert.equal(sent[0].args[0].batch_id, batch.batch_id);
  assert.equal(sent[0].args[0].resume, true);
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_begin_layer_batch'));
  assert.equal(bindings.pendingBatches.value.length, 0);
  assert.equal(bindings.selectedAiResult.value, result.result_id);
});

test('Step 3 shows the published source and warns only for stale output', async () => {
  const render = (source, step3) => renderSfc('views/Editor/Step3PostProcess.vue', {
    piniaState: { project: { currentProject: { ...project, steps: { '2': source, '3': step3 } } } },
  });
  const stale = await render({ ...project.steps['2'], result_id: 'result-002' }, { count: 2, source_matches: false });
  assert.match(stale, /云端 AI 抠图 · result-002/);
  assert.match(stale, /抠图来源已变更/);
  for (const [model, label] of [['birefnet-comfy', 'BiRefNet'], ['u2net', 'U²-Net']]) {
    const html = await render({ count: 1, completed: true, result_model: model }, { count: 0, source_matches: false });
    assert.ok(html.includes(label));
    assert.doesNotMatch(html, /抠图来源已变更/);
  }
  assert.match(await render({ count: 0 }, {}), /暂无抠图结果/);
});

test('comparison keeps a shared filename across versions without selecting a result', async () => {
  const bridge = createScriptedPyWebViewBridge({});
  let view;
  const other = { ...result, result_id: 'result-002', frames: ['frame_1.png', 'frame_2.png'], source_fingerprint: 'older' };
  const html = await renderSfc('views/Editor/LayerComparison.vue', {
    props: { current: result, results: [result, other], start: 'frame_1.png' },
    configureSetup(value) { view = value; },
  });
  assert.match(html, /不同源帧/);
  assert.deepEqual([...view.timeline.value], ['frame_1.png']);
  assert.doesNotMatch(html, /<dialog|type="range"|预览背景色/);
  view.player.startComparison(result, [result, other]);
  view.updateTimeline('frame_1.png');
  view.setShowAll(true);
  assert.deepEqual([...view.timeline.value], ['frame_0.png', 'frame_1.png', 'frame_2.png']);
  assert.equal(view.filename.value, 'frame_1.png');
  view.player.nextFrame();
  assert.equal(view.filename.value, 'frame_2.png');
  assert.equal(view.player.currentFrame.comparisonPaths[0], '');
  view.player.nextFrame();
  assert.equal(view.filename.value, 'frame_0.png');
  assert.equal(bridge.calls.length, 0);
});

test('either side can preview local output without selecting it as the project source', async () => {
  const bridge = createScriptedPyWebViewBridge({});
  const local = { ...result, result_id: 'local', local_model: 'birefnet-comfy', path: '/example/02_no_bg' };
  const other = { ...result, result_id: 'result-002', available_frames: ['frame_1.png'] };
  let view;
  const html = await renderSfc('views/Editor/LayerComparison.vue', {
    props: { current: result, results: [local, result, other], start: 'frame_0.png' },
    configureSetup(value) { view = value; },
  });
  assert.match(html, /compare-left/);
  assert.match(html, /compare-right/);
  assert.doesNotMatch(html, /<dialog|预览背景色/);
  view.player.startComparison(result, [local, result, other]);
  view.updateTimeline('frame_0.png');
  assert.equal(view.filename.value, 'frame_1.png');
  assert.equal(view.player.currentFrame.comparisonPaths[1], other.path + '/frame_1.png');
  view.choose(0, 'local');
  view.choose(1, result.result_id);
  assert.match(view.label(view.pair.value[0]), /本地模型 · BiRefNet · 2 帧/);
  assert.equal(view.filename.value, 'frame_1.png');
  assert.equal(view.timeline.value.length, 2);
  view.choose(0, other.result_id);
  view.choose(1, 'local');
  assert.deepEqual(view.pair.value.map(item => item.result_id), ['result-002', 'local']);
  assert.equal(bridge.calls.length, 0);
});

test('disjoint versions show every frame and flag unverified legacy sources', async () => {
  const local = { ...result, result_id: 'local', local_model: 'u2net', source_fingerprint: null,
    frames: ['frame_2.png'], frame_count: 1 };
  let view;
  const html = await renderSfc('views/Editor/LayerComparison.vue', {
    props: { current: local, results: [local, result], start: '' },
    configureSetup(value) { view = value; },
  });
  assert.match(html, /没有同名的可用帧/);
  assert.match(html, /无法确认原始帧/);
  assert.deepEqual([...view.timeline.value], ['frame_0.png', 'frame_1.png', 'frame_2.png']);
  assert.deepEqual(view.comparisonFrames().map(frame => frame.comparisonPaths), [
    ['', result.path + '/frame_0.png'], ['', result.path + '/frame_1.png'], [local.path + '/frame_2.png', ''],
  ]);
});

test('Step 2 puts comparison under preview colors in both modes only with multiple versions', async () => {
  const local = { ...result, result_id: 'local', local_model: 'u2net', path: '/example/02_no_bg' };
  for (const model of ['u2net', 'ai-layer-split']) {
    const cloud = model === 'ai-layer-split';
    const render = multiple => renderSfc('views/Editor/Step2Background.vue', {
      piniaState: { process: { s2Params: { model, alpha_matting: false } } },
      configureSetup(view) {
        view.localResult.value = multiple || !cloud ? local : null;
        view.aiResults.value = multiple || cloud ? [result] : [];
        view.selectedAiResult.value = result.result_id;
      },
    });
    const html = await render(true);
    const colors = html.indexOf('aria-label="预览背景色"');
    const compare = html.indexOf('data-test="toggle-layer-comparison"');
    const next = html.indexOf(cloud ? 'data-test="ai-split-panel"' : 'Alpha Matting</label>');
    assert.ok(colors >= 0 && colors < compare && compare < next);
    assert.doesNotMatch(html, /更换播放器背景色|previewBgHint|<div[^>]*border-t[^>]*data-test="ai-split-panel"/);
    assert.doesNotMatch(await render(false), /toggle-layer-comparison/);
  }
});

test('history keeps comparison without rename or calibration controls', async () => {
  const bridge = createScriptedPyWebViewBridge({});
  const html = await renderSfc('views/Editor/LayerResultTools.vue', {
    props: { current: result, results: [result, { ...result, result_id: 'result-002' }] },
  });
  assert.match(html, /对比版本/);
  assert.doesNotMatch(html, /版本名称|位置校准|保存名称|<input/);
  assert.equal(bridge.calls.length, 0);
});
