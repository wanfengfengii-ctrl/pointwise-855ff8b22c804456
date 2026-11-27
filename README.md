# 河岸社区影展双语对读工作台

节目组把带出处的原译文交给策展编辑。编辑按行校对、比较旧校样并签发。放映员在主屏和侧屏各装一栏，独立换页或黑屏。值班员从两屏各自的原生序号开场，凭实际生效的原单核录，接班员按展次号复领交班。

## 运行

使用 Python 3.11 标准库。分别在项目根目录的四个终端启动。数据库目录需已存在。首次运行建立数据库，后续以相同路径启动保留用户录入、当前状态及历史记录。

```sh
python3 -B -m festival editorial --db editorial.sqlite --port 8080
python3 -B -m festival screen --db main.sqlite --screen main --port 8081
python3 -B -m festival screen --db side.sqlite --screen side --port 8082
python3 -B -m festival shifts --db shifts.sqlite --port 8083 --screen main=http://127.0.0.1:8081 --screen side=http://127.0.0.1:8082
```

每个工作台的 `/` 提供网页办理入口。屏端数据库绑定所用屏号，主屏与侧屏分别使用自己的库。屏端模拟实际显示设备，出画事务提交时更新其现画，浏览器打开或刷新现画页查看该输出。编辑台和屏端以文件或表单交接发行原件，值班台通过已配置的屏端 HTTP 地址读原单。服务默认监听本机。发行原件应由可信编辑台交付，摘要用于确认副本内容一致。

## 一场放映

1. 编辑打开 8080，将 `samples/lines.json` 的 `rows` 数组复制到讲词录入表单，稿件号填 `river`。可先删去第 20 行译文，出样检查原位的缺译标记。
2. 录入补译后的完整修订，按新修订号出样，比较时指定刚才的旧校样号。五条讲词按录入顺序分成 4+1 页，两栏共用行位。
3. 在已审校样页签发，按响应中的链接取得 JSON 发行原件。之后修改工作稿并重新出样，已签原件仍可按旧发行号领取。
4. 主屏及侧屏分别打开 8081、8082，把同一发行 JSON 粘贴给各自的装载表单，分别选择原文栏、译文栏。装载成功即显示黑屏。
5. 在 8083 以展次号 `evening` 和两个屏号开场。屏端用各自的操作号换页，侧屏再发一笔黑屏。任何已执行操作都可凭原号查单。
6. 回值班台用 `evening` 收场。各屏的账只包含开场序号之后、已登记的收场上界以内的事件。签存后切换屏幕内容或停止屏端，仍可按展次号领取原交班。

## HTTP 契约

网页路径省略 `/api`。JSON 写请求设置 `Content-Type: application/json`，读请求使用表中查询参数。数字字段使用整数，也接受表单的十进制数字；原行号及页号从正整数取值。页序从 1 开始，本屏序号从 0 开始。

| 工作台 | JSON 入口 | 请求与结果 |
| --- | --- | --- |
| 编辑 | `POST /api/revision` | `manuscript`、`rows`。每行含 `line`、`original`、`source`，`source` 含非空 `document` 和 `locator`。`translation` 可省略、为 null 或空白。返回 `revision_id`、稿件、行数及固定行列。 |
| 编辑 | `GET /api/revision` | `revision_id`。领取旧修订。 |
| 编辑 | `POST /api/proof` | `revision_id`，可选 `base_proof_id`。返回 `proof_id`、有序 `pages` 和可选 `comparison`。页差按页列出 `added`、`removed` 或 `changed` 及涉及的原行号。 |
| 编辑 | `GET /api/proof` | `proof_id`。领取固定校样。 |
| 编辑 | `POST /api/release` | `proof_id`。签发并返回含 `release_id`、校样、修订、两栏页列及摘要的原件。 |
| 编辑 | `GET /api/release` | `release_id`。领取发行原件。 |
| 屏端 | `POST /api/load` | `bundle` 为完整发行对象，`column` 为 `original` 或 `translation`。返回该屏装载后的黑屏状态及可用页。 |
| 屏端 | `POST /api/display` | `operation_id`、`release_id`、`page`。`page` 为 null 表示黑屏。返回带本屏序号及实际画面的原首执。 |
| 屏端 | `GET /api/frame` | 返回当前画面及可选页。 |
| 屏端 | `GET /api/receipt` | `operation_id`。返回原首执。 |
| 屏端 | `GET /api/sequence` | 返回 `screen` 和当前 `sequence`。 |
| 屏端 | `GET /api/receipts` | `after`、`through`，满足 `0 ≤ after ≤ through ≤ 当前序号`。返回带屏号、边界及原序首执的区间。 |
| 值班 | `POST /api/open` | `shift_id`、`primary`、`secondary`，为预先配置的两个不同屏号。齐备后登记两个起点。 |
| 值班 | `POST /api/close` | `shift_id`。缺证时保留已登记的收场上界，续办只补登记仍缺的上界；成功返回完整交班。 |
| 值班 | `GET /api/handover` | `shift_id`。领取已签存交班。 |

空稿、重复原行号、非法发行件或栏位、非法区间均返回 422。缺译签发、出画时发行或页不符、原号改参、收场待核返回 409。未知记录返回 404。已登记但未签存的展次在查领时返回 409。表单显示同一业务错误，可以回原入口重办。新出画原单持久保存，复领旧单不改变现画。普通装载产生初始黑屏状态，操作引起的黑屏才进入实显流水。收场时已经在线确认的空区间可签存，收不到原单则待核。

## 回归与演示

```sh
python3 -B check_project.py
python3 -B -m unittest -v tests.test_editorial.EditorialTests.test_five_rows tests.test_shifts.ShiftTests.test_native_sequence
```

回归通过本机真实 HTTP 请求办理，使用临时目录中的独立 SQLite 数据库。演示在实际断言后输出五行分页、发行页对与分屏交班的样例结果。标准回归入口由运行平台提供。
