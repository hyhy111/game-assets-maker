import assert from 'node:assert/strict';
import { after, test } from 'node:test';
import { renderSfc, closeSfcRenderer } from './vue-render-helper.mjs';
import { createScriptedPyWebViewBridge, closeFrontendHarness } from './scripted-pywebview-bridge.mjs';

after(async () => { await closeSfcRenderer(); await closeFrontendHarness(); });

const projects = ['idle', 'walk'].map(action => ({
  id: `hero/${action}`, role: 'hero', action, name: action,
  path: `/projects/hero/${action}`, video_path: '', frame_interval: 1,
  created_at: '', modified_at: '',
}));
const success = { projectId: 'hero/idle', projectName: 'idle', status: 'success', message: '已处理 5 帧', successCount: 5, failedCount: 0, outputPath: '/exports/batch-trim/idle', globalCropBox: [0, 0, 100, 100] };
const partial = { projectId: 'hero/walk', projectName: 'walk', status: 'partial', message: '1 帧失败', successCount: 4, failedCount: 1, outputPath: '/exports/batch-trim/walk', failedFrames: [{ filename: '2.png', reason: '无法读取图片' }], globalCropBox: [0, 0, 100, 100] };

async function library(responses) {
  const bridge = createScriptedPyWebViewBridge({ execute_batch_trim: responses });
  let bindings;
  await renderSfc('views/ProjectManager.vue', {
    piniaState: { project: { projects, loading: false } },
    configureSetup(value) { bindings = value; value.selectedProjectIds.value = new Set(projects.map(project => project.id)); },
  });
  return { bindings, bridge, group: { role: 'hero', projects } };
}

async function exportDirectly(bindings, group) {
  bindings.openTrimOptions(group);
  return bindings.executeSelectedTrim();
}

test('partial failures remain visible with both usable output and failed animation information', async () => {
  const { bindings, group } = await library([{ resolve: [success, partial] }]);
  bindings.trimResultsExpanded.value = true;
  await exportDirectly(bindings, group);
  assert.equal(bindings.showTrimResultsModal.value, true);
  assert.equal(bindings.trimResultsExpanded.value, false, 'new exports start with all animation details collapsed');
  assert.deepEqual(bindings.trimResults.value.map(result => result.status), ['success', 'partial']);
  assert.deepEqual(bindings.failedTrimIds.value, ['hero/walk']);
  assert.deepEqual(bindings.trimOutputDirectories.value, ['/exports/batch-trim']);
  assert.deepEqual([...bindings.selectedProjectIds.value], projects.map(project => project.id));
});

test('exceptions become visible failed results and preserve selection and crop mode', async () => {
  const { bindings, group } = await library([{ reject: Error('Disk unavailable') }]);
  bindings.trimMode.value = 'individual';
  await exportDirectly(bindings, group);
  assert.equal(bindings.showTrimResultsModal.value, true);
  assert.match(bindings.trimExecutionError.value, /Disk unavailable/);
  assert.equal(bindings.trimResults.value.length, 2);
  assert.ok(bindings.trimResults.value.every(result => result.status === 'error'));
  assert.equal(bindings.trimMode.value, 'individual');
  assert.equal(bindings.selectedProjectIds.value.size, 2);
  assert.equal(bindings.trimmingRole.value, null);
});

test('retry submits only failed animations with the original crop mode and shared bounds', async () => {
  const recovered = { ...partial, status: 'success', failedCount: 0, successCount: 5, outputPath: '/exports/batch-trim-2/walk' };
  const { bindings, bridge, group } = await library([{ resolve: [success, partial] }, { resolve: [recovered] }]);
  await exportDirectly(bindings, group);
  bindings.trimMode.value = 'individual';
  bindings.selectedProjectIds.value.clear();
  await bindings.retryFailedTrim();
  const requests = bridge.calls.filter(call => call.method === 'execute_batch_trim').map(call => call.args[0]);
  assert.deepEqual(requests[1], { projectIds: ['hero/walk'], mode: 'global', outputDir: '', globalCropBox: [0, 0, 100, 100] });
  assert.deepEqual(bindings.failedTrimIds.value, []);
  assert.equal(bindings.trimResults.value[0].outputPath, success.outputPath);
  assert.deepEqual(bindings.trimOutputDirectories.value, ['/exports/batch-trim', '/exports/batch-trim-2']);
});

test('all-success and all-failed responses both display results with the right recovery options', async () => {
  for (const status of ['success', 'error']) {
    const results = projects.map(project => ({ ...success, projectId: project.id, projectName: project.action, status }));
    const { bindings, group } = await library([{ resolve: results }]);
    await exportDirectly(bindings, group);
    assert.equal(bindings.showTrimResultsModal.value, true);
    assert.equal(bindings.failedTrimIds.value.length, status === 'error' ? 2 : 0);
    assert.equal(bindings.trimResultTitle.value, status === 'error' ? '裁剪导出失败' : '裁剪导出完成');
    assert.deepEqual(bindings.trimOutputDirectories.value, status === 'error' ? [] : ['/exports/batch-trim']);
  }
});

test('a missing result becomes a visible failure instead of silently disappearing', async () => {
  const { bindings, group } = await library([{ resolve: [success] }]);
  await exportDirectly(bindings, group);
  assert.equal(bindings.trimResults.value.length, 2);
  assert.equal(bindings.trimResults.value[1].status, 'error');
  assert.match(bindings.trimResults.value[1].message, /未返回/);
  assert.deepEqual(bindings.failedTrimIds.value, ['hero/walk']);
});

test('a failed retry preserves already successful outputs and partial output directories', async () => {
  const { bindings, group } = await library([{ resolve: [success, partial] }, { reject: Error('Bridge disconnected') }]);
  await exportDirectly(bindings, group);
  await bindings.retryFailedTrim();
  assert.equal(bindings.trimResults.value[0].status, 'success');
  assert.equal(bindings.trimResults.value[0].outputPath, success.outputPath);
  assert.equal(bindings.trimResults.value[1].status, 'error');
  assert.deepEqual(bindings.trimOutputDirectories.value, ['/exports/batch-trim']);
});

test('another export cannot start while a request is pending', async () => {
  let finish;
  const { bindings, bridge, group } = await library([{ resolve: () => new Promise(resolve => { finish = resolve; }) }]);
  const running = exportDirectly(bindings, group);
  await new Promise(setImmediate);
  await exportDirectly(bindings, group);
  await bindings.retryFailedTrim();
  assert.equal(bridge.calls.filter(call => call.method === 'execute_batch_trim').length, 1);
  finish([success, partial]);
  await running;
  assert.equal(bindings.trimmingRole.value, null);
});

test('failure to open output directories is visible and leaves their paths available to copy', async () => {
  const { bindings, group } = await library([{ resolve: [success, partial] }]);
  await exportDirectly(bindings, group);
  createScriptedPyWebViewBridge({ open_project_folder: [{ resolve: false }] });
  await bindings.openTrimOutputDirectories();
  assert.match(bindings.trimDirectoryError.value, /无法打开/);
  assert.deepEqual(bindings.trimOutputDirectories.value, ['/exports/batch-trim']);
});

test('trim results do not add a persistent summary to the homepage', async () => {
  const html = await renderSfc('views/ProjectManager.vue', {
    piniaState: { project: { projects, loading: false } },
    configureSetup(value) { value.trimResults.value = [success, partial]; value.showTrimResultsModal.value = false; },
  });
  assert.doesNotMatch(html, /data-test="trim-feedback-summary"/);
  assert.doesNotMatch(html, /查看裁剪结果/);
});

test('trim result details localize frame, crop mode, and audio counts', async () => {
  const localizedSuccess = { ...success, audioClipCount: 2 };
  const localizedPartial = { ...partial, audioErrors: ['read failed'] };
  const { bindings, group } = await library([{ resolve: [localizedSuccess, localizedPartial] }]);
  await exportDirectly(bindings, group);
  const [completed, incomplete] = bindings.trimResults.value;

  bindings.locale.value = 'en';
  assert.equal(
    bindings.formatTrimResultMessage(completed, bindings.t, 'global'),
    'Processed 5 frames · 2 audio clip(s) exported',
  );
  assert.equal(
    bindings.formatTrimResultMessage(incomplete, bindings.t, 'global'),
    'Processed 4/5 frames · 1 failed · 1 audio clip(s) failed to export',
  );
  assert.match(
    bindings.formatTrimResultMessage({ ...completed, globalCropBox: undefined }, bindings.t, 'individual'),
    /Processed 5 frames \(individual crop\)/,
  );
  assert.doesNotMatch(
    bindings.formatTrimResultMessage(incomplete, bindings.t, 'global'),
    /[\u4e00-\u9fff]/,
  );

  bindings.locale.value = 'zh-CN';
  assert.equal(
    bindings.formatTrimResultMessage({ ...completed, globalCropBox: undefined }, bindings.t, 'individual'),
    '已处理 5 帧（独立裁剪） · 已导出 2 个音效',
  );
});

test('copying builds a ready-to-use gam-export prompt with the complete output path', async () => {
  let bindings;
  const outputRoot = '/exports/batch trim';
  await renderSfc('views/ProjectManager.vue', {
    piniaState: { project: { projects, loading: false } },
    configureSetup(value) { bindings = value; },
  });

  const prompt = bindings.buildGamExportPrompt(outputRoot);
  assert.match(prompt, /gam-export/);
  assert.ok(prompt.includes(outputRoot), 'prompt preserves the complete output path');
  assert.match(prompt, /导出到 Godot 4/);
  assert.match(prompt, /可播放预览场景/);
});

test('opening the chooser snapshots the selected animations and mode without starting an export', async () => {
  const { bindings, bridge, group } = await library([{ resolve: [success, partial] }, { resolve: [partial] }]);
  bindings.trimMode.value = 'individual';
  bindings.openTrimOptions(group);
  assert.equal(bindings.showTrimOptions.value, true);
  const exports = () => bridge.calls.filter(call => call.method === 'execute_batch_trim');
  assert.equal(exports().length, 0);
  const ids = projects.map(p => p.id);
  const calibration = {
    projectIds: ids,
    reference: { kind: 'frame', projectId: ids[0], key: '1.png' },
    strength: 0.75,
    skipped: [ids[0]],
  };
  bindings.trimMode.value = 'global';
  bindings.selectedProjectIds.value.clear();
  await bindings.executeSelectedTrim(calibration);
  assert.equal(bindings.showTrimOptions.value, false);
  assert.equal(bindings.showTrimResultsModal.value, true);
  assert.deepEqual(exports()[0].args[0], { projectIds: ids, outputDir: '', mode: 'individual', calibration });
  await bindings.retryFailedTrim();
  assert.deepEqual(exports()[1].args[0].calibration, calibration);
  assert.deepEqual(exports()[1].args[0].projectIds, ['hero/walk']);
});

test('reference picker uses generation inputs or visible animation frames and never a file picker', async () => {
  const ids = projects.map(p => p.id);
  const actions = ids.map((projectId, i) => ({
    projectId, name: projects[i].action, frames: [{ key: '1.png', url: '/1.png' }],
  }));
  const seed = { projectId: ids[0], key: 'abc', actions: ['idle', 'walk'], url: '/seed.png', width: 64, height: 48 };
  const bridge = createScriptedPyWebViewBridge({ get_trim_references: [{ resolve: { actions, seeds: [seed] } }] });
  let dialog;
  await renderSfc('components/project-manager/TrimExportDialog.vue', {
    props: { roleName: 'hero', projectIds: ids, mode: 'individual', busy: false },
    configureSetup(value) { dialog = value; },
  });
  await dialog.start();
  assert.equal(dialog.referenceUrl.value, '/seed.png');
  assert.deepEqual(dialog.calibration.value.reference, { kind: 'seed', projectId: ids[0], key: 'abc' });
  dialog.useSeed.value = false;
  dialog.selectSource(dialog.available.value[1]);
  assert.deepEqual(dialog.calibration.value.reference, { kind: 'frame', projectId: ids[1], key: '1.png' });
  assert.deepEqual(bridge.calls.map(call => call.method), ['get_trim_references']);
});

test('the comparison label fades out at the midpoint before switching sides', async () => {
  let dialog;
  await renderSfc('components/project-manager/TrimExportDialog.vue', {
    props: { roleName: 'hero', projectIds: ['hero/idle'], mode: 'global', busy: false },
    configureSetup(value) { dialog = value; },
  });
  dialog.actions.value = [{ projectId: 'hero/idle', name: 'idle', frames: [{ key: '1.png', url: '/1.png' }] }];
  dialog.enabled.value = ['hero/idle'];
  for (const [position, adjusted, opacity] of [[0, true, 1], [44, true, 0.4], [50, false, 0], [56, false, 0.4], [100, false, 1]]) {
    dialog.divider.value = position;
    assert.deepEqual(dialog.comparisonTag.value, { adjusted, opacity });
  }
  dialog.divider.value = 0;
  dialog.strength.value = 0;
  assert.deepEqual(dialog.comparisonTag.value, { adjusted: false, opacity: 1 });
  dialog.strength.value = 100;
  dialog.enabled.value = [];
  assert.deepEqual(dialog.comparisonTag.value, { adjusted: false, opacity: 1 });
});
