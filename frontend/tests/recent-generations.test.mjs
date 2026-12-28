import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { after, test } from 'node:test';
import { createPinia, setActivePinia } from 'pinia';
import { closeFrontendHarness, createScriptedPyWebViewBridge, loadFrontendModule } from './scripted-pywebview-bridge.mjs';
import { closeSfcRenderer, renderSfc } from './vue-render-helper.mjs';

after(async () => {
  await closeSfcRenderer();
  await closeFrontendHarness();
});

const source = (path) => readFile(new URL(`../src/${path}`, import.meta.url), 'utf8');

const attempt = (index, status = 'succeeded') => ({
  local_id: `attempt-${index}`,
  index,
  status,
  request: {},
  response: {},
  usage: {},
  total_tokens: null,
  image_url: status === 'succeeded' ? `/seedream-media/batch/image/${index}` : '',
  image_width: 1024,
  image_height: 576,
  local_path: status === 'succeeded' ? `images/${index}.jpg` : null,
  absolute_path: status === 'succeeded' ? `/cache/batch/images/${index}.jpg` : null,
  url_expired: false,
  created_at: '2026-08-13T10:00:00Z',
  updated_at: '2026-08-13T10:00:42Z',
  finished_at: status === 'generating' ? null : '2026-08-13T10:00:42Z',
  elapsed_seconds: 42,
  error: null,
});

const batch = (index, overrides = {}) => ({
  local_id: `batch-${index}`,
  request: { prompt: 'hero', model: 'pro', resolution: '1K', ratio: '16:9', count: 2 },
  status: 'completed',
  sequence: '',
  attempts: [attempt(0), attempt(1)],
  created_at: `2026-08-13T${String(index).padStart(2, '0')}:00:00Z`,
  updated_at: `2026-08-13T${String(index).padStart(2, '0')}:00:42Z`,
  ...overrides,
});

const task = (index, overrides = {}) => ({
  local_id: `task-${index}`,
  remote_id: `remote-${index}`,
  remote_status: 'succeeded',
  sync_status: {},
  download_status: 'downloaded',
  cache_status: 'complete',
  protected: false,
  request: {
    prompt: 'move', model: 'standard', resolution: '720p', ratio: '16:9', duration: 4,
    generate_audio: false, return_last_frame: false, priority: 0, execution_expires_after: 3600,
  },
  input_urls: {},
  output_urls: { thumbnail: `/seedance-media/task-${index}/thumbnail` },
  created_at: `2026-08-13T${String(index).padStart(2, '0')}:00:00Z`,
  updated_at: `2026-08-13T${String(index).padStart(2, '0')}:01:05Z`,
  finished_at: `2026-08-13T${String(index).padStart(2, '0')}:01:05Z`,
  elapsed_seconds: 65,
  remote: {}, error: null, retry_of: null, handoffs: [],
  ...overrides,
});

const uniqueBatch = (index) => batch(index, {
  request: { prompt: `hero-${index}`, model: 'pro', resolution: '1K', ratio: '16:9', count: 2 },
});

const uniqueTask = (index) => task(index, {
  request: {
    prompt: `move-${index}`, model: 'standard', resolution: '720p', ratio: '16:9', duration: 4,
    generate_audio: false, return_last_frame: false, priority: 0, execution_expires_after: 3600,
  },
});

const renderRecent = ({ batches = [], tasks = [], workspace = {} } = {}) => renderSfc(
  'components/ai-creation/RecentGenerations.vue',
  {
    route: '/ai-creation',
    piniaState: {
      'ai-creation': {
        activeMode: 'image',
        recentFilter: 'image',
        recentLoaded: { image: 12, video: 12 },
        ...workspace,
      },
      seedream: { batches, loading: false, error: null },
      seedance: { tasks, loading: false, error: null },
    },
  },
);

for (const [kind, models] of [
  ['video', [
    ['doubao-seedance-2-0-260128', 'Seedance2.0'],
    ['doubao-seedance-2-0-fast-260128', 'Seedance2.0 Fast'],
    ['doubao-seedance-2-0-mini-260615', 'Seedance2.0 Mini'],
    ['dreamina-seedance-2-0-260128', 'Dreamina Seedance 2.0'],
    ['dreamina-seedance-2-0-fast-260128', 'Dreamina Seedance 2.0 Fast'],
    ['dreamina-seedance-2-0-mini-260615', 'Dreamina Seedance 2.0 Mini'],
  ]],
  ['image', [
    ['doubao-seedream-5-0-pro-260628', 'Seedream 5.0 Pro'],
    ['doubao-seedream-5-0-flash-260915', 'Seedream 5.0 Flash'],
    ['doubao-seedream-5-0-260128', 'Seedream 5.0 Lite'],
    ['doubao-seedream-5-5-261028', 'Seedream 5.5'],
    ['dola-seedream-5-5-261028', 'Dola Seedream 5.5'],
    ['dola-seedream-5-0-pro-260628', 'Dola Seedream 5.0 Pro'],
    ['dola-seedream-5-0-flash-260915', 'Dola Seedream 5.0 Flash'],
  ]],
]) {
  test(`${kind} history names known platform models offline and prefers the current platform name`, async () => {
    const unknown = 'unrecognized-platform-model';
    const records = [...models.map(([id]) => id), unknown].map((model, index) => {
      const media = kind === 'video' ? uniqueTask(index) : uniqueBatch(index);
      return { ...media, source: 'forfuner-ai', request: { ...media.request, source: 'forfuner-ai', model } };
    });
    const data = kind === 'video' ? { tasks: records } : { batches: records };
    const offline = await renderRecent({ ...data, workspace: { recentFilter: kind } });
    for (const [id, name] of models) {
      assert.ok(offline.includes(`>${name}</span>`), `offline name for ${id}`);
      assert.ok(!offline.includes(id));
    }
    assert.ok(offline.includes(`>${unknown}</span>`));

    const capabilities = { [kind]: { models: [{ model: models[0][0], displayName: 'Platform display name' }] } };
    const online = await renderRecent({ ...data, workspace: { recentFilter: kind, capabilities } });
    assert.ok(online.includes('>Platform display name</span>'));
  });
}

test('custom-key cards distinguish BytePlus records from legacy records with the same short keys', async () => {
  const video = uniqueTask(1);
  video.request.model_id = 'dreamina-seedance-2-0-260128';
  const videos = await renderRecent({ tasks: [uniqueTask(0), video], workspace: { recentFilter: 'video' } });
  assert.ok(videos.includes('>Dreamina Seedance 2.0</span>'));
  assert.ok(videos.includes('>Seedance2.0</span>'));

  const image = uniqueBatch(1);
  image.request.model_id = 'dola-seedream-5-0-pro-260628';
  const images = await renderRecent({ batches: [uniqueBatch(0), image] });
  assert.ok(images.includes('>Dola Seedream 5.0 Pro</span>'));
  assert.ok(images.includes('>Seedream 5.0 Pro</span>'));
});

test('recent generations defaults to images and shows the newest twelve in a responsive four-column grid', async () => {
  const html = await renderRecent({ batches: Array.from({ length: 13 }, (_, index) => uniqueBatch(index)) });

  assert.match(html, /aria-pressed="true"[^>]*data-test="recent-filter-image"/);
  assert.match(html, /data-test="recent-image-batch-12"/);
  assert.match(html, /data-test="recent-image-batch-1"/);
  assert.doesNotMatch(html, /data-test="recent-image-batch-0"/);
  assert.match(html, /class="[^"]*grid-cols-1[^"]*md:grid-cols-2[^"]*xl:grid-cols-4" data-test="recent-generations-grid"/);
  assert.match(html, /data-test="recent-load-more"/);
});

test('image and video lists only show load more when they contain over twelve items', async () => {
  const [twelveImages, thirteenImages, twelveVideos, thirteenVideos] = await Promise.all([
    renderRecent({ batches: Array.from({ length: 12 }, (_, index) => uniqueBatch(index)) }),
    renderRecent({ batches: Array.from({ length: 13 }, (_, index) => uniqueBatch(index)) }),
    renderRecent({
      tasks: Array.from({ length: 12 }, (_, index) => uniqueTask(index)),
      workspace: { recentFilter: 'video' },
    }),
    renderRecent({
      tasks: Array.from({ length: 13 }, (_, index) => uniqueTask(index)),
      workspace: { recentFilter: 'video' },
    }),
  ]);

  assert.doesNotMatch(twelveImages, /data-test="recent-load-more"/);
  assert.match(thirteenImages, /data-test="recent-load-more"/);
  assert.doesNotMatch(twelveVideos, /data-test="recent-load-more"/);
  assert.match(thirteenVideos, /data-test="recent-load-more"/);
});

test('same normalized prompt is stacked with the newest task as its cover', async () => {
  const html = await renderRecent({
    batches: [
      batch(1, { request: { prompt: '  hero   attack ', model: 'pro', resolution: '1K', ratio: '16:9', count: 2 } }),
      batch(2, { request: { prompt: 'hero\nattack', model: 'pro', resolution: '1K', ratio: '16:9', count: 2 } }),
      batch(3, { request: { prompt: 'Hero attack', model: 'pro', resolution: '1K', ratio: '16:9', count: 2 } }),
    ],
  });

  assert.match(html, /data-test="recent-prompt-group-image-hero%20attack"/);
  assert.match(html, /data-test="recent-image-batch-2"/);
  assert.doesNotMatch(html, /data-test="recent-image-batch-1"/);
  assert.match(html, /data-test="recent-prompt-expand-image-hero%20attack"/);
  assert.match(html, /data-test="recent-media-favorite-image:batch-3:attempt-0"/);
  assert.doesNotMatch(html, /data-test="recent-media-favorite-image:batch-2:attempt-0"/);
  assert.match(html, /data-test="recent-prompt-group-image-Hero%20attack"/);
  assert.doesNotMatch(html, />hero attack</);
  assert.match(html, /data-test="recent-image-batch-2"[\s\S]*data-test="recent-prompt-expand-image-hero%20attack"/);
});

test('prompt group adds no separate summary card and renders all tasks only when expanded', async () => {
  const collapsed = await renderSfc('components/ai-creation/RecentPromptGroup.vue', {
    props: {
      groupId: 'image-hero', prompt: 'hidden prompt', count: 2, expanded: false,
    },
    slots: { default: () => 'latest task' },
  });
  const html = await renderSfc('components/ai-creation/RecentPromptGroup.vue', {
    props: {
      groupId: 'image-hero', prompt: 'hero', count: 2, expanded: true,
    },
    slots: {
      default: () => 'latest task',
      expanded: () => ['task one', 'task two'],
    },
  });

  assert.doesNotMatch(collapsed, /hidden prompt/);
  assert.match(collapsed, /bg-\[#242424\]/);
  assert.doesNotMatch(collapsed, /bg-\[#181b24\]/);
  assert.match(html, /data-test="recent-prompt-expanded-image-hero"/);
  assert.match(html, /class="[^"]*fixed inset-0[^"]*bg-black\/75/);
  assert.match(html, /role="dialog" aria-modal="true"/);
  assert.doesNotMatch(html, /这条提示词的 2 个任务/);
  assert.match(html, />hero</);
  assert.match(html, /task one/);
  assert.match(html, /task two/);
});

test('prompt grouping preserves case while normalizing surrounding and repeated whitespace', async () => {
  const { groupRecentByPrompt, listRecentIndividually } = await loadFrontendModule('/src/recent-prompt-groups.ts');
  const items = [
    { local_id: 'old', created_at: '2026-08-13T10:00:00Z', request: { prompt: ' hero   attack ' } },
    { local_id: 'new', created_at: '2026-08-13T12:00:00Z', request: { prompt: 'hero\nattack' } },
    { local_id: 'case', created_at: '2026-08-13T11:00:00Z', request: { prompt: 'Hero attack' } },
  ];
  const grouped = groupRecentByPrompt([
    ...items,
  ]);

  assert.deepEqual(grouped.map((group) => ({
    key: group.key,
    ids: group.items.map((item) => item.local_id),
  })), [
    { key: 'hero attack', ids: ['new', 'old'] },
    { key: 'Hero attack', ids: ['case'] },
  ]);
  assert.deepEqual(listRecentIndividually(items).map((group) => ({
    key: group.key,
    ids: group.items.map((item) => item.local_id),
  })), [
    { key: '__item__:new', ids: ['new'] },
    { key: '__item__:case', ids: ['case'] },
    { key: '__item__:old', ids: ['old'] },
  ]);
});

test('favorites belong to individual media and stacked covers do not show a favorite button', async () => {
  const [singleImage, stackedImages, singleVideo, recentSource, imageCardSource] = await Promise.all([
    renderRecent({ batches: [batch(1)] }),
    renderRecent({ batches: [batch(1), batch(2)] }),
    renderRecent({ tasks: [task(1)], workspace: { recentFilter: 'video' } }),
    source('components/ai-creation/RecentGenerations.vue'),
    source('components/ai-creation/RecentImageGenerationCard.vue'),
  ]);

  assert.match(singleImage, /data-test="recent-media-favorite-image:batch-1:attempt-0"/);
  assert.doesNotMatch(stackedImages, /data-test="recent-media-favorite-/);
  assert.match(singleVideo, /data-test="recent-media-favorite-video:task-1"/);
  assert.match(imageCardSource, /<slot\s+name="top-right"\s+:attempt="selectedAttempt"/);
  assert.match(recentSource, /imageMediaKey\(entry\.group\.items\[0\]\.local_id, attempt\.local_id\)/);
  assert.match(recentSource, /useRecentMediaFavorites\(\)/);
  assert.doesNotMatch(recentSource, /recent-prompt-favorites|favoritePromptKeys/);
});

test('same-prompt stacking can be switched off and the preference is persisted', async () => {
  const recent = await source('components/ai-creation/RecentGenerations.vue');

  assert.match(recent, /<Switch\s+v-model="stackSamePrompts"/);
  assert.match(recent, /stackSamePrompts\.value\s*\?\s*groupRecentByPrompt\(seedream\.batches\)\s*:\s*listRecentIndividually\(seedream\.batches\)/s);
  assert.match(recent, /const STACK_STORAGE_KEY = 'gam:stack-same-prompts'/);
  assert.match(recent, /localStorage\.setItem\(STACK_STORAGE_KEY, String\(enabled\)\)/);
});

test('video cards loop through at most 20 sampled frames from the first 80 frames on hover', async () => {
  const card = await source('components/ai-creation/RecentVideoGenerationCard.vue');

  assert.match(card, /const SOURCE_FRAME_INTERVAL = 4;/);
  assert.match(card, /const SOURCE_FRAME_LIMIT = 80;/);
  assert.match(card, /const PREVIEW_FRAME_LIMIT = 20;/);
  assert.match(card, /previewFrameIndex = \(previewFrameIndex \+ 1\) % previewFrameCount;/);
  assert.match(card, /const targetFrame = previewFrameIndex \* SOURCE_FRAME_INTERVAL;/);
  assert.match(card, /@mouseenter="startPreview"/);
  assert.match(card, /@mouseleave="stopPreview"/);
  assert.match(card, /onBeforeUnmount\(stopPreview\);/);
});

test('video filter is independent from creation mode and renders video metadata', async () => {
  const html = await renderRecent({
    tasks: [task(1)],
    workspace: { activeMode: 'image', recentFilter: 'video' },
  });

  assert.match(html, /aria-pressed="true"[^>]*data-test="recent-filter-video"/);
  assert.match(html, /data-test="recent-video-task-1"/);
  assert.match(html, />已完成<\/span>/);
  assert.doesNotMatch(html, /下载完成/);
  assert.match(html, /720p/);
  assert.match(html, /16:9/);
  assert.match(html, />4s</);
  assert.match(html, /01:05/);
});

test('video metadata chips stay on one row without shrinking their font', async () => {
  const [card, zhLocale, enLocale] = await Promise.all([
    source('components/ai-creation/RecentVideoGenerationCard.vue'),
    source('locales/zh-CN.ts'),
    source('locales/en.ts'),
  ]);

  assert.match(card, /flex-nowrap[^"\n]*overflow-hidden[^"\n]*whitespace-nowrap[^"\n]*text-xs/);
  assert.doesNotMatch(card, /container-type|cqw|text-\[clamp/);
  assert.match(zhLocale, /models: \{ standard: 'Seedance2\.0', fast: 'Seedance2\.0 Fast', mini: 'Seedance2\.0 Mini' \}/);
  assert.match(enLocale, /models: \{ standard: 'Seedance2\.0', fast: 'Seedance2\.0 Fast', mini: 'Seedance2\.0 Mini' \}/);
  assert.doesNotMatch(card, /flex flex-wrap gap-1\.5 text-xs text-gray-400/);
});

test('active cards show generating instead of elapsed time and terminal image batches show one total elapsed time', async () => {
  const activeHtml = await renderRecent({
    batches: [batch(1, { status: 'generating', attempts: [attempt(0), attempt(1, 'generating')] })],
  });
  assert.match(activeHtml, /生成中/);
  assert.doesNotMatch(activeHtml, /00:42/);

  const terminalHtml = await renderRecent({ batches: [batch(1)] });
  assert.match(terminalHtml, /创建时间/);
  assert.match(terminalHtml, /总耗时/);
  assert.match(terminalHtml, /00:42/);
  assert.doesNotMatch(terminalHtml, /2\/2/);
});

test('recent generation cards right-align total elapsed metadata', async () => {
  const [imageCard, videoCard] = await Promise.all([
    source('components/ai-creation/RecentImageGenerationCard.vue'),
    source('components/ai-creation/RecentVideoGenerationCard.vue'),
  ]);

  assert.match(imageCard, /<div class="text-right">\s*<dt class="text-gray-500">\s*\{\{ t\('aiCreation\.recent\.elapsed'\) \}\}/s);
  assert.match(videoCard, /<div class="text-right">\s*<dt class="text-gray-500">\s*\{\{ t\('aiCreation\.recent\.elapsed'\) \}\}/s);
});

test('active recent video cards retain their status label and overlay treatment', async () => {
  const html = await renderSfc('components/ai-creation/RecentVideoGenerationCard.vue', {
    props: { task: task(1, { remote_status: 'running', download_status: 'pending' }) },
  });
  assert.match(html, /<span class="[^"]*media-overlay-status-active[^"]*"/);
  assert.match(html, /生成中/);
});

test('image task cards use one main preview with a selectable thumbnail strip', async () => {
  const html = await renderRecent({
    batches: [batch(1, { attempts: [attempt(0), attempt(1), attempt(2)] })],
  });

  assert.match(html, /data-test="recent-image-main-preview"/);
  assert.match(html, /<button[^>]*data-test="recent-image-main-preview"[^>]*draggable="true"/);
  assert.match(html, /data-test="recent-image-thumbnails"/);
  assert.match(html, /data-test="recent-image-thumbnail-0"/);
  assert.match(html, /data-test="recent-image-thumbnail-1"/);
  assert.match(html, /data-test="recent-image-thumbnail-2"/);
  assert.match(html, /draggable="true"/);
  const mainPreview = html.match(/<button[^>]*data-test="recent-image-main-preview"[\s\S]*?<\/button>/)?.[0];
  assert.match(mainPreview, /class="media-preview-drag-hint[^"]*"[^>]*><span[^>]*>长按拖拽<\/span>/);
  assert.doesNotMatch(mainPreview, /data-tooltip=/);
  const thumbnailButtons = [...html.matchAll(/<button[^>]*data-test="recent-image-thumbnail-\d+"[^>]*>/g)];
  assert.equal(thumbnailButtons.length, 3);
  for (const [button] of thumbnailButtons) assert.match(button, /data-tooltip="长按拖拽"[^>]*data-tooltip-delay="500"/);
  assert.match(html, /aria-pressed="true"[^>]*data-test="recent-image-thumbnail-0"/);
  assert.doesNotMatch(html, /3\/3/);
  assert.doesNotMatch(html, /gridTemplateRows|thumbnailGridStyle|thumbnailItemClass/);
});

test('missing cached images cannot be dragged as local paths', async () => {
  const html = await renderRecent({
    batches: [batch(1, { attempts: [{ ...attempt(0), absolute_path: null, can_open_directory: false }] })],
  });
  assert.match(html, /<button[^>]*data-test="recent-image-main-preview"[^>]*draggable="false"/);
  assert.doesNotMatch(html, /draggable="true"/);
  assert.doesNotMatch(html, /data-tooltip="长按拖拽"/);
  assert.doesNotMatch(html, /media-preview-drag-hint/);
});

test('local image cards advertise dragging and local video cards do not', async () => {
  for (const kind of ['image', 'video']) {
    const html = await renderSfc('components/ai-creation/SourceMediaCard.vue', {
      props: { item: {
        id: 'imported-media', kind, name: 'local-media', thumbnail_url: '/fixture.png',
        imported_at: '2026-11-16T10:00:00Z', width: 640, height: 360,
      } },
    });
    // The drag source is a button, not the link: WebViews hijack anchor drags.
    assert.match(html, new RegExp(`<button[^>]*data-test="source-media-imported-media"[^>]*draggable="${kind === 'image'}"`));
    assert.match(html, /<a[^>]*href="\/ai-creation\/source-media\/imported-media"/);
    assert.equal(html.includes('media-preview-drag-hint'), kind === 'image');
    assert.doesNotMatch(html, /data-tooltip="长按拖拽"/);
  }
});

const download = kind => ({
  id: 'a'.repeat(32), generated_id: 'b'.repeat(32), kind, name: 'download',
  url: kind === 'image' ? '/download.png' : '/download.mp4', thumbnail_url: kind === 'image' ? '/preview.png' : '',
  imported_at: '2026-11-16T10:00:00Z', size_bytes: 1024, duration: null, width: null, height: null,
});

test('imported and shared videos show a poster at rest and preview the local clip on hover', async () => {
  for (const generated_id of [undefined, 'b'.repeat(32)]) {
    const item = { ...download('video'), generated_id, thumbnail_url: '/poster.png' };
    const render = configureSetup => renderSfc('components/ai-creation/SourceMediaCard.vue', { props: { item }, configureSetup });
    const idle = await render();
    assert.match(idle, /<img[^>]*src="\/poster.png"[^>]*loading="lazy"/);
    assert.doesNotMatch(idle, /<video/);
    const preview = await render(({ previewing }) => { previewing.value = true; });
    assert.match(preview, /<video[^>]*src="\/download.mp4"[^>]*autoplay/);
    assert.match(preview, /<video[^>]*muted/);
    const fallback = await render(({ posterFailed }) => { posterFailed.value = true; });
    assert.match(fallback, /<video[^>]*src="\/download.mp4"/);
    assert.doesNotMatch(fallback, /autoplay|poster.png/);
  }
});

test('downloaded video previews use the media URL without a thumbnail or dimensions', async () => {
  const item = download('video');
  const html = await renderSfc('components/ai-creation/SourceMediaCard.vue', { props: { item } });
  assert.match(html, /<video[^>]*src="\/download.mp4"[^>]*preload="metadata"/);
  assert.match(html, /已下载/);
  assert.doesNotMatch(html, /<img|×|本地导入/);
});

test('an image batch only replaces its own downloaded files, leaving other downloads and imports visible', async () => {
  const shared = download('image');
  const html = await renderSfc('components/ai-creation/RecentGenerations.vue', {
    piniaState: {
      seedream: { batches: [batch(1)] },
      seedance: { tasks: [task(1, { local_id: shared.generated_id })] },
    },
    configureSetup({ localMedia }) {
      localMedia.value = [
        shared,
        { ...shared, id: 'imported', generated_id: undefined },
        { ...shared, id: 'attempt-one', generated_id: 'batch-1' },
        { ...shared, id: 'attempt-two', generated_id: 'batch-1' },
      ];
    },
  });
  assert.match(html, /data-test="recent-image-batch-1"/);
  assert.match(html, /data-test="source-media-imported"/);
  assert.match(html, new RegExp(`data-test="source-media-${shared.id}"[^>]*draggable="true"`));
  assert.doesNotMatch(html, /source-media-attempt-/);
});

for (const kind of ['image', 'video']) {
  test(`downloaded ${kind} detail supports reuse without edit or delete access`, async () => {
    const item = download(kind);
    const { calls } = createScriptedPyWebViewBridge({
      source_media_get: [{ resolve: item }],
      set_platform_config: [{ resolve: { success: true } }],
      get_projects: [{ resolve: [] }],
      get_roles: [{ resolve: [] }],
      source_media_create_project: [{ resolve: { id: 'new-project' } }],
      source_media_image_input: [{ resolve: '/cache/download.png' }],
      get_frame_thumbnail: [{ resolve: 'preview' }],
    });
    let state;
    const html = await renderSfc('views/SourceMediaDetail.vue', {
      route: `/ai-creation/source-media/${item.id}`,
      configureSetup(bindings) {
        state = bindings;
        bindings.loading.value = false;
        bindings.item.value = item;
      },
    });
    assert.match(html, /已下载/);
    assert.doesNotMatch(html, /删除素材|source-media-edit|实际尺寸|视频时长|poster=""/);
    state.openEditor();
    await state.openDeleteConfirmation();
    assert.equal(state.editing.value, false);
    assert.equal(state.deleteOpen.value, false);
    await state.deleteMedia();
    await state.restoreImage();
    await state.applyImage('image', 'source', null);
    assert.equal(calls.some(call => /^source_media_(delete|edit|restore)/.test(call.method)), false);
    if (kind === 'image') {
      assert.match(html, /<img[^>]*src="\/download.png"/);
      await state.useImage('first_frame');
      assert.equal(state.workspace.videoDraft.first_frame, '/cache/download.png');
    } else {
      assert.match(html, /<video[^>]*src="\/download.mp4"[^>]*controls/);
      await state.createAnimation({ role: 'sprite', action: 'jump' });
      assert.deepEqual(calls.find(call => call.method === 'source_media_create_project').args, [item.id, 'sprite', 'jump']);
    }
  });
}

test('image previews fill the card top edge like video previews', async () => {
  const card = await source('components/ai-creation/RecentImageGenerationCard.vue');

  assert.match(card, /class="group\/preview relative block aspect-video w-full overflow-hidden bg-black\/25/);
  assert.match(card, /class="h-full w-full object-cover"/);
  assert.match(card, /class="absolute right-2 top-2 z-\[2\]"/);
  assert.doesNotMatch(card, /bg-\[#18191c\] p-3|overflow-hidden rounded-lg bg-black\/25|object-contain/);
});

test('recent filter and loaded extents are window-session state with per-media reset and load more', async () => {
  setActivePinia(createPinia());
  const { useAICreationStore } = await loadFrontendModule('/src/stores/aiCreation.ts');
  const workspace = useAICreationStore();

  assert.equal(workspace.recentFilter, 'image');
  assert.deepEqual(workspace.recentLoaded, { image: 12, video: 12 });
  workspace.loadMoreRecent('image');
  workspace.setRecentFilter('video');
  workspace.loadMoreRecent('video');
  workspace.resetRecentLoaded('video');

  assert.equal(workspace.recentFilter, 'video');
  assert.deepEqual(workspace.recentLoaded, { image: 24, video: 12 });
});

test('workspace uses the unified recent-generations component instead of mode-coupled legacy lists', async () => {
  const workspace = await source('views/AICreationWorkspace.vue');
  assert.match(workspace, /<RecentGenerations\s*\/>/);
  assert.doesNotMatch(workspace, /<SeedreamBatchList|<SeedanceTaskList/);
});

test('refresh reloads only the selected list and cards route directly to full detail', async () => {
  const recent = await source('components/ai-creation/RecentGenerations.vue');

  assert.match(recent, /workspace\.recentFilter === 'image' \? seedream\.loadBatches\(\) : seedance\.loadTasks\(\)/);
  assert.match(recent, /workspace\.resetRecentLoaded\(workspace\.recentFilter\)/);
  assert.match(recent, /router\.push\(`\/image-generation\/batches\/\$\{encodeURIComponent\(localId\)\}`\)/);
  assert.match(recent, /router\.push\(`\/video-generation\/tasks\/\$\{encodeURIComponent\(localId\)\}`\)/);
});


test('successful creations select their media list while later manual filtering stays independent', async () => {
  setActivePinia(createPinia());
  const { useAICreationStore } = await loadFrontendModule('/src/stores/aiCreation.ts');
  const workspace = useAICreationStore();
  workspace.activeMode = 'video';
  workspace.loadMoreRecent('image');

  workspace.setCurrentGeneration({ kind: 'video', localId: 'new-video' });
  assert.equal(workspace.recentFilter, 'video');
  workspace.setRecentFilter('image');
  assert.equal(workspace.recentFilter, 'image');
  assert.equal(workspace.currentGeneration.localId, 'new-video');

  workspace.setCurrentGeneration({ kind: 'image', localId: 'new-image' });
  assert.equal(workspace.recentFilter, 'image');
  assert.equal(workspace.activeMode, 'video');
  assert.equal(workspace.recentLoaded.image, 24);
  workspace.setRecentFilter('video');
  workspace.setCurrentGeneration({ kind: 'image', localId: 'another-image' });
  assert.equal(workspace.recentFilter, 'image');
});

test('image cards label transparent requests only, including before results arrive', async () => {
  for (const status of ['generating', 'completed']) {
    for (const transparent of [true, false, undefined]) {
      const item = batch(1, { status, attempts: [attempt(0, status === 'generating' ? status : 'succeeded')] });
      if (transparent !== undefined) item.request.transparent_background = transparent;
      const html = await renderSfc('components/ai-creation/RecentImageGenerationCard.vue', {
        props: { batch: item },
      });
      assert.equal(html.includes('>RGBA</span>'), transparent === true);
    }
  }
});

test('only active image and video cards receive the generation edge effect', async () => {
  for (const status of ['generating', 'completed', 'partially_complete', 'failed', 'unknown']) {
    const html = await renderSfc('components/ai-creation/RecentImageGenerationCard.vue', {
      props: { batch: batch(1, { status }) },
    });
    assert.equal(html.includes('recent-generation-card-active'), status === 'generating', status);
  }
  for (const phase of ['submitting', 'queued', 'running', 'cancelling', 'downloading', 'succeeded', 'failed', 'cancelled', 'expired', 'cleared']) {
    const html = await renderSfc('components/ai-creation/RecentVideoGenerationCard.vue', {
      props: { task: task(1, {
        remote_status: phase === 'downloading' || phase === 'cleared' ? 'succeeded' : phase,
        download_status: phase === 'downloading' ? 'downloading' : 'downloaded',
        cache_status: phase === 'cleared' ? 'cleared' : 'complete',
      }) },
    });
    assert.equal(html.includes('recent-generation-card-active'),
      ['submitting', 'queued', 'running', 'cancelling', 'downloading'].includes(phase), phase);
  }
});
