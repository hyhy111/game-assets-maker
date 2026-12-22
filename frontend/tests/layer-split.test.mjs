import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { test } from 'node:test';
import ts from 'typescript';

async function loadModule() {
  let source = await readFile(new URL('../src/composables/useLayerSplit.ts', import.meta.url), 'utf8');
  source = source
    .replace(/from 'vue'/, `from '${import.meta.resolve('vue')}'`)
    .replace(/import type \{ LayerSplitRequest, LayerSplitResult \} from '@\/types';/, '');
  const code = ts.transpileModule(source, {
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext },
  }).outputText;
  return import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}#${Math.random()}`);
}

const frames = (count) =>
  Array.from({ length: count }, (_, index) => ({ path: `/p/frame_${index}.png`, filename: `frame_${index}.png` }));

const okResult = (credits = 60) => ({
  success: true,
  summary: { usage: { input_images: 1, generated_images: 2 }, layers: [] },
  billing: { source: 'api-key', settled_credits: credits, charged_credits: 0 },
});

test('precharge is 60 credits per frame under the 1080p cap', async () => {
  const { LAYER_SPLIT_PRECHARGE_CREDITS } = await loadModule();
  assert.equal(LAYER_SPLIT_PRECHARGE_CREDITS, 60);
});

test('runs all frames in order and accumulates settled credits', async () => {
  const { useLayerSplit } = await loadModule();
  const calls = [];
  const { state, run } = useLayerSplit({
    splitFrame: async (request) => {
      calls.push(request);
      return okResult(50);
    },
  });
  await run(frames(3), (frame) => `/out/${frame.filename}`, 'prompt');
  assert.equal(state.completed, true);
  assert.equal(state.current, 3);
  assert.equal(state.settledCredits, 150);
  assert.deepEqual(
    calls.map((call) => call.image_path),
    ['/p/frame_0.png', '/p/frame_1.png', '/p/frame_2.png'],
  );
  assert.equal(calls[0].out_dir, '/out/frame_0.png');
});

test('stops on the first failure and reports the frame name', async () => {
  const { useLayerSplit } = await loadModule();
  const { state, run } = useLayerSplit({
    splitFrame: async (request) =>
      request.filename === undefined && request.image_path.endsWith('_1.png')
        ? { success: false, error: { code: 'SUBMISSION_UNKNOWN', message: 'unknown' } }
        : okResult(),
  });
  await run(frames(3), () => '/out', 'prompt');
  assert.equal(state.completed, false);
  assert.equal(state.current, 1);
  assert.match(state.error, /frame_1\.png/);
});

test('cancel stops after the in-flight frame', async () => {
  const { useLayerSplit } = await loadModule();
  let resolveSecond;
  const { state, run, cancel } = useLayerSplit({
    splitFrame: async (request) => {
      if (request.image_path.endsWith('_1.png')) await new Promise((resolve) => (resolveSecond = resolve));
      return okResult();
    },
  });
  const pending = run(frames(4), () => '/out', 'prompt');
  await new Promise((resolve) => setImmediate(resolve));
  cancel();
  assert.equal(state.stopping, true);
  resolveSecond();
  await pending;
  assert.equal(state.completed, false);
  assert.equal(state.cancelled, true);
  assert.equal(state.stopping, false);
  assert.equal(state.current, 2);
});

test('thrown errors are captured with the frame name', async () => {
  const { useLayerSplit } = await loadModule();
  const { state, run } = useLayerSplit({
    splitFrame: async () => {
      throw new Error('network down');
    },
  });
  await run(frames(1), () => '/out', 'prompt');
  assert.match(state.error, /frame_0\.png: network down/);
  assert.equal(state.completed, false);
});
