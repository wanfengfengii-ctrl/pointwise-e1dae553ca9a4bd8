# 地方展馆固定版导览服务

服务供小型地方展馆编排当天路线、核对入口和岔口实显、向访客提供固定导览，并保存可交班的当轮记录。使用 Python 3.11 标准库、环回 JSON HTTP 和 SQLite。

## 启动与回归

```sh
python3 -B -m visit.http --db museum.sqlite3 --port 8765 --sample
python3 -B check_project.py
```

`check_project.py` 由物化平台提供。独立检出可用 `python3 -B -m unittest discover -s tests -t .` 运行相同的测试模块。运行清单中的 demo 用临时库和真实 HTTP 请求重放当天工作，并输出经过断言的实测记录。服务默认只监听 `127.0.0.1`。省略 `--sample` 可从空馆开始。样例只导入新空库，重复启动保留已有版号、馆员目录和工作记录。样例可从 `GET /catalogs/1` 读取。

## 一天的工作

1. 值班员启动导览服务。样例登记 `hall` 展区、入口牌 `door`、岔口牌 `fork` 和四个节点。
2. 策展员提交展项卡和实测定向边。入口 `E` 到岔口 `J` 为 4 米，岔口到陶器柜 `X` 为 7 米，到织物柜 `Y` 为 9 米。
3. 策展员用目录 1 冻结路线 A `E,J,X` 和路线 B `E,J,Y`，岔口为 `J`。A 的累计米数为 0、4、11，B 为 0、4、13。入口校样写出总长，岔口校样分别指向 `X` 和 `Y`。
4. 值班员将发行返回的 `frames.entrance` 和 `frames.junction` 原样送达各牌，记录两个原执。每牌单独提交。值班员凭两牌当前原执开馆。
5. 访客凭轮号和领取号领路，再按领取号查停靠说明。策展员可在此时提交下一版目录，原领取仍读取原文和原距离。
6. 值班员在样例中核对两次 A 和一次 B 后闭馆。交班件包含两牌实际画面、原执及三条正式领取。闭馆后的同参复领可继续读回。
7. 下一班同库重启，按件号重查。复用同一发行再次开馆时，新轮独立计数。

## JSON 接口

成功返回 200。错误返回 `error` 和 `detail`。JSON 或请求体格式错误返回 400，业务字段不合法返回 422，记录未知返回 404，现有状态或请求身份冲突返回 409。路径中的文本标识按 URL 路径段编码。目录版、发行、原执、轮次和件号为正整数。文本标识非空且无首尾空白，正文可为空。各读取接口只读。

| 方法与路径 | 入参与结果 |
| --- | --- |
| `POST /catalogs` | `area` 含 `area_id`、`entrance_device`、`junction_device`，`nodes` 的各项含 `node_id`、`title`、`text`，`connections` 的各项含 `from_node`、`to_node`、`metres`。返回冻结目录。已有展区使用原设备登记。每台牌只归属一个展区。 |
| `GET /catalogs/{catalog_id}` | 返回冻结目录，含设备、节点和定向边。 |
| `POST /releases` | `catalog_id`、`junction_id`，以及由 `route_id`、`label`、`nodes` 组成的 `routes`。返回冻结路线、各站距离和校样。 |
| `GET /releases/{release_id}` | 返回冻结发行和 `frames`，键为 `entrance`、`junction`。 |
| `POST /areas/{area}/devices/{device}/show` | `order_id`、`release_id`、`frame`。返回持久化原执，内含 `displayed`、本牌实显序及整帧。每个设备有自己的装载号空间。 |
| `GET /areas/{area}/devices/{device}/orders/{order}` | 按设备与装载号读取首执，包括已成为历史的原执。 |
| `GET /areas/{area}/devices/{device}/current` | 返回该牌当前 `displayed` 和对应 `receipt`。 |
| `GET /receipts/{receipt_id}` | 按原执号查首执。 |
| `POST /areas/{area}/open` | `release_id` 和 `receipts`，后者以 `entrance`、`junction` 为键并以原执号为值。返回 `round_id`、`route_ids` 和实显绑定。 |
| `GET /areas/{area}/open` 或 `GET /rounds/{round_id}` | 查询当前开放轮或指定轮次。 |
| `POST /rounds/{round_id}/choose` | `claim_id`、`route_id`。返回领取号、冻结发行和有序停靠摘要。领取号在馆内唯一。 |
| `GET /claims/{claim_id}` | 读取正式领取或历史领取。 |
| `GET /claims/{claim_id}/stops/{node}` | 返回本路线内节点的固定正文、下一站和整数累计米数。终站的 `next_node_id` 为 `null`。重复节点取首次停靠，若它是终站则取末次。 |
| `POST /rounds/{round_id}/close` | 请求体为 `{}`。关闭并返回交班件，重复办理返回本轮原件。 |
| `GET /reports/{report_id}` 或 `GET /rounds/{round_id}/report` | 查询已签存原件。 |

开馆请求要求两块牌当前有效原执来自同一指定发行。开放轮固定该发行。同号同参装载复领返回首执，实显序保持原值。首次普通装载须在闭馆时提交，设备序只在本牌实际出画时递增。闭馆核对与首次领取按事务提交顺序结算，证据冲突会保留开放状态。
