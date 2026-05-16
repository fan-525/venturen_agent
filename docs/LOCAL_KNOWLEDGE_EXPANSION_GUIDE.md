# 本地知识材料扩展规范

本文档回答两个问题：

1. 本地案例文本应该怎么扩
2. 扩完之后如何进入系统并在学生端命中

## 1. 功能触发路径

| 动作 | 路径 / 入口 | 命令 / 接口 | 说明 |
| --- | --- | --- | --- |
| 新增案例文本 | `data/corpus/award_materials_text/<竞赛类型>/<项目名称>/` | 手工创建目录并放入三份文本 | 本地知识扩库起点 |
| 使用 Prompt 生成草稿 | [LOCAL_KNOWLEDGE_GENERATION_PROMPTS.md](LOCAL_KNOWLEDGE_GENERATION_PROMPTS.md) | 手工复制 Prompt 给模型 | 生成结构化文本初稿 |
| 参考正文模板 | [LOCAL_KNOWLEDGE_TEXT_TEMPLATE.md](LOCAL_KNOWLEDGE_TEXT_TEMPLATE.md) | 手工整理或校改 | 统一文本结构 |
| 重建索引 | 仓库根目录 | `python tools/organize_award_local_knowledge.py` | 重建索引与目录清单 |
| 导入知识库 | 仓库根目录 / Swagger | `python -m ingest.import_award_local_corpus` 或 `POST /kg_query/import_award_corpus` | 写入 KG 运行数据并刷新服务 |

## 2. 扩展对象与目录规则

推荐目录：

```text
data/corpus/award_materials_text/
  挑战杯/
    项目名称/
      business_plan.txt
      pitch_ppt.txt
      research_report.txt
```

规则：

- 第一层是竞赛类型
- 第二层是项目名称
- 第三层固定为三份标准文本
- 不建议把多个项目混在同一目录

标准三件套：

- `business_plan.txt`
- `pitch_ppt.txt`
- `research_report.txt`

## 3. 扩库内容标准

如果希望学生端回答中能明确引用本地项目名，材料至少应具备以下特征：

- 项目名称明确，且三份材料都出现
- 有稳定的章节标题或页面标题
- 有数字、样本量、来源口径
- 有访谈原话或证据摘要
- 有结论边界，不把猜测写成事实

推荐重点补强内容：

1. 用户画像与问题场景
2. 市场规模测算口径
3. 收入模型与成本结构
4. 关键数据与阶段成果
5. 调研原话、样本结构、结论边界

系统更容易命中“短、准、带标签”的片段，而不是整篇散文式表述。

## 4. 操作说明

### 4.1 选择扩库对象

优先补充：

1. 与当前课堂项目赛道相近的案例
2. 证据完整、结构清晰的案例
3. 已包含市场、财务、调研、路演四类信息的案例

### 4.2 生成或整理三份文本

生成方式：

- 从原始 PDF、Word、PPT 抽取正文后人工整理
- 结合 [LOCAL_KNOWLEDGE_GENERATION_PROMPTS.md](LOCAL_KNOWLEDGE_GENERATION_PROMPTS.md) 让模型先产出结构化草稿

整理要求：

- `business_plan.txt` 聚焦商业计划结构
- `pitch_ppt.txt` 聚焦路演页面表达
- `research_report.txt` 聚焦调研方法与证据

### 4.3 存入标准目录

示例：

```text
data/corpus/award_materials_text/创新创业/校园夜间取件助手/business_plan.txt
data/corpus/award_materials_text/创新创业/校园夜间取件助手/pitch_ppt.txt
data/corpus/award_materials_text/创新创业/校园夜间取件助手/research_report.txt
```

### 4.4 重建索引并导入

```powershell
python tools/organize_award_local_knowledge.py
python -m ingest.import_award_local_corpus
```

如果后端已经启动，再调用：

```text
POST /kg_query/import_award_corpus
```

## 5. 推荐扩展顺序

建议按以下顺序逐步提升质量：

1. 先保证每个项目三份文本齐全
2. 再补章节标题、样本量、关键数字
3. 再补同赛道相似案例，形成对照样本
4. 最后补问卷摘要、访谈纪要、竞品分析等扩展材料

## 6. 质量检查清单

扩库完成前，至少确认：

- 三份文本都能看出项目名和材料类型
- 至少一份文本里有明确的样本量或关键数字
- 至少一份文本里有访谈原话或事实证据
- 没有把“未来计划”写成“已验证结论”
- 文件路径已进入 `data/corpus/award_materials_index.json`

## 7. 配套文档

- 本地案例库维护：[LOCAL_DATABASE_MAINTENANCE.md](LOCAL_DATABASE_MAINTENANCE.md)
- 生成 Prompt：[LOCAL_KNOWLEDGE_GENERATION_PROMPTS.md](LOCAL_KNOWLEDGE_GENERATION_PROMPTS.md)
- 正文模板：[LOCAL_KNOWLEDGE_TEXT_TEMPLATE.md](LOCAL_KNOWLEDGE_TEXT_TEMPLATE.md)
- KG 开发文档：[KG_DEV_DOC.md](KG_DEV_DOC.md)
