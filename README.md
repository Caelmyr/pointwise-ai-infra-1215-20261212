# RankGate 推荐重排发布台

    PYTHONPATH=src python3 -m unittest discover -s tests -v
    PYTHONPATH=src python3 -m rankgate demo
    PYTHONPATH=src python3 -m rankgate bench --size 2048 --repeats 8
    PYTHONPATH=src python3 -m rankgate fuzz --size 83 --rounds 16

RankGate 接收推荐重排实验的离线分片曝光与逐条增益，按 cohort 合并独立 impression，校验覆盖率，形成证据快照并签发发布凭证。凭证绑定 cohort→模型版本映射，查询路由按凭证返回实际模型。

运行环境为 Python 3.11 标准库。SQLite WAL 保存 shard 收据、快照、凭证、hold 记录和活动映射。`demo` 跑通 v17 全量发布、v18 部分证据触发 `cohort-canary` 灰度、west 补齐后升级全量，以及两次重启后的路由；`bench` 输出增益合并吞吐、P95 与峰值内存；`fuzz` 重切分片并检查合并摘要。

## 部分 cohort 发布策略

本部署固定采用 `cohort-canary`，由 `rankgate.credential.policy` 决定，调用方不能在 `release` 请求里选择别的策略（带 `policy`/`strategy`/`mode`/`partial` 字段会被拒绝）。

- 候选证据完整的 cohort 立即路由到候选模型；未完整的 cohort 保持 baseline。
- 凭证仍覆盖全部 cohort，`scope` 为 `cohort`，`supersedes` 指向被替代的旧凭证，并逐 cohort 记录模型、证据摘要与覆盖。
- 每次部分发布同时写入持久化 hold 记录，列出候选尚缺的 cohort、曝光、增益与 baseline 证据；`op hold` 可读回。
- 所有 cohort 完整后，同一模型下一次发布自动升级为 `global` 凭证并替换灰度凭证。

示例：

    PYTHONPATH=src python3 -m rankgate demo

输出的 `candidate_decision` 为 `canary`、`canary_model_map` 为 `{"east": "v18", "west": "v17"}`，补齐 west 后 `promoted_decision` 为 `release`，重启后 `full_west_route.model` 为 `v18`。

## 操作

    PYTHONPATH=src python3 -m rankgate --db /tmp/rank.db op status
    PYTHONPATH=src python3 -m rankgate --db /tmp/rank.db op hold
    PYTHONPATH=src python3 -m rankgate --db /tmp/rank.db op integrity
    PYTHONPATH=src python3 -m rankgate --db /tmp/rank.db serve --host 127.0.0.1 --port 8080

`GET /healthz` 展示服务状态，`GET /routes` 列出业务 POST 操作。接口和凭证字段见 [接口说明](docs/SPEC.md)，模块职责见 [设计文档](docs/DESIGN.md)。

## 可选容器运行

    docker compose up --build

容器只启动一个 HTTP 服务，账本写入命名卷，宿主机默认监听 24510。
