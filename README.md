<div align="center">
<a name="readme-top"></a>

# <img src="frontend/src/assets/logo-2.png" width="38" alt=""> Game Assets Maker

**English** · [简体中文](README.zh-CN.md)

**Turn a video clip into transparent PNG frames for your game.**

[![Latest release](https://img.shields.io/github/v/release/hyhy111/game-assets-maker?label=release&color=f6b44b&labelColor=242933)](https://github.com/hyhy111/game-assets-maker/releases/latest)
[![Windows x64 · macOS ARM64](https://img.shields.io/badge/Windows_x64-macOS_ARM64-57667b?labelColor=242933)](#download)
[![GitHub Stars](https://img.shields.io/github/stars/hyhy111/game-assets-maker?style=flat&color=f6b44b&labelColor=242933)](#star-history)
[![MIT](https://img.shields.io/badge/license-MIT-57667b?labelColor=242933)](LICENSE)

[**Download**](#download) · [Quick start](#usage) · [Agents & Godot](#agents-and-godot) · [Changelog](CHANGELOG.md) · [Website](https://forfunerai.com)

</div>

![A knight on a green background and the exported transparent frames playing in sync at 10 FPS](.github/media/workflow.gif)

Game Assets Maker (GAM) is an open-source desktop app for indie game developers. Organize clips by character and action, clean up individual frames and export an entire set of animations together.

**Local processing is free.** Extract frames, remove backgrounds, align and crop without an account or credits. Once the model is downloaded, you can work offline. [AI generation and cloud cutout](#optional-ai-tools) are optional paid services.

## Download

Open the [latest release](https://github.com/hyhy111/game-assets-maker/releases/latest) and choose the installer under **Assets**. The desktop app includes its runtime. You can skip Python, Node.js and the source checkout.

| Platform | Installer | How to install |
| --- | --- | --- |
| **Windows x64** | [EXE setup](https://github.com/hyhy111/game-assets-maker/releases/latest) | Run the file ending in `windows-x64-Setup.exe`. If prompted, connect to the internet to install WebView2. |
| **macOS · Apple Silicon** | [DMG](https://github.com/hyhy111/game-assets-maker/releases/latest) | Open the file ending in `macos-arm64.dmg` and drag GAM to Applications. |

The release includes `.sha256` checksums. The macOS build is unsigned and unnotarized. If macOS blocks it, follow the included instructions for **System Settings → Privacy & Security → Open Anyway**. Installers are currently available for the two platforms above.

## Usage

Start with a short action such as a walk cycle. In the animation library, create a character and an action, then import the clip. Use a mostly solid background that contrasts with the character. GAM samples the edges of the original frames, so similar colors on clothing or weapons can disappear.

| Step | What to do | What to check |
| --- | --- | --- |
| **01 · Extract** | Set the start, end and frame interval. Play the extracted frames. | Does the action start and finish cleanly? |
| **02 · Remove background** | Choose a model, download its weights on first use and run the cutout. | Check fine details such as hair, blades and translucent edges. |
| **03 · Polish** | Apply hole punching, edge shrink and alignment as needed. Retouch individual frames with the wand or eraser. | Check the outline and make sure alignment preserves jumps and intentional movement. |

<details>
<summary><strong>Import multiple clips and reuse downloaded media</strong></summary>

In **AI Creation → Source Media**, choose **Import local media**. GAM copies files to `local-images` or `local-videos` under the configured cache directory. Open a video to create an animation project with its own copy. Drag an image onto the first or last video frame, or open its details to edit and restore the original.

Supported files include PNG, JPEG, WebP, GIF, BMP, MP4, MOV and WebM. Video playback depends on the codecs available in the system WebView.

**People sharing the cache can see locally downloaded images and videos**, even after signing out or switching regions. Items from other accounts appear as **Downloaded**. Preview them, reuse images as references or create animations from videos. Return to the original account to manage the task or delete the output. Accounts, memberships and credits stay separate by account and region.

</details>

<details>
<summary><strong>Choose a model, enable CUDA or redo one cloud cutout</strong></summary>

- **Windows** offers BiRefNet Lite FP16 by default and U²-Net. Step 02 checks for a compatible NVIDIA GPU and driver. Once the model is ready, download the optional CUDA components. CPU processing remains available during setup. The next batch prefers the GPU after verification.
- **macOS** offers BiRefNet (Comfy-Org/MPS) and U²-Net. U²-Net exposes Alpha Matting controls. BiRefNet exposes edge defringing. See the [model guide](MODELS.md) for downloads, locations and troubleshooting.
- **Cloud AI Cutout** lets you redo a frame. Select a version in Step 02, pause on the frame and choose **Redo current frame**. Only that frame is submitted and billed. The new version keeps the other cutouts. Compare versions and run Step 03 again for the new one.

You can hide and restore frames in Steps 02 and 03. Re-extracting frames invalidates downstream results. A successful full background removal run replaces the current result and clears Step 03 processing and manual edits.

</details>

<details>
<summary><strong>Pick source frames, retouch and undo edits</strong></summary>

When the extraction interval exceeds one, click a timeline tick to inspect nearby source frames. Use the arrow keys and **Compare current frame** to compare them. Confirm to use the new frame for playback and the next extraction, or press <kbd>Esc</kbd> to cancel.

After Step 02, open Step 03 and select the wand or eraser at the lower right of the preview. You can edit immediately, before running a batch. The preview pauses and keeps its background, zoom and position. Adjust tool settings above the canvas.

| Action | Shortcut or gesture |
| --- | --- |
| Play or pause · step through frames | <kbd>Space</kbd> · <kbd>←</kbd> <kbd>→</kbd> |
| Zoom · center and fit | Scroll or <kbd>↑</kbd> <kbd>↓</kbd> · <kbd>R</kbd> |
| Pan | Middle-drag in any tool, or <kbd>V</kbd> and left-drag |
| Select a color · add · clear selected pixels | <kbd>W</kbd> and click · Shift-click · <kbd>Delete</kbd> |
| Erase · change tolerance or brush size | <kbd>E</kbd> and drag · <kbd>+</kbd> <kbd>−</kbd> |
| Save the current frame with a tool active | <kbd>Ctrl</kbd> + <kbd>S</kbd> or <kbd>⌘</kbd> + <kbd>S</kbd> |

The eraser starts at 3 px with 1 px feathering. The wand clears the selection completely and feathers outward. Set feathering to zero to leave neighboring pixels untouched.

Saving affects one frame, marks the action as processed and starts a new undo history with the tool still active. Browse mode retains unsaved edits. Before playback, switching frames or steps, or leaving the page, choose to save, discard or stay. With no active selection, <kbd>Esc</kbd> discards unsaved edits and exits the tool.

**Start batch processing** uses each frame’s latest saved state. Enabled tools run in order from hole punching to edge shrink to alignment. Repeated passes can compound the effect. Failed or cancelled batches leave the previous results intact.

- **Restore Batch Version** restores one frame to the latest completed batch or, before the first batch, to Step 02. Undo or save the change. If an older backup lacks a restore point, complete a batch to create one.
- **Undo changes** restores the entire action to its state immediately before the latest batch, including saved retouches.
- **Reset all edits** returns every frame in the action to the Step 02 result.

</details>

### Trim and export

Select actions for the same character in the animation library and choose **Trim & Export**.

| Crop mode | Best for | Files to keep |
| --- | --- | --- |
| **Shared bounding box** | Playing frames on a fixed canvas | PNG sequence and `_animation.json` |
| **Tight per-frame crops** | Reducing transparent padding | The same files plus `_frame_data.json`. Apply its offsets in your engine to prevent jitter. |

Choose **Trim and export directly** to preserve colors. To match a walk and an attack to the same palette, choose **Match colors and export**. Pick a first-frame image or a visible animation frame as the reference, drag the comparison divider and adjust the strength. Unchecked actions keep their colors and still export. Matching runs locally. For opaque references, a solid background gives more reliable results.

Both modes save each action’s preview frame rate in `_animation.json`. Keep `_audio_timeline.json` and the audio files when present. Open the export folder or copy the [Godot 4 import prompt](#agents-and-godot) from the results page.

## Optional AI tools

Create a character image with **Seedream**, then use it as the first frame for a **Seedance** video. You can also start with your own artwork.

<details>
<summary><strong>Set up ForFuner AI or your own API key</strong></summary>

| Source | Setup | Billing |
| --- | --- | --- |
| **ForFuner AI** | Sign in to GAM and select ForFuner AI on the generation page. | Check the estimated credits before submitting. |
| **Custom API key** | Enable the models and save a Volcengine Ark or BytePlus ModelArk key in Settings. | Your selected provider bills usage directly. |

For BytePlus, enable the models and create a key in [Asia Pacific (Johor)](https://ai.byteplus.com/ark/region:ap-southeast-1/apiKey). GAM stores the two keys separately on your device. Switching providers applies to new image, video and cloud cutout requests. Existing video tasks stay with their original provider for status checks and cancellation.

A successful connection check confirms the key works. Verify access to individual models and current pricing with the provider. To reset a ForFuner AI password, choose **Forgot password?** on the sign-in page and use the email verification code.

</details>

## Agents and Godot

[GAM Skills](https://github.com/hyhy111/gam-skills) let an agent write prompts, fill drafts, process clips and import animations into Godot 4. With GAM running, install the skills from **Settings → Install GAM Skills** using Node.js 22.20 or later and npm.

> Give your agent the export folder and the Godot project folder, then ask “Use `gam-export` to import this walk cycle into my Godot 4 project. Keep the frame offsets and audio timing.”

<details>
<summary><strong>Install from the command line and choose a skill</strong></summary>

```bash
# Codex
npx skills add hyhy111/gam-skills -g -a codex --skill "*"

# Claude Code
npx skills add hyhy111/gam-skills -g -a claude-code --skill "*"

# Detect installed agents
npx skills add hyhy111/gam-skills -g --skill "*"
```

| Skill | Use it to |
| --- | --- |
| `gam-install` | Install or update GAM on Windows x64 or Apple Silicon Macs. |
| `gam-pic-prompt` | Describe a character, camera angle and art style. |
| `gam-video-prompt` | Plan idle, walk, jump and attack clips from a character image. |
| `gam-workflow` | Run the authorized steps of a production workflow. |
| `gam-cli` | Fill drafts, check tasks and operate GAM through `gam-agent`. |
| `gam-color-calibration` | Preview reference colors across actions and export the results. |
| `gam-layer-decomposition` | Run authorized cloud cutouts or restore existing layers to their original canvas locally. |
| `gam-export` | Import PNG frames, offsets and audio into Godot 4. |
| `gam-guide` | Get guidance on the next step, settings and accounts. |

Use **Check for updates** in Settings for skills installed by `npx skills`. The home screen shows a yellow badge when updates are available. Update manual installs using their original method. See the [supported agents](https://github.com/vercel-labs/skills#supported-agents).

Allow the agent to access your files and run commands. The installer bundles `gam-agent` at a [stable path](DEVELOPMENT.md#packaging). `gam-export` needs Python 3.10+ and uses only the standard library. `gam-color-calibration` needs transparent frames and a GAM build supporting `batch-trim --list-references`.

To submit AI jobs, choose a source in GAM and enable **Allow CLI to submit AI generation tasks**. Use `gam-agent generation image --request-json request.json` or `gam-agent generation video --request-json request.json`. ForFuner AI uses the current desktop sign-in.

</details>

## FAQ

**Where are my files?** Installed builds use `~/.gam` (`%USERPROFILE%\.gam` on Windows). Change the project and AI cache directories in Settings. Quit GAM before installing an update.

**Why do edges disappear or show a color fringe?** Check the contrast between your subject and the backdrop, then adjust background tolerance and the model’s edge settings. For jitter after export, check frame alignment and crop offsets.

**Can I use another engine?** Yes. Load the PNG sequence with the saved frame rate. For tight crops, apply each frame’s offset. The ready-made `gam-export` integration targets Godot 4.

## Development

[Run from source](DEVELOPMENT.md#run-from-source) · [Testing](DEVELOPMENT.md#testing) · [Packaging](DEVELOPMENT.md#packaging) · [Contributing](CONTRIBUTING.md) · [Usage reference](USAGE.md#english)

When [reporting a problem](https://github.com/hyhy111/game-assets-maker/issues), include the app version, OS and architecture, steps to reproduce and redacted screenshots.

## Star history

<a href="https://github.com/hyhy111/game-assets-maker/stargazers">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/media/star-history-dark.svg">
    <img src=".github/media/star-history.svg" width="100%" alt="Game Assets Maker stars by day, including the running total, last seven days and peak day">
  </picture>
</a>

The gold line tracks total stars and the purple bars show daily additions. [GitHub Actions](.github/workflows/update-star-history.yml) rebuilds the chart daily from [current stargazers](https://github.com/hyhy111/game-assets-maker/stargazers), grouped by UTC date.

---

<div align="center">

[MIT](LICENSE) © ForFuner · [Report an issue](https://github.com/hyhy111/game-assets-maker/issues) · [Back to top](#readme-top)

</div>
