# 超图一致性模型文档

超图模块用于识别商业计划书中的结构断裂、逻辑跳跃和证据缺口，并把结果传给评分、项目教练和可视化模块。

## 1. 功能触发路径

| 触发动作 | 入口 | 接口 |
| --- | --- | --- |
| 学生提交项目 | 学生端 `项目提交` | `POST /submit_artifact*` |
| 手工项目诊断 | Swagger / 调试脚本 | `POST /diagnose` |
| 项目教练分析 | 学生端 `项目教练` | `POST /project_coach/ask` |
| 教师查看项目 | 教师端 `查看项目` | 读取项目记录中的 `system_output` |

## 2. 当前模型范围

当前一致性规则覆盖 `H1-H25`。

主要数据来源：

- `hypergraph/consistency_check.py`
- `hypergraph/hypergraph_schema.py`
- `data/hypergraph_data/rules.json`
- `data/kg_data/rule.json`

## 3. 输出结构

超图分析的主要输出字段：

- `consistency_issues`
- `consistency_issues_top3`
- `hypergraph_view`
- `diagnostic_trace`

单条问题常见字段：

- `rule_id`
- `name`
- `severity`
- `description`
- `problem_quote`
- `fix_direction`

## 4. 与业务链路的关系

超图结果会直接影响：

1. 自动评分
2. 项目教练建议
3. 教师端问题展示
4. 管理员端风险统计

## 5. 操作说明

### 5.1 如何验证超图是否生效

方法一：

1. 提交一个明显逻辑不完整的项目文本
2. 查看 `分析结果`
3. 确认是否出现 `consistency_issues_top3`

方法二：

1. 直接调用 `POST /diagnose`
2. 输入一段测试文本
3. 查看返回中的问题列表

### 5.2 如何扩展规则

步骤：

1. 修改规则数据文件
2. 修改超图结构定义
3. 验证与评分、前端显示字段是否兼容

## 6. 当前边界

- `track` 字段目前主要用于兼容，并非核心分流条件
- 规则是项目训练导向，不是法律或财务合规审计系统

## 7. 全局项目类型升级设计

当前超图规则 `H1-H25` 仍主要偏向商业项目训练逻辑。

后续如果平台把 `project_type` 升级为全局主属性，则超图层建议同步做以下演进：

1. 为规则与超边增加 `applies_to: all / commercial / public_welfare`
2. 保留一组通用规则继续服务所有项目
3. 将 `定价 / TAM / 单位经济 / 现金流` 等规则收敛为商业专属规则
4. 新增公益专属规则，如 `服务对象不清 / 服务机制断裂 / 资源筹措不可持续 / 社会价值不可衡量`
5. 新增公益节点与公益超边，使公益项目不再被迫套用盈利逻辑

详细设计请参见：

- [GLOBAL_PROJECT_TYPE_DESIGN.md](GLOBAL_PROJECT_TYPE_DESIGN.md)

## 8. 相关文档

- 评分与证据：[EVIDENCE_SCORING_DOC.md](EVIDENCE_SCORING_DOC.md)
- API 文档：[API_DOC.md](API_DOC.md)
