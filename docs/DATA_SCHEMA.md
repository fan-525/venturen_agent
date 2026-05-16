# 数据结构文档

本文档描述当前仓库的主要持久化数据、文件目录和关键字段。

## 1. 功能触发路径

数据结构主要由以下动作触发：

- 学生提交项目：`POST /submit_artifact*`
- 学生上传证据：`POST /upload_evidence/{project_id}`
- 教师提交反馈：`POST /feedback`
- 管理员维护用户：`POST /admin/users/*`
- 导入知识库：`POST /kg_query/import_award_materials`

## 2. 主要存储位置

| 路径 | 类型 | 作用 |
| --- | --- | --- |
| `data/venture_agent.db` | SQLite | 主存储，至少包含 `submissions`、`submit_tasks` |
| `data/submissions.json` | JSON 快照 | 与 SQLite 同步的提交快照 |
| `data/users.json` | JSON | 用户目录 |
| `data/intervention_rules.json` | JSON | 教师干预策略 |
| `data/learning_trajectory.json` | JSON | 学习轨迹记录 |
| `data/evidence/` | 目录 | 证据文件 |
| `data/artifacts/` | 目录 | 项目原始上传件 |
| `data/report/` | 目录 | 导出文件、导入回执、映射说明 |
| `data/backup/` | 目录 | 自动/手工备份输出 |
| `data/kg_data/` | 目录 | 本地知识库与知识图谱 JSON |

## 3. `submissions` 记录结构

每条项目记录的核心结构如下：

```json
{
  "project_id": "P20260407001",
  "student_info": {},
  "artifact_info": {},
  "conversation_history": [],
  "system_output": {},
  "evidence_relation": [],
  "teacher_feedback": {},
  "metadata": {}
}
```

### 3.1 `student_info`

```json
{
  "name": "学生姓名",
  "class": "班级",
  "student_id": "学号"
}
```

### 3.2 `artifact_info`

```json
{
  "project_name": "项目名称",
  "artifact_type": "BusinessPlan",
  "file_name": "抽取后展示文件名",
  "file_content": "抽取后的文本内容",
  "submit_time": "ISO 时间",
  "version": 1,
  "competition_template": "innovation_entrepreneurship",
  "competition_name": "创新创业",
  "project_type": "commercial",
  "project_type_label": "商业性项目",
  "project_type_source": "project_submission",
  "project_type_updated_at": "2026-04-24T10:00:00+08:00",
  "uploaded_file_name": "原始文件名",
  "uploaded_file_path": "原始文件路径",
  "uploaded_file_size": 12345,
  "uploaded_file_media_type": "application/pdf"
}
```

补充说明：

- 上述结构描述的是当前已稳定落地的数据字段
- `project_type` 当前已经是项目级主属性，取值为 `commercial / public_welfare / unknown`
- `project_type_label` 为展示值，取 `商业性项目 / 公益性项目 / 待确认类型`
- `project_type_source` 记录来源，常见值有 `project_submission / bp_copilot / migration`
- `project_type_updated_at` 记录最近一次确认或变更时间
- 该字段会被 `提交项目 / BP 共创 / 自动分析 / 评分 / 超图 / 画像统计` 共用

### 3.3 `system_output`

重点字段：

- `consistency_issues`
- `consistency_issues_top3`
- `initial_score`
- `finance_analysis`
- `next_step_advice`
- `hypergraph_view`
- `diagnostic_trace`
- `fix_suggestions_detail`

### 3.4 `teacher_feedback`

重点字段：

- `feedback_content`
- `final_score`
- `dimension_scores`
- `design_score`
- `adjusted_total_100`
- `feedback_time`

### 3.5 `evidence_relation`

单条证据常见字段：

- `evidence_id`
- `evidence_type`
- `file_name`
- `file_path`
- `verify_status`
- `verify_result`
- `verify_suggestion`
- `teacher_review_note`
- `teacher_review_time`

## 4. SQLite 表结构

### 4.1 `submissions`

当前主键：

- `project_id`
- `version`

主要列：

- `project_id`
- `version`
- `submit_time`
- `payload`
- `updated_at`

### 4.2 `submit_tasks`

异步提交流程使用该表保存任务状态。

主要列：

- `task_id`
- `status`
- `progress`
- `created_at`
- `started_at`
- `finished_at`
- `created_at_ts`
- `finished_at_ts`
- `payload`
- `result`
- `error`
- `updated_at`

说明：

- `queued/running` 状态的任务在服务重启后会收敛为失败态
- 异步任务上传文件不会直接存进表，而是落到临时目录后通过路径关联

## 5. 用户与权限相关 JSON

### 5.1 `data/users.json`

单条用户示例：

```json
{
  "user_id": "teacher01",
  "user_name": "授课教师",
  "role": "teacher",
  "source": "seed",
  "student_id": "",
  "class_name": "",
  "managed_classes": ["jfs", "1"],
  "created_at": "2026-03-20T02:52:18.310069+08:00",
  "updated_at": "2026-03-26T18:49:28.830358+08:00"
}
```

字段说明：

- `role`：`student / teacher / admin`
- `managed_classes`：仅教师有效
- `class_name`：当前主要对学生有效

### 5.2 `data/intervention_rules.json`

用于保存教师干预规则，常见字段：

- `rule_id`
- `title`
- `trigger_rule_id`
- `target_scope`
- `question_keywords`
- `instruction`
- `case_hint`
- `style_hint`

### 5.3 `data/learning_trajectory.json`

用于记录学生学习和项目演进轨迹，常见字段：

- `student_id`
- `project_id`
- `workflow_mode`
- `node_label`
- `question`
- `answer`
- `evidence`
- `result_status`

## 6. Web Session 说明

当前 Web Session 采用：

- 浏览器 Cookie
- 服务端内存态 Session 表

注意：

- 该 Session 当前不是持久化到磁盘或数据库的
- 服务重启后需要重新登录
- 文档和前端操作都应默认从入口页重新建立 Session

## 7. 操作说明

### 7.1 查看提交数据

方式：

1. 通过 SQLite 工具查看 `data/venture_agent.db`
2. 或直接查看 `data/submissions.json`

### 7.2 查看异步任务状态

方式：

1. 调用 `GET /submit_task/{task_id}`
2. 或直接查看 SQLite 中的 `submit_tasks`

### 7.3 检查用户目录

方式：

1. 管理员页面 `/admin/portal/app`
2. 或直接查看 `data/users.json`

## 8. 相关文档

- API 文档：[API_DOC.md](API_DOC.md)
- 评分与证据：[EVIDENCE_SCORING_DOC.md](EVIDENCE_SCORING_DOC.md)
- 功能触发路径：[FUNCTION_TRIGGER_PATHS.md](FUNCTION_TRIGGER_PATHS.md)
