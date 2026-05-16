# 本地案例库维护手册

本文档用于维护本地案例文本库，并把新增材料写入当前知识库运行数据。

适用对象：

- 负责补充案例库的实施人员
- 负责本地知识命中效果验证的教师或开发者
- 需要把文本语料同步到 KG 运行数据的维护人员

## 1. 功能触发路径

| 维护动作 | 触发路径 | 命令 / 接口 | 结果 |
| --- | --- | --- | --- |
| 新增案例文本 | `data/corpus/award_materials_text/<竞赛类型>/<项目名称>/` | 手工放入 `business_plan.txt`、`pitch_ppt.txt`、`research_report.txt` | 建立原始本地案例材料 |
| 重建本地文本索引 | 仓库根目录 | `python tools/organize_award_local_knowledge.py` | 重建 `data/corpus/award_materials_index.json` 和各目录 `_catalog.json` |
| 导入 KG 运行数据 | 仓库根目录 | `python -m ingest.import_award_local_corpus` | 重建 `data/kg_data/*.json` 并生成导入报告 |
| 刷新运行中服务 | Swagger / API | `POST /kg_query/import_award_corpus` | 刷新缓存，并按参数尝试同步 Neo4j |
| 检查数据目录状态 | Swagger / API | `GET /system/data_health` | 检查核心数据目录与文件是否可用 |

## 2. 目录规范

本地案例文本统一放在：

```text
data/corpus/award_materials_text/
  互联网+/
    项目名称A/
      business_plan.txt
      pitch_ppt.txt
      research_report.txt
  挑战杯/
    项目名称B/
      business_plan.txt
      pitch_ppt.txt
      research_report.txt
```

约束说明：

- 不要把项目目录直接平铺在 `award_materials_text/` 根目录
- 每个项目至少保留 3 份标准文本
- 文件名建议固定，不要自行改成别名

标准三件套：

- `business_plan.txt`
- `pitch_ppt.txt`
- `research_report.txt`

## 3. 操作说明

### 3.1 准备文本材料

每个项目至少补齐以下内容：

- `business_plan.txt`：用户画像、问题场景、市场规模、收入模型、成本结构
- `pitch_ppt.txt`：一句话价值主张、关键数据、阶段成果、路演表达
- `research_report.txt`：调研目标、样本结构、关键发现、代表性原话、结论边界

推荐保留结构化标签，例如：

```text
[项目名称]
校园夜间取件助手

[材料类型]
business_plan

[章节]
问题场景
......
```

### 3.2 重建本地索引

在仓库根目录执行：

```powershell
python tools/organize_award_local_knowledge.py
```

这一步会：

- 规范化 `award_materials_text` 目录
- 重建 `data/corpus/award_materials_index.json`
- 重建各竞赛目录的 `_catalog.json`

### 3.3 导入当前运行数据

继续执行：

```powershell
python -m ingest.import_award_local_corpus
```

这一步会重建：

- `data/kg_data/case.json`
- `data/kg_data/project.json`
- `data/kg_data/concept.json`
- `data/kg_data/exemplified_by_relation.json`
- `data/kg_data/related_to_relation.json`

同时生成：

- `data/report/award_corpus_import_report.json`
- `data/report/award_case_import_report.json`

### 3.4 后端已启动时刷新服务

如果 API 正在运行，建议再调用一次导入接口：

```text
POST /kg_query/import_award_corpus
```

请求体示例：

```json
{
  "index_path": "",
  "auto_sync_neo4j": true
}
```

作用：

- 重新读取最新索引
- 刷新运行中缓存
- 按需同步 Neo4j

## 4. 结果校验

先做文件校验：

- 检查 `data/corpus/award_materials_index.json` 是否出现新项目路径
- 检查 `data/report/award_corpus_import_report.json` 的 `project_count`、`material_count`
- 检查 `data/kg_data/case.json` 是否能检索到项目名

再做业务校验：

1. 打开学生端 `/student-workbench/app`
2. 进入 `学习辅导` 或 `项目教练`
3. 提问与新增案例相近的问题
4. 观察回答中是否显式引用本地项目名或材料片段

推荐测试问题：

- `请参考本地获奖项目，告诉我市场规模这一页一般怎么组织，不要代写。`
- `结合本地案例，告诉我这轮调研还缺什么证据，不要直接替我写。`

## 5. 常见问题

### 5.1 为什么补了 txt 但前端没有命中

常见原因：

- 只放了文件，没有执行整理脚本
- 已执行脚本，但没有执行导入脚本
- 后端正在运行，但没有再次调用导入接口刷新缓存

### 5.2 为什么这里不要求先做 Excel

因为当前主流程已经支持从本地文本直接构建索引和 KG 运行数据。手工 Excel 映射属于精细标注链路，不是本流程前置条件。

### 5.3 优先补哪些案例最有价值

建议优先级：

1. 与当前学生项目最接近的赛道
2. 有完整调研证据的案例
3. 有市场规模、收入模型、成本结构的案例
4. 有访谈原话和结论边界的案例

## 6. 配套文档

- 本地知识扩展规范：[LOCAL_KNOWLEDGE_EXPANSION_GUIDE.md](LOCAL_KNOWLEDGE_EXPANSION_GUIDE.md)
- 生成 Prompt 模板：[LOCAL_KNOWLEDGE_GENERATION_PROMPTS.md](LOCAL_KNOWLEDGE_GENERATION_PROMPTS.md)
- 文本正文模板：[LOCAL_KNOWLEDGE_TEXT_TEMPLATE.md](LOCAL_KNOWLEDGE_TEXT_TEMPLATE.md)
- KG 维护文档：[KG_DEV_DOC.md](KG_DEV_DOC.md)
