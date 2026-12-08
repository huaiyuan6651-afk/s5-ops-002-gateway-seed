# -*- coding: utf-8 -*-
"""验收标准 3：连续执行两次种子脚本，第二次 dry-run 输出无差异。

三条断言：
1. 首次执行 → 第二次 dry-run 的差异为 0（新增/变更均为 0）
2. 网关记录数仍为 11（重复执行不产生重复记录）
3. 网关状态文件内容逐字节不变（第二次执行没有再写盘）
"""
import hashlib
import os

from ops.seed_gateway import run


def _hash(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def test_second_run_has_no_diff(tmp_path):
    state = str(tmp_path / "gateway_state.json")

    code1, out1 = run(dry_run=False, state_path=state)
    assert code1 == 0, out1
    assert "新建 11" in out1, "首次应新建 11 项，实际输出：%s" % out1

    code2, out2 = run(dry_run=True, state_path=state)
    assert code2 == 0, out2
    assert "新增 0" in out2, "第二次 dry-run 不该有新增：%s" % out2
    assert "变更 0" in out2, "第二次 dry-run 不该有变更：%s" % out2
    assert "差异为 0：是" in out2, "第二次 dry-run 应判定差异为 0：%s" % out2


def test_record_count_stays_eleven(tmp_path):
    state = str(tmp_path / "gateway_state.json")
    run(dry_run=False, state_path=state)
    run(dry_run=False, state_path=state)   # 再执行一次（非 dry-run）

    import json
    with open(state, encoding="utf-8") as f:
        records = json.load(f)
    assert len(records) == 11, "重复执行后记录数应为 11，实际 %d" % len(records)


def test_state_file_untouched_on_second_apply(tmp_path):
    state = str(tmp_path / "gateway_state.json")
    run(dry_run=False, state_path=state)
    before = _hash(state)
    mtime_before = os.path.getmtime(state)

    code, out = run(dry_run=False, state_path=state)
    assert code == 0, out
    assert "无变化 11" in out, "第二次执行应全部判定无变化：%s" % out
    assert _hash(state) == before, "无变化时不应改写状态文件"
    assert os.path.getmtime(state) == mtime_before, "无变化时不应触碰 mtime"


def test_dry_run_never_writes(tmp_path):
    state = str(tmp_path / "gateway_state.json")
    code, out = run(dry_run=True, state_path=state)
    assert code == 0, out
    assert "新增 11" in out, "空网关上 dry-run 应报告 11 项待新增：%s" % out
    assert not os.path.exists(state), "dry-run 不应创建状态文件"


def test_update_reports_exactly_one_change(tmp_path):
    """只改一个字段时，摘要必须是 变更 1 / 无变化 10（不能被"写后再比对"抹平）。"""
    import yaml
    state = str(tmp_path / "gateway_state.json")
    run(dry_run=False, state_path=state)

    seed = yaml.safe_load(open("ops_gateway_seed.yaml", encoding="utf-8"))
    seed["features"][0]["max_tokens"] = 9999
    changed = str(tmp_path / "seed_changed.yaml")
    with open(changed, "w", encoding="utf-8") as f:
        yaml.safe_dump(seed, f, allow_unicode=True, sort_keys=False)

    code, out = run(dry_run=False, state_path=state, seed_path=changed)
    assert code == 0, out
    assert "新建 0" in out and "变更 1" in out and "无变化 10" in out, "摘要计数不对：%s" % out

    code2, out2 = run(dry_run=False, state_path=state, seed_path=changed)
    assert "变更 0" in out2 and "无变化 11" in out2, "改完再跑应无变化：%s" % out2
