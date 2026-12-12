# RankGate 接口

## 配置与证据

CLI 使用 `python3 -m rankgate op ACTION JSON`，HTTP 使用 `POST /api/ACTION`。写操作可带 ledger `generation`。

`configure` 接收 `config`：实验标识、baseline/candidate 模型、cohort 到要求曝光的映射及最小增益。

`upload` 接收 `receipt`：

```json
{
  "experiment": "rank-exp",
  "cohort": "east",
  "shard": "shard-a",
  "model": "v18",
  "generation": 2,
  "chunks": [[
    {"impression": 1, "delta_bps": 100}
  ]]
}
```

同一 impression 重复且内容一致时合并，跨 shard 内容冲突时拒收。曝光和增益不依赖 chunk 或 shard 到达顺序。同一 `(model, generation, cohort, shard)` 收据重复上传必须摘要一致，否则拒收。

## 快照与发布

`snapshot` 接收 `model` 与 `evidence_generation`，把同模型同代次的 shard 合并成 cohort 证据。输出曝光、加权增益、每 cohort 覆盖、来源摘要和是否全量就绪；同时把该快照标记为该模型代次的“当前证据”。

`release` 接收 `request` 与 `snapshot`。只接受该模型代次的当前证据快照，且快照必须仍与当前收据重新合并的结果一致，否则拒绝。发布策略由部署固定为 `cohort-canary`，请求中带 `policy`、`strategy`、`mode`、`partial` 任一字段都会被拒绝：

- 所有 cohort 完整时签发 `scope=global` 凭证，全部 cohort 绑定候选模型。
- 部分 cohort 完整时签发 `scope=cohort` 灰度凭证：完整 cohort 绑定候选，其余保持 baseline；凭证覆盖全部 cohort，并逐 cohort 记录 `model`、`exposure`、`required`、`missing`、`gain_bps`、`weighted_delta`、`sources` 与界定的证据快照。保留 cohort 另带 `candidate` 子记录说明被挡下的部分证据。
- 两种凭证都记录 `policy`、`snapshot`、`model_map`、`supersedes`。新凭证替换旧活动凭证，旧凭证保留在历史中。
- 相同 request 与相同 snapshot 返回原凭证；不同 snapshot 复用 request 被拒绝。

部分发布还会写入持久化 hold 记录（`op hold` 读取），列出尚缺的 cohort、观测/要求曝光、缺口、当前增益，以及保留 cohort 的 baseline 证据。

`route` 接收 `cohort`，从当前活动凭证的 mapping 返回模型版本、凭证号、凭证快照、策略和该 cohort 的证据摘要。保留 cohort 的证据指向其 baseline 快照。重启后按同一活动凭证恢复。

## 读取

- `status`：实验、固定策略、模型存在情况、快照、当前证据指针、凭证、活动映射、hold 概要。
- `active`：当前活动发布凭证。
- `evidence`：按摘要读取快照。
- `hold`：全部部分发布记录；`{"snapshot": ...}` 读取单条。
- `receipts`：全部 shard 收据概要。
- `history`：ledger 事件。
- `integrity`：检查凭证、快照、当前证据指针、hold 与替代引用；会报告证据未绑定、cohort 未覆盖或候选被分配给不完整 cohort。

HTTP 同时提供 `GET /healthz` 与 `GET /routes`。
