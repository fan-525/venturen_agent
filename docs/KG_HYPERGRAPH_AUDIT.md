# 知识图谱与超图现状审计

审计时间：2026-04-10

这份文档不是概念说明，而是基于当前仓库实际代码和数据的结构盘点。

## 1. 当前知识图谱相关文件

### 1.1 KG 核心代码

| 文件 | 作用 |
| --- | --- |
| `kg/kg_schema.py` | Neo4j 标签与关系类型的 schema 定义 |
| `kg/kg_query.py` | KG 查询入口；同时负责加载本地 `data/kg_data/*.json` |
| `kg/vector_retrieval.py` | KG 语义检索与项目片段检索 |
| `kg/kg_data_import.py` | 导入 Neo4j |
| `kg/kg_cypher.py` | Cypher 查询模板 |
| `kg/neo4j_config.py` | Neo4j 连接配置 |

### 1.2 当前本地图谱数据文件

| 文件 | 当前条数 | 含义 |
| --- | ---: | --- |
| `data/kg_data/artifact.json` | 17 | 产物/模板类节点 |
| `data/kg_data/case.json` | 57 | 本地案例节点 |
| `data/kg_data/case_template.json` | 1 | 案例模板节点 |
| `data/kg_data/concept.json` | 211 | 概念节点 |
| `data/kg_data/method.json` | 40 | 方法节点 |
| `data/kg_data/metric.json` | 37 | 指标节点 |
| `data/kg_data/mistake.json` | 85 | 常见错误节点 |
| `data/kg_data/playbook.json` | 7 | 策略/打法节点 |
| `data/kg_data/project.json` | 63 | 项目节点 |
| `data/kg_data/rule.json` | 25 | 规则节点 |
| `data/kg_data/task.json` | 13 | 任务节点 |
| `data/kg_data/exemplified_by_relation.json` | 299 | 案例映射关系 |
| `data/kg_data/measured_by_relation.json` | 24 | 指标关系 |
| `data/kg_data/produces_relation.json` | 16 | 产出关系 |
| `data/kg_data/related_to_relation.json` | 80 | 相关关系 |
| `data/kg_data/uses_relation.json` | 38 | 使用关系 |

## 2. 当前真正生效的 KG 节点类型

当前管理员端 KG 视图读取的是 `query_client.local_nodes`，也就是 `data/kg_data/*.json` 里实际被加载的节点 bucket。

当前实际加载到系统中的节点类型只有 11 类：

1. `artifact`
2. `case`
3. `case_template`
4. `concept`
5. `method`
6. `metric`
7. `mistake`
8. `playbook`
9. `project`
10. `rule`
11. `task`

对应数量：

| 节点类型 | 数量 |
| --- | ---: |
| `concept` | 211 |
| `mistake` | 85 |
| `project` | 63 |
| `case` | 57 |
| `method` | 40 |
| `metric` | 37 |
| `rule` | 25 |
| `artifact` | 17 |
| `task` | 13 |
| `playbook` | 7 |
| `case_template` | 1 |

## 3. 当前真正生效的 KG 关系类型

当前本地 JSON 中实际加载到系统的关系 bucket 只有 5 类：

1. `exemplified_by_relation`
2. `measured_by_relation`
3. `produces_relation`
4. `related_to_relation`
5. `uses_relation`

对应数量：

| 关系类型 | 数量 |
| --- | ---: |
| `exemplified_by_relation` | 299 |
| `related_to_relation` | 80 |
| `uses_relation` | 38 |
| `measured_by_relation` | 24 |
| `produces_relation` | 16 |

## 4. 当前 KG schema 与本地数据的结构错位

`kg/kg_schema.py` 里声明的 Neo4j 节点标签有 12 类：

- `Concept`
- `Method`
- `Task`
- `Artifact`
- `Metric`
- `Case`
- `Mistake`
- `RubricItem`
- `Evidence`
- `UserProfile`
- `Project`
- `Rule`

但当前本地 JSON 真正存在并被加载的并不是这 12 类，而是前面那 11 类。

主要错位点有 5 个：

1. schema 里声明了 `RubricItem`，但本地 `data/kg_data/` 里没有对应 `rubricitem.json`
2. schema 里声明了 `Evidence`，但本地没有 `evidence.json`
3. schema 里声明了 `UserProfile`，但本地没有 `userprofile.json`
4. 本地有 `playbook.json`，但 schema 里没有 `Playbook`
5. 本地有 `case_template.json`，但它不是稳定的一等知识节点类型

这意味着：你现在的“图谱类型数量”不仅偏少，而且 ontology 本身还没有完全收口。

## 5. 当前超图相关文件

### 5.1 超图核心代码

| 文件 | 作用 |
| --- | --- |
| `hypergraph/hypergraph_schema.py` | 超边 schema、规则到超边映射、规则元数据 |
| `hypergraph/consistency_check.py` | 超图一致性诊断主逻辑 |
| `hypergraph/hypergraph_visual.py` | 超图可视化 |
| `hypergraph/hyperedge_types.py` | 旧版超边类型抽象 |
| `hypergraph/rule_optimize.py` | 规则优化 |
| `hypergraph/rule_report.py` | 规则报告 |

### 5.2 超图数据文件

| 文件 | 作用 |
| --- | --- |
| `data/hypergraph_data/hyper_nodes.json` | 超图节点数据 |
| `data/hypergraph_data/hyper_edges.json` | 超图边数据 |
| `data/hypergraph_data/rules.json` | 规则命中记录 |
| `data/hypergraph_data/case_summary.json` | 案例摘要 |

## 6. 当前超图规模

基于 `hypergraph/hypergraph_schema.py`，当前系统内置：

- 超边 schema：22 条
- 规则：25 条
- 超图语义节点标签：30 个

当前 30 个超图语义节点标签是：

- 客户细分
- 用户画像
- 价值主张
- 渠道
- 收入
- 成本
- 关键资源
- 核心假设
- 验证方法
- 数据指标
- 调研数据
- 结论
- 市场规模
- 盈利模型
- 增长路径
- 里程碑
- 合规伦理
- 竞品对比
- 创新点
- 团队分工
- 供应链
- 服务机制
- 现金流
- 支付意愿
- 定价策略
- 样本设计
- 授权边界
- 备选方案
- 证据附件
- 痛点陈述

## 7. 关键结论

### 7.1 你现在看到“只有 11 类节点”并不是错觉

这是事实。

管理员端 KG 面板当前看的就是本地图谱 `data/kg_data/*.json`，这一层只有 11 类节点 bucket。

### 7.2 但系统并不是只有 11 个知识维度

你的系统其实已经有两套结构：

1. KG：偏“检索与引用”
2. 超图：偏“诊断与一致性规则”

问题在于这两套结构没有真正融合成一张统一的“可解释知识图谱”。

### 7.3 这正是你现在功能不够强的核心原因

你要的目标是：

- 为什么命中本地项目
- 为什么命中本地案例
- 命中到项目的哪一片段
- 沿着什么关系一步步定位过去
- 最终在前端用图谱方式解释这条链

但当前系统里：

- KG 有案例/方法/规则/项目节点
- 超图有 30 个业务语义节点和 25 条规则
- 项目正文片段是向量检索结果

这三者还没有统一成一个“同构的 reasoning graph”

## 8. 为什么当前 11 类节点不够

如果你的目标只是“做一个能检索案例的问答系统”，11 类节点不一定绝对不够。

但如果你的目标是“真正构建结构化知识，并支持基于图谱的检索与推理，且能完整展示命中本地项目与案例的理由”，那当前结构明显不够。

至少还缺 4 类关键能力节点：

### 8.1 项目内结构节点

当前项目正文只是片段检索结果，不是真正的节点。

你还缺：

- `ProjectSection`
- `ProjectChunk`
- `EvidenceFragment`
- `FinancialItem`

### 8.2 评审与诊断节点

你现在有 `Rule` 和 `Mistake`，但还缺：

- `RubricDimension`
- `RubricCriterion`
- `RiskSignal`
- `RepairAction`

### 8.3 角色与使用过程节点

如果你要支撑学生/教师/管理员端联动和工作记录推理，还缺：

- `Student`
- `Teacher`
- `Class`
- `ConversationSession`
- `AgentRoute`

### 8.4 本地案例结构节点

案例现在太粗，只是 Case。

还缺：

- `CaseSnippet`
- `CaseEvidence`
- `CaseIndustry`
- `CaseStage`
- `CaseOutcome`

## 9. 下一步建议

### 建议一：先统一 ontology，不要继续把 KG 和超图分两套世界

这是第一优先级。

你应该把系统重构成三层统一知识结构：

1. **实体层**
   - Project
   - Case
   - Concept
   - Method
   - Rule
   - Mistake
   - Playbook
   - Task
   - Evidence
   - RubricDimension
   - Student / Teacher / Class

2. **项目片段层**
   - ProjectSection
   - ProjectChunk
   - CaseSnippet
   - EvidenceFragment
   - FinancialItem

3. **推理层**
   - HyperEdge
   - RiskSignal
   - RetrievalHit
   - MatchReason
   - RepairAction

### 建议二：把超图节点标签真正落到 KG 中，而不是只做规则检查

你现在超图里已经有 30 个很有价值的业务语义节点。

应该把它们变成 KG 的正式节点类型或正式 concept 子类，而不是只存在于 `hypergraph_schema.py` 里。

建议至少做两件事：

1. 把这 30 个超图语义节点作为标准业务 vocabulary 写入 KG
2. 给这些节点补 relation，例如：
   - `ProjectChunk -> MENTIONS -> 超图语义节点`
   - `Rule -> CHECKS -> 超图语义节点`
   - `Mistake -> BREAKS -> HyperEdge`
   - `RepairAction -> REPAIRS -> HyperEdge`

### 建议三：把“项目片段”正式图谱化

这是你后面能不能讲清楚“为什么命中当前项目”的关键。

当前只是 `search_project_semantic(...)` 命中片段，还不是图谱。

建议新增：

- `ProjectSection`
- `ProjectChunk`
- `ChunkEmbedding`
- `ChunkTag`

并建立：

- `Project -> HAS_SECTION -> ProjectSection`
- `ProjectSection -> HAS_CHUNK -> ProjectChunk`
- `ProjectChunk -> MENTIONS -> Concept/Method/Rule/HyperNode`
- `ProjectChunk -> SUPPORTS -> RubricDimension`
- `ProjectChunk -> TRIGGERS -> RiskSignal`

这样你在前端展示时，才能真正说：

`用户问题 -> 命中词 -> KG 节点 -> 当前项目 chunk -> 对应 rule / hyperedge -> 最终回答`

### 建议四：把“案例命中”拆成案例级和案例片段级

你现在 Case 太粗。

建议新增：

- `CaseSnippet`
- `CaseMetric`
- `CaseOutcome`
- `CaseFailure`

关系建议：

- `Case -> HAS_SNIPPET -> CaseSnippet`
- `CaseSnippet -> SUPPORTS -> Concept`
- `CaseSnippet -> SHOWS -> Method`
- `CaseSnippet -> PROVES -> Metric`
- `CaseSnippet -> AVOIDS -> Mistake`

这样你才不是“命中了某个案例”，而是“命中了案例里的哪个部分”。

### 建议五：把管理员端 KG 视图升级成“统一推理图”，不是只看静态图谱

你现在管理员端已经能看全局 KG 面貌，但下一步更关键的是：

1. 支持切换：
   - 全局结构图
   - 某个问题的命中推理图
   - 某个项目的局部知识图

2. 每次问答都保存：
   - query_terms
   - kg_hits
   - case_hits
   - project_chunk_hits
   - rule_hits
   - hyperedge_hits
   - reasoning_path

3. 前端展示链路：
   - 用户问题
   - 命中词
   - 命中的图谱节点
   - 命中的本地案例片段
   - 命中的项目片段
   - 对应超图断裂处
   - 最终回答

### 建议六：节点数量不是唯一指标，但你的类型覆盖面确实还不够

我不建议你单纯追求“节点类型越多越好”。

真正该追的是：

1. 是否能支撑项目命中解释
2. 是否能支撑案例命中解释
3. 是否能支撑超图断裂解释
4. 是否能支撑前端图谱回放

按你的目标，建议把当前 KG 节点类型从 11 类扩到 **20-28 类** 左右，优先补：

- `Evidence`
- `RubricDimension`
- `RubricCriterion`
- `ProjectSection`
- `ProjectChunk`
- `CaseSnippet`
- `FinancialItem`
- `RiskSignal`
- `RepairAction`
- `Student`
- `Teacher`
- `Class`

## 10. 最应该先做的 3 步

### 第一步

先统一 ontology：

- 把超图的 30 个语义节点并入 KG vocabulary
- 修正 schema 与本地 JSON 的错位
- 补齐 `Evidence / Rubric / ProjectChunk` 这三类缺口

### 第二步

把项目正文和案例正文 chunk 化、节点化：

- 不是只存 embedding
- 而是要让 chunk 也成为图节点

### 第三步

把每次检索的 reasoning path 持久化：

- 这样学生端、教师端、管理员端都能真正展示“为什么命中”

---

结论一句话：

**你现在不是“完全没有图谱”，而是“已经有 KG 和超图两套基础，但还没有融合成一张能支撑项目级检索推理解释的统一图谱”。**

