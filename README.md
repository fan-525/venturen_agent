# 创新创业智能体 Venture Agent

面向创新创业课程教学、项目训练、赛事评审、教师干预与平台治理的三端一体系统。

当前仓库已经包含：

- 学生端工作台
- 教师端工作台
- 管理员控制台
- 超图一致性诊断
- Rubric 评分与证据追溯
- 本地知识库注入与案例扩展
- 请求监控、异步提交、备份与会话准入

## 1. 系统定位

Venture Agent 不是单一聊天机器人，而是一套围绕“项目提交 -> 自动诊断 -> 教师批改 -> 管理治理”完整闭环设计的平台。

适用场景：

- 创新创业课程作业批改
- 商业计划书训练
- 项目路演答辩演练
- 班级项目过程管理
- 教学数据治理与账号管理

## 2. 角色与核心能力

| 角色 | 主要能力 | Web 入口 |
| --- | --- | --- |
| 学生 | 学习辅导、项目教练（版本诊断 / 市场分析 / 财务分析或资源与可持续性分析 / 文字润色）、竞赛评委、四入口工作台（提交项目 / 撰写BP / 查看现有项目 / 个人画像）、证据上传、团队协作、数据导出、BP Word 导出、推理链路回放与本地图谱依据查看 | `/student-workbench` |
| 教师 | 项目查看、逐维评分、证据审核、教师反馈与干预策略、学情统计（全部项目 / 某学生 / 某班级 / 某项目）、学生能力画像、班级洞察 | `/teacher-workbench` |
| 管理员 | 全局态势、项目索引详情、学生/班级/教师画像、用户治理、批量导入、知识图谱全局/项目/案例视图、三类教学子图、LLM 自动探测 | `/admin/portal` |

说明：

- 三端主页面分别是 `/student-workbench/app`、`/teacher-workbench/app`、`/admin/portal/app`
- 当前主页面已经改为基于服务端 Web Session 准入
- 未登录直接访问主页面时，会被重定向回对应入口页

项目教练当前口径：

- `版本诊断`：判断当前版本最该先修什么
- `市场分析`：只看目标用户、场景、切口和替代方案
- `财务分析`：左侧给出详细解释版结论，右侧基于同一份 payload 展示专项面板；商业项目显示 `财务分析 / 生成盈利方案`，公益项目自动切换为 `资源与可持续性分析 / 生成可持续方案`。已生成过的版本会直接打开已有结果，只有在弹窗点击 `重新生成` 才会重跑
- `文字润色`：只看表达问题、润色建议和参考改写
- `撰写BP`：学生端 `撰写BP` 模式下启用 `bp_copilot` 工作流，先显式选择 `商业性项目 / 公益性项目`，再按阶段共创 Markdown 草稿，并支持存档、删除、新建草稿和 Word 导出
- 学生端已删除旧的“多视角讨论 / 会商记录”模块
- 学生端当前主入口为 `提交项目 / 撰写BP / 查看现有项目 / 个人画像`
- 项目教练、学习辅导、竞赛评委会返回结构化本地检索依据，前端可展示命中的本地案例、知识节点、项目片段与命中原因

## 3. 功能触发路径与操作文档

这次重写文档时，已经把“功能触发路径”和“操作说明”单独整理出来，作为 GitHub 上传后的主导航。

- 功能触发路径总表：[docs/FUNCTION_TRIGGER_PATHS.md](docs/FUNCTION_TRIGGER_PATHS.md)
- 平台操作总手册：[docs/OPERATION_GUIDE.md](docs/OPERATION_GUIDE.md)
- 学生端手册：[docs/STUDENT_MANUAL.md](docs/STUDENT_MANUAL.md)
- 学生端 BP 共创设计与实现：[docs/STUDENT_BP_COPILOT_DESIGN.md](docs/STUDENT_BP_COPILOT_DESIGN.md)
- 教师端手册：[docs/TEACHER_MANUAL.md](docs/TEACHER_MANUAL.md)
- 管理员手册：[docs/ADMIN_MANUAL.md](docs/ADMIN_MANUAL.md)
- 本周检查说明：[docs/WEEKLY_CHECK_IMPLEMENTATION_DETAIL.md](docs/WEEKLY_CHECK_IMPLEMENTATION_DETAIL.md)

## 4. 快速启动

### 4.1 安装依赖

```powershell
pip install -r requirements.txt
```

### 4.2 配置环境变量

建议从 `.env.example` 复制一份到 `.env`，至少补齐：

```env
API_HOST=localhost
API_PORT=8110
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
DEEPSEEK_API_KEY=your_deepseek_api_key
```

常用说明：

- `API_PORT` 仅允许 `8110-8119`
- `SUBMIT_TASK_TTL_SECONDS` 控制异步提交任务保留时长
- `SUBMIT_TASK_MAX_WORKERS` 控制异步提交并发
- `ENABLE_METRICS=true` 时会启用请求与调用指标

### 4.3 启动方式

推荐直接启动增强版 API：

```powershell
python -m app.api_enhanced
```

也可以使用交互式启动脚本：

```powershell
python start_enhanced.py
```

### 4.4 常用访问地址

默认端口以 `8110` 为例：

| 用途 | 地址 |
| --- | --- |
| 首页 | `http://127.0.0.1:8110/` |
| Swagger | `http://127.0.0.1:8110/docs` |
| 学生入口 | `http://127.0.0.1:8110/student-workbench` |
| 教师入口 | `http://127.0.0.1:8110/teacher-workbench` |
| 管理员入口 | `http://127.0.0.1:8110/admin/portal` |
| 健康检查 | `http://127.0.0.1:8110/health` |
| 指标 | `http://127.0.0.1:8110/metrics` |

## 5. 推荐演示账号

当前代码和数据目录中可稳定使用的演示账号：

| 角色 | 姓名 | 账号 |
| --- | --- | --- |
| 管理员 | `系统管理员` | `admin01` |
| 教师 | `授课教师` | `teacher01` |
| 学生 | `dy` | `123` |
| 学生 | `test0001` | `111111` |

说明：

- 教师和管理员登录采用“姓名 + 工号”精确匹配
- 学生入口当前仍保留自动注册兼容逻辑，但更推荐使用已有账号做演示

## 6. 目录结构

```text
venture_agent_0418_v1/
├─ app/                  FastAPI 入口、Web 页面、业务接口
├─ agents/               学习辅导、项目教练、教师助手、评价专员等 Agent
├─ common/               缓存、监控、LLM 客户端
├─ data/                 SQLite、JSON 快照、证据、项目原件、报告、知识库数据
├─ docs/                 GitHub 文档主目录
├─ eval/                 Rubric 评分与证据追溯
├─ hypergraph/           超图规则与一致性诊断
├─ ingest/               本地案例与 Excel 映射导入
├─ kg/                   知识图谱查询与导入
├─ scripts/              辅助脚本
├─ start_enhanced.py     交互式启动脚本
└─ requirements.txt      Python 依赖
```

## 7. 文档导航

| 文档 | 作用 |
| --- | --- |
| [docs/FUNCTION_TRIGGER_PATHS.md](docs/FUNCTION_TRIGGER_PATHS.md) | 按功能查看“入口路径 -> 页面触发 -> 后端接口” |
| [docs/OPERATION_GUIDE.md](docs/OPERATION_GUIDE.md) | 平台级操作总手册，适合实施、演示、验收 |
| [docs/PROJECT_ACCEPTANCE_FRAMEWORK_20260425.md](docs/PROJECT_ACCEPTANCE_FRAMEWORK_20260425.md) | 项目验收文档框架，覆盖 Prompt、知识图谱、超图规则与测试说明 |
| [docs/STUDENT_MANUAL.md](docs/STUDENT_MANUAL.md) | 学生视角操作说明 |
| [docs/TEACHER_MANUAL.md](docs/TEACHER_MANUAL.md) | 教师视角操作说明 |
| [docs/ADMIN_MANUAL.md](docs/ADMIN_MANUAL.md) | 管理员视角操作说明 |
| [docs/GLOBAL_PROJECT_TYPE_DESIGN.md](docs/GLOBAL_PROJECT_TYPE_DESIGN.md) | 平台级 `商业性项目 / 公益性项目` 分流设计，覆盖数据、三端、Agent、评分与超图 |
| [docs/WEEKLY_CHECK_IMPLEMENTATION_DETAIL.md](docs/WEEKLY_CHECK_IMPLEMENTATION_DETAIL.md) | 周检汇报用的实现说明、场景、Prompt、KG/超图与权限画像总结 |
| [docs/API_DOC.md](docs/API_DOC.md) | API 分组说明、会话接口、常用调用示例 |
| [docs/DATA_SCHEMA.md](docs/DATA_SCHEMA.md) | 数据存储结构、核心 JSON/SQLite 字段 |
| [docs/AGENT_DEV_DOC.md](docs/AGENT_DEV_DOC.md) | 5 个 Agent 的职责、触发路径与开发入口 |
| [docs/EVIDENCE_SCORING_DOC.md](docs/EVIDENCE_SCORING_DOC.md) | 评分、证据、教师反馈链路 |
| [docs/HYPERGRAPH_MODEL_DOC.md](docs/HYPERGRAPH_MODEL_DOC.md) | 超图规则模型与接入点 |
| [docs/KG_DEV_DOC.md](docs/KG_DEV_DOC.md) | 本地知识库与知识图谱维护 |
| [docs/LOCAL_DATABASE_MAINTENANCE.md](docs/LOCAL_DATABASE_MAINTENANCE.md) | 本地案例库与文本库补数流程 |
| [docs/LOCAL_KNOWLEDGE_EXPANSION_GUIDE.md](docs/LOCAL_KNOWLEDGE_EXPANSION_GUIDE.md) | 本地知识材料扩展规范 |
| [docs/LOCAL_KNOWLEDGE_GENERATION_PROMPTS.md](docs/LOCAL_KNOWLEDGE_GENERATION_PROMPTS.md) | 生成知识材料的 Prompt 模板 |
| [docs/LOCAL_KNOWLEDGE_TEXT_TEMPLATE.md](docs/LOCAL_KNOWLEDGE_TEXT_TEMPLATE.md) | 三类知识文本模板 |
| [docs/MANUAL_MAPPING_EXCEL_SPEC.md](docs/MANUAL_MAPPING_EXCEL_SPEC.md) | 映射 Excel 使用说明与跳转文档 |

## 8. 当前实现重点

最近一轮已经补齐的基础能力：

- 学生主页面身份显示修复
- 异步项目提交任务持久化
- 上传大小限制统一接入
- 自动备份从提交热路径移出
- 请求级监控接入
- 学生、教师、管理员三端 Web Session 登录与页面准入
- 学生端重构为四入口工作台：`提交项目 / 撰写BP / 查看现有项目 / 个人画像`
- 学生端 `撰写BP` 已支持 `商业性项目 / 公益性项目` 分流、阶段稳态推进、Markdown 初稿预览、草稿存档/切换/删除、新建草稿、转到项目提交，以及 `下载Word`
- 全局 `project_type` 已打通到 `提交项目 -> 自动分析 -> Rubric 评分 -> 超图规则 -> 财务/资源专项分析 -> 学生/教师/管理员画像与统计 -> 本地案例检索`
- 学生端 `财务分析` 已统一左侧项目教练与右侧财务面板的数据口径；右侧最小财务测算表会在不完整时自动补齐，并支持弹窗生成项目专属盈利方案，且结果会缓存到当前项目版本，支持后续直接打开与显式 `重新生成`
- 公益项目已不再沿用纯商业盈利口径：右侧面板、超图过滤、专项判断、方案生成文案都会切换到 `资源与可持续性` 视角
- 学生端 `个人画像` 已独立为入口模式，支持能力雷达、连贯评价、指标依据查看和成长轨迹回放
- 教师端 `学情统计` 已支持 `全部项目 / 某学生的全部项目 / 某一班级的全部项目 / 某项目的全部版本` 四种模式，并在学生/班级模式下额外返回能力画像与班级洞察
- 项目教练 `trace_payload` 打通，`财务分析 / 市场分析 / 文字润色` 等问题现在会把本地图谱命中、项目片段命中和定位原因真正传到前端
- 学生端不再重复渲染“本轮依据”标签，保留结构化数据给工作记录与图谱回放使用
- 学生端与教师端工作记录统一为 `项目 -> 时间 -> 智能体` 的抽屉式归档结构
- 学生端快捷示例问题、教师端示例问题已更新，点击后更容易触发“LLM + 本地案例 / 图谱依据”的演示效果
- 管理员端重构为 `全局态势 / 用户治理 / 知识图谱` 三个主视图，并把批量导入合并回用户治理
- 管理员端知识图谱支持全局 / 项目 / 案例范围切换、`创意发现与评估 / 商业模式构建 / 模拟路演与压力测试` 三类子图切换、节点类型高亮、关系类型高亮和全量弹窗查看
- 当前统一图已扩展到 20 类节点、19 类关系，可同时承载项目结构节点、超图节点、评分维度和画像节点
- 学生端与教师端的 Markdown 展示区域已支持表格与 Mermaid 渲染，适合在 BP 预览、讲解和教学回答中输出结构图

## 9. GitHub 上传前检查

上传前建议至少完成下面几项：

1. 把 `.env`、真实 API Key、测试日志从仓库清理掉。
2. 检查 `.env.example` 是否只保留占位值，而不是真实密钥。
3. 清理 `api_stdout.log`、`api_stderr.log`、`app.log`、`tmp_*` 等临时文件。
4. 确认 `data/` 中是否存在不适合公开提交的真实业务数据。
5. 按本文档导航抽样验证学生、教师、管理员三条链路。

## 10. 推荐阅读顺序

如果你是第一次接手这个项目，建议按这个顺序阅读：

1. 本 README
2. [docs/WEEKLY_CHECK_IMPLEMENTATION_DETAIL.md](docs/WEEKLY_CHECK_IMPLEMENTATION_DETAIL.md)
3. [docs/FUNCTION_TRIGGER_PATHS.md](docs/FUNCTION_TRIGGER_PATHS.md)
4. [docs/OPERATION_GUIDE.md](docs/OPERATION_GUIDE.md)
5. [docs/STUDENT_MANUAL.md](docs/STUDENT_MANUAL.md)
6. [docs/TEACHER_MANUAL.md](docs/TEACHER_MANUAL.md)
7. [docs/ADMIN_MANUAL.md](docs/ADMIN_MANUAL.md)
8. [docs/API_DOC.md](docs/API_DOC.md)
9. [docs/DATA_SCHEMA.md](docs/DATA_SCHEMA.md)
