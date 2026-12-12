# RankGate 设计

推荐离线重排以 cohort 和 shard 为证据边界。每个 shard 输出独立 impression 的离线增益，工作台必须先按身份合并、再按曝光加权，最后才生成发布凭证。发布凭证与证据快照分开，使“数值已经合格”和“哪些 cohort 可以切到新模型”成为两个可独立检查的阶段。

| 子系统 | 职责 | 入口 |
|---|---|---|
| intake | 校验实验、模型、cohort、shard 和 impression | configure、upload |
| merge | 跨 shard 去重并合并曝光增益 | snapshot |
| coverage | 检查 cohort 是否达到要求曝光 | snapshot |
| snapshot | 形成证据摘要和来源清单 | snapshot、evidence |
| routing | 校验 cohort→模型映射 | release、route |
| credential | 绑定快照与发布映射 | release、active |
| ledger | 原子保存收据、快照、凭证和活动映射 | 全部写操作 |

数据依赖为 `intake → merge/coverage → snapshot → credential/routing`。ledger 在同一 SQLite 事务中保存状态变更与事件，失败不会替换活动凭证。

每个 impression 键只在同一 cohort 内有效。跨 shard 的相同 impression 必须完全一致，只计一次；曝光不足的 cohort 不会被解释为零增益或完整证据。快照保留每 cohort 的 shard 来源，凭证保留快照摘要和路由映射。

SQLite `BEGIN IMMEDIATE` 串行化 generation 检查与写入，并把 journal 和活动状态一起提交。进程重启后，查询路由从同一活动凭证恢复模型映射。
