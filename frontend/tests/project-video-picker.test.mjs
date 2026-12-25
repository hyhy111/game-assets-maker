import assert from 'node:assert/strict';
import { after, test } from 'node:test';
import { closeFrontendHarness, createScriptedPyWebViewBridge } from './scripted-pywebview-bridge.mjs';
import { closeSfcRenderer, renderSfc } from './vue-render-helper.mjs';

after(async () => {
  await closeSfcRenderer();
  await closeFrontendHarness();
});

const videos = Array.from({ length: 41 }, (_, i) => ({
  key: 'media:' + i, source: i % 2 ? 'generated' : 'imported', date: '2026-01-01T00:00:00Z',
  url: '/clip/' + i, poster: '/poster/' + i, duration: i % 2 ? -1 : 5,
}));

async function picker(count, selected = videos[0], page = 1) {
  let state;
  const html = await renderSfc('components/project-manager/ProjectVideoPicker.vue', {
    props: { videos: videos.slice(0, count), selected, localPath: '', disabled: false, loading: false, failed: false },
    configureSetup(value) {
      state = value;
      state.page.value = page;
    },
  });
  return { state, html };
}

test('six clips per page, bounded navigation, and no guessed durations for smart length', async () => {
  const { html } = await picker(6, videos[1]);
  assert.doesNotMatch(html, /视频分页|0:-1/);
  assert.equal(html.match(/0:05/g)?.length, 3);
  const first = await picker(41);
  assert.match(first.html, /视频分页/);
  assert.match(first.html, /disabled aria-label="上一页"/);
  assert.equal(first.state.pageVideos.value.length, 6);
  assert.deepEqual(first.state.pageNumbers.value, [1, 2, 3, 4, 5]);
  const last = await picker(41, videos[0], 7);
  assert.equal(last.state.pageVideos.value.length, 5);
  assert.deepEqual(last.state.pageNumbers.value, [3, 4, 5, 6, 7]);
  assert.match(last.html, /disabled aria-label="下一页"/);
  assert.match(last.html, /定位已选/);
});

test('source filters reset pagination and locate the same clip within or outside the filter', async () => {
  const { state } = await picker(41, videos[26], 4);
  state.setFilter('imported');
  assert.equal(state.page.value, 1);
  state.locateSelection();
  assert.equal(state.filter.value, 'imported');
  assert.equal(state.page.value, 3);
  assert.equal(state.selectionVisible.value, true);
  state.setFilter('generated');
  assert.equal(state.selectionVisible.value, false);
  state.locateSelection();
  assert.equal(state.filter.value, 'all');
  assert.equal(state.page.value, 5);
  assert.equal(state.selectionVisible.value, true);
});

const local = {
  kind: 'video', id: 'a', name: 'hidden-file-name.mov', url: '/clip/a', thumbnail_url: '/poster/a',
  imported_at: '2026-01-01T00:00:00Z', duration: 3,
};
const generated = {
  remote_status: 'succeeded', download_status: 'downloaded', cache_status: 'complete',
  local_id: 't', output_urls: { video: '/clip/t', thumbnail: '/poster/t' }, input_urls: {},
  remote: {}, request: { duration: 5 }, created_at: '2026-01-02T00:00:00Z',
};

async function createForm(script, route = '/') {
  const { calls } = createScriptedPyWebViewBridge(script);
  let state;
  const html = await renderSfc('views/ProjectCreate.vue', {
    route,
    piniaState: { project: { roles: [{ name: 'Mira' }], projects: [{ role: 'Mira', action: 'Idle' }] } },
    configureSetup(value) {
      state = value;
      state.media.value = [local];
    },
  });
  assert.doesNotMatch(html, /留空|hidden-file-name/);
  assert.match(html, /输入或选择角色名称/);
  assert.match(html, />\s*Attack\s*<\/button>/);
  return { calls, state };
}

test('creation requires an explicit role and preserves manual names when changing clips', async () => {
  const { state, calls } = await createForm({
    source_media_create_project: [{ resolve: { id: 'Mira/Run' } }],
  });
  assert.deepEqual(state.roleOptions.value, [{ name: 'Mira', create: false }]);
  state.selectFromLibrary('media:a');
  assert.equal(state.form.action, '');
  state.form.action = ' Run ';
  state.form.role = '   ';
  await state.createProject();
  assert.equal(state.canCreate.value, false);
  assert.equal(calls.some(c => c.method === 'source_media_create_project'), false);
  state.selectRole('Mira');
  state.form.action = 'idle';
  assert.equal(state.duplicateAction.value, true);
  assert.equal(state.canCreate.value, false);
  state.form.action = ' Run ';
  state.selectFromLibrary('media:a');
  assert.equal(state.canCreate.value, true);
  await state.createProject();
  assert.deepEqual(calls.find(c => c.method === 'source_media_create_project').args, ['a', 'Mira', 'Run']);
  assert.equal(state.projectStore.currentProject.id, 'Mira/Run');
  assert.equal(state.router.currentRoute.value.path, '/editor');
});

test('generated task handoff loads the linked project when adding to an existing role', async () => {
  const { state, calls } = await createForm({
    seedance_list_tasks: [{ resolve: { success: true, tasks: [generated] } }],
    source_media_list: [{ resolve: [local] }],
    seedance_handoff: [{ resolve: { success: true, project_id: 'Mira/Jump', task: generated } }],
    get_project: [{ resolve: { id: 'Mira/Jump' } }],
  }, '/?role=Mira');
  await state.loadVideos();
  state.form.action = 'Jump';
  state.selectFromLibrary('media:a');
  state.selectFromLibrary('task:t');
  await state.createProject();
  assert.deepEqual(calls.find(c => c.method === 'seedance_handoff').args, ['t', 'Mira', 'Jump']);
  assert.equal(state.projectStore.currentProject.id, 'Mira/Jump');
  assert.equal(state.router.currentRoute.value.path, '/editor');
});

test('local file selection remains available when history fails, validates files and opts into required names', async () => {
  const path = 'D:/素材 目录/动画.mov';
  const { state, calls } = await createForm({
    source_media_list: [{ resolve: [local] }],
    seedance_list_tasks: [{ reject: new Error('offline') }],
    select_video_file: [{ resolve: null }, { resolve: 'bad' }, { resolve: path }],
    validate_video: [{ resolve: { success: false, errors: ['bad file'] } }, { resolve: { success: true, info: { success: true } } }],
    create_project: [{ resolve: { id: 'fox/Walk' } }],
  });
  await state.loadVideos();
  assert.equal(state.videosFailed.value, true);
  state.selectFromLibrary('media:a');
  state.form.action = 'Walk';
  await state.selectVideo();
  assert.equal(state.selectedVideo.value.id, 'a');
  await state.selectVideo();
  assert.equal(state.selectedVideo.value, undefined);
  assert.deepEqual(state.validation.value.errors, ['bad file']);
  state.form.role = 'fox';
  assert.equal(state.canCreate.value, false);
  await state.selectVideo();
  state.selectRole(null);
  assert.equal(state.canCreate.value, false);
  state.selectRole('fox');
  await state.createProject();
  assert.deepEqual(calls.find(c => c.method === 'create_project').args, ['fox', 'Walk', path, 1, true]);
  assert.equal(state.router.currentRoute.value.path, '/editor');
});
