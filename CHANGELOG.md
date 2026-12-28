# 更新日志 / Changelog

## v1.0.6

### 新增

- **云端 AI 抠图**支持续处理和版本对比。步骤 02 可单独重抠当前帧，只对这一帧计费。新版本沿用其余帧，需重新执行步骤 03。
- **统一调色后导出**支持选取参考图，在本地预览并调整多个动作的颜色。两种裁剪方式都会把各动作的预览帧率写入 `_animation.json`。
- **AI 创作**支持在火山方舟和 BytePlus ModelArk 之间切换，分别保存自定义 Key。ForFuner AI 开放 Seedream 5.5 透明背景选项时，可直接生成透明 PNG。
- **服务区域和语言**可分别选择。中国大陆和国际区的账号、会员、积分互不通用。界面支持 12 种语言，可跟随系统。
- **本机素材共享**让共用缓存目录的用户在切换账号、切换区域或退出登录后仍能查看和复用已下载的图片与视频。管理任务或删除成品需切回原账号。
- **`gam-agent`** 可查询积分和预计消耗、检查 BiRefNet 状态并准备模型。提交生成任务时可用 `--expected-source` 限定计费渠道。

### 修复与改进

- 修复跨账号查看已下载视频时卡片封面空白的问题。已下载视频和本地导入视频均支持悬停播放。
- Agent 填写视频草稿时，ForFuner AI 和自定义 Key 均支持模型短名称和已知完整 ID。平台新增模型可直接使用完整 ID。
- 删除角色或动作时，GAM 会将文件移入 Windows 回收站或 macOS 废纸篓。
- 减少刷新动画库时重复读取源帧的次数。单个项目的步骤配置损坏时，其他项目仍可正常加载。
- 国际区用户在应用内选择套餐后，Waffo 收银台会在系统默认浏览器中打开，改善 Windows 和 macOS 上的支付兼容性。

### What's new

- **Cloud AI Cutout** lets you resume a batch and compare versions. Redo a single frame in Step 02 and pay only for that frame. The new version keeps the other frames and requires another run of Step 03.
- **Match colors and export** lets you choose a reference image and preview color adjustments across actions locally. Both crop modes save each action’s preview frame rate in `_animation.json`.
- **AI Creation** lets you switch between Volcengine Ark and BytePlus ModelArk with separate API keys. Generate transparent PNGs when ForFuner AI offers the transparent background option for Seedream 5.5.
- **Service region and language** are independent. Mainland China and International accounts, memberships and credits are separate. The interface supports 12 languages and can follow your system language.
- **Shared local media** stays visible to anyone using the same cache folder, even after signing out or switching accounts or regions. Switch back to the original account to manage tasks or delete downloaded images and videos.
- **`gam-agent`** can check credits and estimated costs, report BiRefNet status and prepare the model. Use `--expected-source` to submit a generation task only when the selected billing source matches.

### Fixes and improvements

- Fixed blank video posters after switching accounts. Hover over a downloaded or locally imported video to preview it.
- Agent video drafts accept short model names and known full IDs with both ForFuner AI and custom API keys. Newly listed platform models work by full ID.
- Deleting a character or action moves its files to the Windows Recycle Bin or macOS Trash.
- Refreshing the animation library reads source frames less often. A damaged step configuration in one project no longer prevents other projects from loading.
- After you select a plan in the app, Waffo checkout for the International region opens in your default browser for better compatibility on Windows and macOS.

## v1.0.5

### 新增

- **本地 BiRefNet 抠图**：Windows 可选择 BiRefNet Lite FP16（默认）或 U²-Net；macOS 可选择 BiRefNet（Comfy-Org）或 U²-Net。兼容的 Windows 设备可下载并启用 NVIDIA CUDA 加速，验证通过后优先使用 GPU。
- **模型下载管理**：BiRefNet 权重从 Hugging Face 固定版本下载，步骤 02 的模型下载可以取消；默认抠图模型可在设置中配置。
- **Alpha 优化与边缘去色**：步骤 02 提供可调参数，并按所选模型显示对应控件。
- **动画帧管理**：可查看并恢复隐藏帧；抽帧刻度支持点击编辑并预览相邻源帧；步骤 03 可从当前帧继续，并可撤销最近一次批处理。
- **AI 创作本地素材**：支持导入本地图片和视频作为原始素材，图片可拖到视频的首帧或尾帧。
- **GAM Skills 更新提示**：检测到更新时首页 Skills 入口显示角标，安装操作与所选 Agent 对齐。

### 修复与改进

- 统一三个步骤的预览快捷键；修整工具与挖孔的默认值按所选模型区分。
- 修复边缘去色后残留的不透明光晕像素。
- 修复已登录却提示“Platform generation is not configured”；登出后可恢复自定义 Key 模型；离线时正确显示已知历史模型名称。
- 取消回复延迟时不再误删已完成的模型下载。
- 启动登录恢复期间，头像位置显示“登录中”动画。
- 修复打包应用启动时多进程 helper 的分发问题。

### What's new

- **Local BiRefNet background removal**: choose BiRefNet Lite FP16 (default) or U²-Net on Windows, and BiRefNet (Comfy-Org) or U²-Net on macOS. Supported Windows devices can download and enable NVIDIA CUDA acceleration; the GPU is preferred once verified.
- **Model download management**: BiRefNet weights download from pinned Hugging Face revisions, Step 02 downloads can be cancelled, and the default removal model is configurable.
- **Alpha refinement and edge defringe**: tunable Step 02 parameters with model-specific controls.
- **Frame management**: inspect and restore hidden frames, click extraction ticks to preview neighboring source frames, continue Step 3 from the current frames, and undo the last batch.
- **Local source media in AI Creation**: import local images and videos as source media, and drag images onto the first or last video frame.
- **GAM Skills update badge**: the home-page Skills link shows a badge when updates are available, and install actions follow the selected agent.

### Fixes and improvements

- Unified preview shortcuts across all three steps; retouch and hole-punch defaults adapt to the selected model.
- Fixed opaque halo pixels left behind by edge defringe.
- Fixed "Platform generation is not configured" appearing while signed in; custom-key models are restored after logout; known historical model names display correctly offline.
- A late cancel reply no longer deletes a finished model download.
- The avatar area shows a signing-in animation while the session is being restored.
- Fixed multiprocessing helper dispatch in packaged builds.

## v1.0.4

### 新增

- 在设置中一键安装和更新 **GAM Skills**。首页会提示可用更新，安装检测支持 Agent 共享目录和 Claude Code 的独立安装。
- 登录页新增 **「忘记密码？」** 入口，支持通过邮箱验证码重置 ForFuner AI 账号密码。（loen 贡献）
- ForFuner AI 视频任务支持 **「返回尾帧」**。续生成时优先使用服务返回的尾帧，缺失时从已下载的视频提取。（loen 贡献）

### 修复与改进

- 修正图片和视频生成时模型、规格的可用性判断和预计消耗提示。切换模型时保留仍适用的参数，修复部分图片重新生成失败的问题。
- 优化积分明细中剩余积分、有效期和适用范围的展示。
- 修复部分安装环境中的 HTTPS 证书验证失败。增加脱敏日志，方便排查网络请求、生成和下载失败。
- 修复动画库滚动条样式、角色菜单关闭和订阅窗口关闭按钮对齐问题。

### What's new

- **GAM Skills** can now be installed and updated from Settings. The home page shows available updates. GAM recognizes both shared agent installs and standalone Claude Code installs.
- **Password reset** is available from the sign-in page. Use the email verification code to reset your ForFuner AI password. (Contributed by loen)
- **Video continuation** can use the last frame returned by ForFuner AI. If the frame is unavailable, GAM extracts it from the downloaded video. (Contributed by loen)

### Fixes and improvements

- **Image and video generation** shows more accurate model and setting availability and estimated costs. Compatible settings carry over when you switch models. Image regeneration works again for affected tasks.
- **Credit details** show remaining balances, expiry dates, and where credits can be used more clearly.
- **Connectivity and diagnostics** include a fix for HTTPS certificate errors in some installed environments and redacted logs for network, generation, and download failures.
- **Interface** fixes the animation library scrollbar, role menu dismissal, and subscription dialog close button alignment.
