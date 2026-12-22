import assert from 'node:assert/strict';
import { after, test } from 'node:test';
import { closeSfcRenderer, renderSfc } from './vue-render-helper.mjs';

after(closeSfcRenderer);

const project = {
  id: '骑士/待机',
  role: '骑士',
  action: '待机',
  path: 'C:\\GAM Assets\\角色\\骑士\\待机',
  steps: { 1: { completed: true }, 2: { completed: true }, 3: { completed: true } },
};

test('both batch trim modes expose the shared delayed tooltip on the homepage and batch trim page', async () => {
  for (const view of ['views/ProjectManager.vue', 'views/BatchTrim.vue']) {
    const html = await renderSfc(view, {
      piniaState: { project: { projects: [project] } },
    });
    for (const hint of ['所有帧裁剪到相同尺寸', '每帧极致裁剪并生成 offset 数据']) {
      const button = [...html.matchAll(/<button\b[^>]*>/g)]
        .map(match => match[0]).find(tag => tag.includes(`data-tooltip="${hint}"`));
      assert.ok(button, `${view} missing tooltip: ${hint}`);
      assert.match(button, /class="[^"]*\bcontrol-tooltip\b/);
      assert.doesNotMatch(button, /\stitle=/);
    }
  }
});

test('start and end frame controls differ by direction as well as color', async () => {
  const html = await renderSfc('views/Editor/Step1Extract.vue');
  const start = html.match(/<button[^>]*data-test="set-start-frame"[^>]*>([\s\S]*?)<\/button>/)?.[1];
  const end = html.match(/<button[^>]*data-test="set-end-frame"[^>]*>([\s\S]*?)<\/button>/)?.[1];
  assert.match(start, /lucide-arrow-right-from-line/);
  assert.match(start, /text-green-500/);
  assert.match(end, /lucide-arrow-left-from-line/);
  assert.match(end, /text-red-500/);
  assert.match(html, /aria-label="将当前帧设为起始帧"/);
  assert.match(html, /aria-label="将当前帧设为结束帧"/);
});

test('each step keeps its primary action outside the scrolling parameters', async () => {
  for (const [view, action] of [
    ['Step1Extract', '重新提取'],
    ['Step2Background', '重新抠图'],
    ['Step3PostProcess', '开始批处理'],
  ]) {
    const piniaState = { project: { currentProject: project } };
    const html = await renderSfc(`views/Editor/${view}.vue`, { piniaState });
    const [params, actions] = html.split('data-test="step-actions"');
    assert.match(params, /overflow-y-auto/);
    assert.ok(actions.includes(action));
    assert.doesNotMatch(actions, /step3-undo|step3-reset/);
  }
  const busy = await renderSfc('views/Editor/StepPanel.vue', {
    piniaState: { process: { taskStatus: { status: 'running', progress: 42, current: 21, total: 50 } } },
  });
  assert.match(busy, /step-actions[\s\S]*42%[\s\S]*21 \/ 50[\s\S]*取消处理/);
});

test('hole size controls share the full range and localized colors expose selection', async () => {
  let panel;
  const html = await renderSfc('views/Editor/Step3PostProcess.vue', {
    configureSetup(value) {
      panel = value;
      Object.assign(panel.s3Params.value, { enabled: true, min_hole_size: 150, green_intensity: 1 });
    },
  });
  const inputs = html.match(/<input[^>]+aria-label="最小孔洞面积"[^>]*>/g);
  assert.equal(inputs.length, 2);
  for (const input of inputs) {
    assert.match(input, /max="500"/);
    assert.match(input, /value="150"/);
  }
  assert.equal(html.match(/很严格/g)?.length, 2);
  for (const [input, expected] of [[-1, 0], [101, 101], [150, 150], [501, 500]]) {
    panel.s3Params.value.min_hole_size = input;
    panel.clampHoleSize();
    assert.equal(panel.s3Params.value.min_hole_size, expected);
  }
  assert.match(html, /aria-label="灰色" aria-pressed="true"/);
  assert.match(html, /aria-label="品红色" aria-pressed="false"/);
  const colors = await renderSfc('views/Editor/PreviewColors.vue', {
    locale: 'en', piniaState: { player: { canvasBgColor: 'magenta' } },
  });
  assert.match(colors, /aria-label="Magenta" aria-pressed="true"/);
  assert.equal(colors.match(/lucide-check/g)?.length, 1);
});

test('reversible frame hiding stays neutral and destructive buttons use a dark fill', async () => {
  const panel = await renderSfc('components/player/HiddenFramesPanel.vue', {
    props: { filenames: [], previews: [], canHide: true, busy: false, error: '' },
  });
  assert.match(panel, /隐藏当前帧/);
  assert.doesNotMatch(panel, /bg-danger/);
  const danger = await renderSfc('components/common/Button.vue', { props: { variant: 'danger' } });
  assert.match(danger, /bg-danger-600 .*text-white/);
});

test('numeric steppers and FPS controls have separate pointer targets', async () => {
  const input = await renderSfc('components/common/Input.vue', { props: { type: 'number', modelValue: 3 } });
  assert.equal(input.match(/<button[^>]*\bsize-6\b/g)?.length, 2);
  const controls = await renderSfc('components/player/PlayerControls.vue');
  const fps = controls.match(/<button[^>]*播放帧率[^>]*>/g);
  assert.equal(fps.length, 2);
  for (const button of fps) assert.match(button, /\bsize-8\b/);
});

test('every processing step places the project directory before the navigation actions', async () => {
  for (const step of [1, 2, 3]) {
    const piniaState = { project: { currentProject: project }, process: { currentStep: step } };
    const html = await renderSfc('components/layout/StepNavigator.vue', { piniaState });
    const folderIndex = html.indexOf('data-test="step-open-project-folder"');
    assert.ok(folderIndex >= 0);
    assert.match(html, /aria-label="打开项目文件夹"/);
    const nextAction = step === 1 ? 'aria-label="下一步"' : 'aria-label="上一步"';
    assert.ok(folderIndex < html.indexOf(nextAction));
    const header = await renderSfc('components/layout/Header.vue', { route: '/editor', piniaState });
    assert.doesNotMatch(header, /aria-label="打开项目文件夹"/);
  }
});

test('project directory access remains disabled while processing', async () => {
  const html = await renderSfc('components/layout/StepNavigator.vue', {
    piniaState: { project: { currentProject: project }, process: { currentStep: 2, taskStatus: { status: 'running' } } },
  });
  const folder = html.match(/<button[^>]*data-test="step-open-project-folder"[^>]*>/)?.[0];
  assert.match(folder, /\sdisabled(?:\s|>|=)/);
  assert.match(folder, /处理中/);
});

test('icon buttons keep their accessible label and square size while showing loading state', async () => {
  const html = await renderSfc('components/common/Button.vue', {
    props: { iconOnly: true, tooltip: '保存设置', loading: true },
    slots: { default: () => 'Original icon' },
  });
  assert.match(html, /aria-label="保存设置"/);
  assert.match(html, /aria-busy="true"/);
  assert.match(html, /icon-button/);
  assert.match(html, /disabled/);
  assert.doesNotMatch(html, /Original icon/);
});

test('cloud processing blocks step and route changes but leaves the project folder available', async () => {
  const options = {
    route: '/editor',
    props: { cloudBusy: true },
    piniaState: { project: { currentProject: project }, process: { currentStep: 2 } },
  };
  const nav = await renderSfc('components/layout/StepNavigator.vue', options);
  const buttons = nav.match(/<button\b[^>]*>/g);
  assert.deepEqual(buttons.map(button => /\sdisabled\b/.test(button)), [true, false, true, false, true, true]);
  assert.match(buttons[3], /step-open-project-folder/);
  const header = await renderSfc('components/layout/Header.vue', options);
  for (const label of ['设置', '返回动画库']) {
    const button = header.match(/<button\b[^>]*>/g).find(tag => tag.includes(label));
    assert.match(button, /\sdisabled\b/);
    assert.match(button, /处理中/);
  }
});
