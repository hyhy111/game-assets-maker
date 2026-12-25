import assert from 'node:assert/strict';
import { after, test } from 'node:test';
import { closeFrontendHarness, loadFrontendModule } from './scripted-pywebview-bridge.mjs';

after(closeFrontendHarness);
const { collectProjectVideos } = await loadFrontendModule('/src/project-videos.ts');

const task = {
  local_id: 'clip',
  created_at: '2026-08-13T09:30:00Z',
  remote_status: 'succeeded',
  download_status: 'downloaded',
  cache_status: 'complete',
  input_urls: { first_frame: '/input.png' },
  output_urls: { video: '/task.mp4', thumbnail: '/poster.jpg' },
  request: { duration: 4, resolution: '720p' },
  remote: {},
};
const imported = {
  id: 'clip',
  kind: 'video',
  imported_at: '2026-08-13T17:00:00+08:00',
  url: '/import.mov',
  thumbnail_url: '/import.png',
  width: 1280, height: 720, duration: 2.5,
};
const shared = {
  id: 'download', generated_id: task.local_id,
  kind: 'video', imported_at: '2026-08-13T10:00:00Z',
  url: '/download.mp4', thumbnail_url: '',
  width: null, height: null, duration: null,
};

test('project videos prefer the linked task over its shared download and keep unrelated imports', () => {
  const remote = { output: { fps: '24', duration: '5', resolution: '1080p' } };
  const videos = collectProjectVideos([{ ...task, remote }], [imported, shared]);
  assert.deepEqual(videos, [
    {
      key: 'task:clip', id: 'clip', via: 'task', source: 'generated', date: task.created_at,
      url: '/task.mp4', poster: '/poster.jpg', duration: 5, resolution: '1080p', fps: 24,
    },
    {
      key: 'media:clip', id: 'clip', via: 'media', source: 'imported', date: imported.imported_at,
      url: '/import.mov', poster: '/import.png', duration: 2.5, resolution: '1280 × 720',
    },
  ]);
});

test('a shared download remains usable as generated media without access to the original task', () => {
  const [video] = collectProjectVideos([], [shared]);
  assert.equal(video.source, 'generated');
  assert.equal(video.via, 'media');
  assert.equal(video.id, shared.id);
  assert.equal(video.date, shared.imported_at);
  assert.equal(video.url, shared.url);
  assert.equal(video.resolution, undefined);
  assert.equal(video.duration, null);
});

test('project videos sort by instant across time zones and use stable keys for ties', () => {
  const sameTime = { ...imported, id: 'b', imported_at: '2026-08-13T09:00:00Z' };
  const videos = collectProjectVideos([task], [imported, sameTime, { ...shared, generated_id: 'other' }]);
  assert.deepEqual(videos.map(video => video.key), ['task:other', 'task:clip', 'media:b', 'media:clip']);
});

test('project videos exclude images, missing video URLs and unavailable tasks', () => {
  const tasks = [
    { remote_status: 'running' }, { remote_status: 'failed' }, { cache_status: 'cleared' },
    { download_status: 'downloading' }, { output_urls: { thumbnail: '/poster.jpg' } },
  ].map((changes, i) => ({ ...task, local_id: String(i), ...changes }));
  const media = [{ ...imported, kind: 'image', url: '/image.png' }, { ...imported, id: 'empty', url: '' }];
  assert.deepEqual(collectProjectVideos(tasks, media), []);
});

test('project videos use the input frame and requested settings when output metadata is absent', () => {
  const [video] = collectProjectVideos([{ ...task, output_urls: { video: '/task.mp4' } }], []);
  assert.equal(video.poster, task.input_urls.first_frame);
  assert.equal(video.resolution, task.request.resolution);
  assert.equal(video.duration, task.request.duration);
  assert.equal(video.fps, undefined);
});
