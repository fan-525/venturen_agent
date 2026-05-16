# Prompt、知识图谱与超图深度说明

更新时间：2026-04-24  
适用范围：`venture_agent_0418_v1` 当前仓库  
重点回答四件事：

1. 当前项目里到底有哪些 Prompt，在做什么
2. `商业项目` 和 `公益项目` 的分流是怎么落到 Prompt、评分和规则里的
3. 知识图谱与超图分别怎么建、怎么分、为什么这样分
4. 图谱/超图在回答与展示过程中，怎样保证“引用到的内容真的是原文相关内容”

---

## 1. 文档范围与阅读方式

本文档不是概念科普，而是基于当前仓库的真实代码、真实数据和真实前端路径进行说明。  
重要更新：

- 2026-04-24 起，项目中的多数核心在线 Prompt 已从 `.py` 内联字符串收口到 `agents/prompts/`，并通过 `common/prompt_loader.py` 统一加载。
- 因此，当前项目不再是“学习辅导用静态 Prompt，其他 Agent 主要靠运行时硬编码字符串”，而是“学习辅导 + 项目教练 + 竞赛评委 + 教师端 + 财务/盈利 + BP 共创”都已进入文件化 Prompt 管理。
- `agents/prompts/project_coach_prompt.txt`、`agents/prompts/competition_judge_prompt.txt` 仍可视为历史静态样稿，但当前实际在线主逻辑已经切换到更细粒度的 prompt 文件。

重点参考文件如下：

- Prompt 与 Agent：
  - `common/prompt_loader.py`
  - `agents/prompts/learning_coach_prompt.txt`
  - `agents/prompts/project_coach_grounded_full_prompt.txt`
  - `agents/prompts/project_coach_grounded_lite_prompt.txt`
  - `agents/prompts/project_coach_workflow_prompt.txt`
  - `agents/prompts/competition_judge_ask_prompt.txt`
  - `agents/prompts/competition_judge_followup_prompt.txt`
  - `agents/prompts/competition_judge_model_answer_prompt.txt`
  - `agents/prompts/competition_judge_workflow_persona_prompt.txt`
  - `agents/prompts/competition_judge_pitch_feedback_prompt.txt`
  - `agents/prompts/teacher_helper_prompt.txt`
  - `agents/prompts/evaluator_prompt.txt`
  - `agents/prompts/market_analysis_prompt.txt`
  - `agents/prompts/finance_analysis_prompt.txt`
  - `agents/prompts/profit_plan_prompt.txt`
  - `agents/prompts/targeted_recheck_prompt.txt`
  - `agents/prompts/rewrite_reply_prompt.txt`
  - `agents/prompts/bp_copilot_prompt.txt`
  - `agents/learning_coach.py`
  - `agents/project_coach.py`
  - `agents/competition_judge.py`
  - `agents/evaluator.py`
  - `agents/teacher_helper.py`
- 学生端 / 教师端 / 管理员端主链路：
  - `app/api.py`
  - `app/web/student_workbench.html`
  - `app/web/teacher_workbench.html`
  - `app/web/admin_dashboard.html`
- 图谱 / 超图 / 评分：
  - `kg/unified_graph_builder.py`
  - `kg/vector_retrieval.py`
  - `hypergraph/hypergraph_schema.py`
  - `hypergraph/consistency_check.py`
  - `eval/rubric_scoring.py`
  - `data/rubric/competition_templates.json`
  - `data/report/unified_graph_report.json`

---

## 2. 系统总览：Prompt、图谱、超图如何协同

当前系统不是“一个大模型 + 一个聊天框”，而是 4 层协同：

### 2.1 交互层

由三端页面触发：

- 学生端：学习辅导、项目教练、竞赛评委、BP 共创、财务分析、盈利方案、个人画像
- 教师端：评价专员、教师助手、班级洞察、学生画像
- 管理员端：用户管理、全局看板、知识图谱、超图视图

### 2.2 Prompt 层

不同入口并不共用一个 Prompt，而是按任务拆分：

- 学习辅导：强调“先启发、再解释、少代写”
- 项目教练：强调“围绕当前项目版本给诊断与修复动作”
- 竞赛评委：强调“分阶段追问、压问、给参考答案”
- 教师评价：强调“引用维度分数、规则命中、缺失证据”
- BP 共创：强调“阶段推进、类型分流、草稿 JSON 输出”
- 财务分析/盈利方案：强调“面板与左侧回答口径一致”

### 2.3 检索与结构层

回答不是完全靠模型裸生成，而是尽量基于：

- 当前项目原文
- 本地知识图谱节点
- 本地案例材料
- 项目切片 `projectsection/projectchunk`
- 超图规则命中与断裂结果

### 2.4 评估与可解释层

系统不是只返回一句话，而是尽量保留：

- 命中的知识节点
- 关联关系
- 原文切片
- 规则 ID
- 缺失证据
- 维度得分
- 工作记录中的推理链路

这也是本项目答辩时最该强调的点：  
它是“带结构约束与证据链的多角色双创训练系统”，不是普通聊天机器人。

---

## 3. Prompt 全景图

## 3.1 Prompt 结构总表

| 模块 | Prompt 位置 | 主要目标 | 输出形式 |
| --- | --- | --- | --- |
| 学习辅导 | `agents/prompts/learning_coach_prompt.txt` + `agents/learning_coach.py` | 启发式教学、定义解释、反代写 | 自然语言 |
| 项目教练 | `agents/prompts/project_coach_grounded_full_prompt.txt`、`project_coach_grounded_lite_prompt.txt`、`project_coach_workflow_prompt.txt` + `agents/project_coach.py` | 围绕当前项目和当前问题做 grounded 诊断与工作流回答 | Markdown / JSON |
| 竞赛评委 | `agents/prompts/competition_judge_*` + `agents/competition_judge.py` | 分阶段提问、追问、参考答案、人格化答辩复盘 | Markdown |
| 评价专员 | `agents/prompts/evaluator_prompt.txt` + `agents/evaluator.py` | 给分、缺失证据、修复建议 | Markdown |
| 教师助手 | `agents/prompts/teacher_helper_prompt.txt` + `agents/teacher_helper.py` | 教学建议、学情解读、班级洞察 | Markdown |
| 市场分析 / 财务分析 / 润色 / 定向复核 | `agents/prompts/market_analysis_prompt.txt`、`finance_analysis_prompt.txt`、`rewrite_reply_prompt.txt`、`targeted_recheck_prompt.txt` + `app/api.py` | 围绕当前项目问题给专项回复 | Markdown |
| 盈利方案/可持续方案 | `agents/prompts/profit_plan_prompt.txt` + `app/api.py` | 基于财务分析生成行动方案 | Markdown |
| BP 共创 | `agents/prompts/bp_copilot_prompt.txt` + `app/api.py` | 多轮共创，维护草稿状态 | JSON |
| 评分解释 / 一致性筛选 / 规则定位 / 画像叙述 | `agents/prompts/dimension_reasoning_prompt.txt`、`consistency_top_issues_prompt.txt`、`consistency_rule_locator_prompt.txt`、`student_ability_*` + `app/api.py` | 内部 JSON 推理与画像补充 | JSON |

## 3.1.1 当前 Prompt 组织方式

当前仓库里的 Prompt 组织已分成 3 层：

1. 文件化 Prompt：
   当前线上最主要的一层，统一放在 `agents/prompts/`。
2. 轻量运行时拼装：
   主要是把当前问题、检索结果、项目类型、维度分数等变量塞进模板。
3. 兜底函数：
   当 LLM 失败、输出结构不合法或无配置时，退回到本地 fallback。

这意味着现在的维护方式已经从“每个函数里硬写一大段字符串”转成了“模板文件 + 少量变量注入 + fallback”。

## 3.2 静态 Prompt：学习辅导

文件：`agents/prompts/learning_coach_prompt.txt`

### 核心定位

学习辅导 Agent 不是直接替学生写答案，而是：

- 先回答学生当前问题
- 再用一个追问把学生往下带
- 必要时补一个本地案例或知识点
- 避免机械的“六段式模板”

### 关键约束

Prompt 里明确要求：

- 默认不要直接给可提交成稿
- 定义型问题先解释概念，再讲在 BP 里的落点
- 如果是“下一步做什么”，先给最关键 2-3 点
- 如果学生贴了自己的草稿，先指出具体问题，不整段重写
- 不要每次都硬套固定标题

### 这类 Prompt 的价值

它解决的是“大一新生完全不会”的入口问题。  
如果没有这层约束，模型很容易一上来直接输出一篇假大空 BP，训练价值会很低。

## 3.3 学习辅导中的动态 Prompt

文件：`agents/learning_coach.py`

当前实现里，学习辅导不是只有一个模板，还包含多类动态 Prompt。

### 3.3.1 入门定义兜底 Prompt

典型函数：

- `_is_bp_intro_question`
- `_build_bp_intro_answer`

当前逻辑已经针对以下问题做了专门兜底：

- `什么是商业计划书`
- `BP 怎么写`
- `我是大一新生/零基础/小白`

这段兜底回答的特点是：

- 先一句话定义 BP
- 再拆成 6 个问题
- 再给“最小版本写法”
- 商业/公益在第 4、5 点就开始分流

这类兜底非常重要，因为它决定了系统在“入门定义题”上不会答偏。

### 3.3.2 意图识别 Prompt

学习辅导里存在单独的意图识别 JSON Prompt，用来判断学生问题更像：

- 定义题
- 优先级判断
- 组织结构问题
- 案例理解
- 复盘/审阅类问题

这一步的价值是：  
同样一句“怎么写”，不同上下文可能对应不同回答风格。  
先识别意图，后续回答才不会一律模板化。

### 3.3.3 回答修复 Prompt

学习辅导里还有：

- `repair_prompt`
- `rewrite_prompt`

用途是：

- 如果大模型回答太僵、太模板、太像流水线
- 或者没贴合当前问题
- 则再触发一轮“改写为更自然、更短、更可执行”的修复

这说明当前项目并不是“模型说什么就原样上屏”，而是已经有一层回答质量修复。

### 3.3.4 工作流 Prompt

学习辅导还支持工作流模式，例如：

- 创意发现
- 概念解释
- 结构化引导

这类 Prompt 的共性是：

- 会带上结构化依据 `prompt_context`
- 会带上图谱命中的术语
- 如果模型输出不满足预期章节，会回退到 fallback

## 3.4 项目教练 Prompt

当前主文件：

- `agents/prompts/project_coach_grounded_full_prompt.txt`
- `agents/prompts/project_coach_grounded_lite_prompt.txt`
- `agents/prompts/project_coach_workflow_prompt.txt`
- `agents/project_coach.py`

### 核心定位

项目教练与学习辅导不同，它面对的是“已有项目版本”：

- 不是泛泛教学
- 而是当前版本哪里断裂、为什么断裂、先修什么

### 动态 Grounded JSON Prompt

项目教练真正高频使用的是 `agents/project_coach.py` 里的 grounded JSON Prompt。

它的关键点是：

- 只能基于 `grounding JSON` 回答
- 当前项目原文是主依据
- 图谱节点、本地知识、案例只做补充
- `direct_answer` 先直接回答用户问题
- `diagnosis/risks/questions/plan/knowledge` 按需填写，不强行凑满

这层设计非常关键，因为它把“项目教练”从模板生成器，收紧成“有证据来源的版本分析器”。

### 为什么还要有 lite prompt

当前实现中还有更轻量的 `lite_prompt`，原因很现实：

- 如果用户只是问一个很具体的小问题
- 没必要总跑最重的诊断 Prompt
- 用 lite 版更稳定、更快，也更自然

### 工作流 Prompt

项目教练还有独立工作流，例如：

- `idea_validation`
- `business_canvas`
- `logic_check`
- `research_retro`
- `strategy_council`

尤其 `strategy_council` 会模拟：

- 市场分析 Agent
- 财务分析 Agent
- 文案润色 Agent
- 主持结论
- 下一步分工

这非常贴合老师提出的“教练同时扮演市场分析专员、财务分析师、文案润色员”的要求。

### 学生端专项 Prompt 已文件化

除了 `agents/project_coach.py` 里的主诊断与工作流 Prompt，学生端专项模式也已经独立成文件化 Prompt：

- `agents/prompts/market_analysis_prompt.txt`
- `agents/prompts/finance_analysis_prompt.txt`
- `agents/prompts/profit_plan_prompt.txt`
- `agents/prompts/rewrite_reply_prompt.txt`
- `agents/prompts/targeted_recheck_prompt.txt`

这些 Prompt 的共同特点是：

- 先答用户当前这一问
- 再围绕当前项目原文补判断
- 明确限制章节和输出结构
- 避免把专项分析答成通用大模板

## 3.5 竞赛评委 Prompt

当前主文件：

- `agents/prompts/competition_judge_ask_prompt.txt`
- `agents/prompts/competition_judge_followup_prompt.txt`
- `agents/prompts/competition_judge_model_answer_prompt.txt`
- `agents/prompts/competition_judge_workflow_persona_prompt.txt`
- `agents/prompts/competition_judge_pitch_feedback_prompt.txt`
- `agents/competition_judge.py`

### 基础职责

竞赛评委模拟器的任务不是“回答学生”，而是：

- 第一轮提问
- 第二轮追问
- 第三轮给评委认可的回答结构

### 分阶段 Prompt 设计

`_llm_prompt_by_stage` 明确拆成三段：

#### `ask`

- 只输出 `### 评委提问` 和 `### 作答要求`
- 必须是 1 个主问题 + 2-3 个必须回答的小点

#### `followup`

- 只输出 `### 继续追问`、`### 薄弱点`、`### 回答要求`
- 必须针对上一轮回答最弱的一点继续压问
- 不能换题

#### `model_answer`

- 输出 `### 评委参考答案`、`### 本轮结论`、`### 下一步`
- 给出可直接复用的结构化回答

### 这套 Prompt 的价值

它让答辩训练真正具备“轮次感”和“压力感”。  
如果没有分阶段控制，模型很容易每轮都像在重新开题，而不是在模拟真实追问。

## 3.6 评价专员 Prompt

文件：`agents/prompts/evaluator_prompt.txt` + `agents/evaluator.py`

### 核心定位

评价专员是教师端的“评分解释器”，不是简单打分器。

它的 Prompt 明确要求：

- 先给结论：建议分数区间 + 一句话总评
- 再按维度说明为什么得当前分
- 引用维度分数、规则 ID、缺失证据、原文锚点
- 给出教师下一步应先看哪个维度、让学生补哪份证据

### 这层 Prompt 的价值

老师最怕的是“给了个分数但讲不清为什么”。  
评价专员的作用就是把“分数”变成“有证据、有维度、有规则、有动作”的教学反馈。

## 3.7 教师助手 Prompt

文件：`agents/prompts/teacher_helper_prompt.txt` + `agents/teacher_helper.py`

### 核心定位

教师助手主要处理：

- 风险性最高的项目
- 分层教学计划
- 某个学生能力分析
- 某个学生五维图解读

### 关键约束

Prompt 明确写了：

- 如果问题是学生能力分析，只允许输出学生能力结论与教学建议
- 如果上下文里存在学生能力画像，必须以画像分值为准
- 先给结论，再给依据
- 必须引用可验证数据

这就避免了教师助手把“教学建议”答成“项目改稿建议”。

## 3.8 财务分析 Prompt

文件：`agents/prompts/finance_analysis_prompt.txt` + `app/api.py` 中 `generate_finance_analysis_reply`

### 核心定位

这里的 Prompt 不是通用财务课件，而是为右侧财务分析面板服务。  
当前最关键的一条约束是：

`同一项目的财务结论要可复用到右侧财务面板，因此不要写互相冲突的判断口径。`

这正是为了防止：

- 左侧项目教练说一套
- 右侧财务面板又说另一套

### 固定章节

该 Prompt 强制六个章节：

- `### 财务判断`
- `### 商业模式与市场自洽性`
- `### 市场规模推导验证`
- `### 成本结构诊断`
- `### 财务健康三检`
- `### 下一步动作`

### 关键约束

- 要区分“已知事实”和“待验证假设”
- 不允许生成任何项目都能套用的空泛模板
- 如果给测算表，至少要 4 行有效内容
- 公益项目仍使用同一结构，但重点切到服务对象、资源筹措、预算安排、社会价值和可持续机制

## 3.9 盈利方案 / 可持续方案 Prompt

文件：`agents/prompts/profit_plan_prompt.txt` + `app/api.py` 中 `generate_profit_plan_reply`

### 核心定位

它不是单独凭空生成，而是：

1. 先读取当前项目的财务分析结果
2. 再结合项目事实卡和正文摘录
3. 输出四个章节

### 固定章节

- `### 收入来源`
- `### 成本控制`
- `### 盈利模式`
- `### 实施步骤`

### 为什么这个 Prompt 比普通“生成商业模式”更难

因为它被明确要求：

- 每节都自然吸收至少 1 条项目事实卡
- 不能单独列“原文依据”一节
- 必须写出 TAM/SAM/SOM 收敛口径
- 必须有表格
- 必须分 30/60/90 天
- 不能反复说“该项目可通过”“形成商业闭环”这种套话

也就是说，这个 Prompt 的设计目标就是“去模板化”。

## 3.10 BP 共创 Prompt

文件：`agents/prompts/bp_copilot_prompt.txt` + `app/api.py` 中 `/bp_copilot/ask`

### 这是整个项目最关键的 Prompt 之一

因为它直接维护 BP 草稿状态，并驱动右侧面板。

### 输出协议

BP 共创必须输出 JSON，字段固定为：

- `answer`
- `current_stage`
- `project_type`
- `project_name`
- `idea_seed`
- `elevator_pitch`
- `target_users`
- `core_pain`
- `solution`
- `business_model`
- `competition`
- `financial_plan`
- `milestones`
- `risks`
- `next_actions`
- `draft_markdown`

### 核心约束

- 不是一次性代写终稿，而是多轮沉淀
- `current_stage` 只能在规定阶段中选
- 同一阶段通常至少连续 2-3 轮
- 商业/公益项目必须按不同重点推进
- `draft_markdown` 要更详细，优先用 Markdown、表格和配图建议
- 必须紧扣当前学生给出的信息，禁止泛化成通用大模板

### 为什么这个 Prompt 对本项目最关键

因为它直接决定：

- 共创是否像真正陪跑，而不是一键代写
- 右侧 BP 草稿是否可持续更新
- 是否能导出 Word
- 是否能区分商业与公益项目

## 3.11 内部 JSON Prompt

这类 Prompt 不直接面向学生或教师页面，但它们会深刻影响前台看到的评分解释、规则命中、画像说明与证据链质量。

当前已文件化的内部 JSON Prompt 主要包括：

- `agents/prompts/dimension_reasoning_prompt.txt`
- `agents/prompts/consistency_top_issues_prompt.txt`
- `agents/prompts/consistency_rule_locator_prompt.txt`
- `agents/prompts/student_ability_narrative_prompt.txt`
- `agents/prompts/student_ability_reasons_prompt.txt`

它们的共同作用是：

- 把“评分 / 一致性 / 画像”从散落在代码里的提示语，收口成可单独维护的 JSON Prompt
- 让 LLM 只在被约束的结构中发挥，而不是自由散文生成
- 为前台提供更稳定的字段，例如 `reason`、`evidence_quote`、`confidence`

这类 Prompt 的设计原则和学习辅导是一致的：

- 先盯输入里已经有的事实
- 不编造证据
- 尽量让每个字段只承担一种职责
- 出错时可以稳定 fallback

---

## 4. 商业项目与公益项目的 Prompt 分流

这是本项目的重点之一。  
当前实现并不是只在 `撰写BP` 里分一下，而是已经开始进入全局主属性设计。

## 4.1 统一主属性：`project_type`

统一归一化逻辑存在于：

- `app/api.py`
- `hypergraph/hypergraph_schema.py`
- 前端 `student_workbench.html`

支持的主类型为：

- `commercial`
- `public_welfare`

### 为什么必须把它做成全局主属性

因为商业项目和公益项目在以下方面天然不同：

- 核心成功标准不同
- 关注的风险不同
- 需要被追问的节点不同
- 财务/资源逻辑不同
- 评分权重不同
- 超图规则适用范围不同

如果只在某个局部弹窗里选一次类型，而不让它进全链路，后面一定会出现口径冲突。

## 4.2 Prompt 侧的差异化

| 场景 | 商业项目重点 | 公益项目重点 |
| --- | --- | --- |
| 学习辅导 | 谁付费、怎么成交、收入成本 | 谁受益、谁支持、资源从哪里来 |
| BP 共创 | 商业模式、成交路径、回本逻辑 | 服务机制、资源筹措、社会价值、可持续机制 |
| 财务分析 | 付费方、单价、成本、毛利、回本 | 服务对象、资源来源、预算、持续支持 |
| 盈利方案 | 收入来源、成本控制、单位经济 | 资源来源、预算安排、协同执行、可持续机制 |
| 答辩追问 | 市场空间、壁垒、财务闭环 | 目标对象边界、服务闭环、资源持续性 |

## 4.3 评分侧的差异化

文件：`eval/rubric_scoring.py`

当前已经有两层差异化：

### 权重调整

`PUBLIC_WELFARE_WEIGHT_MULTIPLIERS`

作用：

- 对公益项目的部分维度权重进行增减
- 让系统不再按纯商业口径去压公益项目

### 维度补丁

`PUBLIC_WELFARE_DIMENSION_PATCH`

作用：

- 改写部分维度的描述、证据关键词和风险关键词
- 尤其是把“商业模式”解释成更偏“服务机制/合作机制/资源持续性”的视角

## 4.4 超图侧的差异化

文件：`hypergraph/hypergraph_schema.py`

### 共用规则

适用于所有项目，例如：

- H1 客户/对象与价值错位
- H2 渠道不可达
- H4 TAM 口径混乱
- H5 需求证据不足
- H6 竞品对比不可比
- H10 里程碑不可交付
- H11 合规缺口
- H15 评分项证据不足

### 商业项目专属规则

- H3 定价无证据
- H8 单位经济不成立
- H17 财务测算缺失
- H20 收入模型单一
- H21 现金流断裂风险

### 公益项目专属规则

- H26 服务对象界定模糊
- H27 服务机制不闭环
- H28 资源筹措无着落
- H29 社会价值指标缺失
- H30 可持续机制不足

### 这意味着什么

如果项目被标记为公益项目：

- 商业专属超边可以隐藏或不适用
- 公益专属超边才会成为主链路

这正是“公益项目不应该被强行套进盈利闭环”的底层保障。

## 4.5 画像侧的差异化

当前学生画像、班级画像已经逐步把类型差异吸收进汇总逻辑，但答辩时建议明确强调：

- 全局画像仍可聚合所有项目
- 但解释时需要区分商业类项目表现与公益类项目表现
- 否则“商业推演力”和“社会价值设计力”容易被混在一起，解释失真

---

## 5. 知识图谱体系

## 5.1 当前图谱不是一层，而是两层半

### 第一层：基础 KG

来自 `data/kg_data/*.json` 的基础知识节点，偏“知识库/案例库/规则库”。

当前基础节点数量：

| 节点类型 | 数量 |
| --- | ---: |
| artifact | 17 |
| case | 57 |
| case_template | 1 |
| concept | 211 |
| method | 40 |
| metric | 37 |
| mistake | 85 |
| playbook | 7 |
| project | 63 |
| rule | 25 |
| task | 13 |

基础关系数量：

| 关系类型 | 数量 |
| --- | ---: |
| exemplified_by_relation | 299 |
| measured_by_relation | 24 |
| produces_relation | 16 |
| related_to_relation | 80 |
| uses_relation | 38 |

### 第二层：统一图谱派生层

由 `kg/unified_graph_builder.py` 构建，把项目、章节、片段、超边、画像、班级等统一拉进一张图。

派生节点数量：

| 节点类型 | 数量 |
| --- | ---: |
| rubricdimension | 10 |
| studentprofile | 12 |
| teacherprofile | 2 |
| classroom | 6 |
| projectprofile | 6 |
| projectsection | 1639 |
| projectchunk | 1693 |
| hypernode | 2628 |
| hyperedge | 1956 |

派生关系数量：

| 关系类型 | 数量 |
| --- | ---: |
| belongs_to_relation | 10 |
| managed_by_relation | 3 |
| owned_by_relation | 6 |
| has_section_relation | 1639 |
| has_chunk_relation | 1693 |
| mentions_relation | 8493 |
| supports_relation | 2274 |
| evidenced_by_relation | 5015 |
| has_hypernode_relation | 2717 |
| has_hyperedge_relation | 2022 |
| uses_hypernode_relation | 6813 |
| covers_relation | 4614 |
| checks_relation | 4614 |
| impacts_dimension_relation | 59 |
| triggers_relation | 811 |

### 第三层：前端展示子图

管理员端并不是每次都把 8508 个节点、41240 条关系全量硬塞给用户，而是按主题切子图：

- 创意发现与评估
- 商业模式构建
- 模拟路演与压力测试

这层不是新数据，而是对统一图谱的可视化裁剪。

## 5.2 当前图谱总量

来自 `data/report/unified_graph_report.json`：

- 全部节点：8508
- 全部关系：41240
- 全部节点类型：20
- 全部关系类型：20

这组数字说明当前项目已经不是一个“小型 case graph”，而是一个把知识库、项目片段、超图、评分、画像打通的统一图谱。

## 5.3 知识图谱节点分类

为了答辩讲清楚，建议按“作用”而不是按文件名分类。

### A. 基础知识节点

包括：

- `concept`
- `method`
- `metric`
- `mistake`
- `playbook`
- `task`
- `rule`
- `artifact`

#### 为什么保留

这些节点回答的是“应该知道什么、可以怎么做、常犯什么错、应该拿什么证据”。

#### 高频节点

- `concept`
- `mistake`
- `rule`

#### 高价值节点

- `rule`：能直接连接评分和超图
- `playbook`：能给出修复动作
- `method`：能把“建议”落到具体方法

### B. 案例与项目节点

包括：

- `case`
- `project`
- `projectprofile`
- `projectsection`
- `projectchunk`

#### 为什么保留

这是“从抽象知识落到具体 BP 正文”的关键层。  
尤其 `projectsection/projectchunk` 是实现“命中原文内容”的基础。

#### 高频节点

- `projectsection`
- `projectchunk`

#### 高价值节点

- `projectchunk`：最接近原文叶子节点
- `projectprofile`：是图谱与项目实例之间的桥

### C. 超图镜像节点

包括：

- `hypernode`
- `hyperedge`

#### 为什么保留

图谱本身偏“知识与引用”，超图偏“闭环与断裂”。  
把超图镜像为图谱节点后，系统才能把“规则诊断”也放进同一张解释网络里。

#### 高频节点

- `hypernode`
- `hyperedge`

#### 高价值节点

- `hyperedge`：直接反映闭环类型
- `hypernode`：把正文中的“客户细分/价值主张/资源来源”等语义位点显式化

### D. 评分与画像节点

包括：

- `rubricdimension`
- `studentprofile`
- `teacherprofile`
- `classroom`

#### 为什么保留

这些节点让系统不只是“看项目”，而是还能解释：

- 这个分是怎么来的
- 这个学生/班级的问题集中在哪
- 为什么教师应该先讲某一类知识

## 5.4 知识图谱关系分类

同样建议按“作用”分类。

### A. 结构归属关系

- `has_section_relation`
- `has_chunk_relation`
- `belongs_to_relation`
- `owned_by_relation`
- `managed_by_relation`

用途：说明项目、章节、片段、班级、教师之间的从属关系。

### B. 内容提及关系

- `mentions_relation`
- `uses_hypernode_relation`

用途：把正文片段和知识概念、超图语义节点连起来。

### C. 证据与支撑关系

- `supports_relation`
- `evidenced_by_relation`

用途：回答“这个判断是由什么片段支撑的”。

### D. 规则与评分关系

- `covers_relation`
- `checks_relation`
- `impacts_dimension_relation`
- `triggers_relation`

用途：把规则、维度、命中事件串起来，形成“为什么扣分/为什么追问”的路径。

## 5.5 管理员端三类子图

这是当前最适合对外展示的分类方式，因为它直接对应老师要求。

### 5.5.1 创意发现与评估子图

键：`idea`

#### 关注对象

- 痛点
- 场景
- 用户
- 需求
- 验证
- MVP
- 试点

#### 为什么重要

它对应的是项目最前端的“问题发现与可行性初评”。  
如果这张子图薄，后续商业模式和答辩都会飘。

### 5.5.2 商业模式构建子图

键：`business_model`

#### 关注对象

- 商业模式
- 收入
- 成本
- 定价
- 渠道
- 客户
- TAM/SAM/SOM
- 现金流

#### 为什么重要

这是“动态画布、逻辑自洽、财务分析”真正落地的子图。

### 5.5.3 模拟路演与压力测试子图

键：`pitch_stress`

#### 关注对象

- 路演
- 评委
- VC
- 银行
- 风险
- 融资
- 技术壁垒
- 合规

#### 为什么重要

它把项目写作阶段和答辩阶段连起来，是“训练闭环”的关键一环。

## 5.6 知识图谱评估方法

这是答辩时必须讲清楚的一部分。  
图谱不是“节点越多越好”，而是看是否可用、可解释、可回链原文。

### 当前建议的 5 个评估维度

#### 1. 覆盖度

看是否覆盖：

- 概念
- 方法
- 规则
- 案例
- 项目正文
- 评分维度

#### 2. 连通性

看高价值节点是否孤立：

- 规则节点是否能连到超边/维度/项目片段
- 项目片段是否能连到概念和规则
- 案例节点是否能连到正文摘要

#### 3. 原文落地性

看是否能回到：

- `projectsection`
- `projectchunk`
- `source_excerpt`

如果只停在项目名、超边名，而拿不到正文内容，解释力就不够。

#### 4. 检索相关性

看问“市场规模”时，命中的是否真是市场规模，而不是随便抓一个项目名。

#### 5. 展示可读性

看前端展示时是否：

- 有摘要
- 有原文内容
- 有命中原因
- 有关系路径
- 没有太多孤立节点

## 5.7 知识图谱与大模型的协作方式

当前项目里，知识图谱不是“全手工规则”，也不是“全 LLM 幻觉”，而是混合协作。

### 大模型参与的部分

- 回答生成
- 概念解释
- 部分检索命中后的自然语言组织
- 部分节点/案例的摘要压缩

### 非大模型或弱依赖大模型的部分

- 图谱基础数据加载
- 统一图谱构建
- 项目正文切片
- 关键词/语义检索候选
- 关系路径拼接
- 前端子图渲染

### 为什么要这样设计

因为“引用正确性”不能完全交给模型自由发挥。  
模型适合做摘要和组织语言，但“命中哪条原文、连了哪条关系”必须尽量由结构化链路提供。

---

## 6. 超图体系

## 6.1 超图的作用

知识图谱解决“知道什么、命中了什么、可以参考什么”；  
超图解决“这一版 BP 的逻辑链有没有闭环、哪里断了、为什么断”。

超图模块的核心价值是：

- 把 BP 从一堆段落，抽成结构化语义节点
- 用超边表达多个要素之间是否构成闭环
- 用规则判断哪里断裂

## 6.2 当前超边 schema 分类

文件：`hypergraph/hypergraph_schema.py`

当前超边 schema 可以按三大类理解。

### A. 通用超边

适用于商业与公益项目。

| 超边 | 作用 |
| --- | --- |
| 客户-价值匹配超边 | 看对象与价值主张是否一致 |
| 渠道触达超边 | 看触达路径是否可达 |
| TAM-SAM-SOM超边 | 看市场/服务范围是否收敛 |
| 需求证据闭环超边 | 看假设、调研、指标、结论是否闭环 |
| 竞品可比超边 | 看对比是否站得住 |
| 创新验证超边 | 看创新点是否可验证 |
| 增长漏斗超边 | 看增长路径与数据指标 |
| 里程碑交付超边 | 看资源和分工是否支撑里程碑 |
| 合规伦理超边 | 看合规、授权、服务机制 |
| 技术资源匹配超边 | 看团队/资源是否能支撑方案 |
| 实验设计超边 | 看样本、方法、指标是否成链 |
| 路演叙事超边 | 看痛点、价值、模型是否讲顺 |
| 评分证据覆盖超边 | 看评分项有没有证据覆盖 |
| 供应链依赖超边 | 看供应依赖与备选方案 |
| 客户服务超边 | 看服务与用户链路 |
| 落地验证超边 | 看试点、里程碑、验证动作 |

### B. 商业项目专属超边

| 超边 | 作用 |
| --- | --- |
| 定价支付意愿超边 | 看定价是否有支付意愿支撑 |
| 单位经济闭环超边 | 看收入、成本、盈利模型 |
| 财务健康超边 | 看收入、成本、现金流 |
| 支付转化超边 | 看支付意愿到渠道转化 |
| 商业模式闭环超边 | 看客户、价值、渠道、收入、成本、资源整体闭环 |
| 项目落地闭环超边 | 看市场、盈利、增长、里程碑、合规、竞品整体闭环 |

### C. 公益项目专属超边

| 超边 | 作用 |
| --- | --- |
| 服务对象匹配超边 | 看服务对象与需求、社会价值是否匹配 |
| 公益服务闭环超边 | 看服务对象、服务机制、合作方、资源是否成链 |
| 资源筹措超边 | 看资源来源、预算安排、合作方是否成立 |
| 社会价值评估超边 | 看社会价值是否有指标和验证方法 |
| 公益路径闭环超边 | 看对象、场景、服务、资源、合作、价值整体闭环 |
| 公益项目落地闭环超边 | 看公益项目的执行、里程碑、合规与合作闭环 |

## 6.3 超图规则分类

当前规则已经明确支持 `applies_to`。

### A. 通用规则

| 规则 | 名称 | 价值 |
| --- | --- | --- |
| H1 | 客户-价值错位 | 最基础的定位判断 |
| H2 | 渠道不可达 | 落地问题高频来源 |
| H4 | TAM口径混乱 | 市场规模最常见错误 |
| H5 | 需求证据不足 | 防止“拍脑袋立项” |
| H6 | 竞品对比不可比 | 防止伪差异化 |
| H7 | 创新点不可验证 | 防止口号式创新 |
| H9 | 增长逻辑跳跃 | 防止“写得很大但做不到” |
| H10 | 里程碑不可交付 | 防止计划虚化 |
| H11 | 合规缺口 | 防止评审阶段被一票否决 |
| H12 | 技术-资源不匹配 | 防止团队能力错配 |
| H13 | 实验设计不合格 | 技术/研究型项目高价值规则 |
| H14 | 路演叙事断裂 | 直接影响答辩感受 |
| H15 | 评分项证据不足 | 直接连接评分逻辑 |
| H16 | 团队分工不清晰 | 常见但容易修 |
| H18 | 用户画像模糊 | 影响用户、市场、方案三块 |
| H19 | 竞争壁垒缺失 | 直接影响“值不值得投/扶持” |
| H22 | 供应链依赖风险 | 实体项目高风险点 |
| H23 | 用户获取渠道单一 | 落地与增长都会被追问 |
| H24 | 产品迭代无数据支撑 | 影响持续改进可信度 |
| H25 | 客户服务缺失 | 交付闭环经常被忽略 |

### B. 商业项目高价值规则

| 规则 | 名称 | 为什么重要 |
| --- | --- | --- |
| H3 | 定价无证据 | 直接决定收费可信度 |
| H8 | 单位经济不成立 | 商业项目最关键风险之一 |
| H17 | 财务测算缺失 | 决定右侧财务分析是否有根 |
| H20 | 收入模型单一 | 影响抗风险能力 |
| H21 | 现金流断裂风险 | 决定项目是否撑得过早期 |

### C. 公益项目高价值规则

| 规则 | 名称 | 为什么重要 |
| --- | --- | --- |
| H26 | 服务对象界定模糊 | 公益项目最常见的泛化问题 |
| H27 | 服务机制不闭环 | 防止只停留在口号层 |
| H28 | 资源筹措无着落 | 没资源就无法持续 |
| H29 | 社会价值指标缺失 | 没法评估成效 |
| H30 | 可持续机制不足 | 公益项目核心生存问题 |

## 6.4 超图抽取逻辑

这也是项目很关键的一点。  
超图不是完全靠 LLM 提取，而是“规则抽取 + 结构抽取 + LLM 补充”。

### 当前抽取链路包含三部分

#### 1. Markdown/标题/表格抽取

`hypergraph/hypergraph_schema.py` 中会：

- 拆章节
- 识别字段标签
- 从表格中抽键值
- 从标题和正文提取候选节点值

这对 BP 这类半结构化文档很有效，因为很多信息就藏在章节标题和表格里。

#### 2. 关键词/别名抽取

例如：

- `盈利模型` 可以映射“盈利模式/变现模式/商业模式”
- `社会价值` 可以映射“社会效益/公益价值/服务成效”

这层能提高抽取召回率。

#### 3. LLM JSON 抽取补充

当规则抽取不够时，会调用 LLM 做结构化 JSON 提取补充。  
但最终仍会回到规则化节点集来建超图，而不是直接把 LLM 文本当最终结构。

## 6.5 超图评估方法

答辩建议从下面 5 个维度讲。

### 1. 适用性评估

看规则和超边是否按项目类型正确启用：

- 商业项目不应主要展示公益专属规则
- 公益项目不应主要展示盈利闭环专属规则

### 2. 闭环完整性评估

看核心超边是否闭合，例如：

- 商业项目至少看商业模式闭环、单位经济闭环、TAM-SAM-SOM 超边
- 公益项目至少看服务对象匹配、公益服务闭环、资源筹措、社会价值评估

### 3. 断裂定位准确性评估

看命中的规则是否真能对应到原文问题，而不是“规则很多但都很虚”。

### 4. 可修复性评估

好的超图输出，不只是告诉你错了，还要能落到：

- 缺什么节点
- 哪个链条断了
- 先补哪类证据

### 5. 前端可解释性评估

看用户是否能从超图看懂：

- 哪些节点正常
- 哪些节点异常
- 哪条超边断了
- 这些断裂影响哪个评分维度

## 6.6 超图与大模型的协作方式

### 大模型参与

- 对复杂文本补充抽取
- 对问题原因进行自然语言解释
- 对修复建议进行组织

### 规则系统负责

- 规则适用范围控制
- 超边 schema 定义
- 节点闭环判断
- 规则 ID 与评分维度映射

### 为什么必须保留规则系统

如果“是否闭环”完全交给模型判断：

- 可重复性差
- 不好解释
- 很难稳定区分商业/公益项目

因此超图层必须以规则为主，LLM 为辅。

---

## 7. 知识图谱与超图在使用过程中的引用正确性

这是当前项目最需要讲清楚的重点之一。

## 7.1 什么叫“引用正确性”

在本项目里，“引用正确性”至少包含 4 层：

1. 命中的节点是不是和问题相关
2. 节点回链到的关系是不是合理
3. 关系最终能不能落到项目原文或案例正文
4. 最终回答里引用的内容，是否和前端图谱弹窗中看到的内容一致

如果只做到第 1 层，没有做到第 3、4 层，就会出现：

- 前面提到的是 A 案例
- 后面举例却变成 B 项目
- 图谱里点开是一个节点名
- 但看不到真实正文

这就是“命中看起来很多，但引用并不稳定”。

## 7.2 当前项目的引用链路

### A. 学习辅导 / 项目教练 / 竞赛评委回答链路

大致路径为：

1. 用户问题进入 Agent
2. 抽取查询词 `query_terms`
3. 从本地知识与向量检索拿到候选命中
4. 归一化 `kg_hits`
5. 从当前项目原文切片中抽 `project_snippets`
6. 生成 `project_match_reasoning`
7. 形成 `prompt_context`
8. 把这些结构化依据喂给 Prompt
9. LLM 组织最终回答

关键函数在 `agents/local_knowledge.py`：

- `build_local_knowledge_context`
- `build_structured_retrieval_trace`

### B. 统一图谱链路

在统一图谱里，推荐理解为：

`ProjectProfile -> ProjectSection -> ProjectChunk -> HyperNode/HyperEdge -> Rule/RubricDimension`

如果要展示“真正命中的原文内容”，最终应该落在：

- `projectchunk.content`
- `projectchunk.source_excerpt`
- 或 `projectsection.content`

而不是只停在：

- 项目名
- 超边名
- 关系标签

### C. 管理员端 / 工作记录弹窗展示链路

前端已经在多个位置支持显示：

- 命中原文
- 关联案例参考
- 关联本地材料
- 命中正文内容
- BP 正文概述

这说明前端展示层已经意识到“只显示节点名不够”。

## 7.3 当前已经做对的部分

### 1. 有原文切片层

`projectsection/projectchunk` 已经存在，这非常关键。  
没有这一层，就不可能做“原文叶子节点”。

### 2. 有结构化检索 trace

`build_structured_retrieval_trace` 已经把：

- 问题词
- 本地材料命中
- 图谱节点命中
- 当前项目片段命中
- 命中推理

整理成统一的 `prompt_context`。

### 3. 有 `source_excerpt/source_material_label`

检索结果和节点上已经携带：

- `source_excerpt`
- `source_material_label`

这为“显示真实正文摘要”提供了基础。

### 4. 有证据关系

统一图谱里已经有：

- `supports_relation`
- `evidenced_by_relation`

这说明当前设计不是只做关键词命中，而是开始把“判断 <- 证据”的链路结构化。

## 7.4 当前最容易出问题的地方

这部分建议在答辩时不要回避，反而讲清楚会更显得严谨。

### 1. 命中节点和举例案例不一致

典型现象：

- 回答中先说“可以参考 A 案例”
- 但后文展开的其实是 B 项目

这通常发生在：

- 问题相关的候选命中很多
- LLM 在组织回答时把候选混写了

### 2. 只命中到项目名，没有命中到原文叶子

典型现象：

- 图谱里能看到项目节点
- 但点开 `命中正文内容` 为空

这通常说明：

- 项目节点关联到了某个主题
- 但 `projectchunk/source_excerpt` 没有稳定取到

### 3. 关系展示太抽象

例如只显示：

- `402012-精微智控｜TAM-SAM-SOM超边 -[覆盖规则]-> 未区分整体市场与可触达市场`

这种写法对研发排查有用，但对用户/评委不够。  
用户真正需要的是：

- 这个项目在 TAM/SAM/SOM 那一段原文是怎么写的
- 为什么这个写法值得参考

### 4. 自引用问题

当前项目如果在检索相似案例时把自己也带出来，会导致：

- 当前项目问自己的问题
- 图谱里又把当前项目当“参考案例”

这会降低解释质量，也会误导用户。

## 7.5 当前正确的验收口径

建议把“引用正确性”定义成下面 6 条验收标准。

### 标准 1：问题词要可解释

系统至少能说明当前这一轮围绕哪些词在查：

- 例如 `TAM/SAM/SOM`
- `服务对象`
- `支付意愿`

### 标准 2：命中节点要能说明“为什么命中”

至少应能看到：

- 匹配方式 `lexical/semantic/hybrid`
- 命中词
- 关系摘要

### 标准 3：案例命中要能落到正文概述

不是只显示项目名，而是至少显示：

- 该案例对应章节如何写
- 其原文摘要或正文摘录

### 标准 4：当前项目命中要能落到原文切片

必须尽量回到：

- 章节名
- 页码
- 原文摘录

### 标准 5：回答中的例子要和图谱弹窗一致

如果回答里举的是 `乡味直供`，那图谱展开后也应该能找到 `乡味直供` 的正文内容，不应变成别的项目。

### 标准 6：末级节点最好是“正文内容叶子”

也就是：

- 二级节点可以是项目
- 三级节点最好是该项目的正文摘要/正文切片

而不是三级节点仍然停留在“另一个项目名”。

## 7.6 当前项目中可用于增强正确性的机制

### 1. 统一图谱 builder

`kg/unified_graph_builder.py` 的价值是把：

- 项目
- 章节
- 片段
- 超边
- 评分维度

统一到一张图里。  
这样后续才能逐步从“项目名命中”进化到“正文叶子命中”。

### 2. 项目切片检索

`kg/vector_retrieval.py` 会：

- 拆页
- 拆窗口
- 拆普通文本片段

这对回链原文很重要。

### 3. 前端命中详情面板

学生端与管理员端都已经有：

- 命中原文
- 关联本地材料
- 命中正文内容
- BP 正文概述

这些 UI 位置非常适合答辩时展示“我们不是只给结论，还能展示依据”。

## 7.7 对“引用正确性”的建议答辩说法

可以直接这样讲：

> 我们现在不是把知识图谱当成一个装饰性的关系图，而是把它做成“检索命中 -> 关系回链 -> 原文叶子 -> 回答解释”的证据链系统。当前项目已经完成了项目章节、项目片段、超图节点、评分维度和本地案例的统一建图，并在工作记录和图谱弹窗中展示命中依据。下一步持续优化的重点，是进一步压缩错引、自引用和只命中项目名不命中正文叶子的情况，让末级节点稳定落到真实原文内容。

---

## 8. 知识图谱与超图的重点保留项

老师强调“频繁、重要的一定要有”，这里建议直接按“高频 + 高价值”来讲。

## 8.1 知识图谱中必须保留的高价值节点

### 必保留节点

- `concept`
- `method`
- `rule`
- `case`
- `projectprofile`
- `projectsection`
- `projectchunk`
- `hyperedge`
- `rubricdimension`

### 原因

- 没有 `concept/method`，系统就不能解释“应该怎么做”
- 没有 `rule`，系统就不能解释“为什么出问题”
- 没有 `case`，系统就不能给本地参照
- 没有 `projectsection/projectchunk`，就不能落原文
- 没有 `hyperedge`，就不能把诊断放进图里
- 没有 `rubricdimension`，就不能讲评分逻辑

## 8.2 超图中必须保留的高价值超边

### 商业项目

- 商业模式闭环超边
- 单位经济闭环超边
- TAM-SAM-SOM超边
- 定价支付意愿超边
- 财务健康超边

### 公益项目

- 服务对象匹配超边
- 公益服务闭环超边
- 资源筹措超边
- 社会价值评估超边
- 公益路径闭环超边

### 共用

- 需求证据闭环超边
- 合规伦理超边
- 里程碑交付超边
- 路演叙事超边

### 原因

这些超边分别覆盖了：

- 是否值得做
- 是否做得出来
- 是否讲得清楚
- 是否能持续
- 是否符合评分逻辑

---

## 9. 结论：本项目的重点应该怎么讲

如果只讲一句话，可以这样概括：

> 本项目的核心不是“接了几个 Agent”，而是围绕双创训练场景，把 Prompt、知识图谱、超图、评分、画像和前端可解释链路做成了一套统一系统，并且已经开始把商业项目与公益项目分成两种不同的逻辑路径。

如果要展开成 4 个重点，建议这样讲：

### 1. Prompt 不是单一模板，而是按角色、阶段、任务拆开的

学习辅导、项目教练、竞赛评委、教师评价、BP 共创、财务分析都不是同一个 Prompt 在硬扛。

### 2. 商业/公益分流不是停留在 UI，而是进了 Prompt、评分、超图和画像

这说明项目不是“做了两个标签”，而是真正改了底层判断逻辑。

### 3. 知识图谱不是只存概念，也把项目章节、正文片段、超边和评分维度统一进来了

这使得系统能够从“命中一个词”走向“回链一个证据链”。

### 4. 超图不是装饰性结构，而是规则驱动的逻辑闭环检查器

尤其在商业/公益项目分流后，超图更能体现项目诊断的专业性。

## 10. 最后建议

如果这份文档用于答辩或汇报，建议把下面三件事一起演示：

1. 用同一个问题，分别让商业项目和公益项目进入 BP 共创，看 Prompt 分流效果。
2. 在管理员端切换三种知识子图，看图谱分类展示能力。
3. 在工作记录或图谱弹窗里点开节点，看是否能回链到真实原文内容。

这三步能最直接证明：  
本项目的重点不是“会聊天”，而是“会基于结构和证据做训练、诊断和解释”。
