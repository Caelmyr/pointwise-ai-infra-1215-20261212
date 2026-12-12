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

同一 impression 重复且内容一致时合并，跨 shard 内容冲突时拒收。曝光和增益不依赖 chunk 或 shard 到达顺序。

## 快照与发布

`snapshot` 接收 `model` 与 `evidence_generation`，把同模型同代次的 shard 合并成 cohort 证据。输出曝光、加权增益、每 cohort 覆盖、来源摘要和是否全量就绪。

`release` 接收 `request` 与 `snapshot`。现有全局发布要求所有 cohort 完整，并把所有 cohort 绑定到快照模型。凭证记录 experiment、snapshot、model mapping、scope 和替代指针。相同 request 和输入返回原凭证；不同 snapshot 不能复用 request。

`route` 接收 `cohort`，从当前活动凭证的 mapping 返回模型版本、凭证号和证据摘要。

## 读取

- `status`：实验、模型存在情况、快照、凭证、活动映射。
- `active`：当前活动发布凭证。
- `evidence`：按摘要读取快照。
- `receipts`：全部 shard 收据概要。
- `history`：ledger 事件。
- `integrity`：检查凭证、快照和替代引用。

HTTP 同时提供 `GET /healthz` 与 `GET /routes`。
