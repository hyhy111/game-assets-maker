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
const layerResult = {
  result_id: 'result-001', batch_id: 'batch-001', created_at: '2026-12-20T00:00:00Z',
  status: 'complete', frame_count: 2, frames: frames.map(frame => frame.filename),
  source_fingerprint: 'source', path: '/projects/hero/idle/output/02_layers/result-001', source_matches: true,
};
const CAPS = {
  models: [{ model: 'srv-55-a', displayName: '平台模型A', sizes: ['1K', '2K'] }],
  maxImages: 2,
};
const sleep = (ms) => new Promise(resolve => setTimeout(resolve, ms));
const tick = () => new Promise(resolve => setImmediate(resolve));

function times(count, value) {
  return Array.from({ length: count }, () => ({ resolve: value }));
}

async function mountStep2({ piniaState = {}, extraScript = {}, beforeRender, debounceWait = 60 } = {}) {
  const bridge = createScriptedPyWebViewBridge({
    set_platform_config: times(20, { success: true }),
    get_config: times(10, { seedance: { api_key_configured: true }, background_models: ['u2net'] }),
    get_frames: times(10, {
      success: true, frames, total: 2, timeline_total: 2, page: 1, page_size: 200, total_pages: 1, hidden_count: 0,
    }),
    seedream_list_layer_results: times(20, { success: true, data: { results: [], pending_batches: [] } }),
    seedream_select_layer_result: times(20, { success: true, data: layerResult }),
    seedream_layer_split_capabilities: times(20, { success: true, data: CAPS }),
    get_frame_url: times(20, 'media://layer-preview'),
    get_project: times(20, project),
    ...extraScript,
  });
  let bindings;
  const html = await renderSfc('views/Editor/Step2Background.vue', {
    route: '/editor',
    piniaState: {
      project: { currentProject: project },
      process: { s2Params: { model: 'ai-layer-split', processed: false } },
      config: { config: { seedance: { api_key_configured: true }, background_models: ['u2net'] } },
      ...piniaState,
    },
    configureSetup(value) {
      bindings = value;
      beforeRender?.(value);
    },
  });
  await tick();
  await sleep(debounceWait);
  await tick();
  return { bridge, bindings, html };
}

test('Step 2 defaults to custom API key even when creation draft uses ForFuner AI, and selector is independent', async () => {
  const { bridge, bindings, html } = await mountStep2({
    piniaState: {
      auth: { status: 'authenticated', token: 'jwt-token', userInfo: { userId: 'user-1' } },
      'ai-creation': { generationSource: 'forfuner-ai' },
    },
  });
  assert.equal(bindings.aiSplitSource.value, 'api-key');
  assert.equal(bindings.isPlatformSource.value, false);
  assert.equal(bindings.aiCreation, undefined);
  assert.match(html, /data-test="ai-split-source-api-key"/);
  assert.match(html, /data-test="ai-split-source-forfuner-ai"/);
  assert.match(html, /data-test="ai-split-estimate"/);
  assert.match(html, /data-test="ai-split-custom-key-note"/);
  assert.doesNotMatch(html, /data-test="ai-split-platform-model"/);
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_layer_split_capabilities'));

  bindings.selectAiSplitSource('forfuner-ai');
  await sleep(60);
  assert.equal(bindings.isPlatformSource.value, true);
  assert.ok(bridge.calls.some(call => call.method === 'seedream_layer_split_capabilities'));

  bindings.selectAiSplitSource('api-key');
  assert.equal(bindings.aiSplitSource.value, 'api-key');
  assert.equal(bindings.isPlatformSource.value, false);
});

test('custom API key missing shows quick settings button, blocks batch creation, and jumps to settings page', async () => {
  const { bridge, bindings, html } = await mountStep2({
    piniaState: { config: { config: { seedance: { api_key_configured: false }, background_models: ['u2net'] } } },
    extraScript: {
      get_config: times(10, { seedance: { api_key_configured: false }, background_models: ['u2net'] }),
    },
  });
  assert.equal(bindings.showCustomKeyRequired.value, true);
  assert.equal(bindings.aiSplitDisabled.value, true);
  assert.match(html, /data-test="ai-split-key-required-box"/);
  assert.match(html, /data-test="ai-split-go-settings"/);
  assert.match(html, /去设置 API Key/);

  await bindings.startAiSplit();
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_begin_layer_batch'));
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_process_layer_frame'));

  await bindings.goToApiKeySettings();
  assert.equal(bindings.router.currentRoute.value.path, '/ai-creation/settings');
});

test('stale cached api_key_configured=true with empty key on disk is caught before any batch/frame call', async () => {
  const { bridge, bindings } = await mountStep2({
    piniaState: { config: { config: { seedance: { api_key_configured: true }, background_models: ['u2net'] } } },
    extraScript: {
      get_config: times(10, { seedance: { api_key_configured: false }, background_models: ['u2net'] }),
    },
  });
  assert.equal(bindings.showCustomKeyRequired.value, true, 'openAiSplit 应用了真实 get_config 刷新缓存');
  assert.equal(bindings.aiSplitDisabled.value, true);
  await bindings.startAiSplit();
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_begin_layer_batch'));
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_process_layer_frame'));
  assert.equal(bindings.aiSplitState.error, '请先在设置中配置自定义 Key。');
});

test('backend API_KEY_NOT_CONFIGURED during custom-key run shows Chinese hint and settings button, not raw English', async () => {
  const { bridge, bindings } = await mountStep2({
    extraScript: {
      seedream_begin_layer_batch: [{ resolve: { success: true, data: { batch_id: 'batch-001' } } }],
      seedream_process_layer_frame: [{
        resolve: {
          success: false,
          error: { code: 'API_KEY_NOT_CONFIGURED', message: 'Configure an API key before continuing', field: 'api_key' },
        },
      }],
    },
  });
  await bindings.startAiSplit();
  assert.equal(bindings.customKeyRejected.value, true);
  assert.equal(bindings.showCustomKeyRequired.value, true);
  assert.equal(bindings.aiSplitDisabled.value, true);
  assert.match(bindings.aiSplitState.error, /请先在设置中配置自定义 Key/);
  assert.doesNotMatch(bindings.aiSplitState.error, /Configure an API key before continuing/);
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_publish_layer_batch'));
});

test('platform source while logged out shows login reminder + login button, never fetches quote or falls back to key', async () => {
  const { bridge, bindings, html } = await mountStep2({
    piniaState: { auth: { status: 'guest' } },
    beforeRender: (value) => value.selectAiSplitSource('forfuner-ai'),
  });
  assert.equal(bindings.platformLoginRequired.value, true);
  assert.equal(bindings.aiSplitDisabled.value, true);
  assert.match(html, /data-test="ai-split-platform-login-box"/);
  assert.match(html, /data-test="ai-split-go-login"/);
  assert.match(html, /当前未登录/);
  assert.doesNotMatch(html, /data-test="ai-split-platform-model"/);

  await sleep(400);
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_layer_split_capabilities'));
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_quote_layer_split'));
  await bindings.startAiSplit();
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_process_layer_frame'));

  await bindings.goToPlatformLogin();
  assert.equal(bindings.router.currentRoute.value.path, '/login');
  assert.equal(bindings.router.currentRoute.value.query.redirect, '/editor');
});

test('platform single-frame insufficient credits shows server shortfall message and blocks startAiSplit', async () => {
  const insufficient = {
    quote: 80, canSubmit: false, shortfall: 60,
    message: '当前模型和规格可用积分不足，还差 60 分', generalAvailable: 20, bonusAvailable: 0,
  };
  const { bridge, bindings } = await mountStep2({
    piniaState: { auth: { status: 'authenticated', token: 'jwt-token', userInfo: { userId: 'user-1' } } },
    extraScript: {
      seedream_quote_layer_split: times(10, { success: true, data: insufficient }),
    },
    beforeRender: (value) => value.selectAiSplitSource('forfuner-ai'),
    debounceWait: 450,
  });
  assert.equal(bindings.platformSplit.quote, 80);
  assert.equal(bindings.platformSplit.canSubmit, false);
  assert.equal(bindings.aiSplitDisabled.value, true);
  assert.equal(bindings.aiSplitDisabledHint.value, '当前模型和规格可用积分不足，还差 60 分');

  await bindings.startAiSplit();
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_begin_layer_batch'));
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_process_layer_frame'));
});

test('platform single-frame quote passes but multi-frame total exceeds usable credits -> batch insufficient prompt and block', async () => {
  const { bridge, bindings } = await mountStep2({
    piniaState: { auth: { status: 'authenticated', token: 'jwt-token', userInfo: { userId: 'user-1' } } },
    extraScript: {
      seedream_quote_layer_split: times(10, {
        success: true,
        data: {
          quote: 80, canSubmit: true, shortfall: 0, message: '',
          generalAvailable: 100, bonusAvailable: 20,
        },
      }),
    },
    beforeRender: (value) => value.selectAiSplitSource('forfuner-ai'),
    debounceWait: 450,
  });
  assert.equal(bindings.aiSplitFrames.value.length, 2);
  assert.equal(bindings.platformSplit.canSubmit, true, '服务端单帧报价是可提交的');
  assert.equal(bindings.platformCreditBlockMessage(1), '', '只买 1 帧积分够用');
  assert.match(bindings.platformCreditBlockMessage(2), /共 2 帧需 160 积分，当前可用 120 积分（还差 40 积分）/);
  assert.equal(bindings.aiSplitDisabled.value, true);
  assert.match(bindings.aiSplitDisabledHint.value, /还差 40 积分/);

  await bindings.startAiSplit();
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_begin_layer_batch'));
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_process_layer_frame'));
});

test('platform UNAUTHORIZED from quote preview prompts login and never falls back to configured custom key', async () => {
  const { bridge, bindings, html } = await mountStep2({
    piniaState: {
      auth: { status: 'authenticated', token: 'expired-token', userInfo: { userId: 'user-1' } },
      config: { config: { seedance: { api_key_configured: true }, background_models: ['u2net'] } },
    },
    extraScript: {
      seedream_quote_layer_split: times(10, {
        success: false,
        error: { code: 'UNAUTHORIZED', message: 'Token expired' },
      }),
    },
    beforeRender: (value) => value.selectAiSplitSource('forfuner-ai'),
    debounceWait: 450,
  });
  assert.equal(bindings.platformSplit.unauthorized, true);
  assert.equal(bindings.platformLoginRequired.value, true);
  assert.equal(bindings.aiSplitDisabled.value, true);

  await bindings.startAiSplit();
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_begin_layer_batch'));
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_process_layer_frame'));
  assert.equal(bindings.aiSplitState.error, bindings.t('step2.aiSplit.platformLoginHint'));
  assert.ok(html.length > 0);
});

test('platform source with sufficient credits runs frames with source/model/size and never omits platform source', async () => {
  const splitResults = [
    {
      resolve: {
        success: true, data: {
          summary: { usage: { input_images: 1, generated_images: 2 }, layers: [] },
          billing: { source: 'platform', settled_credits: 70, charged_credits: 70 },
        },
      },
    },
    {
      resolve: {
        success: true, data: {
          summary: { usage: { input_images: 1, generated_images: 2 }, layers: [] },
          billing: { source: 'platform', settled_credits: 70, charged_credits: 70 },
        },
      },
    },
  ];
  const { bridge, bindings } = await mountStep2({
    piniaState: { auth: { status: 'authenticated', token: 'jwt-token', userInfo: { userId: 'user-1' } } },
    extraScript: {
      seedream_quote_layer_split: times(10, {
        success: true,
        data: { quote: 70, canSubmit: true, shortfall: 0, message: '', generalAvailable: 500, bonusAvailable: 0 },
      }),
      seedream_begin_layer_batch: [{
        resolve: { success: true, data: { batch_id: 'batch-001', raw_dir: '/raw', source_fingerprint: 's' } },
      }],
      seedream_process_layer_frame: splitResults,
      seedream_publish_layer_batch: [{ resolve: { success: true, data: layerResult } }],
      seedream_select_layer_result: [{ resolve: { success: true, data: layerResult } }],
    },
    beforeRender: (value) => value.selectAiSplitSource('forfuner-ai'),
    debounceWait: 450,
  });
  assert.equal(bindings.platformSplit.size, '1K');
  assert.equal(bindings.platformSplit.quote, 70);
  assert.equal(bindings.aiSplitDisabled.value, false);

  await bindings.startAiSplit();
  const sent = bridge.calls.filter(call => call.method === 'seedream_process_layer_frame');
  assert.equal(sent.length, 2);
  for (const call of sent) {
    assert.equal(call.args[0].source, 'forfuner-ai', JSON.stringify(call.args));
    assert.equal(call.args[0].model, 'srv-55-a');
    assert.equal(call.args[0].size, '1K');
  }
  assert.equal(bindings.aiSplitState.completed, true);
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_publish_layer_batch') === false);
});

test('publish-only resume (0 paid frames) is allowed even when platform source selected while logged out', async () => {
  const pending = {
    batch_id: 'batch-001', completed_count: 2, remaining: [],
    local_frames: [], unknown_frame: null, prompt: 'original',
  };
  const { bridge, bindings } = await mountStep2({
    piniaState: { auth: { status: 'guest' } },
    extraScript: {
      seedream_list_layer_results: times(20, { success: true, data: { results: [], pending_batches: [pending] } }),
      seedream_publish_layer_batch: [{ resolve: { success: true, data: layerResult } }],
      seedream_select_layer_result: [{ resolve: { success: true, data: layerResult } }],
    },
    beforeRender: (value) => value.selectAiSplitSource('forfuner-ai'),
  });
  assert.equal(bindings.resumeBatchDisabled(pending), false);
  await bindings.resumeBatch(pending);
  assert.ok(bridge.calls.some(call => call.method === 'seedream_publish_layer_batch'));
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_process_layer_frame'));
});
