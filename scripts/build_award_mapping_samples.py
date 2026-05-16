import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ingest.import_award_pdfs import HYPEREDGE_SCHEMAS, NODE_SCHEMAS, RELATION_SCHEMAS, RULE_META


OUTPUT_PATH = Path("data/report/award_material_mapping.xlsx")


def build_samples():
    node_names = sorted({node for schema in HYPEREDGE_SCHEMAS for node in schema.nodes})
    material_types = [
        "business_plan",
        "pitch_ppt",
        "research_report",
        "survey_report",
        "proposal",
        "other",
    ]

    instructions = [
        {
            "sheet_name": "materials",
            "required": "是",
            "one_row_per": "每个源文件 1 行",
            "purpose": "定义案例主信息，决定是否导入、项目摘要、概念标签和质量分。",
            "key_columns": "source_file / project_name / material_type / award_level / is_useful / quality_score / summary / concepts",
            "notes": "source_file 必须唯一；is_useful=false 的行不会进入最终案例库。",
        },
        {
            "sheet_name": "hyper_nodes",
            "required": "建议",
            "one_row_per": "每个源文件 x 每个超图节点 1 行",
            "purpose": "补齐项目在超图里的节点值，例如客户细分、价值主张、市场规模、里程碑等。",
            "key_columns": "source_file / node_name / node_value",
            "notes": "node_name 必须来自 enum_hyperedges_and_nodes 工作表中的 node_name。",
        },
        {
            "sheet_name": "hyper_edges",
            "required": "建议",
            "one_row_per": "每个源文件 x 每个超边 1 行",
            "purpose": "人工判断该项目在某个超边上是否闭环。",
            "key_columns": "source_file / edge_type / status / related_nodes / reason",
            "notes": "status 只能填 closed 或 broken；related_nodes 用顿号或逗号分隔。",
        },
        {
            "sheet_name": "rules",
            "required": "建议",
            "one_row_per": "每个源文件 x 每条规则 1 行",
            "purpose": "标注 H1-H25 是否命中，用于案例反例、风险诊断和规则库。",
            "key_columns": "source_file / rule_id / severity / hit / reason / evidence",
            "notes": "hit 建议填 TRUE/FALSE；evidence 尽量写原文证据片段。",
        },
        {
            "sheet_name": "kg_nodes",
            "required": "可选",
            "one_row_per": "每个自定义知识节点 1 行",
            "purpose": "补充 Concept/Method/Metric/Project/Case/Rule 等图谱节点。",
            "key_columns": "source_file / node_type / name / evidence",
            "notes": "node_type 必须来自 enum_kg_types 工作表中的 node_type。",
        },
        {
            "sheet_name": "kg_relations",
            "required": "可选",
            "one_row_per": "每条知识关系 1 行",
            "purpose": "补充节点之间的关系，如 USES / MEASURED_BY / RELATED_TO。",
            "key_columns": "source_file / source_type / source / target_type / target / relation_type / evidence",
            "notes": "source_type/target_type 必须与 kg_nodes 中节点类型一致；relation_type 必须来自 enum_kg_types。",
        },
    ]

    samples = [
        {
            "competition": "互联网+",
            "source_file": "互联网+/智农云眼.pdf",
            "source_text_path": "data/corpus/award_materials_text/internet_plus/智农云眼.txt",
            "project_name": "智农云眼",
            "material_type": "business_plan",
            "award_level": "国赛银奖",
            "summary": "面向种植大户与合作社的病虫害监测与预警平台，结合边缘设备和SaaS看板提供识别、预警与巡检闭环。",
            "concepts": "智慧农业、病虫害识别、SaaS、TAM、SAM、SOM",
            "quality_score": 92,
            "concept_node": "智慧农业SaaS",
            "method_node": "田间访谈+试点验证",
            "metric_node": "预警准确率",
            "node_values": {
                "价值主张": "降低巡检成本并提前发现病虫害风险",
                "供应链": "边缘摄像头供应商与云服务厂商",
                "关键资源": "算法团队、田间试点基地、合作社渠道",
                "创新点": "低成本边缘识别加预警工单联动",
                "合规伦理": "农田数据采集已取得合作社授权，不采集个人隐私",
                "团队分工": "算法负责人、产品负责人、农业场景负责人、商务负责人",
                "增长路径": "县域试点到合作社复制再到农资渠道联营",
                "备选方案": "设备缺货时改用手机巡检版本",
                "定价策略": "按年订阅加设备服务包收费",
                "客户细分": "种植大户、合作社、农技站",
                "市场规模": "以县域合作社数量和亩均服务费拆解SAM与SOM",
                "成本": "硬件折旧、模型维护、交付与售后成本",
                "授权边界": "试点协议约定田间图像使用范围",
                "支付意愿": "合作社愿为减损与节省巡检人力支付年费",
                "收入": "SaaS订阅费、设备服务费、增值巡检服务费",
                "数据指标": "识别准确率、误报率、续费率、亩均节损额",
                "服务机制": "工单响应、驻场培训、季度复盘",
                "样本设计": "3个县域试点，12家合作社对照观察",
                "核心假设": "合作社愿为可量化减损效果持续付费",
                "渠道": "农技推广站、合作社负责人、农资渠道",
                "现金流": "首年设备预付款覆盖交付成本，续费构成正现金流",
                "用户画像": "重视减损、缺乏专业巡检能力的合作社负责人",
                "痛点陈述": "人工巡检慢、漏检高、病虫害爆发后损失大",
                "盈利模型": "订阅费加服务费双轮驱动",
                "竞品对比": "对比传统人工巡检、通用监测设备、单点识别App",
                "结论": "试点合作社认可减损效果，续费意愿较高",
                "证据附件": "试点纪要、识别报表、续费访谈摘录",
                "调研数据": "完成18位合作社负责人访谈与3个月试点数据",
                "里程碑": "完成MVP、县域试点、区域渠道签约和标准化复制",
                "验证方法": "试点前后对比加对照田块跟踪",
            },
        },
        {
            "competition": "挑战杯",
            "source_file": "挑战杯/织语守艺.pdf",
            "source_text_path": "data/corpus/award_materials_text/challenge_cup/织语守艺.txt",
            "project_name": "织语守艺",
            "material_type": "research_report",
            "award_level": "省赛特等奖",
            "summary": "聚焦少数民族织锦技艺传承困境，通过田野调查、传承人口述史与文旅试点提出活化路径。",
            "concepts": "非遗保护、田野调查、乡村振兴、用户画像、服务设计",
            "quality_score": 90,
            "concept_node": "非遗活化路径",
            "method_node": "田野调查与口述史访谈",
            "metric_node": "传承参与率",
            "node_values": {
                "价值主张": "提升传承参与度并形成可持续非遗活化方案",
                "供应链": "文旅合作方、研学机构、材料工作室",
                "关键资源": "田野调查团队、当地传承人网络、文旅试点资源",
                "创新点": "口述史、研学产品和数字档案联动方案",
                "合规伦理": "口述史与图像采集均签署知情同意与授权书",
                "团队分工": "调查负责人、数据分析负责人、设计转化负责人、联络负责人",
                "增长路径": "村落试点到县域复制再到文旅课程嵌入",
                "备选方案": "线下研学受限时转为线上数字课程",
                "定价策略": "研学课程按团收费，数字课程按期收费",
                "客户细分": "地方文旅部门、研学机构、非遗传承人群体",
                "市场规模": "按县域研学需求与文旅合作预算估算可服务市场",
                "成本": "调研、课程开发、活动执行与平台维护成本",
                "授权边界": "影像、织样与口述材料分级授权",
                "支付意愿": "文旅部门愿为可落地传播与课程产品采购服务",
                "收入": "课程服务费、联名活动费、数字内容授权费",
                "数据指标": "参与人数、复购率、传承人满意度、传播触达量",
                "服务机制": "调研反馈会、课程迭代与合作复盘",
                "样本设计": "2个县域、7个村落、36位传承人与91位受众样本",
                "核心假设": "非遗传承困境核心在于参与门槛高与传播机制断裂",
                "渠道": "高校实践基地、文旅部门、研学机构",
                "现金流": "前期以项目经费支撑，课程服务收入覆盖后续运营",
                "用户画像": "需要兼顾传承、传播与收益的基层非遗组织者",
                "痛点陈述": "传承人老龄化、年轻人参与低、传统展示方式转化弱",
                "盈利模型": "服务费加课程费加授权费",
                "竞品对比": "对比传统静态展陈、一次性文创售卖、单次研学活动",
                "结论": "系统化内容转化与合作机制比单次活动更能提升参与率",
                "证据附件": "访谈纪要、调查问卷、课程试点反馈",
                "调研数据": "形成田野笔记、访谈录音整理与问卷统计表",
                "里程碑": "完成调研、共创方案、试点课程和县域推广",
                "验证方法": "前后测调查加试点复盘加焦点小组讨论",
            },
        },
        {
            "competition": "创新创业",
            "source_file": "创新创业/校园能碳管家.pdf",
            "source_text_path": "data/corpus/award_materials_text/innovation_entrepreneurship/校园能碳管家.txt",
            "project_name": "校园能碳管家",
            "material_type": "business_plan",
            "award_level": "校赛金奖",
            "summary": "面向高校后勤的建筑能耗监测与节能运营平台，通过仪表接入、异常预警和节能复盘降低综合能耗。",
            "concepts": "智慧校园、节能管理、B2B SaaS、单位经济、现金流",
            "quality_score": 91,
            "concept_node": "高校节能SaaS",
            "method_node": "后勤访谈加楼宇试运行",
            "metric_node": "单楼节能率",
            "node_values": {
                "价值主张": "帮助高校后勤以低改造成本持续降低楼宇能耗",
                "供应链": "电表与网关供应商、集成实施商",
                "关键资源": "楼宇数据接入能力、节能分析算法、校园标杆案例",
                "创新点": "异常告警与节能运营建议一体化",
                "合规伦理": "仅采集设备与楼宇能耗数据，不采集个人敏感信息",
                "团队分工": "产品经理、数据工程师、实施顾问、销售负责人",
                "增长路径": "单校试点到区域教育集团复制再到渠道合作",
                "备选方案": "无法接入旧表计时先使用人工抄表轻量版",
                "定价策略": "按楼宇或校区订阅并收取实施费",
                "客户细分": "高校后勤集团、校区能源管理中心",
                "市场规模": "按高校数量、平均校区数与平均合同额估算",
                "成本": "实施成本、数据接入、人力运维与客户成功成本",
                "授权边界": "与学校签署数据接入与保密协议",
                "支付意愿": "后勤部门愿为明确节能率和管理效率提升买单",
                "收入": "软件订阅费、实施费、节能顾问服务费",
                "数据指标": "单楼节能率、告警响应时效、续费率、客户获取成本",
                "服务机制": "月度运营复盘、客户成功经理、节能策略建议书",
                "样本设计": "2所高校、8栋楼宇、4个月试运行数据",
                "核心假设": "高校后勤更关注低改造成本与持续可视化节能效果",
                "渠道": "后勤协会、示范高校、校园服务集成商",
                "现金流": "实施费覆盖启动成本，续费与顾问服务形成稳定回款",
                "用户画像": "负责能耗KPI但缺数据抓手的高校后勤管理者",
                "痛点陈述": "能耗异常发现慢、节能复盘难、跨楼宇管理粗放",
                "盈利模型": "订阅费加实施费加顾问服务费",
                "竞品对比": "对比传统能源看板、单次节能改造、通用物联网平台",
                "结论": "平台化持续运营比一次性改造更容易形成续费",
                "证据附件": "试运行报表、后勤访谈纪要、节能复盘截图",
                "调研数据": "12位后勤负责人访谈与试点楼宇能耗日报",
                "里程碑": "试点上线、形成标杆案例、区域复制和渠道合作",
                "验证方法": "试点前后能耗对比加访谈满意度验证",
            },
        },
        {
            "competition": "世纪杯",
            "source_file": "世纪杯/精微智控.pdf",
            "source_text_path": "data/corpus/award_materials_text/century_cup/精微智控.txt",
            "project_name": "精微智控",
            "material_type": "research_report",
            "award_level": "校级初赛优秀项目",
            "summary": "面向智能精密制造场景的电子动态闭环调控系统，通过超快观测、加工数据库与闭环优化提升微纳制造精度、效率与稳定性。",
            "concepts": "智能制造、飞秒激光、闭环控制、精密加工、产学研转化",
            "quality_score": 93,
            "concept_node": "飞秒激光闭环智控",
            "method_node": "专家访谈+实验验证",
            "metric_node": "加工精度提升率",
            "node_values": {
                "价值主张": "帮助高端制造场景提升加工精度、缩短调参周期并形成闭环优化能力",
                "供应链": "激光器厂商、精密传感器供应商、控制系统集成方",
                "关键资源": "核心观测系统、实验平台、加工数据库、校企联合验证资源",
                "创新点": "电子动态观测、数据库驱动优化与加工闭环控制一体化",
                "合规伦理": "实验数据和合作验证均按校企协议使用，不涉及个人隐私信息",
                "团队分工": "技术负责人、算法负责人、系统集成负责人、产业对接负责人",
                "增长路径": "实验室样机验证到联合试用，再推进到典型制造企业复制",
                "备选方案": "若整套系统部署周期过长，先提供轻量化观测模块与工艺优化服务",
                "定价策略": "设备方案费加系统集成费加年度维护服务费",
                "客户细分": "精密制造企业、科研院所、重点实验室、先进制造平台",
                "市场规模": "按高端制造装备、实验平台和工艺优化服务需求拆解目标市场",
                "成本": "核心器件、系统集成、实验验证、人力研发与售后支持成本",
                "授权边界": "合作测试数据、工艺参数和设备接口按协议限定使用范围",
                "支付意愿": "客户愿为加工精度提升、调试效率提升和关键工艺突破支付费用",
                "收入": "系统销售收入、集成实施收入、维护服务收入、联合开发收入",
                "数据指标": "加工精度提升率、调参耗时下降率、良率提升幅度、系统稳定运行时长",
                "服务机制": "试用评估、上线培训、驻场支持、季度复盘和持续优化",
                "样本设计": "3类制造场景、6组工艺对照实验、联合试用反馈样本",
                "核心假设": "制造企业愿为可量化的精度和效率提升采购闭环调控系统",
                "渠道": "校企合作、产业论坛、专家推荐、示范项目转介绍",
                "现金流": "前期样机与集成款覆盖部署成本，后续服务和复制项目形成回款",
                "用户画像": "负责关键工艺突破与良率提升的研发主管或设备平台主管",
                "痛点陈述": "高精密制造中调参周期长、过程观测弱、加工优化依赖经验且难闭环",
                "盈利模型": "设备集成收入加维护服务收入加联合开发项目收入",
                "竞品对比": "对比传统离线检测方案、单点观测设备和纯人工经验调参方式",
                "结论": "项目在精密制造验证场景下显著提升加工精度和效率，具备初步产业化基础",
                "证据附件": "实验对比报告、专家意见、应用反馈、项目展示材料",
                "调研数据": "完成专家访谈、企业交流纪要与多轮实验验证记录",
                "里程碑": "完成样机验证、联合测试、场景优化和初步应用推广",
                "验证方法": "实验对照、专家评审、联合试用反馈和阶段复盘",
            },
        },
    ]

    materials_rows = []
    hyper_nodes_rows = []
    hyper_edges_rows = []
    rules_rows = []
    kg_nodes_rows = []
    kg_rel_rows = []

    for sample in samples:
        source_file = sample["source_file"]
        project_name = sample["project_name"]
        materials_rows.append(
            {
                "source_file": source_file,
                "source_text_path": sample["source_text_path"],
                "project_name": project_name,
                "material_type": sample["material_type"],
                "award_level": sample["award_level"],
                "is_useful": True,
                "quality_score": sample["quality_score"],
                "summary": sample["summary"],
                "concepts": sample["concepts"],
                "fill_example": f"{sample['competition']} 样板：可作为后续同类型项目录入参考。",
            }
        )

        for node_name in node_names:
            hyper_nodes_rows.append(
                {
                    "source_file": source_file,
                    "node_name": node_name,
                    "node_value": sample["node_values"].get(node_name, ""),
                    "fill_example": "建议写成一句可复核的结构化短句",
                }
            )

        for schema in HYPEREDGE_SCHEMAS:
            related_nodes = [node for node in schema.nodes if sample["node_values"].get(node, "").strip()]
            status = "closed" if len(related_nodes) == len(schema.nodes) else "broken"
            hyper_edges_rows.append(
                {
                    "source_file": source_file,
                    "edge_type": schema.edge_type,
                    "status": status,
                    "related_nodes": "、".join(related_nodes),
                    "reason": f"{sample['competition']} 样板：{schema.edge_type}{'已形成闭环' if status == 'closed' else '仍有节点缺失'}。",
                    "covered_rules": "、".join(schema.rules),
                }
            )

        for rid, meta in RULE_META.items():
            rules_rows.append(
                {
                    "source_file": source_file,
                    "rule_id": rid,
                    "severity": meta["severity"],
                    "hit": False,
                    "reason": "",
                    "evidence": "",
                    "rule_name": meta["name"],
                }
            )

        kg_nodes_rows.extend(
            [
                {"source_file": source_file, "node_type": "Project", "name": project_name, "evidence": f"{sample['competition']} 样板项目"},
                {"source_file": source_file, "node_type": "Concept", "name": sample["concept_node"], "evidence": sample["summary"][:60]},
                {"source_file": source_file, "node_type": "Method", "name": sample["method_node"], "evidence": sample["node_values"]["验证方法"]},
                {"source_file": source_file, "node_type": "Metric", "name": sample["metric_node"], "evidence": sample["node_values"]["数据指标"]},
            ]
        )
        kg_rel_rows.extend(
            [
                {
                    "source_file": source_file,
                    "source_type": "Project",
                    "source": project_name,
                    "target_type": "Method",
                    "target": sample["method_node"],
                    "relation_type": "USES",
                    "evidence": "项目使用该方法完成验证",
                },
                {
                    "source_file": source_file,
                    "source_type": "Method",
                    "source": sample["method_node"],
                    "target_type": "Metric",
                    "target": sample["metric_node"],
                    "relation_type": "MEASURED_BY",
                    "evidence": "该方法对应核心评估指标",
                },
            ]
        )

    enum_hyper_rows = []
    for schema in HYPEREDGE_SCHEMAS:
        for node in schema.nodes:
            enum_hyper_rows.append(
                {
                    "edge_type": schema.edge_type,
                    "node_name": node,
                    "covered_rules": "、".join(schema.rules),
                }
            )

    enum_kg_types = (
        [{"kind": "node_type", "value": node_type, "description": "图谱节点类型"} for node_type in NODE_SCHEMAS.keys()]
        + [{"kind": "relation_type", "value": rel_type, "description": "图谱关系类型"} for rel_type in RELATION_SCHEMAS]
        + [{"kind": "material_type", "value": item, "description": "素材类型枚举"} for item in material_types]
    )

    return {
        "instructions": pd.DataFrame(instructions),
        "materials": pd.DataFrame(materials_rows),
        "hyper_nodes": pd.DataFrame(hyper_nodes_rows),
        "hyper_edges": pd.DataFrame(hyper_edges_rows),
        "rules": pd.DataFrame(rules_rows),
        "kg_nodes": pd.DataFrame(kg_nodes_rows),
        "kg_relations": pd.DataFrame(kg_rel_rows),
        "enum_hyperedges_and_nodes": pd.DataFrame(enum_hyper_rows),
        "enum_kg_types": pd.DataFrame(enum_kg_types),
    }


def main():
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    book = build_samples()
    with pd.ExcelWriter(OUTPUT_PATH.as_posix(), engine="openpyxl") as writer:
        for sheet_name, frame in book.items():
            frame.to_excel(writer, sheet_name=sheet_name, index=False)
    print(OUTPUT_PATH.as_posix())


if __name__ == "__main__":
    main()
