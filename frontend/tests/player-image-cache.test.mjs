import assert from 'node:assert/strict';
import { after, test } from 'node:test';
import { createPinia, setActivePinia } from 'pinia';
import { closeFrontendHarness, createScriptedPyWebViewBridge, loadFrontendModule } from './scripted-pywebview-bridge.mjs';

after(closeFrontendHarness);

test('frame reload ignores late image loads from before a manual edit', async () => {
  createScriptedPyWebViewBridge({});
  const { usePlayerStore } = await loadFrontendModule('/src/stores/player.ts');
  setActivePinia(createPinia());
  const store = usePlayerStore();
  const previous = globalThis.Image;
  const pending = [];
  globalThis.Image = class {
    set src(value) { this.url = value; pending.push(this); }
  };
  try {
    store.loadFrames(['frame.png', 'next.png', 'third.png', 'last.png'].map(path => ({path, url: `before-${path}`})));
    store.loadFrames([{ path: 'frame.png', url: 'edited' }]);
    assert.equal(pending.length, 4);
    pending[3].onload();
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(store.imageElementCache.get('frame.png').url, 'edited');
    pending.slice(0, 3).forEach(image => image.onload());
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(store.imageElementCache.get('frame.png').url, 'edited');
    assert.equal(store.loadingPaths.size, 0);
    assert.equal(pending.length, 4, 'the old preload queue must not start more frames');
    assert.deepEqual([...store.imageElementCache.keys()], ['frame.png']);
  } finally {
    globalThis.Image = previous;
  }
});

test('leaving comparison restores the original frame and view, including during pending playback', async () => {
  createScriptedPyWebViewBridge({ get_frame_url: [{ resolve: 'data:slow' }] });
  const { usePlayerStore } = await loadFrontendModule('/src/stores/player.ts');
  setActivePinia(createPinia());
  const store = usePlayerStore();
  const previous = globalThis.Image;
  let finish;
  globalThis.Image = class {
    set src(value) { this.url = value; this.onload?.(); }
    decode() { return new Promise(resolve => { finish = resolve; }); }
  };
  try {
    store.loadFrames(['a', 'b'].map(path => ({ filename: path, path, url: 'data:' + path })));
    store.setPlaybackRange(0, 1);
    store.goToFrame(1);
    store.setZoom(1.25);
    store.setPan(15, -25);
    const local = { result_id: 'local' };
    const versions = [local, { result_id: 'ai' }];
    store.startComparison(local, versions);
    store.setComparisonFrames([{ filename: 'b', path: 'left', comparisonPaths: ['left', ''] }], 0);
    store.setZoom(0.5);
    store.setPan(0, 0);
    store.setCanvasBgColor('green');
    const play = store.play();
    await new Promise(resolve => setImmediate(resolve));
    const pair = store.loadComparisonPair(store.currentFrame);
    store.closeComparison();
    finish();
    const [left, right] = await pair;
    await play;
    assert.equal(left.url, 'data:slow');
    assert.equal(right, null);
    assert.equal(store.isPlaying, false);
    assert.equal(store.comparison, null);
    assert.equal(store.currentFrame.path, 'b');
    assert.deepEqual([store.currentIndex, store.endFrame], [1, 1]);
    assert.deepEqual([store.zoom, store.panX, store.panY], [1.25, 15, -25]);
    assert.equal(store.canvasBgColor, 'green');

    store.startComparison(local, versions);
    store.setComparisonFrames([], 0);
    store.loadFrames([{ filename: 'new', path: 'new', url: 'data:new' }]);
    store.closeComparison();
    assert.equal(store.currentFrame.path, 'new');
  } finally {
    globalThis.Image = previous;
  }
});
