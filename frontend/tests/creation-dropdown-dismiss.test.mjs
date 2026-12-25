import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { after, test } from 'node:test';
import { shouldDismissOnOutsidePointerDown } from '../src/composables/useOutsideDismiss.ts';
import { computeSmoothBoxWidth } from '../src/composables/useSmoothWidth.ts';
import { closeSfcRenderer, renderSfc } from './vue-render-helper.mjs';

after(closeSfcRenderer);

test('shouldDismissOnOutsidePointerDown closes only when open and pointer targets outside the container', () => {
  const insideNode = /** @type {Node} */ ({});
  const outsideNode = /** @type {Node} */ ({});
  const container = {
    contains: (target) => target === insideNode,
  };

  assert.equal(shouldDismissOnOutsidePointerDown(false, container, outsideNode), false);
  assert.equal(shouldDismissOnOutsidePointerDown(true, container, insideNode), false);
  assert.equal(shouldDismissOnOutsidePointerDown(true, container, outsideNode), true);
  assert.equal(shouldDismissOnOutsidePointerDown(true, null, outsideNode), true);
});

test('Seedream and Seedance composers wire mutual exclusion and outside-click dismissal for model and parameter dropdowns', async () => {
  const [modelSelect, imageCreate, videoCreate, outsideDismiss] = await Promise.all([
    readFile(new URL('../src/components/ai-creation/CreationModelSelect.vue', import.meta.url), 'utf8'),
    readFile(new URL('../src/views/SeedreamCreate.vue', import.meta.url), 'utf8'),
    readFile(new URL('../src/views/SeedanceCreate.vue', import.meta.url), 'utf8'),
    readFile(new URL('../src/composables/useOutsideDismiss.ts', import.meta.url), 'utf8'),
  ]);

  assert.match(modelSelect, /open:\s*\[\]/);
  assert.match(modelSelect, /@pointerdown="notifyOpening\(open\)"/);
  assert.match(modelSelect, /@keydown="onButtonKeydown\(\$event, open\)"/);

  assert.match(outsideDismiss, /document\.addEventListener\('pointerdown', handlePointerDown, \{ capture: true \}\)/);
  assert.match(outsideDismiss, /document\.removeEventListener\('pointerdown', handlePointerDown, \{ capture: true \}\)/);
  assert.match(outsideDismiss, /onDeactivated/);

  for (const source of [imageCreate, videoCreate]) {
    assert.match(source, /useOutsideDismiss\(parameterPanelContainer, parametersOpen\)/);
    assert.match(source, /ref="parameterPanelContainer"/);
    assert.match(source, /@open="parametersOpen = false"/);
  }
});

test('Seedream and Seedance composers still render model selectors and collapsed parameter panels', async () => {
  const imageHtml = await renderSfc('views/SeedreamCreate.vue', { route: '/image-generation/create' });
  const videoHtml = await renderSfc('views/SeedanceCreate.vue', { route: '/video-generation/create' });

  assert.match(imageHtml, /data-test="seedream-model"/);
  assert.match(imageHtml, /data-test="seedream-parameter-panel"[^>]*style="display:none;"/);
  assert.match(videoHtml, /data-test="seedance-model"/);
  assert.match(videoHtml, /data-test="seedance-parameter-panel"[^>]*style="display:none;"/);
});

test('computeSmoothBoxWidth measures content width plus horizontal chrome and ignores non-positive widths', () => {
  const styles = {
    paddingLeft: '12px',
    paddingRight: '12px',
    borderLeftWidth: '1px',
    borderRightWidth: '1px',
  };
  assert.equal(computeSmoothBoxWidth(0, styles), null);
  assert.equal(computeSmoothBoxWidth(-5, styles), null);
  assert.equal(computeSmoothBoxWidth(114.2, styles), 141);
});

test('model and parameter triggers wire smooth width transitions and Seedream 5.5 transparent badge', async () => {
  const [modelSelect, imageCreate, videoCreate, zhLocale] = await Promise.all([
    readFile(new URL('../src/components/ai-creation/CreationModelSelect.vue', import.meta.url), 'utf8'),
    readFile(new URL('../src/views/SeedreamCreate.vue', import.meta.url), 'utf8'),
    readFile(new URL('../src/views/SeedanceCreate.vue', import.meta.url), 'utf8'),
    readFile(new URL('../src/locales/zh-CN.ts', import.meta.url), 'utf8'),
  ]);

  assert.match(modelSelect, /useSmoothWidth\(buttonRef, contentRef\)/);
  assert.match(modelSelect, /data-test="model-option-badge"/);
  assert.match(imageCreate, /useSmoothWidth\(parameterSummaryButton, parameterSummaryContent\)/);
  assert.match(videoCreate, /useSmoothWidth\(parameterSummaryButton, parameterSummaryContent\)/);
  assert.match(imageCreate, /seedream\.create\.transparentBadge/);
  assert.match(zhLocale, /transparentBadge:\s*'支持透明背景'/);
});
