# 功能触发路径总表

本文档用于回答两个问题：

1. 某个功能从哪里进入
2. 页面动作最终触发了哪些后端接口

如果你是做演示、测试、培训或验收，先看这份文档最有效。

## 1. 入口与登录

| 模块 | 角色 | 页面入口 | 页面触发路径 | 后端接口 | 结果 |
| --- | --- | --- | --- | --- | --- |
| 首页门户 | 全角色 | `/` | 首页点击对应角色卡片 | 无 | 跳转到对应入口页 |
| 学生登录 | 学生 | `/student-workbench` | 输入姓名、学号，点击“进入学生工作台” | `POST /web/session/login` | 建立学生 Session，跳转 `/student-workbench/app` |
| 教师登录 | 教师 | `/teacher-workbench` | 输入姓名、工号，点击“进入教师工作台” | `POST /web/session/login` | 建立教师 Session，跳转 `/teacher-workbench/app` |
| 管理员登录 | 管理员 | `/admin/portal` | 输入姓名、工号，点击“进入管理员控制台” | `POST /web/session/login` | 建立管理员 Session，跳转 `/admin/portal/app` |
| 会话查询 | 全角色 | 任意已登录页面 | 页面初始化时自动执行 | `GET /web/session/me` | 恢复当前身份 |
| 会话退出 | 全角色 | 当前前端未内置按钮 | 手工调用或后续扩展按钮 | `POST /web/session/logout` | 清除 Session Cookie |

说明：

- `/student-workbench/app`、`/teacher-workbench/app`、`/admin/portal/app` 现在都以 Session 为准
- 未登录直进主页面时，会被重定向回入口页

## 2. 学生端功能路径

| 功能 | 页面路径 | 页面操作路径 | 后端接口 | 结果 |
| --- | --- | --- | --- | --- |
| 恢复学生身份 | `/student-workbench/app` | 页面初始化自动恢复 | `GET /web/session/me` | 显示学生身份、自动加载项目 |
| 项目列表加载 | `/student-workbench/app` | 进入平台后自动加载 | `GET /projects/list` | 返回当前学生可见项目 |
| 项目历史版本 | `/student-workbench/app` | 右侧选择项目后自动加载版本 | `GET /project_history/{project_id}` | 返回该项目版本列表 |
| 切换“提交项目”模式 | `/student-workbench/app` | 首页点击 `提交项目` 卡片 | 无 | 进入负责人提交视图 |
| 切换“撰写BP”模式 | `/student-workbench/app` | 首页点击 `撰写BP` 卡片 | 无 | 进入 BP 共创视图 |
| 切换“查看现有项目”模式 | `/student-workbench/app` | 首页点击 `查看现有项目` 卡片 | 无 | 进入项目浏览视图 |
| 切换“个人画像”模式 | `/student-workbench/app` | 首页点击 `个人画像` 卡片 | 无 | 进入个人画像视图 |
| 学习辅导 | `/student-workbench/app` | 左侧切换“学习辅导”，发送问题 | `POST /learning_coach/ask` | 返回结构化学习回答 |
| 项目教练 | `/student-workbench/app` | 左侧切换“项目教练”，发送问题或直接点击 `市场分析 / 财务分析 / 文字润色` 示例问题 | `POST /project_coach/ask` | 返回版本诊断、市场分析、财务分析或资源与可持续性分析、文字润色结果 |
| 竞赛评委 | `/student-workbench/app` | 左侧切换“竞赛评委”，发送问题 | `POST /judge_agent/ask` | 返回提问、追问、参考答案 |
| 新建/更新项目提交 | `/student-workbench/app` | `提交项目` 模式下选择赛事模板与 `项目类型`、上传文件并点击 `提交并激活看板` | `POST /submit_artifact_web_async` | 创建后台任务，并把 `project_type` 写入项目元信息 |
| 提交任务轮询 | `/student-workbench/app` | 提交后自动轮询 | `GET /submit_task/{task_id}` | 获取最终提交结果 |
| BP 共创问答 | `/student-workbench/app` | `撰写BP` 模式下继续和左侧 `项目教练` 对话 | `POST /bp_copilot/ask` | 返回共创回答、阶段状态和草稿状态补丁 |
| 导出 BP Word | `/student-workbench/app` | `撰写BP` 模式点击 `下载Word` | `POST /bp_copilot/export_word` | 生成并下载 `.docx` 初稿 |
| 财务分析 / 资源与可持续性分析面板 | `/student-workbench/app` | `查看现有项目` 模式切换到专项分析标签 | `POST /finance_analysis` | 商业项目返回财务评级、四维诊断、专项判断和原文依据；公益项目返回资源与可持续性判断 |
| 生成盈利方案 / 可持续方案 | `/student-workbench/app` | 专项分析标签点击 `生成盈利方案 / 生成可持续方案` | `POST /generate_profit_plan` | 已生成过则直接打开弹窗中的已有结果；点弹窗 `重新生成` 才会重新生成 |
| 个人画像 | `/student-workbench/app` | 进入 `个人画像` 模式后自动加载 | `GET /student_ability_profile` | 返回学生能力画像、依据和成长轨迹 |
| 证据上传 | `/student-workbench/app` | 右侧“证据管理”标签，选择项目后上传 | `POST /upload_evidence/{project_id}` | 写入证据并自动校验 |
| 证据列表查看 | `/student-workbench/app` | 右侧“证据管理”标签自动刷新 | `GET /evidence/list/{project_id}` | 返回证据清单与统计 |
| 团队创建 | `/student-workbench/app` | 团队区域点击创建团队 | `POST /team/create` | 新建团队 |
| 团队加入 | `/student-workbench/app` | 团队区域输入团队号并加入 | `POST /team/join` | 成员加入团队 |
| 团队发消息 | `/student-workbench/app` | 团队聊天区域发送消息 | `POST /team/send_message` | 写入团队消息 |
| 团队共享项目版本 | `/student-workbench/app` | 团队协作区域点击共享版本 | `POST /team/share_version` | 把当前版本共享给团队 |
| 团队共享证据 | `/student-workbench/app` | 团队协作区域点击共享证据 | `POST /team/share_evidence` | 把证据同步到团队视图 |
| 团队协作评估 | `/student-workbench/app` | 团队协作区域点击评估 | `POST /team/evaluate_collaboration` | 输出协作质量评分 |
| 下载项目原文件 | `/student-workbench/app` | 材料查看标签点击下载 | `GET /artifact_file/{project_id}/{version}` | 下载原始上传文件 |
| 导出项目数据包 | `/student-workbench/app` | 数据导出标签点击导出 | `POST /export_project/{project_id}` | 生成并下载导出包 |

## 3. 教师端功能路径

| 功能 | 页面路径 | 页面操作路径 | 后端接口 | 结果 |
| --- | --- | --- | --- | --- |
| 教师画像加载 | `/teacher-workbench/app` | 页面初始化自动加载 | `GET /teacher/profile` | 返回教师姓名、工号、负责班级 |
| 教师可见项目列表 | `/teacher-workbench/app` | 页面初始化和筛选时自动加载 | `GET /teacher/projects` | 返回教师班级范围内项目 |
| 单项目历史版本 | `/teacher-workbench/app` | 选择项目后自动加载 | `GET /teacher/project_history/{project_id}` | 返回历史版本 |
| 学情统计基础数据 | `/teacher-workbench/app` | 切换到 `学情统计` 后自动加载 | `GET /teacher/submissions` | 返回教师权限范围内的全部提交版本，供 `全部项目 / 某学生 / 某班级 / 某项目` 四种模式本地筛选 |
| 评价专员 | `/teacher-workbench/app` | 左侧默认 Agent，发送问题 | `POST /teacher_agent/ask`，`agent=evaluator` | 返回评分建议、扣分依据 |
| 教师助手 | `/teacher-workbench/app` | 左侧切换“教师助手”，发送问题 | `POST /teacher_agent/ask`，`agent=teacher_helper` | 返回教学计划、学情洞察 |
| 学生能力画像 | `/teacher-workbench/app` | 学情统计或对话上下文调用 | `GET /student_ability_profile` | 返回五维能力画像 |
| 班级洞察 | `/teacher-workbench/app` | 学情统计标签加载 | `GET /teacher/class_insights` | 返回班级层级统计和高风险项目 |
| 干预策略读取 | `/teacher-workbench/app` | 干预策略区域自动加载 | `GET /teacher/intervention_rules` | 读取已有策略 |
| 干预策略保存 | `/teacher-workbench/app` | 干预策略区域点击保存 | `POST /teacher/intervention_rules` | 保存或更新策略 |
| 教师评分反馈 | `/teacher-workbench/app` | 教师反馈标签点击提交 | `POST /feedback` | 写入教师评分与评语 |
| 重新评分 | `/teacher-workbench/app` | 教师反馈区域点击“重新评分” | `POST /score` | 按赛事模板重算当前版本 |
| 单条证据审核 | `/teacher-workbench/app` | 证据审核标签逐条提交 | `POST /review_evidence` | 更新证据状态 |
| 批量证据审核 | `/teacher-workbench/app` | 证据审核标签批量提交 | `POST /review_evidence_batch` | 批量更新证据状态 |
| 删除单个版本 | `/teacher-workbench/app` | 数据管理点击删除版本 | `POST /project/delete_version` | 删除指定版本 |
| 删除整个项目 | `/teacher-workbench/app` | 数据管理点击删除项目 | `POST /project/delete` | 删除项目全部版本 |
| 删除某学生全部项目 | `/teacher-workbench/app` | 数据管理点击按学生删除 | `POST /student/delete_projects` | 删除该学生全部项目 |
| 清空全部项目 | `/teacher-workbench/app` | 数据管理点击一键清空 | `POST /projects/clear_all` | 清空项目、证据、导出文件 |

## 4. 管理员端功能路径

| 功能 | 页面路径 | 页面操作路径 | 后端接口 | 结果 |
| --- | --- | --- | --- | --- |
| 管理员大盘 | `/admin/portal/app` | 页面初始化自动加载 | `GET /admin/dashboard` | 返回全局项目和风险概览 |
| 用户列表 | `/admin/portal/app` | 页面初始化和刷新时自动加载 | `GET /admin/users` | 返回所有用户 |
| 项目详情 | `/admin/portal/app` | 全局态势点击项目索引卡片 | `GET /project_history/{project_id}` | 加载该项目最新版本详情与雷达图 |
| 学生画像 | `/admin/portal/app` | 全局态势选择学生 | `GET /student_ability_profile` | 返回学生能力画像 |
| 班级概况 | `/admin/portal/app` | 全局态势选择班级 | `GET /teacher/class_insights` | 返回班级平均分、风险和概况 |
| 教师画像 | `/admin/portal/app` | 全局态势选择教师 | `GET /intervention/teacher/{teacher_id}/profile` | 返回教师画像与干预建议 |
| 新增用户 | `/admin/portal/app` | 用户管理区域点击“添加用户” | `POST /admin/users/create` | 新增学生/教师/管理员 |
| 删除用户 | `/admin/portal/app` | 用户管理表格点击删除 | `POST /admin/users/delete` | 删除用户及其关联数据 |
| 修改角色 | `/admin/portal/app` | 用户管理表格修改后点击保存 | `POST /admin/users/update_role` | 更新角色与班级范围 |
| 下载导入模板 | `/admin/portal/app` | 批量导入区域点击下载模板 | `GET /admin/users/import_template` | 下载 CSV 模板 |
| 导入预检 | `/admin/portal/app` | 批量导入区域上传文件并预检 | `POST /admin/users/import_preview` | 返回导入预览 |
| 应用导入 | `/admin/portal/app` | 批量导入区域点击确认应用 | `POST /admin/users/import_apply` | 批量写入用户目录 |
| 知识图谱概览 | `/admin/portal/app` | 切换到“知识图谱”视图 | `GET /admin/kg_overview` | 返回当前范围图谱 |
| 知识图谱全量视图 | `/admin/portal/app` | 知识图谱页点击“加载全部节点” | `GET /admin/kg_overview` | 返回全量节点并在弹窗中展示 |
| LLM 自动探测 | `/admin/portal/app` | 页面初始化和点击“刷新控制台”后自动触发 | `GET /system/llm_status?probe=true` | 返回模型配置与探测结果 |

## 5. 运维与知识库维护路径

| 功能 | 触发路径 | 接口 | 说明 |
| --- | --- | --- | --- |
| 健康检查 | 浏览器、Swagger、监控器 | `GET /health` | 查看 API、缓存、LLM 基础状态 |
| 指标查看 | 浏览器、Swagger | `GET /metrics` | 查看请求、缓存、LLM 指标 |
| 数据层健康检查 | Swagger / 手工调用 | `GET /system/data_health` | 检查数据目录与存储状态 |
| 手工备份 | Swagger / 手工调用 | `POST /backup` | 立即执行全量备份 |
| 手工 Excel 注入 KG | Swagger / 手工调用 | `POST /kg_query/import_award_materials` | 从 `award_material_mapping.xlsx` 注入 |
| 本地案例语料导入 | Swagger / 手工调用 | `POST /kg_query/import_award_corpus` | 从本地文本库重建案例数据 |
| 奖项映射 Excel 校验 | Swagger / 手工调用 | `POST /kg_query/validate_award_mapping_excel` | 校验 Excel 结构是否合规 |
| 导入旧项目数据升级 | Swagger / 手工调用 | `POST /maintenance/upgrade_submissions` | 升级历史提交结构 |

## 6. 推荐配套阅读

- 平台操作说明：[OPERATION_GUIDE.md](OPERATION_GUIDE.md)
- 学生操作手册：[STUDENT_MANUAL.md](STUDENT_MANUAL.md)
- 教师操作手册：[TEACHER_MANUAL.md](TEACHER_MANUAL.md)
- 管理员操作手册：[ADMIN_MANUAL.md](ADMIN_MANUAL.md)
- API 文档：[API_DOC.md](API_DOC.md)
