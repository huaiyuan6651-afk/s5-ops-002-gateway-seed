# -*- coding: utf-8 -*-
"""验收标准 2：所有渠道文案、通知与对外回顾稿功能的复核级别为 L2。

断言逐一列出 6 个必须 L2 的 code（不多不少），并反向确认内部使用类不是 L2。
"""
from ops.seed_gateway import L0_CODES, L1_CODES, L2_CODES, load_seed

SEED = load_seed("ops_gateway_seed.yaml")
LEVEL = {f["code"]: f["review_level"] for f in SEED["features"]}

MUST_BE_L2 = {
    "ops.copy.wechat_article",   # 渠道文案：公众号
    "ops.copy.xiaohongshu",      # 渠道文案：小红书
    "ops.copy.community",        # 渠道文案：社群
    "ops.copy.notice",           # 通知
    "ops.copy.rewrite",          # 渠道文案：改写
    "ops.meeting.recap",         # 对外回顾稿
}


def test_copy_notice_recap_are_l2():
    for code in sorted(MUST_BE_L2):
        assert LEVEL[code] == "L2", "%s 应为 L2，实际 %s" % (code, LEVEL[code])


def test_l2_set_is_exactly_six():
    actual = {c for c, lv in LEVEL.items() if lv == "L2"}
    assert actual == MUST_BE_L2, "L2 集合不符：多出 %s / 缺少 %s" % (
        actual - MUST_BE_L2, MUST_BE_L2 - actual)


def test_internal_plan_and_minutes_are_l1():
    for code in ("ops.event_plan", "ops.event_plan_section", "ops.meeting.map", "ops.meeting.reduce"):
        assert LEVEL[code] == "L1", "%s 应为 L1（内部使用），实际 %s" % (code, LEVEL[code])


def test_eval_is_l0_with_independent_quota():
    assert LEVEL["ops.eval"] == "L0", "ops.eval 应为 L0，实际 %s" % LEVEL["ops.eval"]
    quota = {f["code"]: f["monthly_token_quota"] for f in SEED["features"]}
    others = [q for c, q in quota.items() if c != "ops.eval"]
    assert quota["ops.eval"] not in others, "ops.eval 配额应与业务功能不同（独立配额）"


def test_level_sets_partition_all_features():
    assert L0_CODES | L1_CODES | L2_CODES == set(LEVEL), "复核级别分组未覆盖全部功能"
    assert not (L0_CODES & L1_CODES or L1_CODES & L2_CODES or L0_CODES & L2_CODES), "复核级别分组有重叠"
