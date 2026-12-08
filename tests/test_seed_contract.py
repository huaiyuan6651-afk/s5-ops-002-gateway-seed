# -*- coding: utf-8 -*-
"""验收标准 1：种子文件包含 11 个功能，每个功能都有复核级别、配额与 schema_id。

逐项断言（不是只数个数）：11 个 code 精确相等、每个功能 10 个字段齐全、
配额为正整数、schema_id 非空且以 schema. 开头、模型主备均非空。
"""
import yaml

from ops.seed_gateway import EXPECTED_CODES, REQUIRED_FIELDS, load_seed, validate

SEED = load_seed("ops_gateway_seed.yaml")


def test_feature_count_is_eleven():
    features = SEED["features"]
    assert len(features) == 11, "功能数应为 11，实际 %d" % len(features)


def test_feature_codes_exact():
    codes = [f["code"] for f in SEED["features"]]
    assert codes == EXPECTED_CODES, "功能 code 集合或顺序与任务书不一致：%s" % codes


def test_every_feature_has_required_fields():
    for f in SEED["features"]:
        for field in REQUIRED_FIELDS:
            assert field in f and f[field] not in (None, "", []), "%s 缺字段 %s" % (f.get("code"), field)


def test_every_feature_has_review_level():
    for f in SEED["features"]:
        assert f["review_level"] in ("L0", "L1", "L2"), "%s 复核级别非法：%s" % (f["code"], f["review_level"])


def test_every_feature_has_positive_quota():
    for f in SEED["features"]:
        quota = f["monthly_token_quota"]
        assert isinstance(quota, int) and quota > 0, "%s 配额应为正整数，实际 %r" % (f["code"], quota)


def test_every_feature_has_schema_id():
    for f in SEED["features"]:
        assert f["schema_id"].startswith("schema."), "%s schema_id 命名不合约定：%s" % (f["code"], f["schema_id"])
        assert f["schema_id"].endswith(".v1"), "%s schema_id 应带版本后缀" % f["code"]


def test_every_feature_has_primary_and_fallback_model():
    for f in SEED["features"]:
        assert f["models"].get("primary"), "%s 缺首选模型" % f["code"]
        assert f["models"].get("fallback"), "%s 缺备用模型" % f["code"]


def test_validate_reports_no_error():
    # validate 会在缺字段、级别错、timeout 错时抛 SeedError
    normalized = validate(SEED)
    assert len(normalized) == 11


def test_each_feature_warn_ratio_inherited():
    normalized = validate(SEED)
    for rec in normalized:
        assert rec["warn_ratio"] == 0.8, "%s 预警线应为 0.8，实际 %s" % (rec["code"], rec["warn_ratio"])
