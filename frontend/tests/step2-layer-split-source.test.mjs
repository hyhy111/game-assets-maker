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

async function mountStep2({ piniaState = {}, extraScript = {}, beforeRender, props, debounceWait = 60 } = {}) {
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
    route: '/editor', props,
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

test('Step 2 history allows selection and comparison without a rebuild button', async () => {
  const { html } = await mountStep2({
    beforeRender(view) {
      view.aiResults.value = [layerResult, { ...layerResult, result_id: 'result-002' }];
      view.selectedAiResult.value = layerResult.result_id;
    },
  });
  assert.match(html, /<button[^>]*data-test="ai-result-history"/);
  assert.doesNotMatch(html, /<select/);
  assert.match(html, /对比版本/);
  assert.doesNotMatch(html, /ai-result-restore|从已保存的素材重新生成/);
});

test('clicking the active cloud method replays the model cue without saving or submitting', async () => {
  const { bindings, bridge, html } = await mountStep2();
  const cloudButton = html.match(/<button[^>]+data-test="background-model-ai-layer-split"[^>]*>[\s\S]*?<\/button>/)?.[0];
  assert.match(cloudButton, /cloud-model-name/);
  assert.match(cloudButton, /<svg[^>]+aria-hidden="true"[^>]*>[\s\S]+?pathLength="1"/i);
  const initial = bindings.modelCue.value;
  const calls = bridge.calls.length;
  await bindings.setModel('ai-layer-split');
  await bindings.setModel('ai-layer-split');
  assert.equal(bindings.modelCue.value, initial + 2);
  assert.equal(bridge.calls.length, calls);
});

test('Cloud cutout hides technical controls and prioritizes ForFuner AI for visible frames', async () => {
  const { bridge, bindings, html } = await mountStep2({
    piniaState: { auth: { status: 'authenticated', token: 'jwt-token', userInfo: { userId: 'user-1' } } },
    props: { hiddenFrames: [frames[1].filename] },
    extraScript: {
      seedream_quote_layer_split: times(2, { success: true, data: {
        quote: 70, canSubmit: true, generalAvailable: 70, bonusAvailable: 0,
      } }),
      seedream_begin_layer_batch: [{ resolve: { success: false, error: { message: 'stop' } } }],
    },
    debounceWait: 450,
  });
  assert.match(html, /云端 AI 抠图/);
  assert.match(html, /<button[^>]*data-test="ai-split-source"/);
  assert.doesNotMatch(html, /ai-split-(prompt|platform-model|platform-size)|ai-layer-preview|尺寸档|抠图模型/);
  assert.equal(bindings.aiSplitFrames.value.length, 1);
  assert.equal(bindings.generationSource.value, 'forfuner-ai');
  assert.equal(bindings.cloudModelName.value, '平台模型A');
  assert.match(bindings.costLabel(1), /70 积分/);
  assert.match(bindings.costLabel(2), /140 积分/);
  await bindings.startAiSplit();
  const request = bridge.calls.find(c => c.method === 'seedream_begin_layer_batch').args[0];
  assert.deepEqual(request.frame_paths, [frames[0].path]);
  assert.equal(request.prompt, bindings.t('step2.aiSplit.defaultPrompt'));
});

test('guests with an existing custom key see which account will be billed', async () => {
  const { bindings, html } = await mountStep2();
  assert.match(html, /cloud-model-name"[^>]*>\s*Seedream 5\.5\s*<\/span>/);
  assert.doesNotMatch(html, /ai-split-configure-key/);
  assert.equal(bindings.generationSource.value, 'api-key');
  assert.match(bindings.costLabel(2), /火山方舟（国内版）/);
  assert.doesNotMatch(bindings.costLabel(2), /积分/);
});

test('cloud cutouts show the active custom key provider even in the Chinese UI', async () => {
  const { bindings } = await mountStep2({
    extraScript: { get_config: times(2, { seedance: { api_key_configured: true, api_key_provider: 'byteplus' } }) },
  });
  assert.equal(bindings.generationSource.value, 'api-key');
  assert.match(bindings.costLabel(2), /2 帧.*BytePlus ModelArk（国际版）/);
  assert.equal(bindings.cloudModelName.value, 'Dola Seedream 5.5');
});

test('a signed-in user can submit with a configured key when the entire batch exceeds available credits', async () => {
  const { bindings, bridge } = await mountStep2({
    piniaState: { auth: { status: 'authenticated', token: 'jwt-token', userInfo: { userId: 'user-1' } } },
    extraScript: {
      seedream_quote_layer_split: times(2, { success: true, data: {
        quote: 70, canSubmit: true, generalAvailable: 100, bonusAvailable: 0,
      } }),
      seedream_begin_layer_batch: times(1, { success: true, data: { batch_id: 'batch-001' } }),
      seedream_process_layer_frame: times(2, { success: true, data: {
        summary: {}, billing: { source: 'api-key', settled_credits: 0 },
      } }),
      seedream_publish_layer_batch: times(1, { success: true, data: layerResult }),
    },
    debounceWait: 450,
  });
  assert.equal(bindings.aiSplitDisabled.value, false);
  assert.equal(bindings.cloudModelName.value, 'Seedream 5.5');
  assert.equal(bindings.aiSplitDisabledHint.value, 'ForFuner AI 积分不足，还差 40 积分。');
  assert.match(bindings.costLabel(2), /火山方舟/);
  await bindings.startAiSplit();
  const calls = bridge.calls.filter(call => call.method === 'seedream_process_layer_frame');
  assert.equal(calls.length, 2);
  for (const { args: [payload] } of calls) {
    assert.equal(payload.source, undefined);
    assert.equal(payload.model, undefined);
    assert.equal(payload.size, undefined);
  }
});

test('cloud cutout waits for the editor to finish updating visible frames', async () => {
  for (const props of [{ visibilityUpdating: true }, { visibleFrameCount: 0 }]) {
    const { bindings, bridge } = await mountStep2({ props });
    assert.equal(bindings.aiSplitDisabled.value, true);
    await bindings.startAiSplit();
    assert.ok(!bridge.calls.some(c => c.method === 'seedream_begin_layer_batch'));
  }
});

test('hiding all frames disables cloud cutout', async () => {
  const { bindings, bridge } = await mountStep2({ props: { hiddenFrames: frames.map(f => f.filename) } });
  assert.equal(bindings.aiSplitDisabled.value, true);
  await bindings.startAiSplit();
  assert.ok(!bridge.calls.some(c => c.method === 'seedream_begin_layer_batch'));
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
  assert.equal(bindings.aiSplitState.error, bindings.t('step2.aiSplit.platformLoginHint'));
});

test('backend API_KEY_NOT_CONFIGURED during custom-key run shows a localized error', async () => {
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
    piniaState: { auth: { status: 'guest' }, config: { config: { seedance: { api_key_configured: false } } } },
    extraScript: { get_config: times(10, { seedance: { api_key_configured: false } }) },
  });
  assert.equal(bindings.platformLoginRequired.value, true);
  assert.equal(bindings.aiSplitDisabled.value, true);
  assert.match(html, /data-test="ai-split-platform-login-box"/);
  assert.match(html, /data-test="ai-split-go-login"/);
  assert.doesNotMatch(html, /data-test="ai-split-configure-key"/);
  assert.match(html, /登录 ForFuner AI/);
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
      get_config: times(10, { seedance: { api_key_configured: false } }),
      seedream_quote_layer_split: times(10, { success: true, data: insufficient }),
    },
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
      get_config: times(10, { seedance: { api_key_configured: false } }),
      seedream_quote_layer_split: times(10, {
        success: true,
        data: {
          quote: 80, canSubmit: true, shortfall: 0, message: '',
          generalAvailable: 100, bonusAvailable: 20,
        },
      }),
    },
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
  const upstreamModel = 'doubao-seedream-5-5-261028';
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
      seedream_layer_split_capabilities: times(2, {
        success: true, data: { models: [{ model: upstreamModel, sizes: ['1K'] }] },
      }),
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
    debounceWait: 450,
  });
  assert.equal(bindings.platformSplit.size, '1K');
  assert.equal(bindings.platformSplit.quote, 70);
  assert.equal(bindings.cloudModelName.value, 'Seedream 5.5');
  assert.equal(bindings.aiSplitDisabled.value, false);

  await bindings.startAiSplit();
  const sent = bridge.calls.filter(call => call.method === 'seedream_process_layer_frame');
  assert.equal(sent.length, 2);
  for (const call of sent) {
    assert.equal(call.args[0].source, 'forfuner-ai', JSON.stringify(call.args));
    assert.equal(call.args[0].model, upstreamModel);
    assert.equal(call.args[0].size, '1K');
  }
  assert.equal(bindings.aiSplitState.completed, true);
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_publish_layer_batch') === false);
});

test('dismiss only the chosen unknown submission, keeping resumable work and other projects visible', async () => {
  const warning = {
    batch_id: 'batch-004', created_at: '2026-12-23T18:42:32Z', completed_count: 0,
    remaining: [frames[0].filename], local_frames: [], unknown_frame: frames[0].filename, prompt: 'original',
  };
  const other = { ...warning, batch_id: 'batch-003' };
  const resumable = { ...warning, batch_id: 'batch-002', unknown_frame: null };
  const mount = (pending, currentProject = project) => mountStep2({
    piniaState: { project: { currentProject } },
    beforeRender(view) { view.pendingBatches.value = pending; },
    extraScript: {
      seedream_list_layer_results: times(3, { success: true, data: { results: [], pending_batches: pending } }),
    },
  });
  const { html, bindings, bridge } = await mount([warning, other, resumable]);
  assert.equal(html.match(/data-test="ai-dismiss-warning"/g)?.length, 2);
  assert.match(html, /aria-label="关闭 batch-004"/);
  assert.match(html, /data-test="ai-resume"/);
  const calls = bridge.calls.length;
  bindings.dismissBatchWarning(warning);
  assert.equal(bridge.calls.length, calls);
  assert.equal(bindings.pendingBatches.value.length, 3);
  assert.deepEqual(bindings.visiblePendingBatches.value.map(b => b.batch_id), ['batch-003', 'batch-002']);
  await bindings.loadAiResults();
  assert.equal(bindings.visiblePendingBatches.value.length, 2);

  const reopened = await mount([warning]);
  assert.doesNotMatch(reopened.html, /ai-pending-batch|重新开始会对所有可见帧再次计费/);
  const another = await mount([warning], { ...project, path: '/projects/hero/run' });
  assert.match(another.html, /ai-dismiss-warning/);
  const recreated = await mount([{ ...warning, created_at: '2026-12-24T01:23:45Z' }]);
  assert.match(recreated.html, /ai-dismiss-warning/);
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
  });
  assert.equal(bindings.resumeBatchDisabled(pending), false);
  await bindings.resumeBatch(pending);
  assert.ok(bridge.calls.some(call => call.method === 'seedream_publish_layer_batch'));
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_process_layer_frame'));
});

test('manual choice overrides the default for a whole batch and never changes the creation draft', async () => {
  const { bindings, bridge } = await mountStep2({
    piniaState: { auth: { status: 'authenticated', token: 'jwt-token', userInfo: { userId: 'user-1' } } },
    extraScript: {
      seedream_quote_layer_split: times(1, { success: true, data: {
        quote: 50, canSubmit: true, generalAvailable: 200, bonusAvailable: 0,
      } }),
      seedream_begin_layer_batch: times(1, { success: true, data: { batch_id: 'batch-001' } }),
      seedream_process_layer_frame: times(2, { success: true, data: {
        summary: {}, billing: { source: 'api-key', settled_credits: 0 },
      } }),
      seedream_publish_layer_batch: times(1, { success: true, data: layerResult }),
    },
    debounceWait: 450,
  });
  assert.equal(bindings.generationSource.value, 'forfuner-ai');
  bindings.selectSource('api-key');
  assert.equal(bindings.aiSplitDisabled.value, false);
  assert.match(bindings.costLabel(2), /火山方舟/);
  await bindings.startAiSplit();
  const calls = bridge.calls.filter(call => call.method === 'seedream_process_layer_frame');
  assert.equal(calls.length, 2);
  assert.ok(calls.every(({ args }) => args[0].source === undefined));
  assert.ok(!bridge.calls.some(({ method }) => method.includes('draft')));
});

test('selecting ForFuner AI without enough credits never submits with an existing key', async () => {
  const { bindings, bridge } = await mountStep2({
    piniaState: { auth: { status: 'authenticated', token: 'jwt-token', userInfo: { userId: 'user-1' } } },
    extraScript: {
      seedream_quote_layer_split: times(1, { success: true, data: {
        quote: 70, canSubmit: true, generalAvailable: 90, bonusAvailable: 0,
      } }),
    },
    debounceWait: 450,
  });
  assert.equal(bindings.generationSource.value, 'api-key');
  bindings.selectSource('forfuner-ai');
  assert.equal(bindings.generationSource.value, 'forfuner-ai');
  assert.equal(bindings.aiSplitDisabled.value, true);
  assert.match(bindings.aiSplitDisabledHint.value, /还差 50 积分/);
  await bindings.startAiSplit();
  assert.ok(!bridge.calls.some(({ method }) => method === 'seedream_begin_layer_batch'));
});

test('explicit custom key selection provides settings when missing, even with an active account', async () => {
  const { bindings, html } = await mountStep2({
    piniaState: { config: { config: { seedance: { api_key_configured: false } } },
      auth: { status: 'authenticated', token: 'jwt-token', userInfo: { userId: 'user-1' } } },
    extraScript: {
      get_config: times(2, { seedance: { api_key_configured: false } }),
      seedream_quote_layer_split: times(1, { success: true, data: {
        quote: 70, canSubmit: true, generalAvailable: 500, bonusAvailable: 0,
      } }),
    },
    beforeRender: view => view.selectSource('api-key'),
    debounceWait: 450,
  });
  assert.match(html, /ai-split-configure-key/);
  assert.equal(bindings.aiSplitDisabled.value, true);
  assert.equal(bindings.generationSource.value, 'api-key');
  bindings.selectSource('forfuner-ai');
  assert.equal(bindings.aiSplitDisabled.value, false);
});

const cutouts = frames.map(frame => ({ ...frame, path: `${layerResult.path}/${frame.filename}` }));

test('current-frame retry rejects stale history and comparison previews', async () => {
  const stale = { ...layerResult, source_matches: false };
  const { bindings, bridge } = await mountStep2({
    piniaState: { player: { frames: cutouts, currentIndex: 1 } },
    extraScript: {
      seedream_list_layer_results: times(1, { success: true, data: { results: [stale] } }),
      seedream_select_layer_result: times(1, { success: true, data: stale }),
    },
  });
  assert.equal(bindings.selectedAiResult.value, stale.result_id);
  await bindings.retryCurrentFrame();
  bindings.aiResults.value = [layerResult, { ...layerResult, result_id: 'result-002' }];
  bindings.s2Params.value.processed = true;
  bindings.playerStore.frames = frames;
  await bindings.retryCurrentFrame();
  bindings.playerStore.frames = cutouts;
  bindings.playerStore.startComparison(layerResult, bindings.aiResults.value);
  await bindings.retryCurrentFrame();
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_begin_layer_batch'));
});

test('resuming an already paid retry publishes only against its original version', async () => {
  const pending = {
    batch_id: 'batch-002', base_result_id: layerResult.result_id, retry_frame: frames[1].filename,
    completed_count: 1, remaining: [], local_frames: [], unknown_frame: null, prompt: 'original',
  };
  const updated = { ...layerResult, result_id: 'result-002', batch_id: pending.batch_id };
  const { bindings, bridge } = await mountStep2({
    extraScript: {
      seedream_list_layer_results: [
        { resolve: { success: true, data: { results: [layerResult], pending_batches: [pending] } } },
        { resolve: { success: true, data: { results: [layerResult, updated] } } },
      ],
      seedream_publish_layer_batch: times(1, { success: true, data: updated }),
    },
  });
  await bindings.resumeBatch({ ...pending, base_result_id: 'result-999' });
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_publish_layer_batch'));
  await bindings.resumeBatch(pending);
  assert.equal(bindings.selectedAiResult.value, updated.result_id);
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_process_layer_frame'));
});

test('custom-key retry matches the source by filename after hiding a frame and keeps history on failure', async () => {
  const { bindings, bridge } = await mountStep2({
    props: { hiddenFrames: [frames[0].filename] },
    piniaState: { player: { frames: [cutouts[1]], currentIndex: 0 } },
    extraScript: {
      seedream_list_layer_results: times(2, { success: true, data: { results: [layerResult] } }),
      seedream_begin_layer_batch: times(1, { success: true, data: { batch_id: 'batch-002' } }),
      seedream_process_layer_frame: times(1, { success: false, error: { message: 'retry failed' } }),
    },
  });
  await bindings.retryCurrentFrame();
  const request = bridge.calls.find(call => call.method === 'seedream_begin_layer_batch').args[0];
  assert.equal(request.base_result_id, layerResult.result_id);
  assert.deepEqual(request.frame_paths, [frames[1].path]);
  const sent = bridge.calls.filter(call => call.method === 'seedream_process_layer_frame');
  assert.equal(sent.length, 1);
  assert.equal(sent[0].args[0].image_path, frames[1].path);
  assert.equal(sent[0].args[0].source, undefined);
  assert.match(bindings.aiSplitState.error, /retry failed/);
  assert.equal(bindings.selectedAiResult.value, layerResult.result_id);
  assert.ok(!bridge.calls.some(call => call.method === 'seedream_publish_layer_batch'));
});

test('platform retry quotes and submits just the current frame when credits cannot cover the batch', async () => {
  const updated = { ...layerResult, result_id: 'result-002', batch_id: 'batch-002' };
  const quote = { quote: 73, canSubmit: true, generalAvailable: 73, bonusAvailable: 0 };
  const { html, bindings, bridge } = await mountStep2({
    piniaState: {
      auth: { status: 'authenticated', token: 'jwt-token', userInfo: { userId: 'user-1' } },
      player: { frames: cutouts, currentIndex: 1 },
    },
    beforeRender(view) {
      view.selectSource('forfuner-ai');
      view.sourceFrames.value = frames;
      view.aiResults.value = [layerResult];
      view.selectedAiResult.value = layerResult.result_id;
      Object.assign(view.s2Params.value, { active_layer_result: layerResult.result_id, processed: true });
      Object.assign(view.platformSplit.state, quote, {
        models: CAPS.models, selectedModel: CAPS.models[0].model, size: '1K', loading: false,
      });
    },
    extraScript: {
      seedream_quote_layer_split: times(2, { success: true, data: quote }),
      seedream_list_layer_results: [
        { resolve: { success: true, data: { results: [layerResult] } } },
        { resolve: { success: true, data: { results: [layerResult, updated] } } },
      ],
      seedream_begin_layer_batch: times(1, { success: true, data: { batch_id: updated.batch_id } }),
      seedream_process_layer_frame: times(1, { success: true, data: {
        summary: {}, billing: { source: 'platform', settled_credits: quote.quote },
      } }),
      seedream_publish_layer_batch: times(1, { success: true, data: updated }),
      seedream_select_layer_result: times(1, { success: true, data: updated }),
    },
    debounceWait: 450,
  });
  const retry = html.match(/<button[^>]+data-test="ai-split-retry-frame"[^>]*>[\s\S]*?<\/button>/)?.[0];
  assert.match(retry, />\s*73积分\s*<\/span>/);
  const estimate = html.match(/<p[^>]+data-test="ai-split-estimate"[^>]*>[\s\S]*?<\/p>/)?.[0];
  assert.match(estimate, /\btext-center\b/);
  assert.match(estimate, /2 帧，预计消耗 146 积分/);
  assert.doesNotMatch(retry, /\sdisabled[=\s>]/);
  assert.equal(bindings.aiSplitDisabled.value, true);
  await bindings.retryCurrentFrame();
  const sent = bridge.calls.filter(call => call.method === 'seedream_process_layer_frame');
  assert.equal(sent.length, 1);
  assert.equal(sent[0].args[0].image_path, frames[1].path);
  assert.equal(sent[0].args[0].source, 'forfuner-ai');
  assert.equal(bindings.aiSplitState.total, 1);
  assert.equal(bindings.aiSplitState.settledCredits, quote.quote);
  assert.equal(bridge.calls.filter(call => call.method === 'seedream_publish_layer_batch').length, 1);
  assert.equal(bindings.selectedAiResult.value, updated.result_id);
});
