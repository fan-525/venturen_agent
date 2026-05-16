# 知识图谱与本地知识库开发文档

当前系统采用两条知识维护链路并行：

1. 手工 Excel 映射导入
2. 本地文本案例库导入

## 1. 功能触发路径

| 功能 | 触发方式 | 接口 |
| --- | --- | --- |
| 导入 Excel 映射 | Swagger / 脚本 | `POST /kg_query/import_award_materials` |
| 导入本地案例文本 | Swagger / 脚本 | `POST /kg_query/import_award_corpus` |
| 校验映射 Excel | Swagger / 脚本 | `POST /kg_query/validate_award_mapping_excel` |
| 查询节点 | Swagger / 脚本 | `GET /kg_query/node` |
| 查询案例 | Swagger / 脚本 | `GET /kg_query/case` |
| 查询关系 | Swagger / 脚本 | `GET /kg_query/relation` |
| 读取统一图谱构建报告 | Swagger / 脚本 | `GET /kg_query/unified_report` |
| 管理员查看 KG 全局面貌 | 管理员端页面 | `GET /admin/kg_overview` |

说明：

- 管理员页面现在内置了 KG 全局视图，但仍然没有直接内置 KG 导入按钮
- 导入和补数动作仍建议走 Swagger / 脚本

## 2. 代码与数据位置

| 位置 | 作用 |
| --- | --- |
| `ingest/import_award_pdfs.py` | Excel 映射与结构化导入 |
| `ingest/import_award_local_corpus.py` | 本地文本案例导入 |
| `kg/kg_query.py` | 知识查询层 |
| `kg/unified_graph_builder.py` | 统一图谱派生构建器 |
| `kg/kg_data_import.py` | Neo4j 导入 |
| `data/kg_data/` | 本地知识库 JSON |
| `data/report/unified_graph_report.json` | 统一图谱规模报告 |
| `data/corpus/award_materials_text/` | 本地文本案例库 |
| `data/report/award_material_mapping.xlsx` | 手工映射 Excel |

## 3. 操作说明

### 3.1 使用 Excel 映射导入

步骤：

1. 准备 `data/report/award_material_mapping.xlsx`
2. 调用 `POST /kg_query/import_award_materials`
3. 检查 `data/report/award_import_report.json`
4. 检查 `data/kg_data/*.json`
5. 到学生端验证“本地知识命中”
6. 检查 `data/report/unified_graph_report.json`

PowerShell 示例：

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri "http://127.0.0.1:8110/kg_query/import_award_materials" `
  -ContentType "application/json" `
  -Body '{"mapping_excel_path":"./data/report/award_material_mapping.xlsx","auto_sync_neo4j":true}'
```

### 3.2 使用本地文本案例导入

步骤：

1. 把案例文本放入 `data/corpus/award_materials_text/`
2. 调用 `POST /kg_query/import_award_corpus`
3. 检查索引和 JSON 输出
4. 到学生端或 Swagger 做问答验证
5. 调用 `GET /kg_query/unified_report`

## 4. 推荐验证方式

### 4.1 文件验证

关注这些文件：

- `data/report/award_import_report.json`
- `data/corpus/award_materials_index.json`
- `data/report/unified_graph_report.json`
- `data/kg_data/concept.json`
- `data/kg_data/method.json`
- `data/kg_data/case.json`
- `data/kg_data/hypernode.json`
- `data/kg_data/hyperedge.json`
- `data/kg_data/projectchunk.json`

### 4.2 接口验证

推荐依次调用：

1. `GET /kg_query/node`
2. `GET /kg_query/relation`
3. `GET /kg_query/case`
4. `GET /kg_query/unified_report`

### 4.3 业务验证

在学生端提问：

- 学习辅导：概念问题
- 项目教练：修复建议问题
- 竞赛评委：案例和答辩问题

如果命中本地知识，前端现在应至少能看到以下几类依据之一：

- 本地案例命中
- 知识节点命中
- 当前项目片段命中
- “为什么命中当前案例 / 当前项目片段”的结构化推理说明

管理员端还可以切到“知识图谱”视图，查看：

- 节点总量和关系总量
- 节点类型分布
- 关系类型分布
- 可点击的子图结构和节点详情

当前统一图谱会额外派生以下结构：

- `HyperNode / HyperEdge`：把超图中的语义节点、闭环状态和覆盖规则真正写入图谱
- `ProjectProfile / ProjectSection / ProjectChunk`：把项目与正文片段物化为可检索节点
- `RubricDimension`：把评分维度接入图谱，支撑“命中理由 -> 评分维度”的解释链
- `StudentProfile / TeacherProfile / Classroom`：把项目与人、班级关系接入图谱

## 5. 当前注意点

- 当前知识维护路径以“可导入、可检索、可引用”为目标，不是通用图数据库建模平台
- Excel 映射和本地文本导入可以并存，但需要注意数据来源一致性
- 如果学生端出现“命中了图谱但定位不到当前项目”的情况，优先检查本地案例节点、规则节点、关系边和原文片段检索是否同时存在

## 6. 相关文档

- 本地数据库补充：[LOCAL_DATABASE_MAINTENANCE.md](LOCAL_DATABASE_MAINTENANCE.md)
- 映射 Excel 说明：[MANUAL_MAPPING_EXCEL_SPEC.md](MANUAL_MAPPING_EXCEL_SPEC.md)
