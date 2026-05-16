# API 文档

推荐启动入口：

```powershell
python -m app.api_enhanced
```

默认文档地址：

- Swagger：`http://127.0.0.1:8110/docs`
- Redoc：`http://127.0.0.1:8110/redoc`

## 1. 功能触发路径

API 的典型触发方式分三类：

| 类型 | 触发路径 | 说明 |
| --- | --- | --- |
| Web 页面触发 | 学生端、教师端、管理员端页面内部调用 | 主业务路径 |
| Swagger 手工调用 | `/docs` | 调试、验收、运维 |
| 脚本/第三方系统调用 | 直接 HTTP 调用 | 集成与自动化 |

## 2. 会话与鉴权

### 2.1 Web Session 接口

| 方法 | 路径 | 作用 |
| --- | --- | --- |
| `POST` | `/web/session/login` | 创建 Web 登录会话 |
| `GET` | `/web/session/me` | 获取当前会话 |
| `POST` | `/web/session/logout` | 退出当前会话 |

说明：

- 学生、教师、管理员三端主页面现在都依赖该 Session
- 登录成功后，会在浏览器写入 Cookie
- 未登录访问 `/student-workbench/app`、`/teacher-workbench/app`、`/admin/portal/app` 时会被重定向回入口页

### 2.2 通用响应格式

```json
{
  "code": 200,
  "msg": "ok",
  "data": {}
}
```

判断成功与否时，优先看 `code`。

## 3. 核心接口分组

### 3.1 Web 页面与入口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/` | 首页门户 |
| `GET` | `/student-workbench` | 学生入口页 |
| `GET` | `/student-workbench/app` | 学生主页面 |
| `GET` | `/teacher-workbench` | 教师入口页 |
| `GET` | `/teacher-workbench/app` | 教师主页面 |
| `GET` | `/admin/portal` | 管理员入口页 |
| `GET` | `/admin/portal/app` | 管理员主页面 |

### 3.2 学生端项目与 Agent

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `POST` | `/submit_artifact` | 纯 JSON 项目提交 |
| `POST` | `/submit_artifact_web` | Web 表单提交 |
| `POST` | `/submit_artifact_web_async` | Web 异步提交，支持 `project_type` |
| `GET` | `/submit_task/{task_id}` | 查询异步提交任务状态 |
| `GET` | `/projects/list` | 当前学生可见项目列表 |
| `GET` | `/project_history/{project_id}` | 项目历史版本 |
| `POST` | `/learning_coach/ask` | 学习辅导 |
| `POST` | `/project_coach/ask` | 项目教练，支持版本诊断、市场分析、财务分析或资源与可持续性分析、文字润色 |
| `POST` | `/bp_copilot/ask` | 学生端 `撰写BP` 共创 |
| `POST` | `/bp_copilot/export_word` | 导出 BP 初稿 Word |
| `POST` | `/finance_analysis` | 右侧专项分析面板；商业项目返回财务视图，公益项目返回资源与可持续性视图 |
| `POST` | `/generate_profit_plan` | 生成专项方案；商业项目返回盈利方案，公益项目返回可持续方案，默认优先返回当前版本已缓存结果，传 `force_regenerate=true` 时重新生成 |
| `GET` | `/student_ability_profile` | 学生个人画像 |
| `POST` | `/judge_agent/ask` | 竞赛评委 |

说明：

- `POST /project_coach/ask` 现在不再提供旧的 `多视角讨论 / 会商记录` 模块
- 学生端可直接通过问题内容或工作流按钮命中 `市场分析 / 财务分析 / 文字润色`
- `workflow_mode` 常用值：`default`、`market_analysis`、`finance_analysis`、`copy_polish`
- `POST /project_coach/ask` 在命中 `finance_analysis` 时，会额外返回 `finance_analysis_payload`，前端据此同步右侧财务面板
- `POST /submit_artifact`、`POST /submit_artifact_web`、`POST /submit_artifact_web_async` 当前都支持并建议传入 `project_type`
- `POST /generate_profit_plan` 请求体支持 `project_id`、`version`、`force_regenerate`；默认直接返回当前版本已保存的盈利方案，只有显式传 `force_regenerate=true` 才会重新调用 LLM
- `POST /generate_profit_plan` 在公益项目上不会强行按盈利口径返回，而会切到资源筹措与可持续性方案文案
- `POST /bp_copilot/ask` 只在学生端 `撰写BP` 模式下使用；`生成BP初稿` 更新预览，`下载Word` 才触发 `POST /bp_copilot/export_word`
- `GET /student_ability_profile` 既供教师/管理员查看学生画像，也供学生端 `个人画像` 入口复用
- `POST /project_coach/ask`、`POST /learning_coach/ask`、`POST /judge_agent/ask` 现在都会返回结构化 `trace_payload`，前端可用来显示本地案例命中、知识节点命中、项目片段命中和定位原因

### 3.3 团队与证据

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `POST` | `/team/create` | 创建团队 |
| `POST` | `/team/join` | 加入团队 |
| `POST` | `/team/send_message` | 团队发消息 |
| `GET` | `/team/info/{team_id}` | 团队信息 |
| `GET` | `/team/messages/{team_id}` | 团队消息 |
| `POST` | `/upload_evidence/{project_id}` | 上传证据 |
| `GET` | `/evidence/list/{project_id}` | 证据列表 |
| `POST` | `/evidence/reverify` | 重新校验证据 |
| `POST` | `/delete_evidence` | 删除证据 |
| `GET` | `/trace_evidence/{project_id}/{dimension}` | 证据链追溯 |

### 3.4 教师端

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/teacher/profile` | 教师身份与班级范围 |
| `GET` | `/teacher/projects` | 教师可见项目列表 |
| `GET` | `/teacher/project_history/{project_id}` | 教师查看项目历史 |
| `GET` | `/teacher/submissions` | 学情统计基础数据 |
| `POST` | `/teacher_agent/ask` | 教师助手 / 评价专员 |
| `GET` | `/student_ability_profile` | 学生能力画像 |
| `GET` | `/teacher/class_insights` | 班级洞察 |
| `GET` | `/teacher/intervention_rules` | 读取干预策略 |
| `POST` | `/teacher/intervention_rules` | 新增/更新干预策略 |
| `POST` | `/feedback` | 教师反馈与最终评分 |
| `POST` | `/review_evidence` | 单条证据审核 |
| `POST` | `/review_evidence_batch` | 批量证据审核 |
| `POST` | `/score` | 重新评分 |

### 3.5 管理员端

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/admin/dashboard` | 管理员大盘 |
| `GET` | `/admin/kg_overview` | 管理员查看知识图谱全局面貌 |
| `GET` | `/admin/users` | 用户列表 |
| `GET` | `/intervention/teacher/{teacher_id}/profile` | 管理员查看教师画像 |
| `POST` | `/admin/users/create` | 新增用户 |
| `POST` | `/admin/users/delete` | 删除用户 |
| `POST` | `/admin/users/update_role` | 更新角色和班级范围 |
| `GET` | `/admin/users/import_template` | 下载导入模板 |
| `POST` | `/admin/users/import_preview` | 导入预检 |
| `POST` | `/admin/users/import_apply` | 应用导入 |

### 3.6 运维与知识库

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/health` | 健康检查 |
| `GET` | `/metrics` | 指标 |
| `GET` | `/system/llm_status` | LLM 状态 |
| `GET` | `/system/data_health` | 数据层健康检查 |
| `POST` | `/backup` | 手工备份 |
| `POST` | `/kg_query/import_award_materials` | 导入 Excel 映射 |
| `POST` | `/kg_query/import_award_corpus` | 导入本地案例文本 |
| `GET` | `/kg_query/unified_report` | 读取统一知识图谱构建报告 |
| `POST` | `/maintenance/upgrade_submissions` | 升级历史提交结构 |

## 4. 操作说明

### 4.1 创建登录会话

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri "http://127.0.0.1:8110/web/session/login" `
  -ContentType "application/json" `
  -Body '{"role":"teacher","user_id":"teacher01","user_name":"授课教师"}'
```

### 4.2 异步提交项目

```powershell
curl -X POST "http://127.0.0.1:8110/submit_artifact_web_async" `
  -F "student_name=dy" `
  -F "student_class=jfs" `
  -F "student_id=123" `
  -F "project_name=校园夜间取件助手" `
  -F "competition_template=innovation_entrepreneurship" `
  -F "project_type=commercial" `
  -F "file=@demo.pdf"
```

后续轮询：

```powershell
Invoke-RestMethod "http://127.0.0.1:8110/submit_task/<task_id>"
```

### 4.3 提交教师反馈

```json
POST /feedback
{
  "project_id": "P20260407001",
  "version": 1,
  "actor_role": "teacher",
  "actor_user_id": "teacher01",
  "dimension_scores": {
    "问题定义": 7.5,
    "方案设计": 7.8
  },
  "design_score": 1.0,
  "feedback_content": "建议优先补齐用户访谈证据与成本口径。"
}
```

### 4.4 批量导入用户

流程：

1. `GET /admin/users/import_template`
2. `POST /admin/users/import_preview`
3. `POST /admin/users/import_apply`

## 5. 当前注意点

- 学生入口当前仍保留自动注册兼容逻辑
- Web 页面鉴权已转向 Session，但部分纯 API 调用仍保留 `actor_role` 和 `actor_user_id` 参数
- 上传大小限制当前统一为 `100MB`
- 管理员端刷新控制台时会自动调用 `GET /system/llm_status?probe=true`，不再单独提供前端“探测 LLM”按钮
- `GET /admin/kg_overview` 同时支持全局、项目范围、案例范围三种查询方式，前端会通过 `scope_type / scope_value` 进行切换

## 6. 相关文档

- 功能触发路径：[FUNCTION_TRIGGER_PATHS.md](FUNCTION_TRIGGER_PATHS.md)
- 平台操作手册：[OPERATION_GUIDE.md](OPERATION_GUIDE.md)
- 数据结构：[DATA_SCHEMA.md](DATA_SCHEMA.md)
