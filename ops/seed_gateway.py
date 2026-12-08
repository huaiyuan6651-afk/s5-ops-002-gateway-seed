# -*- coding: utf-8 -*-
"""运营辅助功能的网关注册种子脚本。

用法：
    python -m ops.seed_gateway --dry-run          # 只打印差异，不写网关
    python -m ops.seed_gateway                    # 执行登记（幂等）
    python -m ops.seed_gateway --state some.json  # 指定桩状态文件（测试用）

退出码：
    0 成功（含“无差异”）
    1 种子文件不存在或解析失败
    2 种子校验失败（缺字段 / 功能数不是 11 / 复核级别非法 / timeout 不在规定档位）
    3 网关写入失败
"""
from __future__ import annotations

import argparse
import sys
from typing import Any, Dict, List, Tuple

import yaml

from ops.gateway_client import COMPARED_FIELDS, DEFAULT_STATE, StubGateway

SEED_PATH = "ops_gateway_seed.yaml"

EXPECTED_CODES = [
    "ops.event_plan",
    "ops.event_plan_section",
    "ops.copy.wechat_article",
    "ops.copy.xiaohongshu",
    "ops.copy.community",
    "ops.copy.notice",
    "ops.copy.rewrite",
    "ops.meeting.map",
    "ops.meeting.reduce",
    "ops.meeting.recap",
    "ops.eval",
]

# 任务书给定的 timeout 档位（毫秒）：方案 90s、文案 45s、纪要分段 60s、纪要汇总 120s
ALLOWED_TIMEOUTS = {
    "ops.event_plan": 90000,
    "ops.event_plan_section": 90000,
    "ops.meeting.map": 60000,
    "ops.meeting.reduce": 120000,
}

# 本单自定（任务书未单列）：对外回顾稿沿用纪要汇总档，评测沿用 120s
SELF_DEFINED_TIMEOUTS = {
    "ops.meeting.recap": 120000,
    "ops.eval": 120000,
}
COPY_TIMEOUT = 45000           # 文案类统一 45 秒
EVAL_TIMEOUT = 120000          # 评测专用 120 秒

# 任务书规定的复核级别
L2_CODES = {
    "ops.copy.wechat_article", "ops.copy.xiaohongshu", "ops.copy.community",
    "ops.copy.notice", "ops.copy.rewrite", "ops.meeting.recap",
}
L1_CODES = {"ops.event_plan", "ops.event_plan_section", "ops.meeting.map", "ops.meeting.reduce"}
L0_CODES = {"ops.eval"}

REQUIRED_FIELDS = (
    "code", "module", "display_name", "review_level", "models",
    "timeout_ms", "max_tokens", "monthly_token_quota", "schema_id", "enabled",
)


def load_seed(path: str = SEED_PATH) -> Dict[str, Any]:
    try:
        with open(path, encoding="utf-8") as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        raise SeedError("种子文件不存在：%s" % path, code=1)
    except yaml.YAMLError as exc:
        raise SeedError("种子文件解析失败：%s" % exc, code=1)


class SeedError(RuntimeError):
    def __init__(self, message: str, code: int = 2) -> None:
        super().__init__(message)
        self.code = code


def validate(seed: Dict[str, Any]) -> List[Dict[str, Any]]:
    """校验种子，返回规范化后的功能列表（字段齐全、继承全局 warn_ratio）。"""
    errors: List[str] = []
    warn_ratio = float(seed.get("warn_ratio", 0.8))
    features = seed.get("features") or []

    if not isinstance(features, list) or len(features) != len(EXPECTED_CODES):
        errors.append("功能数应为 %d，实际 %d" % (len(EXPECTED_CODES), len(features or [])))

    codes = [f.get("code") for f in features]
    missing = [c for c in EXPECTED_CODES if c not in codes]
    extra = [c for c in codes if c not in EXPECTED_CODES]
    if missing:
        errors.append("缺功能：%s" % ", ".join(missing))
    if extra:
        errors.append("多出未定义功能：%s" % ", ".join(extra))

    normalized: List[Dict[str, Any]] = []
    for f in features:
        code = f.get("code", "?")
        for field in REQUIRED_FIELDS:
            if field not in f or f[field] in (None, "", []):
                errors.append("%s 缺字段 %s" % (code, field))
        level = f.get("review_level")
        expected_level = "L2" if code in L2_CODES else "L1" if code in L1_CODES else "L0" if code in L0_CODES else None
        if expected_level and level != expected_level:
            errors.append("%s 复核级别应为 %s，实际 %s" % (code, expected_level, level))
        expected_timeout = (ALLOWED_TIMEOUTS.get(code)
                        or SELF_DEFINED_TIMEOUTS.get(code)
                        or (COPY_TIMEOUT if code.startswith("ops.copy") else EVAL_TIMEOUT))
        if f.get("timeout_ms") != expected_timeout:
            errors.append("%s timeout_ms 应为 %d，实际 %s" % (code, expected_timeout, f.get("timeout_ms")))
        models = f.get("models") or {}
        for key in ("primary", "fallback"):
            if not models.get(key):
                errors.append("%s 缺 models.%s" % (code, key))
        rec = dict(f)
        rec.setdefault("warn_ratio", warn_ratio)
        normalized.append(rec)

    if errors:
        raise SeedError("种子校验失败：" + "；".join(errors[:8]), code=2)
    return normalized


def plan_diff(desired: List[Dict[str, Any]], current: Dict[str, Dict[str, Any]]) -> Dict[str, List[str]]:
    """计算差异：新增 / 变更 / 无变化 / 网关多出（不删除，只报告）。"""
    diff = {"create": [], "update": [], "unchanged": [], "orphan": []}
    for rec in desired:
        code = rec["code"]
        cur = current.get(code)
        if cur is None:
            diff["create"].append(code)
            continue
        same = all(cur.get(k) == rec.get(k) for k in COMPARED_FIELDS)
        diff["unchanged" if same else "update"].append(code)
    for code in current:
        if code not in {r["code"] for r in desired}:
            diff["orphan"].append(code)
    return diff


def render_diff(diff: Dict[str, List[str]]) -> str:
    lines = []
    for key, title in (("create", "新增"), ("update", "变更"), ("unchanged", "无变化"), ("orphan", "网关多出")):
        codes = sorted(diff[key])
        lines.append("%s %d：%s" % (title, len(codes), ", ".join(codes) if codes else "-"))
    total = len(diff["create"]) + len(diff["update"])
    lines.append("合计需写入 %d 项；差异为 0：%s" % (total, "是" if total == 0 else "否"))
    return "\n".join(lines)


def run(dry_run: bool, state_path: str, seed_path: str = SEED_PATH) -> Tuple[int, str]:
    try:
        seed = load_seed(seed_path)
        desired = validate(seed)
    except SeedError as exc:
        return exc.code, str(exc)

    gateway = StubGateway(state_path)
    current = gateway.list_features()
    diff = plan_diff(desired, current)
    report = render_diff(diff)

    if dry_run:
        return 0, "[dry-run] 网关 %s\n%s" % (state_path, report)

    try:
        for rec in desired:
            gateway.upsert_feature(rec)
    except OSError as exc:
        return 3, "网关写入失败：%s" % exc

    counts = {"created": 0, "updated": 0, "unchanged": 0}
    after = gateway.list_features()
    for rec in desired:
        cur = after.get(rec["code"], {})
        same = all(cur.get(k) == rec.get(k) for k in COMPARED_FIELDS)
        counts["unchanged" if same else "updated"] += 1 if rec["code"] in current else 0
        if rec["code"] not in current:
            counts["created"] += 1
    return 0, "已登记 %d 个功能（新建 %d / 变更 %d / 无变化 %d），网关共 %d 项" % (
        len(desired), counts["created"], counts["updated"], counts["unchanged"], len(after))


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ops.seed_gateway", description="运营辅助功能的网关注册种子")
    parser.add_argument("--dry-run", action="store_true", help="只打印差异，不写网关")
    parser.add_argument("--state", default=DEFAULT_STATE, help="桩状态文件路径")
    parser.add_argument("--seed", default=SEED_PATH, help="种子文件路径")
    args = parser.parse_args(argv)

    code, text = run(args.dry_run, args.state, args.seed)
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
