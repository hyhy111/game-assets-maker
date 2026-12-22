import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { test } from 'node:test';
import ts from 'typescript';

async function loadTsModule(relativePath, replacements = []) {
  let source = await readFile(new URL(relativePath, import.meta.url), 'utf8');
  source = source.replace(/from 'vue'/, `from '${import.meta.resolve('vue')}'`);
  for (const [pattern, replacement] of replacements) {
    source = source.replace(pattern, replacement);
  }
  const code = ts.transpileModule(source, {
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext },
  }).outputText;
  return import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}#${Math.random()}`);
}

const loadPlatformSplit = () => loadTsModule('../src/composables/usePlatformLayerSplit.ts');
const loadLayerSplit = () => loadTsModule('../src/composables/useLayerSplit.ts');

const CAPS = {
  models: [
    { model: 'srv-55-a', displayName: '平台模型A', sizes: ['1K', 'auto'] },
    { model: 'srv-55-b', displayName: '平台模型B', sizes: ['2K', '1.5K'] },
  ],
  maxImages: 2,
};

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

test('capabilities-only models/sizes, debounced server quote (not 90), and copy rules', async () => {
  const mod = await loadPlatformSplit();
  const quotes = [];
  const api = mod.usePlatformLayerSplit(
    {
      fetchCapabilities: async () => ({ success: true, data: CAPS }),
      quoteSplit: async (body) => {
        quotes.push(body);
        return {
          success: true,
          data: { quote: body.size === '2K' ? 118 : 64, canSubmit: true, shortfall: 0, message: 'ok' },
        };
      },
    },
    { debounceMs: 10 },
  );

  assert.equal(api.billingNotice, '按所选模型与尺寸档报价计费，失败自动全额退还');
  assert.doesNotMatch(api.billingNotice, /差额自动退还/);

  await api.refreshCapabilities();
  assert.deepEqual(api.models.map((m) => m.model), ['srv-55-a', 'srv-55-b']);
  assert.equal(api.selectedModel, 'srv-55-a');
  assert.equal(api.size, '1K');
  assert.equal(api.canStart, false, 'debounce 完成前不能开始');
  await sleep(50);
  assert.equal(api.quote, 64, '单帧预计积分取 quote-preview 的 quote，而不是 90');
  assert.equal(api.canSubmit, true);
  assert.equal(api.canStart, true);

  // 切尺寸
  api.setSize('auto');
  assert.equal(api.size, 'auto');
  await sleep(50);
  assert.deepEqual(quotes.at(-1), { model: 'srv-55-a', size: 'auto' });
});

test('switching model converges invalid size into target model sizes[0]', async () => {
  const mod = await loadPlatformSplit();
  const quotes = [];
  const api = mod.usePlatformLayerSplit(
    {
      fetchCapabilities: async () => ({ success: true, data: CAPS }),
      quoteSplit: async (body) => {
        quotes.push(body);
        return { success: true, data: { quote: 77, canSubmit: true } };
      },
    },
    { debounceMs: 10 },
  );
  await api.refreshCapabilities();
  await sleep(30);

  // 当前 size 是 '1K'，切到只支持 ['2K','1.5K'] 的模型 B → size 必须收敛为 '2K'
  api.setModel('srv-55-b');
  assert.equal(api.selectedModel, 'srv-55-b');
  assert.equal(api.size, '2K');
  assert.deepEqual(api.sizesForCurrentModel(), ['2K', '1.5K']);
  await sleep(40);
  assert.deepEqual(quotes.at(-1), { model: 'srv-55-b', size: '2K' });

  // 手动传入不属于该模型的 size 也会被收敛，不会发出非法组合
  api.setSize('1K');
  assert.equal(api.size, '2K');
  assert.equal(mod.sizeLabelText('auto'), 'auto（自动）');
});

test('empty capabilities disables start and never falls back to custom key', async () => {
  const mod = await loadPlatformSplit();
  let quoteCalls = 0;
  const api = mod.usePlatformLayerSplit({
    fetchCapabilities: async () => ({ success: true, data: { models: [], maxImages: 2 } }),
    quoteSplit: async () => {
      quoteCalls += 1;
      return { success: true, data: { quote: 50, canSubmit: true } };
    },
  });
  await api.refreshCapabilities();
  assert.equal(api.unavailable, true);
  assert.equal(api.canStart, false);
  assert.equal(api.unavailableText, '平台拆层暂未开放');
  assert.equal(api.frameRequestExtra(), null, '空清单时不得产生平台或回退请求参数');
  await sleep(40);
  assert.equal(quoteCalls, 0);
});

test('insufficient credit quote preview (canSubmit=false) disables start and keeps server message', async () => {
  const mod = await loadPlatformSplit();
  const api = mod.usePlatformLayerSplit(
    {
      fetchCapabilities: async () => ({ success: true, data: CAPS }),
      quoteSplit: async () => ({
        success: true,
        data: { quote: 80, canSubmit: false, shortfall: 80, message: '当前模型和规格可用积分不足，还差 80 分' },
      }),
    },
    { debounceMs: 10 },
  );
  await api.refreshCapabilities();
  await sleep(40);
  assert.equal(api.canSubmit, false);
  assert.equal(api.canStart, false);
  assert.equal(api.state.message, '当前模型和规格可用积分不足，还差 80 分');
});

test('platform payload carries source/model/size and useLayerSplit sums server quote; custom-key payload unchanged', async () => {
  const mod = await loadPlatformSplit();
  const { useLayerSplit } = await loadLayerSplit();
  const base = { project_path: '/proj', batch_id: 'batch-001', image_path: '/proj/f0.png' };

  // 自定义 Key：payload 与原有完全逐字段一致（不多 source/model/size）
  const customPayload = mod.buildLayerSplitFramePayload(base, null);
  assert.deepEqual(Object.keys(customPayload).sort(), ['batch_id', 'image_path', 'project_path']);
  assert.deepEqual(customPayload, base);

  // 平台：附带 source/model/size
  const extra = { source: mod.PLATFORM_LAYER_SPLIT_SOURCE, model: 'srv-55-a', size: '1K' };
  const platformPayload = mod.buildLayerSplitFramePayload(base, extra);
  assert.deepEqual(platformPayload, {
    project_path: '/proj',
    batch_id: 'batch-001',
    image_path: '/proj/f0.png',
    source: 'forfuner-ai',
    model: 'srv-55-a',
    size: '1K',
  });

  // useLayerSplit.ts 零改动直接累加 billing.settled_credits（两帧不同报价 64 + 118 = 182，而非 2*90）
  const sent = [];
  const runner = useLayerSplit({
    splitFrame: async (req) => {
      sent.push(req);
      const prices = { '/f0.png': 64, '/f1.png': 118 };
      const price = prices[req.image_path];
      return {
        success: true,
        summary: { usage: { input_images: 1, generated_images: 2 }, layers: [] },
        billing: { source: 'platform', settled_credits: price, charged_credits: price },
      };
    },
  });
  const frames = [
    { path: '/f0.png', filename: 'f0.png' },
    { path: '/f1.png', filename: 'f1.png' },
  ];
  // 与 Step2Background.vue 的 splitFrame 接线相同的形式
  await runner.run(frames, () => '', 'p');
  assert.equal(runner.state.settledCredits, 182);
  assert.equal(sent.length, 2);
});

test('Step2Background.vue wires platform model/size/source into processLayerFrame and keeps custom-key branch intact', async () => {
  const vueSource = await readFile(new URL('../src/views/Editor/Step2Background.vue', import.meta.url), 'utf8');
  assert.match(vueSource, /usePlatformLayerSplit/);
  assert.match(vueSource, /buildLayerSplitFramePayload/);
  assert.match(vueSource, /api\.seedream\.layerSplitCapabilities\(\)/);
  assert.match(vueSource, /api\.seedream\.quoteLayerSplit\(body\)/);
  assert.match(vueSource, /data-test="ai-split-estimate"/);
  assert.doesNotMatch(vueSource, /ai-split-platform-(model|size)|ai-split-source-group|ai-split-prompt/);
  assert.doesNotMatch(vueSource, /settleNote/);

  // useLayerSplit.ts 本身零改动（不含 source/model/size 硬编码逻辑）
  const useLayerSource = await readFile(new URL('../src/composables/useLayerSplit.ts', import.meta.url), 'utf8');
  assert.doesNotMatch(useLayerSource, /forfuner-ai|quote_layer_split|layer_split_capabilities/);
});

test('automatic quoting skips unusable models and ignores stale capabilities after sign-out', async () => {
  const { usePlatformLayerSplit } = await loadPlatformSplit();
  let resolve;
  const api = usePlatformLayerSplit({
    fetchCapabilities: () => new Promise(done => { resolve = done; }),
    quoteSplit: async () => ({ quote: 30, canSubmit: true }),
  }, { debounceMs: 5 });
  const first = api.refreshCapabilities();
  api.reset();
  resolve(CAPS);
  await first;
  assert.equal(api.selectedModel, '');
  const second = api.refreshCapabilities();
  resolve({ models: [{ model: 'disabled', sizes: [] }, ...CAPS.models] });
  await second;
  assert.equal(api.selectedModel, 'srv-55-a');
  assert.equal(api.size, '1K');
  api.reset();
});
