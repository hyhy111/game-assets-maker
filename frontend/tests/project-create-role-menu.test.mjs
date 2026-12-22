import assert from 'node:assert/strict';
import { after, test } from 'node:test';
import { renderSfc, closeSfcRenderer } from './vue-render-helper.mjs';

after(closeSfcRenderer);

test('editable role combobox filters existing roles and preserves free text', async () => {
  let state;
  const html = await renderSfc('views/ProjectCreate.vue', {
    piniaState: { project: { roles: [{ name: 'Knight' }, { name: 'Mage' }] } },
    configureSetup(value) { state = value; },
  });
  assert.match(html, /role="combobox"/);
  assert.match(html, /aria-label="选择已有角色"/);
  state.editRole({ target: { value: '魔法师' } });
  assert.equal(state.form.role, '魔法师');
  assert.deepEqual(state.roleOptions.value, [{ name: '魔法师', create: true }]);
  state.editRole({ target: { value: 'mage' } });
  assert.deepEqual(state.roleOptions.value, [{ name: 'Mage', create: false }]);
  state.selectRole('Mage');
  assert.equal(state.form.role, 'Mage');
  assert.equal(state.roleOptions.value.length, 2);
  state.selectRole(null);
  assert.equal(state.form.role, '');
});

test('role menu chooses the side with space and fits short windows', async () => {
  let state;
  await renderSfc('views/ProjectCreate.vue', { configureSetup(value) { state = value; } });
  const previous = globalThis.window;
  try {
    globalThis.window = { innerHeight: 540 };
    state.roleMenuContainer.value = { getBoundingClientRect: () => ({ top: 356, bottom: 398 }) };
    state.positionRoleMenu();
    assert.equal(state.menuAbove.value, true);
    assert.equal(state.menuHeight.value, 240);
    globalThis.window.innerHeight = 295;
    state.roleMenuContainer.value = { getBoundingClientRect: () => ({ top: 60, bottom: 102 }) };
    state.positionRoleMenu();
    assert.equal(state.menuAbove.value, false);
    assert.ok(state.menuHeight.value <= 193);
  } finally {
    if (previous === undefined) delete globalThis.window;
    else globalThis.window = previous;
  }
});
