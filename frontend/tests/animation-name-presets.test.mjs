import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { after, test } from 'node:test';
import { closeSfcRenderer, renderSfc } from './vue-render-helper.mjs';

after(closeSfcRenderer);

const presets = 'components/common/AnimationNamePresets.vue';
const handoff = 'components/seedance/SeedanceHandoffPanel.vue';

test('animation name shortcuts only highlight the matching editable value and never submit', async () => {
  const html = await renderSfc(presets, { props: { modelValue: 'Walk' } });
  assert.match(html, /role="group" aria-label="动画名称"/);
  const buttons = [...html.matchAll(/<button([^>]*)>([^<]+)<\/button>/g)];
  assert.deepEqual(buttons.map(([, , name]) => name.trim()), ['Idle', 'Walk', 'Run', 'Jump', 'Attack']);
  for (const [, attrs, name] of buttons) {
    assert.match(attrs, /type="button"/);
    assert.doesNotMatch(attrs, /\sdisabled(?:\s|$)/);
    assert.equal(attrs.includes('aria-pressed="true"'), name.trim() === 'Walk');
  }
  const source = await readFile(new URL('../src/' + presets, import.meta.url), 'utf8');
  assert.match(source, /@click="emit\('update:modelValue', name\)"/);
});

function renderHandoff(name, props = {}) {
  return renderSfc(handoff, {
    props: { disabled: false, roles: [{ name: 'Mira', projectCount: 2 }], ...props },
    configureSetup({ action }) { action.value = name; },
  });
}

test('handoff reflects the editable input and does not overwrite custom names', async () => {
  const matching = await renderHandoff('Run');
  assert.match(matching, /<button[^>]*aria-pressed="true"[^>]*>\s*Run\s*<\/button>/);
  const custom = await renderHandoff('Run-fast');
  assert.match(custom, /<input[^>]*value="Run-fast"/);
  assert.match(custom, /<button[^>]*aria-pressed="false"[^>]*>\s*Run\s*<\/button>/);
});

test('handoff disables all name shortcuts when unavailable or creating', async () => {
  for (const props of [{ disabled: true }, { creating: true }]) {
    const html = await renderHandoff('Run', props);
    const group = html.match(/<div role="group" aria-label="动画名称"[^>]*>(.*?)<\/div>/s)?.[1];
    assert.ok(group);
    assert.equal(group.match(/\sdisabled(?=[ >])/g)?.length, 5);
  }
});
