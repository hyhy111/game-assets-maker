# Proposal

## Why

图层拆分目前只存在于 gam-layer-decomposition skill 的直连 Ark 脚本（`--submit-ark`），绕过应用的计费、授权与校验链路；同时 Seedream 5.5 拆层按"每张输出图实际像素分档"计费，输入帧分辨率不受限时（当前仅对单边 >2160 警告、不拦截），4K 帧单帧成本可达 ¥1.09，任何固定积分定价都会亏损。需要把拆层产品化：限制进入服务端、计费按官方公式实结、调用入口收敛到 gam-agent CLI。

## What Changes

- 后端新增 Seedream 5.5 图层拆分生成能力：步骤 2 抠图场景服务端强制 `max_images=2`（底图 + 1 前景层），`size` 由服务端按输入帧映射，禁止客户端/skill 自行指定。
- 拆层积分按官方计费公式实结：输入图 10 积分/张；每张输出图按 `data[].size` 实际像素分档（≤261万 → 40 积分，261万–463万 → 90 积分，>463万 → 150 积分）。提交时按输入帧对应最高档预扣，任务完成后按响应 `usage` 与逐张 `size` 结算并退还差额。
- **BREAKING**：本地导入视频的分辨率校验从">2160 单边仅警告"改为硬限制：超过 1080p（短边 >1080 或长边 >1920）拒绝导入并给出明确错误。此前可导入的 1440p/4K 视频将被拒绝。
- CLI 新增 `layer split` 子命令，走应用后端提交拆层任务，返回任务回执与实际扣费；纳入现有"允许 CLI 提交 AI 生成任务"授权开关。
- 前端在提交拆层前展示预估积分（预扣上限 + "按实际输出档位结算"说明）与输入帧分辨率；超过 1080p 的本地视频在导入处提示拒绝原因。
- gam-layer-decomposition skill 的 `split` 从直连 Ark 改为调用 `gam-agent layer split`（gam-skills 子模块，单独仓库提交）；本地 restore/校准逻辑不变。

## Capabilities

### New Capabilities

- `layer-split-generation`: Seedream 5.5 图层拆分的服务端生成、积分预扣与按实际输出实结、CLI 提交入口及前端预估展示。
- `video-import-resolution-limit`: 本地导入视频的 1080p 硬限制（替代现有的 >2160 软警告）。

### Modified Capabilities

- `cli-generation-permission`: 新增付费入口 `layer split` 必须纳入同一授权开关与逐对话确认语义，未授权时拒绝并返回稳定错误。

## Impact

- 后端：`backend/seedream/`（请求模型、拆层提交、usage 实结）、`backend/api/seedream_api.py`、`backend/platform/`（积分预扣/退还）、`backend/api/video_api.py` 与 `backend/core/video_utils.py`（导入校验升级为错误）。
- CLI：`src/cli/agent.py` 新增 `layer split` 子命令与回执。
- 前端：步骤 2 抠图入口、积分预估展示、视频导入错误提示（`frontend/src/`）。
- 测试：`tests/`（拆层计费公式、1080p 限制、CLI 授权）、`frontend/tests/`。
- gam-skills 子模块（`.agents/skills`，独立 Git 仓库）：`gam-layer-decomposition` 的 split 改为 CLI 调用，单独提交推送后再更新客户端 submodule 指针。
- 定价依据：Seedream 5.5 官方刊例价 输入图 ¥0.05/张，输出 ≤261万 ¥0.13、261万–463万 ¥0.23、>463万 ¥0.52；计费公式 `单次费用 = Σ输入图 + Σ每张输出按实际像素档位`，拆层的底图计入输出张数。
