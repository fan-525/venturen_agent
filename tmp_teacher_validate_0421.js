
    const DEFAULT_DIMENSIONS = ["痛点发现", "用户画像", "市场规模", "竞争与替代", "价值主张", "商业模式", "单位经济", "证据强度", "团队与执行", "合规与风险"];
    const ABILITY_DIMENSIONS = ["问题洞察力", "证据论证力", "商业推演力", "执行迭代力", "答辩表达力"];
    const DESIGN_WEIGHT_FIXED = 0.08;
    const state = {
      agent: "evaluator",
      sessions: { teacher_helper: "", evaluator: "" },
      histories: { teacher_helper: [], evaluator: [] },
      activeConversationIds: { teacher_helper: "", evaluator: "" },
      conversationRecords: { teacher_helper: [], evaluator: [] },
      conversationAutoRestore: { teacher_helper: false, evaluator: false },
      conversationArchiveOwnerKey: "",
      conversationVisitOwnerKey: "",
      conversationVisitId: "",
      conversationVisitStartedAt: 0,
      conversationDrawerOpen: false,
      conversationDrawerLoading: false,
      conversationDrawerView: "projects",
      conversationDrawerProjectKey: "",
      conversationDrawerVisitKey: "",
      conversationDrawerFilter: "all",
      layoutMode: "split",
      splitRatio: 0.46,
      rubricDimensions: [],
      competitionTemplates: [],
      projects: [],
      activeProjectId: "",
      versions: [],
      activeVersion: 0,
      activeRecord: null,
      evidenceRows: [],
      submissionsRows: [],
      studentAbilityProfile: null,
      classInsights: null,
      interventionRules: [],
      editingInterventionRuleId: "",
      sessionUser: null,
      teacherUserId: "",
      teacherUserName: "",
      teacherManagedClasses: [],
      teacherScopeOverview: null,
      notificationModalOpen: false,
      notificationAck: null,
    };
    const WORKSPACE_LAYOUT_STORAGE_KEY = "venture_agent_teacher_layout_v1";
    const WORKSPACE_SPLIT_STORAGE_KEY = "venture_agent_teacher_split_v1";
    const CHAT_ARCHIVE_STORAGE_PREFIX = "venture_agent_teacher_chat_archive_v1";
    const CHAT_VISIT_STORAGE_PREFIX = "venture_agent_teacher_chat_visit_v1";
    const MAX_CHAT_SESSIONS_PER_AGENT = 24;
    const MAX_CHAT_SESSION_ROWS = 40;
    const CONVERSATION_VISIT_CLUSTER_MS = 3 * 60 * 60 * 1000;
    const DEFAULT_WORKSPACE_SPLIT_RATIO = 0.46;
    const WORKSPACE_DIVIDER_WIDTH = 14;
    const WORKSPACE_SPLIT_MIN_LEFT = 340;
    const WORKSPACE_SPLIT_MIN_RIGHT = 420;
    let conversationMessageSeq = 0;

    function getDimensionNames(record = null) {
      const score = (((record || {}).system_output || {}).initial_score) || {};
      const details = Array.isArray(score.dimension_details) ? score.dimension_details : [];
      const fromScore = details.map(item => text((item || {}).name || "").trim()).filter(Boolean);
      if (fromScore.length) return fromScore;
      if (Array.isArray(state.rubricDimensions) && state.rubricDimensions.length) return state.rubricDimensions.slice();
      return DEFAULT_DIMENSIONS.slice();
    }
    const AGENT_INTROS = {
      teacher_helper: {
        title: "教师助手",
        desc: "聚焦学情诊断与教学安排，把项目问题直接翻译成可执行的课堂动作。",
        examples: [
          "请结合当前项目的评分短板、规则命中和学生画像，给我本周的分层教学安排。",
          "请解释当前学生的能力五维，并指出本周最该优先补的两项能力。",
          "请结合当前项目和学生画像，判断这名学生更适合先补能力短板还是先修项目版本。",
        ],
      },
      evaluator: {
        title: "评价专员",
        desc: "聚焦评分解释与补证建议，便于快速完成给分、追问和复核判断。",
        examples: [
          "请基于当前项目的维度分数、规则命中和原文锚点，给出建议分数区间，并说明最关键的两项扣分依据。",
          "如果想把当前项目从 82 分提升到 88 分，请按维度告诉我先补哪三份证据。",
          "请按当前赛事评分维度展开，告诉我哪些分可以给，哪些分现在不能给。",
        ],
      },
    };
    const DEMO_MESSAGES = {
      teacher_helper: [
        { role: "user", content: "我下一步分教学计划是什么？" },
        { role: "assistant", content: "### 教学结论\n当前最该做的是按风险等级分层推进，而不是给全班同一套任务。\n\n### 依据\n- 高风险项目需要先补证据闭环，否则继续改稿收益很低。\n- 中风险项目已经有基本结构，更适合集中补 1 个核心弱项。\n- 低风险项目应转入答辩演练和证据页码整理。\n\n### 分层教学动作\n1. 高风险项目：当天补齐原始证据和口径说明。\n2. 中风险项目：72 小时内修复 1 个最低分维度。\n3. 低风险项目：准备评委追问与参考作答。" },
      ],
      evaluator: [
        { role: "user", content: "你觉得我应该给这个项目打多少分合适？有什么依据？" },
        { role: "assistant", content: "### 建议分数\n建议区间：82-88 分。\n\n### 给分依据\n- 问题识别、价值主张和整体商业逻辑基本成立。\n- 当前短板主要在证据强度与团队贡献量化，不在总体结构。\n- 如果补齐样本口径、附件索引和里程碑结果，分数仍有上探空间。\n\n### 重点补证\n- 补原始调研记录与样本说明。\n- 补团队成员对应的任务结果和页码。\n- 补关键指标当前值、目标值和计算口径。" },
      ],
    };

    const $ = (id) => document.getElementById(id);
    const text = (v) => (v === null || v === undefined ? "" : String(v));
    const escapeHtml = (raw) => text(raw)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/\"/g, "&quot;")
      .replace(/'/g, "&#39;");
    function nextMessageId() {
      conversationMessageSeq += 1;
      return `msg_${Date.now()}_${conversationMessageSeq}`;
    }
    function nextConversationId() {
      return `conv_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
    }
    function nextConversationVisitId() {
      return `visit_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
    }
    function normalizeWorkspaceLayoutMode(value) {
      const next = text(value || "").trim();
      return ["split", "left-focus", "right-focus"].includes(next) ? next : "split";
    }
    function normalizeWorkspaceSplitRatio(raw) {
      const num = Number(raw);
      if (!Number.isFinite(num)) return DEFAULT_WORKSPACE_SPLIT_RATIO;
      return Math.min(0.72, Math.max(0.28, num));
    }
    function loadWorkspaceLayoutMode() {
      try {
        return normalizeWorkspaceLayoutMode(window.localStorage.getItem(WORKSPACE_LAYOUT_STORAGE_KEY) || "");
      } catch (_error) {
        return "split";
      }
    }
    function loadWorkspaceSplitRatio() {
      try {
        return normalizeWorkspaceSplitRatio(window.localStorage.getItem(WORKSPACE_SPLIT_STORAGE_KEY) || "");
      } catch (_error) {
        return DEFAULT_WORKSPACE_SPLIT_RATIO;
      }
    }
    function persistWorkspaceLayoutMode(mode) {
      const nextMode = normalizeWorkspaceLayoutMode(mode);
      try {
        window.localStorage.setItem(WORKSPACE_LAYOUT_STORAGE_KEY, nextMode);
      } catch (_error) {}
      return nextMode;
    }
    function persistWorkspaceSplitRatio(value) {
      const nextRatio = normalizeWorkspaceSplitRatio(value);
      try {
        window.localStorage.setItem(WORKSPACE_SPLIT_STORAGE_KEY, String(nextRatio));
      } catch (_error) {}
      return nextRatio;
    }
    function setWorkspaceSplitRatio(value, options = {}) {
      const nextRatio = normalizeWorkspaceSplitRatio(value);
      state.splitRatio = nextRatio;
      if (options.persist !== false) {
        persistWorkspaceSplitRatio(nextRatio);
      }
      renderWorkspaceLayout();
      return nextRatio;
    }
    function getEffectiveWorkspaceLayoutMode() {
      if (window.matchMedia && window.matchMedia("(max-width: 1100px)").matches) {
        return "split";
      }
      return normalizeWorkspaceLayoutMode(state.layoutMode);
    }
    function getWorkspaceSplitMetrics() {
      const app = $("workspaceApp");
      if (!app) return null;
      const rect = app.getBoundingClientRect();
      const style = window.getComputedStyle(app);
      const paddingLeft = Number.parseFloat(style.paddingLeft || "0") || 0;
      const paddingRight = Number.parseFloat(style.paddingRight || "0") || 0;
      const columnGap = Number.parseFloat(style.columnGap || style.gap || "0") || 0;
      const innerWidth = Math.max(0, rect.width - paddingLeft - paddingRight);
      const availableWidth = Math.max(0, innerWidth - columnGap * 2 - WORKSPACE_DIVIDER_WIDTH);
      return { app, rect, paddingLeft, paddingRight, columnGap, availableWidth };
    }
    function getWorkspaceSplitGridTemplate() {
      const metrics = getWorkspaceSplitMetrics();
      if (!metrics || !metrics.availableWidth) {
        return `minmax(${WORKSPACE_SPLIT_MIN_LEFT}px, 46%) ${WORKSPACE_DIVIDER_WIDTH}px minmax(${WORKSPACE_SPLIT_MIN_RIGHT}px, 1fr)`;
      }
      const maxLeft = Math.max(WORKSPACE_SPLIT_MIN_LEFT, metrics.availableWidth - WORKSPACE_SPLIT_MIN_RIGHT);
      const leftWidth = Math.max(WORKSPACE_SPLIT_MIN_LEFT, Math.min(maxLeft, metrics.availableWidth * normalizeWorkspaceSplitRatio(state.splitRatio)));
      return `${leftWidth.toFixed(0)}px ${WORKSPACE_DIVIDER_WIDTH}px minmax(${WORKSPACE_SPLIT_MIN_RIGHT}px, 1fr)`;
    }
    function getWorkspaceSplitRatioFromClientX(clientX) {
      const metrics = getWorkspaceSplitMetrics();
      if (!metrics || !metrics.availableWidth) return normalizeWorkspaceSplitRatio(state.splitRatio);
      const rawLeftWidth = clientX - metrics.rect.left - metrics.paddingLeft - metrics.columnGap - (WORKSPACE_DIVIDER_WIDTH / 2);
      const maxLeft = Math.max(WORKSPACE_SPLIT_MIN_LEFT, metrics.availableWidth - WORKSPACE_SPLIT_MIN_RIGHT);
      const leftWidth = Math.max(WORKSPACE_SPLIT_MIN_LEFT, Math.min(maxLeft, rawLeftWidth));
      return normalizeWorkspaceSplitRatio(leftWidth / metrics.availableWidth);
    }
    function updateWorkspaceLayoutHint(mode) {
      const divider = $("workspaceDivider");
      let message = "拖动中间分隔线可调整宽度";
      if (mode === "left-focus") {
        message = "当前只显示 AI 对话";
      } else if (mode === "right-focus") {
        message = "当前只显示动态看板";
      }
      document.querySelectorAll("[data-layout-switch-wrap]").forEach((el) => {
        el.title = message;
      });
      if (divider && mode === "split") {
        divider.title = "拖动调整左右宽度，双击恢复默认比例";
      }
    }
    function renderWorkspaceLayout() {
      const app = $("workspaceApp");
      const leftPane = $("leftPane");
      const rightPane = $("rightPane");
      const divider = $("workspaceDivider");
      const leftLayoutSwitch = $("leftLayoutSwitch");
      const rightLayoutSwitch = $("rightLayoutSwitch");
      if (!app || !leftPane || !rightPane) return;
      const isCompactLayout = Boolean(window.matchMedia && window.matchMedia("(max-width: 1100px)").matches);
      const effectiveMode = getEffectiveWorkspaceLayoutMode();
      app.classList.toggle("layout-split", effectiveMode === "split");
      app.classList.toggle("layout-left-focus", effectiveMode === "left-focus");
      app.classList.toggle("layout-right-focus", effectiveMode === "right-focus");
      leftPane.classList.toggle("is-collapsed", effectiveMode === "right-focus");
      rightPane.classList.toggle("is-collapsed", effectiveMode === "left-focus");
      app.style.gridTemplateColumns = (!isCompactLayout && effectiveMode === "split") ? getWorkspaceSplitGridTemplate() : "";
      if (divider) divider.classList.toggle("hidden", isCompactLayout || effectiveMode !== "split");
      if (leftLayoutSwitch) {
        leftLayoutSwitch.classList.toggle("hidden", isCompactLayout || effectiveMode !== "left-focus");
      }
      if (rightLayoutSwitch) {
        rightLayoutSwitch.classList.toggle("hidden", isCompactLayout || effectiveMode === "left-focus");
      }
      document.querySelectorAll("[data-layout-mode]").forEach((btn) => {
        const mode = normalizeWorkspaceLayoutMode(btn.dataset.layoutMode || "");
        const active = mode === effectiveMode;
        btn.classList.toggle("active", active);
        btn.setAttribute("aria-pressed", active ? "true" : "false");
      });
      updateWorkspaceLayoutHint(effectiveMode);
    }
    function setWorkspaceLayoutMode(mode) {
      state.layoutMode = persistWorkspaceLayoutMode(mode);
      renderWorkspaceLayout();
    }
    function beginWorkspaceLayoutResize(event) {
      if (window.matchMedia && window.matchMedia("(max-width: 1100px)").matches) return;
      if (getEffectiveWorkspaceLayoutMode() !== "split") return;
      if (event.button !== undefined && event.button !== 0) return;
      event.preventDefault();
      const divider = $("workspaceDivider");
      if (!divider) return;
      const handleMove = (moveEvent) => {
        const clientX = Number(moveEvent.clientX);
        if (!Number.isFinite(clientX)) return;
        setWorkspaceSplitRatio(getWorkspaceSplitRatioFromClientX(clientX), { persist: false });
      };
      const handleUp = () => {
        document.body.classList.remove("is-resizing-layout");
        divider.classList.remove("is-dragging");
        window.removeEventListener("pointermove", handleMove);
        window.removeEventListener("pointerup", handleUp);
        window.removeEventListener("pointercancel", handleUp);
        persistWorkspaceSplitRatio(state.splitRatio);
      };
      document.body.classList.add("is-resizing-layout");
      divider.classList.add("is-dragging");
      window.addEventListener("pointermove", handleMove);
      window.addEventListener("pointerup", handleUp);
      window.addEventListener("pointercancel", handleUp);
    }
    function ensureConversationArchiveState() {
      if (!state.activeConversationIds || typeof state.activeConversationIds !== "object") {
        state.activeConversationIds = { teacher_helper: "", evaluator: "" };
      }
      if (!state.conversationRecords || typeof state.conversationRecords !== "object") {
        state.conversationRecords = { teacher_helper: [], evaluator: [] };
      }
      if (!state.conversationAutoRestore || typeof state.conversationAutoRestore !== "object") {
        state.conversationAutoRestore = { teacher_helper: false, evaluator: false };
      }
      ["teacher_helper", "evaluator"].forEach((agent) => {
        if (!Array.isArray(state.conversationRecords[agent])) {
          state.conversationRecords[agent] = [];
        }
        if (typeof state.activeConversationIds[agent] !== "string") {
          state.activeConversationIds[agent] = "";
        }
        if (typeof state.conversationAutoRestore[agent] !== "boolean") {
          state.conversationAutoRestore[agent] = false;
        }
      });
    }
    function getTeacherConversationOwnerKey() {
      return text(currentTeacherUserId() || "").trim() || "guest";
    }
    function getChatArchiveStorageKey() {
      return `${CHAT_ARCHIVE_STORAGE_PREFIX}::${getTeacherConversationOwnerKey()}`;
    }
    function getConversationVisitStorageKey(teacherId = "") {
      return `${CHAT_VISIT_STORAGE_PREFIX}::${text(teacherId || getTeacherConversationOwnerKey()).trim() || "guest"}`;
    }
    function normalizeConversationTimestamp(raw) {
      const num = Number(raw);
      return Number.isFinite(num) && num > 0 ? num : Date.now();
    }
    function trimConversationTitle(value, limit = 28) {
      const chars = Array.from(text(value || "").replace(/\s+/g, " ").trim());
      if (!chars.length) return "";
      if (chars.length <= limit) return chars.join("");
      return `${chars.slice(0, Math.max(1, limit - 1)).join("")}…`;
    }
    function sanitizeConversationRows(rows) {
      const list = Array.isArray(rows) ? rows : [];
      return list
        .map((row) => {
          const role = text((row || {}).role || "").trim();
          if (role !== "user" && role !== "assistant") return null;
          const content = text((row || {}).content || "");
          if (!content.trim()) return null;
          return {
            id: text((row || {}).id || "").trim() || nextMessageId(),
            role,
            content,
          };
        })
        .filter(Boolean)
        .slice(-MAX_CHAT_SESSION_ROWS);
    }
    function buildConversationTitle(agent, rows, options = {}) {
      const list = Array.isArray(rows) ? rows : [];
      const question = text(options.question || "").trim();
      const firstUser = list.find((item) => text((item || {}).role || "").trim() === "user" && text((item || {}).content || "").trim());
      const titleSource = text((firstUser || {}).content || question || "").trim();
      if (titleSource) return trimConversationTitle(titleSource, 28);
      return agent === "teacher_helper" ? "教师助手新会话" : "评价专员新会话";
    }
    function normalizeConversationRecord(agent, raw) {
      const createdAt = normalizeConversationTimestamp((raw || {}).createdAt);
      const updatedAt = normalizeConversationTimestamp((raw || {}).updatedAt || createdAt);
      const rows = sanitizeConversationRows((raw || {}).rows);
      const visitId = text((raw || {}).visitId || "").trim();
      const visitStartedAt = normalizeConversationTimestamp((raw || {}).visitStartedAt || createdAt);
      return {
        id: text((raw || {}).id || "").trim() || nextConversationId(),
        agent,
        scopeKey: text((raw || {}).scopeKey || "general").trim() || "general",
        scopeLabel: text((raw || {}).scopeLabel || "通用会话").trim() || "通用会话",
        title: trimConversationTitle((raw || {}).title || "", 28) || buildConversationTitle(agent, rows),
        createdAt,
        updatedAt,
        visitId,
        visitStartedAt,
        sessionId: text((raw || {}).sessionId || "").trim(),
        rows,
      };
    }
    function sortConversationRecords(records) {
      return (Array.isArray(records) ? records.slice() : []).sort((a, b) => Number(b.updatedAt || 0) - Number(a.updatedAt || 0));
    }
    function persistConversationArchive() {
      ensureConversationArchiveState();
      const key = state.conversationArchiveOwnerKey || getChatArchiveStorageKey();
      const payload = {
        teacher_helper: sortConversationRecords(state.conversationRecords.teacher_helper).slice(0, MAX_CHAT_SESSIONS_PER_AGENT),
        evaluator: sortConversationRecords(state.conversationRecords.evaluator).slice(0, MAX_CHAT_SESSIONS_PER_AGENT),
      };
      try {
        window.localStorage.setItem(key, JSON.stringify(payload));
      } catch (_error) {}
    }
    function loadConversationArchive(force = false) {
      ensureConversationArchiveState();
      const key = getChatArchiveStorageKey();
      if (!force && state.conversationArchiveOwnerKey === key) return;
      state.conversationArchiveOwnerKey = key;
      state.activeConversationIds = { teacher_helper: "", evaluator: "" };
      state.conversationRecords = { teacher_helper: [], evaluator: [] };
      try {
        const raw = window.localStorage.getItem(key) || "";
        if (!raw) return;
        const data = JSON.parse(raw);
        ["teacher_helper", "evaluator"].forEach((agent) => {
          const rows = Array.isArray(data && data[agent]) ? data[agent] : [];
          state.conversationRecords[agent] = sortConversationRecords(rows.map((item) => normalizeConversationRecord(agent, item))).slice(0, MAX_CHAT_SESSIONS_PER_AGENT);
        });
      } catch (_error) {}
    }
    function resolveConversationProjectLabel(projectId, fallback = "") {
      const target = text(projectId || "").trim();
      const fallbackLabel = text(fallback || "").trim();
      const found = (Array.isArray(state.projects) ? state.projects : []).find((item) => text((item || {}).project_id || "").trim() === target);
      const projectName = text((found || {}).project_name || "").trim();
      const studentName = text((found || {}).student_name || "").trim();
      if (projectName && studentName) return `${projectName} · ${studentName}`;
      return projectName || studentName || fallbackLabel || target || "未命名项目";
    }
    function getConversationScopeInfo() {
      const projectId = text(state.activeProjectId || "").trim();
      const version = Number(state.activeVersion || 0);
      if (projectId && version) {
        const projectLabel = resolveConversationProjectLabel(projectId, projectId);
        return {
          key: `project:${projectId}::v${version}`,
          label: `${projectLabel} / V${version}`,
        };
      }
      return {
        key: "general",
        label: "通用会话",
      };
    }
    function parseConversationScopeKey(scopeKey, scopeLabel = "") {
      const key = text(scopeKey || "").trim() || "general";
      const label = text(scopeLabel || "").trim();
      if (key === "general") {
        return {
          kind: "general",
          key,
          groupKey: "general",
          projectId: "",
          version: 0,
          projectLabel: "通用会话",
          scopeLabel: label || "通用会话",
        };
      }
      const match = key.match(/^project:(.+?)::v(\d+)$/);
      if (!match) {
        return {
          kind: "general",
          key,
          groupKey: key,
          projectId: "",
          version: 0,
          projectLabel: label || key,
          scopeLabel: label || key,
        };
      }
      const projectId = text(match[1] || "").trim();
      const version = Number(match[2] || 0);
      const cleanLabel = label.replace(/\s*\/\s*V\d+\s*$/i, "").trim();
      const projectLabel = resolveConversationProjectLabel(projectId, cleanLabel || projectId);
      return {
        kind: "project",
        key,
        groupKey: `project:${projectId}`,
        projectId,
        version,
        projectLabel,
        scopeLabel: label || `${projectLabel} / V${version}`,
      };
    }
    function formatConversationTime(timestamp) {
      const ts = normalizeConversationTimestamp(timestamp);
      const date = new Date(ts);
      const now = new Date();
      const sameYear = date.getFullYear() === now.getFullYear();
      const sameMonth = sameYear && date.getMonth() === now.getMonth();
      const sameDay = sameMonth && date.getDate() === now.getDate();
      const prev = new Date(now.getTime() - 24 * 60 * 60 * 1000);
      const yesterday = date.getFullYear() === prev.getFullYear() && date.getMonth() === prev.getMonth() && date.getDate() === prev.getDate();
      const hh = String(date.getHours()).padStart(2, "0");
      const mm = String(date.getMinutes()).padStart(2, "0");
      if (sameDay) return `${hh}:${mm}`;
      if (yesterday) return `昨天 ${hh}:${mm}`;
      return sameYear ? `${date.getMonth() + 1}/${date.getDate()} ${hh}:${mm}` : `${date.getFullYear()}/${date.getMonth() + 1}/${date.getDate()}`;
    }
    function normalizeConversationDrawerView(value) {
      const next = text(value || "").trim();
      return ["projects", "visits", "detail"].includes(next) ? next : "projects";
    }
    function normalizeConversationDrawerFilter(value) {
      const next = text(value || "").trim();
      return ["all", "teacher_helper", "evaluator"].includes(next) ? next : "all";
    }
    function getConversationAgentLabel(agent) {
      if (agent === "teacher_helper") return "教师助手";
      if (agent === "evaluator") return "评价专员";
      return "会话";
    }
    function buildConversationPreview(record) {
      const rows = Array.isArray((record || {}).rows) ? record.rows : [];
      let source = "";
      for (let i = rows.length - 1; i >= 0; i -= 1) {
        const row = rows[i] || {};
        if (text(row.role || "").trim() === "assistant" && text(row.content || "").trim()) {
          source = text(row.content || "").trim();
          break;
        }
      }
      if (!source) {
        for (let i = rows.length - 1; i >= 0; i -= 1) {
          const row = rows[i] || {};
          if (text(row.role || "").trim() === "user" && text(row.content || "").trim()) {
            source = text(row.content || "").trim();
            break;
          }
        }
      }
      const flattened = source
        .replace(/```[\s\S]*?```/g, " ")
        .replace(/`([^`]+)`/g, "$1")
        .replace(/\[([^\]]+)\]\(([^)]+)\)/g, "$1")
        .replace(/^#{1,6}\s+/gm, "")
        .replace(/^\s*[-*+]\s+/gm, "")
        .replace(/\s+/g, " ")
        .trim();
      return trimConversationTitle(flattened || "暂无内容", 58);
    }
    function buildConversationDialogSnippet(record) {
      const rows = Array.isArray((record || {}).rows) ? record.rows : [];
      const firstUser = rows.find((row) => text((row || {}).role || "").trim() === "user" && text((row || {}).content || "").trim());
      let latestAssistant = null;
      for (let i = rows.length - 1; i >= 0; i -= 1) {
        const row = rows[i] || {};
        if (text(row.role || "").trim() === "assistant" && text(row.content || "").trim()) {
          latestAssistant = row;
          break;
        }
      }
      const normalizeLine = (value) => trimConversationTitle(
        text(value || "")
          .replace(/```[\s\S]*?```/g, " ")
          .replace(/`([^`]+)`/g, "$1")
          .replace(/\[([^\]]+)\]\(([^)]+)\)/g, "$1")
          .replace(/^#{1,6}\s+/gm, "")
          .replace(/^\s*[-*+]\s+/gm, "")
          .replace(/\s+/g, " ")
          .trim(),
        72
      );
      return {
        user: normalizeLine((firstUser || {}).content || "这次没有明确的提问。"),
        assistant: normalizeLine((latestAssistant || {}).content || "这次还没有生成有效回答。"),
      };
    }
    function getConversationRecordById(agent, conversationId) {
      const target = text(conversationId || "").trim();
      if (!target) return null;
      return (state.conversationRecords[agent] || []).find((item) => item.id === target) || null;
    }
    function getScopedConversationRecords(agent, scopeKey = "") {
      const targetScope = text(scopeKey || "").trim();
      return sortConversationRecords((state.conversationRecords[agent] || []).filter((item) => text((item || {}).scopeKey || "").trim() === targetScope));
    }
    function upsertConversationRecord(agent, record, options = {}) {
      const next = normalizeConversationRecord(agent, record);
      const rows = sortConversationRecords([...(state.conversationRecords[agent] || []).filter((item) => item.id !== next.id), next]);
      state.conversationRecords[agent] = rows.slice(0, MAX_CHAT_SESSIONS_PER_AGENT);
      if (options.persist !== false) {
        persistConversationArchive();
      }
      return next;
    }
    function activateConversationRecord(agent, record, options = {}) {
      if (!record) return null;
      ensureConversationArchiveState();
      const next = normalizeConversationRecord(agent, record);
      state.conversationAutoRestore[agent] = true;
      state.activeConversationIds[agent] = next.id;
      state.sessions[agent] = text(next.sessionId || "").trim();
      state.histories[agent] = sanitizeConversationRows(next.rows);
      if (state.agent === agent && options.render !== false) {
        renderChat();
        renderConversationHistory(agent);
      }
      return next;
    }
    function clearConversationStateForAgent(agent, options = {}) {
      state.activeConversationIds[agent] = "";
      state.sessions[agent] = "";
      state.histories[agent] = [];
      if (state.agent === agent && options.render !== false) {
        renderChat();
        renderConversationHistory(agent);
      }
      return null;
    }
    function syncConversationScopeForAgent(agent, options = {}) {
      ensureConversationArchiveState();
      loadConversationArchive();
      const scopeInfo = getConversationScopeInfo();
      const current = getConversationRecordById(agent, state.activeConversationIds[agent]);
      const autoRestoreEnabled = Boolean((state.conversationAutoRestore || {})[agent]);
      if (current && text(current.scopeKey || "").trim() === scopeInfo.key) {
        if (state.agent === agent && options.render !== false) {
          renderChat();
          renderConversationHistory(agent);
        }
        return current;
      }
      if (!autoRestoreEnabled && !options.forceRestore) {
        return clearConversationStateForAgent(agent, { render: state.agent === agent && options.render !== false });
      }
      const scoped = getScopedConversationRecords(agent, scopeInfo.key);
      if (scoped.length) {
        return activateConversationRecord(agent, scoped[0], { render: state.agent === agent && options.render !== false });
      }
      return clearConversationStateForAgent(agent, { render: state.agent === agent && options.render !== false });
    }
    function syncConversationScopeForAllAgents() {
      ["teacher_helper", "evaluator"].forEach((agent) => {
        syncConversationScopeForAgent(agent, { render: state.agent === agent });
      });
    }
    function ensureConversationVisitContext(teacherId = "", options = {}) {
      const storageKey = getConversationVisitStorageKey(teacherId);
      const forceNew = Boolean(options.forceNew);
      if (!forceNew && state.conversationVisitOwnerKey === storageKey && text(state.conversationVisitId || "").trim()) {
        return {
          id: text(state.conversationVisitId || "").trim(),
          startedAt: normalizeConversationTimestamp(state.conversationVisitStartedAt),
        };
      }
      let payload = null;
      if (!forceNew) {
        try {
          const raw = window.sessionStorage.getItem(storageKey) || "";
          if (raw) {
            const parsed = JSON.parse(raw);
            const visitId = text((parsed || {}).id || "").trim();
            const startedAt = normalizeConversationTimestamp((parsed || {}).startedAt);
            if (visitId) {
              payload = { id: visitId, startedAt };
            }
          }
        } catch (_error) {}
      }
      if (!payload) {
        payload = {
          id: nextConversationVisitId(),
          startedAt: Date.now(),
        };
        try {
          window.sessionStorage.setItem(storageKey, JSON.stringify(payload));
        } catch (_error) {}
      }
      state.conversationVisitOwnerKey = storageKey;
      state.conversationVisitId = payload.id;
      state.conversationVisitStartedAt = payload.startedAt;
      return payload;
    }
    function saveCurrentConversation(agent = state.agent, options = {}) {
      ensureConversationArchiveState();
      loadConversationArchive();
      const rows = sanitizeConversationRows(state.histories[agent]);
      if (!rows.length) return null;
      const scopeInfo = getConversationScopeInfo();
      const currentId = text((state.activeConversationIds[agent] || "")).trim();
      const existing = currentId ? getConversationRecordById(agent, currentId) : null;
      const visit = ensureConversationVisitContext(currentTeacherUserId());
      const now = Date.now();
      const record = normalizeConversationRecord(agent, {
        id: existing ? existing.id : nextConversationId(),
        scopeKey: scopeInfo.key,
        scopeLabel: scopeInfo.label,
        title: text(options.title || "").trim() || buildConversationTitle(agent, rows, { question: options.question }),
        createdAt: existing ? existing.createdAt : now,
        updatedAt: now,
        visitId: text((visit || {}).id || "").trim(),
        visitStartedAt: normalizeConversationTimestamp((visit || {}).startedAt || now),
        sessionId: text(state.sessions[agent] || "").trim(),
        rows,
      });
      const saved = upsertConversationRecord(agent, record, { persist: options.persist !== false });
      state.conversationAutoRestore[agent] = true;
      state.activeConversationIds[agent] = saved.id;
      if (state.agent === agent && options.renderHistory !== false) {
        renderConversationHistory(agent);
      }
      return saved;
    }
    function beginFreshConversation(agent = state.agent, options = {}) {
      ensureConversationArchiveState();
      state.conversationAutoRestore[agent] = false;
      state.activeConversationIds[agent] = "";
      state.sessions[agent] = "";
      state.histories[agent] = [];
      if (state.agent === agent && options.render !== false) {
        renderChat();
        renderConversationHistory(agent);
      }
    }
    function removeConversationRecord(agent, conversationId) {
      ensureConversationArchiveState();
      const target = text(conversationId || "").trim();
      if (!target) return;
      state.conversationRecords[agent] = (state.conversationRecords[agent] || []).filter((item) => item.id !== target);
      if (text(state.activeConversationIds[agent] || "").trim() === target) {
        clearConversationStateForAgent(agent, { render: state.agent === agent });
      }
      persistConversationArchive();
    }
    async function loadTeacherProjectIntoBoard(projectId, version = 0) {
      const targetProjectId = text(projectId || "").trim();
      if (!targetProjectId) return;
      if (state.activeProjectId !== targetProjectId || !Array.isArray(state.versions) || !state.versions.length) {
        state.activeProjectId = targetProjectId;
        if ($("projectSelect")) $("projectSelect").value = targetProjectId;
        state.activeVersion = 0;
        await loadVersions();
      }
      const targetVersion = Number(version || 0);
      if (targetVersion && Array.isArray(state.versions) && state.versions.some((item) => Number(((item || {}).artifact_info || {}).version || 0) === targetVersion)) {
        state.activeVersion = targetVersion;
        if ($("versionSelect")) $("versionSelect").value = String(targetVersion);
        syncActiveRecord();
        await loadEvidence();
        renderBoard();
      }
      syncConversationScopeForAllAgents();
    }
    function getAllConversationDrawerRecords(filter = state.conversationDrawerFilter) {
      const targetFilter = normalizeConversationDrawerFilter(filter);
      const records = [];
      ["teacher_helper", "evaluator"].forEach((agent) => {
        if (targetFilter !== "all" && targetFilter !== agent) return;
        (state.conversationRecords[agent] || []).forEach((record) => {
          records.push(normalizeConversationRecord(agent, record));
        });
      });
      return sortConversationRecords(records);
    }
    function getConversationProjectGroups(filter = state.conversationDrawerFilter) {
      const groups = new Map();
      getAllConversationDrawerRecords(filter).forEach((record) => {
        const scope = parseConversationScopeKey(record.scopeKey, record.scopeLabel);
        const key = text(scope.groupKey || "").trim() || "general";
        if (!groups.has(key)) {
          groups.set(key, {
            key,
            kind: scope.kind,
            projectId: scope.projectId,
            title: scope.projectLabel,
            latestUpdatedAt: 0,
            latestVersion: 0,
            latestRecord: null,
            count: 0,
            versionSet: new Set(),
            agentCounts: { teacher_helper: 0, evaluator: 0 },
            records: [],
          });
        }
        const entry = groups.get(key);
        entry.count += 1;
        entry.records.push(record);
        entry.agentCounts[record.agent] = Number(entry.agentCounts[record.agent] || 0) + 1;
        if (scope.version) entry.versionSet.add(scope.version);
        const updatedAt = Number(record.updatedAt || 0);
        if (!entry.latestRecord || updatedAt >= entry.latestUpdatedAt) {
          entry.latestUpdatedAt = updatedAt;
          entry.latestRecord = record;
          entry.latestVersion = Number(scope.version || 0);
          entry.title = scope.kind === "project" ? resolveConversationProjectLabel(scope.projectId, scope.projectLabel) : scope.projectLabel;
        }
      });
      return Array.from(groups.values())
        .map((entry) => ({
          ...entry,
          versions: Array.from(entry.versionSet).sort((a, b) => Number(b) - Number(a)),
          records: sortConversationRecords(entry.records),
        }))
        .sort((a, b) => Number(b.latestUpdatedAt || 0) - Number(a.latestUpdatedAt || 0));
    }
    function getConversationProjectGroup(groupKey = "", filter = state.conversationDrawerFilter) {
      const target = text(groupKey || "").trim();
      if (!target) return null;
      return getConversationProjectGroups(filter).find((item) => item.key === target) || null;
    }
    function getConversationVisitInfo(record) {
      const explicitVisitId = text((record || {}).visitId || "").trim();
      const explicitVisitStartedAt = normalizeConversationTimestamp((record || {}).visitStartedAt || (record || {}).createdAt || (record || {}).updatedAt);
      if (explicitVisitId) {
        return { key: explicitVisitId, startedAt: explicitVisitStartedAt };
      }
      const clusterStart = Math.floor(explicitVisitStartedAt / CONVERSATION_VISIT_CLUSTER_MS) * CONVERSATION_VISIT_CLUSTER_MS;
      return { key: `legacy_${clusterStart}`, startedAt: clusterStart };
    }
    function formatConversationVisitRange(startTimestamp, endTimestamp = 0) {
      const start = new Date(normalizeConversationTimestamp(startTimestamp));
      const end = new Date(normalizeConversationTimestamp(endTimestamp || startTimestamp));
      const dateLabel = (date) => `${date.getMonth() + 1}/${date.getDate()}`;
      const hmLabel = (date) => `${String(date.getHours()).padStart(2, "0")}:${String(date.getMinutes()).padStart(2, "0")}`;
      const sameDay = start.getFullYear() === end.getFullYear() && start.getMonth() === end.getMonth() && start.getDate() === end.getDate();
      if (sameDay) {
        if (hmLabel(start) === hmLabel(end)) return `${dateLabel(start)} ${hmLabel(start)}`;
        return `${dateLabel(start)} ${hmLabel(start)}-${hmLabel(end)}`;
      }
      return `${dateLabel(start)} ${hmLabel(start)} - ${dateLabel(end)} ${hmLabel(end)}`;
    }
    function getConversationVisitGroups(projectGroup) {
      if (!projectGroup || !Array.isArray(projectGroup.records)) return [];
      const groups = new Map();
      projectGroup.records.forEach((record) => {
        const visit = getConversationVisitInfo(record);
        const scope = parseConversationScopeKey(record.scopeKey, record.scopeLabel);
        if (!groups.has(visit.key)) {
          groups.set(visit.key, {
            key: visit.key,
            startedAt: visit.startedAt,
            latestUpdatedAt: 0,
            records: [],
            versions: new Set(),
            agentCounts: { teacher_helper: 0, evaluator: 0 },
          });
        }
        const entry = groups.get(visit.key);
        entry.records.push(record);
        entry.latestUpdatedAt = Math.max(Number(entry.latestUpdatedAt || 0), Number(record.updatedAt || record.createdAt || visit.startedAt));
        if (scope.version) entry.versions.add(scope.version);
        entry.agentCounts[record.agent] = Number(entry.agentCounts[record.agent] || 0) + 1;
      });
      return Array.from(groups.values())
        .map((entry) => ({
          ...entry,
          versions: Array.from(entry.versions).sort((a, b) => Number(b) - Number(a)),
          records: sortConversationRecords(entry.records),
        }))
        .sort((a, b) => Number(b.latestUpdatedAt || 0) - Number(a.latestUpdatedAt || 0));
    }
    function getConversationVisitGroup(projectKey = "", visitKey = "", filter = state.conversationDrawerFilter) {
      const projectGroup = getConversationProjectGroup(projectKey, filter);
      const target = text(visitKey || "").trim();
      if (!projectGroup || !target) return null;
      return getConversationVisitGroups(projectGroup).find((item) => item.key === target) || null;
    }
    function getConversationVisitPrimaryRecord(visitGroup) {
      const rows = visitGroup && Array.isArray(visitGroup.records) ? sortConversationRecords(visitGroup.records) : [];
      return rows[0] || null;
    }
    function setConversationDrawerOpen(open) {
      state.conversationDrawerOpen = Boolean(open);
      if (!state.conversationDrawerOpen) {
        state.conversationDrawerLoading = false;
        state.conversationDrawerView = "projects";
        state.conversationDrawerProjectKey = "";
        state.conversationDrawerVisitKey = "";
        state.conversationDrawerFilter = "all";
      }
      renderConversationHistory(state.agent);
    }
    function setConversationDrawerFilter(filter) {
      state.conversationDrawerFilter = normalizeConversationDrawerFilter(filter);
      renderConversationHistory(state.agent);
    }
    function showConversationDrawerProjects() {
      state.conversationDrawerLoading = false;
      state.conversationDrawerView = "projects";
      state.conversationDrawerProjectKey = "";
      state.conversationDrawerVisitKey = "";
      state.conversationDrawerFilter = "all";
      renderConversationHistory(state.agent);
    }
    function showConversationDrawerVisits(projectKey = state.conversationDrawerProjectKey) {
      const target = text(projectKey || "").trim();
      if (!target || (!getConversationProjectGroup(target, state.conversationDrawerFilter) && !getConversationProjectGroup(target, "all"))) {
        showConversationDrawerProjects();
        return;
      }
      state.conversationDrawerLoading = false;
      state.conversationDrawerView = "visits";
      state.conversationDrawerProjectKey = target;
      state.conversationDrawerVisitKey = "";
      renderConversationHistory(state.agent);
    }
    function renderConversationHistory(agent = state.agent) {
      const toggleBtn = $("worklogToggleBtn");
      const toggleCount = $("worklogToggleCount");
      const drawer = $("worklogDrawer");
      const titleEl = $("worklogDrawerTitle");
      const subEl = $("worklogDrawerSub");
      const backBtn = $("worklogBackBtn");
      const scopeEl = $("worklogScope");
      const countEl = $("worklogCount");
      const filterBar = $("worklogFilterBar");
      const box = $("worklogList");
      if (!toggleBtn || !toggleCount || !drawer || !titleEl || !subEl || !backBtn || !scopeEl || !countEl || !filterBar || !box) return;

      ensureConversationArchiveState();
      loadConversationArchive();
      const allRecords = getAllConversationDrawerRecords("all");
      toggleCount.textContent = String(allRecords.length);
      toggleBtn.classList.toggle("active", state.conversationDrawerOpen);
      toggleBtn.setAttribute("aria-expanded", state.conversationDrawerOpen ? "true" : "false");
      drawer.classList.toggle("hidden", !state.conversationDrawerOpen);
      drawer.setAttribute("aria-hidden", state.conversationDrawerOpen ? "false" : "true");
      drawer.classList.toggle("pending", Boolean(state.conversationDrawerLoading));

      const filter = normalizeConversationDrawerFilter(state.conversationDrawerFilter);
      const filterOptions = [
        { value: "all", label: "全部" },
        { value: "teacher_helper", label: "教师助手" },
        { value: "evaluator", label: "评价专员" },
      ];
      filterBar.innerHTML = filterOptions.map((item) => `
        <button class="worklog-filter-btn ${filter === item.value ? "active" : ""}" type="button" data-worklog-filter="${escapeHtml(item.value)}">${escapeHtml(item.label)}</button>
      `).join("");

      let view = normalizeConversationDrawerView(state.conversationDrawerView);
      const projectGroups = getConversationProjectGroups(filter);
      let currentProject = getConversationProjectGroup(state.conversationDrawerProjectKey, filter) || getConversationProjectGroup(state.conversationDrawerProjectKey, "all");
      if (view !== "projects" && !currentProject) {
        view = "projects";
        state.conversationDrawerView = "projects";
        state.conversationDrawerProjectKey = "";
        state.conversationDrawerVisitKey = "";
      }
      let currentVisit = currentProject ? (getConversationVisitGroup(currentProject.key, state.conversationDrawerVisitKey, filter) || getConversationVisitGroup(currentProject.key, state.conversationDrawerVisitKey, "all")) : null;
      if (view === "detail" && !currentVisit) {
        view = "visits";
        state.conversationDrawerView = "visits";
        state.conversationDrawerVisitKey = "";
      }

      backBtn.classList.toggle("hidden", view === "projects");
      if (!state.conversationDrawerOpen) return;

      if (!allRecords.length) {
        titleEl.textContent = "工作记录";
        subEl.textContent = "教师端问答会按项目、时间批次和智能体自动归档，方便后续继续追问。";
        scopeEl.textContent = "通用会话";
        countEl.textContent = "0 条";
        box.innerHTML = `<div class="worklog-empty">当前还没有沉淀下来的教师工作记录。左侧开始一轮真实对话后，这里会自动归档。</div>`;
        return;
      }

      if (view === "projects") {
        titleEl.textContent = "工作记录";
        subEl.textContent = "先选项目索引，再进入对应时间记录，最后查看那一轮登录下的各智能体对话内容。";
        scopeEl.textContent = filter === "all" ? "全部会话" : getConversationAgentLabel(filter);
        countEl.textContent = `${projectGroups.length} 个项目`;
        if (!projectGroups.length) {
          box.innerHTML = `<div class="worklog-empty">当前筛选条件下还没有可展示的项目记录。</div>`;
          return;
        }
        box.innerHTML = projectGroups.map((group) => {
          const latestRecord = group.latestRecord || {};
          const tags = [
            `${group.count} 条`,
            group.versions.length ? `${group.versions.length} 个版本` : "",
            group.agentCounts.teacher_helper ? `教师助手 ${group.agentCounts.teacher_helper}` : "",
            group.agentCounts.evaluator ? `评价专员 ${group.agentCounts.evaluator}` : "",
          ].filter(Boolean);
          const summary = `最近活跃：${formatConversationVisitRange(latestRecord.createdAt || latestRecord.updatedAt, latestRecord.updatedAt)}`;
          return `
            <article class="worklog-card project-index ${state.conversationDrawerProjectKey === group.key ? "active" : ""}" data-worklog-project="${escapeHtml(group.key)}" role="button" tabindex="0" aria-label="查看 ${escapeHtml(group.title || "项目")} 的时间轴记录">
              <button type="button" class="worklog-card-remove" data-worklog-remove-group="${escapeHtml(group.key)}" aria-label="清空项目记录">清空</button>
              <div class="worklog-card-kicker">${escapeHtml(group.kind === "project" ? "项目索引" : "通用会话")}</div>
              <div class="worklog-card-head">
                <div class="worklog-card-title">${escapeHtml(group.title || "未命名项目")}</div>
                <div class="worklog-card-time">${escapeHtml(formatConversationTime(group.latestUpdatedAt))}</div>
              </div>
              <div class="worklog-card-tags">${tags.map((tag) => `<span class="worklog-card-tag">${escapeHtml(tag)}</span>`).join("")}</div>
              <div class="worklog-card-preview">${escapeHtml(summary)}</div>
              <div class="worklog-card-arrow">查看时间轴</div>
            </article>
          `;
        }).join("");
        return;
      }

      if (view === "visits") {
        const visits = currentProject ? getConversationVisitGroups(currentProject) : [];
        titleEl.textContent = currentProject ? currentProject.title : "时间轴记录";
        subEl.textContent = "先选这一轮使用时间，再查看该次登录中教师助手与评价专员的完整会话。";
        scopeEl.textContent = currentProject ? currentProject.title : "通用会话";
        countEl.textContent = `${visits.length} 次记录`;
        if (!visits.length) {
          box.innerHTML = `<div class="worklog-empty">当前项目还没有可展示的时间轴记录。</div>`;
          return;
        }
        box.innerHTML = `
          <div class="worklog-timeline-stack">
            ${visits.map((visit) => {
              const latestRecord = (visit.records || [])[0] || {};
              const tags = [
                visit.versions.length ? `V${visit.versions.join(" / V")}` : "",
                `最近更新 ${formatConversationTime(visit.latestUpdatedAt)}`,
                visit.agentCounts.teacher_helper ? `教师助手 ${visit.agentCounts.teacher_helper}` : "",
                visit.agentCounts.evaluator ? `评价专员 ${visit.agentCounts.evaluator}` : "",
                `${visit.records.length} 条`,
              ].filter(Boolean);
              return `
                <article class="worklog-card visit-entry ${state.conversationDrawerVisitKey === visit.key ? "active" : ""}" data-worklog-visit="${escapeHtml(visit.key)}" data-worklog-project="${escapeHtml(currentProject.key)}" role="button" tabindex="0" aria-label="查看 ${escapeHtml(formatConversationVisitRange(visit.startedAt, visit.latestUpdatedAt))} 的对话记录">
                  <button type="button" class="worklog-card-remove" data-worklog-remove-visit="${escapeHtml(visit.key)}" data-worklog-project="${escapeHtml(currentProject.key)}" aria-label="清空本次记录">清空</button>
                  <div class="worklog-card-kicker">时间轴记录</div>
                  <div class="worklog-card-head">
                    <div class="worklog-card-title">${escapeHtml(formatConversationVisitRange(visit.startedAt, visit.latestUpdatedAt))}</div>
                    <div class="worklog-card-time">${escapeHtml(formatConversationTime(visit.latestUpdatedAt))}</div>
                  </div>
                  <div class="worklog-card-tags">${tags.map((tag) => `<span class="worklog-card-tag">${escapeHtml(tag)}</span>`).join("")}</div>
                  <div class="worklog-card-preview">${escapeHtml(`最近一条：${text(latestRecord.title || "未命名记录").trim() || "未命名记录"}`)}</div>
                  <div class="worklog-card-arrow">查看本次登录</div>
                </article>
              `;
            }).join("")}
          </div>
        `;
        return;
      }

      const sections = [
        { agent: "teacher_helper", label: "教师助手" },
        { agent: "evaluator", label: "评价专员" },
      ];
      titleEl.textContent = currentVisit ? formatConversationVisitRange(currentVisit.startedAt, currentVisit.latestUpdatedAt) : "本次登录";
      subEl.textContent = "先按登录时间进入这一轮记录，再看该次登录下各智能体的使用情况。继续在旧会话里交流时，会自动更新到本次登录时间。";
      scopeEl.textContent = currentProject ? currentProject.title : "通用会话";
      countEl.textContent = `${currentVisit ? currentVisit.records.length : 0} 条`;
      box.innerHTML = `
        <div class="worklog-agent-groups">
          ${sections.map((section) => {
            const records = sortConversationRecords((currentVisit ? currentVisit.records : []).filter((item) => item.agent === section.agent));
            return `
              <section class="worklog-agent-section ${escapeHtml(section.agent)}">
                <div class="worklog-agent-head">
                  <div>
                    <div class="worklog-agent-title">${escapeHtml(section.label)}</div>
                    <div class="worklog-agent-sub">${records.length ? `本次登录中共 ${records.length} 条记录` : "本次登录中未使用该智能体"}</div>
                  </div>
                  <span class="worklog-agent-badge">${escapeHtml(String(records.length))}</span>
                </div>
                ${records.length ? `
                  <div class="worklog-agent-stack">
                    ${records.map((record) => {
                      const scope = parseConversationScopeKey(record.scopeKey, record.scopeLabel);
                      const tags = [
                        scope.version ? `V${scope.version}` : "",
                        record.rows.length ? `${record.rows.length} 条对话` : "",
                      ].filter(Boolean);
                      const snippet = buildConversationDialogSnippet(record);
                      const active = text(state.activeConversationIds[section.agent] || "").trim() === text(record.id || "").trim();
                      return `
                        <article class="worklog-card record-entry ${escapeHtml(record.agent)} ${active ? "active" : ""}" data-worklog-open="${escapeHtml(record.id)}" data-worklog-agent="${escapeHtml(record.agent)}" role="button" tabindex="0" aria-label="打开 ${escapeHtml(text(record.title || "新会话"))}">
                          <button type="button" class="worklog-card-remove" data-worklog-remove="${escapeHtml(record.id)}" data-worklog-agent="${escapeHtml(record.agent)}" aria-label="删除工作记录">删除</button>
                          <div class="worklog-card-kicker">${escapeHtml(section.label)}</div>
                          <div class="worklog-card-head">
                            <div class="worklog-card-title">${escapeHtml(text(record.title || "新会话"))}</div>
                            <div class="worklog-card-time">${escapeHtml(formatConversationTime(record.updatedAt))}</div>
                          </div>
                          <div class="worklog-card-tags">${tags.map((tag) => `<span class="worklog-card-tag">${escapeHtml(tag)}</span>`).join("")}</div>
                          <div class="worklog-dialog-snippet">
                            <div class="worklog-dialog-line">
                              <span class="worklog-dialog-role">问</span>
                              <div class="worklog-dialog-text">${escapeHtml(snippet.user)}</div>
                            </div>
                            <div class="worklog-dialog-line">
                              <span class="worklog-dialog-role">答</span>
                              <div class="worklog-dialog-text">${escapeHtml(snippet.assistant)}</div>
                            </div>
                          </div>
                          <div class="worklog-card-preview">${escapeHtml(buildConversationPreview(record))}</div>
                          <div class="worklog-card-arrow">打开会话</div>
                        </article>
                      `;
                    }).join("")}
                  </div>
                ` : `<div class="worklog-agent-empty">这一轮登录里还没有${escapeHtml(section.label)}的对话记录。</div>`}
              </section>
            `;
          }).join("")}
        </div>
      `;
    }
    async function openConversationProjectGroup(groupKey) {
      const target = text(groupKey || "").trim();
      if (!target) return;
      const group = getConversationProjectGroup(target, state.conversationDrawerFilter) || getConversationProjectGroup(target, "all");
      if (!group) return;
      state.conversationDrawerView = "visits";
      state.conversationDrawerProjectKey = group.key;
      state.conversationDrawerVisitKey = "";
      state.conversationDrawerLoading = group.kind === "project";
      renderConversationHistory(state.agent);
      if (group.kind === "project") {
        try {
          await loadTeacherProjectIntoBoard(group.projectId, Number(group.latestVersion || 0));
        } finally {
          state.conversationDrawerLoading = false;
          renderConversationHistory(state.agent);
        }
      }
      setStatus("leftStatus", group.kind === "project" ? `已定位到项目「${group.title}」` : "已打开通用会话时间轴", "ok");
    }
    async function openConversationVisitGroup(projectKey, visitKey) {
      const project = getConversationProjectGroup(projectKey, state.conversationDrawerFilter) || getConversationProjectGroup(projectKey, "all");
      const visit = project ? (getConversationVisitGroup(project.key, visitKey, state.conversationDrawerFilter) || getConversationVisitGroup(project.key, visitKey, "all")) : null;
      if (!project || !visit) return;
      const primaryRecord = getConversationVisitPrimaryRecord(visit);
      const primaryScope = primaryRecord ? parseConversationScopeKey(primaryRecord.scopeKey, primaryRecord.scopeLabel) : null;
      const keepCurrentBoard = Boolean(state.activeProjectId && state.activeVersion);
      if (primaryRecord && getEffectiveWorkspaceLayoutMode() === "right-focus") {
        setWorkspaceLayoutMode("split");
      }
      state.conversationDrawerView = "detail";
      state.conversationDrawerProjectKey = project.key;
      state.conversationDrawerVisitKey = visit.key;
      state.conversationDrawerLoading = project.kind === "project";
      renderConversationHistory(state.agent);
      if (project.kind === "project") {
        try {
          const versionToLoad = primaryScope && primaryScope.kind === "project" && text(primaryScope.projectId || "").trim() === text(project.projectId || "").trim()
            ? Number(primaryScope.version || 0)
            : Number((visit.versions || [])[0] || project.latestVersion || 0);
          await loadTeacherProjectIntoBoard(project.projectId, versionToLoad);
        } finally {
          state.conversationDrawerLoading = false;
          renderConversationHistory(state.agent);
        }
      }
      if (primaryRecord) {
        const targetAgent = text(primaryRecord.agent || "").trim() || state.agent;
        if (state.agent !== targetAgent) {
          switchAgent(targetAgent);
        }
        activateConversationRecord(targetAgent, primaryRecord, { render: true });
      }
      setStatus(
        "leftStatus",
        primaryScope && primaryScope.kind === "project"
          ? `已打开 ${formatConversationVisitRange(visit.startedAt, visit.latestUpdatedAt)}，并进入 ${primaryScope.projectLabel} / V${primaryScope.version} 的会话`
          : (keepCurrentBoard ? "已打开该时间点会话，左侧保留当前项目看板" : `已打开 ${formatConversationVisitRange(visit.startedAt, visit.latestUpdatedAt)} 的会话`),
        "ok"
      );
    }
    async function openConversationFromDrawer(agent, conversationId) {
      const targetAgent = text(agent || "").trim();
      const targetId = text(conversationId || "").trim();
      if (!targetAgent || !targetId) return;
      const record = getConversationRecordById(targetAgent, targetId);
      if (!record) return;
      if (getEffectiveWorkspaceLayoutMode() === "right-focus") {
        setWorkspaceLayoutMode("split");
      }
      const scope = parseConversationScopeKey(record.scopeKey, record.scopeLabel);
      if (scope.kind === "project") {
        await loadTeacherProjectIntoBoard(scope.projectId, scope.version);
      }
      if (state.agent !== targetAgent) {
        switchAgent(targetAgent);
      }
      activateConversationRecord(targetAgent, record, { render: true });
      setConversationDrawerOpen(false);
      setStatus("leftStatus", scope.kind === "project" ? `已打开 ${scope.projectLabel} / V${scope.version} 的会话` : "已打开通用工作记录", "ok");
    }
    function removeConversationProjectGroup(groupKey) {
      const target = text(groupKey || "").trim();
      if (!target) return;
      const group = getConversationProjectGroup(target, "all");
      if (!group) return;
      const label = group.kind === "project" ? group.title : "通用会话";
      if (!window.confirm(`确认清空「${label}」下的全部工作记录吗？`)) return;
      (Array.isArray(group.records) ? group.records : []).forEach((record) => {
        removeConversationRecord(record.agent, record.id);
      });
      syncConversationScopeForAllAgents();
      if (state.conversationDrawerProjectKey === group.key) {
        state.conversationDrawerView = "projects";
        state.conversationDrawerProjectKey = "";
        state.conversationDrawerVisitKey = "";
      }
      renderConversationHistory(state.agent);
      setStatus("leftStatus", `已清空「${label}」的工作记录`, "ok");
    }
    function removeConversationVisitGroup(projectKey, visitKey) {
      const project = getConversationProjectGroup(projectKey, "all");
      const visit = project ? getConversationVisitGroup(project.key, visitKey, "all") : null;
      if (!project || !visit) return;
      if (!window.confirm(`确认清空 ${formatConversationVisitRange(visit.startedAt, visit.latestUpdatedAt)} 这次登录下的全部记录吗？`)) return;
      (Array.isArray(visit.records) ? visit.records : []).forEach((record) => {
        removeConversationRecord(record.agent, record.id);
      });
      syncConversationScopeForAllAgents();
      if (state.conversationDrawerVisitKey === visit.key) {
        state.conversationDrawerView = "visits";
        state.conversationDrawerVisitKey = "";
      }
      renderConversationHistory(state.agent);
      setStatus("leftStatus", "已清空这次登录的工作记录", "ok");
    }
    function removeConversationFromDrawer(agent, conversationId) {
      const targetAgent = text(agent || "").trim();
      const targetId = text(conversationId || "").trim();
      if (!targetAgent || !targetId) return;
      const current = getConversationRecordById(targetAgent, targetId);
      if (!current) return;
      if (!window.confirm(`确认删除会话“${text((current || {}).title || "未命名会话")}”吗？`)) return;
      removeConversationRecord(targetAgent, targetId);
      syncConversationScopeForAllAgents();
      renderConversationHistory(state.agent);
      setStatus("leftStatus", "工作记录已删除", "ok");
    }
    function normalizeGraphHexColor(raw, fallback = "#2f4b7c") {
      const value = text(raw).trim();
      if (/^#([0-9a-f]{3}|[0-9a-f]{6})$/i.test(value)) {
        if (value.length === 4) {
          return `#${value.slice(1).split("").map(part => part + part).join("")}`;
        }
        return value;
      }
      return fallback;
    }
    function graphRgba(raw, alpha = 1) {
      const hex = normalizeGraphHexColor(raw).slice(1);
      const r = Number.parseInt(hex.slice(0, 2), 16);
      const g = Number.parseInt(hex.slice(2, 4), 16);
      const b = Number.parseInt(hex.slice(4, 6), 16);
      return `rgba(${r}, ${g}, ${b}, ${Math.max(0, Math.min(1, Number(alpha) || 0))})`;
    }
    function stableFallbackMessage(label) {
      const prefix = text(label || "").trim();
      return `${prefix ? `${prefix}` : "当前回答"}已切换到稳定模式。`;
    }
    function summarizeRuntimeError(error) {
      const detail = text(error || "").trim();
      if (!detail) return "";
      if (detail === "legacy_fast_refresh") return "来源：旧记录快速升级";
      return "来源：稳定兜底";
    }
    const normalizeCompetitionLabel = (label, templateId = "") => {
      const raw = text(label || "").trim();
      const template = text(templateId || "").trim();
      if (raw === "math_modeling" || raw === "数学建模" || raw === "数学建模 / 数据建模赛事") return "世纪杯";
      if (!raw && (template === "century_cup" || template === "math_modeling")) return "世纪杯";
      return raw || template || "-";
    };

    function applyInlineMarkdown(raw) {
      return text(raw)
        .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noreferrer">$1</a>')
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/`([^`]+)`/g, "<code>$1</code>");
    }

    function splitMarkdownTableCells(line) {
      const raw = text(line || "").trim();
      if (!raw.includes("|")) return [];
      const core = raw.replace(/^\|/, "").replace(/\|$/, "");
      return core.split("|").map((cell) => text(cell || "").trim());
    }

    function isMarkdownTableSeparator(line) {
      const cells = splitMarkdownTableCells(line);
      if (!cells.length) return false;
      return cells.every((cell) => /^:?-{3,}:?$/.test(cell));
    }

    function isMarkdownTableRow(line) {
      const raw = text(line || "").trim();
      if (!raw || !raw.includes("|")) return false;
      const cells = splitMarkdownTableCells(raw);
      return cells.length >= 2 && cells.some((cell) => cell);
    }

    function parseMarkdownTableAlignments(separatorLine, width) {
      const cells = splitMarkdownTableCells(separatorLine);
      return Array.from({ length: Math.max(0, width) }, (_v, index) => {
        const cell = text(cells[index] || "").trim();
        if (/^:-{3,}:$/.test(cell)) return "center";
        if (/^-{3,}:$/.test(cell)) return "right";
        return "left";
      });
    }

    function renderMarkdownTable(headerLine, separatorLine, bodyLines) {
      const headers = splitMarkdownTableCells(headerLine);
      const rows = (Array.isArray(bodyLines) ? bodyLines : []).map((line) => splitMarkdownTableCells(line));
      if (!headers.length || !rows.length) return "";
      const width = headers.length;
      const aligns = parseMarkdownTableAlignments(separatorLine, width);
      const normalizeRow = (cells) => Array.from({ length: width }, (_v, index) => applyInlineMarkdown(text(cells[index] || "").trim()));
      const headHtml = `<tr>${normalizeRow(headers).map((cell, index) => `<th style="text-align:${aligns[index] || "left"};">${cell || "&nbsp;"}</th>`).join("")}</tr>`;
      const bodyHtml = rows.map((cells) => `<tr>${normalizeRow(cells).map((cell, index) => `<td style="text-align:${aligns[index] || "left"};">${cell || "&nbsp;"}</td>`).join("")}</tr>`).join("");
      return `<div class="md-table-wrap"><table><thead>${headHtml}</thead><tbody>${bodyHtml}</tbody></table></div>`;
    }

    function renderMarkdown(source) {
      const placeholders = [];
      let normalized = escapeHtml(source).replace(/\r\n?/g, "\n");
      normalized = normalized.replace(/```([\s\S]*?)```/g, (_m, code) => {
        const key = `@@CODE_${placeholders.length}@@`;
        placeholders.push(`<pre><code>${String(code).replace(/^\n+|\n+$/g, "")}</code></pre>`);
        return key;
      });
      const lines = normalized.split("\n");
      const html = [];
      let listType = "";
      const closeList = () => { if (listType) html.push(listType === "ol" ? "</ol>" : "</ul>"); listType = ""; };
      for (let index = 0; index < lines.length; index += 1) {
        const raw = lines[index];
        const trimmed = text(raw || "").trim();
        if (!trimmed) { closeList(); continue; }
        if (/^###\s+/.test(trimmed)) { closeList(); html.push(`<h3>${applyInlineMarkdown(escapeHtml(trimmed.replace(/^###\s+/, "")))}</h3>`); continue; }
        if (/^##\s+/.test(trimmed)) { closeList(); html.push(`<h2>${applyInlineMarkdown(escapeHtml(trimmed.replace(/^##\s+/, "")))}</h2>`); continue; }
        if (/^#\s+/.test(trimmed)) { closeList(); html.push(`<h1>${applyInlineMarkdown(escapeHtml(trimmed.replace(/^#\s+/, "")))}</h1>`); continue; }
        if (/^>\s+/.test(trimmed)) { closeList(); html.push(`<blockquote>${applyInlineMarkdown(escapeHtml(trimmed.replace(/^>\s+/, "")))}</blockquote>`); continue; }
        if (
          isMarkdownTableRow(trimmed)
          && index + 1 < lines.length
          && isMarkdownTableSeparator(lines[index + 1])
        ) {
          closeList();
          const bodyLines = [];
          const separatorLine = text(lines[index + 1] || "").trim();
          index += 2;
          while (index < lines.length) {
            const nextLine = text(lines[index] || "").trim();
            if (!nextLine || !isMarkdownTableRow(nextLine) || isMarkdownTableSeparator(nextLine)) break;
            bodyLines.push(nextLine);
            index += 1;
          }
          index -= 1;
          html.push(renderMarkdownTable(trimmed, separatorLine, bodyLines));
          continue;
        }
        if (/^\d+\.\s+/.test(trimmed)) { if (listType !== "ol") { closeList(); html.push("<ol>"); listType = "ol"; } html.push(`<li>${applyInlineMarkdown(escapeHtml(trimmed.replace(/^\d+\.\s+/, "")))}</li>`); continue; }
        if (/^[-*]\s+/.test(trimmed)) { if (listType !== "ul") { closeList(); html.push("<ul>"); listType = "ul"; } html.push(`<li>${applyInlineMarkdown(escapeHtml(trimmed.replace(/^[-*]\s+/, "")))}</li>`); continue; }
        closeList();
        html.push(`<p>${applyInlineMarkdown(escapeHtml(trimmed))}</p>`);
      }
      closeList();
      let rendered = html.join("") || `<p>${escapeHtml(source)}</p>`;
      placeholders.forEach((block, idx) => {
        rendered = rendered.replace(`@@CODE_${idx}@@`, block);
      });
      return rendered;
    }
    function formatBytes(value) {
      const size = Number(value || 0);
      if (!size) return "-";
      if (size < 1024) return `${size} B`;
      if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
      return `${(size / 1024 / 1024).toFixed(1)} MB`;
    }
    function canInlinePreview(fileName, mediaType) {
      const lower = text(fileName).toLowerCase();
      if ((mediaType || "").startsWith("image/")) return true;
      if ((mediaType || "").startsWith("text/")) return true;
      if ((mediaType || "").includes("pdf")) return true;
      return [".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".txt", ".md", ".csv", ".json", ".html"].some(ext => lower.endsWith(ext));
    }
    async function downloadArtifactFile(projectIdEnc, versionEnc, fileNameEnc) {
      const url = `/artifact_file/${projectIdEnc}/${versionEnc}?download=true`;
      try {
        const resp = await fetch(url);
        if (!resp.ok) {
          let message = `下载失败（HTTP ${resp.status}）`;
          try {
            const data = await resp.json();
            if (data && data.msg) message = String(data.msg);
          } catch (_e) {}
          throw new Error(message);
        }
        const blob = await resp.blob();
        const downloadName = decodeURIComponent(fileNameEnc || "artifact.bin");
        const a = document.createElement("a");
        const objectUrl = window.URL.createObjectURL(blob);
        a.href = objectUrl;
        a.download = downloadName;
        document.body.appendChild(a);
        a.click();
        a.remove();
        window.URL.revokeObjectURL(objectUrl);
      } catch (error) {
        window.alert(String(error && error.message ? error.message : "下载失败"));
      }
    }
    function clearArtifactPreviewUrl(targetId) {
      const box = $(targetId);
      if (!box) return;
      const prev = text(box.dataset.previewUrl || "").trim();
      if (prev) {
        try { window.URL.revokeObjectURL(prev); } catch (_e) {}
        delete box.dataset.previewUrl;
      }
    }
    function ensurePdfJs() {
      if (window.pdfjsLib && window.pdfjsLib.GlobalWorkerOptions) {
        window.pdfjsLib.GlobalWorkerOptions.workerSrc = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js";
        return true;
      }
      return false;
    }
    async function renderPdfPreview(targetId, buffer, fileName) {
      const box = $(targetId);
      if (!box) return;
      if (!ensurePdfJs()) {
        const objectUrl = window.URL.createObjectURL(new Blob([buffer], { type: "application/pdf" }));
        box.dataset.previewUrl = objectUrl;
        box.innerHTML = `<iframe class="file-frame" src="${objectUrl}" title="${escapeHtml(fileName || "PDF预览")}"></iframe>`;
        return;
      }
      const loadingTask = window.pdfjsLib.getDocument({ data: new Uint8Array(buffer) });
      const pdf = await loadingTask.promise;
      box.innerHTML = `
        <div class="pdf-preview-shell">
          <div class="muted" id="${targetId}PdfStatus">PDF 共 ${pdf.numPages} 页，正在渲染...</div>
          <div class="pdf-preview-pages" id="${targetId}PdfPages"></div>
        </div>
      `;
      const pagesBox = $(`${targetId}PdfPages`);
      const statusBox = $(`${targetId}PdfStatus`);
      const availableWidth = Math.max((box.clientWidth || 920) - 48, 520);
      for (let pageNo = 1; pageNo <= pdf.numPages; pageNo += 1) {
        if (statusBox) {
          statusBox.textContent = `PDF 共 ${pdf.numPages} 页，正在渲染第 ${pageNo} 页...`;
        }
        const page = await pdf.getPage(pageNo);
        const baseViewport = page.getViewport({ scale: 1 });
        const scale = Math.min(1.6, Math.max(0.9, availableWidth / Math.max(baseViewport.width, 1)));
        const viewport = page.getViewport({ scale });
        const outputScale = window.devicePixelRatio || 1;
        const canvas = document.createElement("canvas");
        canvas.className = "pdf-page-canvas";
        canvas.width = Math.floor(viewport.width * outputScale);
        canvas.height = Math.floor(viewport.height * outputScale);
        canvas.style.width = `${viewport.width}px`;
        canvas.style.height = `${viewport.height}px`;
        const ctx = canvas.getContext("2d");
        await page.render({
          canvasContext: ctx,
          viewport,
          transform: outputScale !== 1 ? [outputScale, 0, 0, outputScale, 0, 0] : null,
        }).promise;
        const card = document.createElement("div");
        card.className = "pdf-page-card";
        card.innerHTML = `<div class="pdf-page-label">第 ${pageNo} 页</div>`;
        card.appendChild(canvas);
        pagesBox.appendChild(card);
        if (pageNo % 2 === 0) {
          await new Promise((resolve) => window.setTimeout(resolve, 0));
        }
      }
      if (statusBox) {
        statusBox.textContent = `PDF 共 ${pdf.numPages} 页，已完成渲染。`;
      }
    }
    function resolvePreviewMimeType(fileName, mediaType) {
      const lower = text(fileName).toLowerCase();
      const rawType = text(mediaType).trim().toLowerCase();
      if (rawType && rawType !== "application/octet-stream") return rawType;
      if (lower.endsWith(".pdf")) return "application/pdf";
      if (lower.endsWith(".png")) return "image/png";
      if (lower.endsWith(".jpg") || lower.endsWith(".jpeg")) return "image/jpeg";
      if (lower.endsWith(".gif")) return "image/gif";
      if (lower.endsWith(".webp")) return "image/webp";
      if (lower.endsWith(".txt")) return "text/plain";
      if (lower.endsWith(".md")) return "text/markdown";
      if (lower.endsWith(".csv")) return "text/csv";
      if (lower.endsWith(".json")) return "application/json";
      if (lower.endsWith(".html")) return "text/html";
      return rawType || "application/octet-stream";
    }
    async function renderInlineArtifactPreview(targetId, projectId, version, fileName, mediaType) {
      const box = $(targetId);
      if (!box) return;
      clearArtifactPreviewUrl(targetId);
      box.innerHTML = `<div class="file-empty">正在加载文件预览...</div>`;
      const baseUrl = `/artifact_file/${encodeURIComponent(projectId)}/${encodeURIComponent(String(version))}`;
      const previewMime = resolvePreviewMimeType(fileName, mediaType);
      try {
        const resp = await fetch(baseUrl);
        if (!resp.ok) {
          let message = `预览失败（HTTP ${resp.status}）`;
          try {
            const data = await resp.json();
            if (data && data.msg) message = String(data.msg);
          } catch (_e) {}
          throw new Error(message);
        }
        if (previewMime.startsWith("text/") || previewMime === "application/json") {
          const rawText = await resp.text();
          box.innerHTML = `<pre class="file-empty" style="justify-content:flex-start;align-items:flex-start;overflow:auto;white-space:pre-wrap;text-align:left;background:#fff;">${escapeHtml(rawText || "文件内容为空")}</pre>`;
          return;
        }
        const buffer = await resp.arrayBuffer();
        if (previewMime === "application/pdf") {
          await renderPdfPreview(targetId, buffer, fileName);
          return;
        }
        const blob = new Blob([buffer], { type: previewMime });
        const objectUrl = window.URL.createObjectURL(blob);
        box.dataset.previewUrl = objectUrl;
        if (previewMime.startsWith("image/")) {
          box.innerHTML = `<div style="padding:12px;background:#fff;display:flex;justify-content:center;align-items:flex-start;overflow:auto;"><img src="${objectUrl}" alt="${escapeHtml(fileName || "图片预览")}" style="max-width:100%;height:auto;border-radius:8px;" /></div>`;
          return;
        }
        box.innerHTML = `<iframe class="file-frame" src="${objectUrl}" title="${escapeHtml(fileName || "原始文件预览")}"></iframe>`;
      } catch (error) {
        box.innerHTML = `<div class="file-empty">${escapeHtml(String(error && error.message ? error.message : "文件预览失败"))}<br/>请使用“下载原文件”查看。</div>`;
      }
    }
    function renderArtifactTextPreview(targetId, content, emptyMessage = "当前没有可预览内容。") {
      clearArtifactPreviewUrl(targetId);
      const box = $(targetId);
      if (!box) return;
      const rawText = text(content).trim();
      if (!rawText) {
        box.innerHTML = `<div class="file-empty">${escapeHtml(emptyMessage)}</div>`;
        return;
      }
      box.innerHTML = `<pre class="file-empty" style="justify-content:flex-start;align-items:flex-start;overflow:auto;white-space:pre-wrap;text-align:left;background:#fff;">${escapeHtml(rawText)}</pre>`;
    }
    async function api(path, method = "GET", payload = null) {
      const options = { method, headers: {} };
      let url = path;
      if (method === "GET" && payload && typeof payload === "object") {
        const q = new URLSearchParams(payload).toString();
        if (q) url += `?${q}`;
      } else if (payload != null) {
        options.headers["Content-Type"] = "application/json";
        options.body = JSON.stringify(payload);
      }
      const resp = await fetch(url, options);
      let body = {};
      try { body = await resp.json(); } catch (_e) {}
      return body;
    }
    function bindIfExists(id, eventName, handler, options = false) {
      const el = $(id);
      if (!el) return;
      el.addEventListener(eventName, handler, options);
    }
    function getTeacherUserIdFromQuery() {
      const params = new URLSearchParams(window.location.search || "");
      return text(params.get("teacher_user_id") || "").trim();
    }
    async function fetchTeacherSessionIdentity() {
      const res = await api("/web/session/me");
      if (res.code !== 200 || !res.data || !res.data.user) return null;
      const user = res.data.user || {};
      if (text(user.role || "").trim() !== "teacher") return null;
      const userId = text(user.user_id || "").trim();
      const userName = text(user.user_name || userId).trim();
      if (!userId) return null;
      return { userId, userName };
    }
    function currentTeacherUserId() {
      return text(state.teacherUserId || ((state.sessionUser || {}).userId) || getTeacherUserIdFromQuery() || "").trim();
    }
    function renderTeacherIdentityDock() {
      document.body.classList.remove("has-identity");
    }
    function cleanSharedRationale(raw) {
      const s = text(raw || "").replace(/\s+/g, " ").trim();
      if (!s) return "";
      let normalized = s
        .replace(/^当前得分[^；。]*[；。]\s*/i, "")
        .replace(/^得分[^；。]*[；。]\s*/i, "")
        .replace(/这说明当前判断直接对应到了项目文本中的具体表述。?/g, "")
        .replace(/证据[:：][\s\S]*$/i, "")
        .replace(/原文定位[:：][\s\S]*$/i, "")
        .replace(/主要缺口[:：][^；。]*/gi, "")
        .replace(/关联问题[:：][^；。]*/gi, "")
        .replace(/\s+/g, " ")
        .trim();
      normalized = normalized
        .split(/[；;]+/)
        .map(seg => seg.trim())
        .filter(seg => seg && !/页码|第\s*\d+\s*页/i.test(seg))
        .slice(0, 2)
        .join("；")
        .trim();
      return normalized;
    }

    function buildTeacherTooltipParagraph(detail = {}, reasonText = "") {
      const mainReason = cleanSharedRationale(reasonText || detail.rationale || "");
      if (mainReason) return mainReason;
      const missing = Array.isArray(detail.missing) ? detail.missing.map(v => text(v).trim()).filter(Boolean) : [];
      const trace = Array.isArray(detail.trace) ? detail.trace.map(v => text(v).trim()).filter(Boolean) : [];
      const traceLine = trace.find(v => !/^原文定位[:：]/.test(v)) || trace[0] || "";
      const fallback = [
        missing.length ? `当前最需要补充的是${missing.slice(0, 2).join("、")}` : "",
        traceLine ? `现有证据线索包括：${traceLine}` : "",
      ].filter(Boolean).join("。");
      return fallback || "该维度的评分依据已生成，可在逐维评分与证据追踪表中查看详细说明。";
    }

    function renderTeacherScopeSummary() {
      const overview = state.teacherScopeOverview && typeof state.teacherScopeOverview === "object"
        ? state.teacherScopeOverview
        : {};
      const managedClasses = Array.isArray(overview.managed_classes) ? overview.managed_classes : state.teacherManagedClasses;
      const studentCount = Number(overview.student_count || 0);
      const submissionCount = Number(overview.submission_count || 0);
      const projectCount = Number(overview.project_count || 0);
      const preview = Array.isArray(overview.students_preview) ? overview.students_preview : [];
      if (!managedClasses.length) {
        $("teacherScopeSummary").textContent = "概览：未配置班级";
        return;
      }
      const previewText = preview.length
        ? preview.slice(0, 2).map(item => text(item.student_name || item.student_id || "").trim()).filter(Boolean).join("、")
        : "暂无学生";
      $("teacherScopeSummary").textContent = `概览：学生 ${studentCount} 人，提交 ${submissionCount} 条，项目 ${projectCount} 个，成员 ${previewText}`;
    }
    async function loadTeacherProfile() {
      const teacherUserId = currentTeacherUserId();
      if (!teacherUserId) {
        window.location.href = "/teacher-workbench";
        return;
      }
      const res = await api("/teacher/profile", "GET", {
        actor_role: "teacher",
        actor_user_id: teacherUserId,
      });
      if (res.code !== 200 || !res.data) {
        state.teacherUserName = "";
        state.teacherManagedClasses = [];
        state.teacherScopeOverview = null;
        $("teacherIdentity").textContent = `教师：${teacherUserId}`;
        $("teacherScopeInfo").textContent = "班级：未配置";
        if ($("teacherWorkbenchBadge")) $("teacherWorkbenchBadge").textContent = `教师：${teacherUserId}`;
        renderTeacherIdentityDock();
        renderTeacherScopeSummary();
        setStatus("manageStatus", text(res.msg || "教师工号未配置"), "error");
        return;
      }
      state.teacherUserId = text(res.data.user_id || teacherUserId).trim();
      state.teacherUserName = text(res.data.user_name || state.teacherUserId).trim();
      state.teacherManagedClasses = Array.isArray(res.data.managed_classes) ? res.data.managed_classes : [];
      state.teacherScopeOverview = (res.data.scope_overview && typeof res.data.scope_overview === "object") ? res.data.scope_overview : null;
      $("teacherIdentity").textContent = `教师：${state.teacherUserName}（${state.teacherUserId}）`;
      $("teacherScopeInfo").textContent = `班级：${state.teacherManagedClasses.length ? state.teacherManagedClasses.join("、") : "未配置"}`;
      if ($("teacherWorkbenchBadge")) $("teacherWorkbenchBadge").textContent = `教师：${state.teacherUserName || state.teacherUserId}`;
      renderTeacherIdentityDock();
      renderTeacherScopeSummary();
      const currentMode = $("statsMode") ? text($("statsMode").value || "all") : "all";
      if (currentMode === "class" && !$("statsStudentKeyword").value && state.teacherManagedClasses.length === 1) {
        $("statsStudentKeyword").value = state.teacherManagedClasses[0];
      }
    }

    function renderCompetitionTemplateOptions(selected = "") {
      let current = text(selected || "").trim();
      if (current === "math_modeling") current = "century_cup";
      const rows = Array.isArray(state.competitionTemplates) ? state.competitionTemplates : [];
      const fallback = [
        { id: "internet_plus", name: "互联网+" },
        { id: "challenge_cup", name: "挑战杯" },
        { id: "innovation_entrepreneurship", name: "创新创业" },
        { id: "century_cup", name: "世纪杯" },
      ];
      const options = (rows.length ? rows : fallback).map(item => {
        const id = text(item.id || "").trim();
        const name = text(item.name || id).trim();
        return `<option value="${escapeHtml(id)}" ${id === current ? "selected" : ""}>${escapeHtml(name)}</option>`;
      }).join("");
      $("teacherCompetitionTemplate").innerHTML = options;
    }

    async function loadRubricConfig() {
      const res = await api("/rubric/config", "GET");
      if (res.code !== 200) {
        state.rubricDimensions = DEFAULT_DIMENSIONS.slice();
        renderCompetitionTemplateOptions("innovation_entrepreneurship");
        return;
      }
      const data = res.data || {};
      const dims = Array.isArray(data.dimensions) ? data.dimensions : [];
      state.rubricDimensions = dims.map(item => text((item || {}).name || "").trim()).filter(Boolean);
      state.competitionTemplates = Array.isArray(data.competition_templates) ? data.competition_templates : [];
      renderCompetitionTemplateOptions(text(data.default_competition_template || "innovation_entrepreneurship").trim());
    }
    function setStatus(id, msg, type = "") { const el = $(id); el.className = `status ${type}`.trim(); el.textContent = text(msg); }
    function boundaryStatusText(boundaryType) {
      const key = text(boundaryType || "").trim();
      if (key === "invalid_input") return { msg: "未检测到有效教学/评审问题，请补充具体场景", type: "error" };
      if (key === "off_topic") return { msg: "教师端问答已限制在双创教学与评审范围内", type: "error" };
      if (key === "emotional_distress") return { msg: "已切换为减压式最小步引导", type: "ok" };
      if (key === "safety_risk") return { msg: "已切换为安全优先提醒", type: "error" };
      return { msg: "", type: "" };
    }
    function renderRubricCellLines(value, fallback = "-") {
      const lines = Array.isArray(value)
        ? value.map(item => text(item || "").trim()).filter(Boolean)
        : text(value || "").split(/[；;\n]+/).map(item => text(item || "").trim()).filter(Boolean);
      if (!lines.length) return `<div class="muted">${escapeHtml(fallback)}</div>`;
      return lines.map(item => `<div>${escapeHtml(item)}</div>`).join("");
    }

    function compactRubricText(value, fallback = "-") {
      const lines = Array.isArray(value)
        ? value.map(item => text(item || "").trim()).filter(Boolean)
        : text(value || "").split(/[；;\n]+/).map(item => text(item || "").trim()).filter(Boolean);
      if (!lines.length) return fallback;
      return lines.slice(0, 2).join("；");
    }

    function compactRubricArray(value, fallback = "-") {
      const lines = Array.isArray(value)
        ? value.map(item => text(item || "").trim()).filter(Boolean)
        : text(value || "").split(/[；;\n]+/).map(item => text(item || "").trim()).filter(Boolean);
      return lines.length ? lines.slice(0, 2) : [fallback];
    }

    function normalizeTeacherRubricLine(value) {
      return text(value || "").replace(/\s+/g, " ").trim();
    }

    function quoteShort(value, maxLen = 15) {
      const s = normalizeTeacherRubricLine(value);
      if (!s) return "";
      const matched = s.match(/^(\[[^\]]+\])\s*(.*)$/);
      if (matched) {
        const prefix = text(matched[1] || "").trim();
        const body = text(matched[2] || "").trim();
        if (!body) return prefix;
        return `${prefix} ${body.slice(0, maxLen)}...`;
      }
      return s.length > maxLen ? `${s.slice(0, maxLen)}...` : s;
    }

    function cleanTeacherMissingLine(value) {
      return normalizeTeacherRubricLine(value)
        .replace(/；?\s*当前原文仅能定位到[:：][\s\S]*$/i, "")
        .replace(/；?\s*原文定位[:：][\s\S]*$/i, "")
        .trim();
    }

    function cleanTeacherTraceLine(value) {
      const normalized = normalizeTeacherRubricLine(value);
      if (!normalized) return "";
      if (/^原文定位[:：]/.test(normalized)) {
        return `原文定位：${quoteShort(normalized.replace(/^原文定位[:：]/, "").trim(), 15)}`;
      }
      if (/当前原文仅能定位到[:：]/.test(normalized)) {
        return `原文定位：${quoteShort(normalized.replace(/.*当前原文仅能定位到[:：]/, "").trim(), 15)}`;
      }
      return normalized;
    }

    function buildTeacherTableLines(value, mode = "plain", fallback = "-") {
      const raw = Array.isArray(value)
        ? value
        : text(value || "").split(/[；;\n]+/);
      const cleaned = raw
        .map(item => mode === "missing" ? cleanTeacherMissingLine(item) : mode === "trace" ? cleanTeacherTraceLine(item) : normalizeTeacherRubricLine(item))
        .filter(Boolean);
      const seen = new Set();
      const lines = [];
      cleaned.forEach(item => {
        const key = item.toLowerCase();
        if (seen.has(key)) return;
        seen.add(key);
        lines.push(item);
      });
      return lines.length ? lines.slice(0, 2) : [fallback];
    }

    function renderTeacherRubricLines(value, fallback = "-") {
      const lines = Array.isArray(value)
        ? value.map(item => text(item || "").trim()).filter(Boolean)
        : text(value || "").split(/[；;\n]+/).map(item => text(item || "").trim()).filter(Boolean);
      if (!lines.length) return `<div class="muted">${escapeHtml(fallback)}</div>`;
      return `<div class="rubric-lines">${lines.slice(0, 2).map(item => `<div>${escapeHtml(item)}</div>`).join("")}</div>`;
    }

    function renderTeacherRevisionSuggestions(dimDetails) {
      const rows = (Array.isArray(dimDetails) ? dimDetails : [])
        .map(item => ({
          name: text((item || {}).name || "").trim(),
          score: Number((item || {}).display_score_10 || (item || {}).score || 0),
          fix24: text((item || {}).display_fix_24h || (item || {}).fix_24h || (item || {}).minimal_fix_24h || "").trim(),
          fix72: text((item || {}).display_fix_72h || (item || {}).fix_72h || (item || {}).minimal_fix_72h || "").trim(),
        }))
        .filter(item => item.name)
        .sort((a, b) => a.score - b.score)
        .slice(0, 3);
      if (!rows.length) return `<div class="muted">暂无修改建议</div>`;
      return `
        <div class="summary-stack">
          ${rows.map(item => `
            <div class="summary-item">
              <div><strong>${escapeHtml(item.name)}</strong> <span class="muted">当前 ${escapeHtml(item.score.toFixed(2))}/10</span></div>
              <div style="margin-top:6px;"><strong>优先修订：</strong>${escapeHtml(compactRubricText(item.fix24 || item.fix72 || "-", "-"))}</div>
              <div class="muted">增强方向：${escapeHtml(compactRubricText(item.fix72 || item.fix24 || "-", "-"))}</div>
            </div>
          `).join("")}
        </div>
      `;
    }

    function renderTeacherInstructorNotes(teacherFeedback) {
      const feedback = (teacherFeedback && typeof teacherFeedback === "object") ? teacherFeedback : {};
      const content = text(feedback.feedback_content || "").trim();
      if (!content) {
        return `<div class="summary-item warn"><strong>尚未填写教师复核备注</strong><div class="muted">可在“教师反馈与评分调整”页签中提交最终复核意见，系统会同步回写学生端。</div></div>`;
      }
      return `
        <div class="summary-item">
          <div><strong>最近一次复核</strong></div>
          <div class="muted">时间：${escapeHtml(text(feedback.feedback_time || "-"))}；最终分：${escapeHtml(text(feedback.final_score || feedback.adjusted_total_100 || "-"))}</div>
          <div style="margin-top:6px;" class="markdown-body">${renderMarkdown(content)}</div>
        </div>
      `;
    }

    function renderTeacherScoreBreakdown(item) {
      return "";
    }

    function adjustTeacherReasoningGraphZoom(containerId, delta = 0) {
      const node = $(containerId);
      if (!node) return;
      const current = Number(node.dataset.zoom || 0.88);
      const next = Math.min(1.9, Math.max(0.5, current + Number(delta || 0)));
      node.dataset.zoom = String(next);
      if (state && state.activeRecord) {
        renderTeacherReasoningGraph(containerId, (((state.activeRecord || {}).system_output || {}).hypergraph_view || {}));
      }
    }

    function resetTeacherReasoningGraphZoom(containerId) {
      const node = $(containerId);
      if (!node) return;
      node.dataset.zoom = "0.88";
      node.dataset.panX = "0";
      node.dataset.panY = "0";
      if (state && state.activeRecord) {
        renderTeacherReasoningGraph(containerId, (((state.activeRecord || {}).system_output || {}).hypergraph_view || {}));
      }
    }

    function clampTeacherReasoningGraphPan(root, panX, panY) {
      const stage = root.querySelector(".reasoning-visual-stage");
      if (!stage) return { panX, panY };
      const zoom = Number(root.dataset.zoom || 0.88) || 0.88;
      const baseWidth = Number(root.dataset.baseWidth || 1180) || 1180;
      const baseHeight = Number(root.dataset.baseHeight || 560) || 560;
      const viewportWidth = Number(stage.clientWidth || 0) || 0;
      const viewportHeight = Number(stage.clientHeight || 0) || 0;
      const contentWidth = baseWidth * zoom;
      const contentHeight = baseHeight * zoom;

      let nextX = Number(panX || 0);
      let nextY = Number(panY || 0);

      if (contentWidth <= viewportWidth) {
        nextX = (viewportWidth - contentWidth) / 2;
      } else {
        const minX = viewportWidth - contentWidth - 24;
        const maxX = 24;
        nextX = Math.min(maxX, Math.max(minX, nextX));
      }

      if (contentHeight <= viewportHeight) {
        nextY = (viewportHeight - contentHeight) / 2;
      } else {
        const minY = viewportHeight - contentHeight - 24;
        const maxY = 24;
        nextY = Math.min(maxY, Math.max(minY, nextY));
      }

      return { panX: nextX, panY: nextY };
    }

    function applyTeacherReasoningGraphTransform(containerId) {
      const root = $(containerId);
      if (!root) return;
      const stage = root.querySelector(".reasoning-visual-stage");
      const svg = stage ? stage.querySelector("svg") : null;
      if (!stage || !svg) return;
      const zoom = Number(root.dataset.zoom || 0.88) || 0.88;
      const currentX = Number(root.dataset.panX || 0) || 0;
      const currentY = Number(root.dataset.panY || 0) || 0;
      const clamped = clampTeacherReasoningGraphPan(root, currentX, currentY);
      root.dataset.panX = String(clamped.panX);
      root.dataset.panY = String(clamped.panY);
      svg.style.transformOrigin = "top left";
      svg.style.transform = `translate(${clamped.panX}px, ${clamped.panY}px) scale(${zoom})`;
    }

    function bindTeacherReasoningGraphPan(containerId) {
      const root = $(containerId);
      if (!root) return;
      const stage = root.querySelector(".reasoning-visual-stage");
      if (!stage) return;
      const svg = stage.querySelector("svg");
      if (!svg) return;
      const scrollHost = stage.closest(".tab-content");

      let dragging = false;
      let startX = 0;
      let startY = 0;
      let basePanX = 0;
      let basePanY = 0;
      let activePointerId = null;

      const stopDrag = () => {
        dragging = false;
        activePointerId = null;
        stage.classList.remove("dragging");
      };

      stage.addEventListener("pointerdown", (event) => {
        if (event.button !== 0) return;
        dragging = true;
        activePointerId = event.pointerId;
        startX = event.clientX;
        startY = event.clientY;
        basePanX = Number(root.dataset.panX || 0) || 0;
        basePanY = Number(root.dataset.panY || 0) || 0;
        stage.classList.add("dragging");
        try { stage.setPointerCapture(event.pointerId); } catch (_e) {}
        event.preventDefault();
      });

      stage.addEventListener("pointermove", (event) => {
        if (!dragging) return;
        if (activePointerId !== null && event.pointerId !== activePointerId) return;
        const deltaX = event.clientX - startX;
        const deltaY = event.clientY - startY;
        root.dataset.panX = String(basePanX + deltaX);
        root.dataset.panY = String(basePanY + deltaY);
        applyTeacherReasoningGraphTransform(containerId);
        event.preventDefault();
      });

      stage.addEventListener("pointerup", stopDrag);
      stage.addEventListener("pointercancel", stopDrag);
      stage.addEventListener("dragstart", (event) => event.preventDefault());
      stage.addEventListener("wheel", (event) => {
        if (dragging) return;
        if (!scrollHost) return;
        if (Math.abs(event.deltaY) >= Math.abs(event.deltaX)) {
          scrollHost.scrollTop += event.deltaY;
          event.preventDefault();
        }
      }, { passive: false });
      applyTeacherReasoningGraphTransform(containerId);
    }

    function applyTeacherReasoningGraphFocus(containerId, edgeName) {
      const root = $(containerId);
      if (!root) return;
      const activeEdge = text(edgeName).trim();
      root.dataset.activeEdge = activeEdge;
      root.querySelectorAll(".reasoning-edge-card[data-edge-name]").forEach(card => {
        const match = text(card.dataset.edgeName).trim() === activeEdge;
        const color = text(card.dataset.edgeColor).trim() || "#2f4b7c";
        card.classList.toggle("is-focused", Boolean(activeEdge) && match);
        card.classList.toggle("is-muted", Boolean(activeEdge) && !match);
        card.style.borderColor = (activeEdge && match) ? graphRgba(color, 0.38) : "";
        card.style.background = (activeEdge && match) ? `linear-gradient(180deg, ${graphRgba(color, 0.14)} 0%, rgba(255,255,255,0.98) 100%)` : "";
      });
      root.querySelectorAll(".reasoning-edge-card[data-edge-color] .reasoning-edge-icon").forEach(icon => {
        const card = icon.closest(".reasoning-edge-card");
        if (!card) return;
        const match = text(card.dataset.edgeName).trim() === activeEdge;
        const color = text(card.dataset.edgeColor).trim() || "#2f4b7c";
        icon.style.background = color;
        icon.style.boxShadow = (activeEdge && match) ? `0 0 0 4px ${graphRgba(color, 0.15)}` : `0 0 0 3px ${graphRgba(color, 0.08)}`;
      });
      root.querySelectorAll(".reasoning-cluster-halo[data-edge-name]").forEach(shape => {
        const match = text(shape.dataset.edgeName).trim() === activeEdge;
        shape.style.opacity = (activeEdge && match) ? "1" : "0";
      });
      root.querySelectorAll(".reasoning-graph-edge[data-edge-name]").forEach(line => {
        const match = text(line.dataset.edgeName).trim() === activeEdge;
        line.style.opacity = activeEdge ? (match ? "1" : "0.16") : "1";
      });
      root.querySelectorAll(".reasoning-hyperedge-node[data-edge-name]").forEach(box => {
        const match = text(box.dataset.edgeName).trim() === activeEdge;
        const color = text(box.dataset.edgeColor).trim() || "#2f4b7c";
        box.style.fill = (activeEdge && match) ? color : "#2f4b7c";
        box.style.stroke = (activeEdge && match) ? graphRgba(color, 0.28) : "#ffffff";
        box.style.strokeWidth = (activeEdge && match) ? "2.8" : "1.6";
        box.style.opacity = activeEdge ? (match ? "1" : "0.52") : "1";
      });
    }

    function bindTeacherReasoningGraphFocus(containerId) {
      const root = $(containerId);
      if (!root) return;
      const setTransientFocus = (edgeName) => {
        if (text(root.dataset.pinnedEdge || "").trim()) return;
        applyTeacherReasoningGraphFocus(containerId, edgeName);
      };
      const togglePinnedFocus = (edgeName) => {
        const target = text(edgeName).trim();
        const current = text(root.dataset.pinnedEdge || "").trim();
        root.dataset.pinnedEdge = current === target ? "" : target;
        applyTeacherReasoningGraphFocus(containerId, root.dataset.pinnedEdge || "");
      };
      root.querySelectorAll(".reasoning-edge-card[data-edge-name], .reasoning-hyperedge-hit[data-edge-name]").forEach(target => {
        const edgeName = text(target.dataset.edgeName).trim();
        if (!edgeName) return;
        target.addEventListener("mouseenter", () => setTransientFocus(edgeName));
        target.addEventListener("mouseleave", () => setTransientFocus(""));
        target.addEventListener("click", (event) => {
          event.preventDefault();
          event.stopPropagation();
          togglePinnedFocus(edgeName);
        });
      });
    }

    function renderTeacherReasoningStats(view, trace) {
      const stats = (trace && typeof trace.stats === "object") ? trace.stats : {};
      $("teacherReasoningPresent").textContent = String(Number(stats.present_nodes || 0));
      $("teacherReasoningMissing").textContent = String(Number(stats.missing_nodes || 0));
      $("teacherReasoningBroken").textContent = String(Number(stats.broken_hyperedges || 0));
      $("teacherReasoningRules").textContent = String(Number(stats.issue_count || 0));
    }

    function renderTeacherReasoningRuleChain(view) {
      const rows = Array.isArray((view || {}).issue_links) ? view.issue_links : [];
      const closureMap = new Map(
        (Array.isArray((view || {}).closure) ? view.closure : [])
          .filter(item => item && typeof item === "object")
          .map(item => [text(item.hyperedge_type || "").trim(), item])
      );
      if (!rows.length) return `<div class="muted">暂无规则触发链数据</div>`;
      return rows.map(item => {
        const edgeName = text((item || {}).hyperedge_type || "").trim();
        const closure = closureMap.get(edgeName) || {};
        const missing = Array.isArray(closure.missing_nodes) ? closure.missing_nodes.map(v => text(v).trim()).filter(Boolean) : [];
        const severity = text((item || {}).severity || "").trim() || "中";
        const anchor = text((item || {}).problem_anchor || "").trim();
        return `
          <div class="reasoning-card">
            <div class="reasoning-card-head">
              <div class="reasoning-card-title">${escapeHtml(`${text(item.rule_id || "").trim()} ${text(item.name || "").trim()}`.trim() || "规则命中")}</div>
              <span class="reasoning-chip ${/高/.test(severity) ? "alert" : ""}">${escapeHtml(`严重度 ${severity}`)}</span>
            </div>
            <div class="reasoning-log-summary">规则落点：${escapeHtml(edgeName || "未映射超边")}</div>
            <div class="reasoning-log-summary">当前缺失节点：${escapeHtml(missing.join("、") || "无")}</div>
            <div class="reasoning-log-summary">定位依据：${escapeHtml(anchor ? quoteShort(anchor, 56) : "暂无定位依据")}</div>
          </div>
        `;
      }).join("");
    }

    function renderTeacherReasoningGraph(containerId, view) {
      const node = $(containerId);
      if (!node) return;
      const graph = (view && typeof view === "object") ? view : {};
      const nodes = Array.isArray(graph.nodes) ? graph.nodes : [];
      const edges = Array.isArray(graph.edges) ? graph.edges : [];
      const legendMap = (graph.legend && typeof graph.legend === "object") ? graph.legend : {};
      if (!nodes.length) {
        node.innerHTML = `<div class="file-empty">暂无图谱数据</div>`;
        return;
      }

      const cleanNodes = nodes.filter(item => item && typeof item === "object");
      const nodeMap = new Map(cleanNodes.map(item => [String(item.id || ""), item]));
      const hyperedges = cleanNodes.filter(item => text(item.kind || "").trim() === "hyperedge");
      const zoom = Math.min(1.9, Math.max(0.5, Number(node.dataset.zoom || 0.88)));
      node.dataset.zoom = String(zoom);
      const closureMap = new Map(
        (Array.isArray(graph.closure) ? graph.closure : [])
          .filter(item => item && typeof item === "object")
          .map(item => [text(item.hyperedge_type || "").trim(), item])
      );
      const edgeNodeMap = new Map();
      const edgeMemberMap = new Map();
      const edgeColorMap = (legendMap.hyperedge_color && typeof legendMap.hyperedge_color === "object") ? legendMap.hyperedge_color : {};

      edges.forEach(edge => {
        const source = text((edge || {}).source || "").trim();
        const target = text((edge || {}).target || "").trim();
        if (!source.startsWith("edge::")) return;
        const edgeName = source.replace(/^edge::/, "");
        const nodeInfo = nodeMap.get(target);
        if (!nodeInfo) return;
        if (!edgeNodeMap.has(edgeName)) edgeNodeMap.set(edgeName, []);
        if (!edgeMemberMap.has(edgeName)) edgeMemberMap.set(edgeName, []);
        edgeNodeMap.get(edgeName).push({
          label: text(nodeInfo.node_name || nodeInfo.label || "").trim() || "未命名节点",
          status: text((edge || {}).status || nodeInfo.status || "").trim() === "missing" ? "missing" : "present",
          abnormal: Boolean(nodeInfo.abnormal),
        });
        edgeMemberMap.get(edgeName).push(nodeInfo);
      });

      const width = 1180;
      const height = 560;
      const padX = 88;
      const padY = 76;
      const xs = cleanNodes.map(item => Number(item.x || 0));
      const ys = cleanNodes.map(item => Number(item.y || 0));
      const minX = Math.min(...xs, -5);
      const maxX = Math.max(...xs, 5);
      const minY = Math.min(...ys, -5);
      const maxY = Math.max(...ys, 5);
      const spanX = Math.max(1, maxX - minX);
      const spanY = Math.max(1, maxY - minY);
      const toSvgX = (value) => padX + ((Number(value || 0) - minX) / spanX) * (width - padX * 2);
      const toSvgY = (value) => height - padY - ((Number(value || 0) - minY) / spanY) * (height - padY * 2);

      function compactGraphLabel(label, size = 4) {
        const raw = text(label).trim().replace(/超边$/g, "");
        if (!raw) return [];
        const chars = Array.from(raw);
        const lines = [];
        for (let i = 0; i < chars.length; i += size) {
          lines.push(chars.slice(i, i + size).join(""));
        }
        return lines;
      }

      function getEdgeColor(edgeName) {
        const direct = edgeColorMap[edgeName];
        const nodeColor = hyperedges.find(item => text(item.label || item.edge_type || "").trim() === edgeName)?.color;
        return normalizeGraphHexColor(direct || nodeColor, "#2f4b7c");
      }

      function buildCapsulePath(minRectX, minRectY, maxRectX, maxRectY) {
        const left = Math.min(minRectX, maxRectX);
        const right = Math.max(minRectX, maxRectX);
        const top = Math.min(minRectY, maxRectY);
        const bottom = Math.max(minRectY, maxRectY);
        const radiusX = Math.min(40, Math.max(24, (right - left) * 0.18));
        const radiusY = Math.min(34, Math.max(18, (bottom - top) * 0.24));
        return [
          `M ${(left + radiusX).toFixed(2)} ${top.toFixed(2)}`,
          `C ${(left + radiusX * 0.28).toFixed(2)} ${top.toFixed(2)}, ${left.toFixed(2)} ${(top + radiusY * 0.36).toFixed(2)}, ${left.toFixed(2)} ${(top + radiusY).toFixed(2)}`,
          `L ${left.toFixed(2)} ${(bottom - radiusY).toFixed(2)}`,
          `C ${left.toFixed(2)} ${(bottom - radiusY * 0.36).toFixed(2)}, ${(left + radiusX * 0.28).toFixed(2)} ${bottom.toFixed(2)}, ${(left + radiusX).toFixed(2)} ${bottom.toFixed(2)}`,
          `L ${(right - radiusX).toFixed(2)} ${bottom.toFixed(2)}`,
          `C ${(right - radiusX * 0.28).toFixed(2)} ${bottom.toFixed(2)}, ${right.toFixed(2)} ${(bottom - radiusY * 0.36).toFixed(2)}, ${right.toFixed(2)} ${(bottom - radiusY).toFixed(2)}`,
          `L ${right.toFixed(2)} ${(top + radiusY).toFixed(2)}`,
          `C ${right.toFixed(2)} ${(top + radiusY * 0.36).toFixed(2)}, ${(right - radiusX * 0.28).toFixed(2)} ${top.toFixed(2)}, ${(right - radiusX).toFixed(2)} ${top.toFixed(2)}`,
          "Z"
        ].join(" ");
      }

      const edgeSvg = edges.map(edge => {
        const src = nodeMap.get(String((edge || {}).source || ""));
        const tgt = nodeMap.get(String((edge || {}).target || ""));
        if (!src || !tgt) return "";
        const missing = text((edge || {}).status || "").trim() === "missing";
        const edgeName = text((edge || {}).edge_type || text(src.edge_type || src.label || "").trim()).trim();
        return `<line class="reasoning-graph-edge" data-edge-name="${escapeHtml(edgeName)}" x1="${toSvgX(src.x).toFixed(2)}" y1="${toSvgY(src.y).toFixed(2)}" x2="${toSvgX(tgt.x).toFixed(2)}" y2="${toSvgY(tgt.y).toFixed(2)}" stroke="${missing ? "#cbd5e1" : "#9ecae1"}" stroke-width="${missing ? "1.8" : "2.2"}" ${missing ? `stroke-dasharray="6 6"` : ""} />`;
      }).join("");

      const clusterSvg = hyperedges.map(edgeNode => {
        const edgeName = text(edgeNode.label || edgeNode.edge_type || "").trim();
        const memberNodes = [edgeNode].concat(edgeMemberMap.get(edgeName) || []);
        if (!memberNodes.length) return "";
        const pointXs = memberNodes.map(item => toSvgX(item.x));
        const pointYs = memberNodes.map(item => toSvgY(item.y));
        const color = getEdgeColor(edgeName);
        const minRectX = Math.max(12, Math.min(...pointXs) - 54);
        const maxRectX = Math.min(width - 12, Math.max(...pointXs) + 54);
        const minRectY = Math.max(12, Math.min(...pointYs) - 48);
        const maxRectY = Math.min(height - 12, Math.max(...pointYs) + 52);
        const capsulePath = buildCapsulePath(minRectX, minRectY, maxRectX, maxRectY);
        return `
          <path
            class="reasoning-cluster-halo"
            data-edge-name="${escapeHtml(edgeName)}"
            d="${capsulePath}"
            fill="${graphRgba(color, 0.11)}"
            stroke="${graphRgba(color, 0.32)}"
            stroke-width="1.4"
            stroke-dasharray="8 8"
            opacity="0"
            pointer-events="none"
          ></path>
        `;
      }).join("");

      const nodeSvg = cleanNodes.map(item => {
        const kind = text(item.kind || "").trim();
        const x = toSvgX(item.x).toFixed(2);
        const y = toSvgY(item.y).toFixed(2);
        const label = text(item.label || item.node_name || "").trim() || "未命名节点";
        const edgeTypes = Array.isArray(item.edge_types) ? item.edge_types.map(v => text(v).trim()).filter(Boolean) : [];
        const hoverText = [
          label,
          kind === "hyperedge" ? `闭环状态：${text(item.status || "").trim() || "unknown"}` : `状态：${text(item.status || "").trim() === "missing" ? "缺失" : "已识别"}`,
          edgeTypes.length ? `关联超边：${edgeTypes.join("、")}` : "",
        ].filter(Boolean).join(" | ");

        if (kind === "hyperedge") {
          const edgeName = text(item.edge_type || item.label || "").trim();
          const edgeColor = getEdgeColor(edgeName);
          const lines = compactGraphLabel(label, 4);
          const textSvg = lines.map((line, index) => (
            `<tspan x="${x}" dy="${index === 0 ? "0" : "14"}">${escapeHtml(line)}</tspan>`
          )).join("");
          return `
            <g class="reasoning-hyperedge-hit" data-edge-name="${escapeHtml(edgeName)}" style="cursor:pointer;">
              <rect class="reasoning-hyperedge-node" data-edge-name="${escapeHtml(edgeName)}" data-edge-color="${escapeHtml(edgeColor)}" x="${(Number(x) - 18).toFixed(2)}" y="${(Number(y) - 18).toFixed(2)}" width="36" height="36" rx="8" fill="${escapeHtml(edgeColor)}" stroke="#ffffff" stroke-width="1.6"></rect>
              <text x="${x}" y="${(Number(y) - 30).toFixed(2)}" text-anchor="middle" font-size="13" font-weight="700" fill="#0f172a">${textSvg}</text>
              <title>${escapeHtml(hoverText)}</title>
            </g>
          `;
        }

        const fill = item.abnormal ? "#d62728" : (text(item.status || "").trim() === "missing" ? "#bdbdbd" : "#1f77b4");
        const radius = item.abnormal ? 9.5 : 7.5;
        return `
          <g>
            <circle cx="${x}" cy="${y}" r="${radius}" fill="${fill}" stroke="#ffffff" stroke-width="1.4"></circle>
            <title>${escapeHtml(hoverText)}</title>
          </g>
        `;
      }).join("");

      const cards = hyperedges.map(edgeNode => {
        const edgeName = text(edgeNode.label || edgeNode.edge_type || "").trim();
        const edgeColor = getEdgeColor(edgeName);
        const closure = closureMap.get(edgeName) || {};
        const edgeStatus = text(closure.status || edgeNode.status || "").trim();
        const isClosed = edgeStatus === "closed";
        const ruleList = Array.isArray(closure.rules) ? closure.rules.map(v => text(v).trim()).filter(Boolean) : [];
        const nodeRows = (edgeNodeMap.get(edgeName) || []).sort((a, b) => {
          const rank = (row) => row.abnormal ? 0 : (row.status === "missing" ? 1 : 2);
          return rank(a) - rank(b);
        });
        const nodeCloud = nodeRows.length
          ? nodeRows.map(row => `<span class="reasoning-node-pill ${row.abnormal ? "abnormal" : (row.status === "missing" ? "missing" : "")}">${escapeHtml(row.label)}</span>`).join("")
          : `<span class="muted">暂无节点</span>`;
        const meta = [
          `闭环状态：${isClosed ? "已闭环" : "存在断裂"}`,
          ruleList.length ? `关联规则：${ruleList.join("、")}` : "",
        ].filter(Boolean).join("<br/>");
        return `
          <div class="reasoning-edge-card" data-edge-name="${escapeHtml(edgeName)}" data-edge-color="${escapeHtml(edgeColor)}" tabindex="0">
            <div class="reasoning-edge-head">
              <div class="reasoning-edge-title">
                <span class="reasoning-edge-icon" style="background:${escapeHtml(edgeColor)};box-shadow:0 0 0 3px ${escapeHtml(graphRgba(edgeColor, 0.08))};"></span>
                <div class="reasoning-edge-name">${escapeHtml(edgeName || "未命名超边")}</div>
              </div>
              <span class="reasoning-chip ${isClosed ? "ok" : "alert"}">${isClosed ? "已闭环" : "存在断裂"}</span>
            </div>
            <div class="reasoning-node-cloud">${nodeCloud}</div>
            <div class="reasoning-edge-meta">${meta || "暂无补充说明"}</div>
          </div>
        `;
      }).join("");

      const svgWidthPx = Math.round(width * zoom);
      const svgHeightPx = Math.round(height * zoom);
      node.innerHTML = `
        <div class="reasoning-graph-inner">
          <div class="reasoning-visual-toolbar">
            <div class="reasoning-visual-title">图形视图</div>
            <div class="reasoning-zoom-controls">
              <button type="button" class="reasoning-zoom-btn" onclick="adjustTeacherReasoningGraphZoom('${containerId}', -0.12)">-</button>
              <span class="reasoning-zoom-label">${Math.round(zoom * 100)}%</span>
              <button type="button" class="reasoning-zoom-btn" onclick="adjustTeacherReasoningGraphZoom('${containerId}', 0.12)">+</button>
              <button type="button" class="reasoning-zoom-btn" onclick="resetTeacherReasoningGraphZoom('${containerId}')">重置</button>
            </div>
          </div>
          <div class="reasoning-graph-legend">
            <span class="reasoning-legend-item"><span class="reasoning-legend-square"></span>超边</span>
            <span class="reasoning-legend-item"><span class="reasoning-legend-dot" style="background:#1f77b4;"></span>已识别节点</span>
            <span class="reasoning-legend-item"><span class="reasoning-legend-dot" style="background:#bdbdbd;"></span>缺失节点</span>
            <span class="reasoning-legend-item"><span class="reasoning-legend-dot" style="background:#d62728;"></span>异常节点</span>
          </div>
          <div class="reasoning-visual-stage">
            <svg viewBox="0 0 ${width} ${height}" width="${svgWidthPx}" height="${svgHeightPx}" role="img" aria-label="教师端推理图形视图" style="display:block;width:${svgWidthPx}px;height:${svgHeightPx}px;background:#fff;">
              <rect x="0" y="0" width="${width}" height="${height}" fill="#ffffff"></rect>
              <g>${clusterSvg}</g>
              <g>${edgeSvg}</g>
              <g>${nodeSvg}</g>
            </svg>
          </div>
          <div class="reasoning-map">${cards || `<div class="file-empty">暂无图谱数据</div>`}</div>
          <div class="reasoning-graph-note">悬浮可预览，点击卡片或超边可锁定高亮；放大后可直接按住图内拖动查看局部区域。</div>
        </div>
      `;
      node.dataset.baseWidth = String(width);
      node.dataset.baseHeight = String(height);
      if (!node.dataset.panX) node.dataset.panX = "0";
      if (!node.dataset.panY) node.dataset.panY = "0";
      bindTeacherReasoningGraphPan(containerId);
      bindTeacherReasoningGraphFocus(containerId);
      applyTeacherReasoningGraphFocus(containerId, node.dataset.pinnedEdge || "");
    }

    function renderTeacherReasoningTab(record) {
      const output = ((record || {}).system_output || {});
      const view = (output.hypergraph_view && typeof output.hypergraph_view === "object") ? output.hypergraph_view : {};
      const trace = (output.diagnostic_trace && typeof output.diagnostic_trace === "object") ? output.diagnostic_trace : {};
      renderTeacherReasoningStats(view, trace);
      $("teacherReasoningRuleChains").innerHTML = renderTeacherReasoningRuleChain(view);
      renderTeacherReasoningGraph("teacherReasoningGraph", view);
    }

    function renderTeacherRationaleCell(item) {
      const detail = {
        rationale: text((item || {}).display_rationale || (item || {}).llm_reason || "").trim(),
        missing: Array.isArray((item || {}).display_missing_evidence) ? item.display_missing_evidence : (Array.isArray((item || {}).missing_evidence) ? item.missing_evidence : []),
        trace: Array.isArray((item || {}).display_evidence_trace) ? item.display_evidence_trace : (Array.isArray((item || {}).evidence_trace) ? item.evidence_trace : []),
      };
      const content = buildTeacherTooltipParagraph(detail, detail.rationale);
      return `<div style="white-space:normal;line-height:1.7;">${escapeHtml(content || "-")}</div>${renderTeacherScoreBreakdown(item)}`;
    }

    function renderRubricTableHtml(dimDetails) {
      const rows = Array.isArray(dimDetails) ? dimDetails : [];
      if (!rows.length) return `<div class="muted">暂无逐项评分数据</div>`;
      return `
        <div class="rubric-table-wrap">
        <table class="table">
          <thead>
            <tr>
              <th class="rubric-col-dim">维度</th>
              <th class="rubric-col-weight">权重</th>
              <th class="rubric-col-score">当前得分 /10</th>
              <th class="rubric-col-rationale">评分依据</th>
              <th class="rubric-col-missing">缺失证据</th>
              <th class="rubric-col-trace">证据定位</th>
            </tr>
          </thead>
          <tbody>
            ${rows.map(item => {
              const score10 = Number(item.display_score_10 || item.score || 0);
              const lowScoreStyle = score10 <= 6 ? ` style="background:#fbfdff;"` : "";
              const scoreClass = score10 <= 6 ? "score-pill low" : "score-pill";
              return `
                <tr${lowScoreStyle}>
                  <td><strong>${escapeHtml(text(item.name || "-"))}</strong></td>
                  <td>${escapeHtml(Number(item.weight_percent || (Number(item.weight || 0) * 100)).toFixed(2))}%</td>
                  <td><span class="${scoreClass}">${escapeHtml(score10.toFixed(2))}</span></td>
                  <td>${renderTeacherRationaleCell(item)}</td>
                  <td>${renderTeacherRubricLines(buildTeacherTableLines(item.display_missing_evidence || item.missing_evidence, "missing", "-"), "-")}</td>
                  <td>${renderTeacherRubricLines(buildTeacherTableLines(item.display_evidence_trace || item.evidence_trace || item.evidence_trace_text, "trace", "-"), "-")}</td>
                </tr>
              `;
            }).join("")}
          </tbody>
        </table>
        </div>
      `;
    }

    function renderAnalysisRuntimeStatus(runtime) {
      const data = (runtime && typeof runtime === "object") ? runtime : {};
      const system = (data.system_llm && typeof data.system_llm === "object") ? data.system_llm : {};
      const components = Array.isArray(data.components) ? data.components : [];
      const pills = [];
      if (text(data.overall_label || "").trim()) {
        pills.push(`<span class="runtime-pill ${escapeHtml(text(data.overall_mode || ""))}">${escapeHtml(text(data.overall_label || ""))}</span>`);
      }
      if (system.configured) {
        const systemMode = system.reachable === true ? "llm" : system.reachable === false ? "fallback" : "mixed";
        pills.push(`<span class="runtime-pill ${systemMode}">系统 LLM：已配置${text(system.model || "").trim() ? ` / ${escapeHtml(text(system.model))}` : ""}</span>`);
      } else {
        pills.push(`<span class="runtime-pill fallback">系统 LLM：未配置</span>`);
      }
      const rows = components.map(item => {
        const error = text(item.error || "").trim();
        return `
          <div style="margin-top:6px;">
            <strong>${escapeHtml(text(item.title || "-"))}</strong>：
            <span class="runtime-pill ${escapeHtml(text(item.mode || ""))}">${escapeHtml(text(item.label || "-"))}</span>
            ${summarizeRuntimeError(error) ? `<span class="muted">${escapeHtml(summarizeRuntimeError(error))}</span>` : ""}
          </div>
        `;
      }).join("");
      const summary = text(data.summary || "").trim();
      return `
        <div>${pills.join("")}</div>
        ${summary ? `<div class="muted" style="margin-top:4px;">${escapeHtml(summary)}</div>` : ""}
        ${rows || `<div class="muted" style="margin-top:6px;">暂无运行状态数据</div>`}
      `;
    }

    function getTeacherNotificationKey() { return "venture_agent_teacher_notice_seen::global"; }
    function closeNotificationModal() {
      $("notificationModal").classList.add("hidden");
      state.notificationModalOpen = false;
      if (typeof state.notificationAck === "function") state.notificationAck();
      state.notificationAck = null;
    }
    function showNotificationModal(title, rows, onAcknowledge = null) {
      $("notificationTitle").textContent = text(title || "消息提醒");
      $("notificationList").innerHTML = rows.map(row => `
        <div class="notify-item">
          <div>${renderMarkdown(text(row.message || ""))}</div>
          <div class="notify-time">${escapeHtml(text(row.created_at || "-"))}</div>
        </div>
      `).join("");
      state.notificationModalOpen = true;
      state.notificationAck = onAcknowledge;
      $("notificationModal").classList.remove("hidden");
    }
    async function checkTeacherNotifications() {
      if (state.notificationModalOpen) return;
      const res = await api("/notifications", "GET", { audience: "teacher", limit: "30" });
      if (res.code !== 200) return;
      const rows = (res.data && Array.isArray(res.data.rows)) ? res.data.rows : [];
      if (!rows.length) return;
      const key = getTeacherNotificationKey();
      const latestTs = text((rows[0] || {}).created_at || "");
      const lastSeen = localStorage.getItem(key) || "";
      if (!lastSeen) {
        if (latestTs) localStorage.setItem(key, latestTs);
        return;
      }
      const unseen = rows.filter(row => text(row.created_at || "") > lastSeen);
      if (!unseen.length) return;
      showNotificationModal(
        "项目提交通知",
        unseen.slice().reverse(),
        () => { if (latestTs) localStorage.setItem(key, latestTs); }
      );
    }
    function ensureDemoMessages(agent) { if ((state.histories[agent] || []).length) return; state.histories[agent] = (DEMO_MESSAGES[agent] || []).map(item => ({ ...item })); }
    function renderAgentTips(agent) {
      const conf = AGENT_INTROS[agent];
      if (!conf) { $("agentTips").innerHTML = ""; return; }
      $("agentTips").innerHTML = `
        <div class="agent-tips-head">
          <span class="agent-intro-title">${escapeHtml(conf.title)}</span>
          <span class="agent-intro-badge">当前助手</span>
        </div>
        <div class="agent-intro-desc">${escapeHtml(conf.desc)}</div>
        <div class="agent-intro-examples">${(conf.examples || []).slice(0, 3).map((line, idx) => `<button type="button" class="agent-intro-example" data-agent-example-index="${idx}">${escapeHtml(line)}</button>`).join("")}</div>
      `;
    }
    function applyAgentExample(index) {
      const conf = AGENT_INTROS[state.agent] || {};
      const rows = Array.isArray(conf.examples) ? conf.examples : [];
      const value = text(rows[Number(index)] || "").trim();
      if (!value) return;
      $("chatInput").value = value;
      $("chatInput").focus();
      setStatus("leftStatus", "已填入示例问题，可直接发送", "ok");
    }
    function switchAgent(agent) {
      state.agent = agent;
      document.querySelectorAll(".agent-btn").forEach(btn => btn.classList.toggle("active", btn.dataset.agent === agent));
      $("agentHint").textContent = agent === "teacher_helper"
        ? "教师助手：学情诊断、风险识别与教学计划"
        : "评价专员：评分建议与评分依据解释";
      renderAgentTips(agent);
      syncConversationScopeForAgent(agent, { render: false });
      renderChat();
      renderConversationHistory(agent);
      setStatus("leftStatus", "");
    }
    function renderChat() {
      const rows = sanitizeConversationRows(state.histories[state.agent] || []);
      state.histories[state.agent] = rows;
      const box = $("chatBox");
      if (!rows.length) { box.innerHTML = `<div class="muted">开始提问，教师助手与评价专员会话互不干扰；右侧“工作记录”会自动按项目和时间归档。</div>`; return; }
      box.innerHTML = rows.slice(-16).map(row => `
        <div class="msg ${row.role === "user" ? "user" : "assistant"}">
          <div class="bubble ${row.role === "assistant" ? "markdown-body" : ""}">${row.role === "assistant" ? renderMarkdown(row.content) : escapeHtml(row.content)}</div>
        </div>
      `).join("");
      box.scrollTop = box.scrollHeight;
    }
    async function ask(question) {
      const agent = state.agent;
      const history = (state.histories[agent] || []).slice(-20);
      const body = { agent, question: text(question).trim(), session_id: state.sessions[agent] || "", history };
      body.actor_role = "teacher";
      body.actor_user_id = currentTeacherUserId();
      if (state.activeProjectId && state.activeVersion) { body.project_id = state.activeProjectId; body.version = state.activeVersion; }
      if (!state.studentAbilityProfile && state.activeRecord) {
        await fetchStudentAbilityProfile([state.activeRecord]);
      }
      const abilityProfile = state.studentAbilityProfile || getActiveStudentAbilityProfile();
      if (abilityProfile) body.student_ability_profile = abilityProfile;
      const res = await api("/teacher_agent/ask", "POST", body);
      if (res.code !== 200) throw new Error(text(res.msg) || "教师智能体请求失败");
      const data = res.data || {};
      state.sessions[agent] = text(data.session_id || "");
      state.histories[agent] = sanitizeConversationRows(Array.isArray(data.history) && data.history.length
        ? data.history
        : [...history, { role: "user", content: question }, { role: "assistant", content: text(data.answer || "") }]);
      saveCurrentConversation(agent, { question, renderHistory: true });
      const boundary = boundaryStatusText(data.boundary_type || "");
      if (boundary.msg) {
        setStatus("leftStatus", boundary.msg, boundary.type);
      } else if (data.llm_status && data.llm_status.used === false) {
        setStatus("leftStatus", stableFallbackMessage("教师端 "), "error");
      } else {
        setStatus("leftStatus", "回复成功", "ok");
      }
      renderChat();
      renderConversationHistory(agent);
    }

    async function loadProjects() {
      await loadTeacherProfile();
      const res = await api("/teacher/projects", "GET", {
        actor_role: "teacher",
        actor_user_id: currentTeacherUserId(),
      });
      if (res.code !== 200) {
        state.projects = [];
        $("projectSelect").innerHTML = `<option value="">未选择项目</option>`;
        $("statsProjectSelect").innerHTML = `<option value="">选择项目（project模式）</option>`;
        setStatus("manageStatus", text(res.msg || "项目列表读取失败"), "error");
        return;
      }
      const rows = (res.code === 200 && res.data && Array.isArray(res.data.projects)) ? res.data.projects : [];
      if (res.code === 200 && res.data && res.data.scope_overview && typeof res.data.scope_overview === "object") {
        state.teacherScopeOverview = res.data.scope_overview;
        renderTeacherScopeSummary();
      }
      state.projects = rows;
      $("projectSelect").innerHTML = `<option value="">未选择项目</option>` + rows.map(p =>
        `<option value="${p.project_id}">${p.project_id} | V${p.version} | ${escapeHtml(text(p.project_name || ""))} | ${escapeHtml(text(p.student_name || ""))}</option>`
      ).join("");
      $("statsProjectSelect").innerHTML = `<option value="">选择项目（project模式）</option>` + rows.map(p =>
        `<option value="${p.project_id}">${p.project_id} | ${escapeHtml(text(p.project_name || ""))}</option>`
      ).join("");
      if (state.activeProjectId && rows.some(r => r.project_id === state.activeProjectId)) {
        $("projectSelect").value = state.activeProjectId;
      } else {
        state.activeProjectId = "";
        $("projectSelect").value = "";
      }
      if (!rows.length && state.teacherManagedClasses.length) {
        const overview = state.teacherScopeOverview || {};
        const studentCount = Number(overview.student_count || 0);
        const submissionCount = Number(overview.submission_count || 0);
        if (studentCount > 0 && submissionCount === 0) {
          setStatus("manageStatus", `已分配班级 ${state.teacherManagedClasses.join("、")}，但这些班级当前还没有提交记录。`, "ok");
        } else if (studentCount === 0) {
          setStatus("manageStatus", `已分配班级 ${state.teacherManagedClasses.join("、")}，但当前班级下还没有学生档案。`, "ok");
        }
      } else if (rows.length) {
        setStatus("manageStatus", `已加载 ${rows.length} 个项目`, "ok");
      }
      await loadVersions();
      renderConversationHistory(state.agent);
      await checkTeacherNotifications();
    }
    function syncActiveRecord() {
      state.activeRecord = state.versions.find(r => Number((r.artifact_info || {}).version || 0) === Number(state.activeVersion)) || null;
    }
    function renderTimeline() {
      const rows = [...state.versions].sort((a, b) => Number((a.artifact_info || {}).version || 0) - Number((b.artifact_info || {}).version || 0));
      $("timeline").innerHTML = rows.map(r => {
        const v = Number((r.artifact_info || {}).version || 0);
        const t = text((r.artifact_info || {}).submit_time || "");
        return `<span class="chip ${v === Number(state.activeVersion) ? "active" : ""}">V${v} · ${escapeHtml(t)}</span>`;
      }).join("");
    }
    async function loadVersions() {
      if (!state.activeProjectId) {
        state.versions = [];
        state.activeVersion = 0;
        state.activeRecord = null;
        state.evidenceRows = [];
        $("versionSelect").innerHTML = `<option value="">未选择版本</option>`;
        renderBoard();
        syncConversationScopeForAllAgents();
        return;
      }
      const res = await api(`/teacher/project_history/${encodeURIComponent(state.activeProjectId)}`, "GET", {
        actor_role: "teacher",
        actor_user_id: currentTeacherUserId(),
      });
      const rows = (res.code === 200 && res.data && Array.isArray(res.data.rows)) ? res.data.rows : [];
      rows.sort((a, b) => Number((b.artifact_info || {}).version || 0) - Number((a.artifact_info || {}).version || 0));
      state.versions = rows;
      $("versionSelect").innerHTML = rows.map(r => {
        const v = Number((r.artifact_info || {}).version || 0);
        const t = text((r.artifact_info || {}).submit_time || "");
        return `<option value="${v}">V${v} | ${escapeHtml(t)}</option>`;
      }).join("");
      if (!rows.length) {
        state.activeVersion = 0;
        state.activeRecord = null;
      } else if (state.activeVersion && rows.some(r => Number((r.artifact_info || {}).version || 0) === state.activeVersion)) {
        $("versionSelect").value = String(state.activeVersion);
      } else {
        state.activeVersion = Number((rows[0].artifact_info || {}).version || 0);
        $("versionSelect").value = String(state.activeVersion);
      }
      syncActiveRecord();
      await loadEvidence();
      renderBoard();
      syncConversationScopeForAllAgents();
    }
    async function loadEvidence() {
      if (!state.activeProjectId || !state.activeVersion) { state.evidenceRows = []; return; }
      const res = await api(`/evidence/list/${encodeURIComponent(state.activeProjectId)}`, "GET", { version: String(state.activeVersion) });
      state.evidenceRows = (res.code === 200 && res.data && Array.isArray(res.data.rows)) ? res.data.rows : [];
    }

    function renderProjectView() {
      const record = state.activeRecord;
      if (!record) {
        $("boardState").textContent = "未选择项目";
        const manageScopeEl = $("manageScope");
        if (manageScopeEl) manageScopeEl.textContent = "当前：未选择项目";
        $("teacherCompetitionInfo").textContent = "当前赛事口径：-";
        $("viewTotal").textContent = "0";
        $("viewIssueCount").textContent = "0";
        $("viewEvidenceCount").textContent = "0";
        $("viewFeedbackState").textContent = "未提交";
        $("teamSummary").innerHTML = `<div class="muted">暂无数据</div>`;
        $("projectSummary").innerHTML = `<div class="muted">暂无数据</div>`;
        $("teacherAnalysisRuntimeStatus").innerHTML = `<div class="muted">暂无运行状态数据</div>`;
        $("teacherRubricTable").innerHTML = `<div class="muted">暂无逐项评分数据</div>`;
        $("teacherRevisionSuggestions").innerHTML = `<div class="muted">暂无修改建议</div>`;
        $("teacherReasoningPresent").textContent = "0";
        $("teacherReasoningMissing").textContent = "0";
        $("teacherReasoningBroken").textContent = "0";
        $("teacherReasoningRules").textContent = "0";
        $("teacherReasoningGraph").innerHTML = `<div class="file-empty">暂无图谱数据</div>`;
        $("teacherReasoningRuleChains").innerHTML = `<div class="muted">暂无规则链</div>`;
        $("teacherInstructorNotes").innerHTML = `<div class="muted">暂无教师复核备注</div>`;
        $("artifactFileName").textContent = "未上传文件";
        $("artifactFileMeta").innerHTML = `<div class="card" style="margin:0;">文件类型：-</div><div class="card" style="margin:0;">文件大小：-</div>`;
        $("artifactFileActions").innerHTML = "";
        $("artifactFileViewer").innerHTML = `<div class="file-empty">当前没有选中项目版本。</div>`;
        return;
      }
      
      // 加载团队信息和活动日志
      loadTeamInfo(state.activeProjectId);
      
      api(`/team/info_by_project/${encodeURIComponent(state.activeProjectId)}`, "GET").then(res => {
        if (res.code === 200 && res.data) {
          const team = res.data;
          const members = Array.isArray(team.members) ? team.members : [];
          const roles = team.roles || {};
          const memberList = members.map(m => {
            const role = roles[m.student_id] || roles[m] || "成员";
            const name = typeof m === 'object' ? m.name : m;
            return `${name}(${role})`;
          }).join("、");
          $("teamSummary").innerHTML = `
            <div><strong>团队名称：</strong>${escapeHtml(team.team_name || "-")}</div>
            <div><strong>成员：</strong>${escapeHtml(memberList || "暂无成员")}</div>
            <div><strong>协作动态：</strong>${escapeHtml(team.activity_summary || "暂无动态")}</div>
          `;
        } else {
          $("teamSummary").innerHTML = `<div class="muted">该项目未关联团队</div>`;
        }
      }).catch(() => {
        $("teamSummary").innerHTML = `<div class="muted">该项目未关联团队</div>`;
      });
      const artifact = record.artifact_info || {};
      const student = record.student_info || {};
      const output = record.system_output || {};
      const issues = Array.isArray(output.consistency_issues_top3) && output.consistency_issues_top3.length
        ? output.consistency_issues_top3
        : (Array.isArray(output.consistency_issues) ? output.consistency_issues : []);
      const score = output.initial_score || {};
      const dimDetails = Array.isArray(score.dimension_details) ? score.dimension_details : [];
      const runtimeStatus = (record.runtime_status && typeof record.runtime_status === "object") ? record.runtime_status : {};
      const dimsForView = getDimensionNames(record);
      const dims = (score.dimension_scores && typeof score.dimension_scores === "object") ? score.dimension_scores : {};
      const teacherFeedback = record.teacher_feedback || {};
      renderCompetitionTemplateOptions(text(artifact.competition_template || score.competition_template || "innovation_entrepreneurship"));
      $("teacherCompetitionInfo").textContent = `当前赛事口径：${normalizeCompetitionLabel(
        artifact.competition_name || score.competition_name || artifact.competition_template || "-",
        artifact.competition_template || score.competition_template || ""
      )}`;
      $("boardState").textContent = `已激活：${state.activeProjectId} / V${state.activeVersion} / ${text(student.name)}(${text(student.student_id)})`;
      const manageScopeEl = $("manageScope");
      if (manageScopeEl) manageScopeEl.textContent = `当前：${state.activeProjectId} / V${state.activeVersion}`;
      $("viewTotal").textContent = Number(score.weighted_total_100 || 0).toFixed(2);
      $("viewIssueCount").textContent = String(issues.length);
      $("viewEvidenceCount").textContent = String((record.evidence_relation || []).length);
      $("viewFeedbackState").textContent = text(teacherFeedback.feedback_content || "").trim() ? "已提交" : "未提交";
      $("teacherAnalysisRuntimeStatus").innerHTML = renderAnalysisRuntimeStatus(runtimeStatus);
      $("projectSummary").innerHTML = `
        <div><strong>学生：</strong>${escapeHtml(text(student.name))}（${escapeHtml(text(student.student_id))}）</div>
        <div><strong>班级：</strong>${escapeHtml(text(student.class))}</div>
        <div><strong>项目：</strong>${escapeHtml(text(artifact.project_name))} | <strong>版本：</strong>V${escapeHtml(text(artifact.version))}</div>
        <div><strong>赛事：</strong>${escapeHtml(normalizeCompetitionLabel(
          artifact.competition_name || score.competition_name || artifact.competition_template || "-",
          artifact.competition_template || score.competition_template || ""
        ))}</div>
        <div><strong>维度得分：</strong>${dimsForView.map(name => `${name}:${Number(dims[name] || 0).toFixed(2)}`).join(" | ")}</div>
        ${issues.slice(0, 3).map(i => `
          <div class="card danger-line" style="margin:6px 0 0;">
            <div><strong>${escapeHtml(text(i.rule_id))} | ${escapeHtml(text(i.severity))} | ${escapeHtml(text(i.name || ""))}</strong></div>
            <div>${escapeHtml(text(i.llm_reason || i.reason || i.description || ""))}</div>
          </div>
        `).join("")}
      `;
      $("teacherRubricTable").innerHTML = renderRubricTableHtml(dimDetails);
      $("teacherRevisionSuggestions").innerHTML = renderTeacherRevisionSuggestions(dimDetails);
      renderTeacherReasoningTab(record);
      $("teacherInstructorNotes").innerHTML = renderTeacherInstructorNotes(teacherFeedback);
      const fileName = text(artifact.uploaded_file_name || "");
      const mediaType = text(artifact.uploaded_file_media_type || "");
      const version = Number(artifact.version || 0);
      const fileContent = text(artifact.file_content || "");
      const hasFile = Boolean(text(artifact.uploaded_file_path || "").trim() && fileName && state.activeProjectId && version);
      $("artifactFileName").textContent = hasFile ? fileName : "本版本为直接文本提交";
      $("artifactFileMeta").innerHTML = `
        <div class="card" style="margin:0;">文件类型：${escapeHtml(mediaType || (fileName.split(".").pop() || "-"))}</div>
        <div class="card" style="margin:0;">文件大小：${escapeHtml(formatBytes(artifact.uploaded_file_size || 0))}</div>
      `;
      if (!hasFile) {
        $("artifactFileActions").innerHTML = "";
        renderArtifactTextPreview("artifactFileViewer", fileContent, "该版本是直接粘贴文本提交，但当前没有可显示的正文内容。");
      } else {
        $("artifactFileActions").innerHTML = `
          <button class="btn" type="button" onclick="downloadArtifactFile('${encodeURIComponent(state.activeProjectId)}','${encodeURIComponent(String(version))}','${encodeURIComponent(fileName)}')">下载原文件</button>
        `;
        if (canInlinePreview(fileName, mediaType)) {
          renderInlineArtifactPreview("artifactFileViewer", state.activeProjectId, version, fileName, mediaType);
        } else {
          clearArtifactPreviewUrl("artifactFileViewer");
          $("artifactFileViewer").innerHTML = `<div class="file-empty">当前文件类型不支持内嵌预览，请使用“下载原文件”。</div>`;
        }
      }
    }

    function renderFeedbackTab() {
      const record = state.activeRecord;
      if (!record) {
        $("dimSliders").innerHTML = `<div class="muted">请先选择项目版本</div>`;
        $("savedFeedback").innerHTML = `<div class="muted">暂无反馈</div>`;
        $("feedbackLiveRender").innerHTML = "";
        $("feedbackLiveRender").classList.add("hidden");
        return;
      }
      const score = ((record.system_output || {}).initial_score || {});
      const dimsForFeedback = getDimensionNames(record);
      const dimScores = (score.dimension_scores && typeof score.dimension_scores === "object") ? score.dimension_scores : {};
      $("dimSliders").innerHTML = dimsForFeedback.map((name, idx) => {
        const value = Number(dimScores[name] || 0).toFixed(2);
        return `
          <div class="slider-row">
            <div class="slider-head"><span>${escapeHtml(name)}</span><strong id="dimScoreLabel${idx}">${escapeHtml(value)}</strong></div>
            <input class="score-slider dim-score-slider" data-dim="${escapeHtml(name)}" data-idx="${idx}" type="range" min="0" max="10" step="0.1" value="${escapeHtml(value)}" />
          </div>
        `;
      }).join("");
      document.querySelectorAll(".dim-score-slider").forEach(node => {
        node.addEventListener("input", () => {
          const idx = Number(node.getAttribute("data-idx") || 0);
          $(`dimScoreLabel${idx}`).textContent = Number(node.value || 0).toFixed(2);
        });
      });
      const fb = record.teacher_feedback || {};
      if (text(fb.feedback_content || "").trim()) {
        const dimMap = (fb.dimension_scores && typeof fb.dimension_scores === "object") ? fb.dimension_scores : {};
        $("savedFeedback").innerHTML = `
          <div><strong>提交时间：</strong>${escapeHtml(text(fb.feedback_time || "-"))}</div>
          <div><strong>调整后总分：</strong>${escapeHtml(text(fb.final_score || fb.adjusted_total_100 || "-"))}</div>
          <div><strong>附加分：</strong>${escapeHtml(text(fb.design_bonus_100 || 0))}</div>
          <div><strong>维度分：</strong>${dimsForFeedback.map(name => `${name}:${Number(dimMap[name] || 0).toFixed(2)}`).join(" | ")}</div>
          <div class="markdown-body" style="margin-top:6px;">${renderMarkdown(text(fb.feedback_content || ""))}</div>
        `;
      } else {
        $("savedFeedback").innerHTML = `<div class="muted">暂无反馈</div>`;
      }
    }

    function renderEvidenceTab() {
      const rows = Array.isArray(state.evidenceRows) ? state.evidenceRows : [];
      if (!rows.length) { $("evidenceTableWrap").innerHTML = `<div class="muted">当前版本暂无证据</div>`; return; }
      $("evidenceTableWrap").innerHTML = `
        <table class="table">
          <thead><tr><th>ID</th><th>类型</th><th>维度</th><th>当前状态</th><th>教师审核</th><th>备注</th><th>操作</th></tr></thead>
          <tbody>
            ${rows.map((r, idx) => `
              <tr>
                <td>${escapeHtml(text(r.evidence_id))}</td>
                <td>${escapeHtml(text(r.evidence_type))}<br/><span class="muted">${escapeHtml(text(r.file_name || ""))}</span></td>
                <td>${escapeHtml(text(r.related_rubric || ""))}</td>
                <td>${escapeHtml(text(r.verify_status || ""))}</td>
                <td>
                  <select id="evStatus${idx}">
                    <option value="有效" ${text(r.verify_status) === "有效" ? "selected" : ""}>有效</option>
                    <option value="待补充" ${text(r.verify_status) === "待补充" ? "selected" : ""}>待补充</option>
                    <option value="无效" ${text(r.verify_status) === "无效" ? "selected" : ""}>无效</option>
                  </select>
                </td>
                <td><input id="evNote${idx}" value="${escapeHtml(text(r.teacher_review_note || ""))}" placeholder="审核备注"/></td>
                <td><button class="btn-primary evidence-save-btn" data-idx="${idx}">提交</button></td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      `;
    }
    function renderBoard() {
      renderTeacherIdentityDock();
      renderTimeline();
      renderProjectView();
      renderFeedbackTab();
      renderEvidenceTab();
      renderConversationHistory(state.agent);
    }

    function setStatsModeUI(mode = "") {
      const currentMode = text(mode || $("statsMode").value || "all");
      const keywordWrap = $("statsKeywordWrap");
      const projectWrap = $("statsProjectWrap");
      const keywordInput = $("statsStudentKeyword");
      const modeHint = $("statsModeHint");
      const studentRadarCard = $("studentRadarCard");
      const abilityNarrativeCard = $("abilityNarrativeCard");
      const classInsightsCard = $("classInsightsCard");
      if (keywordWrap) keywordWrap.classList.toggle("hidden", !(currentMode === "student" || currentMode === "class"));
      if (projectWrap) projectWrap.classList.toggle("hidden", currentMode !== "project");
      if (keywordInput) {
        keywordInput.placeholder = currentMode === "class" ? "班级名称" : "学生ID或姓名";
      }
      if (modeHint) {
        modeHint.textContent = currentMode === "student"
          ? "仅统计该学生名下全部项目版本，并展示学生能力五维雷达图与三轮对话能力评估。"
          : currentMode === "class"
            ? "仅统计指定班级下的全部项目版本，进入该模式后会自动刷新班级洞察报告。"
            : currentMode === "project"
              ? "仅统计当前项目的全部历史版本，便于查看同一项目的迭代轨迹与风险变化。"
              : "当前会统计教师权限范围内的全部提交版本，并展示总分分布、维度均值和规则命中情况。";
      }
      if (studentRadarCard) studentRadarCard.classList.toggle("hidden", currentMode !== "student");
      if (abilityNarrativeCard) abilityNarrativeCard.classList.toggle("hidden", currentMode !== "student");
      if (classInsightsCard) classInsightsCard.classList.toggle("hidden", currentMode !== "class");
      if (currentMode === "class" && keywordInput && !text(keywordInput.value || "").trim() && Array.isArray(state.teacherManagedClasses) && state.teacherManagedClasses.length === 1) {
        keywordInput.value = state.teacherManagedClasses[0];
      }
    }

    function renderHtmlFallbackChart(containerId, message) {
      const node = $(containerId);
      if (!node) return;
      node.innerHTML = `<div class="empty-chart">${escapeHtml(text(message || "暂无可展示数据"))}</div>`;
    }

    function renderPlotlyEmptyChart(containerId, title, message, minY = 10) {
      if (typeof Plotly === "undefined") {
        renderHtmlFallbackChart(containerId, `${title}\n${message}`);
        return;
      }
      Plotly.react(containerId, [], {
        title: { text: title, font: { size: 14, color: "#1e293b" } },
        paper_bgcolor: "#fff",
        plot_bgcolor: "#fff",
        xaxis: { visible: false },
        yaxis: { visible: false, range: [0, minY] },
        annotations: [{
          text: message,
          showarrow: false,
          x: 0.5,
          y: 0.5,
          xref: "paper",
          yref: "paper",
          font: { size: 13, color: "#64748b" },
          align: "center",
        }],
        margin: { l: 24, r: 24, t: 50, b: 24 },
      }, { displayModeBar: false, responsive: true });
    }

    function setStatsRefreshing(isRefreshing, stage = "") {
      const btn = $("refreshStatsBtn");
      const cards = [
        "chartScoreDistCard",
        "chartDimAvgCard",
        "chartRuleTop5Card",
        "studentRadarCard",
        "classInsightsCard",
        "abilityNarrativeCard",
      ].map(id => $(id)).filter(Boolean);
      const metrics = Array.from(document.querySelectorAll("#tab-stats .metric"));
      [...cards, ...metrics].forEach(node => node.classList.toggle("stats-loading", Boolean(isRefreshing)));
      if (!btn) return;
      btn.disabled = Boolean(isRefreshing);
      btn.innerHTML = isRefreshing
        ? `<span class="stats-loading-text"><span class="stats-loading-dot"></span>${escapeHtml(text(stage || "正在刷新"))}</span>`
        : "刷新统计";
    }

    function shortPause(ms = 140) {
      return new Promise(resolve => window.setTimeout(resolve, ms));
    }

    function resizePlotIfReady(id) {
      if (typeof Plotly === "undefined") return;
      const node = $(id);
      if (!node) return;
      const chartReady = node.querySelector(".plot-container, .svg-container, .main-svg");
      if (!chartReady) return;
      try { Plotly.Plots.resize(node); } catch (_e) {}
    }

    function resizeStatsPlotsSoon() {
      window.setTimeout(() => {
        ["chartScoreDist", "chartDimAvg", "chartRuleTop5", "chartStudentRadar"].forEach(resizePlotIfReady);
      }, 80);
    }

    function filteredStatsRows() {
      const mode = text($("statsMode").value || "all");
      const rows = Array.isArray(state.submissionsRows) ? state.submissionsRows : [];
      if (mode === "student") {
        const keyword = text($("statsStudentKeyword").value || "").trim().toLowerCase();
        if (!keyword) return [];
        return rows.filter(r => {
          const student = r.student_info || {};
          return text(student.student_id).toLowerCase() === keyword || text(student.name).toLowerCase().includes(keyword);
        });
      }
      if (mode === "class") {
        const keyword = text($("statsStudentKeyword").value || "").trim().toLowerCase();
        if (!keyword) return [];
        return rows.filter(r => text(((r.student_info || {}).class) || "").trim().toLowerCase() === keyword);
      }
      if (mode === "project") {
        const pid = text($("statsProjectSelect").value || "").trim();
        if (!pid) return [];
        return rows.filter(r => text(r.project_id) === pid);
      }
      return rows;
    }
    function clampScore(value, min = 0, max = 10) {
      const num = Number(value || 0);
      if (Number.isNaN(num)) return min;
      return Math.max(min, Math.min(max, num));
    }
    function mean(arr) {
      const nums = Array.isArray(arr) ? arr.map(v => Number(v || 0)).filter(v => Number.isFinite(v)) : [];
      if (!nums.length) return 0;
      return nums.reduce((a, b) => a + b, 0) / nums.length;
    }
    function extractIssueStatsFromRows(rows) {
      let high = 0;
      let midHigh = 0;
      let total = 0;
      rows.forEach(row => {
        const issues = Array.isArray(((row.system_output || {}).consistency_issues)) ? ((row.system_output || {}).consistency_issues) : [];
        issues.forEach(item => {
          total += 1;
          const severity = text(item.severity || "");
          if (severity === "高") high += 1;
          if (severity === "中高") midHigh += 1;
        });
      });
      return { high, midHigh, total };
    }
    function buildStudentAbilityProfileFromRows(rows) {
      if (!Array.isArray(rows) || !rows.length) return null;
      const versions = [...rows].sort((a, b) => {
        const ta = text((a.artifact_info || {}).submit_time || "");
        const tb = text((b.artifact_info || {}).submit_time || "");
        if (ta === tb) return Number((a.artifact_info || {}).version || 0) - Number((b.artifact_info || {}).version || 0);
        return ta.localeCompare(tb);
      });
      const latest = versions[versions.length - 1] || {};
      const student = latest.student_info || {};
      const dimSeries = {};
      const statDims = getDimensionNames(latest);
      statDims.forEach(name => { dimSeries[name] = []; });
      const totals = [];
      let feedbackCount = 0;
      versions.forEach(row => {
        const dimMap = ((((row.system_output || {}).initial_score || {}).dimension_scores) || {});
        statDims.forEach(name => { dimSeries[name].push(Number(dimMap[name] || 0)); });
        totals.push(Number((((row.system_output || {}).initial_score || {}).weighted_total_100) || 0));
        if (text(((row.teacher_feedback || {}).feedback_content) || "").trim()) feedbackCount += 1;
      });
      const avgDims = {};
      statDims.forEach(name => { avgDims[name] = Number(mean(dimSeries[name]).toFixed(2)); });
      const avgTotal100 = Number(mean(totals).toFixed(2));
      const issueStats = extractIssueStatsFromRows(versions);
      const issuePenalty = (issueStats.high * 0.48) + (issueStats.midHigh * 0.28) + (Math.max(0, issueStats.total - issueStats.high - issueStats.midHigh) * 0.12);
      const consistencyHealth = clampScore(10 - (issuePenalty / Math.max(1, versions.length)));
      const iterationPower = clampScore(5.6 + (Math.log2(versions.length + 1) * 1.35));
      const feedbackAdoption = clampScore((feedbackCount / Math.max(1, versions.length)) * 10);

      const abilityMap = {
        "问题洞察力": clampScore((((avgDims["痛点发现"] || 0) * 0.52) + ((avgDims["用户画像"] || 0) * 0.22) + (consistencyHealth * 0.26))),
        "证据论证力": clampScore((((avgDims["证据强度"] || 0) * 0.72) + ((avgDims["市场规模"] || 0) * 0.08) + (consistencyHealth * 0.2))),
        "商业推演力": clampScore((((avgDims["商业模式"] || 0) * 0.44) + ((avgDims["单位经济"] || 0) * 0.28) + ((avgDims["竞争与替代"] || 0) * 0.14) + ((avgDims["价值主张"] || 0) * 0.14))),
        "执行迭代力": clampScore((((avgDims["团队与执行"] || 0) * 0.68) + (iterationPower * 0.22) + (feedbackAdoption * 0.1))),
        "答辩表达力": clampScore((((avgTotal100 / 10) * 0.56) + ((avgDims["团队与执行"] || 0) * 0.22) + ((avgDims["证据强度"] || 0) * 0.22))),
      };
      const reasonMap = {
        "问题洞察力": `痛点发现均分 ${(avgDims["痛点发现"] || 0).toFixed(2)}，用户画像均分 ${(avgDims["用户画像"] || 0).toFixed(2)}，一致性健康度 ${consistencyHealth.toFixed(2)}。`,
        "证据论证力": `证据强度均分 ${(avgDims["证据强度"] || 0).toFixed(2)}，并结合一致性健康度 ${consistencyHealth.toFixed(2)}。`,
        "商业推演力": `商业模式均分 ${(avgDims["商业模式"] || 0).toFixed(2)}，单位经济均分 ${(avgDims["单位经济"] || 0).toFixed(2)}。`,
        "执行迭代力": `团队与执行均分 ${(avgDims["团队与执行"] || 0).toFixed(2)}，迭代指数 ${iterationPower.toFixed(2)}。`,
        "答辩表达力": `综合总分均值 ${avgTotal100.toFixed(2)}/100，并参考团队与证据表达质量。`,
      };
      const basisMap = {
        "问题洞察力": "计算口径：0.52*痛点发现 + 0.22*用户画像 + 0.26*一致性健康度",
        "证据论证力": "计算口径：0.72*证据强度 + 0.08*市场规模 + 0.20*一致性健康度",
        "商业推演力": "计算口径：0.44*商业模式 + 0.28*单位经济 + 0.14*竞争与替代 + 0.14*价值主张",
        "执行迭代力": "计算口径：0.68*团队与执行 + 0.22*迭代指数 + 0.10*反馈吸收度",
        "答辩表达力": "计算口径：0.56*总分归一 + 0.22*团队与执行 + 0.22*证据强度",
      };

      return {
        studentName: text(student.name || ""),
        studentId: text(student.student_id || ""),
        values: ABILITY_DIMENSIONS.map(name => Number(abilityMap[name].toFixed(2))),
        reasons: ABILITY_DIMENSIONS.map(name => reasonMap[name]),
        basis: ABILITY_DIMENSIONS.map(name => basisMap[name]),
        explain_map: ABILITY_DIMENSIONS.reduce((acc, name, idx) => {
          acc[name] = {
            score: Number(abilityMap[name].toFixed(2)),
            reason: reasonMap[name],
            basis: basisMap[name],
            rank: idx + 1,
          };
          return acc;
        }, {}),
      };
    }
    function getActiveStudentAbilityProfile() {
      if (state.studentAbilityProfile && state.studentAbilityProfile.values) return state.studentAbilityProfile;
      const record = state.activeRecord;
      if (!record) return null;
      const student = record.student_info || {};
      const sid = text(student.student_id || "").trim();
      const sname = text(student.name || "").trim();
      if (!sid && !sname) return null;
      const rows = (state.submissionsRows || []).filter(item => {
        const s = item.student_info || {};
        const currentId = text(s.student_id || "").trim();
        const currentName = text(s.name || "").trim();
        if (sid && currentId) return currentId === sid;
        if (sname && currentName) return currentName === sname;
        return false;
      });
      return buildStudentAbilityProfileFromRows(rows);
    }
    async function fetchStudentAbilityProfile(rows) {
      state.studentAbilityProfile = null;
      if (!Array.isArray(rows) || !rows.length) return;
      const sample = rows[rows.length - 1] || {};
      const student = sample.student_info || {};
      const sid = text(student.student_id || "").trim();
      const sname = text(student.name || "").trim();
      if (!sid && !sname) return;
      const payload = {};
      if (sid) payload.student_id = sid;
      if (!sid && sname) payload.student_name = sname;
      const res = await api("/student_ability_profile", "GET", payload);
      if (res.code === 200 && res.data && res.data.profile && Array.isArray(res.data.profile.values)) {
        state.studentAbilityProfile = res.data.profile;
      }
    }
    async function fetchClassInsights() {
      const payload = { actor_role: "teacher", actor_user_id: currentTeacherUserId() };
      const mode = text($("statsMode").value || "all");
      const className = mode === "class" ? text($("statsStudentKeyword").value || "").trim() : "";
      if (mode !== "class") {
        state.classInsights = null;
        return;
      }
      if (!className) {
        state.classInsights = null;
        return;
      }
      if (className) payload.class_name = className;
      const res = await api("/teacher/class_insights", "GET", payload);
      state.classInsights = (res.code === 200 && res.data) ? res.data : null;
    }
    async function fetchInterventionRules() {
      const res = await api("/teacher/intervention_rules", "GET", {
        actor_role: "teacher",
        actor_user_id: currentTeacherUserId(),
      });
      state.interventionRules = (res.code === 200 && res.data && Array.isArray(res.data.rules)) ? res.data.rules : [];
      renderInterventionRules();
    }
    function normalizeInterventionTargetAgents(value) {
      const raw = Array.isArray(value) ? value : [value];
      const rows = [];
      raw.forEach(item => {
        const token = text(item || "").trim().toLowerCase();
        if (!token) return;
        if (["all", "全部", "所有", "学生端", "all_student_agents"].includes(token)) {
          ["learning", "coach", "judge"].forEach(agent => { if (!rows.includes(agent)) rows.push(agent); });
          return;
        }
        if (["learning", "learn", "study", "学习辅导"].includes(token) && !rows.includes("learning")) rows.push("learning");
        if (["coach", "project_coach", "项目教练"].includes(token) && !rows.includes("coach")) rows.push("coach");
        if (["judge", "competition_judge", "竞赛评委"].includes(token) && !rows.includes("judge")) rows.push("judge");
      });
      return rows.length ? rows : ["learning", "coach", "judge"];
    }
    function interventionAgentLabel(value) {
      const rows = normalizeInterventionTargetAgents(value);
      const labels = rows.map(agent => ({ learning: "学习辅导", coach: "项目教练", judge: "竞赛评委" }[agent] || agent));
      return labels.length === 3 ? "全部学生端智能体" : labels.join("、");
    }
    function interventionKeywordInput(value) {
      const rows = Array.isArray(value) ? value : [];
      return rows.map(item => text(item || "").trim()).filter(Boolean).join("，");
    }
    function renderInterventionFormState() {
      const editing = text(state.editingInterventionRuleId || "").trim();
      const saveBtn = $("saveInterventionBtn");
      const cancelBtn = $("cancelInterventionEditBtn");
      if (saveBtn) {
        saveBtn.textContent = editing ? "更新干预策略" : "保存干预策略";
        saveBtn.classList.toggle("btn-primary", Boolean(editing));
      }
      if (cancelBtn) {
        cancelBtn.classList.toggle("hidden", !editing);
      }
    }
    function resetInterventionRuleForm(clearStatus = false) {
      state.editingInterventionRuleId = "";
      $("interventionTitle").value = "";
      $("interventionTriggerRuleId").value = "";
      $("interventionKeywords").value = "";
      $("interventionTargetScope").value = "";
      $("interventionTargetAgent").value = "all";
      $("interventionCaseHint").value = "";
      $("interventionStyleHint").value = "";
      $("interventionInstruction").value = "";
      renderInterventionFormState();
      if (clearStatus) setStatus("interventionStatus", "");
    }
    function getInterventionRuleById(ruleId) {
      const targetRuleId = text(ruleId || "").trim();
      if (!targetRuleId) return null;
      const rows = Array.isArray(state.interventionRules) ? state.interventionRules : [];
      return rows.find(item => text((item || {}).rule_id || "").trim() === targetRuleId) || null;
    }
    function fillInterventionRuleForm(rule) {
      if (!rule || typeof rule !== "object") return;
      state.editingInterventionRuleId = text(rule.rule_id || "").trim();
      $("interventionTitle").value = text(rule.title || "").trim();
      $("interventionTriggerRuleId").value = text(rule.trigger_rule_id || "").trim();
      $("interventionKeywords").value = interventionKeywordInput(rule.question_keywords || []);
      $("interventionTargetScope").value = text(rule.target_scope || "").trim();
      const agents = normalizeInterventionTargetAgents(rule.target_agents || []);
      $("interventionTargetAgent").value = agents.length === 3 ? "all" : (agents[0] || "all");
      $("interventionCaseHint").value = text(rule.case_hint || "").trim();
      $("interventionStyleHint").value = text(rule.style_hint || "").trim();
      $("interventionInstruction").value = text(rule.instruction || "").trim();
      renderInterventionFormState();
      setStatus("interventionStatus", `已载入“${text(rule.title || "未命名策略").trim()}”，可直接修改后保存`, "ok");
    }
    function renderInterventionRules() {
      const rows = Array.isArray(state.interventionRules) ? state.interventionRules : [];
      const activeRuleId = text(state.editingInterventionRuleId || "").trim();
      if (activeRuleId && !rows.some(item => text((item || {}).rule_id || "").trim() === activeRuleId)) {
        resetInterventionRuleForm(true);
      }
      $("interventionRulesBoard").innerHTML = rows.length ? rows.map(item => `
        <div class="card" style="margin:0 0 8px 0;background:#fbfdff;${text(item.rule_id || "").trim() === activeRuleId ? "border-color:#9ab4d6;box-shadow:0 0 0 3px rgba(50,113,194,0.08);" : ""}">
          <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:10px;flex-wrap:wrap;">
            <div><strong>${escapeHtml(text(item.title || ""))}</strong></div>
            <div style="display:inline-flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <button type="button" data-intervention-edit="${escapeHtml(text(item.rule_id || "").trim())}">编辑</button>
              <button type="button" data-intervention-delete="${escapeHtml(text(item.rule_id || "").trim())}" style="color:#8b1e18;border-color:#e5c7c5;background:#fff7f7;">删除</button>
            </div>
          </div>
          <div style="margin-top:4px;">作用智能体：${escapeHtml(interventionAgentLabel(item.target_agents || []))}</div>
          <div style="margin-top:4px;">作用范围：${escapeHtml(text(item.target_scope || "global"))}</div>
          <div style="margin-top:4px;">触发规则：${escapeHtml(text(item.trigger_rule_id || "-"))}</div>
          <div style="margin-top:4px;">问题关键词：${escapeHtml((Array.isArray(item.question_keywords) ? item.question_keywords : []).join("、") || "-")}</div>
          <div style="margin-top:4px;">干预要求：${escapeHtml(text(item.instruction || ""))}</div>
          <div class="muted" style="margin-top:4px;">案例：${escapeHtml(text(item.case_hint || "-"))} | 话术：${escapeHtml(text(item.style_hint || "-"))}</div>
        </div>
      `).join("") : `<div class="muted">当前暂无教师干预策略。</div>`;
    }
    async function saveInterventionRule() {
      const title = text($("interventionTitle").value || "").trim();
      const instruction = text($("interventionInstruction").value || "").trim();
      if (!title || !instruction) {
        setStatus("interventionStatus", "标题和干预要求不能为空", "error");
        return;
      }
      const targetScopeRaw = text($("interventionTargetScope").value || "").trim();
      const fallbackClass = Array.isArray(state.teacherManagedClasses) && state.teacherManagedClasses.length === 1 ? `class:${state.teacherManagedClasses[0]}` : "global";
      const payload = {
        actor_role: "teacher",
        actor_user_id: currentTeacherUserId(),
        rule_id: text(state.editingInterventionRuleId || "").trim(),
        title,
        trigger_rule_id: text($("interventionTriggerRuleId").value || "").trim(),
        question_keywords: text($("interventionKeywords").value || "").trim(),
        target_agents: [text($("interventionTargetAgent").value || "all").trim() || "all"],
        target_scope: targetScopeRaw || fallbackClass,
        instruction,
        case_hint: text($("interventionCaseHint").value || "").trim(),
        style_hint: text($("interventionStyleHint").value || "").trim(),
      };
      const res = await api("/teacher/intervention_rules", "POST", payload);
      if (res.code !== 200) {
        setStatus("interventionStatus", text(res.msg || "保存失败"), "error");
        return;
      }
      const wasEditing = Boolean(text(state.editingInterventionRuleId || "").trim());
      resetInterventionRuleForm();
      setStatus("interventionStatus", wasEditing ? "干预策略已更新，学生端将实时应用" : "干预策略已保存，学生端将实时应用", "ok");
      await fetchInterventionRules();
    }
    async function deleteInterventionRule(ruleId) {
      const targetRuleId = text(ruleId || "").trim();
      const current = getInterventionRuleById(targetRuleId);
      if (!targetRuleId || !current) return;
      if (!window.confirm(`确认删除干预策略“${text(current.title || "未命名策略").trim()}”吗？`)) return;
      const res = await api(`/teacher/intervention_rules/${encodeURIComponent(targetRuleId)}?actor_role=teacher&actor_user_id=${encodeURIComponent(currentTeacherUserId())}`, "DELETE");
      if (res.code !== 200) {
        setStatus("interventionStatus", text(res.msg || "删除失败"), "error");
        return;
      }
      if (text(state.editingInterventionRuleId || "").trim() === targetRuleId) {
        resetInterventionRuleForm();
      }
      setStatus("interventionStatus", "干预策略已删除", "ok");
      await fetchInterventionRules();
    }
    async function handleInterventionRulesBoardClick(evt) {
      const target = evt.target;
      if (!(target instanceof HTMLElement)) return;
      const editBtn = target.closest("[data-intervention-edit]");
      if (editBtn instanceof HTMLElement) {
        const rule = getInterventionRuleById(editBtn.dataset.interventionEdit || "");
        if (rule) fillInterventionRuleForm(rule);
        return;
      }
      const deleteBtn = target.closest("[data-intervention-delete]");
      if (deleteBtn instanceof HTMLElement) {
        await deleteInterventionRule(deleteBtn.dataset.interventionDelete || "");
      }
    }
    function renderClassInsights() {
      const data = state.classInsights;
      if (!data) {
        $("classInsightsBoard").innerHTML = `<div class="muted">切换到“某一班级的全部项目”模式后，这里会展示班级覆盖概览、共性错误、高风险项目和教学干预建议。</div>`;
        return;
      }
      const coverage = Array.isArray(data.coverage_summary) ? data.coverage_summary : [];
      const mistakes = Array.isArray(data.top_5_common_mistakes) ? data.top_5_common_mistakes : [];
      const riskProjects = Array.isArray(data.high_risk_projects) ? data.high_risk_projects : [];
      const interventions = Array.isArray(data.teaching_interventions) ? data.teaching_interventions : [];
      const stats = data.statistics || {};
      const freq = stats.rule_trigger_frequency || {};
      const freqEntries = Object.entries(freq).sort((a, b) => Number(b[1] || 0) - Number(a[1] || 0)).slice(0, 8);
      $("classInsightsBoard").innerHTML = `
        <div><strong>班级范围：</strong>${escapeHtml(text(data.class_name || "全部班级"))}</div>
        <div style="margin-top:8px;"><strong>班级知识覆盖概览</strong></div>
        <div class="table-wrap" style="margin-top:6px;">
          <table class="table">
            <thead><tr><th>维度</th><th>掌握率</th><th>均分</th><th>依据</th></tr></thead>
            <tbody>
              ${coverage.map(item => `<tr><td>${escapeHtml(text(item.dimension || ""))}</td><td>${escapeHtml(text(item.mastery_rate || 0))}%</td><td>${escapeHtml(text(item.avg_score_10 || 0))}/10</td><td><details><summary>查看依据</summary><div class="muted" style="margin-top:6px;">${escapeHtml(text(item.evidence_summary || "暂无依据摘要"))}</div><div class="muted" style="margin-top:4px;">${escapeHtml((Array.isArray(item.evidence) ? item.evidence : []).join("；") || "暂无样本")}</div></details></td></tr>`).join("") || `<tr><td colspan="4" class="muted">暂无数据</td></tr>`}
            </tbody>
          </table>
        </div>
        <div style="margin-top:10px;"><strong>高频共性错误</strong></div>
        <div style="margin-top:6px;">
          ${mistakes.map(item => `<div class="card" style="margin:0 0 8px 0;"><div><strong>${escapeHtml(text(item.rule_id || ""))} | ${escapeHtml(text(item.mistake_name || ""))}</strong></div><div style="margin-top:4px;">命中次数：${escapeHtml(text(item.count || 0))}</div><div class="muted" style="margin-top:4px;">${escapeHtml(text(item.impact || item.fix_task || ""))}</div><details style="margin-top:8px;"><summary>查看依据</summary><div class="muted" style="margin-top:6px;">${escapeHtml(text(item.evidence_summary || "暂无依据摘要"))}</div><div class="muted" style="margin-top:4px;">${escapeHtml((Array.isArray(item.evidence) ? item.evidence : []).join("；") || "暂无样本")}</div></details></div>`).join("") || `<div class="muted">暂无高频错误</div>`}
        </div>
        <div style="margin-top:10px;"><strong>高风险项目</strong></div>
        <div style="margin-top:6px;">
          ${riskProjects.map(item => `<div class="card danger-line" style="margin:0 0 8px 0;"><div><strong>${escapeHtml(text(item.project_name || item.project_id || ""))}</strong> | ${escapeHtml(text(item.student_name || ""))}</div><div style="margin-top:4px;">风险指数：${escapeHtml(text(item.risk_index || 0))} | 总分：${escapeHtml(text(item.score_total_100 || 0))}</div><div class="muted" style="margin-top:4px;">原因：${escapeHtml((item.reasons || []).join("、") || "暂无")}</div><details style="margin-top:8px;"><summary>查看依据</summary><div class="muted" style="margin-top:6px;">${escapeHtml(text(item.evidence_summary || "暂无依据摘要"))}</div><div class="muted" style="margin-top:4px;">${escapeHtml((Array.isArray(item.evidence) ? item.evidence : []).join("；") || "暂无样本")}</div></details></div>`).join("") || `<div class="muted">暂无高风险项目</div>`}
        </div>
        <div style="margin-top:10px;"><strong>建议教学干预</strong></div>
        <div style="margin-top:6px;">
          ${interventions.map(item => `<div class="card" style="margin:0 0 8px 0;background:#fbfdff;"><div><strong>${escapeHtml(text(item.week || ""))} | ${escapeHtml(text(item.theme || ""))}</strong></div><div style="margin-top:4px;">理论课：${escapeHtml(text(item.theory_class || ""))}</div><div style="margin-top:4px;">实践课：${escapeHtml(text(item.practice_class || ""))}</div><div class="muted" style="margin-top:4px;">产出物：${escapeHtml(text(item.expected_output || ""))}</div><details style="margin-top:8px;"><summary>查看依据</summary><div class="muted" style="margin-top:6px;">${escapeHtml(text(item.evidence_summary || "暂无依据摘要"))}</div><div class="muted" style="margin-top:4px;">${escapeHtml((Array.isArray(item.evidence) ? item.evidence : []).join("；") || "暂无样本")}</div></details></div>`).join("") || `<div class="muted">暂无干预建议</div>`}
        </div>
        <div style="margin-top:10px;"><strong>统计信息</strong></div>
        <div class="card" style="margin-top:6px;">
          <div>项目总数：${escapeHtml(text(stats.total_projects || 0))}</div>
          <div>Rubric 平均分：${escapeHtml(text(stats.average_rubric_score || 0))}</div>
          <div style="margin-top:6px;">规则触发频次：</div>
          <div class="insight-chip-row">
            ${freqEntries.length ? freqEntries.map(([ruleId, count]) => `<span class="insight-chip">${escapeHtml(ruleId)} · ${escapeHtml(String(count))}</span>`).join("") : `<span class="muted">暂无规则触发统计</span>`}
          </div>
        </div>
      `;
    }
    function renderAbilityNarrative(profile, mode) {
      try {
        if (mode !== "student") {
          $("abilityNarrative").innerHTML = `<div class="muted">切换到“某学生的全部项目”模式后，这里会展示三轮对话诊断、学生原话引用和结构化学习轨迹。</div>`;
          return;
        }
        if (!profile || !Array.isArray(profile.values)) {
          $("abilityNarrative").innerHTML = `<div class="muted">当前未获取到该学生的能力画像数据。</div>`;
          return;
        }
        const rounds = Array.isArray(profile.conversation_rounds) ? profile.conversation_rounds : [];
        const quotes = Array.isArray(profile.quoted_evidence) ? profile.quoted_evidence : [];
        const trajectory = Array.isArray(profile.learning_trajectory) ? profile.learning_trajectory : [];
        const explainMap = (profile.explain_map && typeof profile.explain_map === "object") ? profile.explain_map : {};
        const lowest = Array.isArray(profile.labels) && Array.isArray(profile.values)
          ? profile.labels.map((name, idx) => ({ name, value: Number(profile.values[idx] || 0) })).sort((a, b) => a.value - b.value).slice(0, 2)
          : [];
        const abilityEvidenceHtml = Array.isArray(profile.labels) ? profile.labels.map((name, idx) => {
          const item = explainMap[text(name || "").trim()] || {};
          return `
            <div class="card" style="margin:0 0 8px 0;background:#fbfdff;">
              <div><strong>${escapeHtml(text(name || ""))}</strong> · ${escapeHtml(Number((profile.values || [])[idx] || 0).toFixed(2))}/10</div>
              <div class="muted" style="margin-top:4px;">${escapeHtml(text(item.evidence_summary || item.reason || "暂无依据摘要"))}</div>
              <details style="margin-top:8px;"><summary>查看依据</summary><div class="muted" style="margin-top:6px;">${escapeHtml((Array.isArray(item.evidence) ? item.evidence.map(row => text((row || {}).detail || row)).filter(Boolean) : []).join("；") || "暂无结构化依据")}</div></details>
            </div>
          `;
        }).join("") : "";
        const trajectoryHtml = trajectory.length ? trajectory.map(item => {
          const evidenceText = Array.isArray(item && item.evidence) ? item.evidence.map(v => text(v)).filter(Boolean).join("、") : "";
          const versionText = Number((item && item.version) || 0) ? ` | V${escapeHtml(text(item.version || ""))}` : "";
          return `
              <div class="card" style="margin:0 0 8px 0;background:#fcfdff;">
                <div><strong>${escapeHtml(text((item && (item.node_label || item.workflow_label || item.task_label)) || "学习节点"))}</strong> | ${escapeHtml(text((item && item.task_label) || "-"))}</div>
                <div class="muted" style="margin-top:4px;">${escapeHtml(text((item && item.created_at) || "-"))} | ${escapeHtml(text((item && item.source_agent) || "-"))} | ${escapeHtml(text((item && (item.project_name || item.project_id)) || "未关联项目"))}${versionText}</div>
                ${text(item && item.question || "").trim() ? `<div style="margin-top:4px;">任务：${escapeHtml(text(item.question || ""))}</div>` : ""}
                <div class="muted" style="margin-top:4px;">证据：${escapeHtml(evidenceText || "暂无结构化证据")}</div>
                ${text(item && item.answer_preview || "").trim() ? `<div class="muted" style="margin-top:4px;">结果：${escapeHtml(text(item.answer_preview || ""))}</div>` : ``}
              </div>
            `;
        }).join("") : `<div class="muted">当前还没有可展示的学习轨迹。</div>`;
        $("abilityNarrative").innerHTML = `
          <div><strong>画像口径：</strong>${escapeHtml(text(profile.ability_method || "score_only"))} | <strong>学生轮次：</strong>${escapeHtml(text(profile.conversation_turns || 0))}</div>
          <div style="margin-top:6px;"><strong>优先关注能力：</strong>${lowest.length ? escapeHtml(lowest.map(item => `${item.name}(${item.value.toFixed(2)})`).join("、")) : "暂无"}</div>
          <div style="margin-top:10px;"><strong>能力依据拆解</strong><div style="margin-top:6px;">${abilityEvidenceHtml || `<div class="muted">暂无能力依据拆解。</div>`}</div></div>
          <div style="margin-top:10px;">
            ${rounds.length ? rounds.map(item => `
              <div class="card" style="margin:0 0 8px 0;background:#fbfdff;">
                <div><strong>${escapeHtml(text(item.title || item.key || "对话轮次"))}</strong></div>
                <div style="margin-top:4px;">${escapeHtml(text(item.diagnosis || "暂无诊断"))}</div>
                <div class="muted" style="margin-top:4px;">原话：${escapeHtml(text(item.quote || "未提取"))}</div>
                <div class="muted">定位：V${escapeHtml(text(item.version || "-"))} / 第 ${escapeHtml(text(item.turn_index || "-"))} 轮 / 分数 ${escapeHtml(Number(item.score_0_10 || 0).toFixed(2))}</div>
              </div>
            `).join("") : `<div class="muted">当前没有足够的三轮对话历史。</div>`}
          </div>
          <div style="margin-top:10px;">
            <strong>学生原话引用</strong>
            <div style="margin-top:6px;">
              ${quotes.length ? quotes.slice(0, 3).map(item => `
                <div class="card" style="margin:0 0 8px 0;">
                  <div><strong>${escapeHtml(text(item.round || "对话轮次"))}</strong></div>
                  <div style="margin-top:4px;">“${escapeHtml(text(item.quote || ""))}”</div>
                  <div class="muted" style="margin-top:4px;">V${escapeHtml(text(item.version || "-"))} / 第 ${escapeHtml(text(item.turn_index || "-"))} 轮</div>
                </div>
              `).join("") : `<div class="muted">暂无可引用的学生原话。</div>`}
            </div>
          </div>
          <div style="margin-top:10px;">
            <strong>学习轨迹</strong>
            <div class="muted" style="margin-top:4px;">自动记录学生在不同节点做了什么任务、调用了什么证据，以及产出了什么结果。</div>
            <div style="margin-top:6px;">${trajectoryHtml}</div>
          </div>
        `;
      } catch (_err) {
        $("abilityNarrative").innerHTML = `<div class="muted">学习轨迹叙事渲染失败，已跳过该区域。</div>`;
      }
    }
    function renderStatsCharts(rows) {
      const totals = rows.map(r => Number((((r.system_output || {}).initial_score || {}).weighted_total_100 || 0)));
      const avg = totals.length ? totals.reduce((a, b) => a + b, 0) / totals.length : 0;
      const feedbackCount = rows.filter(r => text(((r.teacher_feedback || {}).feedback_content || "")).trim()).length;
      const riskCount = rows.filter(r => {
        const issues = Array.isArray(((r.system_output || {}).consistency_issues)) ? ((r.system_output || {}).consistency_issues) : [];
        return issues.some(item => text(item.severity) === "高");
      }).length;
      $("statsCount").textContent = String(rows.length);
      $("statsAvgScore").textContent = avg.toFixed(2);
      $("statsFeedbackRate").textContent = rows.length ? `${((feedbackCount / rows.length) * 100).toFixed(1)}%` : "0%";
      $("statsRiskRate").textContent = rows.length ? `${((riskCount / rows.length) * 100).toFixed(1)}%` : "0%";

      const mode = text($("statsMode").value || "all");
      setStatsModeUI(mode);
      renderClassInsights();
      if (mode === "student") {
        const radar = state.studentAbilityProfile || buildStudentAbilityProfileFromRows(rows);
        try {
          renderAbilityNarrative(radar, mode);
        } catch (_err) {
          $("abilityNarrative").innerHTML = `<div class="muted">学情叙事区域渲染失败，但图表统计仍可继续显示。</div>`;
        }
      } else {
        try {
          renderAbilityNarrative(null, mode);
        } catch (_err) {
          $("abilityNarrative").innerHTML = `<div class="muted">学情叙事区域渲染失败，但图表统计仍可继续显示。</div>`;
        }
      }

      if (typeof Plotly === "undefined") {
        renderHtmlFallbackChart("chartScoreDist", "图表组件未加载，暂时无法展示总分分布。");
        renderHtmlFallbackChart("chartDimAvg", "图表组件未加载，暂时无法展示维度平均分。");
        renderHtmlFallbackChart("chartRuleTop5", "图表组件未加载，暂时无法展示规则命中情况。");
        if (mode === "student") {
          renderHtmlFallbackChart("chartStudentRadar", "图表组件未加载，暂时无法展示学生能力雷达图。");
        } else {
          $("chartStudentRadar").innerHTML = "";
        }
        return;
      }

      if (!rows.length) {
        renderPlotlyEmptyChart("chartScoreDist", "总分分布与离散程度", "当前筛选范围内暂无可统计的提交版本。", 100);
        renderPlotlyEmptyChart("chartDimAvg", "维度平均分排序", "当前筛选范围内暂无维度数据。");
        renderPlotlyEmptyChart("chartRuleTop5", "一致性规则命中 Top5", "当前筛选范围内暂无规则命中记录。", 5);
        if (mode === "student") {
          renderPlotlyEmptyChart("chartStudentRadar", "学生能力五维雷达图", "当前学生暂无可用能力画像。");
        } else {
          Plotly.purge("chartStudentRadar");
          $("chartStudentRadar").innerHTML = "";
        }
        return;
      }

      const meanScore = avg;
      const scoreBuckets = [
        { label: "90分及以上", count: totals.filter(v => v >= 90).length, color: "#0f4aa1" },
        { label: "80-89分", count: totals.filter(v => v >= 80 && v < 90).length, color: "#2f6fc0" },
        { label: "70-79分", count: totals.filter(v => v >= 70 && v < 80).length, color: "#5b95df" },
        { label: "60-69分", count: totals.filter(v => v >= 60 && v < 70).length, color: "#8dc0f3" },
        { label: "60分以下", count: totals.filter(v => v < 60).length, color: "#cfe5ff" },
      ].filter(item => item.count > 0);
      Plotly.react("chartScoreDist", [{
        type: "pie",
        labels: scoreBuckets.map(item => item.label),
        values: scoreBuckets.map(item => item.count),
        hole: 0.62,
        sort: false,
        direction: "clockwise",
        marker: {
          colors: scoreBuckets.map(item => item.color),
          line: { color: "#ffffff", width: 2 },
        },
        textinfo: "label+percent",
        textposition: "outside",
        hovertemplate: "%{label}<br>版本数：%{value}<br>占比：%{percent}<extra></extra>",
      }], {
        title: { text: "总分分布", font: { size: 14, color: "#1e293b" } },
        annotations: [
          {
            x: 0.5, y: 0.5, xref: "paper", yref: "paper",
            text: `平均分<br><span style="font-size:24px;"><b>${meanScore.toFixed(1)}</b></span>`,
            showarrow: false,
            font: { size: 13, color: "#0f4aa1" },
            align: "center",
          },
        ],
        paper_bgcolor: "#fff",
        plot_bgcolor: "#fff",
        margin: { l: 32, r: 32, t: 56, b: 32 },
        showlegend: false,
        transition: { duration: 520, easing: "cubic-in-out" },
      }, { displayModeBar: false, responsive: true });

      const dimsForStats = getDimensionNames(state.activeRecord || rows[0] || null);
      const dimAvg = dimsForStats.map(name => {
        const arr = rows.map(r => Number(((((r.system_output || {}).initial_score || {}).dimension_scores || {})[name] || 0)));
        const avgValue = arr.length ? arr.reduce((a, b) => a + b, 0) / arr.length : 0;
        return { name, value: Number(avgValue.toFixed(2)) };
      }).sort((a, b) => b.value - a.value);
      const dimStemX = [];
      const dimStemY = [];
      dimAvg.forEach(item => {
        dimStemX.push(0, item.value, null);
        dimStemY.push(item.name, item.name, null);
      });
      Plotly.react("chartDimAvg", [
        {
          x: dimAvg.map(item => item.value),
          y: dimAvg.map(item => item.name),
          mode: "markers",
          type: "scatter",
          marker: {
            color: dimAvg.map(item => item.value),
            colorscale: [
              [0, "#dbeafe"],
              [0.5, "#60a5fa"],
              [1, "#0f4aa1"],
            ],
            cmin: 0,
            cmax: 10,
            size: 14,
            line: { color: "#ffffff", width: 1.5 },
          },
          hovertemplate: "%{y}：%{x:.2f}/10<extra></extra>",
          showlegend: false,
        },
        {
          x: dimStemX,
          y: dimStemY,
          mode: "lines",
          type: "scatter",
          line: { color: "rgba(96,165,250,0.48)", width: 4 },
          hoverinfo: "skip",
          showlegend: false,
        },
      ], {
        title: { text: "维度平均分排序", font: { size: 14, color: "#1e293b" } },
        xaxis: { range: [0, 10], gridcolor: "#edf2f7", title: "平均分 /10" },
        yaxis: { automargin: true, categoryorder: "array", categoryarray: dimAvg.map(item => item.name).reverse() },
        paper_bgcolor: "#fff",
        plot_bgcolor: "#fff",
        margin: { l: 110, r: 30, t: 52, b: 40 },
        transition: { duration: 520, easing: "cubic-in-out" },
      }, { displayModeBar: false, responsive: true });

      const ruleCounter = {};
      rows.forEach(r => {
        const issues = Array.isArray(((r.system_output || {}).consistency_issues)) ? ((r.system_output || {}).consistency_issues) : [];
        issues.forEach(item => {
          const rid = text(item.rule_id || "").trim();
          if (!rid) return;
          ruleCounter[rid] = (ruleCounter[rid] || 0) + 1;
        });
      });
      const topRules = Object.entries(ruleCounter).sort((a, b) => b[1] - a[1]).slice(0, 5);
      if (!topRules.length) {
        renderPlotlyEmptyChart("chartRuleTop5", "一致性规则命中 Top5", "当前筛选范围内暂无规则命中记录。", 5);
      } else {
        const rankedRules = [...topRules].reverse();
        const rankColors = ["#cfe5ff", "#9ecbff", "#6baef7", "#357fd4", "#0f4aa1"];
        Plotly.react("chartRuleTop5", [{
          x: rankedRules.map(x => x[1]),
          y: rankedRules.map(([ruleId], idx) => `Top${rankedRules.length - idx} · ${ruleId}`),
          type: "bar",
          orientation: "h",
          marker: {
            color: rankColors.slice(0, rankedRules.length),
            line: { color: "#dbe4f0", width: 1 },
          },
          text: rankedRules.map(x => `${x[1]} 次`),
          textposition: "outside",
          cliponaxis: false,
          hovertemplate: "%{y}<br>命中：%{x}<extra></extra>",
        }], {
          title: { text: "一致性规则命中 Top5", font: { size: 14, color: "#1e293b" } },
          xaxis: { gridcolor: "#edf2f7", title: "命中次数" },
          yaxis: { automargin: true },
          paper_bgcolor: "#fff",
          plot_bgcolor: "#fff",
          margin: { l: 110, r: 40, t: 48, b: 45 },
          transition: { duration: 520, easing: "cubic-in-out" },
        }, { displayModeBar: false, responsive: true });
      }

      if (mode === "student") {
        const radar = state.studentAbilityProfile || buildStudentAbilityProfileFromRows(rows);
        if (!radar) {
          renderPlotlyEmptyChart("chartStudentRadar", "学生能力五维雷达图", "当前学生暂无可用能力画像。");
        } else {
          const theta = [...ABILITY_DIMENSIONS, ABILITY_DIMENSIONS[0]];
          const rvals = [...radar.values, radar.values[0]];
          const explainMap = (radar.explain_map && typeof radar.explain_map === "object") ? radar.explain_map : {};
          const texts = ABILITY_DIMENSIONS.map(name => {
            const item = explainMap[name] || {};
            return text(item.evidence_summary || item.reason || "").trim() || text((radar.reasons || [])[ABILITY_DIMENSIONS.indexOf(name)] || "").trim();
          });
          const customdata = [...texts, texts[0] || ""].map((reason) => [reason]);
          Plotly.react("chartStudentRadar", [{
            type: "scatterpolar", theta, r: rvals, fill: "toself",
            line: { color: "#0f4aa1", width: 2.5 }, fillcolor: "rgba(29,140,242,0.22)", marker: { color: "#0f4aa1", size: 7 },
            customdata,
            hovertemplate: "<b>%{theta}</b><br>能力得分：%{r:.2f}/10<br>依据摘要：%{customdata[0]}<extra></extra>",
            hoverlabel: { bgcolor: "#ffffff", bordercolor: "#d8e2ee", font: { color: "#0f172a", size: 12 }, align: "left" },
          }], {
            title: { text: `学生能力五维雷达图：${radar.studentName || "未知学生"} ${radar.studentId ? `(${radar.studentId})` : ""}`, font: { size: 14, color: "#1e293b" } },
            polar: { radialaxis: { visible: true, range: [0, 10], gridcolor: "#edf2f7" } },
            paper_bgcolor: "#fff",
            plot_bgcolor: "#fff",
            margin: { l: 45, r: 30, t: 55, b: 35 },
            showlegend: false,
            transition: { duration: 520, easing: "cubic-in-out" },
          }, { displayModeBar: false, responsive: true });
        }
      } else {
        Plotly.purge("chartStudentRadar");
        $("chartStudentRadar").innerHTML = "";
      }
    }
    async function refreshStats() {
      try {
        setStatsRefreshing(true, "正在拉取数据");
        await shortPause();
        await loadTeacherProfile();
        const res = await api("/teacher/submissions", "GET", {
          actor_role: "teacher",
          actor_user_id: currentTeacherUserId(),
        });
        state.submissionsRows = (res.code === 200 && res.data && Array.isArray(res.data.records)) ? res.data.records : [];
        const mode = text($("statsMode").value || "all");
        setStatsModeUI(mode);
        $("statsScopeText").textContent = mode === "student"
          ? "当前范围：某学生的全部项目"
          : mode === "class"
            ? "当前范围：某一班级的全部项目"
            : mode === "project"
              ? "当前范围：某项目的全部版本"
              : "当前范围：全部已提交版本";
        const rows = filteredStatsRows();
        setStatsRefreshing(true, "正在汇总指标");
        await shortPause(120);
        if (mode === "student") {
          await fetchStudentAbilityProfile(rows);
        } else {
          state.studentAbilityProfile = null;
        }
        setStatsRefreshing(true, mode === "class" ? "正在生成班级洞察" : "正在渲染图表");
        await shortPause(120);
        await fetchClassInsights();
        await fetchInterventionRules();
        renderStatsCharts(rows);
        if (!$("tab-stats").classList.contains("hidden")) resizeStatsPlotsSoon();
      } finally {
        setStatsRefreshing(false);
      }
    }

    async function submitFeedback() {
      if (!state.activeProjectId || !state.activeVersion) { setStatus("feedbackStatus", "请先选择项目版本", "error"); return; }
      const dimScores = {};
      document.querySelectorAll(".dim-score-slider").forEach(el => { dimScores[text(el.getAttribute("data-dim") || "")] = Number(el.value || 0); });
      const payload = {
        project_id: state.activeProjectId,
        version: state.activeVersion,
        actor_role: "teacher",
        actor_user_id: currentTeacherUserId(),
        feedback_content: $("feedbackInput").value || "",
        dimension_scores: dimScores,
        design_score: Number($("designScore").value || 0),
        design_weight: DESIGN_WEIGHT_FIXED,
        design_comment: "",
      };
      setStatus("feedbackStatus", "提交中...");
      const res = await api("/feedback", "POST", payload);
      if (res.code !== 200) { setStatus("feedbackStatus", text(res.msg) || "提交失败", "error"); return; }
      setStatus("feedbackStatus", "教师反馈已保存并回写评分", "ok");
      await loadVersions();
      await refreshStats();
      switchTab("feedback");
    }

    async function rescoreByCompetitionTemplate() {
      if (!state.activeProjectId || !state.activeVersion) {
        setStatus("manageStatus", "请先选择项目版本", "error");
        return;
      }
      const competitionTemplate = text($("teacherCompetitionTemplate").value || "innovation_entrepreneurship").trim();
      setStatus("manageStatus", "按新赛事口径重评分中...");
      const res = await api("/score", "POST", {
        project_id: state.activeProjectId,
        version: state.activeVersion,
        actor_role: "teacher",
        actor_user_id: currentTeacherUserId(),
        text: "",
        competition_template: competitionTemplate,
      });
      if (res.code !== 200) {
        setStatus("manageStatus", text(res.msg) || "重评分失败", "error");
        return;
      }
      setStatus("manageStatus", "赛事口径已切换并完成重评分", "ok");
      await loadVersions();
      await refreshStats();
      switchTab("view");
    }
    async function submitEvidenceByIndex(idx) {
      const row = state.evidenceRows[idx];
      if (!row || !state.activeProjectId || !state.activeVersion) return;
      const payload = { project_id: state.activeProjectId, version: state.activeVersion, actor_role: "teacher", actor_user_id: currentTeacherUserId(), evidence_id: text(row.evidence_id), verify_status: text($(`evStatus${idx}`).value || "待补充"), review_note: text($(`evNote${idx}`).value || "") };
      const res = await api("/review_evidence", "POST", payload);
      if (res.code !== 200) { setStatus("evidenceStatus", text(res.msg) || "审核失败", "error"); return; }
      setStatus("evidenceStatus", `证据 ${payload.evidence_id} 审核完成`, "ok");
      await loadVersions();
      await refreshStats();
      switchTab("evidence");
    }
    async function batchApplyEvidence() {
      if (!state.activeProjectId || !state.activeVersion) { setStatus("evidenceStatus", "请先选择项目版本", "error"); return; }
      const status = text($("evidenceBatchStatus").value || "");
      if (!status) { setStatus("evidenceStatus", "请选择批量状态", "error"); return; }
      if (!state.evidenceRows.length) { setStatus("evidenceStatus", "当前版本暂无证据", "error"); return; }
      const payload = { items: state.evidenceRows.map(r => ({ project_id: state.activeProjectId, version: state.activeVersion, actor_role: "teacher", actor_user_id: currentTeacherUserId(), evidence_id: text(r.evidence_id), verify_status: status, review_note: text($("evidenceBatchNote").value || "") })) };
      setStatus("evidenceStatus", "批量提交中...");
      const res = await api("/review_evidence_batch", "POST", payload);
      if (res.code !== 200) { setStatus("evidenceStatus", text(res.msg) || "批量审核失败", "error"); return; }
      setStatus("evidenceStatus", "批量审核完成", "ok");
      await loadVersions();
      await refreshStats();
      switchTab("evidence");
    }

    async function deleteVersion() {
      if (!state.activeProjectId || !state.activeVersion) { setStatus("manageStatus", "请先选择项目版本", "error"); return; }
      if (!window.confirm(`确认删除 ${state.activeProjectId} 的 V${state.activeVersion} 吗？`)) return;
      setStatus("manageStatus", "删除版本中...");
      const res = await api("/project/delete_version", "POST", { project_id: state.activeProjectId, version: state.activeVersion });
      if (res.code !== 200) { setStatus("manageStatus", text(res.msg) || "删除失败", "error"); return; }
      setStatus("manageStatus", "版本删除成功", "ok");
      await loadProjects();
      await refreshStats();
    }
    async function deleteProject() {
      if (!state.activeProjectId) { setStatus("manageStatus", "请先选择项目", "error"); return; }
      if (!window.confirm(`确认删除项目 ${state.activeProjectId} 的全部版本吗？`)) return;
      setStatus("manageStatus", "删除项目中...");
      const res = await api("/project/delete", "POST", { project_id: state.activeProjectId });
      if (res.code !== 200) { setStatus("manageStatus", text(res.msg) || "删除失败", "error"); return; }
      state.activeProjectId = "";
      state.activeVersion = 0;
      setStatus("manageStatus", "项目删除成功", "ok");
      await loadProjects();
      await refreshStats();
    }
    async function deleteStudentProjects() {
      const studentId = text($("studentDeleteId").value || "").trim();
      const studentName = text($("studentDeleteName").value || "").trim();
      if (!studentId && !studentName) { setStatus("manageStatus", "请至少填写学生ID或姓名", "error"); return; }
      if (!window.confirm("确认删除该学生所有项目吗？此操作不可恢复。")) return;
      setStatus("manageStatus", "删除学生项目中...");
      const res = await api("/student/delete_projects", "POST", { student_id: studentId, student_name: studentName });
      if (res.code !== 200) { setStatus("manageStatus", text(res.msg) || "删除失败", "error"); return; }
      state.activeProjectId = "";
      state.activeVersion = 0;
      setStatus("manageStatus", `删除成功：${text(((res.data || {}).deleted_records) || 0)} 条记录`, "ok");
      await loadProjects();
      await refreshStats();
    }
    async function clearAllProjects() {
      const token = text($("clearAllConfirm").value || "").trim();
      if (token !== "DELETE_ALL") { setStatus("manageStatus", "请输入 DELETE_ALL 作为确认口令", "error"); return; }
      if (!window.confirm("确认一键删除全部项目数据吗？此操作不可恢复。")) return;
      setStatus("manageStatus", "正在清空...");
      const res = await api("/projects/clear_all", "POST", { confirm: token });
      if (res.code !== 200) { setStatus("manageStatus", text(res.msg) || "清空失败", "error"); return; }
      state.activeProjectId = "";
      state.activeVersion = 0;
      $("clearAllConfirm").value = "";
      setStatus("manageStatus", "已清空全部项目数据", "ok");
      await loadProjects();
      await refreshStats();
    }

    function switchTab(tab) {
      document.querySelectorAll(".tab-btn").forEach(btn => btn.classList.toggle("active", btn.dataset.tab === tab));
      ["view", "reasoning", "feedback", "evidence", "stats"].forEach(name => {
        $(`tab-${name}`).classList.toggle("hidden", name !== tab);
      });
      if (tab === "stats") resizeStatsPlotsSoon();
    }
    function bindEvents() {
      document.querySelectorAll(".agent-btn").forEach(btn => btn.addEventListener("click", () => switchAgent(btn.dataset.agent)));
      document.querySelectorAll(".tab-btn").forEach(btn => btn.addEventListener("click", () => switchTab(btn.dataset.tab)));
      document.querySelectorAll("[data-layout-mode]").forEach(btn => {
        btn.addEventListener("click", () => setWorkspaceLayoutMode(btn.dataset.layoutMode || "split"));
      });
      bindIfExists("workspaceDivider", "pointerdown", beginWorkspaceLayoutResize);
      bindIfExists("workspaceDivider", "dblclick", () => {
        if (getEffectiveWorkspaceLayoutMode() !== "split") return;
        setWorkspaceSplitRatio(DEFAULT_WORKSPACE_SPLIT_RATIO);
      });
      window.addEventListener("resize", () => renderWorkspaceLayout());
      bindIfExists("projectSelect", "change", async (e) => {
        state.activeProjectId = e.target.value;
        state.activeVersion = 0;
        await loadVersions();
        syncConversationScopeForAllAgents();
      });
      bindIfExists("versionSelect", "change", async () => {
        state.activeVersion = Number($("versionSelect").value || 0);
        syncActiveRecord();
        await loadEvidence();
        renderBoard();
        syncConversationScopeForAllAgents();
      });

      bindIfExists("sendBtn", "click", async () => {
        const q = $("chatInput").value.trim();
        if (!q) return;
        $("chatInput").value = "";
        setStatus("leftStatus", "生成中...");
        try { await ask(q); } catch (e) { setStatus("leftStatus", e.message || "请求失败", "error"); }
      });
      bindIfExists("chatInput", "keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key === "Enter") $("sendBtn").click(); });
      bindIfExists("clearChatBtn", "click", () => {
        beginFreshConversation(state.agent, { render: true });
        setStatus("leftStatus", "已开始新会话", "ok");
      });
      bindIfExists("worklogToggleBtn", "click", () => {
        setConversationDrawerOpen(!state.conversationDrawerOpen);
      });
      bindIfExists("worklogBackBtn", "click", () => {
        if (state.conversationDrawerView === "detail") {
          showConversationDrawerVisits(state.conversationDrawerProjectKey);
          return;
        }
        showConversationDrawerProjects();
      });
      bindIfExists("worklogCloseBtn", "click", () => {
        setConversationDrawerOpen(false);
      });
      bindIfExists("worklogNewChatBtn", "click", () => {
        beginFreshConversation(state.agent, { render: true });
        if (getEffectiveWorkspaceLayoutMode() === "right-focus") {
          setWorkspaceLayoutMode("split");
        }
        setConversationDrawerOpen(false);
        setStatus("leftStatus", "已开始新对话", "ok");
      });
      bindIfExists("worklogFilterBar", "click", (e) => {
        const filterBtn = e.target.closest("[data-worklog-filter]");
        if (!filterBtn) return;
        setConversationDrawerFilter(filterBtn.dataset.worklogFilter || "all");
      });
      bindIfExists("agentTips", "click", (e) => {
        const exampleBtn = e.target.closest("[data-agent-example-index]");
        if (!exampleBtn) return;
        applyAgentExample(exampleBtn.dataset.agentExampleIndex || "");
      });
      bindIfExists("worklogList", "click", (e) => {
        const removeGroupBtn = e.target.closest("[data-worklog-remove-group]");
        if (removeGroupBtn) {
          removeConversationProjectGroup(removeGroupBtn.dataset.worklogRemoveGroup || "");
          return;
        }
        const removeVisitBtn = e.target.closest("[data-worklog-remove-visit]");
        if (removeVisitBtn) {
          removeConversationVisitGroup(removeVisitBtn.dataset.worklogProject || "", removeVisitBtn.dataset.worklogRemoveVisit || "");
          return;
        }
        const removeBtn = e.target.closest("[data-worklog-remove]");
        if (removeBtn) {
          removeConversationFromDrawer(removeBtn.dataset.worklogAgent || "", removeBtn.dataset.worklogRemove || "");
          return;
        }
        const visitCard = e.target.closest("[data-worklog-visit]");
        if (visitCard) {
          openConversationVisitGroup(visitCard.dataset.worklogProject || "", visitCard.dataset.worklogVisit || "").catch((error) => {
            setStatus("leftStatus", error && error.message ? error.message : "时间记录打开失败", "error");
          });
          return;
        }
        const projectCard = e.target.closest("[data-worklog-project]");
        if (projectCard) {
          openConversationProjectGroup(projectCard.dataset.worklogProject || "").catch((error) => {
            setStatus("leftStatus", error && error.message ? error.message : "项目记录打开失败", "error");
          });
          return;
        }
        const card = e.target.closest("[data-worklog-open]");
        if (!card) return;
        openConversationFromDrawer(card.dataset.worklogAgent || "", card.dataset.worklogOpen || "").catch((error) => {
          setStatus("leftStatus", error && error.message ? error.message : "工作记录打开失败", "error");
        });
      });
      bindIfExists("worklogList", "keydown", (e) => {
        if (e.key !== "Enter" && e.key !== " ") return;
        if (e.target.closest("[data-worklog-remove-group]") || e.target.closest("[data-worklog-remove-visit]") || e.target.closest("[data-worklog-remove]")) return;
        const visitCard = e.target.closest("[data-worklog-visit]");
        if (visitCard) {
          e.preventDefault();
          openConversationVisitGroup(visitCard.dataset.worklogProject || "", visitCard.dataset.worklogVisit || "").catch((error) => {
            setStatus("leftStatus", error && error.message ? error.message : "时间记录打开失败", "error");
          });
          return;
        }
        const projectCard = e.target.closest("[data-worklog-project]");
        if (projectCard) {
          e.preventDefault();
          openConversationProjectGroup(projectCard.dataset.worklogProject || "").catch((error) => {
            setStatus("leftStatus", error && error.message ? error.message : "项目记录打开失败", "error");
          });
          return;
        }
        const card = e.target.closest("[data-worklog-open]");
        if (!card) return;
        e.preventDefault();
        openConversationFromDrawer(card.dataset.worklogAgent || "", card.dataset.worklogOpen || "").catch((error) => {
          setStatus("leftStatus", error && error.message ? error.message : "工作记录打开失败", "error");
        });
      });

      bindIfExists("designScore", "input", () => { const label = $("designScoreLabel"); if (label) label.textContent = Number($("designScore").value || 0).toFixed(1); });
      bindIfExists("feedbackInput", "input", () => {
        const raw = $("feedbackInput").value || "";
        if (raw.trim()) {
          $("feedbackLiveRender").innerHTML = renderMarkdown(raw);
          $("feedbackLiveRender").classList.remove("hidden");
        } else {
          $("feedbackLiveRender").innerHTML = "";
          $("feedbackLiveRender").classList.add("hidden");
        }
      });
      bindIfExists("submitFeedbackBtn", "click", submitFeedback);
      bindIfExists("teacherRescoreBtn", "click", rescoreByCompetitionTemplate);

      bindIfExists("evidenceTableWrap", "click", async (evt) => {
        const target = evt.target;
        if (!(target instanceof HTMLElement)) return;
        if (!target.classList.contains("evidence-save-btn")) return;
        const idx = Number(target.dataset.idx || -1);
        if (idx < 0) return;
        await submitEvidenceByIndex(idx);
      });
      bindIfExists("evidenceBatchApplyBtn", "click", batchApplyEvidence);

      bindIfExists("deleteVersionBtn", "click", deleteVersion);
      bindIfExists("deleteProjectBtn", "click", deleteProject);
      bindIfExists("deleteStudentBtn", "click", deleteStudentProjects);
      bindIfExists("clearAllBtn", "click", clearAllProjects);

      bindIfExists("refreshStatsBtn", "click", refreshStats);
      bindIfExists("saveInterventionBtn", "click", saveInterventionRule);
      bindIfExists("cancelInterventionEditBtn", "click", () => resetInterventionRuleForm(true));
      bindIfExists("refreshInterventionBtn", "click", fetchInterventionRules);
      bindIfExists("interventionRulesBoard", "click", handleInterventionRulesBoardClick);
      bindIfExists("statsMode", "change", () => { setStatsModeUI($("statsMode").value); refreshStats(); });
      bindIfExists("statsStudentKeyword", "input", () => {
        const mode = $("statsMode").value;
        if (mode === "student" || mode === "class") refreshStats();
      });
      bindIfExists("statsProjectSelect", "change", () => { if ($("statsMode").value === "project") refreshStats(); });

      // 团队协作动态
      bindIfExists("evaluateTeamBtn", "click", evaluateTeamCollaboration);
      bindIfExists("notificationCloseBtn", "click", closeNotificationModal);
    }
    let currentTeamId = "";
    async function loadTeamInfo(projectId) {
      if (!projectId) {
        $("teamActions").style.display = "none";
        const logEl = $("teamActivityLog");
        if (logEl) logEl.innerHTML = "<div class='muted'>暂无活动日志</div>";
        return;
      }
      const res = await api(`/team/info_by_project/${encodeURIComponent(projectId)}`, "GET");
      if (res.code === 200 && res.data) {
        const team = res.data;
        currentTeamId = team.team_id || "";
        $("teamActions").style.display = "block";
        
        // 加载活动日志
        const actRes = await api(`/team/activities/${currentTeamId}`, "GET", { project_id: projectId });
        if (actRes.code === 200 && actRes.data && Array.isArray(actRes.data.activities)) {
          if (actRes.data.activities.length === 0) {
            const logEl = $("teamActivityLog");
            if (logEl) logEl.innerHTML = "<div class='muted'>暂无活动日志</div>";
          } else {
            const logEl = $("teamActivityLog");
            if (logEl) logEl.innerHTML = actRes.data.activities.map(a => 
              `<div style="padding:4px 0;border-bottom:1px solid #eee;">
                <span class="muted">${escapeHtml(a.time || "")}</span>
                <strong>${escapeHtml(a.action || "")}</strong>
                <span>${escapeHtml(a.actor || "")}</span>
                <span class="muted">${escapeHtml(a.detail || "")}</span>
              </div>`
            ).join("");
          }
        } else {
          const logEl = $("teamActivityLog");
          if (logEl) logEl.innerHTML = "<div class='muted'>暂无活动日志</div>";
        }
      } else {
        $("teamActions").style.display = "none";
        const logEl = $("teamActivityLog");
        if (logEl) logEl.innerHTML = "<div class='muted'>该项目未关联团队</div>";
      }
    }

    async function evaluateTeamCollaboration() {
      if (!currentTeamId) {
        alert("请先选择有团队的项目");
        return;
      }
      $("teamEvalResult").innerHTML = "<div class='muted'>评估中...</div>";
      const res = await api("/team/evaluate_collaboration", "POST", { team_id: currentTeamId });
      if (res.code === 200 && res.data) {
        const evalData = res.data;
        $("teamEvalResult").innerHTML = `
          <div class="card" style="margin:0;">
            <div><strong>协作质量评分：</strong>${escapeHtml(text(evalData.collaboration_score || "-"))}/10</div>
            <div><strong>评估等级：</strong>${escapeHtml(text(evalData.evaluation || "-"))}</div>
            <div><strong>活跃度：</strong>成员 ${escapeHtml(text(evalData.member_count || 0))} 人 / 项目 ${escapeHtml(text(evalData.project_count || 0))} 个 / 动态 ${escapeHtml(text(evalData.activity_count || 0))} 条</div>
          </div>
        `;
      } else {
        $("teamEvalResult").innerHTML = `<div class='muted'>评估失败：${escapeHtml(res.msg || "未知错误")}</div>`;
      }
    }

    async function bootstrap() {
      const sessionUser = await fetchTeacherSessionIdentity();
      if (!sessionUser) {
        window.location.href = "/teacher-workbench";
        return;
      }
      state.sessionUser = sessionUser;
      state.teacherUserId = sessionUser.userId;
      state.teacherUserName = sessionUser.userName;
      ensureConversationVisitContext(state.teacherUserId, { forceNew: true });
      if (window.location.search) {
        window.history.replaceState({}, "", "/teacher-workbench/app");
      }
      state.layoutMode = loadWorkspaceLayoutMode();
      state.splitRatio = loadWorkspaceSplitRatio();
      loadConversationArchive(true);
      state.conversationAutoRestore = { teacher_helper: false, evaluator: false };
      ["teacher_helper", "evaluator"].forEach((agent) => clearConversationStateForAgent(agent, { render: false }));
      await loadRubricConfig();
      bindEvents();
      renderInterventionFormState();
      renderWorkspaceLayout();
      switchAgent("evaluator");
      switchTab("view");
      $("feedbackLiveRender").innerHTML = "";
      $("feedbackLiveRender").classList.add("hidden");
      renderChat();
      renderConversationHistory(state.agent);
      await loadProjects();
      syncConversationScopeForAllAgents();
      await refreshStats();
      window.setInterval(() => { checkTeacherNotifications().catch(() => {}); }, 30000);
    }
    bootstrap();
  
