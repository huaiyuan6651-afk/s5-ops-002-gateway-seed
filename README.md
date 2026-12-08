# ops-gateway-seed

运营辅助功能在模型网关的注册种子。11 个功能一次性登记（路由 code、模型、超时、token 上限、
月度配额与 0.8 预警线、输出 schema_id、复核级别），脚本幂等，支持 `--dry-run` 只打印差异。

## 运行

```bash
python -m venv .venv && . .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m ops.seed_gateway --dry-run   # 只看差异，不写网关
python -m ops.seed_gateway             # 执行登记（可重复执行；首次运行会在当前目录生成 gateway_state.json）
```

退出码：`0` 成功或无差异；`1` 种子文件缺失/解析失败；`2` 种子校验失败（缺字段、功能数不是 11、
复核级别或 timeout 不合规定）；`3` 网关写入失败。

## 测试

```bash
python -m pytest             # 18 passed（pytest.ini 已含 -q，不要再加）
```

| 测试文件 | 覆盖的验收标准 |
|---|---|
| `tests/test_seed_contract.py` | 标准 1：11 个功能各有复核级别、配额、schema_id（逐项断言） |
| `tests/test_review_levels.py` | 标准 2：渠道文案/通知/对外回顾稿 = L2；内部方案/纪要 = L1；评测 = L0 且配额独立 |
| `tests/test_idempotent.py` | 标准 3：第二次 dry-run 差异为 0；重复执行记录仍 11 条；无变化时不写盘 |

`tests/test_idempotent.py` 使用 `tmp_path` 隔离状态文件，不会污染仓库里的 `gateway_state.json`。

## 功能与复核级别

| code | 用途 | 复核级别 | timeout_ms | 月度配额(token) |
|---|---|---|---|---|
| ops.event_plan | 活动方案生成 | L1 | 90000 | 3,000,000 |
| ops.event_plan_section | 活动方案章节改写 | L1 | 90000 | 3,000,000 |
| ops.copy.wechat_article | 公众号长文 | L2 | 45000 | 2,000,000 |
| ops.copy.xiaohongshu | 小红书文案 | L2 | 45000 | 2,000,000 |
| ops.copy.community | 社群短文案 | L2 | 45000 | 1,500,000 |
| ops.copy.notice | 通知公告 | L2 | 45000 | 1,500,000 |
| ops.copy.rewrite | 文案改写（事实保持） | L2 | 45000 | 1,000,000 |
| ops.meeting.map | 纪要分段提炼 | L1 | 60000 | 2,500,000 |
| ops.meeting.reduce | 纪要汇总 | L1 | 120000 | 1,500,000 |
| ops.meeting.recap | 对外回顾稿 | L2 | 120000 | 1,000,000 |
| ops.eval | 评测专用（输出不入业务草稿） | L0 | 120000 | 500,000（独立配额） |

预警线全局 0.8，功能项未单独设置时继承。

配额数值与预警比例为本单自拟量级（任务书未给具体值）；timeout_ms 中方案 90s / 文案 45s / 纪要分段 60s / 纪要汇总 120s 来自任务书，`ops.meeting.recap` 与 `ops.eval` 沿用 120s 为本单自定，均可在 yaml 中直接调整。

## 交付物

- `ops_gateway_seed.yaml` —— 种子配置（11 个功能、10 个字段齐全）
- `ops/seed_gateway.py` —— 种子脚本：加载 → 校验 → 差异计算 → 幂等写入；`--dry-run`
- `ops/gateway_client.py` —— 网关管理接口桩（JSON 状态文件持久化）
- `samples/dry_run_output.txt` —— 三段实际输出：首次 dry-run / 执行登记 / 再次 dry-run
- `tests/` —— 18 条用例，对应三条验收标准
- `README.md` —— 本文件

## 对接点（S5-GW 模型网关）

本单按任务书要求先用接口桩，正式接入时替换 `ops/gateway_client.py` 的实现，脚本其余部分
（种子结构、校验、差异计算、幂等策略）不需要改：

| 桩方法 | 真实接口 | 说明 |
|---|---|---|
| `StubGateway.list_features()` | `GET /api/gw/features` | 返回 `{code: record}`；record 字段与本种子一致 |
| `StubGateway.upsert_feature(rec)` | `PUT /api/gw/features/{code}` | 需支持按 `code` 幂等 upsert，返回 created/updated/unchanged |
| `COMPARED_FIELDS` | — | 幂等比对字段；真实接口若多出 `updated_at` 等元字段，不参与比对 |

正式接入时网关地址与令牌从 `GW_BASE_URL` / `GW_TOKEN` 环境变量读取（桩阶段用 `--state` 指定状态文件）。

模型 code 目前是占位值 `cn-model-a-placeholder` / `cn-model-b-placeholder`，等网关登记已备案的
国产模型后替换为真实 code；替换只改 yaml，不改脚本。

种子里的 `schema_id` 指向输出 schema 的登记号，schema 正文由对应工单提供；本单只做登记与绑定。

## 幂等策略

`upsert_feature` 只比对 `COMPARED_FIELDS`（module/display_name/review_level/models/timeout_ms/
max_tokens/monthly_token_quota/warn_ratio/schema_id/enabled），全部相同即返回 `unchanged` 且不写盘。
因此：

- 重复执行不会产生重复记录（记录数恒为 11）；
- 第二次 `--dry-run` 输出 `新增 0 / 变更 0 / 差异为 0：是`；
- 无变化时状态文件的 sha256 与 mtime 均不变（见 `test_state_file_untouched_on_second_apply`）。

## 范围与常量

- 只用虚构数据，不出现客户名称；
- 桩阶段不读环境变量：网关状态文件由 `--state` 指定（默认 `gateway_state.json`，已被 `.gitignore` 忽略）；正式接入时由 `gateway_client` 读取 `GW_BASE_URL` / `GW_TOKEN`。未引入任何向境外发送数据的 SDK（依赖仅 PyYAML + pytest）；
- 不包含：模型网关本身的实现、复核队列实现、schema 正文、评测集与评分标准。
