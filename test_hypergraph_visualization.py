"""
测试超图可视化的改进效果
"""
import os
import sys
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from hypergraph.hypergraph_visual import render_hypergraph_png

def test_hypergraph_visualization():
    """测试超图可视化"""
    
    # 示例文本 - 包含多种节点类型
    sample_text = """
    我们的客户细分是大学生和年轻白领，用户画像主要是18-25岁的在校学生。
    我们的价值主张是提供高性价比的学习辅助工具。
    我们的渠道主要是微信公众号和小程序。
    定价策略是月度会员制，用户支付意愿在每月20-50元之间。
    收入主要来自会员订阅，成本包括服务器成本和人员成本。
    关键资源包括技术团队和数据资源。
    我们的核心假设是大学生对个性化学习有强烈需求。
    验证方法是通过问卷和A/B测试，数据指标包括用户活跃度和留存率。
    调研数据显示85%的学生认为现有工具不能满足需求。
    结论是市场潜力巨大。
    市场规模TAM是2亿学生，SAM是5000万大学生，SOM是1000万目标用户。
    盈利模型是通过订阅收入和广告分成，增长路径是社群推广和内容营销。
    里程碑包括Q1完成产品开发，Q2获得1000种子用户，Q3达到1万用户。
    合规伦理方面注意保护用户隐私，获得必要授权。
    竞品对比主要与现有学习平台相比，我们的创新点是个性化推荐算法。
    团队分工包括产品经理2人，技术团队3人，运营团队2人。
    供应链依赖主要是云服务器提供商，有备选方案。
    服务机制是在线客服和用户社区。
    """
    
    # 示例问题列表 - 包含一些异常节点
    sample_issues = [
        {
            "rule_id": "H1",
            "hypergraph_info": {
                "related_nodes": ["客户细分", "价值主张"]
            }
        },
        {
            "rule_id": "H8",
            "hypergraph_info": {
                "related_nodes": ["收入", "成本"]
            }
        }
    ]
    
    # 生成可视化
    print("开始生成超图可视化...")
    result = render_hypergraph_png(
        project_id="test_project",
        text=sample_text,
        issues=sample_issues,
        target_path="test_hypergraph_visualization.png"
    )
    
    if result["success"]:
        print(f"✅ 可视化生成成功！")
        print(f"📁 文件路径: {result['image_path']}")
        print(f"📊 提取的节点数量: {len(result['nodes'])}")
        print(f"🔍 提取的节点:")
        for node_type, node_value in result['nodes'].items():
            print(f"  - {node_type}: {node_value}")
    else:
        print(f"❌ 可视化生成失败: {result['msg']}")

if __name__ == "__main__":
    test_hypergraph_visualization()