#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""将 11.4 验收通过的策略底稿转换为可上会汇报结构稿（供 PPTX / HTML / Word 一页纸制作）。

用法：
  python3 scripts/生成汇报大纲.py --目录 ./某项目 --输出 ./某项目/汇报结构稿.md
"""
from __future__ import annotations

import argparse
from decimal import Decimal
import importlib.util
import json
import sys
from pathlib import Path


def load_json(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def build_deck_outline(project_dir: Path) -> str:
    card = load_json(project_dir / "项目决策卡.json")
    if not card:
        raise FileNotFoundError(f"缺少 项目决策卡.json：{project_dir}")

    evidence_doc = load_json(project_dir / "证据台账.json") or {}
    evidence_map = {e["ID"]: e for e in evidence_doc.get("证据", []) if isinstance(e, dict) and "ID" in e}
    value_doc = load_json(project_dir / "价值决策底稿.json") or {}
    story_doc = load_json(project_dir / "故事线底稿.json") or {}
    review_doc = load_json(project_dir / "论证展开审阅.json") or {}
    finance_res = load_json(project_dir / "经营计算结果.json")

    value_map = {v["ID"]: v for v in value_doc.get("价值", []) if isinstance(v, dict) and "ID" in v}
    feature_map = {f["ID"]: f for f in value_doc.get("项目特征", []) if isinstance(f, dict) and "ID" in f}
    theme_map = {t["ID"]: t for t in story_doc.get("主题方向", []) if isinstance(t, dict) and "ID" in t}
    arg_map = {a["ID"]: a for a in review_doc.get("论证单元", []) if isinstance(a, dict) and "ID" in a}

    lines: list[str] = []
    project_name = card.get("项目", project_dir.name)
    rec_theme = theme_map.get(story_doc.get("推荐主题ID", ""), {})

    lines.append(f"# {project_name} · 汇报结构稿（PPT / HTML / 一页纸同源输入）")
    lines.append("")
    lines.append(
        f"> 基准日：{card.get('基准日', '-')} | 项目阶段：{card.get('阶段', '-')} | "
        f"决策状态：{card.get('决策状态', '-')} | 交付责任：{' / '.join(card.get('交付责任') or [])}"
    )
    lines.append("")
    lines.append("## 交付说明（给视觉/PPT制作环节）")
    lines.append(f"- 本文件由 {card.get('技能版本', '11.0')} 策略底稿自动汇总生成，所有判断、取舍与证据编号均与正文同源。")
    lines.append("- 制作可编辑 PPTX 或 HTML 汇报时，**不得删除前提边界、反对理由和舍弃项**，不得把研究页压缩成纯口号卡片。")
    lines.append("")

    page_no = 1

    # P1: 封面与核心推荐
    lines.append(f"---")
    lines.append(f"## P{page_no:02d} 封面与一页纸决策摘要")
    lines.append(f"- **建议主标题**：{rec_theme.get('主题', card.get('本轮任务', project_name))}")
    if story_doc.get("定位"):
        lines.append(f"- **项目定位**：{story_doc['定位']}")
    lines.append(f"- **经营目标优先级**：{' → '.join(card.get('目标优先级', []))}")
    lines.append(f"- **边界约束**：可改项（{'、'.join(card.get('可改项', []))}）｜锁定项（{'、'.join(card.get('锁定项', []))}）")
    lines.append(f"- **授权边界**：{card.get('责任人与权限', '')}")
    lines.append(f"- **版式建议**：顶部结论带 + 左右对照（推荐方案 vs 前提与边界）")
    lines.append("")
    page_no += 1

    if "项目本体" in card:
        spec = importlib.util.spec_from_file_location("audit11", Path(__file__).with_name("审查11版交付.py"))
        audit = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(audit)
        site = card["项目本体"]
        result = audit.check_site(site, audit.needs_full_site(card))
        site = site if isinstance(site, dict) else {}
        data = site.get("指标底数")
        layers = site.get("四层透视")
        def show(obj, key, unit=""):
            if isinstance(obj, dict) and obj.get(key) is not None:
                value = obj[key]
                if isinstance(value, float) and value.is_integer():
                    value = int(value)
                return str(value) + unit
            return "待核验"
        lines.extend(["---", f"## P{page_no:02d} 项目本体底数验算与四层微观透视"])
        lines.append(f"- 用地面积 {show(data,'用地面积_㎡','㎡')} × 容积率 {show(data,'容积率')} "
                     f"＝ 理论计容 {show(result,'理论计容','㎡')}，填报计容 {show(data,'计容总建面_㎡','㎡')}")
        pct = result["偏差百分比"]
        deviation = "暂不能计算"
        if pct is not None:
            deviation = format(Decimal(str(pct)), ".2f").rstrip("0").rstrip(".") + "%"
        lines.append(f"- 相对偏差 {deviation}，验算状态 {result['状态']}")
        lines.append("- " + "、".join(f"{k.split('_')[0]} {show(data,k,'㎡')}" for k in audit.INDICATORS[3:]))
        for message in result["失败"] + result["提示"]:
            lines.append(f"- 注意：{message}")
        for key in audit.LAYERS:
            lines.append(f"- **{key}**：{show(layers, key)}")
        lines.extend(["- **图示任务**：用真实公示图标出红线、四至与配建，配分期总图及各朝向视线剖面，注明出处和日期。", ""])
        page_no += 1

    # 项目特征与卖点取舍
    takeaways = value_doc.get("卖点取舍")
    if takeaways or value_map:
        lines.append(f"---")
        lines.append(f"## P{page_no:02d} 项目特征排序与卖点取舍")
        if takeaways:
            lines.append(f"- **核心购买理由**：{takeaways.get('核心购买理由', '')}")
            main_v = value_map.get(takeaways.get("主卖点ID", ""), {})
            lines.append(f"- **主卖点（{takeaways.get('主卖点ID', '')}）**：{main_v.get('主张', '')}（理由：{takeaways.get('推荐理由', '')}）")
            if takeaways.get("支撑卖点ID"):
                sups = [f"{vid} {value_map.get(vid, {}).get('主张', '')}" for vid in takeaways["支撑卖点ID"]]
                lines.append(f"- **支撑卖点**：{'；'.join(sups)}")
            lines.append(f"- **主要反对理由**：{takeaways.get('主要反对理由', '')}")
            lines.append(f"- **明确舍弃项**：{takeaways.get('舍弃项', '')}")
        if feature_map:
            lines.append("- **底层项目特征**：")
            for fid, fobj in feature_map.items():
                lines.append(f"  - `{fid}` {fobj.get('事实', '')} → 客户意义：{fobj.get('客户意义', '')}（限制：{fobj.get('限制', '')}）")
        lines.append("- **视觉任务**：实景/总图重点标注 + 价值层级金字塔（区分成交门槛/选择优势/溢价理由）")
        lines.append("")
        page_no += 1

    # 主题方向比选
    if story_doc.get("主题方向"):
        lines.append(f"---")
        lines.append(f"## P{page_no:02d} 主题方向比选与推荐")
        lines.append(f"- **推荐主题**：`{story_doc.get('推荐主题ID', '')}` {rec_theme.get('主题', '')}")
        lines.append(f"- **推荐说明**：{story_doc.get('推荐说明', '')}")
        lines.append(f"- **验证状态**：{story_doc.get('验证状态', '')}")
        for t in story_doc.get("主题方向", []):
            tag = "【推荐】" if t.get("ID") == story_doc.get("推荐主题ID") else "【备选/舍弃】"
            lines.append(f"- {tag} `{t.get('ID')}` **{t.get('主题')}**")
            lines.append(f"  - 核心判断：{t.get('核心判断', '')}")
            lines.append(f"  - 产品承接：{t.get('产品承接', '')}")
            lines.append(f"  - 成立条件：{t.get('成立条件', '')}｜取舍理由：{t.get('取舍理由', '')}")
        lines.append("- **视觉任务**：主视觉情绪板 + 方案比选矩阵")
        lines.append("")
        page_no += 1

    # 章节逐页展开
    for ch in story_doc.get("章节", []):
        lines.append(f"---")
        lines.append(f"## P{page_no:02d} 章节 {ch.get('ID', '')}：{ch.get('标题', '')}")
        lines.append(f"- **本页核心判断**：{ch.get('核心判断', '')}")
        lines.append(f"- **图文任务**：{ch.get('图文任务', '')}")
        lines.append(f"- **承接下一章**：{ch.get('承接', '')}")
        ev_ids = ch.get("证据ID", [])
        if ev_ids:
            ev_desc = [f"{eid}({evidence_map.get(eid, {}).get('状态', '未知')}: {evidence_map.get(eid, {}).get('主张', '')})" for eid in ev_ids]
            lines.append(f"- **支撑证据**：{'；'.join(ev_desc)}")
        for aid in ch.get("论证ID", []):
            arg = arg_map.get(aid)
            if not arg:
                continue
            lines.append(f"- **关联论证单元 `{aid}`（{arg.get('审阅结论', '')}）**：{arg.get('问题', '')}")
            ex = arg.get("原文摘录", {})
            lines.append(f"  - 事实与边界：{ex.get('事实与边界', '')}")
            lines.append(f"  - 解释与比较：{ex.get('解释与比较', '')}")
            lines.append(f"  - 项目决策：{ex.get('项目决策', '')}")
            if arg.get("条件与分叉"):
                lines.append(f"  - 改判分叉：{arg.get('条件与分叉', '')}")
        lines.append("")
        page_no += 1

    # 经营情景摘要（如有）
    if finance_res and isinstance(finance_res.get("情景"), list):
        lines.append(f"---")
        lines.append(f"## P{page_no:02d} 经营测算与现金流边界")
        for sc in finance_res["情景"]:
            lines.append(
                f"- **情景「{sc.get('名称', '')}」**：资金可行={sc.get('资金可行')}｜"
                f"最低可用现金={sc.get('最低可用现金')}万元｜最大储备缺口={sc.get('最大储备缺口')}万元"
            )
        lines.append("- **视觉任务**：月度现金流与库存去化双轴图 + 关键假设提示框")
        lines.append("")
        page_no += 1

    # 传播延展与执行落地
    if story_doc.get("传播延展"):
        lines.append(f"---")
        lines.append(f"## P{page_no:02d} 传播延展与客户验证动作")
        for ext in story_doc["传播延展"]:
            lines.append(f"- **场景：{ext.get('场景', '')}（受众：{ext.get('受众', '')}）**")
            lines.append(f"  - 表达主张：{ext.get('表达', '')}")
            lines.append(f"  - 现场证明动作：{ext.get('证明动作', '')}")
            lines.append(f"  - 下一步验证：{ext.get('下一步', '')}")
        lines.append("- **视觉任务**：横向时间轴 × 纵向业务线（品牌/产品展示/案场体验/渠道）")
        lines.append("")

    return "\n".join(lines)


def main() -> int:
    p = argparse.ArgumentParser(description="将 11.4 策略底稿导出为标准汇报结构稿 Markdown")
    p.add_argument("--目录", type=Path, required=True, help="项目工作目录")
    p.add_argument("--输出", type=Path, help="输出 Markdown 路径（默认：<目录>/汇报结构稿.md）")
    args = p.parse_args()

    project_dir = args.目录.expanduser().resolve()
    out_path = args.输出.expanduser().resolve() if args.输出 else project_dir / "汇报结构稿.md"
    content = build_deck_outline(project_dir)
    out_path.write_text(content, encoding="utf-8")
    print(f"已生成汇报结构稿：{out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
