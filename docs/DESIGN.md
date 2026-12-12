# RankGate 设计

推荐离线重排以 cohort 和 shard 为证据边界。每个 shard 输出独立 impression 的离线增益，工作台必须先按身份合并、再按曝光加权，最后才生成发布凭证。发布凭证与证据快照分开，使“数值已经合格”和“哪些 cohort 可以切到新模型”成为两个可独立检查的阶段。

| 子系统 | 职责 | 入口 |
|---|---|---|
| intake | 校验实验、模型、cohort、shard 和 impression | configure、upload |
| merge | 跨 shard 去重并合并曝光增益 | snapshot |
| coverage | 检查 cohort 是否达到要求曝光 | snapshot |
| snapshot | 形成证据摘要和来源清单 | snapshot、evidence |
| routing | 校验 cohort→模型映射 | release、route |
| credential | 绑定快照、策略与发布映射 | release、active、hold |
| ledger | 原子保存收据、快照、凭证、hold 和活动映射 | 全部写操作 |

数据依赖为 `intake → merge/coverage → snapshot → credential/routing`。ledger 在同一 SQLite 事务中保存状态变更与事件，失败不会替换活动凭证。

## 证据不变量（A）

每个 impression 键只在同一 cohort 内有效。跨 shard 的相同 impression 必须完全一致，只计一次；曝光不足的 cohort 不会被解释为零增益或完整证据。收据在 intake 时按 impression 排序并摘要，因此 chunk 分组、shard 内顺序和 shard 到达顺序都不改变摘要、曝光或加权增益。合并阶段再次按 impression 校验冲突，避免不同 shard 给出同一 impression 的不同增益。重复上传同一 shard 仅在摘要一致时幂等，否则拒收。

## 发布凭证（B）

部署固定一种部分发布策略，写在 `rankgate.credential.policy.POLICY`，当前为 `cohort-canary`。`release` 不接受任何请求级策略字段，因此状态、凭证和路由不会因调用方不同而漂移。

- 快照在 `snapshot` 时登记为对应 `model:generation` 的当前证据。`release` 只接受当前证据快照，并会用当前收据重新构建一次快照比对摘要，防止用已过期的封存证据签发凭证。
- 完整快照走 `global` 凭证；部分快照走 `cohort` 凭证，完整 cohort 绑定候选，其余绑定 baseline。低层 `cohort_release` 仍拒绝把候选分配给不完整 cohort，`policy_release` 在其上自动选择完整 cohort。
- 凭证的 `evidence` 逐 cohort 记录实际路由到的模型及其证据（快照摘要、曝光、要求、缺口、增益、来源）。保留 cohort 还记录被挡下的候选证据，便于审计。
- 部分发布会持久化一条 hold/canary 记录，包含尚缺 cohort、曝光缺口、当前证据和 baseline 证据。
- 所有写入都在 `BEGIN IMMEDIATE` 事务中完成；校验失败时活动凭证与 hold 均不变。重启后 `active`、`route`、`hold` 从同一活动凭证恢复。

`integrity` 重新核对凭证覆盖全部 cohort、候选只出现在证据完整的 cohort、证据句柄指向其绑定快照，且保持 `healthy`。
