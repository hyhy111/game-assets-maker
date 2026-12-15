# Spec Delta

## ADDED Requirements

### Requirement: CLI 拆层入口纳入生成授权

`layer split` 作为通过 CLI 发起的付费 AI 生成入口，MUST 纳入"允许 CLI 提交 AI 生成任务"开关与现有逐对话确认语义：每次提交前 MUST 校验最新有效授权，未授权时 MUST 在远端提交前拒绝并返回稳定错误。关闭开关 MUST NOT 阻止已提交拆层任务的查询与结果下载。

#### Scenario: 未授权时拒绝拆层提交

- **WHEN** "允许 CLI 提交 AI 生成任务"开关关闭，用户通过 CLI 执行 `layer split`
- **THEN** 系统在远端提交前拒绝并返回稳定错误，不产生任何费用

#### Scenario: 开关关闭不影响已提交任务

- **WHEN** 用户在拆层任务提交后关闭开关
- **THEN** 该任务的查询与图层结果下载仍可正常进行
