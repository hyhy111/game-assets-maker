import assert from 'node:assert/strict';
import { after, test } from 'node:test';
import { readFile } from 'node:fs/promises';
import { createRenderer, h, nextTick, shallowRef, ssrContextKey } from 'vue';
import { createI18n } from 'vue-i18n';
import { closeFrontendHarness, loadFrontendModule } from './scripted-pywebview-bridge.mjs';
import { closeSfcRenderer, renderSfc } from './vue-render-helper.mjs';

after(closeFrontendHarness);
after(closeSfcRenderer);

const status = (phase, overrides = {}) => ({
  model: 'u2net',
  phase,
  downloaded_bytes: null,
  total_bytes: null,
  error: null,
  ...overrides,
});

test('shared model card renders download, failure recovery, and ready states', async () => {
  const needed = await renderSfc('components/editor/ModelStatusCard.vue', {
    props: { status: status('needs_download') },
  });
  assert.match(needed, /U²-Net 模型需要首次下载/);
  assert.match(needed, /安装包不含模型。请选择来源下载约 176 MB 的模型文件，完成后保存在本机，无需重复下载。/);
  assert.match(needed, /<button[^>]*aria-haspopup="listbox"/);
  assert.doesNotMatch(needed, /<select/);
  const source = await readFile(new URL('../src/components/editor/ModelStatusCard.vue', import.meta.url), 'utf8');
  assert.doesNotMatch(source, /\bDownload\b/);

  const failed = await renderSfc('components/editor/ModelStatusCard.vue', {
    props: {
      status: status('failed', {
        error: { code: 'MODEL_DOWNLOAD_FAILED', message: 'Model download failed' },
      }),
    },
  });
  assert.match(failed, /模型下载失败，请检查网络连接后重试/);
  assert.match(failed, /重试模型准备/);

  const ready = await renderSfc('components/editor/ModelStatusCard.vue', {
    props: { status: status('ready') },
  });
  assert.match(ready, /U²-Net 模型已就绪/);
});

test('only step 2 owns the model card and model preparation', async () => {
  const source = async (name) => readFile(new URL(`../src/${name}`, import.meta.url), 'utf8');
  const [step1, step2] = await Promise.all([
    source('views/Editor/Step1Extract.vue'),
    source('views/Editor/Step2Background.vue'),
  ]);
  assert.doesNotMatch(step1, /ModelStatusCard/);
  assert.doesNotMatch(step1, /preloadModel/);
  assert.match(step2, /<ModelStatusCard/);
  assert.match(step2, /shouldShowModelStatus/);
  assert.ok(
    step2.indexOf('<ModelStatusCard') < step2.indexOf('Canvas Background Color Selector'),
    'the model card is shown above the preview background color control',
  );
  assert.match(step2, /canStartStep2\(step1Completed\.value, modelStatus\.value, selectedModel\.value\)/);
  assert.match(step2, /watch\(selectedModel/);
  assert.match(step2, /modelStatus\.step2Blocked/);
});

test('model card keeps the selected source for download and retry', async () => {
  const selected = [];
  let bindings;
  await renderSfc('components/editor/ModelStatusCard.vue', {
    props: { status: status('needs_download'), onRetry: source => selected.push(source) },
    configureSetup(value) { bindings = value; },
  });
  bindings.source.value = 'github';
  bindings.requestDownload();
  assert.deepEqual(selected, ['github']);
});


test('BiRefNet retries the chosen mirror after download status updates', async t => {
  const { default: component } = await loadFrontendModule('/src/components/editor/ModelStatusCard.vue');
  const card = { ...component, render: () => null };
  const model = 'birefnet-comfy';
  const modelStatus = shallowRef(status('needs_download', { model }));
  const selected = [];
  const renderer = createRenderer({
    createComment: () => ({}),
    insert() {},
    remove() {},
    parentNode: () => null,
    nextSibling: () => null,
  });
  const app = renderer.createApp({
    render: () => h(card, { status: modelStatus.value, onRetry: source => selected.push(source) }),
  });
  app.use(createI18n({ legacy: false }));
  app.provide(ssrContextKey, { modules: new Set() });
  app.mount({});
  t.after(() => app.unmount());
  const bindings = app._instance.subTree.component.setupState;

  bindings.source = 'huggingface';
  bindings.requestDownload();
  modelStatus.value = status('downloading', { model, downloaded_bytes: 50, total_bytes: 100 });
  await nextTick();
  modelStatus.value = status('failed', { model, error: { code: 'MODEL_DOWNLOAD_FAILED' } });
  await nextTick();
  bindings.requestDownload();
  assert.deepEqual(selected, ['huggingface', 'huggingface']);

  bindings.source = 'modelscope';
  bindings.requestDownload();
  assert.deepEqual(selected, ['huggingface', 'huggingface', 'modelscope']);
});

test('model card offers cancellation while downloading', async () => {
  const downloading = await renderSfc('components/editor/ModelStatusCard.vue', {
    props: { status: status('downloading', { downloaded_bytes: 50, total_bytes: 100 }) },
  });
  assert.match(downloading, /取消下载/);

  const step2 = await readFile(new URL('../src/views/Editor/Step2Background.vue', import.meta.url), 'utf8');
  assert.match(step2, /@cancel="processStore\.cancelModelDownload\(\)"/);
});

test('BiRefNet offers ModelScope and Hugging Face for the same checkpoint', async () => {
  const needed = await renderSfc('components/editor/ModelStatusCard.vue', {
    props: { status: status('needs_download', { model: 'birefnet-comfy' }) },
    configureSetup({ source, sourceOptions }) {
      assert.deepEqual(sourceOptions.value.map(option => option.value), ['modelscope', 'huggingface']);
      assert.equal(source.value, 'modelscope');
      source.value = 'huggingface';
    },
  });
  assert.match(needed, /BiRefNet 模型需要首次下载/);
  assert.match(needed, /请选择来源下载约 424 MB/);
  assert.match(needed, /下载模型/);
  assert.match(needed, /aria-haspopup="listbox"/);
  assert.match(needed, /Hugging Face/);
});
