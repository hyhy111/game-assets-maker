import assert from 'node:assert/strict';
import { after, test } from 'node:test';
import { renderSfc, closeSfcRenderer } from './vue-render-helper.mjs';
import { createScriptedPyWebViewBridge, closeFrontendHarness } from './scripted-pywebview-bridge.mjs';

after(async () => {
  await closeSfcRenderer();
  await closeFrontendHarness();
});

const projects = ['default-role', 'chosen-role'].map(role => ({
  id: `${role}/idle`, role, action: 'idle', name: 'idle',
  path: `/projects/${role}/idle`, video_path: '', frame_interval: 1,
  created_at: '2026-10-16T12:00:00', modified_at: '2026-10-16T12:00:00',
}));

async function mountLibrary(state, configure) {
  let bindings;
  const html = await renderSfc('views/ProjectManager.vue', {
    piniaState: state,
    configureSetup(value) {
      bindings = value;
      configure?.(value);
    },
  });
  return { bindings, html };
}

test('returning from the editor restores the selected library role after current project is cleared', async () => {
  createScriptedPyWebViewBridge({
    get_frames: [{ resolve: { success: true, frames: [] } }],
  });
  const { bindings } = await mountLibrary({ project: { projects, loading: false } });
  assert.equal(bindings.selectedGroup.value.role, 'default-role');
  bindings.selectRole('chosen-role');
  bindings.router.addRoute({ path: '/editor', component: { render: () => null } });
  await bindings.openProject(projects[1]);
  assert.equal(bindings.projectStore.currentProject.id, projects[1].id);
  await bindings.router.push('/');
  bindings.projectStore.setCurrentProject(null);

  const returned = await mountLibrary({ project: bindings.projectStore.$state });
  assert.equal(returned.bindings.selectedGroup.value.role, 'chosen-role');
  assert.match(returned.html, /aria-current="true"[^>]*>[\s\S]*?chosen-role/);
});

test('reloading projects keeps a valid role selection despite changed list order', async () => {
  createScriptedPyWebViewBridge({
    get_projects: [{ resolve: [{ ...projects[0], role: 'new-first-role', id: 'new-first-role/idle' }, ...projects] }],
    get_roles: [{ resolve: [] }],
  });
  const { bindings } = await mountLibrary({ project: { projects, loading: false } });
  bindings.selectRole('chosen-role');
  await bindings.projectStore.loadProjects();
  const returned = await mountLibrary({ project: bindings.projectStore.$state });
  assert.equal(returned.bindings.selectedGroup.value.role, 'chosen-role');
});

test('returning to a library whose selected role was removed falls back to an available role', async () => {
  const { bindings } = await mountLibrary({ project: { projects, loading: false } });
  bindings.selectRole('chosen-role');
  bindings.projectStore.projects = [projects[0]];
  const returned = await mountLibrary({ project: bindings.projectStore.$state });
  assert.equal(returned.bindings.selectedGroup.value.role, 'default-role');
});

const manyProjects = [
  ...projects,
  ...Array.from({ length: 18 }, (_, index) => ({
    ...projects[1],
    id: `chosen-role/test-${index}`,
    action: `test-${index}`,
    name: `test-${index}`,
  })),
];

test('returning restores search, page and both scroll positions after delayed loading and responsive sizing', async () => {
  let resolveProjects;
  const pendingProjects = new Promise(resolve => { resolveProjects = resolve; });
  const bridge = createScriptedPyWebViewBridge({
    get_projects: [{ resolve: () => pendingProjects }],
    get_roles: [{ resolve: [] }],
  });
  const scrolls = [];
  bridge.window.innerWidth = 900;
  bridge.window.scrollY = 730;
  bridge.window.scrollTo = options => scrolls.push(options);

  const { bindings } = await mountLibrary({ project: { projects: manyProjects, loading: false } });
  bindings.selectRole('chosen-role');
  bindings.searchQuery.value = 'chosen-role';
  bindings.animationPage.value = 2;
  bindings.roleNav.value = { scrollTop: 223 };
  bindings.rememberLibraryView();

  const returned = await mountLibrary({ project: bindings.projectStore.$state });
  returned.bindings.roleNav.value = { scrollTop: 0 };
  const initializing = returned.bindings.initializeLibrary();
  await new Promise(setImmediate);
  assert.equal(returned.bindings.projectStore.loading, true);
  assert.deepEqual(scrolls, []);

  resolveProjects(manyProjects);
  await initializing;
  assert.equal(returned.bindings.selectedGroup.value.role, 'chosen-role');
  assert.equal(returned.bindings.searchQuery.value, 'chosen-role');
  assert.equal(returned.bindings.cardsPerPage.value, 8);
  assert.equal(returned.bindings.animationPage.value, 2);
  assert.equal(returned.bindings.paginatedProjects.value[0].id, 'chosen-role/test-7');
  assert.equal(returned.bindings.roleNav.value.scrollTop, 223);
  assert.deepEqual(scrolls, [{ top: 730, behavior: 'auto' }]);
});

test('returning clamps a saved page when animations have been removed', async () => {
  const bridge = createScriptedPyWebViewBridge({
    get_projects: [{ resolve: projects }],
    get_roles: [{ resolve: [] }],
  });
  bridge.window.innerWidth = 1400;
  bridge.window.scrollTo = () => {};
  const { bindings } = await mountLibrary({
    project: {
      projects: manyProjects, loading: false, activeLibraryRole: 'chosen-role',
      libraryViewState: { searchQuery: '', animationPage: 2, scrollY: 730, roleScrollTop: 223 },
    },
  });
  await bindings.initializeLibrary();
  assert.equal(bindings.animationPage.value, 1);
  assert.equal(bindings.paginatedProjects.value[0].id, 'chosen-role/idle');
});

test('leaving during a slow reload prevents the old page from restoring scroll later', async () => {
  let resolveProjects;
  const pendingProjects = new Promise(resolve => { resolveProjects = resolve; });
  const bridge = createScriptedPyWebViewBridge({
    get_projects: [{ resolve: () => pendingProjects }],
    get_roles: [{ resolve: [] }],
  });
  const scrolls = [];
  bridge.window.innerWidth = 1400;
  bridge.window.scrollY = 42;
  bridge.window.scrollTo = options => scrolls.push(options);
  const { bindings } = await mountLibrary({ project: { projects, loading: false } });
  const initializing = bindings.initializeLibrary();
  bindings.roleNav.value = { scrollTop: 17 };
  bindings.rememberLibraryView();
  resolveProjects(projects);
  await initializing;
  assert.deepEqual(scrolls, []);
  assert.equal(bindings.projectStore.libraryViewState.scrollY, 42);
  assert.equal(bindings.projectStore.libraryViewState.roleScrollTop, 17);
});

test('failed library read hides empty actions, preserves the last snapshot and supports reload', async () => {
  createScriptedPyWebViewBridge({
    get_projects: [{ reject: Error('offline') }, { resolve: [projects[0]] }],
    storage_get_settings: [{ resolve: { success: true, settings: { projects_root: '/external/library' } } }],
    get_roles: [{ reject: Error('role scan failed') }],
  });
  const { bindings } = await mountLibrary({ project: { projects, loading: false } });
  await bindings.loadProjects();
  const store = bindings.projectStore;
  assert.equal(store.libraryFailed, true);
  assert.deepEqual(store.projects, projects);
  const { html } = await mountLibrary({ project: { ...store.$state, projects: [] } });
  assert.match(html, /无法读取动画库/);
  assert.match(html, /external\/library/);
  assert.doesNotMatch(html, /还没有角色动画|import-local-video-empty/);
  await bindings.loadProjects();
  assert.equal(store.libraryFailed, false);
  assert.deepEqual(store.projects, [projects[0]]);
  assert.deepEqual(store.roles, [{ name: projects[0].role, projectCount: 1 }]);
});

test('migration identifies unreadable legacy metadata without claiming a destination exists', async () => {
  const legacy = { ...projects[0], id: 'Walk', legacy: true };
  createScriptedPyWebViewBridge({
    migrate_legacy_projects: [{ resolve: {
      success: false, migrated: [], conflicts: [{ projectId: 'Walk', reason: 'INVALID_PROJECT_METADATA' }],
    } }],
    get_projects: [{ resolve: [legacy] }],
  });
  const { bindings } = await mountLibrary({ project: { projects: [legacy], roles: [], loading: false } });
  bindings.migrationDrafts.value.Walk.targetRole = 'Hero';
  await bindings.migrateLegacy();
  assert.match(bindings.migrationMessage.value, /迁移失败.*Walk\/cache\/global_params\.json/);
  assert.equal(bindings.migrating.value, false);
});

test('trash failures and thrown errors keep the dialog target and allow an explicit retry', async () => {
  const bridge = createScriptedPyWebViewBridge({
    trash_library_item: [{ resolve: { success: false, code: 'failed', deletedCount: 0 } }, { reject: Error('locked') }, { resolve: { success: true } }],
    get_projects: [{ resolve: projects }, { resolve: projects }],
    get_roles: [{ resolve: [] }, { resolve: [] }],
  });
  const { bindings } = await mountLibrary({ project: { projects, loading: false } });
  bindings.confirmDelete('project', projects[0].id, projects[0].name);
  for (let attempt = 0; attempt < 2; attempt++) {
    await bindings.deleteItem();
    assert.equal(bindings.deleteTarget.value.id, projects[0].id);
    assert.equal(bindings.deleteFailure.value.code, 'failed');
    assert.equal(bindings.canDelete.value, true);
  }
  await bindings.deleteItem();
  assert.equal(bindings.deleteTarget.value, null);
  assert.deepEqual(bindings.projectStore.projects, [projects[1]]);
  assert.equal(bridge.calls.filter(call => call.method === 'trash_library_item').length, 3);
});

test('partial role delete refreshes the count without closing or allowing duplicate submission', async () => {
  const remaining = projects[0];
  const bridge = createScriptedPyWebViewBridge({
    get_projects: [{ resolve: [remaining] }],
    get_roles: [{ resolve: [] }],
  });
  let attempts = 0;
  const { bindings } = await mountLibrary({ project: {
    projects: [remaining, { ...remaining, id: 'other' }], loading: false,
  } });
  bridge.window.pywebview.api = {
    get_app_version: bridge.api.get_app_version,
    get_projects: bridge.api.get_projects,
    get_roles: bridge.api.get_roles,
    trash_library_item: async () => {
      attempts++;
      return { success: false, code: 'permission', deletedCount: 1 };
    },
  };
  bindings.confirmDelete('role', remaining.role, remaining.role);
  const pending = bindings.deleteItem();
  bindings.closeDelete();
  await bindings.deleteItem();
  await pending;
  assert.equal(attempts, 1);
  assert.equal(bindings.deleteFailure.value.deletedCount, 1);
  assert.equal(bindings.roleProjectCount(remaining.role), 1);
  assert.equal(bindings.canDelete.value, true);
});


test('a bridge without system trash support never receives a permanent delete call', async () => {
  const bridge = createScriptedPyWebViewBridge({ get_projects: [{ resolve: projects }], get_roles: [{ resolve: [] }] });
  bridge.window.pywebview.api = {
    get_app_version: bridge.api.get_app_version,
    get_projects: bridge.api.get_projects,
    get_roles: bridge.api.get_roles,
    delete_project: bridge.api.delete_project,
    delete_role: bridge.api.delete_role,
  };
  const { bindings } = await mountLibrary({ project: { projects, loading: false } });
  bindings.confirmDelete('project', projects[0].id, projects[0].name);
  await bindings.deleteItem();
  assert.equal(bindings.deleteFailure.value.code, 'unsupported');
  assert.equal(bindings.canDelete.value, false);
  assert.ok(bridge.calls.every(call => !call.method.startsWith('delete_')));
});
