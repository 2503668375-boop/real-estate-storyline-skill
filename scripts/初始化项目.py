#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""11.4 项目初始化与指纹同步脚手架。

用法：
  # 1. 初始化项目目录（支持三档模式：专项建议 / 卖点体系 / 完整故事线）
  python3 scripts/初始化项目.py --目录 ./某项目 --项目名 "某某府" --模式 完整故事线 --阶段 前策定位

  # 2. 同步正文、成品、逐页截图及素材指纹，证据台账保持原样
  python3 scripts/初始化项目.py --目录 ./某项目 --刷新指纹
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
import tempfile
from pathlib import Path


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, data: dict, overwrite: bool = False) -> None:
    if path.exists() and not overwrite:
        return
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_text(path: Path, text: str, overwrite: bool = False) -> None:
    if path.exists() and not overwrite:
        return
    path.write_text(text, encoding="utf-8")


def refresh_digests(project_dir: Path) -> int:
    """只重算实际文件的指纹。先读取全部记录，避免坏 JSON 造成部分更新。"""
    names = ("表达验收.json", "论证展开审阅.json", "成品验收.json", "页面内容记录.json")
    docs, updated, skipped = {}, [], []
    for name in names:
        path = project_dir / name
        if path.is_symlink():
            raise ValueError(f"拒绝写入链接指向的验收记录 {name}")
        if path.is_file():
            doc = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(doc, dict):
                raise ValueError(f"{name} 顶层须为对象")
            docs[name] = doc
    product = docs.get("成品验收.json", {}).get("文件")
    dirty = set()

    def sync(row, key, source, label):
        path = project_dir / source if isinstance(source, str) and source.strip() else None
        if not path or not path.is_file() or not path.stat().st_size:
            skipped.append(f"{name} {label} 文件缺失或为空，保留原值（{source}）")
            return
        digest = sha256_file(path)
        if row.get(key) != digest:
            row[key] = digest
            dirty.add(name)
            updated.append(f"{name} {label}.{key} ← {source} ({digest[:12]}…)")

    for name, doc in docs.items():
        if name in names[:2]:
            sync(doc, "SHA256", doc.get("稿件文件"), "正文")
            continue
        qa = name == "成品验收.json"
        sync(doc, "SHA256" if qa else "成品SHA256", product, "主成品")
        group, field = ("页面", "截图") if qa else ("素材", "文件")
        rows = doc.get(group, [])
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ValueError(f"{name} {group}须为对象列表")
        for index, row in enumerate(rows, 1):
            sync(row, "SHA256", row.get(field), f"{group}[{index}]")

    for name in names:
        if name in dirty:
            path = project_dir / name
            with tempfile.NamedTemporaryFile(mode="w", dir=project_dir, encoding="utf-8", delete=False) as f:
                json.dump(docs[name], f, ensure_ascii=False, indent=2, allow_nan=False)
                f.write("\n")
            Path(f.name).replace(path)
    for line in skipped:
        print("[跳过]", line)
    for line in updated:
        print("[更新]", line)
    print(f"更新 {len(updated)} 项，跳过 {len(skipped)} 项。仅同步指纹，变更后请重新审阅正文和实际页面。")
    return 0


def init_project(
    project_dir: Path,
    project_name: str,
    mode: str,
    stage: str,
    with_finance: bool,
    with_graphic: bool,
    overwrite: bool,
) -> int:
    project_dir.mkdir(parents=True, exist_ok=True)
    today = dt.date.today().isoformat()

    responsibility = [mode]
    modules = ["价值"]
    if mode == "完整故事线":
        modules = ["价值", "故事线"]
    if with_finance:
        modules.append("经营")
    if with_graphic:
        responsibility.append("图文提案")
        modules.append("成品")

    # 1. 项目决策卡.json
    write_json(
        project_dir / "项目决策卡.json",
        {
            "版本": "11.0",
            "技能版本": "11.4",
            "项目": project_name,
            "基准日": today,
            "阶段": stage,
            "本轮任务": f"{project_name} {mode}",
            "交付责任": responsibility,
            "目标优先级": ["填写核心经营目标，如：流速优先/货值最大化/现金流安全"],
            "可改项": ["填写本阶段可调整项，如：产品展示、价格策略、传播主张"],
            "锁定项": ["填写本阶段已锁定项，如：规划指标、主力户型面积"],
            "需输出模块": modules,
            "责任人与权限": "策划研究阶段，未获最终调价或发布授权",
            "决策状态": "探索",
            "项目本体": {
                "指标底数": {
                    "用地面积_㎡": None, "容积率": None, "计容总建面_㎡": None,
                    "商品可售建面_㎡": None, "回迁面积_㎡": None, "公配面积_㎡": None,
                },
                "物理口径说明": "",
                "四层透视": {
                    "权属指标": "填写宗地权属和商回、公配构成",
                    "红线与四至界面": "填写四至道路、邻楼、退线和噪声来源",
                    "景观视野高度分界": "填写各朝向遮挡高度及可见楼层区间",
                    "分期与建筑抓手": "填写分期、配建落位和关键工程限制",
                },
            },
            "策略复核": {
                "状态": "未完成",
                "复核人": "",
                "日期": "",
                "意见": "",
            },
        },
        overwrite,
    )

    # 2. 原始资料占位 + 证据台账.json
    sources_dir = project_dir / "资料库"
    sources_dir.mkdir(exist_ok=True)
    sample_source = sources_dir / "项目基础资料.txt"
    write_text(
        sample_source,
        f"【项目基础资料占位】\n项目：{project_name}\n记录日：{today}\n请在此补充项目规划指标、竞品实调或客户访谈原文。\n",
        overwrite,
    )
    write_json(
        project_dir / "证据台账.json",
        {
            "版本": "11.0",
            "证据": [
                {
                    "ID": "E1",
                    "主张": "填写该证据支持的具体事实",
                    "类型": "项目资料",
                    "状态": "待核验",
                    "日期": today,
                    "适用范围": project_name,
                    "来源文件": "资料库/项目基础资料.txt",
                }
            ],
        },
        overwrite,
    )

    # 3. 方案正文.md
    manuscript_path = project_dir / "方案正文.md"
    write_text(
        manuscript_path,
        f"# {project_name} · {mode}\n\n"
        f"> 基准日：{today} | 阶段：{stage} | 状态：草稿\n\n"
        f"## 一、决策问题与边界\n\n"
        f"（写清本轮要赢得什么客户选择、最强替代是什么、可改与锁定项在哪里。）\n\n"
        f"## 二、项目本体底数验算与四层微观透视\n\n"
        "核对用地面积 × 容积率与计容总建面，拆分商品可售、回迁、公配。列公示来源、偏差及待核条件。\n\n"
        "1. 权属指标（宗地边界、权利与面积构成）\n"
        "2. 红线与四至界面（标注真实总图、周边楼高、退线与噪声）\n"
        "3. 景观视野高度分界（按朝向和遮挡剖面说明受益范围）\n"
        "4. 分期与建筑抓手（一期联动、配建落位、坡道与消防限制）\n\n"
        f"## 三、市场、客户与竞争判断\n\n"
        f"（用论证单元展开：具体材料 → 机制解释 → 比较与反方 → 本案决策 → 成立边界。）\n\n"
        f"## 四、项目特征与核心价值取舍\n\n"
        f"（说明主卖点、支撑卖点、基础门槛及明确舍弃项。）\n\n"
        f"## 五、故事线主题与产品/营销承接\n\n"
        f"（写出实际主题、宣言、关键体验与下一步动作，不止于提纲。）\n\n"
        "## 六、经营落地与改判条件\n\n"
        "（按任务说明价格、货量、推售动作及何时调整。）\n",
        overwrite,
    )
    manuscript_hash = sha256_file(manuscript_path)

    # 4. 价值决策底稿.json
    value_doc = {
        "版本": "11.0",
        "价值": [
            {
                "ID": "V1",
                "主张": "填写核心购买理由（用平实中文说明客户得到什么）",
                "角色": "选择优势",
                "目标客户": "填写具体客群及资产/家庭特征",
                "客户任务": "填写客户本次换房/置业要解决的核心任务",
                "证据ID": ["E1"],
                "可用机制": "说明资源或设计如何转化为可感知结果",
                "竞争替代": "说明客户不买本案时的最强替代品",
                "客户代价": "说明客户为此付出的总价、通勤或其他妥协",
                "项目取舍": "说明本案为了守住该优势放弃了什么",
                "成本兑现": "说明实现与运维责任归属",
                "溢价状态": "待验证",
                "表达方向": "填写后续创意转译方向",
                "验证计划": "填写带价测试或客户验证方式",
                "失效条件": "写明何种情况出现时需改判",
            }
        ],
    }
    if mode in ("卖点体系", "完整故事线"):
        value_doc["价值"][0]["特征ID"] = ["F1"]
        value_doc["项目特征"] = [
            {
                "ID": "F1",
                "事实": "填写客观项目特征",
                "突出关系": "说明该特征与周边/生活的关系",
                "适用范围": "全盘或特定楼栋/户型",
                "限制": "如实写明短板或约束条件",
                "客户意义": "说明对目标客户的具体用处",
                "证据ID": ["E1"],
            }
        ]
        value_doc["卖点取舍"] = {
            "核心购买理由": "一句话说清客户为何选本案而不选最强替代",
            "主卖点ID": "V1",
            "推荐理由": "说明为何将其定为主卖点",
            "支撑卖点ID": [],
            "基础门槛ID": [],
            "主要反对理由": "写明客户最可能犹豫的原因",
            "舍弃项": "写明主动放弃不讲的卖点及原因",
        }
    write_json(project_dir / "价值决策底稿.json", value_doc, overwrite)

    # 5. 表达验收.json（卖点体系/完整故事线/图文提案均需要）
    if "价值" in modules or with_graphic:
        write_json(
            project_dir / "表达验收.json",
            {
                "稿件文件": "方案正文.md",
                "SHA256": manuscript_hash,
                "复核人": "待填写",
                "复核类型": "作者自审",
                "内容去AI": "待检查",
                "文学表达": "待检查",
                "重点句": ["填写从当前方案正文中摘出的有效原句"],
                "修改记录": "完成正文冷读后，记录具体删除的模板段落与改写内容",
                "复述记录": "如有客户或内部试读，如实记录；无则写明未做真实客研",
            },
            overwrite,
        )

    # 6. 完整故事线专属文件
    if mode == "完整故事线":
        write_json(
            project_dir / "故事线底稿.json",
            {
                "定位": "填写一句话项目定位",
                "市场机会": "写清当前市场尚未被充分满足的机会",
                "市场证据ID": ["E1"],
                "推荐主题ID": "T1",
                "推荐说明": "说明为何推荐该主题及舍弃其他方向的理由",
                "验证状态": "待客户带价验证",
                "主题方向": [
                    {
                        "ID": "T1",
                        "主题": "填写推荐主题",
                        "核心判断": "写清该主题背后的核心策略判断",
                        "特征ID": ["F1"],
                        "价值ID": ["V1"],
                        "证据ID": ["E1"],
                        "产品承接": "写清由哪些具体空间、动线或服务承接",
                        "视觉方向": "写清核心画面与图证方向",
                        "成立条件": "写明什么前提下主题成立",
                        "取舍理由": "写明排除了什么替代方向",
                    }
                ],
                "章节": [
                    {
                        "ID": "C1",
                        "标题": "第一章标题（带判断）",
                        "核心判断": "本章新增的策略判断",
                        "主题ID": "T1",
                        "价值ID": ["V1"],
                        "证据ID": ["E1"],
                        "论证ID": ["A1"],
                        "图文任务": "本章需要哪类地图/图纸/图表证明",
                        "承接": "本章结论如何推出下一章或下一步行动",
                    }
                ],
                "传播延展": [
                    {
                        "场景": "案场带看/首开传播",
                        "受众": "核心目标客群",
                        "主题ID": "T1",
                        "价值ID": ["V1"],
                        "证据ID": ["E1"],
                        "表达": "具体对外讲述方式或样稿主张",
                        "证明动作": "客户现场怎么亲眼验证",
                        "下一步": "验证后的跟进与迭代动作",
                    }
                ],
            },
            overwrite,
        )
        write_json(
            project_dir / "论证展开审阅.json",
            {
                "稿件文件": "方案正文.md",
                "SHA256": manuscript_hash,
                "复核人": "待填写",
                "复核类型": "作者自审",
                "任务覆盖": [
                    {
                        "用户要求": f"{project_name} 完整定位与故事线",
                        "论证ID": ["A1"],
                    }
                ],
                "论证单元": [
                    {
                        "ID": "A1",
                        "问题": "写清本单元回答的关键决策问题",
                        "章节ID": ["C1"],
                        "证据ID": ["E1"],
                        "原文摘录": {
                            "事实与边界": "从方案正文.md原样摘录事实与边界段落",
                            "解释与比较": "从方案正文.md原样摘录机制解释与竞品比较段落",
                            "项目决策": "从方案正文.md原样摘录本案具体决策段落",
                        },
                        "审阅结论": "未展开",
                        "审阅意见": "正文写完后按五项冷读填写具体审阅意见",
                        "条件与分叉": "若为有条件展开，写明外部证据如何改变选择",
                    }
                ],
            },
            overwrite,
        )

    # 7. 可选：经营价格底稿.json
    if with_finance:
        ym = today[:7]
        write_json(
            project_dir / "经营价格底稿.json",
            {
                "版本": "11.0",
                "金额单位": "万元",
                "年折现率": 0.10,
                "基准情景": "基准",
                "情景": [
                    {
                        "名称": "基准",
                        "参数证据ID": ["E1"],
                        "期初": {
                            "受限现金": 0,
                            "可用现金": 0,
                            "融资余额": 0,
                            "可售库存": 0,
                            "股东投入占用": 0,
                        },
                        "月份": [
                            {
                                "月份": ym,
                                "新增可售": 0,
                                "新增签约": 0,
                                "退订回补": 0,
                                "转不可售": 0,
                                "缺省现金项为零": True,
                                "客户入受限": 0,
                                "监管拨付": 0,
                                "受限项目支出": 0,
                                "可用项目支出": 0,
                            }
                        ],
                    }
                ],
            },
            overwrite,
        )

    actual = json.loads((project_dir / "项目决策卡.json").read_text(encoding="utf-8"))
    print(f"项目目录：{project_dir} | 技能版本：{actual.get('技能版本','11.0')} | 数据版本：{actual.get('版本')}")
    print(f"交付责任：{actual.get('交付责任')} | 需输出模块：{actual.get('需输出模块')}")
    print("下一步：补齐资料与方案正文.md → 完善底稿 JSON → 运行 --刷新指纹 → 运行 scripts/审查最终交付.py")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="11.4 地产故事线项目初始化与指纹同步工具")
    p.add_argument("--目录", type=Path, required=True, help="项目工作目录")
    p.add_argument("--项目名", default="未命名项目", help="项目名称")
    p.add_argument("--模式", choices=["专项建议", "卖点体系", "完整故事线"], default="完整故事线", help="交付档位")
    p.add_argument("--阶段", default="前策定位", help="项目阶段（如：拿地研判/前策定位/首开营销/现房尾盘）")
    p.add_argument("--含经营", action="store_true", help="同时生成经营价格底稿骨架")
    p.add_argument("--含图文", action="store_true", help="将交付责任扩展为图文提案")
    p.add_argument("--覆盖", action="store_true", help="覆盖已存在文件")
    p.add_argument("--刷新指纹", action="store_true", help="仅更新正文、成品、截图、素材的 SHA256，保留证据台账")
    args = p.parse_args()

    target = args.目录.expanduser().resolve()
    if args.刷新指纹:
        try:
            return refresh_digests(target)
        except (OSError, ValueError) as exc:
            print(f"刷新指纹失败：{exc}", file=sys.stderr)
            return 1
    return init_project(
        target,
        args.项目名,
        args.模式,
        args.阶段,
        args.含经营,
        args.含图文,
        args.覆盖,
    )


if __name__ == "__main__":
    sys.exit(main())
