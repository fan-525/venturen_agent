# Agent 开发文档

当前系统实际在用的核心 Agent 共 5 个：

- `learning_coach`
- `project_coach`
- `competition_judge`
- `teacher_helper`
- `evaluator`

## 1. 功能触发路径

| Agent | 角色 | 页面触发路径 | 接口 |
| --- | --- | --- | --- |
| `learning_coach` | 学生 | 学生端左侧 `学习辅导` | `POST /learning_coach/ask` |
| `project_coach` | 学生 | 学生端左侧 `项目教练` | `POST /project_coach/ask` |
| `competition_judge` | 学生 | 学生端左侧 `竞赛评委` | `POST /judge_agent/ask` |
| `teacher_helper` | 教师 | 教师端左侧 `教师助手` | `POST /teacher_agent/ask`，`agent=teacher_helper` |
| `evaluator` | 教师 | 教师端左侧默认 `评价专员` | `POST /teacher_agent/ask`，`agent=evaluator` |

## 2. 代码入口

| Agent | 文件 |
| --- | --- |
| `learning_coach` | `agents/learning_coach.py` |
| `project_coach` | `agents/project_coach.py` |
| `competition_judge` | `agents/competition_judge.py` |
| `teacher_helper` | `agents/teacher_helper.py` |
| `evaluator` | `agents/evaluator.py` |

公共依赖：

- `common/deepseek_client.py`
- `common/llm_client.py`
- `kg/kg_query.py`
- `eval/rubric_scoring.py`
- `hypergraph/consistency_check.py`

## 3. Agent 说明

### 3.1 `learning_coach`

职责：

- 概念解释
- 方法指导
- 练习任务生成
- 反代写边界控制
- 在合适时补充本地案例、知识节点和项目片段作为辅助说明，而不是机械套模板

常见输入：

- 概念问题
- 方法论问题
- 学习任务拆解请求

常见输出：

- 先直接回答用户问题
- 再补一个贴近本地案例或当前项目的说明
- 必要时继续给出常见误区和下一步练习建议

当前实现注意点：

- 学习辅导不再返回“稳定模式”之类的前端兜底文案
- 对概念问答，优先回答定义、用途、使用场景，再补本地案例参考
- 会返回结构化 `trace_payload`，供前端展示本地命中案例、知识节点、项目片段和命中原因

### 3.2 `project_coach`

职责：

- 结合当前项目版本输出修复建议
- 使用评分、规则问题、历史对话做下一步规划
- 支持 `版本诊断 / 市场分析 / 财务分析 / 文字润色` 四类工作流
- 根据用户问题自动切换专项分析，而不是进入旧的会商模式
- 本地知识库作为补充证据注入，不替代 LLM 对当前问题的直接回答

依赖上下文：

- 当前 `project_id`
- 当前 `version`
- 超图问题
- 自动评分结果

典型输入：

- `当前这一版最该先修什么？`
- `请帮我做市场分析，看看目标用户和场景。`
- `请帮我做财务分析，重点看收入、成本和回本路径。`
- `请帮我做文字润色，把这一页改清楚。`

当前实现注意点：

- 已删除旧的 `多视角讨论 / 会商记录` 模块
- 回答会带回结构化 `trace_payload`
- `trace_payload` 会写明命中的本地案例、项目片段、知识节点、关系路径和命中原因
- 前端会把这些信息用于工作记录和图谱依据展示

### 3.3 `competition_judge`

职责：

- 模拟评委提问
- 模拟追问
- 参考答案引导
- 结合本地优秀案例补充“评委为什么会这么问”

使用建议：

- 与学生当前项目版本联动使用
- 适合路演和答辩训练

当前实现注意点：

- 回答不只给问题列表，也会尽量给提问理由和参考作答方向
- 会返回结构化本地依据，便于教师演示“为什么命中这个案例”

### 3.4 `teacher_helper`

职责：

- 班级洞察
- 风险项目识别
- 教学安排建议
- 学生能力画像解释
- 为教师工作记录和干预策略提供解释性建议

依赖上下文：

- 教师负责班级
- 班级项目列表
- 学生能力画像

当前实现注意点：

- 教师端工作记录现在与学生端一致，按 `项目 -> 时间 -> 智能体` 归档
- 教师干预建议可以指定作用到哪个智能体
- 输出应优先结合项目记录、画像、班级数据，不只返回抽象建议

### 3.5 `evaluator`

职责：

- 给出项目评分建议
- 解释各维度得分依据
- 帮助教师快速定位扣分点
- 把规则命中、证据状态和文本锚点尽量串成可解释结论

依赖上下文：

- 当前项目版本
- 自动评分结构
- 证据状态

当前实现注意点：

- 评分解释应尽量引用规则命中、证据状态和原文锚点
- 适合作为教师评分前的辅助判读，不直接替代教师最终判断

## 4. 开发操作说明

### 4.1 修改 Agent 提示词或逻辑

步骤：

1. 找到对应 `agents/*.py`
2. 修改提示词、上下文拼装或输出解析
3. 在对应页面或 Swagger 复测接口
4. 检查是否影响前端展示字段

### 4.2 验证 Agent

推荐顺序：

1. 先在 Swagger 调单接口
2. 再到学生端/教师端页面做完整链路验证

建议重点验证的问题：

1. 是否先回答用户真实问题，而不是先输出模式说明
2. 是否在回答中自然补入本地案例，而不是生硬拼接
3. `trace_payload` 是否包含足够的命中原因，能支持前端展示图谱依据
4. 无项目上下文时是否仍能完成基础问答

### 4.3 关注的回归点

- 是否仍返回前端期望字段
- 是否仍符合边界控制要求
- 是否仍可在无项目上下文时给出合理兜底
- 是否仍能正确输出 `trace_payload`
- 示例问题点击后是否能稳定触发“LLM + 本地案例/图谱依据”的演示效果

## 5. 当前注意点

- 学生 Agent 更偏“项目训练”
- 教师 Agent 更偏“教学和批改”
- 页面层已经绑定固定 Agent 名称，修改枚举时要同步前端

## 6. 相关文档

- API 文档：[API_DOC.md](API_DOC.md)
- 功能触发路径：[FUNCTION_TRIGGER_PATHS.md](FUNCTION_TRIGGER_PATHS.md)
