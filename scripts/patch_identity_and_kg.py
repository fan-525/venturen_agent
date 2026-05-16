from pathlib import Path


def replace_exact(content: str, old: str, new: str, label: str) -> str:
    if old not in content:
        raise RuntimeError(f"Missing block for {label}")
    return content.replace(old, new)


def read_normalized(path: Path) -> tuple[str, str]:
    raw = path.read_bytes().decode("utf-8")
    newline = "\r\n" if "\r\n" in raw else "\n"
    return raw.replace("\r\n", "\n"), newline


def write_with_newline(path: Path, content: str, newline: str) -> None:
    path.write_bytes(content.replace("\n", newline).encode("utf-8"))


def patch_student(root: Path) -> None:
    source_path = root / "app" / "web" / "student_workbench.html"
    output_path = root / "patched_web" / "student_workbench.html"
    content, newline = read_normalized(source_path)

    content = replace_exact(
        content,
        """    .reasoning-kg-stage {
      border: 1px solid #eef3f8;
      border-radius: 12px;
      background:
        radial-gradient(circle at top left, rgba(191, 219, 254, 0.26), transparent 28%),
        linear-gradient(180deg, #ffffff 0%, #f9fbff 100%);
      overflow: auto hidden;
    }
    .reasoning-kg-stage svg {
      display: block;
      width: 100%;
      min-width: 980px;
      height: auto;
    }
    .reasoning-kg-edge {
      fill: none;
      stroke: #d3deea;
      stroke-width: 2;
    }
    .reasoning-kg-edge-label {
      font-size: 11px;
      fill: #64748b;
    }
    .reasoning-kg-node rect {
      stroke-width: 1.4;
    }
    .reasoning-kg-node-title {
      font-size: 13px;
      font-weight: 700;
      fill: #10233b;
    }
    .reasoning-kg-node-sub {
      font-size: 11px;
      fill: #5f7288;
    }
""",
        """    .reasoning-kg-stage {
      border: 1px solid #eef3f8;
      border-radius: 12px;
      background:
        radial-gradient(circle at top left, rgba(191, 219, 254, 0.26), transparent 28%),
        linear-gradient(180deg, #ffffff 0%, #f9fbff 100%);
      overflow: auto;
    }
    .reasoning-kg-stage svg {
      display: block;
      width: 100%;
      min-width: 1240px;
      height: auto;
      text-rendering: geometricPrecision;
    }
    .reasoning-kg-edge {
      fill: none;
      stroke: #d3deea;
      stroke-width: 2;
    }
    .reasoning-kg-edge-label {
      font-size: 11px;
      fill: #64748b;
      paint-order: stroke;
      stroke: rgba(255, 255, 255, 0.92);
      stroke-width: 4px;
      stroke-linejoin: round;
    }
    .reasoning-kg-node rect {
      stroke-width: 1.4;
    }
    .reasoning-kg-node-title {
      font-size: 12px;
      font-weight: 700;
      fill: #10233b;
    }
    .reasoning-kg-node-sub {
      font-size: 10.5px;
      fill: #5f7288;
    }
""",
        "student kg css",
    )

    content = replace_exact(
        content,
        """  <div class="identity-dock hidden" id="identityDock">
    <div class="identity-name" id="identityPrimary">未进入平台</div>
    <div class="identity-pills">
      <span class="identity-pill" id="identityRoleChip">身份：学生</span>
      <span class="identity-pill" id="identityModeChip">模式：待选择</span>
      <span class="identity-pill" id="identityStateChip">状态：待确认</span>
      <span class="identity-pill" id="identityContextChip">范围：仅本人工作台</span>
    </div>
  </div>
""",
        "",
        "student identity markup",
    )

    content = replace_exact(
        content,
        """    function renderIdentityDock() {
      const identity = getStudentIdentitySnapshot();
      const hasIdentity = identity.hasIdentity;
      const projectName = activeProjectName();
      const scopeText = state.activeProjectId && state.activeVersion
        ? `${projectName || state.activeProjectId} / V${state.activeVersion}`
        : "仅本人工作台";
      const modeText = state.workspaceMode === "submit"
        ? "提交项目"
        : state.workspaceMode === "browse"
          ? "查看现有项目"
          : "待选择";
      const stateText = !hasIdentity
        ? "未进入平台"
        : (state.userReady ? "已进入平台" : "身份校验中");
      $("identityPrimary").textContent = formatStudentIdentityLabel(identity);
      $("identityRoleChip").textContent = "身份：学生";
      $("identityModeChip").textContent = `模式：${modeText}`;
      $("identityStateChip").textContent = `状态：${stateText}`;
      $("identityContextChip").textContent = `范围：${scopeText}`;
      $("identityDock").classList.toggle("hidden", !hasIdentity);
      document.body.classList.toggle("has-identity", hasIdentity);
    }
""",
        """    function renderIdentityDock() {
      document.body.classList.remove("has-identity");
    }
""",
        "student identity function",
    )

    content = replace_exact(
        content,
        """    function renderReasoningKgGraph(containerId, record) {
      const host = $(containerId);
      if (!host) return;
      const graph = buildReasoningKgView(record);
      const nodes = Array.isArray(graph.nodes) ? graph.nodes : [];
      const edges = Array.isArray(graph.edges) ? graph.edges : [];
      if (!nodes.length) {
        host.innerHTML = `<div class="file-empty">当前版本还没有可展示的知识图谱调用结果</div>`;
        return;
      }

      const palette = {
        project: { fill: "#dbeafe", stroke: "#93c5fd", accent: "#1d4ed8", label: "当前项目" },
        rule: { fill: "#fff1f2", stroke: "#fecdd3", accent: "#e11d48", label: "命中规则" },
        mistake: { fill: "#fff7ed", stroke: "#fed7aa", accent: "#ea580c", label: "典型误区" },
        strategy: { fill: "#ecfdf3", stroke: "#bbf7d0", accent: "#16a34a", label: "修正策略" },
        case: { fill: "#fffbeb", stroke: "#fde68a", accent: "#d97706", label: "案例节点" },
        knowledge: { fill: "#eff6ff", stroke: "#bfdbfe", accent: "#2563eb", label: "知识节点" },
      };
      const columns = [
        { kinds: ["project"], x: 126 },
        { kinds: ["rule"], x: 344 },
        { kinds: ["mistake"], x: 562 },
        { kinds: ["strategy"], x: 780 },
        { kinds: ["case", "knowledge"], x: 998 },
      ];
      const heightByColumn = columns.map(col => nodes.filter(node => col.kinds.includes(node.kind)).length);
      const maxRows = Math.max(1, ...heightByColumn);
      const width = 1120;
      const height = Math.max(360, maxRows * 104 + 110);
      const cardWidth = 164;
      const cardHeight = 60;
      const nodeMap = new Map();

      function columnRows(kinds) {
        return nodes.filter(node => kinds.includes(node.kind));
      }

      columns.forEach(col => {
        const rows = columnRows(col.kinds);
        const total = rows.length;
        rows.forEach((node, index) => {
          const y = total <= 1
            ? height / 2
            : 88 + ((height - 176) / Math.max(1, total - 1)) * index;
          nodeMap.set(node.id, { ...node, x: col.x, y });
        });
      });

      const edgeSvg = edges.map(edge => {
        const src = nodeMap.get(text(edge.source || "").trim());
        const tgt = nodeMap.get(text(edge.target || "").trim());
        if (!src || !tgt) return "";
        const startX = src.x + cardWidth / 2 - 10;
        const startY = src.y;
        const endX = tgt.x - cardWidth / 2 + 10;
        const endY = tgt.y;
        const midX = (startX + endX) / 2;
        const path = `M ${startX.toFixed(2)} ${startY.toFixed(2)} C ${(midX - 24).toFixed(2)} ${startY.toFixed(2)}, ${(midX + 24).toFixed(2)} ${endY.toFixed(2)}, ${endX.toFixed(2)} ${endY.toFixed(2)}`;
        return `
          <g>
            <path class="reasoning-kg-edge" d="${path}"></path>
            ${text(edge.label || "").trim() ? `<text class="reasoning-kg-edge-label" x="${midX.toFixed(2)}" y="${((startY + endY) / 2 - 8).toFixed(2)}" text-anchor="middle">${escapeHtml(text(edge.label || ""))}</text>` : ""}
          </g>
        `;
      }).join("");

      const nodeSvg = Array.from(nodeMap.values()).map(node => {
        const style = palette[node.kind] || palette.knowledge;
        const x = node.x - cardWidth / 2;
        const y = node.y - cardHeight / 2;
        const title = quoteShort(node.label, 16);
        const sub = text(node.meta || "").trim() || style.label;
        return `
          <g class="reasoning-kg-node">
            <rect x="${x.toFixed(2)}" y="${y.toFixed(2)}" rx="18" ry="18" width="${cardWidth}" height="${cardHeight}" fill="${style.fill}" stroke="${style.stroke}"></rect>
            <rect x="${(x + 10).toFixed(2)}" y="${(y + 10).toFixed(2)}" rx="8" ry="8" width="8" height="${(cardHeight - 20).toFixed(2)}" fill="${style.accent}"></rect>
            <text class="reasoning-kg-node-title" x="${(x + 28).toFixed(2)}" y="${(y + 25).toFixed(2)}">${escapeHtml(title)}</text>
            <text class="reasoning-kg-node-sub" x="${(x + 28).toFixed(2)}" y="${(y + 44).toFixed(2)}">${escapeHtml(quoteShort(sub, 24))}</text>
            <title>${escapeHtml(`${node.label}${sub ? ` | ${sub}` : ""}`)}</title>
          </g>
        `;
      }).join("");

      const legend = ["project", "rule", "mistake", "strategy", "case", "knowledge"].map(kind => {
        const style = palette[kind];
        return `<span class="reasoning-kg-legend-item"><span class="reasoning-kg-legend-dot" style="background:${style.accent};"></span>${style.label}</span>`;
      }).join("");
      const stats = (graph.stats && typeof graph.stats === "object") ? graph.stats : {};

      host.innerHTML = `
        <div class="reasoning-kg-shell">
          <div class="reasoning-kg-toolbar">
            <div class="reasoning-kg-title">KG 调用视图</div>
            <div class="reasoning-kg-meta">
              <span class="reasoning-kg-chip">规则 ${escapeHtml(String(Number(stats.issueCount || 0)))}</span>
              <span class="reasoning-kg-chip">策略 ${escapeHtml(String(Number(stats.strategyCount || 0)))}</span>
              <span class="reasoning-kg-chip">节点 ${escapeHtml(String(Number(stats.referenceCount || 0)))}</span>
            </div>
          </div>
          <div class="reasoning-kg-legend">${legend}</div>
          <div class="reasoning-kg-stage">
            <svg viewBox="0 0 ${width} ${height}" role="img" aria-label="知识图谱调用视图">
              ${edgeSvg}
              ${nodeSvg}
            </svg>
          </div>
        </div>
      `;
      const relationInfo = (record && typeof record.kg_relation_info === "object") ? record.kg_relation_info : {};
      if (!Array.isArray(relationInfo.related_cases) || !relationInfo.related_cases.length) {
        hydrateReasoningKgRelations(record).then((rows) => {
          if (!rows.length) return;
          if (state.activeRecord !== record) return;
          renderReasoningKgGraph(containerId, record);
        }).catch(() => {});
      }
    }
""",
        """    function renderReasoningKgGraph(containerId, record) {
      const host = $(containerId);
      if (!host) return;
      const graph = buildReasoningKgView(record);
      const nodes = Array.isArray(graph.nodes) ? graph.nodes : [];
      const edges = Array.isArray(graph.edges) ? graph.edges : [];
      if (!nodes.length) {
        host.innerHTML = `<div class="file-empty">当前版本还没有可展示的知识图谱调用结果</div>`;
        return;
      }

      const palette = {
        project: { fill: "#dbeafe", stroke: "#93c5fd", accent: "#1d4ed8", label: "当前项目" },
        rule: { fill: "#fff1f2", stroke: "#fecdd3", accent: "#e11d48", label: "命中规则" },
        mistake: { fill: "#fff7ed", stroke: "#fed7aa", accent: "#ea580c", label: "典型误区" },
        strategy: { fill: "#ecfdf3", stroke: "#bbf7d0", accent: "#16a34a", label: "修正策略" },
        case: { fill: "#fffbeb", stroke: "#fde68a", accent: "#d97706", label: "案例节点" },
        knowledge: { fill: "#eff6ff", stroke: "#bfdbfe", accent: "#2563eb", label: "知识节点" },
      };
      const cardWidth = 188;
      const cardHeight = 98;
      const columnGap = 60;
      const columnLeft = 52;
      const rowGap = 24;
      const stagePaddingY = 48;
      const columns = [
        { kinds: ["project"], x: columnLeft + cardWidth / 2 },
        { kinds: ["rule"], x: columnLeft + cardWidth / 2 + (cardWidth + columnGap) },
        { kinds: ["mistake"], x: columnLeft + cardWidth / 2 + (cardWidth + columnGap) * 2 },
        { kinds: ["strategy"], x: columnLeft + cardWidth / 2 + (cardWidth + columnGap) * 3 },
        { kinds: ["case", "knowledge"], x: columnLeft + cardWidth / 2 + (cardWidth + columnGap) * 4 },
      ];
      const heightByColumn = columns.map(col => nodes.filter(node => col.kinds.includes(node.kind)).length);
      const maxRows = Math.max(1, ...heightByColumn);
      const width = columnLeft * 2 + columns.length * cardWidth + (columns.length - 1) * columnGap;
      const height = Math.max(380, maxRows * (cardHeight + rowGap) + stagePaddingY * 2);
      const nodeMap = new Map();

      function svgTextUnitWidth(char) {
        if (!char) return 0;
        if (/\\s/.test(char)) return 0.35;
        if (/[A-Z]/.test(char)) return 0.72;
        if (/[a-z0-9]/.test(char)) return 0.6;
        if (/[\\u0000-\\u00ff]/.test(char)) return 0.68;
        return 1;
      }

      function measureSvgTextUnits(value) {
        return Array.from(text(value || "")).reduce((sum, char) => sum + svgTextUnitWidth(char), 0);
      }

      function trimSvgLineToFit(value, maxUnits) {
        const chars = Array.from(text(value || "").trimEnd());
        while (chars.length && measureSvgTextUnits(`${chars.join("")}...`) > maxUnits) {
          chars.pop();
        }
        return chars.join("");
      }

      function wrapSvgTextLines(value, maxUnits = 12, maxLines = 2) {
        const normalized = text(value || "").replace(/\\s+/g, " ").trim();
        if (!normalized) return [];
        const chars = Array.from(normalized);
        const lines = [];
        let current = "";
        let units = 0;
        let index = 0;
        let truncated = false;
        while (index < chars.length) {
          const char = chars[index];
          const nextUnits = units + svgTextUnitWidth(char);
          if (current && nextUnits > maxUnits) {
            lines.push(current.trimEnd());
            current = /\\s/.test(char) ? "" : char;
            units = /\\s/.test(char) ? 0 : svgTextUnitWidth(char);
            index += 1;
            if (lines.length === maxLines) {
              truncated = true;
              break;
            }
            continue;
          }
          current += char;
          units = nextUnits;
          index += 1;
        }
        if (!truncated && current.trim()) {
          lines.push(current.trimEnd());
        }
        if (index < chars.length) {
          truncated = true;
        }
        if (truncated && lines.length) {
          const lastIndex = Math.min(lines.length, maxLines) - 1;
          const trimmed = trimSvgLineToFit(lines[lastIndex], maxUnits);
          lines[lastIndex] = `${trimmed || lines[lastIndex].slice(0, 1)}...`;
        }
        return lines.slice(0, maxLines);
      }

      function renderSvgMultilineText(className, x, y, lines, lineHeight) {
        if (!Array.isArray(lines) || !lines.length) return "";
        const xText = x.toFixed(2);
        const yText = y.toFixed(2);
        return `
          <text class="${className}" x="${xText}" y="${yText}">
            ${lines.map((line, idx) => `<tspan x="${xText}"${idx ? ` dy="${lineHeight}"` : ""}>${escapeHtml(line)}</tspan>`).join("")}
          </text>
        `;
      }

      function columnRows(kinds) {
        return nodes.filter(node => kinds.includes(node.kind));
      }

      columns.forEach(col => {
        const rows = columnRows(col.kinds);
        const total = rows.length;
        rows.forEach((node, index) => {
          const minY = stagePaddingY + cardHeight / 2;
          const maxY = height - stagePaddingY - cardHeight / 2;
          const y = total <= 1
            ? height / 2
            : minY + ((maxY - minY) / Math.max(1, total - 1)) * index;
          nodeMap.set(node.id, { ...node, x: col.x, y });
        });
      });

      const edgeSvg = edges.map(edge => {
        const src = nodeMap.get(text(edge.source || "").trim());
        const tgt = nodeMap.get(text(edge.target || "").trim());
        if (!src || !tgt) return "";
        const startX = src.x + cardWidth / 2 - 10;
        const startY = src.y;
        const endX = tgt.x - cardWidth / 2 + 10;
        const endY = tgt.y;
        const midX = (startX + endX) / 2;
        const path = `M ${startX.toFixed(2)} ${startY.toFixed(2)} C ${(midX - 24).toFixed(2)} ${startY.toFixed(2)}, ${(midX + 24).toFixed(2)} ${endY.toFixed(2)}, ${endX.toFixed(2)} ${endY.toFixed(2)}`;
        return `
          <g>
            <path class="reasoning-kg-edge" d="${path}"></path>
            ${text(edge.label || "").trim() ? `<text class="reasoning-kg-edge-label" x="${midX.toFixed(2)}" y="${((startY + endY) / 2 - 8).toFixed(2)}" text-anchor="middle">${escapeHtml(text(edge.label || ""))}</text>` : ""}
          </g>
        `;
      }).join("");

      const nodeSvg = Array.from(nodeMap.values()).map(node => {
        const style = palette[node.kind] || palette.knowledge;
        const x = node.x - cardWidth / 2;
        const y = node.y - cardHeight / 2;
        const titleText = text(node.label || "").trim() || style.label;
        const titleLines = wrapSvgTextLines(titleText, 11.2, 2);
        const sub = text(node.meta || "").trim() || style.label;
        const subLines = wrapSvgTextLines(sub, 14.6, 2);
        const titleX = x + 28;
        const titleY = y + 29;
        const titleLineHeight = 16;
        const subY = titleY + (Math.max(titleLines.length, 1) - 1) * titleLineHeight + 18;
        return `
          <g class="reasoning-kg-node">
            <rect x="${x.toFixed(2)}" y="${y.toFixed(2)}" rx="18" ry="18" width="${cardWidth}" height="${cardHeight}" fill="${style.fill}" stroke="${style.stroke}"></rect>
            <rect x="${(x + 10).toFixed(2)}" y="${(y + 12).toFixed(2)}" rx="8" ry="8" width="8" height="${(cardHeight - 24).toFixed(2)}" fill="${style.accent}"></rect>
            ${renderSvgMultilineText("reasoning-kg-node-title", titleX, titleY, titleLines, titleLineHeight)}
            ${renderSvgMultilineText("reasoning-kg-node-sub", titleX, subY, subLines, 14)}
            <title>${escapeHtml(`${node.label}${sub ? ` | ${sub}` : ""}`)}</title>
          </g>
        `;
      }).join("");

      const legend = ["project", "rule", "mistake", "strategy", "case", "knowledge"].map(kind => {
        const style = palette[kind];
        return `<span class="reasoning-kg-legend-item"><span class="reasoning-kg-legend-dot" style="background:${style.accent};"></span>${style.label}</span>`;
      }).join("");
      const stats = (graph.stats && typeof graph.stats === "object") ? graph.stats : {};

      host.innerHTML = `
        <div class="reasoning-kg-shell">
          <div class="reasoning-kg-toolbar">
            <div class="reasoning-kg-title">KG 调用视图</div>
            <div class="reasoning-kg-meta">
              <span class="reasoning-kg-chip">规则 ${escapeHtml(String(Number(stats.issueCount || 0)))}</span>
              <span class="reasoning-kg-chip">策略 ${escapeHtml(String(Number(stats.strategyCount || 0)))}</span>
              <span class="reasoning-kg-chip">节点 ${escapeHtml(String(Number(stats.referenceCount || 0)))}</span>
            </div>
          </div>
          <div class="reasoning-kg-legend">${legend}</div>
          <div class="reasoning-kg-stage">
            <svg viewBox="0 0 ${width} ${height}" role="img" aria-label="知识图谱调用视图">
              ${edgeSvg}
              ${nodeSvg}
            </svg>
          </div>
        </div>
      `;
      const relationInfo = (record && typeof record.kg_relation_info === "object") ? record.kg_relation_info : {};
      if (!Array.isArray(relationInfo.related_cases) || !relationInfo.related_cases.length) {
        hydrateReasoningKgRelations(record).then((rows) => {
          if (!rows.length) return;
          if (state.activeRecord !== record) return;
          renderReasoningKgGraph(containerId, record);
        }).catch(() => {});
      }
    }
""",
        "student kg render function",
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    write_with_newline(output_path, content, newline)


def patch_teacher(root: Path) -> None:
    source_path = root / "app" / "web" / "teacher_workbench.html"
    output_path = root / "patched_web" / "teacher_workbench.html"
    content, newline = read_normalized(source_path)

    content = replace_exact(
        content,
        """  <div class="identity-dock hidden" id="identityDock">
    <div class="identity-name" id="identityPrimary">教师身份识别中</div>
    <div class="identity-pills">
      <span class="identity-pill" id="identityRoleChip">身份：教师</span>
      <span class="identity-pill" id="identityIdChip">工号：未识别</span>
      <span class="identity-pill" id="identityScopeChip">班级范围：未配置</span>
      <span class="identity-pill" id="identityViewChip">当前视图：班级总览</span>
    </div>
  </div>
""",
        "",
        "teacher identity markup",
    )

    content = replace_exact(
        content,
        """    function renderTeacherIdentityDock() {
      const teacherId = currentTeacherUserId();
      const teacherName = text(state.teacherUserName || ((state.sessionUser || {}).userName) || teacherId).trim();
      const managedClasses = Array.isArray(state.teacherManagedClasses) ? state.teacherManagedClasses : [];
      const hasIdentity = Boolean(teacherId);
      $("identityPrimary").textContent = hasIdentity ? `${teacherName} / ${teacherId}` : "教师身份识别中";
      $("identityIdChip").textContent = `工号：${teacherId || "未识别"}`;
      $("identityScopeChip").textContent = `班级范围：${managedClasses.length ? managedClasses.join("、") : "未配置"}`;
      $("identityViewChip").textContent = `当前视图：${state.activeProjectId ? "项目诊断" : "班级总览"}`;
      $("identityDock").classList.toggle("hidden", !hasIdentity);
      document.body.classList.toggle("has-identity", hasIdentity);
    }
""",
        """    function renderTeacherIdentityDock() {
      document.body.classList.remove("has-identity");
    }
""",
        "teacher identity function",
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    write_with_newline(output_path, content, newline)


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    patch_student(root)
    patch_teacher(root)


if __name__ == "__main__":
    main()
