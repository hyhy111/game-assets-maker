<div align="center">
<a name="readme-top"></a>

# <img src="frontend/src/assets/logo-2.png" width="38" alt=""> Game Assets Maker

[English](README.md) · **简体中文**

**三步把视频变成透明 PNG 动画帧。**

[![最新版本](https://img.shields.io/github/v/release/hyhy111/game-assets-maker?label=release&color=f6b44b&labelColor=242933)](https://github.com/hyhy111/game-assets-maker/releases/latest)
[![Windows x64 · macOS ARM64](https://img.shields.io/badge/Windows_x64-macOS_ARM64-57667b?labelColor=242933)](#下载安装)
[![GitHub Stars](https://img.shields.io/github/stars/hyhy111/game-assets-maker?style=flat&color=f6b44b&labelColor=242933)](#star-趋势)
[![MIT](https://img.shields.io/badge/license-MIT-57667b?labelColor=242933)](LICENSE)

[**下载**](#下载安装) · [上手](#使用说明) · [Agent 与 Godot](#agent-与-godot) · [更新日志](CHANGELOG.md) · [官网](https://forfunerai.com)

</div>

![同一段骑士动画的绿幕原片和透明 PNG 帧以 10 FPS 同步播放](.github/media/workflow.gif)

Game Assets Maker（GAM）是一款面向独立游戏开发者的开源桌面工具。你可以按角色管理待机、行走、攻击等动作，逐帧修整细节，再把整套动画一起导出。

**本地处理免费。** 抽帧、去背景、对齐和裁剪都无需登录或购买积分。下载好模型后即可离线使用。[AI 生成和云端抠图](#可选的-ai-工具)按所选服务计费。

## 下载安装

打开[最新正式版](https://github.com/hyhy111/game-assets-maker/releases/latest)，在 **Assets** 中选择对应的安装包。桌面版自带运行环境，无需安装 Python、Node.js 或克隆源码。

| 系统 | 安装包 | 安装方式 |
| --- | --- | --- |
| **Windows x64** | [EXE 安装包](https://github.com/hyhy111/game-assets-maker/releases/latest) | 运行以 `windows-x64-Setup.exe` 结尾的文件。缺少 WebView2 时按提示联网安装。 |
| **macOS · Apple Silicon** | [DMG 镜像](https://github.com/hyhy111/game-assets-maker/releases/latest) | 打开以 `macos-arm64.dmg` 结尾的文件，将 GAM 拖入「应用程序」。 |

发布页提供 `.sha256` 校验文件。macOS 安装包尚未签名或公证。如果系统阻止打开，请按包内说明，在「系统设置 → 隐私与安全性」中选择「仍要打开」。目前仅提供上述两个平台的安装包。

## 使用说明

第一次建议选一段简短的动作，比如一个行走循环。在动画库中创建角色和动作，导入视频。背景尽量用与角色反差明显的单一颜色，允许轻微不均匀。GAM 会从原始帧边缘自动采样背景色，服装、武器等部位如果颜色过于接近背景，可能被一起抠除。

| 步骤 | 怎么操作 | 重点检查 |
| --- | --- | --- |
| **01 · 帧提取** | 设置起止帧和抽帧间隔，提取后播放预览。 | 起势、收招是否完整，循环是否顺畅。 |
| **02 · 抠图** | 选择模型，首次使用时按提示下载权重，再开始抠图。 | 头发、武器、细线和半透明边缘是否保留。 |
| **03 · 后处理** | 按需启用挖孔、缩减边缘和帧对齐，用魔棒或橡皮擦逐帧修整。 | 轮廓是否清晰，对齐后是否保留跳跃高度和有意的位移。 |

<details>
<summary><strong>批量导入视频与复用已下载的素材</strong></summary>

在「AI 创作 → 原始素材」点击「导入本地素材」，可以一次选择多份文件。GAM 会将文件复制到缓存目录下的 `local-images` 或 `local-videos`。打开视频详情可创建逐帧动画，视频会复制进项目。图片可以拖到视频的首帧或尾帧，也可以在详情页编辑或恢复原图。

支持 PNG、JPEG、WebP、GIF、BMP、MP4、MOV 和 WebM。视频播放取决于系统 WebView 支持的编解码器。

**共用缓存目录的人可以看到本机已下载的图片和视频**，切换账号、切换地区或退出登录后也能看到。其他账号的成品标为「已下载」，可预览、用作参考图或创建动画项目。管理生成任务或删除成品时，请切回原账号。账号、会员和积分仍按地区与账号分别管理。

</details>

<details>
<summary><strong>选择抠图模型、启用 CUDA 或重新抠单帧</strong></summary>

- **Windows** 默认使用 BiRefNet Lite FP16，也可选择 U²-Net。步骤 02 会检测 NVIDIA 显卡和驱动。兼容且抠图模型就绪时，可下载 CUDA 加速组件。准备期间仍可用 CPU 抠图，验证通过后下一批优先使用 GPU。
- **macOS** 可选 BiRefNet（Comfy-Org/MPS）或 U²-Net。U²-Net 提供 Alpha Matting 参数，BiRefNet 提供边缘去色参数。下载、存储位置和故障排查见[模型说明](MODELS.md)。
- **云端 AI 抠图**支持单帧重抠。在步骤 02 选中要修改的历史版本，暂停在目标帧，点击「重新抠当前帧」。只提交和计费这一帧。新版本沿用其余帧，可切回旧版本对比。新版本需要重新执行步骤 03。

步骤 02 和 03 都能隐藏或恢复异常帧。重新抽帧会使后续旧结果失效。整批重新抠图成功后，会替换当前结果并清除步骤 03 的处理结果和手修。

</details>

<details>
<summary><strong>挑选源帧、快捷键、逐帧手修与撤销</strong></summary>

抽帧间隔大于 1 时，点击时间轴上的抽帧刻度即可浏览相邻源帧。用方向键切换，点击「对照当前帧」比较候选帧和原选择。确认后，新帧会用于播放和下一次提取。按 <kbd>Esc</kbd> 取消。

完成步骤 02 后进入步骤 03，点击预览右下角的魔棒或橡皮擦即可手修，无需先运行批处理。预览会自动暂停并保留背景、缩放和平移位置。工具参数在画布上方调整。

| 操作 | 快捷键或手势 |
| --- | --- |
| 播放或暂停 · 逐帧切换 | <kbd>空格</kbd> · <kbd>←</kbd> <kbd>→</kbd> |
| 缩放 · 居中并适配 | 滚轮或 <kbd>↑</kbd> <kbd>↓</kbd> · <kbd>R</kbd> |
| 移动画布 | 中键拖动，或按 <kbd>V</kbd> 后左键拖动 |
| 选取颜色 · 追加选区 · 清除选中像素 | <kbd>W</kbd> 后点击 · 按住 <kbd>Shift</kbd> 点击 · <kbd>Delete</kbd> |
| 擦除 · 调整颜色容差或橡皮擦大小 | <kbd>E</kbd> 后拖动 · <kbd>+</kbd> <kbd>−</kbd> |
| 使用魔棒或橡皮擦时保存当前帧 | <kbd>Ctrl</kbd> + <kbd>S</kbd> 或 <kbd>⌘</kbd> + <kbd>S</kbd> |

橡皮擦默认大小 3 px、羽化 1 px。魔棒删除时会完全清除选区，并向外侧羽化。羽化设为零时只清除选中像素。

保存只影响当前帧。动画卡片的第三个状态图标变绿，工具保持选中，撤销记录从此次保存重新开始。切回浏览模式会保留未保存的修改。播放、切帧、切步骤或离开页面前，可选择保存、放弃或留在当前帧。没有选区时，按 <kbd>Esc</kbd> 会退出工具并放弃未保存的修改。

「开始批处理」从各帧的最新保存结果继续，按挖孔、缩减边缘、对齐的顺序执行已启用的工具。重复操作可能累积效果。失败或取消时保留原有结果。

- **恢复批处理版本**只恢复当前帧，以最近一次批处理为准。首次批处理前使用步骤 02 结果。恢复可撤销，保存后才写入结果。旧备份无法确认基准时，完成一轮批处理即可建立恢复点。
- **还原本次修改**将整个动作恢复到最近一轮批处理开始前的状态，包括当时已保存的手修。
- **重置为初始状态**将这个动作的所有帧恢复到步骤 02 的抠图结果。

</details>

### 裁剪与导出

在动画库中勾选同一角色的动作，选好裁剪方式后点击「裁剪导出」。

| 裁剪方式 | 适合场景 | 需要保留的文件 |
| --- | --- | --- |
| **统一包围盒** | 在固定尺寸画布上直接播放 | PNG 帧序列和 `_animation.json` |
| **逐帧紧致裁剪** | 减少每帧周围的透明留白 | 除上述文件外，保留 `_frame_data.json` 并在引擎中应用偏移，避免抖动。 |

选择「直接裁剪导出」可保留原色。要让行走和攻击动作的配色更一致，可选「统一调色后导出」。用生成视频时的首帧图或可见的动画帧作参考，拖动分隔线比较效果并调整强度。取消勾选的动作保留原色并一起导出。调色在本地完成。使用不透明参考图时，纯色背景的取色效果更稳定。

两种裁剪方式都会把各动作的预览帧率写入 `_animation.json`。有音效时请一并保留 `_audio_timeline.json` 和音频文件。导出完成后可以打开目录，也可以从结果页复制 [Godot 4 导入指令](#agent-与-godot)。

## 可选的 AI 工具

在「图片生成」用 **Seedream** 准备角色图，再把它作为 **Seedance** 视频的首帧生成动作。也可以直接使用自己的角色图。

<details>
<summary><strong>配置 ForFuner AI 或自定义 API Key</strong></summary>

| 来源 | 准备工作 | 费用 |
| --- | --- | --- |
| **ForFuner AI** | 在 GAM 注册并登录，在生成页面选择 ForFuner AI。 | 使用平台积分，提交前查看预计消耗。 |
| **自定义 API Key** | 开通模型后，在设置中选择火山方舟（国内版）或 BytePlus ModelArk（国际版），保存对应的 Key。 | 由所选服务商按用量结算。 |

使用 BytePlus 时，请在[亚太区（柔佛）](https://ai.byteplus.com/ark/region:ap-southeast-1/apiKey)开通模型并创建 Key。两家服务商的 Key 分开保存在本机，已有火山方舟 Key 继续有效。切换服务商并保存后，新提交的图片、视频和云端抠图任务使用所选服务商。已提交的视频仍在原服务商查询和取消。

Key 连接检查通过后，还需确认所选模型已开通，规格和价格以当前生成页面及服务商为准。忘记 ForFuner AI 密码时，可在登录页点击「忘记密码？」并通过邮箱验证码重置。

</details>

## Agent 与 Godot

[GAM Skills](https://github.com/hyhy111/gam-skills) 可以帮助 Agent 编写提示词、填写草稿、处理素材，并将动画导入 Godot 4。在 GAM「设置 → GAM Skills 安装」中选择工具即可安装，需要 Node.js 22.20 或更新版本及 npm。

> 把导出目录和 Godot 项目目录发给 Agent，再告诉它「用 `gam-export` 把这套行走动画导入我的 Godot 4 项目，保留逐帧偏移和音效。」

<details>
<summary><strong>通过命令行安装与选择 Skill</strong></summary>

```bash
# Codex
npx skills add hyhy111/gam-skills -g -a codex --skill "*"

# Claude Code
npx skills add hyhy111/gam-skills -g -a claude-code --skill "*"

# 自动检测已安装的 Agent
npx skills add hyhy111/gam-skills -g --skill "*"
```

| Skill | 用途 |
| --- | --- |
| `gam-install` | 在 Windows x64 或 Apple Silicon Mac 上安装或升级 GAM。 |
| `gam-pic-prompt` | 编写角色图片提示词，明确视角与画风。 |
| `gam-video-prompt` | 根据角色图编写待机、行走、跳跃、攻击等动作提示词。 |
| `gam-workflow` | 按授权完成素材制作流程。 |
| `gam-cli` | 通过 `gam-agent` 填写草稿、查询任务和操作客户端。 |
| `gam-color-calibration` | 按参考帧预览并统一动作颜色，裁剪导出。 |
| `gam-layer-decomposition` | 按授权进行云端抠图，或在本地将已有图层复位到原始画布。 |
| `gam-export` | 将 PNG 动画帧、偏移和音效导入 Godot 4。 |
| `gam-guide` | 指导下一步操作，解答功能、参数和账号问题。 |

通过 `npx skills` 安装后，可在设置中点击「检查更新」。有可用更新时，首页的 Skills 入口会显示黄色角标。手动安装的 Skill 请沿用原安装方式维护。更多工具见[支持的 Agent 列表](https://github.com/vercel-labs/skills#supported-agents)。

请先安装并打开 GAM，允许 Agent 访问本地文件和执行命令。安装包自带 `gam-agent`，固定入口见[开发与打包](DEVELOPMENT.md#打包发行)。`gam-export` 需要 Python 3.10+，仅依赖标准库。`gam-color-calibration` 需要已有透明帧的项目，以及支持 `batch-trim --list-references` 的 GAM 版本。

通过 CLI 提交 AI 任务时，在 GAM 选择生成来源，并在设置中开启「允许 CLI 提交 AI 生成任务」。用 `gam-agent generation image --request-json 请求.json` 提交图片，或用 `gam-agent generation video --request-json 请求.json` 提交视频。ForFuner AI 使用客户端当前登录的账号。

</details>

## 常见问题

**项目和模型存在哪里？** 安装版默认使用 `~/.gam`（Windows 为 `%USERPROFILE%\.gam`）。项目和 AI 缓存目录可在设置中更改。更新前请先退出应用，再覆盖安装。

**抠图后有残绿、缺边或动画抖动怎么办？** 先检查角色与背景的颜色差异，再调整背景色容差和模型边缘参数。导出后抖动时，检查帧对齐和裁剪偏移。

**能用其他游戏引擎吗？** 可以。按导出的帧率加载 PNG 序列，紧致裁剪时还要应用逐帧偏移。现成的 `gam-export` 导入流程面向 Godot 4。

## 开发与部署

[源码启动](DEVELOPMENT.md#源码启动) · [测试](DEVELOPMENT.md#测试) · [打包发行](DEVELOPMENT.md#打包发行) · [贡献指南](CONTRIBUTING.md#贡献指南) · [使用参考](USAGE.md#中文)

遇到问题请到 [Issues](https://github.com/hyhy111/game-assets-maker/issues) 提供应用版本、系统与架构、复现步骤和脱敏截图。

## Star 趋势

<a href="https://github.com/hyhy111/game-assets-maker/stargazers">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/media/star-history-dark.svg">
    <img src=".github/media/star-history.svg" width="100%" alt="Game Assets Maker 的累计 Star 数、每日新增、近 7 天新增和单日峰值">
  </picture>
</a>

[GitHub Actions](.github/workflows/update-star-history.yml) 每天按 UTC 日期汇总[当前 Star 记录](https://github.com/hyhy111/game-assets-maker/stargazers)。金线表示累计数量，紫色柱表示当天新增。

---

<div align="center">

[MIT](LICENSE) © ForFuner · [反馈问题](https://github.com/hyhy111/game-assets-maker/issues) · [返回顶部](#readme-top)

</div>
