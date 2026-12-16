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
      { resolve: { success: true, data: { summary: { usage: {}, layers: [] }, billing: { settled_credits: 90, charged_credits: 0, source: 'api-key' } } } },
      { resolve: { success: true, data: { summary: { usage: {}, layers: [] }, billing: { settled_credits: 90, charged_credits: 0, source: 'api-key' } } } },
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

  assert.match(html, /data-test="ai-split-estimate"/);
  assert.equal(bindings.aiSplitFrames.value.length, 2);
  assert.equal(bindings.aiSplitFrames.value.length * bindings.prechargeCredits, 180);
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
