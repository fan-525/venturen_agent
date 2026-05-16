import os
from typing import Any, Dict, List, Set

from dotenv import load_dotenv

from hypergraph.hypergraph_schema import EntrepreneurHyperGraph

load_dotenv()

try:
    import matplotlib
    matplotlib.use("Agg", force=True)
    from matplotlib import font_manager
    import matplotlib.pyplot as plt
    import matplotlib.patches as patches
    from matplotlib.path import Path
    import numpy as np
except Exception:  # pragma: no cover
    plt = None
    font_manager = None
    patches = None
    Path = None
    np = None

REPORT_DIR = os.getenv("REPORT_DIR", "./data/report")
os.makedirs(REPORT_DIR, exist_ok=True)

# 绿色系列颜色方案用于超边区域
EDGE_COLOR = {
    "商业模式闭环超边": "#228B22",      # 森林绿
    "假设-验证闭环超边": "#32CD32",    # 亮绿色
    "项目落地闭环超边": "#2E8B57",     # 海绿色
    "客户-价值匹配超边": "#3CB371",    # 中海绿色
    "渠道触达超边": "#00FA9A",         # 春季绿
    "定价支付意愿超边": "#90EE90",     # 浅绿色
    "TAM-SAM-SOM超边": "#98FB98",      # 苍绿色
    "需求证据闭环超边": "#00FF7F",      # 春季绿2
    "竞品可比超边": "#7CFC00",          # 草坪绿
    "创新验证超边": "#ADFF2F",         # 绿黄色
    "单位经济闭环超边": "#9ACD32",     # 黄绿色
    "增长漏斗超边": "#6B8E23",          # 橄榄绿
    "里程碑交付超边": "#556B2F",       # 暗橄榄绿
    "合规伦理超边": "#808000",          # 橄榄色
    "技术资源匹配超边": "#6B8E23",      # 橄榄绿
    "实验设计超边": "#9ACD32",          # 黄绿色
    "路演叙事超边": "#2E8B57",          # 海绿色
    "评分证据覆盖超边": "#3CB371",      # 中海绿色
    "财务健康超边": "#228B22",         # 森林绿
    "供应链依赖超边": "#32CD32",       # 亮绿色
    "客户服务超边": "#00FA9A",         # 春季绿
    "支付转化超边": "#90EE90",          # 浅绿色
    "落地验证超边": "#00FF7F"          # 春季绿2
}


def _configure_chinese_font() -> None:
    if plt is None or font_manager is None:
        return
    candidates = [
        "Microsoft YaHei",
        "SimHei",
        "Noto Sans CJK SC",
        "Source Han Sans SC",
        "PingFang SC",
        "WenQuanYi Zen Hei",
        "Arial Unicode MS"
    ]
    names = {font.name for font in font_manager.fontManager.ttflist}
    font_name = next((item for item in candidates if item in names), "")

    if not font_name:
        custom_font_path = os.getenv("MATPLOTLIB_FONT_PATH", "").strip()
        if custom_font_path and os.path.exists(custom_font_path):
            font_manager.fontManager.addfont(custom_font_path)
            font_name = font_manager.FontProperties(fname=custom_font_path).get_name()

    if font_name:
        current_fonts = plt.rcParams.get("font.sans-serif", [])
        plt.rcParams["font.sans-serif"] = [font_name] + [item for item in current_fonts if item != font_name]
    plt.rcParams["axes.unicode_minus"] = False


_configure_chinese_font()


def _create_smooth_contour(points_list, buffer_factor=1.3):
    """创建平滑的轮廓包裹节点，使用柔和的曲线"""
    if not points_list or len(points_list) < 3:
        return None
    
    try:
        # 计算中心点
        center_x = sum(p[0] for p in points_list) / len(points_list)
        center_y = sum(p[1] for p in points_list) / len(points_list)
        
        # 将点按角度排序
        angles = [(np.arctan2(p[1] - center_y, p[0] - center_x), p) for p in points_list]
        angles.sort(key=lambda x: x[0])
        sorted_points = [p for _, p in angles]
        
        # 扩大轮廓以包裹节点
        expanded_points = []
        for x, y in sorted_points:
            dx = x - center_x
            dy = y - center_y
            expanded_points.append((center_x + dx * buffer_factor, center_y + dy * buffer_factor))
        
        # 创建平滑贝塞尔曲线路径
        path_data = []
        n_points = len(expanded_points)
        
        # 移动到第一个点
        path_data.append((Path.MOVETO, expanded_points[0]))
        
        # 使用三次贝塞尔曲线连接各点以获得更平滑的曲线
        for i in range(n_points):
            p0 = expanded_points[i]
            p1 = expanded_points[(i + 1) % n_points]
            
            # 使用控制点创建平滑曲线
            ctrl_x = (p0[0] + p1[0]) / 2
            ctrl_y = (p0[1] + p1[1]) / 2
            
            # 添加二次贝塞尔曲线到中点
            path_data.append((Path.CURVE3, ctrl_x, ctrl_y))
            path_data.append((Path.CURVE3, p1[0], p1[1]))
        
        return Path([p[1:] for p in path_data])
    except Exception:
        return None


def _create_blob_path(points_list, padding=0.75):
    """Create a soft blob-like closed path that wraps a set of points.

    This is closer to the example images than an ellipse: it expands points
    around the centroid and connects them with quadratic Bézier segments to
    form a rounded, organic enclosure.
    """
    if not points_list:
        return None

    try:
        xs = [p[0] for p in points_list]
        ys = [p[1] for p in points_list]
        cx = sum(xs) / len(xs)
        cy = sum(ys) / len(ys)

        # Sort by polar angle around centroid.
        pts = sorted(points_list, key=lambda p: np.arctan2(p[1] - cy, p[0] - cx))

        # Expand slightly outward so the enclosure clearly surrounds nodes.
        expanded = []
        for x, y in pts:
            dx, dy = x - cx, y - cy
            dist = max((dx * dx + dy * dy) ** 0.5, 1e-6)
            scale = 1.0 + padding
            # Add extra outward margin based on point spread.
            expanded.append((cx + dx * scale, cy + dy * scale))

        # Build a rounded, organic path using control points between midpoints.
        verts = [expanded[0]]
        codes = [Path.MOVETO]
        n = len(expanded)
        for i in range(n):
            p0 = expanded[i]
            p1 = expanded[(i + 1) % n]
            mid = ((p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0)
            verts.extend([mid, p1])
            codes.extend([Path.CURVE3, Path.CURVE3])
        verts.append(expanded[0])
        codes.append(Path.CLOSEPOLY)

        return Path(verts, codes)
    except Exception:
        return None


def _create_ellipse_enclosing_points(points_list, padding=0.8):
    """创建一个椭圆来包围一组点"""
    if not points_list:
        return None
    
    try:
        # 计算边界框
        xs = [p[0] for p in points_list]
        ys = [p[1] for p in points_list]
        
        x_min, x_max = min(xs), max(xs)
        y_min, y_max = min(ys), max(ys)
        
        # 计算中心和尺寸
        center_x = (x_min + x_max) / 2
        center_y = (y_min + y_max) / 2
        width = (x_max - x_min) * (1 + padding)
        height = (y_max - y_min) * (1 + padding)
        
        # 确保最小尺寸
        width = max(width, 1.0)
        height = max(height, 1.0)
        
        return center_x, center_y, width / 2, height / 2
    except Exception:
        return None

def _circle_points(count: int, radius: float, center_x: float, center_y: float):
    import math
    points = []
    if count <= 0:
        return points
    for idx in range(count):
        angle = (2 * math.pi * idx) / max(1, count)
        points.append((center_x + radius * math.cos(angle), center_y + radius * math.sin(angle)))
    return points


def render_hypergraph_png(
    project_id: str,
    text: str,
    issues: List[Dict[str, Any]],
    target_path: str = ""
) -> Dict[str, Any]:
    if plt is None:
        return {"success": False, "msg": "matplotlib未安装", "image_path": ""}
    _configure_chinese_font()

    hyper_builder = EntrepreneurHyperGraph()
    graph_payload = hyper_builder.build_and_validate(text)
    edge_map = graph_payload["edge_map"]
    nodes = graph_payload["nodes"]

    abnormal_nodes: Set[str] = set()
    abnormal_rule_map: Dict[str, Set[str]] = {}
    for issue in issues:
        info = issue.get("hypergraph_info", {})
        for node_name in info.get("related_nodes", []):
            abnormal_nodes.add(node_name)
            abnormal_rule_map.setdefault(node_name, set()).add(issue.get("rule_id", ""))

    fig, ax = plt.subplots(figsize=(13, 9))
    centers = {
        "商业模式闭环超边": (-3.3, 1.8),
        "假设-验证闭环超边": (0.0, -1.9),
        "项目落地闭环超边": (3.4, 1.7),
    }

    # hand-tuned layouts to better emulate the sample image:
    # each hyperedge is a cluster, nodes are placed in a compact local area,
    # while shared nodes stay consistent across hyperedges.
    edge_layouts = {
        "商业模式闭环超边": {
            "客户细分": (-4.7, 2.6),
            "价值主张": (-3.9, 3.1),
            "渠道": (-2.8, 2.7),
            "收入": (-2.5, 1.6),
            "成本": (-3.8, 1.1),
            "关键资源": (-4.8, 1.7),
        },
        "假设-验证闭环超边": {
            "核心假设": (0.0, -0.8),
            "验证方法": (-0.9, -2.0),
            "数据指标": (0.9, -2.1),
            "调研数据": (-0.6, -3.0),
            "结论": (0.9, -3.0),
        },
        "项目落地闭环超边": {
            "市场规模": (2.7, 2.8),
            "盈利模型": (4.0, 2.9),
            "增长路径": (5.0, 2.0),
            "里程碑": (4.1, 1.0),
            "合规伦理": (2.8, 1.1),
            "竞品对比": (1.9, 2.0),
        },
    }

    # shared nodes that appear in multiple hyperedges should keep a single position
    shared_positions: Dict[str, tuple] = {}
    for edge_type, node_set in edge_map.items():
        layout = edge_layouts.get(edge_type, {})
        for node_label in node_set:
            node_name = node_label.split(":", 1)[0]
            if node_name in layout and node_name not in shared_positions:
                shared_positions[node_name] = layout[node_name]

    # fallback layout for any node not explicitly placed
    all_nodes = sorted(nodes.keys())
    fallback_radius = 5.6
    for idx, node_name in enumerate(all_nodes):
        if node_name not in shared_positions:
            angle = 2 * np.pi * idx / max(1, len(all_nodes))
            shared_positions[node_name] = (0.2 + fallback_radius * np.cos(angle), 0.0 + fallback_radius * np.sin(angle))

    node_positions: Dict[str, Any] = {}
    edge_points_map: Dict[str, List[tuple]] = {}
    for edge_type, node_set in edge_map.items():
        layout = edge_layouts.get(edge_type, {})
        points: List[tuple] = []
        for node_label in sorted(node_set):
            node_name, _value = node_label.split(":", 1)
            pos = layout.get(node_name) or shared_positions.get(node_name)
            if pos is None:
                continue
            points.append(pos)
            node_positions[node_label] = (pos[0], pos[1], edge_type)
        edge_points_map[edge_type] = points

    # draw background soft field to mimic the example's light board
    ax.set_facecolor("#fbfbf7")

    # Draw hyperedge blobs first.
    for edge_type, points in edge_points_map.items():
        if not points:
            continue
        color = EDGE_COLOR.get(edge_type, "#6aaf6a")
        blob_path = _create_blob_path(points, padding=0.28)
        if blob_path is not None:
            # soft shadow/backing layer
            ax.add_patch(
                patches.PathPatch(
                    blob_path,
                    facecolor="#000000",
                    edgecolor="#000000",
                    alpha=0.08,
                    linewidth=6.0,
                    zorder=0,
                )
            )
            # main blob with clearer green outline
            ax.add_patch(
                patches.PathPatch(
                    blob_path,
                    facecolor=color,
                    edgecolor="#1b5e20",
                    alpha=0.16,
                    linewidth=2.8,
                    zorder=1,
                )
            )
            # inner glow to make the shape visible like the sample image
            ax.add_patch(
                patches.PathPatch(
                    blob_path,
                    facecolor=color,
                    edgecolor="none",
                    alpha=0.08,
                    zorder=1,
                )
            )

    # connection lines inside each hyperedge cluster
    for edge_type, points in edge_points_map.items():
        color = EDGE_COLOR.get(edge_type, "#6aaf6a")
        center = centers.get(edge_type, (0.0, 0.0))
        for x, y in points:
            ax.plot([center[0], x], [center[1], y], color=color, linewidth=1.3, alpha=0.45, zorder=2)

    # draw nodes on top with colored borders
    for node_label, (x, y, edge_type) in node_positions.items():
        node_type = node_label.split(":", 1)[0]
        is_abnormal = node_type in abnormal_nodes
        node_fill = "#f6b6c3" if is_abnormal else "#74c69d"
        node_edge = "#c62828" if is_abnormal else "#256d5a"
        outer_size = 360 if is_abnormal else 300
        inner_size = 220 if is_abnormal else 180

        # outer ring for emphasis
        ax.scatter(x, y, s=outer_size, c=node_fill, alpha=0.28, edgecolors=node_edge, linewidths=2.5, zorder=4)
        # main node
        ax.scatter(x, y, s=inner_size, c=node_fill, alpha=0.96, edgecolors="white", linewidths=1.8, zorder=5)
        # small highlight to mimic hand-drawn look
        ax.scatter(x - 0.08, y + 0.08, s=max(28, inner_size * 0.08), c="white", alpha=0.7, edgecolors="none", zorder=6)

        label = node_label if len(node_label) < 28 else node_label[:28] + "..."
        ax.text(x, y + 0.18, label, ha="center", fontsize=8.5, fontweight="bold", color="#25433a", zorder=7)
        if is_abnormal:
            rule_ids = ",".join(sorted(abnormal_rule_map.get(node_type, [])))
            ax.text(x, y - 0.25, f"异常:{rule_ids}", ha="center", fontsize=7, color="#b71c1c", fontweight="bold", zorder=7)

    # label each hyperedge near its blob
    for edge_type, points in edge_points_map.items():
        if not points:
            continue
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        color = EDGE_COLOR.get(edge_type, "#6aaf6a")
        ax.text(
            float(sum(xs) / len(xs)),
            max(ys) + 0.45,
            edge_type,
            ha="center",
            va="bottom",
            fontsize=10,
            color=color,
            fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.25", facecolor="#ffffff", edgecolor=color, alpha=0.95, linewidth=1.2),
            zorder=10,
        )

    # decorate center anchors lightly
    for edge_type, center in centers.items():
        if edge_type in edge_map and len(edge_map[edge_type]) > 0:
            color = EDGE_COLOR.get(edge_type, "#7f7f7f")
            ax.scatter(center[0], center[1], s=60, c=color, alpha=0.45, edgecolors="white", linewidths=1.5, zorder=3)

    ax.set_title(f"HyperGraph Logic View - {project_id}")
    ax.set_axis_off()
    ax.set_xlim(-6.5, 6.8)
    ax.set_ylim(-4.2, 4.2)
    fig.tight_layout()

    image_path = target_path or os.path.join(REPORT_DIR, f"hypergraph_{project_id}.png")
    fig.savefig(image_path, dpi=160)
    plt.close(fig)
    return {
        "success": True,
        "msg": "ok",
        "image_path": image_path,
        "nodes": nodes
    }
