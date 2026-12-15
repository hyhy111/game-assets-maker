# Design

## Context

本仓库是桌面客户端：生成任务的积分计费由 ForFuner AI 平台服务端（独立仓库）执行，桌面端通过 `backend/platform/client.py`（`/app/credit/v2/quote/{media}`、`/app/gen/jobs` 等）交互；自定义 Key 用户由桌面端直连 Ark，不计积分。图层拆分目前只存在于 gam-skills 子模块的 `gam-layer-decomposition/scripts/layers.py`（urllib 直连 Ark，`size="auto"`、`max_images` 默认 2），完全绕过应用链路。Seedream 5.5 实测事实：拆层输出每张图按自身 `data[].size` 像素分档计费，底图计入输出张数；输出像素量级由请求 `size` 档决定而非输入分辨率（720p 输入 + `size="1K"` 实测底图与图层均 ~105万像素）。

## Goals / Non-Goals

**Goals:**

- 拆层能力进入桌面后端，参数（`max_images`、`size`）由服务端强制，任何调用方无法绕过。
- 平台用户按官方公式报价、预扣、实结；自定义 Key 用户同入口、不计分。
- 导入视频 1080p 硬限制在两处校验点（`backend/api/video_api.py`、`backend/core/video_utils.py`）同时生效。
- CLI 与 skill 入口收敛：`gam-agent layer split`。

**Non-Goals:**

- ForFuner AI 平台服务端内部的拆层 job 类型与结算实现（独立仓库，本设计只定义 API 契约与桌面端行为）。
- 多部件拆层（`max_images>2`）的产品化；仅步骤 2 抠图场景（固定 2 层）。
- 已导入的 1440p/4K 存量项目的处理（不追溯，仅限制新导入）。
- skill 的 restore/校准逻辑（保持不变）。

## Decisions

### 1. 参数强制放在桌面后端，而非 skill 或 CLI

`backend/seedream/` 的拆层提交函数不接受 `max_images` 与 `size` 入参：抠图场景固定 `max_images=2`；`size` 按输入帧短边映射：≤720 → `"1K"`，721–1080 → `"1.5K"`（1.5K ≈ 236万像素，仍在 ≤261万的 ¥0.13 档，为 1080p 源保细节且不跳档）。选择后端强制是因为 AGENTS.md 要求后端校验权威；skill/CLI/前端都只是调用方。备选"锁 1K 固定价"被否：1080p 源会被降采样损失细节。

### 2. 计费契约：平台按官方公式预扣 + 实结，桌面只传事实

桌面端不自行实现积分算术。提交前用 `quote-preview` 类接口取预扣上限（按输入帧档位的最坏情况：1 输入 + 2 输出）；任务完成后平台按响应 `usage.input_images`、`usage.generated_images` 与逐张 `data[].size` 实结并退还差额。这需要平台侧新增拆层 job 类型与计价项（输入图 10 积分；输出 ≤261万 40 / 261万–463万 90 / >463万 150），属于平台仓库工作，本变更以契约形式约定并在桌面端做联调适配。备选"桌面算好积分上报"被否：绕过平台计费权威，且与现有 image/video quote 链路不一致。

### 3. 1080p 硬限制升级现有校验，不新增入口

把 `video_api.py:50` 与 `video_utils.py:226` 的 `>2160` 警告替换为错误：短边 >1080 或长边 >1920 拒绝导入。两处同时改，避免不同入口行为分叉（Windows/macOS 一致）。1080p 上限内最大帧为 1920×1080=207万像素，全部落在 ¥0.13 档，单帧拆层成本恒为 ¥0.31。

### 4. CLI 复用现有生成授权与回执模式

`src/cli/agent.py` 新增 `layer split`，复用 `_credit_quote_spec` 报价模式与 `cli-generation-permission` 的开关校验；成功返回 task_id，查询回执带实际扣费与逐张像素。未知提交状态沿用"禁止自动重发"语义。

### 5. skill 改调 CLI，直连 Ark 代码删除而非保留

`gam-layer-decomposition` 的 `split` 改为执行 `gam-agent layer split` 并解析回执；删除 `--submit-ark` 直连路径（保留即留绕过口子，与本次收敛目标冲突）。restore/校准仍用本地脚本。gam-skills 是独立仓库：先提交推送 skill 改动，再更新客户端 submodule 指针。

## Risks / Trade-offs

- [平台侧拆层 job 类型尚未实现，桌面端联调被阻塞] → 先定契约，桌面端用自定义 Key 路径先行开发自测；平台联调作为独立任务项，未完成前平台用户入口隐藏。
- [1080p 硬限制影响已习惯导入 4K 的用户] → 错误信息给出当前分辨率、上限与降采样建议；存量项目不受影响。
- [`size="1.5K"` 档位的逐张像素仍可能因模型行为波动] → 计费以响应实际 `size` 为准，预扣按最坏档，差额退还；测试覆盖逐张分档求和。
- [skill 子模块与客户端版本错配] → submodule 指针更新与客户端发版绑定；skill 在 CLI 不支持 `layer split` 时明确报错提示升级客户端。

## Migration Plan

无数据迁移。上线顺序：平台计价项 → 桌面后端 + CLI → 前端展示 → skill 切换。回滚：关闭平台拆层入口并回退桌面版本即可，本地 rembg/U2Net 抠图路径全程不受影响。

## Open Questions

- 平台 quote/结算接口中拆层 job 的具体媒体类型标识（`image` 还是新 `layers` 类型）——联调时与平台仓库对齐，不影响本仓库的任务分解。
