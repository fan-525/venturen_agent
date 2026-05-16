# 手工映射 Excel 使用说明

本文档是 `award_material_mapping.xlsx` 的 GitHub 导航版说明。

如果你要查看完整字段级规则，请继续阅读：

- 详细填写文档：[../data/report/instruction.md](../data/report/instruction.md)

## 1. 功能触发路径

| 动作 | 触发路径 | 命令 / 接口 | 输出 |
| --- | --- | --- | --- |
| 复制模板 | `data/report/award_material_mapping_template.xlsx` | 手工复制为工作文件 | 得到可填写模板 |
| 填写正式映射表 | `data/report/award_material_mapping.xlsx` | Excel / WPS / AI 辅助填表 | 准备结构化导入源 |
| 校验结构 | Swagger / API | `POST /kg_query/validate_award_mapping_excel` | 生成 `data/report/award_mapping_validation_report.json` |
| 导入知识库 | Swagger / API | `POST /kg_query/import_award_materials` | 生成 `data/report/award_import_report.json` 和 `data/kg_data/*.json` |
| 查阅详细规范 | `data/report/instruction.md` | 手工阅读 | 查看字段级填写规则 |

## 2. 工作簿结构

当前模板包含 9 个 sheet：

1. `instructions`
2. `materials`
3. `hyper_nodes`
4. `hyper_edges`
5. `rules`
6. `kg_nodes`
7. `kg_relations`
8. `enum_hyperedges_and_nodes`
9. `enum_kg_types`

真正参与导入的业务 sheet 有 6 个：

- `materials`
- `hyper_nodes`
- `hyper_edges`
- `rules`
- `kg_nodes`
- `kg_relations`

## 3. 操作说明

### 3.1 准备模板

推荐流程：

1. 以 `data/report/award_material_mapping_template.xlsx` 为起点复制一份。
2. 将工作文件命名为 `data/report/award_material_mapping.xlsx`，或在接口中显式传入自定义路径。
3. 按项目逐行整理案例，不要混用不同来源的主键格式。

### 3.2 填写核心 sheet

最小填写顺序建议：

1. 先填 `materials`
2. 再填 `hyper_nodes`
3. 再判断 `hyper_edges`
4. 再标注 `rules`
5. 最后补 `kg_nodes`、`kg_relations`

### 3.3 校验 Excel 结构

接口：

```text
POST /kg_query/validate_award_mapping_excel
```

PowerShell 示例：

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri "http://127.0.0.1:8110/kg_query/validate_award_mapping_excel" `
  -ContentType "application/json" `
  -Body '{"mapping_excel_path":"./data/report/award_material_mapping.xlsx"}'
```

### 3.4 导入知识库

接口：

```text
POST /kg_query/import_award_materials
```

PowerShell 示例：

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri "http://127.0.0.1:8110/kg_query/import_award_materials" `
  -ContentType "application/json" `
  -Body '{"mapping_excel_path":"./data/report/award_material_mapping.xlsx","auto_sync_neo4j":true}'
```

导入完成后重点检查：

- `data/report/award_import_report.json`
- `data/kg_data/case.json`
- `data/kg_data/concept.json`

## 4. 必须遵守的填写约束

- `source_file` 是跨 sheet 的统一主键，必须完全一致
- 不要新增未定义的 `node_name`、`edge_type`、`rule_id`、`node_type`、`relation_type`
- 布尔值推荐统一写 `TRUE` / `FALSE`
- 不要把“计划做”写成“已经验证”
- `rules` 中若 `hit=TRUE`，应同时填写 `reason` 和 `evidence`

## 5. 推荐阅读顺序

1. 先看本文件，了解入口、流程和校验方式
2. 再看详细文档 [../data/report/instruction.md](../data/report/instruction.md)
3. 再配合 [KG_DEV_DOC.md](KG_DEV_DOC.md) 理解导入后的知识库结构

## 6. 相关文档

- 详细字段说明：[../data/report/instruction.md](../data/report/instruction.md)
- KG 开发文档：[KG_DEV_DOC.md](KG_DEV_DOC.md)
- 数据结构说明：[DATA_SCHEMA.md](DATA_SCHEMA.md)
