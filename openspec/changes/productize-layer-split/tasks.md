# Tasks

## 1. 导入视频 1080p 硬限制

- [x] 1.1 将 `backend/core/video_utils.py` 的 >2160 警告改为错误：短边 >1080 或长边 >1920 拒绝导入，错误信息含当前分辨率与上限；验证：新增/更新 `tests/` 中视频校验用例（1080p 通过、3840×2160 与 1440×2560 拒绝）并通过
- [x] 1.2 同步修改 `backend/api/video_api.py` 的 `validate_video`，行为与 1.1 一致；验证：两处校验对同一批测试视频返回一致结果
- [x] 1.3 前端导入流程展示拒绝原因与降采样建议；验证：`frontend/tests/` 相关用例通过，超限时界面显示当前分辨率与 1080p 上限

## 2. 后端拆层能力

- [x] 2.1 在 `backend/seedream/models.py` 增加拆层请求模型：固定 `max_images=2`，`size` 按输入帧短边映射（≤720→"1K"，721–1080→"1.5K"），调用方传入的 `max_images`/`size` 被拒绝或忽略；验证：`tests/seedream/` 新增参数强制用例通过
- [x] 2.2 实现自定义 Key 路径的拆层提交（直连 Ark，`layer_decomposition=True`），解析响应 `usage` 与逐张 `data[].size` 落盘；验证：用自定义 Key 对样例帧提交，返回底图 + 前景层且记录逐张像素
- [ ] 2.3 实现平台路径的拆层提交与报价：提交前 quote 预扣上限（1 输入 + 2 输出按输入帧最坏档），完成后回读实际扣费；平台 job 类型未就绪时隐藏平台入口仅保留自定义 Key；验证：quote 返回预扣金额，任务回执含实际扣费与逐张像素
- [x] 2.4 在 `backend/api/seedream_api.py` 暴露拆层接口给前端与 CLI；验证：API 层测试覆盖平台/自定义 Key 两路径

## 3. 计费公式核对

- [x] 3.1 按官方公式实现计价核对辅助（输入 10 积分/张；输出 ≤261万 40、261万–463万 90、>463万 150，底图计入张数），用于测试断言与对账；验证：`tests/` 用例覆盖：2 张同档、逐张不同档、输出少于上限退还差额、失败全额退还

## 4. CLI layer split

- [x] 4.1 `src/cli/agent.py` 新增 `layer split` 子命令，复用生成授权开关校验与 `_credit_quote_spec` 报价模式，未授权时返回稳定错误；验证：`tests/test_agent_cli.py` 新增授权开/关、报价、提交回执用例并通过
- [x] 4.2 任务查询回执包含实际扣费与逐张输出像素；未知提交状态禁止自动重发；验证：CLI 回执字段测试通过

## 5. 前端拆层入口与预估

- [x] 5.1 步骤 2 增加 AI 拆层抠图入口，提交前展示预扣积分、"按实际输出档位结算，差额退还"说明与输入帧分辨率；预扣不足时阻止提交；验证：`frontend/tests/` 用例通过，`npm run lint && npm run typecheck` 通过（平台源用户入口置灰并提示 PLATFORM_SPLIT_UNAVAILABLE，待平台 job 就绪后开放）

## 6. skill 切换 CLI（gam-skills 子模块）

- [x] 6.1 在 `.agents/skills` 子模块中将 `gam-layer-decomposition` 的 `split` 改为调用 `gam-agent layer split` 并解析回执，删除 `--submit-ark` 直连路径，更新 SKILL.md；验证：子模块内对样例帧完整跑通 split → restore
- [x] 6.2 子模块单独提交并推送后，更新客户端 submodule 指针；验证：`git submodule status` 指向新提交，仓库测试通过（按用户要求：子模块提交在 codex/gam-skills-sequence-test，主仓库提交在 main，均不推送）

## 7. 集成验证

- [x] 7.1 全量后端检查：`.venv/bin/python -m pytest -q`、`uv run ruff check .`、`uv run ruff format --check .` 通过；前端 `npm test`、`npm run lint`、`npm run typecheck`、`npm run build` 通过（test_gpu_runtime/test_gpu_task_lifecycle 共 18 个失败在干净 HEAD 上同样失败，为环境性既有问题，与本变更无关）
- [ ] 7.2 端到端：1080p 视频导入 → 步骤 2 拆层（自定义 Key 与平台各一次）→ 帧目录交付，核对实际扣费与响应 `usage` 一致；4K 视频导入被拒绝且提示正确（自定义 Key 链路已随 6.1 端到端验证：skill → gam-agent CLI → 应用 → Ark → restore；平台链路待 2.3 解锁）
