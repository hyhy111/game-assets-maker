<div align="center">

# Game Assets Maker

**视频 → 透明游戏动画，三步搞定。**

**Video → game-ready animation, in three steps.**

[![Latest release](https://img.shields.io/github/v/release/hyhy111/game-assets-maker?label=Download)](https://github.com/hyhy111/game-assets-maker/releases/latest) [![License: MIT](https://img.shields.io/github/license/hyhy111/game-assets-maker)](LICENSE) [![Platforms](https://img.shields.io/badge/platforms-Windows%20%7C%20macOS-ffbf5e)](https://github.com/hyhy111/game-assets-maker/releases/latest)

[下载 / Download](https://github.com/hyhy111/game-assets-maker/releases/latest) · [官网 / Website](https://forfunerai.com) · [GAM Skills](https://github.com/hyhy111/gam-skills) · [反馈 / Issues](https://github.com/hyhy111/game-assets-maker/issues)

[中文](#中文) · [English](#english)

</div>

![Game Assets Maker：绿底视频帧与透明动画帧同步播放 / Synchronized source and transparent animation frames](.github/media/workflow.gif)

*同一组真实动画帧，去背景前后同步播放，10 FPS 循环预览。 / The same animation frames before and after background removal, playing in sync at 10 FPS.*

---

## 中文

Game Assets Maker（GAM）是一款开源桌面工具，面向独立游戏开发者，将视频处理为透明 PNG 动画帧序列。已有视频可以直接开始；需要创作新角色或动作时，也可以使用内置的 AI 图片 / 视频生成。

**本地抽帧、去背景、对齐和裁剪免费，无需登录或购买积分。AI 生成按所选服务计费。**

[下载安装](#下载安装) · [使用说明](#使用说明) · [Agent 与 Godot](#agent-与-godot) · [常见问题](#常见问题) · [开发与部署](#开发与部署)

### 实际能做什么

- **视频变动画帧**：抽帧 → 去背景 → 后处理，逐步预览结果。
- **批量裁剪**：统一包围盒，或逐帧紧致裁剪并保存偏移 JSON。
- **细节修整**：描边、孤立像素清理、边缘优化、颜色替换；支持隐藏异常帧。
- **角色与动作管理**：按角色整理待机、行走、跳跃、攻击等动画，保存每步参数。
- **可选 AI 创作**：Seedream 图片生成与 Seedance 视频生成，支持 ForFuner AI 或自定义火山方舟、BytePlus ModelArk Key。
- **Agent 协作与 Godot 4**：通过 GAM Skills 编写提示词、操作客户端，并将帧序列、偏移和音效导入 Godot 4。

### 下载安装

普通用户下载安装包即可，**不需要安装 Python、Node.js 或克隆源码**。

前往 [最新 Release](https://github.com/hyhy111/game-assets-maker/releases/latest)，在 Assets 中选择对应系统的安装包；此入口会随正式版本更新。

| 系统 | 下载 | 安装方式 |
| --- | --- | --- |
| Windows x64 | [最新版 EXE 安装包](https://github.com/hyhy111/game-assets-maker/releases/latest) | 在 Assets 中下载 `windows-x64-Setup.exe` 结尾的文件并运行；缺少 WebView2 时按提示联网安装。 |
| macOS Apple Silicon（ARM64） | [最新版 DMG 安装包](https://github.com/hyhy111/game-assets-maker/releases/latest) | 在 Assets 中下载 `macos-arm64.dmg` 结尾的文件，打开后将应用拖入 Applications。 |

目前未提供 Intel Mac 或 Linux 安装包。macOS 包尚未签名或公证；若系统阻止打开，请按包内安装说明，在“系统设置 → 隐私与安全性”中选择“仍要打开”。校验文件 `.sha256` 见 [Release 附件](https://github.com/hyhy111/game-assets-maker/releases/latest)。

### 使用说明

#### 1. 准备素材

打开 GAM，在动画库创建角色 / 动作项目并导入视频。建议第一次先用一段短动作，走通流程后再批量制作。

**去背流程支持以任意单一底色为主的背景，并容忍轻微不均匀。** 背景颜色从原始帧边缘自动采样；角色用色应与背景明显区分，相近颜色仍可能被误删。先检查素材背景、角色轮廓和动作完整性。

没有视频时，可先在“图片生成”准备角色图，再在“视频生成”中以角色图为首帧生成动作视频；AI 配置见下方说明。

在「AI 创作 → 原始素材」点击「导入本地素材」，可以一次选择多份图片或视频。文件分别复制到设定的缓存目录下的 `local-images` 和 `local-videos`，与生成结果一起显示。打开本地视频详情可创建逐帧动画，视频会复制进项目。可以把本地图片卡片拖到视频的首帧或尾帧，也可以打开图片详情编辑和恢复原图。支持 PNG、JPEG、WebP、GIF、BMP、MP4、MOV、WebM，视频预览取决于系统 WebView 支持的编解码器。

**共用缓存目录时，切换账号、切换地区或退出登录后，仍能看到已下载到本机的生成图片和视频。** 其他账号的成品标为「已下载」，可以预览、用作参考图或创建动画项目。请切回原账号管理生成任务或删除成品。账号、会员和积分仍按地区与账号分别管理。

#### 2. 三步处理

| 步骤 | 怎么操作 | 重点检查 |
| --- | --- | --- |
| **01 帧提取** | 选择起止帧、帧提取间隔，点击“开始提取”。 | 起势和收招是否完整，循环是否顺畅。 |
| **02 抠图** | Windows 可选择 U²-Net 或 BiRefNet Lite FP16（默认）；macOS 可选择 U²-Net 或 BiRefNet（Comfy-Org/MPS）。首次使用时按提示下载所选权重。U²-Net 仅显示 Alpha Matting 参数，BiRefNet 仅显示边缘去色参数。 | 头发、武器、细线和半透明边缘。 |
| **03 后处理** | 按需启用挖孔、缩减边缘和帧对齐。 | 轮廓细节、跳跃高度和有意位移。 |

Windows 会在步骤 02 检测 NVIDIA 显卡与驱动。兼容当前 CUDA 组件且抠图模型就绪时，可以下载并启用 cuda加速。准备期间可用 CPU 抠图，验证通过后下一批优先使用 GPU。模型大小、来源、续传和错误反馈见 [模型说明](MODELS.md)。

每步完成后先播放检查。步骤 02 / 03 可隐藏异常帧，也可恢复；重新抽帧会使下游旧处理结果失效。模型就绪后，本地处理可以离线进行。重新去背整批成功后会替换当前结果，并清除步骤 03 的结果和手修。

云端 AI 抠图完成后，如果只有某一帧效果不好，在步骤 02 选中要修改的历史版本，暂停在该帧，点击「重新抠当前帧」。只提交并计费这一帧，成功后自动切换到新版本，其他帧沿用原抠图结果。可以切回旧版本对比。新版本需要重新执行步骤 03。

抽帧间隔大于 1 时，点击时间轴上的抽帧刻度，可在主画布预览相邻源帧。用 ← / → 切换，“对照当前帧”可来回比较。确认替换后，新帧会用于播放和下一次提取；取消或按 Esc 可退出预览。

三个步骤的预览按钮会在悬停或键盘聚焦时显示快捷键：↑ / ↓ 缩放、← / → 切帧、空格播放或暂停、R 居中并适配预览、V 进入移动画布模式。移动模式下可左键拖动，中键拖动始终可用。

步骤 02 完成后，切换到步骤 03 页面即可点击 **预览右下角的魔棒或橡皮擦**，自动暂停并在当前预览中修整，无需先运行步骤 03；工具参数与操作按钮同排显示在画布上方，按钮靠右，预览窗内显示简要操作提示。魔棒点击选区、Shift 点击追加、Delete 删除；橡皮擦用左键拖动擦除。滚轮缩放、中键拖动画布，空格仍控制播放。保留当前预览背景、缩放和平移，背景仍可切换。点击“保存当前帧”后标记为已完成处理，动画卡片的第三个状态图标变绿，并保持工具选中，撤销记录以此次保存为起点；切回浏览工具保留未保存修改。播放、切帧、切步骤或离开页面前，未保存修改会提示保存、放弃或留在当前帧。没有选区时，按 Esc 可退出工具并放弃未保存的修改。手修只影响当前帧。两次批处理之间可以多次修整同一帧或不同帧，每轮都从各帧的最新保存结果继续。W / E / V 分别切换魔棒、橡皮擦和移动工具；选中魔棒或橡皮擦时，⌘S / Ctrl+S 保存当前帧；+ / - 调整当前工具的颜色容差或橡皮擦大小。橡皮擦默认大小 3px、羽化 1px；魔棒删除会完全清除选区，并向选区外侧羽化；羽化为 0 时仅清除选区。工具栏的“恢复批处理版本”会恢复当前帧在最近一次批处理完成时的画面。首次批处理前以步骤 02 结果为基准。恢复可撤销，点击保存才写入结果。旧备份无法确认基准时，完成一次步骤 03 批处理即可建立新的恢复点。

“开始批处理”会在当前结果上依次执行已开启的挖孔、缩减边缘和帧对齐。整批成功后替换当前结果，取消或失败时保留当前结果。重复执行同一操作可能累积效果。左侧的“还原本次修改”会撤销最近一次批处理，恢复该轮开始前的帧序列，包括当时已保存的手修。“重置为初始状态”将当前动作的所有帧恢复到步骤 02 的去背结果。两项操作均需确认。

#### 3. 裁剪与导出

在动画库中勾选同一角色的动作，选好「统一尺寸」或「极致裁剪 + Offset」，点击「裁剪导出」。

- **统一调色后导出**：从生成视频时使用的首帧图或可见的动作序列帧中选一张参考图。可预览首帧图、拖动分隔线对比效果、调整强度。取消勾选某个动作会保留其原色并一起导出。非透明参考图按纯色背景处理，复杂背景可能影响取色。整个过程在本地完成。
- **直接裁剪导出**：保留原始颜色。

两条路径都使用之前选好的裁剪方式。导出完成后可打开目录，或复制结果页的 Agent 指令导入 Godot 4。

- **统一包围盒**：各帧使用相同画布尺寸，便于直接播放帧序列。
- **逐帧紧致裁剪**：缩小每帧透明边缘，同时保存 `_frame_data.json`；导入引擎时应保留偏移，避免角色抖动。

完成后从结果页打开输出目录，取得 PNG 帧序列及相关 JSON。两种裁剪方式都会把每个动作的步骤 02/03 预览帧率写入 `_animation.json`。导入时保留此文件，有音效时一并保留 `_audio_timeline.json` 与音频文件。Godot 4 导入可使用下方的 `gam-export` Skill；其他引擎需自行配置帧序列与偏移。

#### 可选：配置 AI 生成

| 方式 | 准备 | 费用来源 |
| --- | --- | --- |
| **ForFuner AI** | 在 GAM 注册并登录，在生成页面选择 ForFuner AI。 | 平台积分；提交前查看当前预计消耗。 |
| **自定义 Key** | 开通模型后，在 GAM 设置中选择「火山方舟（国内版）」或「BytePlus ModelArk（国际版）」，填写并保存对应的 Key。 | 所选服务商的账户，以其用量和账单为准。 |

使用国际版时，请在 BytePlus [亚太区（柔佛）](https://ai.byteplus.com/ark/region:ap-southeast-1/apiKey)开通模型并创建 Key。两家服务商的 Key 分开保存在本机，已有火山方舟 Key 继续有效。切换服务商并保存后，自定义 Key 的图片生成、视频生成和云端抠图使用所选服务商，已提交的视频仍在原服务商查询和取消。

两种方式分别鉴权和结算。仅做本地处理无需配置；Key 连接检查通过不代表每个模型都已开通。模型、规格和费用以当前生成页面及服务方信息为准。

忘记 ForFuner AI 密码时，可在登录页点击「忘记密码？」，通过邮箱验证码重置。

### Agent 与 Godot

[GAM Skills](https://github.com/hyhy111/gam-skills) 可帮助 Agent 编写提示词、操作客户端、处理素材，并将动画导入 Godot 4。安装工具需要 Node.js/npm。按所用 Agent 选择安装命令。

```bash
# Codex
npx skills add hyhy111/gam-skills -g -a codex --skill "*"

# Claude Code
npx skills add hyhy111/gam-skills -g -a claude-code --skill "*"

# 自动检测并选择其他 Agent
npx skills add hyhy111/gam-skills -g --skill "*"
```

| Skill | 用途 |
| --- | --- |
| `gam-pic-prompt` | 编写角色图片提示词，明确视角与画风。 |
| `gam-video-prompt` | 根据角色图编写待机、行走、攻击等动作提示词。 |
| `gam-workflow` | 按目标执行已授权的制作步骤，交付角色图、透明动画帧或 Godot 动画。 |
| `gam-color-calibration` | 通过 gam-cli 调用 GAM，按参考帧预览、统一动作颜色并裁剪导出。 |
| `gam-layer-decomposition` | 按授权进行云端 AI 抠图，或在本地将已有图层复位到原始画布。 |
| `gam-guide` | 按当前进度逐步指导制作，解答功能、参数和账号配置问题。 |
| `gam-cli` | 通过 `gam-agent` 填写草稿、查询任务和操作客户端。 |
| `gam-export` | 将 PNG 动画帧、裁剪偏移和音效导入 Godot 4。 |

也可以在 GAM「设置 → GAM Skills 安装」中选择工具并一键安装，需要 Node.js 22.20 或更新版本及 npm。通过 `npx skills` 安装后，可选择对应工具并点击「检查更新」。有新版本时点击「更新」即可。启动时检测到更新，首页的 Skills 入口会显示黄色小角标，点击可进入对应工具的安装设置。手动复制、Git 克隆或其他工具管理的同名 Skills 请通过原安装方式维护。

安装后可直接描述需求，例如“用 gam-pic-prompt，帮我写一个侧视剑士的图片提示词”，或“用 gam-export，把这个素材目录导入我的 Godot 4 项目”。

操作客户端前请先安装并打开 GAM，并允许 Agent 访问本地文件和执行命令。安装包自带 `gam-agent`，固定入口见 [开发与打包](DEVELOPMENT.md#打包发行)。`gam-export` 另需 Python 3.10+，仅依赖标准库。`gam-color-calibration` 使用支持 `batch-trim --list-references` 的 GAM 和已有透明帧的项目。导出时提供素材目录和 Godot 4 项目目录。本地素材处理无需登录，在线 AI 生成使用客户端中的账号或自定义 Key 配置。更多 Agent 的安装选项见 [Skills CLI 支持列表](https://github.com/vercel-labs/skills#supported-agents)。

要通过 CLI 生成，在运行中的 GAM 选择 ForFuner AI 或自定义 API Key，并在设置中开启「允许 CLI 提交 AI 生成任务」。用 `gam-agent generation image --request-json 请求.json` 提交图片，或用 `gam-agent generation video --request-json 请求.json` 提交视频。ForFuner AI 使用客户端已登录的账号。

### 常见问题

**必须使用 AI 或登录吗？** 不需要。已有视频可直接进入本地流程，下载好背景模型后可离线处理。

**项目和模型存在哪里？** 安装版默认使用用户目录 `~/.gam`（Windows 为 `%USERPROFILE%\.gam`）；项目和 AI 缓存目录可在设置中调整。更新前退出应用，再覆盖安装。

**能直接导出 Godot 场景吗？** 通过独立的 `gam-export` Skill 导入 Godot 4。它读取 GAM 的裁剪结果、逐帧偏移与音效，并生成资源和预览场景；这一步需要 Agent 与 Godot 项目目录。

**去背后有残绿、缺边或动画抖动？** 先检查源素材是否为单色背景、主体用色是否与背景分离，再检查背景色容差、去背景参数和对齐开关。逐帧裁剪结果导入引擎时应应用偏移，不能只加载 PNG。

重命名、默认模型和更新提示的详细行为见 [使用参考](USAGE.md)。模型下载与路径见 [MODELS.md](MODELS.md)。遇到问题请到 [Issues](https://github.com/hyhy111/game-assets-maker/issues) 提供应用版本、系统 / 架构、操作步骤与脱敏截图。

### 开发与部署

源码开发、测试、模型准备、CLI、安装包构建和 Skills 子模块维护见 [DEVELOPMENT.md](DEVELOPMENT.md#中文)，贡献规范见 [CONTRIBUTING.md](CONTRIBUTING.md)。

---

## English

Game Assets Maker (GAM) is an open-source desktop tool for indie game developers. Turn videos into transparent PNG animation frames, or create new characters and motion with the optional built-in AI image / video generation.

**Local extraction, background removal, alignment, and trimming are free and require no login or credits. AI generation is billed by the selected service.**

[Download](#download) · [Usage](#usage) · [Agents and Godot](#agents-and-godot) · [FAQ](#faq) · [Development](#development)

### What you can make

- **Video to animation frames**: extract → remove backgrounds → post-process, with previews at each step.
- **Batch trim**: use a shared bounding box, or tight per-frame crops with offset JSON.
- **Clean up details**: outlines, isolated-pixel cleanup, edge optimization, color replacement, and reversible frame hiding.
- **Organize characters and actions**: keep idle, walk, jump, and attack animations together with per-step settings.
- **Optional AI creation**: Seedream images and Seedance videos, using ForFuner AI or your own Volcengine Ark or BytePlus ModelArk key.
- **Agents and Godot 4**: use GAM Skills for prompting, client control, and importing frames, offsets, and audio into Godot 4.

### Download

Install the desktop app. **No Python, Node.js, or source checkout is needed for normal use.**

Open the [latest release](https://github.com/hyhy111/game-assets-maker/releases/latest) and choose the installer for your platform under Assets. This link follows new stable releases.

| Platform | Download | Installation |
| --- | --- | --- |
| Windows x64 | [Latest EXE installer](https://github.com/hyhy111/game-assets-maker/releases/latest) | Under Assets, download the file ending in `windows-x64-Setup.exe` and run it; install WebView2 online if prompted. |
| macOS Apple Silicon (ARM64) | [Latest DMG installer](https://github.com/hyhy111/game-assets-maker/releases/latest) | Under Assets, download the file ending in `macos-arm64.dmg`, open it and drag the app into Applications. |

Intel Mac and Linux installers are not currently provided. The macOS package is unsigned and not notarized; if blocked, follow the included instructions in System Settings → Privacy & Security → Open Anyway. SHA-256 checksum files are available in the [release assets](https://github.com/hyhy111/game-assets-maker/releases/latest).

### Usage

#### 1. Prepare a video

Open GAM, create a character / action project in the animation library, and import a video. Start with one short action before processing a larger set.

**The workflow supports any single background color with slight unevenness.** Background colors are sampled automatically from original-frame edges; subject colors must remain distinct to avoid accidental removal. Check the source silhouette and motion first.

If you need source material, create a character in Image Generation, then use that image as the first frame in Video Generation. See the AI setup options below.

In AI Creation, choose **Import local media** under Source Media to select multiple files. GAM copies the files to `local-images` or `local-videos` in the configured cache directory and shows them alongside generated results. Open a local video to create a frame animation with its own copy of the video. Drag a local image card onto the first or last video frame, or open the image details to edit and restore the original. The picker supports PNG, JPEG, WebP, GIF, BMP, MP4, MOV and WebM. Video playback depends on the system WebView's codec support.

**Anyone using the same cache directory can see downloaded images and videos, even after signing out or switching regions.** Results from other accounts appear as **Downloaded**. You can preview them, reuse images as references, and create animation projects from videos. Switch back to the original account to manage the generation task or delete its output. Accounts, memberships, and credits remain separate by account and region.

#### 2. Process in three steps

| Step | Action | Check |
| --- | --- | --- |
| **01 Extract frames** | Choose the start, end, and extraction interval, then start extraction. | Complete motion and a clean loop. |
| **02 Remove background** | Choose U²-Net or BiRefNet Lite FP16 on Windows, or U²-Net or BiRefNet (Comfy-Org) on macOS. Download the weights on first use. U²-Net shows Alpha Matting controls and BiRefNet shows edge-defringe controls. | Hair, weapons, thin lines, and soft edges. |
| **03 Post-process** | Enable hole punching, edge shrink, and frame alignment as needed. | Outline detail, jump height, and intentional movement. |

Play the result after each step. You can hide and restore unwanted frames in steps 02 / 03. Re-extracting frames invalidates older downstream results. Once the model is ready, local processing works offline. A successful background removal run replaces the current result and clears Step 03 results and manual edits.

After a cloud AI cutout, select a version in Step 02, pause on the frame you want to fix, and click **Redo current frame**. Only that frame is submitted and billed. The app opens a new version with the other cutouts unchanged. You can switch back to compare versions. Run Step 03 again for the new version.

When the extraction interval is greater than 1, click an extraction tick to preview neighboring source frames on the main canvas. Use ← / → to browse and **Compare current frame** to switch between the candidate and the current selection. Confirm the replacement to use it for playback and the next extraction, or cancel with Esc.

Across all three steps, preview buttons show shortcuts on hover or keyboard focus: ↑ / ↓ to zoom, ← / → to change frames, Space to play or pause, R to center and fit, and V to enter pan mode. Left-drag pans in pan mode, while middle-drag remains available in every tool.

After Step 02, switch to the Step 03 page and choose the **magic wand or eraser at the preview’s bottom right** to pause and retouch the current frame in place, without first running Step 03. Tool settings and right-aligned buttons share a row above the canvas. Brief instructions appear inside the preview. Click to select, Shift-click to add, and Delete to remove; left-drag to erase. Scroll to zoom, middle-drag to pan, and use Space for playback. The preview keeps its background, zoom and pan; background switching remains available. Saving marks processing complete, turns the animation card’s third status icon green, keeps the tool selected and starts a new undo history. Browse mode keeps unsaved edits. Before playback, frame/step navigation or leaving the page, choose to save, discard or stay. With no selection active, Esc exits the tool and discards unsaved changes. Manual edits apply to the current frame. You can edit a frame multiple times and edit different frames between batches. Each batch starts with the latest saved frames. W / E / V select the wand, eraser and pan tools; Cmd+S / Ctrl+S save the current frame while the wand or eraser is selected; + / - adjust the active tool’s color tolerance or eraser size. The eraser defaults to 3px with 1px feathering. Wand deletion fully clears the selection and feathers outward into neighboring pixels; with feathering set to 0, only selected pixels are cleared. Restore Batch Version restores the current frame to the last completed batch, or to Step 02 before the first batch. You can undo the restore. Save to apply it to the output. When older backups cannot establish a baseline, completing a Step 03 batch creates a new restore point.

Click Start Batch Processing to apply the enabled tools in order: hole punching, edge shrink, then alignment. Each successful batch replaces the current results. Failure or cancellation preserves the current results. Repeating a tool can compound its effect. Undo Changes restores the frames from before the last batch, including edits you had saved at the time. Reset All Edits returns all frames in the current action to Step 02. Both sidebar actions ask for confirmation.

#### 3. Trim and export

In the animation library, select actions for one character, choose a crop mode, and click Trim & Export.

- **Match colors and export** uses one video input image or visible animation frame as the reference. Preview the inputs, drag the divider to compare, and adjust the strength. Unchecked actions are still exported with their original colors. Opaque references are assumed to have a solid background. Complex backgrounds can affect sampling. Processing runs locally.
- **Trim and export directly** keeps the original colors.

Both paths use the selected crop mode. Open the output directory or copy the Agent prompt from the results to import into Godot 4.

- **Shared bounding box**: all frames keep the same canvas size for straightforward sequence playback.
- **Tight per-frame crops**: save space and retain offsets in `_frame_data.json`; apply them in your engine to prevent jitter.

Open the output directory from the results to get the PNG sequence and related JSON. Both crop modes save each action’s Step 02/03 preview frame rate in `_animation.json`. Keep that file along with `_audio_timeline.json` and audio files when present. Use the `gam-export` Skill below for Godot 4. Configure frame sequences and offsets yourself in other engines.

#### Optional: AI setup

| Source | Setup | Billing |
| --- | --- | --- |
| **ForFuner AI** | Register and sign in inside GAM, then select ForFuner AI on the generation page. | Platform credits; review the current estimate before submitting. |
| **Custom key** | Enable the models, then select **Volcengine Ark (Mainland China)** or **BytePlus ModelArk (International)** in GAM settings and save the corresponding API key. | Your account with the selected provider. |

For BytePlus, enable the models and create a key in [Asia Pacific (Johor)](https://ai.byteplus.com/ark/region:ap-southeast-1/apiKey). GAM stores each provider's key separately on your device and keeps existing Volcengine keys. Once saved, your selection applies to new custom-key images, videos and cloud cutouts. GAM checks and cancels existing video tasks with their original provider.

The two sources have separate authentication and billing. Neither is required for local processing. A successful key check does not prove access to every model. Available models, options, and costs follow the current generation page and provider information.

If you forget your ForFuner AI password, choose **Forgot password?** on the sign-in page and reset it with an email verification code.

### Agents and Godot

[GAM Skills](https://github.com/hyhy111/gam-skills) help agents write prompts, control the desktop app, process assets, and export animations to Godot 4. The installer requires Node.js/npm. Choose the command for your agent.

```bash
# Codex
npx skills add hyhy111/gam-skills -g -a codex --skill "*"

# Claude Code
npx skills add hyhy111/gam-skills -g -a claude-code --skill "*"

# Detect and choose another agent
npx skills add hyhy111/gam-skills -g --skill "*"
```

| Skill | Purpose |
| --- | --- |
| `gam-pic-prompt` | Write character image prompts with a clear viewpoint and art style. |
| `gam-video-prompt` | Write idle, walk, attack, and other motion prompts from a character image. |
| `gam-workflow` | Follow the requested goal through authorized steps to deliver character images, transparent frames, or Godot animations. |
| `gam-color-calibration` | Use gam-cli to preview color matching across actions and export cropped frames in GAM. |
| `gam-layer-decomposition` | Run cloud AI cutouts with approval or restore existing layers to the original canvas locally. |
| `gam-guide` | Follow production step by step and look up features, parameters, and account setup. |
| `gam-cli` | Use `gam-agent` to fill drafts, query tasks, and control the desktop app. |
| `gam-export` | Import PNG animation frames, trim offsets, and audio into Godot 4. |

You can also select an agent and install from **Settings → Install GAM Skills** in GAM, with Node.js 22.20 or later and npm available. For GAM Skills installed with `npx skills`, select the agent and click **Check for updates**. Click **Update** when a newer version is available. If GAM finds an update at startup, a yellow badge appears on the home-page Skills link, which opens the matching agent's installation settings. Maintain manually copied, Git-cloned, or externally managed Skills through their original installer.

After installation, describe your request, for example: “Use gam-pic-prompt to write an image prompt for a side-view swordsman,” or “Use gam-export to import this asset directory into my Godot 4 project.”

Install and open GAM before controlling the client, and allow your agent to access local files and execute commands. The app bundles `gam-agent`; see [Packaging](DEVELOPMENT.md#packaging) for its stable entry paths. `gam-export` also requires Python 3.10+ and uses only the standard library. `gam-color-calibration` uses GAM with `batch-trim --list-references` and existing project frames. Provide the asset directory and Godot 4 project directory when exporting. Local processing needs no login; online AI generation uses the account or custom key configured in the client. See the [Skills CLI supported agents](https://github.com/vercel-labs/skills#supported-agents) for other installation options.

For CLI generation, select ForFuner AI or a custom API key in the running app and enable **Allow CLI to submit AI generation tasks** in Settings. Use `gam-agent generation image --request-json request.json` for images or `gam-agent generation video --request-json request.json` for videos. ForFuner AI uses the current desktop sign-in.

### FAQ

**Do I need AI or an account?** No. Process an existing video locally; download the background-removal model once to work offline.

**Where is my data?** Installed builds default to `~/.gam` (`%USERPROFILE%\.gam` on Windows). Project and AI cache directories can be changed in settings. Quit the app before installing an update.

**Can I export a Godot scene?** The separate `gam-export` Skill imports trim results, frame offsets, and audio into Godot 4, creating resources and a preview scene. It requires an agent and a Godot project directory.

**Green residue, missing edges, or jitter?** Check the solid background, separation from subject colors, background color tolerance, removal parameters, and alignment options. Apply the saved offsets when importing tight per-frame crops.

See [Usage reference](USAGE.md#english) for renaming, default models, and update behavior, or [MODELS.md](MODELS.md) for model downloads and paths. Report problems in [Issues](https://github.com/hyhy111/game-assets-maker/issues) with the app version, OS / architecture, reproduction steps, and redacted screenshots.

### Development

See [DEVELOPMENT.md](DEVELOPMENT.md#english) for source setup, tests, model preparation, CLI details, installer builds, and Skills submodule maintenance. Read [CONTRIBUTING.md](CONTRIBUTING.md) before contributing.

---

[MIT](LICENSE) © ForFuner
