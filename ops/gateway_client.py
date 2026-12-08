# -*- coding: utf-8 -*-
"""网关管理接口的接口桩。

真实网关（S5-GW）的登记接口由对方工单提供；本单先用本桩跑通幂等与差异计算，
对接点见 README「对接点」一节。

桩的语义刻意与真实管理接口对齐：
- list_features() 返回当前已登记功能（code -> record）
- upsert_feature(record) 只在内容变化时写入，返回 created / updated / unchanged
- 记录以 JSON 文件持久化，便于测试断言“重复执行不产生重复记录”
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict

DEFAULT_STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             "gateway_state.json")

# 参与比对的字段（也是幂等判断的唯一依据）
COMPARED_FIELDS = (
    "module", "display_name", "review_level", "models", "timeout_ms",
    "max_tokens", "monthly_token_quota", "warn_ratio", "schema_id", "enabled",
)


class StubGateway:
    """最小可用的网关管理端桩。"""

    def __init__(self, state_path: str | None = None) -> None:
        self.state_path = state_path or DEFAULT_STATE
        self._records: Dict[str, Dict[str, Any]] = {}
        if os.path.exists(self.state_path):
            with open(self.state_path, encoding="utf-8") as f:
                self._records = json.load(f)

    # --- 读 ---
    def list_features(self) -> Dict[str, Dict[str, Any]]:
        return {code: dict(rec) for code, rec in self._records.items()}

    def get_feature(self, code: str) -> Dict[str, Any] | None:
        rec = self._records.get(code)
        return dict(rec) if rec else None

    # --- 写 ---
    def upsert_feature(self, record: Dict[str, Any]) -> str:
        code = record["code"]
        desired = {k: record.get(k) for k in COMPARED_FIELDS}
        current = self._records.get(code)
        if current is None:
            self._records[code] = dict(record)
            self._flush()
            return "created"
        if {k: current.get(k) for k in COMPARED_FIELDS} == desired:
            return "unchanged"
        merged = dict(current)
        merged.update(record)
        self._records[code] = merged
        self._flush()
        return "updated"

    def _flush(self) -> None:
        with open(self.state_path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(self._records, f, ensure_ascii=False, indent=2, sort_keys=True)
            f.write("\n")
