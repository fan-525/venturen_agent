
    (function () {
      try {
        var params = new URLSearchParams(window.location.search || "");
        var hasQuery = !!(String(params.get("student_name") || "").trim() && String(params.get("student_id") || "").trim());
        var raw = window.localStorage.getItem("venture_agent_student_entry_v1") || "";
        var hasSaved = false;
        if (raw) {
          var parsed = JSON.parse(raw);
          hasSaved = !!(String((parsed || {}).student_name || "").trim() && String((parsed || {}).student_id || "").trim());
        }
        document.documentElement.classList.add(hasQuery || hasSaved ? "preload-app" : "preload-entry");
      } catch (_e) {
        document.documentElement.classList.add("preload-entry");
      }
    })();
  </script>
  <script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
  <script src="https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js"></script>
  <style>
    :root {
      --bg: #f5f7fa;
      --panel: #ffffff;
      --line: #d7dee7;
      --text: #162033;
      --muted: #617084;
      --primary: #30465b;
      --primary-soft: #edf2f7;
      --danger: #c2413b;
      --ok: #2f7a55;
    }
    * { box-sizing: border-box; }
    html, body { height: 100%; }
    html.preload-app #entryScreen { display: none !important; }
    html.preload-app #workspaceApp.hidden { display: grid !important; }
    html.preload-entry #workspaceApp.hidden { display: none !important; }
    body {
      margin: 0;
      font-family: "PingFang SC", "Microsoft YaHei", "Noto Sans SC", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color: var(--text);
      background:
        radial-gradient(1200px 400px at 10% -10%, rgba(216, 224, 234, 0.86) 0%, rgba(216,224,234,0) 65%),
        radial-gradient(900px 320px at 100% 0%, rgba(230, 235, 241, 0.92) 0%, rgba(230,235,241,0) 60%),
        var(--bg);
    }
    body.is-resizing-layout {
      cursor: col-resize;
      user-select: none;
    }
    body.has-identity .app {
      height: calc(100vh - 92px);
      min-height: 0;
    }
    .app {
      position: relative;
      height: 100%;
      padding: 16px;
      display: grid;
      grid-template-columns: minmax(340px, 46%) 14px minmax(360px, 1fr);
      gap: 12px;
      align-items: stretch;
    }
    .app.layout-split {
      gap: 12px;
    }
    .app.layout-left-focus {
      grid-template-columns: minmax(0, 1fr) 0 0;
      gap: 0;
    }
    .app.layout-right-focus {
      grid-template-columns: 0 0 minmax(0, 1fr);
      gap: 0;
    }
    .app.layout-left-focus .divider,
    .app.layout-right-focus .divider {
      display: none;
    }
    .identity-dock {
      position: sticky;
      top: 10px;
      z-index: 12;
      margin: 12px 12px 0;
      border: 1px solid rgba(215, 222, 231, 0.88);
      border-radius: 14px;
      background: rgba(248, 250, 252, 0.88);
      backdrop-filter: blur(12px);
      box-shadow: 0 10px 24px rgba(15, 23, 42, 0.04);
      padding: 9px 14px;
      display: grid;
      grid-template-columns: minmax(220px, 1.2fr) minmax(0, 2fr);
      gap: 12px;
      align-items: center;
    }
    .identity-dock.hidden {
      display: none !important;
    }
    .identity-name {
      font-size: 15px;
      font-weight: 700;
      color: var(--text);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .identity-pills {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      justify-content: flex-end;
    }
    .identity-pill {
      display: inline-flex;
      align-items: center;
      min-height: 28px;
      padding: 4px 10px;
      border-radius: 999px;
      background: rgba(237, 242, 247, 0.8);
      border: 1px solid #dde4ec;
      color: #43566a;
      font-size: 11px;
      line-height: 1.4;
    }
    .divider {
      position: relative;
      background: transparent;
      border-radius: 999px;
      cursor: col-resize;
      touch-action: none;
    }
    .divider::before {
      content: "";
      position: absolute;
      inset: 0;
      border-radius: 999px;
      background: linear-gradient(180deg, rgba(230, 236, 243, 0.36) 0%, rgba(230, 236, 243, 0.82) 22%, rgba(230, 236, 243, 0.82) 78%, rgba(230, 236, 243, 0.36) 100%);
    }
    .divider::after {
      content: "⋮";
      position: absolute;
      left: 50%;
      top: 50%;
      transform: translate(-50%, -50%);
      width: 14px;
      height: 48px;
      border-radius: 999px;
      background: linear-gradient(180deg, #ffffff 0%, #f3f7fb 100%);
      border: 1px solid #d8e2ee;
      box-shadow: 0 8px 18px rgba(15, 23, 42, 0.08);
      color: #8aa0b8;
      font-size: 16px;
      line-height: 46px;
      text-align: center;
      letter-spacing: -1px;
    }
    .divider:hover::after,
    .divider.is-dragging::after {
      color: #587392;
      border-color: #bfd0e2;
      box-shadow: 0 12px 24px rgba(58, 88, 122, 0.14);
    }
    .workspace-layout-switch {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      padding: 0;
      border-radius: 999px;
      background: transparent;
      border: 0;
      flex-wrap: wrap;
    }
    .layout-mode-btn {
      border: 0;
      border-radius: 999px;
      padding: 7px 12px;
      background: transparent;
      color: #44586d;
      font-size: 11px;
      font-weight: 700;
      cursor: pointer;
      transition: background .18s ease, color .18s ease, box-shadow .18s ease;
      letter-spacing: 0.1px;
    }
    .layout-mode-btn:hover {
      background: rgba(255, 255, 255, 0.78);
      color: #203247;
    }
    .layout-mode-btn.active {
      background: linear-gradient(180deg, #ffffff 0%, #f7fbff 100%);
      color: #10253e;
      box-shadow: 0 4px 12px rgba(15, 23, 42, 0.08);
    }
    .workspace-layout-switch-inline {
      padding: 2px;
      border-radius: 999px;
      background: #f2f6fa;
      border: 1px solid #dde5ee;
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.55);
    }
    .workspace-layout-switch-inline .layout-mode-btn {
      padding: 5px 10px;
      font-size: 11px;
    }
    .workspace-layout-switch-inline .layout-mode-btn.active {
      box-shadow: 0 3px 8px rgba(15, 23, 42, 0.08);
    }
    .panel {
      border: 1px solid var(--line);
      border-radius: 14px;
      background: var(--panel);
      box-shadow: 0 10px 32px rgba(15, 23, 42, 0.04);
      min-height: 0;
      min-width: 0;
      display: flex;
      flex-direction: column;
      overflow: hidden;
      transition: border-color .18s ease, box-shadow .18s ease, transform .18s ease;
    }
    #leftPane {
      position: relative;
      grid-row: 1;
      grid-column: 1;
    }
    #rightPane {
      position: relative;
      grid-row: 1;
      grid-column: 3;
    }
    .divider {
      grid-row: 1;
      grid-column: 2;
    }
    .panel.is-collapsed {
      background: transparent;
      border-color: transparent;
      box-shadow: none;
      pointer-events: none;
    }
    .panel.is-collapsed > * {
      display: none !important;
    }
    .panel-head {
      padding: 14px 16px 10px;
      border-bottom: 1px solid #edf2f7;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }
    .panel-head-board {
      flex-direction: column;
      align-items: stretch;
    }
    .panel-title-block {
      min-width: 0;
    }
    .board-head-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
    }
    .title { font-size: 16px; font-weight: 700; }
    .muted { color: var(--muted); font-size: 12px; }
    .pane-head-actions {
      display: inline-flex;
      align-items: center;
      justify-content: flex-end;
      gap: 10px;
      flex-wrap: wrap;
    }
    .agent-switch {
      display: inline-flex;
      border: 1px solid var(--line);
      border-radius: 999px;
      padding: 2px;
      background: #fff;
      gap: 2px;
    }
    .agent-btn {
      border: 0;
      border-radius: 999px;
      padding: 8px 14px;
      background: transparent;
      cursor: pointer;
      font-size: 13px;
      color: #3a4758;
    }
    .agent-btn.active {
      background: var(--primary);
      color: #fff;
      font-weight: 600;
    }
    .left-body {
      flex: 1 1 auto;
      padding: 12px;
      min-height: 0;
      display: grid;
      grid-template-rows: auto minmax(0, 1fr) auto auto;
      gap: 10px;
      position: relative;
      overflow: hidden;
    }
    .agent-workbench {
      border: 1px solid #e6edf5;
      border-radius: 12px;
      background: linear-gradient(180deg, #ffffff 0%, #fbfdff 100%);
      padding: 7px 9px;
      display: grid;
      gap: 6px;
    }
    .agent-workbench-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
    }
    .agent-workbench-title {
      font-size: 12px;
      font-weight: 700;
      color: #122033;
    }
    .agent-workbench-note {
      font-size: 10px;
      color: var(--muted);
      line-height: 1.4;
    }
    .agent-workbench-agent {
      display: grid;
      gap: 4px;
    }
    .agent-workbench-inline {
      display: grid;
      gap: 6px;
      padding: 2px 0 0;
    }
    .agent-workbench-inline.learning {
      gap: 5px;
    }
    .agent-workbench-toggle {
      border: 1px solid #dbe5f0;
      border-radius: 999px;
      background: #fff;
      color: #203247;
      padding: 3px 9px;
      font-size: 11px;
      line-height: 1.2;
      cursor: pointer;
    }
    .agent-workbench-compact {
      border: 1px solid #e8eef5;
      border-radius: 10px;
      background: #fff;
      padding: 7px 8px;
      display: grid;
      gap: 4px;
    }
    .agent-workbench-compact.learning {
      gap: 5px;
      padding: 6px 7px;
    }
    .agent-compact-agent {
      font-size: 10px;
      color: #617084;
      line-height: 1.35;
    }
    .agent-compact-top {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
    }
    .agent-compact-name {
      font-size: 11px;
      font-weight: 700;
      color: #122033;
    }
    .agent-compact-desc {
      font-size: 10px;
      color: #526274;
      line-height: 1.35;
    }
    .agent-compact-inline {
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
    }
    .agent-compact-note {
      font-size: 10px;
      color: #617084;
      line-height: 1.35;
    }
    .agent-mode-shell {
      display: grid;
      gap: 8px;
    }
    .agent-mode-list {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }
    .agent-mode-btn {
      border: 1px solid #d8e2ee;
      border-radius: 999px;
      background: #fff;
      color: #334155;
      padding: 4px 9px;
      font-size: 11px;
      line-height: 1.2;
      cursor: pointer;
    }
    .agent-mode-btn.active {
      background: #eef4fb;
      border-color: #b8cade;
      color: #10233b;
      font-weight: 700;
    }
    .agent-summary-card {
      border: 1px solid #e6edf5;
      border-radius: 10px;
      background: #fff;
      padding: 8px;
      display: grid;
      gap: 6px;
    }
    .agent-summary-head {
      display: flex;
      align-items: baseline;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
    }
    .agent-summary-name {
      font-size: 12px;
      font-weight: 700;
      color: #122033;
    }
    .agent-summary-tag {
      font-size: 10px;
      color: #4f6480;
      background: #f3f7fb;
      border: 1px solid #dce6f1;
      border-radius: 999px;
      padding: 3px 8px;
    }
    .agent-summary-desc {
      font-size: 11px;
      color: #415266;
      line-height: 1.5;
    }
    .agent-summary-inline {
      display: grid;
      gap: 6px;
    }
    .agent-summary-row {
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
    }
    .agent-summary-label {
      font-size: 10px;
      color: #607184;
      white-space: nowrap;
    }
    .agent-output-chip {
      display: inline-flex;
      align-items: center;
      min-height: 22px;
      padding: 2px 8px;
      border-radius: 999px;
      background: #f4f8fc;
      border: 1px solid #dde7f2;
      color: #30465b;
      font-size: 10px;
      line-height: 1.2;
    }
    .agent-inline-note {
      font-size: 10px;
      color: #6a7a8c;
      line-height: 1.35;
    }
    .agent-inline-lead {
      font-size: 11px;
      color: #344658;
      line-height: 1.45;
    }
    .agent-addon-panel {
      border: 1px dashed #d9e5f2;
      border-radius: 10px;
      background: #fbfdff;
      padding: 7px 8px;
      display: grid;
      gap: 6px;
    }
    .agent-quick-actions {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }
    .agent-quick-actions.compact {
      gap: 5px;
    }
    .agent-quick-btn {
      border: 1px solid #dbe5f0;
      border-radius: 999px;
      background: #fff;
      color: #203247;
      padding: 5px 9px;
      font-size: 11px;
      line-height: 1.2;
      cursor: pointer;
    }
    .agent-quick-btn.compact {
      padding: 4px 8px;
      font-size: 10px;
    }
    .agent-quick-btn:hover {
      background: #f7fafe;
    }
    .agent-preview-label {
      font-size: 10px;
      color: var(--muted);
      margin-bottom: -1px;
    }
    .judge-timer {
      border: 1px solid #e4eaf2;
      border-radius: 11px;
      background: rgba(251, 253, 255, 0.88);
      backdrop-filter: blur(8px);
      box-shadow: 0 8px 18px rgba(15, 23, 42, 0.06);
      padding: 7px 8px;
      display: grid;
      gap: 4px;
      position: absolute;
      right: 10px;
      bottom: 14px;
      width: min(180px, calc(100% - 20px));
      z-index: 8;
      transform: translate(0px, 0px);
      transition: box-shadow 0.2s ease, background 0.2s ease;
    }
    .judge-timer.hidden {
      display: none !important;
    }
    .judge-timer.dragging {
      box-shadow: 0 14px 28px rgba(15, 23, 42, 0.12);
      background: rgba(255, 255, 255, 0.96);
    }
    .judge-timer-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
      cursor: grab;
      user-select: none;
      touch-action: none;
    }
    .judge-timer.dragging .judge-timer-head {
      cursor: grabbing;
    }
    .judge-timer-title {
      font-size: 10px;
      font-weight: 700;
      color: #122033;
    }
    .judge-timer-badge {
      display: inline-flex;
      align-items: center;
      min-height: 22px;
      padding: 2px 8px;
      border-radius: 999px;
      background: #eef3f8;
      border: 1px solid #d9e3ee;
      color: #41556a;
      font-size: 10px;
      font-weight: 600;
    }
    .judge-timer-badge.running {
      background: #eefbf3;
      border-color: #c9ebd4;
      color: #1e6a43;
    }
    .judge-timer-badge.paused {
      background: #f6f7f9;
      border-color: #d7dee7;
      color: #556577;
    }
    .judge-timer-badge.warning {
      background: #fff8eb;
      border-color: #f3d39b;
      color: #b26b00;
    }
    .judge-timer-badge.ended {
      background: #fff3f2;
      border-color: #f0c9c6;
      color: #b5473b;
    }
    .judge-timer-clock {
      font-size: 17px;
      font-weight: 800;
      letter-spacing: 0.4px;
      color: #0f172a;
      font-variant-numeric: tabular-nums;
      line-height: 1.1;
    }
    .judge-timer-main {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }
    .judge-timer-config {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      flex: 0 0 auto;
    }
    .judge-timer-config input {
      width: 40px;
      min-width: 40px;
      height: 24px;
      padding: 3px 5px;
      border-radius: 8px;
      border: 1px solid #d9e3ee;
      background: #fff;
      color: #122033;
      font-size: 12px;
      text-align: center;
    }
    .judge-timer-config span {
      font-size: 10px;
      color: #617084;
      white-space: nowrap;
    }
    .judge-timer-clock.warning {
      color: #b26b00;
    }
    .judge-timer-clock.ended {
      color: #b5473b;
    }
    .judge-timer-desc {
      font-size: 9px;
      color: #617084;
      line-height: 1.35;
    }
    .judge-timer-track {
      width: 100%;
      height: 8px;
      border-radius: 999px;
      background: #e8eef5;
      overflow: hidden;
    }
    .judge-timer-fill {
      width: 0%;
      height: 100%;
      border-radius: inherit;
      background: linear-gradient(90deg, #30465b 0%, #4f6b83 100%);
      transition: width 0.8s linear;
    }
    .judge-timer-fill.warning {
      background: linear-gradient(90deg, #f0b24d 0%, #d5891c 100%);
    }
    .judge-timer-fill.ended {
      background: linear-gradient(90deg, #de6b63 0%, #c2413b 100%);
    }
    .judge-timer-actions {
      display: flex;
      gap: 6px;
      flex-wrap: wrap;
    }
    .judge-timer-actions button {
      min-height: 24px;
      padding: 3px 6px;
      font-size: 10px;
      border-radius: 8px;
      flex: 1 1 0;
    }
    .chat-box {
      border: 1px solid #e6edf5;
      border-radius: 12px;
      background: #fbfdff;
      padding: 10px;
      overflow: auto;
      min-height: 0;
    }
    .msg { margin: 8px 0; display: flex; }
    .msg.user { justify-content: flex-end; }
    .bubble {
      max-width: 88%;
      padding: 10px 12px;
      border-radius: 12px;
      font-size: 13px;
      line-height: 1.6;
      white-space: pre-wrap;
      word-break: break-word;
      border: 1px solid #e7edf5;
    }
    .msg.user .bubble { background: #111827; color: #fff; border-color: #111827; }
    .msg.assistant .bubble { background: #fff; color: #0f172a; }
    .msg.assistant {
      flex-direction: column;
      align-items: flex-start;
      gap: 6px;
    }
    .thinking-trace {
      max-width: 88%;
      min-width: min(420px, 100%);
      border: 1px solid #dbe7f4;
      border-radius: 12px;
      background: linear-gradient(180deg, #f7fbff 0%, #ffffff 100%);
      box-shadow: 0 8px 20px rgba(15, 23, 42, 0.04);
      overflow: hidden;
    }
    .thinking-trace.pending {
      border-color: #cfe0f4;
      background: linear-gradient(180deg, #f4f9ff 0%, #ffffff 100%);
    }
    .thinking-trace-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: 8px 10px;
      cursor: pointer;
    }
    .thinking-trace-title {
      display: flex;
      align-items: center;
      gap: 8px;
      min-width: 0;
    }
    .thinking-trace-dot {
      width: 9px;
      height: 9px;
      border-radius: 50%;
      background: #3c648b;
      flex: 0 0 auto;
    }
    .thinking-trace.pending .thinking-trace-dot {
      background: #5d7d9d;
    }
    .thinking-trace-label {
      font-size: 11px;
      font-weight: 700;
      color: #16304a;
    }
    .thinking-trace-summary {
      font-size: 10px;
      color: #5a6d83;
      line-height: 1.35;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      max-width: 100%;
    }
    .thinking-trace-chevron {
      font-size: 11px;
      color: #5c6f85;
      flex: 0 0 auto;
    }
    .thinking-trace-body {
      border-top: 1px solid #e8f0f8;
      padding: 8px 10px 10px;
      display: grid;
      gap: 6px;
    }
    .thinking-trace-row {
      display: grid;
      grid-template-columns: 18px 1fr;
      gap: 8px;
      align-items: start;
    }
    .thinking-trace-index {
      width: 18px;
      height: 18px;
      border-radius: 50%;
      background: #e8f0f8;
      color: #33506d;
      font-size: 10px;
      font-weight: 700;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      margin-top: 1px;
    }
    .thinking-trace-row.done .thinking-trace-index {
      background: #d9e8f7;
      color: #16304a;
    }
    .thinking-trace-step {
      font-size: 11px;
      font-weight: 700;
      color: #18314b;
      line-height: 1.35;
    }
    .thinking-trace-detail {
      margin-top: 2px;
      font-size: 10px;
      color: #62758a;
      line-height: 1.45;
    }
    .assistant-support {
      max-width: 88%;
      display: grid;
      gap: 6px;
      margin-top: -2px;
    }
    .assistant-support-row {
      display: flex;
      align-items: flex-start;
      gap: 8px;
      flex-wrap: wrap;
    }
    .assistant-support-label {
      font-size: 10px;
      color: #738396;
      line-height: 1.6;
      white-space: nowrap;
      padding-top: 3px;
    }
    .assistant-support-chips,
    .assistant-support-actions {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      min-width: 0;
    }
    .assistant-support-chip {
      display: inline-flex;
      align-items: center;
      min-height: 22px;
      padding: 2px 8px;
      border-radius: 999px;
      background: #f6f9fc;
      border: 1px solid #e1e9f2;
      color: #3a4a5d;
      font-size: 10px;
      line-height: 1.25;
    }
    .assistant-support-btn {
      border: 1px solid #d6e1ed;
      border-radius: 999px;
      background: #fff;
      color: #203247;
      padding: 4px 10px;
      font-size: 11px;
      line-height: 1.2;
      cursor: pointer;
      transition: background 0.18s ease, border-color 0.18s ease, transform 0.18s ease;
    }
    .assistant-support-btn:hover {
      background: #f7fbff;
      border-color: #bfd1e3;
      transform: translateY(-1px);
    }
    .action-row {
      display: grid;
      grid-template-columns: auto auto 1fr;
      gap: 8px;
      align-items: center;
    }
    .action-meta {
      min-width: 0;
      display: grid;
      gap: 2px;
      align-content: center;
    }
    .shortcut-hint {
      color: var(--muted);
      font-size: 11px;
      line-height: 1.2;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    button, .btn {
      border: 1px solid var(--line);
      background: #fff;
      border-radius: 10px;
      padding: 9px 11px;
      font-size: 13px;
      cursor: pointer;
      color: #1f2a3a;
    }
    button:hover, .btn:hover { background: #f7fafd; }
    .btn-primary { background: var(--primary); color: #fff; border-color: var(--primary); }
    .btn-primary:hover { filter: brightness(1.05); }
    .input-wrap { display: grid; grid-template-columns: 1fr auto; gap: 8px; }
    textarea, input, select {
      width: 100%;
      border: 1px solid var(--line);
      border-radius: 10px;
      padding: 10px;
      font-size: 13px;
      outline: none;
      background: #fff;
      color: var(--text);
    }
    textarea:focus, input:focus, select:focus { border-color: #9ab4d6; box-shadow: 0 0 0 3px rgba(50, 113, 194, 0.12); }
    .status {
      font-size: 12px;
      color: var(--muted);
      min-height: 18px;
    }
    .status.error { color: var(--danger); }
    .status.ok { color: var(--ok); }
    .right-head-controls {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
      width: 100%;
    }
    .timeline {
      padding: 8px 16px 0;
      display: flex;
      gap: 6px;
      overflow-x: auto;
      white-space: nowrap;
    }
    .chip {
      border: 1px solid #d8e2ee;
      background: #f8fbff;
      color: #334155;
      border-radius: 999px;
      padding: 4px 10px;
      font-size: 12px;
    }
    .chip.active { border-color: #111827; background: #eef3fa; font-weight: 600; }
    .tabs {
      display: flex;
      gap: 6px;
      padding: 10px 16px;
      border-bottom: 1px solid #edf2f7;
      flex-wrap: wrap;
    }
    .tab-btn {
      border-radius: 999px;
      padding: 6px 12px;
      font-size: 12px;
      border: 1px solid var(--line);
      background: #fff;
    }
    .tab-btn.active { background: var(--primary-soft); border-color: #bccde4; color: #0f172a; font-weight: 600; }
    .tab-more {
      position: relative;
    }
    .tab-more-toggle::after {
      content: "▾";
      margin-left: 6px;
      font-size: 10px;
      color: #64748b;
    }
    .tab-more-menu {
      position: absolute;
      top: calc(100% + 8px);
      right: 0;
      z-index: 20;
      min-width: 164px;
      padding: 8px;
      border-radius: 14px;
      border: 1px solid #dbe5f0;
      background: rgba(255, 255, 255, 0.98);
      box-shadow: 0 18px 32px rgba(15, 23, 42, 0.1);
      display: grid;
      gap: 6px;
      backdrop-filter: blur(10px);
    }
    .tab-more-item {
      width: 100%;
      text-align: left;
      border: 1px solid #edf2f7;
      background: #fff;
      border-radius: 10px;
      padding: 8px 10px;
      font-size: 12px;
      color: #334155;
    }
    .tab-more-item.active {
      background: #eef4ff;
      border-color: #c7d9f6;
      color: #0f172a;
      font-weight: 600;
    }
    .tab-content {
      padding: 14px 16px 16px;
      overflow-y: auto;
      overflow-x: hidden;
      min-height: 0;
      flex: 1;
    }
    .hidden { display: none !important; }
    .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    .entry-screen {
      min-height: 100%;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 24px;
    }
    .entry-card {
      width: min(460px, 100%);
      border: 1px solid var(--line);
      border-radius: 18px;
      background: var(--panel);
      box-shadow: 0 18px 48px rgba(15, 23, 42, 0.08);
      padding: 24px;
      position: relative;
      overflow: hidden;
    }
    .entry-card::before {
      content: "";
      position: absolute;
      inset: 0 0 auto 0;
      height: 5px;
      background: linear-gradient(90deg, #0f4aa1 0%, #66b2ff 100%);
    }
    .entry-title {
      font-size: 24px;
      font-weight: 700;
      letter-spacing: 0.2px;
      margin-bottom: 10px;
    }
    .entry-desc {
      color: var(--muted);
      font-size: 14px;
      line-height: 1.8;
      margin-bottom: 18px;
    }
    .entry-note {
      margin-top: 14px;
      border: 1px solid #e6edf5;
      border-radius: 12px;
      background: #f8fbff;
      padding: 12px 14px;
      color: #334155;
      font-size: 12px;
      line-height: 1.8;
    }
    .entry-note strong {
      color: #0f172a;
      display: block;
      margin-bottom: 4px;
    }
    .mode-chooser {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 10px;
      width: 100%;
    }
    .mode-card {
      text-align: left;
      border: 1px solid #d6e0ec;
      border-radius: 14px;
      background: linear-gradient(180deg, #ffffff 0%, #f8fbff 100%);
      padding: 14px;
      cursor: pointer;
    }
    .mode-card strong {
      display: block;
      font-size: 15px;
      margin-bottom: 4px;
      color: #0f172a;
    }
    .mode-card span {
      display: block;
      color: var(--muted);
      font-size: 12px;
      line-height: 1.6;
    }
    .workspace-meta {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }
    .worklog-toggle {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      min-height: 32px;
      padding: 0 10px;
      border-radius: 999px;
      border: 1px solid #d8e2ee;
      background: #fff;
      color: #203247;
      font-size: 12px;
      font-weight: 700;
      white-space: nowrap;
    }
    .worklog-toggle.active {
      background: #eef4ff;
      border-color: #c7d9f6;
      color: #10253e;
    }
    .worklog-toggle-count {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-width: 18px;
      height: 18px;
      padding: 0 5px;
      border-radius: 999px;
      background: #eff6ff;
      color: #1d4ed8;
      font-size: 10px;
      line-height: 1;
      border: 1px solid #dbeafe;
    }
    .worklog-drawer {
      position: absolute;
      top: 12px;
      right: 12px;
      bottom: 12px;
      width: min(360px, calc(100% - 24px));
      border-radius: 16px;
      border: 1px solid rgba(216, 226, 238, 0.92);
      background: rgba(252, 253, 255, 0.96);
      backdrop-filter: blur(16px);
      box-shadow: 0 18px 36px rgba(15, 23, 42, 0.12);
      z-index: 18;
      display: flex;
      flex-direction: column;
      overflow: hidden;
    }
    .worklog-drawer.pending .worklog-list {
      opacity: 0.72;
      transition: opacity .18s ease;
    }
    .worklog-drawer-head {
      padding: 14px 14px 10px;
      border-bottom: 1px solid #edf2f7;
      display: grid;
      gap: 10px;
    }
    .worklog-drawer-top {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 12px;
    }
    .worklog-drawer-actions {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      flex: 0 0 auto;
    }
    .worklog-drawer-title {
      font-size: 14px;
      font-weight: 700;
      color: #10253e;
    }
    .worklog-drawer-sub {
      margin-top: 4px;
      font-size: 11px;
      color: #64748b;
      line-height: 1.5;
    }
    .worklog-close-btn,
    .worklog-back-btn,
    .worklog-new-chat-btn {
      min-height: 28px;
      padding: 0 10px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 700;
    }
    .worklog-filter-bar {
      display: flex;
      gap: 6px;
      flex-wrap: wrap;
    }
    .worklog-filter-btn {
      min-height: 24px;
      padding: 3px 9px;
      border-radius: 999px;
      border: 1px solid #dbe5f0;
      background: #fff;
      color: #4b5f74;
      font-size: 11px;
      line-height: 1.2;
    }
    .worklog-filter-btn.active {
      background: #eef4ff;
      border-color: #c7d9f6;
      color: #10253e;
      font-weight: 700;
    }
    .worklog-drawer-meta {
      padding: 10px 14px;
      border-bottom: 1px solid #edf2f7;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
      background: rgba(248, 250, 252, 0.72);
    }
    .worklog-scope,
    .worklog-count {
      display: inline-flex;
      align-items: center;
      min-height: 22px;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 10px;
      line-height: 1.2;
      color: #56697e;
      border: 1px solid #dde6ef;
      background: #fff;
    }
    .worklog-list {
      flex: 1 1 auto;
      min-height: 0;
      overflow: auto;
      padding: 12px;
      display: flex;
      flex-direction: column;
      align-items: stretch;
      gap: 10px;
      scrollbar-gutter: stable;
    }
    .worklog-card {
      flex: 0 0 auto;
      position: relative;
      border: 1px solid #e1e8f0;
      border-radius: 12px;
      background: linear-gradient(180deg, #ffffff 0%, #fbfdff 100%);
      padding: 10px 62px 10px 11px;
      display: grid;
      gap: 6px;
      text-align: left;
      cursor: pointer;
      box-shadow: 0 2px 8px rgba(15, 23, 42, 0.03);
      transition: border-color .18s ease, box-shadow .18s ease, transform .18s ease, background .18s ease;
    }
    .worklog-card:hover {
      border-color: #c8d6e4;
      box-shadow: 0 8px 18px rgba(15, 23, 42, 0.07);
      transform: translateY(-1px);
    }
    .worklog-card:focus-visible {
      outline: none;
      border-color: #b9cde2;
      box-shadow: 0 0 0 3px rgba(82, 122, 167, 0.16);
    }
    .worklog-card.active {
      border-color: #c3d4e5;
      background: linear-gradient(180deg, #f7fbff 0%, #ffffff 100%);
      box-shadow: 0 8px 18px rgba(15, 23, 42, 0.08);
    }
    .worklog-card.project-index {
      padding-right: 92px;
    }
    .worklog-card.visit-entry {
      padding-right: 92px;
      background: #fff;
    }
    .worklog-card.record-entry {
      padding-right: 62px;
      padding-bottom: 28px;
      box-shadow: 0 1px 5px rgba(15, 23, 42, 0.03);
    }
    .worklog-card.record-entry.learning {
      border-left: 3px solid #7da8d8;
    }
    .worklog-card.record-entry.coach {
      border-left: 3px solid #77b88d;
    }
    .worklog-card.record-entry.judge {
      border-left: 3px solid #d4a35f;
    }
    .worklog-card-head {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 8px;
    }
    .worklog-card-kicker {
      font-size: 10px;
      font-weight: 700;
      letter-spacing: 0.2px;
      color: #7a8ea5;
      text-transform: uppercase;
    }
    .worklog-card-title {
      font-size: 12px;
      font-weight: 700;
      color: #10253e;
      line-height: 1.45;
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
      word-break: break-word;
    }
    .worklog-card-time {
      font-size: 10px;
      color: #7b8ea2;
      white-space: nowrap;
    }
    .worklog-card-tags {
      display: flex;
      gap: 6px;
      flex-wrap: wrap;
    }
    .worklog-card-tag {
      display: inline-flex;
      align-items: center;
      min-height: 18px;
      padding: 1px 6px;
      border-radius: 999px;
      background: #f1f5f9;
      border: 1px solid #e2e8f0;
      color: #5b6b7c;
      font-size: 9px;
      line-height: 1.1;
    }
    .worklog-card-preview {
      font-size: 11px;
      color: #526274;
      line-height: 1.5;
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
      word-break: break-word;
    }
    .worklog-dialog-snippet {
      display: grid;
      gap: 4px;
    }
    .worklog-dialog-line {
      display: grid;
      grid-template-columns: 18px 1fr;
      gap: 6px;
      align-items: start;
    }
    .worklog-dialog-role {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-height: 18px;
      border-radius: 999px;
      background: #f3f6f9;
      border: 1px solid #e2e8f0;
      color: #708397;
      font-size: 9px;
      font-weight: 700;
      line-height: 1;
    }
    .worklog-dialog-text {
      font-size: 10px;
      color: #516476;
      line-height: 1.5;
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
      word-break: break-word;
    }
    .worklog-card-arrow {
      position: absolute;
      right: 12px;
      bottom: 10px;
      font-size: 10px;
      font-weight: 700;
      color: #7e93aa;
      letter-spacing: 0.1px;
    }
    .worklog-card-remove {
      position: absolute;
      top: 9px;
      right: 9px;
      min-width: 40px;
      height: 22px;
      border-radius: 999px;
      padding: 0 8px;
      border: 1px solid #e2e8f0;
      background: rgba(255, 255, 255, 0.96);
      color: #64748b;
      font-size: 10px;
      font-weight: 700;
      line-height: 20px;
      text-align: center;
      white-space: nowrap;
    }
    .worklog-card-remove:hover {
      border-color: #cbd5e1;
      background: #fff;
      color: #334155;
    }
    .worklog-timeline-stack {
      position: relative;
      display: flex;
      flex-direction: column;
      gap: 12px;
      padding-left: 18px;
    }
    .worklog-timeline-stack::before {
      content: "";
      position: absolute;
      left: 5px;
      top: 8px;
      bottom: 8px;
      width: 1px;
      background: linear-gradient(180deg, #d5e0eb 0%, #e8eef5 100%);
    }
    .worklog-card.visit-entry::before {
      content: "";
      position: absolute;
      left: -18px;
      top: 18px;
      width: 10px;
      height: 10px;
      border-radius: 50%;
      background: #dce8f5;
      border: 2px solid #fff;
      box-shadow: 0 0 0 1px #c8d6e4;
    }
    .worklog-card.visit-entry.active::before {
      background: #5f85ab;
      box-shadow: 0 0 0 1px #97b3cf;
    }
    .worklog-agent-groups {
      display: grid;
      gap: 12px;
    }
    .worklog-agent-section {
      border: 1px solid #e3eaf2;
      border-radius: 14px;
      background: linear-gradient(180deg, #fbfdff 0%, #ffffff 100%);
      padding: 10px;
      display: grid;
      gap: 10px;
    }
    .worklog-agent-section.learning {
      background: linear-gradient(180deg, #f8fbff 0%, #ffffff 100%);
    }
    .worklog-agent-section.coach {
      background: linear-gradient(180deg, #f8fcf9 0%, #ffffff 100%);
    }
    .worklog-agent-section.judge {
      background: linear-gradient(180deg, #fffbf6 0%, #ffffff 100%);
    }
    .worklog-agent-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
    }
    .worklog-agent-title {
      font-size: 12px;
      font-weight: 700;
      color: #10253e;
    }
    .worklog-agent-sub {
      margin-top: 3px;
      font-size: 10px;
      color: #708397;
      line-height: 1.45;
    }
    .worklog-agent-badge {
      display: inline-flex;
      align-items: center;
      min-height: 20px;
      padding: 2px 8px;
      border-radius: 999px;
      border: 1px solid #d9e4ef;
      background: #fff;
      color: #5b6d80;
      font-size: 10px;
      font-weight: 700;
      line-height: 1.1;
    }
    .worklog-agent-stack {
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .worklog-record-tools {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
      margin-top: 4px;
      padding: 7px 8px;
      border-radius: 10px;
      border: 1px solid #e3edf7;
      background: #f7fbff;
    }
    .worklog-record-actions {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
    }
    .worklog-graph-badge {
      display: inline-flex;
      align-items: center;
      min-height: 20px;
      padding: 2px 8px;
      border-radius: 999px;
      border: 1px solid #dce6f2;
      background: #f6fbff;
      color: #48637f;
      font-size: 10px;
      font-weight: 700;
      line-height: 1.1;
    }
    .worklog-graph-toggle {
      display: inline-flex;
      align-items: center;
      min-height: 24px;
      padding: 3px 10px;
      border-radius: 999px;
      border: 1px solid #d5e1ee;
      background: #fff;
      color: #27415b;
      font-size: 10px;
      font-weight: 700;
      line-height: 1.2;
      cursor: pointer;
      transition: background .18s ease, border-color .18s ease, color .18s ease;
    }
    .worklog-graph-toggle:hover {
      background: #f8fbff;
      border-color: #bfd2e5;
      color: #17324d;
    }
    .worklog-graph-toggle.active {
      background: #edf5ff;
      border-color: #c9dbef;
      color: #17324d;
    }
    .worklog-graph-panel {
      margin-top: 2px;
      padding: 9px;
      border-radius: 12px;
      border: 1px solid #e4edf6;
      background: linear-gradient(180deg, #f9fbfe 0%, #ffffff 100%);
      display: grid;
      gap: 8px;
      cursor: default;
    }
    .worklog-replay-stage {
      border: 1px solid #e5edf6;
      border-radius: 12px;
      background:
        radial-gradient(circle at top left, rgba(173, 194, 217, 0.18), transparent 30%),
        linear-gradient(180deg, #ffffff 0%, #f8fbfd 100%);
      overflow: auto;
    }
    .worklog-replay-stage.compact {
      max-height: 260px;
      cursor: zoom-in;
    }
    .worklog-replay-stage svg {
      display: block;
      height: auto;
    }
    .worklog-replay-stage.full {
      max-height: none;
      cursor: default;
    }
    .worklog-replay-shell {
      display: grid;
      gap: 8px;
    }
    .worklog-replay-note {
      font-size: 10px;
      color: #5f7388;
      line-height: 1.6;
    }
    .worklog-graph-actions {
      display: flex;
      justify-content: flex-end;
      margin-top: -1px;
    }
    .worklog-graph-open-btn {
      display: inline-flex;
      align-items: center;
      min-height: 24px;
      padding: 3px 10px;
      border-radius: 999px;
      border: 1px solid #d3dfec;
      background: #fff;
      color: #223b56;
      font-size: 10px;
      font-weight: 700;
      line-height: 1.2;
      cursor: pointer;
      transition: background .18s ease, border-color .18s ease;
    }
    .worklog-graph-open-btn:hover {
      background: #f8fbff;
      border-color: #bfd2e5;
    }
    .worklog-graph-head {
      display: grid;
      gap: 3px;
    }
    .worklog-graph-kicker {
      font-size: 10px;
      font-weight: 700;
      letter-spacing: 0.16px;
      color: #64809b;
      text-transform: uppercase;
    }
    .worklog-graph-sub {
      font-size: 10px;
      color: #5f7388;
      line-height: 1.5;
    }
    .worklog-graph-flow {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }
    .worklog-graph-flow-item {
      min-width: 0;
      flex: 1 1 118px;
      padding: 7px 8px;
      border-radius: 10px;
      border: 1px solid #e4edf6;
      background: #fff;
      display: grid;
      gap: 3px;
    }
    .worklog-graph-flow-label {
      font-size: 9px;
      font-weight: 700;
      color: #7590aa;
      text-transform: uppercase;
      letter-spacing: 0.14px;
    }
    .worklog-graph-flow-value {
      font-size: 10px;
      color: #21374f;
      line-height: 1.45;
      word-break: break-word;
    }
    .worklog-graph-grid {
      display: grid;
      gap: 7px;
    }
    .worklog-graph-section {
      padding: 8px;
      border-radius: 10px;
      border: 1px solid #e7eef6;
      background: rgba(255, 255, 255, 0.92);
      display: grid;
      gap: 6px;
    }
    .worklog-graph-section-title {
      font-size: 10px;
      font-weight: 700;
      color: #20384f;
      line-height: 1.2;
    }
    .worklog-graph-list {
      display: grid;
      gap: 5px;
    }
    .worklog-graph-item {
      font-size: 10px;
      color: #5a6f84;
      line-height: 1.5;
      padding-left: 10px;
      position: relative;
      word-break: break-word;
    }
    .worklog-graph-item::before {
      content: "";
      position: absolute;
      left: 0;
      top: 7px;
      width: 4px;
      height: 4px;
      border-radius: 50%;
      background: #9cb6cf;
    }
    .worklog-agent-empty {
      border: 1px dashed #d8e2ed;
      border-radius: 12px;
      padding: 12px;
      font-size: 11px;
      line-height: 1.6;
      color: #708397;
      background: rgba(255, 255, 255, 0.75);
    }
    .worklog-empty {
      border: 1px dashed #d7e2ee;
      border-radius: 12px;
      padding: 16px;
      color: #64748b;
      font-size: 12px;
      line-height: 1.7;
      background: #fbfdff;
    }
    .workspace-badge {
      border: 1px solid #d8e2ee;
      border-radius: 999px;
      background: #f8fbff;
      padding: 4px 10px;
      font-size: 12px;
      color: #334155;
    }
    .mode-note {
      border: 1px dashed #cfdae8;
      border-radius: 12px;
      background: #fbfdff;
      padding: 18px;
      color: #334155;
      line-height: 1.7;
    }
    .metric-row { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-bottom: 10px; }
    .metric {
      border: 1px solid #e6edf5;
      border-radius: 10px;
      padding: 10px;
      background: #fbfdff;
    }
    .metric .k { font-size: 11px; color: var(--muted); }
    .metric .v { font-size: 18px; font-weight: 700; margin-top: 4px; }
    .card {
      border: 1px solid #e6edf5;
      border-radius: 10px;
      padding: 10px;
      margin-bottom: 8px;
      background: #fff;
      font-size: 13px;
      line-height: 1.6;
    }
    .danger-line {
      border-left: 4px solid #f04438;
      padding-left: 10px;
    }
    .issue-stack { display: grid; gap: 8px; }
    .issue-expand {
      margin-top: 8px;
      border: 1px solid #e6edf5;
      border-radius: 10px;
      background: #fbfdff;
      padding: 8px 10px;
    }
    .issue-expand summary {
      cursor: pointer;
      color: #30465b;
      font-weight: 600;
      outline: none;
    }
    .issue-expand[open] summary { margin-bottom: 8px; }
    .issue-page-tag {
      display: inline-block;
      border-radius: 999px;
      padding: 1px 8px;
      background: #eef3fa;
      border: 1px solid #d5e0ee;
      color: #0f4aa1;
      font-size: 11px;
      margin-right: 8px;
    }
    .table {
      width: 100%;
      border-collapse: collapse;
      font-size: 12px;
    }
    .table th, .table td {
      border: 1px solid #e6edf5;
      padding: 6px 8px;
      text-align: left;
      vertical-align: top;
      word-break: break-word;
      white-space: normal;
    }
    .table th { background: #f8fbff; }
    .rubric-table-wrap { overflow-x: auto; }
    .rubric-table-wrap .table { min-width: 1320px; }
    .markdown-body h1, .markdown-body h2, .markdown-body h3 {
      margin: 0 0 8px;
      line-height: 1.35;
    }
    .markdown-body h1 { font-size: 18px; }
    .markdown-body h2 { font-size: 16px; }
    .markdown-body h3 { font-size: 14px; }
    .markdown-body p { margin: 0 0 8px; }
    .markdown-body ul, .markdown-body ol {
      margin: 0 0 8px 18px;
      padding: 0;
    }
    .markdown-body li { margin: 4px 0; }
    .markdown-body pre {
      margin: 8px 0;
      padding: 10px;
      background: #0f172a;
      color: #e2e8f0;
      border-radius: 10px;
      overflow: auto;
    }
    .markdown-body code {
      font-family: "Cascadia Code", "Consolas", monospace;
      background: #eef3f9;
      padding: 1px 5px;
      border-radius: 6px;
    }
    .markdown-body pre code {
      background: transparent;
      padding: 0;
      border-radius: 0;
      color: inherit;
    }
    .markdown-body blockquote {
      margin: 8px 0;
      padding: 8px 12px;
      border-left: 3px solid #b8c8dc;
      background: #f8fbff;
      color: #334155;
    }
    .markdown-body .md-table-wrap {
      margin: 8px 0 10px;
      overflow-x: auto;
      border: 1px solid #e2e8f0;
      border-radius: 10px;
      background: #fff;
    }
    .markdown-body table {
      width: 100%;
      min-width: 420px;
      border-collapse: collapse;
      font-size: 12px;
      line-height: 1.55;
    }
    .markdown-body th,
    .markdown-body td {
      padding: 8px 10px;
      border-bottom: 1px solid #e8eef5;
      text-align: left;
      vertical-align: top;
      white-space: normal;
      word-break: break-word;
    }
    .markdown-body th {
      background: #f7fbff;
      color: #334155;
      font-weight: 700;
    }
    .markdown-body tr:last-child td {
      border-bottom: 0;
    }
    .markdown-body a { color: #0f4aa1; text-decoration: none; }
    .markdown-body a:hover { text-decoration: underline; }
    .file-meta {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 10px;
    }
    .file-actions {
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
      margin-top: 10px;
    }
    .file-viewer {
      margin-top: 10px;
      border: 1px solid #e6edf5;
      border-radius: 10px;
      background: #fbfdff;
      min-height: 420px;
      overflow: hidden;
    }
    .file-frame {
      width: 100%;
      height: 420px;
      border: 0;
      display: block;
      background: #fff;
    }
    .pdf-preview-shell {
      padding: 12px;
      background: #fff;
    }
    .pdf-preview-pages {
      display: grid;
      gap: 12px;
      margin-top: 10px;
    }
    .pdf-page-card {
      border: 1px solid #e6edf5;
      border-radius: 10px;
      background: #f8fbff;
      padding: 10px;
    }
    .pdf-page-label {
      margin-bottom: 8px;
      font-size: 12px;
      color: var(--muted);
    }
    .pdf-page-canvas {
      width: 100%;
      height: auto;
      display: block;
      border-radius: 8px;
      background: #fff;
      box-shadow: 0 4px 14px rgba(15, 23, 42, 0.05);
    }
    .file-empty {
      min-height: 180px;
      display: flex;
      align-items: center;
      justify-content: center;
      color: var(--muted);
      text-align: center;
      padding: 24px;
      line-height: 1.7;
    }
    .runtime-pill {
      display: inline-flex;
      align-items: center;
      border-radius: 999px;
      padding: 4px 10px;
      font-size: 12px;
      border: 1px solid #d8e2ee;
      background: #f8fbff;
      color: #334155;
      margin-right: 6px;
      margin-bottom: 6px;
    }
    .runtime-pill.fallback {
      background: #fff5f2;
      border-color: #f4c7bd;
      color: #9f2d20;
    }
    .runtime-pill.llm {
      background: #edfdf3;
      border-color: #b7e3c8;
      color: #067647;
    }
    .runtime-pill.mixed, .runtime-pill.legacy_refresh {
      background: #f5f8ff;
      border-color: #c9d8f2;
      color: #1d4ed8;
    }
    .notify-overlay {
      position: fixed;
      inset: 0;
      background:
        radial-gradient(circle at top, rgba(96, 165, 250, 0.14), transparent 38%),
        rgba(15, 23, 42, 0.5);
      backdrop-filter: blur(10px);
      display: flex;
      align-items: center;
      justify-content: center;
      z-index: 2000;
      padding: 20px;
    }
    .notify-dialog {
      width: min(560px, 100%);
      max-height: min(80vh, 720px);
      overflow: auto;
      border-radius: 16px;
      background: #fff;
      border: 1px solid #d8e2ee;
      box-shadow: 0 24px 48px rgba(15, 23, 42, 0.18);
      padding: 18px;
    }
    .worklog-graph-modal-dialog {
      width: min(1280px, calc(100vw - 36px));
      max-height: calc(100vh - 36px);
      display: flex;
      flex-direction: column;
      overflow: hidden;
    }
    .worklog-graph-modal-head {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 12px;
    }
    .worklog-graph-modal-body {
      margin-top: 12px;
      min-height: 0;
      overflow: auto;
      padding-right: 2px;
    }
    .worklog-graph-modal-copy {
      margin-top: 12px;
      display: grid;
      gap: 8px;
    }
    .notify-list {
      margin-top: 12px;
      display: grid;
      gap: 10px;
    }
    .notify-item {
      border: 1px solid #e6edf5;
      border-radius: 12px;
      padding: 12px;
      background: #fbfdff;
    }
    .notify-time {
      font-size: 12px;
      color: var(--muted);
      margin-top: 6px;
    }
    .radar-wrap {
      position: relative;
      border: 1px solid #e6edf5;
      border-radius: 10px;
      background: #fbfdff;
      padding: 10px;
    }
    .radar-svg {
      width: 100%;
      height: 360px;
      display: block;
    }
    .radar-legend {
      display: flex;
      gap: 12px;
      flex-wrap: wrap;
      font-size: 12px;
      color: #334155;
      margin-top: 8px;
    }
    .radar-dot {
      width: 10px;
      height: 10px;
      border-radius: 50%;
      display: inline-block;
      margin-right: 6px;
      vertical-align: middle;
    }
    .radar-tooltip {
      position: absolute;
      z-index: 6;
      min-width: 220px;
      max-width: 380px;
      pointer-events: auto;
      background: rgba(12, 20, 34, 0.97);
      color: #f8fafc;
      border-radius: 12px;
      padding: 10px 12px;
      border: 1px solid rgba(148, 163, 184, 0.35);
      box-shadow: 0 14px 28px rgba(15, 23, 42, 0.34);
      font-size: 12px;
      line-height: 1.55;
      transform: translate(12px, -8px);
    }
    .radar-tooltip.hidden {
      display: none;
    }
    .radar-tooltip .t-head {
      display: flex;
      align-items: center;
      gap: 6px;
      margin-bottom: 6px;
    }
    .radar-tooltip .t-tag {
      display: inline-block;
      border-radius: 999px;
      padding: 1px 7px;
      font-size: 11px;
      background: rgba(148, 163, 184, 0.22);
      color: #cbd5e1;
    }
    .radar-tooltip .t-dim {
      font-weight: 700;
      color: #dbeafe;
      flex: 1;
    }
    .radar-tooltip .t-score {
      font-weight: 700;
      color: #fde68a;
      font-variant-numeric: tabular-nums;
      display: block;
      margin-top: 2px;
    }
    .radar-tooltip .t-reason {
      color: #e2e8f0;
      white-space: normal;
      word-break: break-word;
      max-height: 280px;
      overflow: auto;
      padding-right: 4px;
    }
    .reasoning-board {
      margin-top: 10px;
      display: grid;
      gap: 10px;
    }
    .reasoning-stat-grid {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 10px;
    }
    .reasoning-stat {
      border: 1px solid #e6edf5;
      border-radius: 12px;
      background: linear-gradient(180deg, #ffffff 0%, #f8fbff 100%);
      padding: 12px;
    }
    .reasoning-stat .k {
      font-size: 11px;
      color: var(--muted);
    }
    .reasoning-stat .v {
      margin-top: 6px;
      font-size: 22px;
      font-weight: 700;
      color: #122033;
    }
    .reasoning-shell {
      border: 1px solid #e6edf5;
      border-radius: 12px;
      background: #fbfdff;
      padding: 12px;
    }
    .reasoning-section-title {
      font-size: 13px;
      font-weight: 700;
      color: #122033;
    }
    .reasoning-graph {
      min-height: 680px;
      margin-top: 10px;
      border: 1px solid #e6edf5;
      border-radius: 12px;
      background: #fff;
      overflow: hidden;
    }
    .reasoning-graph-inner {
      width: 100%;
      display: flex;
      flex-direction: column;
      gap: 10px;
      padding: 14px;
      box-sizing: border-box;
      min-width: 0;
    }
    .reasoning-visual-stage {
      width: 100%;
      height: 560px;
      min-height: 560px;
      max-height: 560px;
      border-radius: 12px;
      background: #ffffff;
      overflow: hidden;
      max-width: 100%;
      cursor: grab;
      user-select: none;
      overscroll-behavior: contain;
      touch-action: none;
      border: 1px solid #eef3f8;
      position: relative;
    }
    .reasoning-visual-stage.dragging { cursor: grabbing; }
    .reasoning-visual-stage svg {
      display: block;
      position: absolute;
      top: 0;
      left: 0;
      user-select: none;
      -webkit-user-drag: none;
      will-change: transform;
    }
    .reasoning-visual-title {
      font-size: 14px;
      font-weight: 700;
      color: #122033;
      margin-bottom: 2px;
    }
    .reasoning-visual-toolbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
    }
    .reasoning-zoom-controls {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }
    .reasoning-zoom-btn {
      min-width: 42px;
      height: 34px;
      border-radius: 10px;
      border: 1px solid #dbe5f0;
      background: #fff;
      color: #122033;
      font-size: 14px;
      font-weight: 700;
      cursor: pointer;
    }
    .reasoning-zoom-label {
      font-size: 13px;
      color: #475569;
      font-weight: 600;
      min-width: 54px;
      text-align: center;
    }
    .reasoning-graph-legend {
      display: flex;
      flex-wrap: wrap;
      gap: 10px 16px;
      align-items: center;
      padding: 2px 2px 0;
    }
    .reasoning-legend-item {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      font-size: 13px;
      color: #334155;
      font-weight: 500;
    }
    .reasoning-legend-square,
    .reasoning-legend-dot,
    .reasoning-legend-line {
      flex: 0 0 auto;
      display: inline-block;
    }
    .reasoning-legend-square {
      width: 14px;
      height: 14px;
      border-radius: 4px;
      background: #2f4b7c;
    }
    .reasoning-legend-dot {
      width: 12px;
      height: 12px;
      border-radius: 50%;
    }
    .reasoning-legend-line {
      width: 24px;
      height: 0;
      border-top: 2px solid #9ecae1;
    }
    .reasoning-legend-line.missing {
      border-top-color: #cbd5e1;
      border-top-style: dashed;
    }
    .reasoning-graph-note {
      margin-top: 8px;
      font-size: 13px;
      color: var(--muted);
    }
    .reasoning-map {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
      gap: 14px;
    }
    .reasoning-edge-card {
      border: 1px solid #dbe5f0;
      border-radius: 14px;
      background: linear-gradient(180deg, #ffffff 0%, #f8fbff 100%);
      padding: 14px;
      cursor: pointer;
      transition: border-color .18s ease, background .18s ease, box-shadow .18s ease, transform .18s ease, opacity .18s ease;
    }
    .reasoning-edge-card.is-focused { transform: translateY(-1px); box-shadow: 0 12px 24px rgba(15, 23, 42, 0.08); }
    .reasoning-edge-card.is-muted { opacity: 0.58; }
    .reasoning-edge-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 10px;
    }
    .reasoning-edge-title {
      display: flex;
      align-items: center;
      gap: 10px;
      min-width: 0;
    }
    .reasoning-edge-icon {
      width: 18px;
      height: 18px;
      border-radius: 5px;
      background: #2f4b7c;
      flex: 0 0 auto;
    }
    .reasoning-edge-name {
      font-size: 15px;
      font-weight: 700;
      color: #122033;
      line-height: 1.4;
    }
    .reasoning-node-cloud {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-top: 10px;
    }
    .reasoning-node-pill {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 7px 11px;
      border-radius: 999px;
      background: #f8fbff;
      border: 1px solid #dbe5f0;
      font-size: 13px;
      color: #334155;
      line-height: 1.2;
    }
    .reasoning-node-pill::before {
      content: "";
      width: 10px;
      height: 10px;
      border-radius: 50%;
      background: #1f77b4;
      flex: 0 0 auto;
    }
    .reasoning-node-pill.missing::before { background: #bdbdbd; }
    .reasoning-node-pill.abnormal::before { background: #d62728; }
    .reasoning-node-pill.hyperedge::before {
      border-radius: 3px;
      background: #2f4b7c;
    }
    .reasoning-edge-meta {
      margin-top: 10px;
      font-size: 13px;
      color: #475569;
      line-height: 1.6;
    }
    .reasoning-graph-edge,
    .reasoning-cluster-halo,
    .reasoning-hyperedge-node { transition: opacity .18s ease, fill .18s ease, stroke .18s ease; }
    .reasoning-hyperedge-node { cursor: pointer; }
    .reasoning-kg {
      --kg-related-edge: #7f97b7;
      --kg-related-label: #445d79;
      --kg-active-stroke: #39546f;
      --kg-locked-stroke: #24384d;
      --kg-dim-opacity: 0.28;
      min-height: 520px;
      margin-top: 10px;
      border: 1px solid #e6edf5;
      border-radius: 12px;
      background: #fff;
      overflow: hidden;
    }
    .reasoning-kg-shell {
      padding: 14px;
      display: grid;
      gap: 10px;
    }
    .reasoning-kg-toolbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
    }
    .reasoning-kg-title {
      font-size: 14px;
      font-weight: 700;
      color: #122033;
    }
    .reasoning-kg-meta {
      display: inline-flex;
      flex-wrap: wrap;
      gap: 8px;
    }
    .reasoning-kg-chip {
      display: inline-flex;
      align-items: center;
      min-height: 24px;
      padding: 3px 9px;
      border-radius: 999px;
      border: 1px solid #dbe5f0;
      background: #f8fbff;
      color: #334155;
      font-size: 11px;
      font-weight: 600;
    }
    .reasoning-kg-stage {
      border: 1px solid #eef3f8;
      border-radius: 12px;
      background:
        radial-gradient(circle at top left, rgba(173, 194, 217, 0.2), transparent 30%),
        linear-gradient(180deg, #ffffff 0%, #f8fbfd 100%);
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
      vector-effect: non-scaling-stroke;
    }
    .reasoning-kg-edge-group,
    .reasoning-kg-edge,
    .reasoning-kg-edge-label,
    .reasoning-kg-node,
    .reasoning-kg-node rect,
    .reasoning-kg-node-title,
    .reasoning-kg-node-sub {
      transition: opacity .18s ease, stroke .18s ease, stroke-width .18s ease, fill .18s ease, transform .18s ease;
    }
    .reasoning-kg-edge-group.is-dimmed,
    .reasoning-kg-node.is-dimmed {
      opacity: var(--kg-dim-opacity);
    }
    .reasoning-kg-edge-group.is-related .reasoning-kg-edge {
      stroke: var(--kg-related-edge);
      stroke-width: 2.7;
    }
    .reasoning-kg-edge-group.is-related .reasoning-kg-edge-label {
      fill: var(--kg-related-label);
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
    .reasoning-kg-node {
      cursor: pointer;
      transform-origin: center;
    }
    .reasoning-kg-node.is-related {
      opacity: 0.98;
      filter: drop-shadow(0 8px 18px rgba(93, 111, 137, 0.14));
    }
    .reasoning-kg-node.is-related rect {
      stroke: #869cb8;
      stroke-width: 2.1;
    }
    .reasoning-kg-node.is-related .reasoning-kg-node-title {
      fill: #18324b;
    }
    .reasoning-kg-node.is-active {
      opacity: 1;
      transform: translateY(-2px);
      filter: drop-shadow(0 14px 26px rgba(57, 84, 111, 0.18));
    }
    .reasoning-kg-node.is-active rect {
      stroke-width: 2.5;
      stroke: var(--kg-active-stroke);
    }
    .reasoning-kg-node.is-active .reasoning-kg-node-title {
      fill: #10253e;
    }
    .reasoning-kg-node.is-active .reasoning-kg-node-sub {
      fill: #53667c;
    }
    .reasoning-kg-node.is-locked rect {
      stroke: var(--kg-locked-stroke);
      stroke-width: 2.9;
    }
    .reasoning-kg-node.is-locked .reasoning-kg-node-title {
      fill: #0f2138;
    }
    .reasoning-kg-node.is-locked .reasoning-kg-node-sub {
      fill: #53657a;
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
    .reasoning-kg-legend {
      display: flex;
      flex-wrap: wrap;
      gap: 10px 14px;
    }
    .reasoning-kg-legend-item {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      font-size: 12px;
      color: #334155;
    }
    .reasoning-kg-legend-dot {
      width: 12px;
      height: 12px;
      border-radius: 4px;
      display: inline-block;
      flex: 0 0 auto;
      box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.45);
    }
    .reasoning-grid {
      display: grid;
      grid-template-columns: 1fr;
      gap: 10px;
    }
    .reasoning-closure-list,
    .reasoning-rule-list,
    .reasoning-log-list {
      margin-top: 10px;
      display: grid;
      gap: 8px;
    }
    .reasoning-card {
      border: 1px solid #e6edf5;
      border-radius: 12px;
      background: #fff;
      padding: 10px 12px;
    }
    .reasoning-card-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
    }
    .reasoning-card-title {
      font-weight: 700;
      color: #122033;
    }
    .reasoning-chip-row {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-top: 8px;
    }
    .reasoning-chip {
      display: inline-flex;
      align-items: center;
      min-height: 24px;
      padding: 3px 9px;
      border-radius: 999px;
      background: #eef4fb;
      border: 1px solid #d8e2ee;
      color: #334155;
      font-size: 11px;
    }
    .reasoning-chip.alert {
      background: #fff1f1;
      border-color: #f1c5c5;
      color: #9f2d20;
    }
    .reasoning-chip.ok {
      background: #edfdf3;
      border-color: #b7e3c8;
      color: #067647;
    }
    .reasoning-log-item {
      position: relative;
      padding-left: 44px;
      min-height: 42px;
    }
    .reasoning-log-item::before {
      content: "";
      position: absolute;
      left: 18px;
      top: 28px;
      bottom: -10px;
      width: 1px;
      background: #d7dee7;
    }
    .reasoning-log-item:last-child::before {
      display: none;
    }
    .reasoning-log-dot {
      position: absolute;
      left: 8px;
      top: 2px;
      width: 20px;
      height: 20px;
      border-radius: 50%;
      background: #30465b;
      color: #fff;
      font-size: 11px;
      display: flex;
      align-items: center;
      justify-content: center;
      font-weight: 700;
    }
    .reasoning-log-summary {
      margin-top: 4px;
      color: #334155;
      line-height: 1.7;
      font-size: 12px;
    }
    .analysis-rich {
      display: grid;
      gap: 10px;
    }
    .submit-action-card {
      background: linear-gradient(180deg, #f8fbff 0%, #ffffff 100%);
      border-color: #d7e5f6;
    }
    .submit-action-row {
      margin-top: 10px;
      display: grid;
      grid-template-columns: auto 1fr;
      gap: 12px;
      align-items: center;
    }
    .analysis-rich.plan .analysis-item { border-left-color: #2563eb; background: linear-gradient(180deg, #f8fbff 0%, #ffffff 100%); }
    .analysis-rich.advice .analysis-item { border-left-color: #0f4aa1; background: linear-gradient(180deg, #f7fbff 0%, #ffffff 100%); }
    .analysis-rich.evidence .analysis-item { border-left-color: #1d4ed8; background: linear-gradient(180deg, #f6faff 0%, #ffffff 100%); }
    .analysis-rich.risk .analysis-item { border-left-color: #475569; background: linear-gradient(180deg, #f8fafc 0%, #ffffff 100%); }
    .analysis-item {
      display: grid;
      grid-template-columns: 1fr;
      gap: 12px;
      border: 1px solid #e6edf5;
      border-left: 4px solid #0f4aa1;
      border-radius: 14px;
      padding: 12px 14px;
      box-shadow: 0 8px 24px rgba(15, 23, 42, 0.04);
    }
    .analysis-item-index {
      display: none;
    }
    .analysis-item-head {
      font-size: 14px;
      font-weight: 700;
      color: #0f172a;
      line-height: 1.5;
    }
    .analysis-item-sub {
      margin-top: 4px;
      color: #0f4aa1;
      font-size: 12px;
      font-weight: 600;
      line-height: 1.5;
    }
    .analysis-item-body {
      margin-top: 8px;
      display: grid;
      gap: 6px;
      color: #334155;
      font-size: 13px;
      line-height: 1.7;
    }
    .analysis-item-body div strong {
      color: #0f172a;
      font-weight: 700;
    }
    .analysis-meta {
      margin-top: 10px;
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }
    .analysis-chip {
      display: inline-flex;
      align-items: center;
      padding: 4px 10px;
      border-radius: 999px;
      background: #eef4ff;
      color: #0f4aa1;
      font-size: 11px;
      line-height: 1.4;
      border: 1px solid #d8e4fb;
    }
    .analysis-rich.risk .analysis-chip {
      background: #f1f5f9;
      color: #334155;
      border-color: #d8e2ee;
    }
    .analysis-rich.evidence .analysis-chip {
      background: #eef4ff;
      color: #1d4ed8;
      border-color: #d8e4fb;
    }
    @media (max-width: 1100px) {
      body.has-identity .app {
        height: calc(100vh - 132px);
      }
      .identity-dock {
        grid-template-columns: 1fr;
        gap: 10px;
      }
      .identity-pills {
        justify-content: flex-start;
      }
      .app {
        grid-template-columns: 1fr;
        padding-top: 16px;
      }
      .workspace-layout-switch-inline {
        display: none;
      }
      #leftPane,
      #rightPane,
      .divider {
        grid-column: auto;
        grid-row: auto;
      }
      .divider { display: none; }
      .panel { min-height: 45vh; }
      .submit-action-row { grid-template-columns: 1fr; }
      .reasoning-stat-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .reasoning-grid { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div id="entryScreen" class="entry-screen">
    <div class="entry-card">
      <div class="entry-title">学生端智能体平台</div>
      <div class="entry-desc">请先填写当前使用者信息。进入后，动态看板会先让你选择“提交项目”或“查看现有项目”。</div>
      <div class="grid2">
        <input id="entryStudentName" placeholder="姓名" />
        <input id="entryStudentId" placeholder="学号" />
      </div>
      <div style="height:12px;"></div>
      <button class="btn-primary" id="enterWorkspaceBtn" style="width:100%;">进入平台</button>
      <div class="status" id="entryStatus" style="margin-top:10px;"></div>
      <div class="entry-note">
        <strong>进入说明</strong>
        学生端会自动记住最近一次输入的姓名和学号。只要使用同一浏览器刷新页面，系统会直接恢复到工作台，不再回到入口页。
      </div>
    </div>
  </div>

  <div class="app hidden" id="workspaceApp">
    <section class="panel" id="leftPane">
      <div class="panel-head">
        <div class="panel-title-block">
          <div class="title">AI 对话</div>
          <div class="muted" id="agentHint">学习辅导：概念、写法、调研和方向判断都可以直接问</div>
        </div>
        <div class="pane-head-actions">
          <div class="workspace-layout-switch workspace-layout-switch-inline hidden" id="leftLayoutSwitch" data-layout-switch-wrap="left" role="group" aria-label="工作区布局">
            <button class="layout-mode-btn active" type="button" data-layout-mode="split">双栏</button>
            <button class="layout-mode-btn" type="button" data-layout-mode="left-focus">对话</button>
            <button class="layout-mode-btn" type="button" data-layout-mode="right-focus">看板</button>
          </div>
          <div class="agent-switch">
            <button class="agent-btn active" data-agent="learning">学习辅导</button>
            <button class="agent-btn" data-agent="coach">项目教练</button>
            <button class="agent-btn" data-agent="judge">竞赛评委</button>
          </div>
        </div>
      </div>
      <div class="left-body">
        <div class="agent-workbench" id="agentWorkbench"></div>
        <div class="judge-timer hidden" id="judgeTimerCard">
          <div class="judge-timer-head" id="judgeTimerDragHandle">
            <div class="judge-timer-title">路演计时</div>
            <span class="judge-timer-badge" id="judgeTimerBadge">未开始</span>
          </div>
          <div class="judge-timer-main">
            <div class="judge-timer-clock" id="judgeTimerClock">15:00</div>
            <div class="judge-timer-config">
              <input id="judgeTimerMinutesInput" type="number" min="1" max="180" step="1" value="15" />
              <span>分钟</span>
            </div>
          </div>
          <div class="judge-timer-actions">
            <button type="button" id="judgeTimerToggleBtn">停止</button>
            <button type="button" id="judgeTimerApplyBtn">应用</button>
            <button type="button" id="judgeTimerResetBtn">重置</button>
          </div>
          <div class="judge-timer-track">
            <div class="judge-timer-fill" id="judgeTimerFill"></div>
          </div>
          <div class="judge-timer-desc" id="judgeTimerDesc">发送“现在开始提问”后启动计时。</div>
        </div>
        <div class="chat-box" id="chatBox"></div>
        <div class="input-wrap">
          <textarea id="chatInput" rows="3" placeholder="输入问题，例如：这一版我先修哪三项？"></textarea>
          <button class="btn-primary" id="sendBtn">发送</button>
        </div>
        <div class="action-row">
          <button id="clearChatBtn">新建会话</button>
          <button id="restartJudgeBtn" class="hidden">再次开始提问</button>
          <div class="action-meta">
            <div class="status" id="leftStatus"></div>
            <div class="shortcut-hint">`Ctrl/Cmd + Enter` 快速发送</div>
          </div>
        </div>
      </div>
    </section>

    <div class="divider" id="workspaceDivider" title="拖动调整左右宽度，双击恢复默认比例"></div>

    <section class="panel" id="rightPane">
      <div class="panel-head panel-head-board">
        <div class="board-head-row">
          <div class="title">动态看板</div>
          <div class="pane-head-actions">
            <div class="workspace-layout-switch workspace-layout-switch-inline" id="rightLayoutSwitch" data-layout-switch-wrap="right" role="group" aria-label="工作区布局">
              <button class="layout-mode-btn active" type="button" data-layout-mode="split">双栏</button>
              <button class="layout-mode-btn" type="button" data-layout-mode="left-focus">对话</button>
              <button class="layout-mode-btn" type="button" data-layout-mode="right-focus">看板</button>
            </div>
            <button class="worklog-toggle" id="worklogToggleBtn" type="button" aria-expanded="false" aria-controls="worklogDrawer">
              工作记录
              <span class="worklog-toggle-count" id="worklogToggleCount">0</span>
            </button>
            <div class="workspace-meta">
              <div class="workspace-badge" id="currentUserBadge">未进入平台</div>
              <button id="backToModeBtn" class="hidden">返回入口选择</button>
              <div class="muted" id="boardState">请先选择操作入口</div>
            </div>
          </div>
        </div>
        <div class="mode-chooser" id="modeChooser">
          <button class="mode-card" type="button" data-mode="submit">
            <strong>提交项目</strong>
            <span>负责人流程：创建团队、添加成员、提交项目。</span>
          </button>
          <button class="mode-card" type="button" data-mode="browse">
            <strong>查看现有项目</strong>
            <span>选择项目与版本后查看项目内容、团队协作、分析结果和导出能力。</span>
          </button>
        </div>
        <div class="right-head-controls hidden" id="projectSelectors">
          <select id="projectSelect"><option value="">未选择项目</option></select>
          <select id="versionSelect"><option value="">未选择版本</option></select>
        </div>
      </div>
      <div class="timeline hidden" id="timeline"></div>
      <div class="tabs hidden" id="tabsBar">
        <button class="tab-btn active" data-tab="submit">项目提交</button>
        <button class="tab-btn" data-tab="material">项目查看</button>
        <button class="tab-btn" data-tab="analysis">分析结果</button>
        <button class="tab-btn" data-tab="reasoning">推理链路</button>
        <div class="tab-more hidden" id="moreTabsWrap">
          <button class="tab-btn tab-more-toggle" id="moreTabsToggle" type="button" aria-expanded="false">
            <span id="moreTabsLabel">更多</span>
          </button>
          <div class="tab-more-menu hidden" id="moreTabsMenu"></div>
        </div>
      </div>
      <div class="tab-content">
        <div id="modePlaceholder" class="mode-note">
          请先在上方选择本次操作入口。负责人进入“提交项目”；团队成员或负责人查看历史项目时进入“查看现有项目”。
        </div>
        <div id="accessDeniedPanel" class="card hidden">
          <strong>无权查看该项目内容</strong>
          <div class="muted" style="margin-top:8px;">你不是当前项目团队成员，因此只能在列表中看到该项目，但不能继续查看项目内容、团队协作、分析结果、证据和导出信息。</div>
        </div>
        <div id="tab-submit">
          <div class="card">
            <strong>当前负责人</strong>
            <div class="grid2" style="margin-top:10px;">
              <input id="studentName" placeholder="学生姓名" readonly />
              <input id="studentId" placeholder="学号" readonly />
            </div>
          </div>
          <div class="grid2" style="margin-top:12px;">
            <input id="studentClass" placeholder="班级名称" />
            <input id="projectName" placeholder="项目名称" />
            <select id="competitionTemplate"></select>
            <select id="artifactType">
              <option>BusinessPlan</option>
              <option>PitchDeck</option>
              <option>MarketReport</option>
            </select>
            <input type="file" id="artifactFile" />
          </div>
          <div style="height:8px;"></div>
          <textarea id="manualText" rows="6" placeholder="或粘贴项目文本"></textarea>
          <div class="card" style="margin-top:12px;">
            <strong>团队管理</strong>
            <div class="grid2" style="margin-top:10px;">
              <input id="teamId" placeholder="团队ID" />
              <input id="teamName" placeholder="团队名称" />
              <button id="createTeamBtn">创建团队</button>
              <input id="teamMemberId" placeholder="成员学号（负责人可添加）" />
            </div>
            <div class="grid2" style="margin-top:10px;">
              <button id="addTeamMemberBtn">添加成员</button>
              <div class="muted" style="display:flex;align-items:center;">创建团队后，可继续添加参与成员。</div>
            </div>
            <div class="status" id="teamStatus"></div>
            <div id="teamManageSummary" class="card" style="margin-top:10px;">
              <div class="muted">当前未选择团队</div>
            </div>
          </div>
          <div class="card submit-action-card" style="margin-top:12px;">
            <strong>提交与激活</strong>
            <div class="muted" id="submitTargetHint" style="margin-top:8px;">当前将作为新项目提交。</div>
            <div class="submit-action-row">
              <button class="btn-primary" id="submitProjectBtn">提交并激活看板</button>
              <div class="muted">建议先确认团队信息、赛事模板和项目材料后再提交。</div>
            </div>
            <div class="status" id="submitStatus"></div>
          </div>
        </div>

        <div id="tab-material" class="hidden">
          <div class="card">
            <strong>项目基本信息</strong>
            <div id="projectBaseInfo" style="margin-top:8px;"></div>
          </div>
          <div class="metric-row">
            <div class="metric"><div class="k">项目</div><div class="v" id="matProject">-</div></div>
            <div class="metric"><div class="k">版本</div><div class="v" id="matVersion">-</div></div>
            <div class="metric"><div class="k">文件状态</div><div class="v" id="matFileState">-</div></div>
          </div>
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
              <strong>原始提交文件</strong>
              <div class="muted" id="materialFileName">未上传文件</div>
            </div>
            <div id="materialFileMeta" class="file-meta" style="margin-top:10px;"></div>
            <div class="file-actions" id="materialFileActions"></div>
            <div class="file-viewer" id="materialFileViewer"></div>
          </div>
          <div class="card">
            <div style="font-weight:600;margin-bottom:6px;">证据附件</div>
            <div id="materialEvidence"></div>
          </div>
        </div>

        <div id="tab-team" class="hidden">
          <div class="card">
            <strong>团队协作</strong>
            <div id="teamCollabSummary" style="margin-top:8px;"></div>
          </div>
          <div class="card">
            <div id="teamMembers" style="font-size:12px;"></div>
            <div id="teamChat" style="margin-top:10px;height:280px;overflow-y:auto;border:1px solid #eee;padding:8px;border-radius:10px;background:#fbfdff;"></div>
            <div class="input-wrap" style="margin-top:10px;">
              <input id="chatMsg" placeholder="输入消息..." />
              <button id="sendChatBtn">发送</button>
            </div>
            <div class="status" id="teamChatStatus"></div>
          </div>
        </div>

        <div id="tab-analysis" class="hidden">
          <div class="metric-row">
            <div class="metric"><div class="k">总分（100）</div><div class="v" id="scoreTotal">0</div></div>
            <div class="metric"><div class="k">问题数</div><div class="v" id="issueCount">0</div></div>
            <div class="metric"><div class="k">对比版本</div><div class="v" id="compareVerLabel">-</div></div>
          </div>
          <div class="card">
            <strong>分析运行状态</strong>
            <div id="analysisRuntimeStatus" style="margin-top:8px;"></div>
          </div>
          <div class="card">
            <strong>维度得分雷达图</strong>
            <div class="muted" style="margin-top:6px;">
              打分原则：维度最终得分 = 基准分（文本与结构）与证据得分（证据完备度）加权得到；总分按当前赛事模板的动态权重汇总。
            </div>
            <div class="muted" id="currentCompetition" style="margin-top:6px;">当前赛事口径：-</div>
            <div class="radar-wrap" style="margin-top:8px;">
              <svg id="scoreRadar" class="radar-svg" viewBox="0 0 640 360" preserveAspectRatio="xMidYMid meet"></svg>
              <div id="radarTooltip" class="radar-tooltip hidden"></div>
              <div id="scoreRadarLegend" class="radar-legend"></div>
            </div>
          </div>
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <strong>版本对比</strong>
              <select id="compareVersionSelect" style="width:220px;"></select>
            </div>
            <div id="compareSummary" class="muted" style="margin-top:8px;">暂无可对比版本</div>
          </div>
          <div class="card">
            <strong>一致性问题</strong>
            <div id="issueList" style="margin-top:8px;"></div>
          </div>
          <div class="card">
            <strong>下一步计划</strong>
            <div id="nextStepMain" class="markdown-body" style="margin-top:8px;"></div>
          </div>
          <div class="card">
            <strong>24小时执行计划</strong>
            <div id="plan24Text" class="markdown-body" style="margin-top:8px;"></div>
          </div>
          <div class="card">
            <strong>72小时执行计划</strong>
            <div id="plan72Text" class="markdown-body" style="margin-top:8px;"></div>
          </div>
          <div class="card">
            <strong>建议提供证据</strong>
            <div id="evidenceHintText" class="markdown-body" style="margin-top:8px;"></div>
          </div>
          <div class="card">
            <strong>风险提醒</strong>
            <div id="riskText" class="markdown-body" style="margin-top:8px;"></div>
          </div>
          <div class="card">
            <strong>教师反馈</strong>
            <div id="teacherFeedbackPanel" class="markdown-body" style="margin-top:8px;"></div>
          </div>
        </div>

        <div id="tab-reasoning" class="hidden">
          <div class="card">
            <strong>推理链路</strong>
            <div class="muted" style="margin-top:6px;">显式展示本次诊断识别到的节点、关键超边关系、规则触发链和结构化日志。</div>
            <div class="reasoning-board">
              <div id="reasoningStats" class="reasoning-stat-grid"></div>
              <div class="reasoning-grid">
              <div class="reasoning-shell">
                <div class="reasoning-section-title">关键超边关系</div>
                <div id="reasoningGraph" class="reasoning-graph"></div>
                  <div class="reasoning-graph-note">悬浮可查看节点名称、闭环状态和关联超边；放大后可直接按住图内拖动查看局部区域。</div>
              </div>
              <div class="reasoning-shell">
                <div class="reasoning-section-title">知识图谱关联</div>
                <div id="reasoningKgGraph" class="reasoning-kg"></div>
                <div class="reasoning-graph-note">把当前项目、命中规则、典型误区、修正策略和实际调用到的案例 / 方法节点串起来，显式展示 KG 在本轮诊断里的作用。</div>
              </div>
              </div>
              <div class="reasoning-shell">
                <div class="reasoning-section-title">规则触发链</div>
                <div id="reasoningRuleChain" class="reasoning-rule-list"></div>
              </div>
              <div class="reasoning-shell">
                <div class="reasoning-section-title">可视化日志</div>
                <div id="reasoningLogs" class="reasoning-log-list"></div>
              </div>
            </div>
          </div>
        </div>

        <div id="tab-evidence" class="hidden">
          <div class="metric-row">
            <div class="metric"><div class="k">总证据</div><div class="v" id="evStatTotal">0</div></div>
            <div class="metric"><div class="k">有效</div><div class="v" id="evStatValid">0</div></div>
            <div class="metric"><div class="k">待补充/无效</div><div class="v" id="evStatRisk">0</div></div>
          </div>
          <div class="card">
            <strong>上传与校验</strong>
            <p class="muted" style="margin:8px 0 0;">
              注意：即使你的BP正文里已经写了证据，也必须在这里再次提交可核验附件，否则不计入证据评分。
            </p>
            <div class="muted" style="margin-top:6px;">
              字段说明：证据类型（如用户调研数据） / 对应评价维度（如痛点发现） / 关联概念（用于检索）
            </div>
            <div class="grid2" style="margin-top:8px;">
              <select id="evType">
                <option>用户调研证据</option>
                <option>市场分析证据</option>
                <option>竞品分析证据</option>
                <option>财务测算证据</option>
                <option>创新验证证据</option>
                <option>团队能力证据</option>
                <option>落地验证证据</option>
                <option>补充证据</option>
              </select>
              <input id="evConcept" placeholder="关联概念" value="市场需求" />
              <select id="evRubric">
                <option>痛点发现</option>
                <option>证据强度</option>
                <option>商业逻辑</option>
                <option>单位经济</option>
                <option>团队与执行</option>
              </select>
              <input type="file" id="evFile" />
            </div>
            <div class="grid2" style="margin-top:8px;">
              <button id="evUploadBtn" class="btn-primary">上传证据</button>
              <button id="evReverifyBtn">重验当前版本全部证据</button>
            </div>
          </div>
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
              <strong>证据筛选与管理</strong>
              <button id="evRefreshBtn">刷新列表</button>
            </div>
            <div class="grid2" style="margin-top:8px;">
              <select id="evFilterStatus">
                <option value="">全部状态</option>
                <option value="有效">有效</option>
                <option value="待补充">待补充</option>
                <option value="无效">无效</option>
                <option value="待校验">待校验</option>
              </select>
              <input id="evFilterKeyword" placeholder="按文件名/ID/说明搜索" />
              <select id="evFilterRubric">
                <option value="">全部维度</option>
                <option value="痛点发现">痛点发现</option>
                <option value="证据强度">证据强度</option>
                <option value="商业逻辑">商业逻辑</option>
                <option value="单位经济">单位经济</option>
                <option value="团队与执行">团队与执行</option>
              </select>
              <input id="evDeleteId" placeholder="输入证据ID后可快速删除" />
            </div>
            <div class="grid2" style="margin-top:8px;">
              <button id="evDeleteBtn">删除输入ID对应证据</button>
              <div class="muted">表格内支持单条“重验/删除”</div>
            </div>
            <div class="status" id="evidenceStatus"></div>
            <div id="evidenceTable" style="margin-top:8px;"></div>
          </div>
        </div>


        <div id="tab-export" class="hidden">
          <div class="card">
            <strong>导出当前版本</strong>
            <p class="muted">将导出当前项目版本的数据包（评分、问题、证据、图谱信息）。</p>
            <button class="btn-primary" id="exportBtn">开始导出</button>
            <div class="status" id="exportStatus"></div>
          </div>
          <div class="card hidden" id="leaderManagePanel" style="margin-top:12px;">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
              <strong>项目数据管理</strong>
              <div class="muted" id="manageScope">当前：未选择项目</div>
            </div>
            <div class="grid2" style="margin-top:10px;">
              <button id="manageDeleteVersionBtn">删除当前版本</button>
              <button id="manageDeleteProjectBtn">删除整个项目</button>
            </div>
            <div class="grid2" style="margin-top:10px;">
              <input id="manageClearConfirm" placeholder="输入 DELETE_ALL 后可一键清空全部项目" />
              <button id="manageClearAllBtn" style="color:#d92d20;border-color:#f0c7c4;">一键删除全部项目</button>
            </div>
            <div class="status" id="manageStatus"></div>
          </div>
        </div>
      </div>
      <aside class="worklog-drawer hidden" id="worklogDrawer" aria-hidden="true">
        <div class="worklog-drawer-head">
          <div class="worklog-drawer-top">
            <div>
              <div class="worklog-drawer-title" id="worklogDrawerTitle">工作记录</div>
              <div class="worklog-drawer-sub" id="worklogDrawerSub">左侧保留当前会话，右侧沉淀最近记录摘要，方便随时回到之前的分析与问答。</div>
            </div>
            <div class="worklog-drawer-actions">
              <button class="worklog-back-btn hidden" id="worklogBackBtn" type="button">返回项目</button>
              <button class="worklog-new-chat-btn" id="worklogNewChatBtn" type="button">新对话</button>
              <button class="worklog-close-btn" id="worklogCloseBtn" type="button">收起</button>
            </div>
          </div>
          <div class="worklog-filter-bar" id="worklogFilterBar"></div>
        </div>
        <div class="worklog-drawer-meta">
          <span class="worklog-scope" id="worklogScope">通用会话</span>
          <span class="worklog-count" id="worklogCount">0 条</span>
        </div>
        <div class="worklog-list" id="worklogList"></div>
      </aside>
    </section>
  </div>
  <div id="notificationModal" class="notify-overlay hidden">
    <div class="notify-dialog">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;">
        <div>
          <div class="title" id="notificationTitle">消息提醒</div>
          <div class="muted">检测到与你相关的最新动态</div>
        </div>
        <button id="notificationCloseBtn" type="button">我知道了</button>
      </div>
      <div id="notificationList" class="notify-list"></div>
    </div>
  </div>
  <div id="worklogGraphModal" class="notify-overlay hidden">
    <div class="notify-dialog worklog-graph-modal-dialog">
      <div class="worklog-graph-modal-head">
        <div>
          <div class="title" id="worklogGraphModalTitle">图谱依据视图</div>
          <div class="muted" id="worklogGraphModalSub">放大查看当前会话的图谱依据链路</div>
        </div>
        <button id="worklogGraphModalCloseBtn" type="button">关闭</button>
      </div>
      <div id="worklogGraphModalBody" class="worklog-graph-modal-body"></div>
    </div>
  </div>
  <script>
    const state = {
      agent: "learning",
      agentModes: { learning: "default", coach: "default", judge: "default" },
      agentWorkbenchExpanded: { learning: true, coach: false, judge: false },
      historyKinds: { learning: "", coach: "", judge: "" },
      sessions: { learning: "", coach: "", judge: "" },
      histories: { learning: [], coach: [], judge: [] },
      activeConversationIds: { learning: "", coach: "", judge: "" },
      conversationRecords: { learning: [], coach: [], judge: [] },
      conversationAutoRestore: { learning: false, coach: false, judge: false },
      conversationArchiveOwnerKey: "",
      conversationVisitOwnerKey: "",
      conversationVisitId: "",
      conversationVisitStartedAt: 0,
      conversationDrawerOpen: false,
      conversationDrawerLoading: false,
      conversationDrawerLoadingLabel: "",
      conversationDrawerView: "projects",
      conversationDrawerProjectKey: "",
      conversationDrawerVisitKey: "",
      conversationDrawerFilter: "all",
      conversationTraceExpanded: {},
      worklogGraphModalOpen: false,
      worklogGraphModalTitle: "",
      worklogGraphModalSub: "",
      worklogGraphModalGraph: null,
      layoutMode: "split",
      splitRatio: 0.46,
      rubricDimensions: [],
      competitionTemplates: [],
      userReady: false,
      currentUserName: "",
      currentUserId: "",
      workspaceMode: "",
      projects: [],
      activeProjectId: "",
      versions: [],
      activeVersion: 0,
      activeRecord: null,
      projectAccessGranted: false,
      evidenceSnapshot: { rows: [], stats: { total: 0, status: {} } },
      currentTab: "",
      moreTabsOpen: false,
      currentTeamInfo: null,
      notificationModalOpen: false,
      notificationAck: null,
      judgeTimerEndAt: 0,
      judgeTimerDurationMs: 15 * 60 * 1000,
      judgeTimerRemainingMs: 15 * 60 * 1000,
      judgeTimerRunning: false,
      judgeTimerPaused: false,
      judgeTimerExpired: false,
      judgeTimerOffsetX: 0,
      judgeTimerOffsetY: 0,
    };
    const STUDENT_ENTRY_STORAGE_KEY = "venture_agent_student_entry_v1";
    const WORKSPACE_LAYOUT_STORAGE_KEY = "venture_agent_student_layout_v1";
    const WORKSPACE_SPLIT_STORAGE_KEY = "venture_agent_student_split_ratio_v1";
    const CHAT_ARCHIVE_STORAGE_PREFIX = "venture_agent_student_chat_archive_v1";
    let judgeTimerInterval = null;
    let messageSeq = 0;
    const DEFAULT_JUDGE_TIMER_MINUTES = 15;
    const MAX_CHAT_SESSIONS_PER_AGENT = 24;
    const MAX_CHAT_SESSIONS_PER_SCOPE = 8;
    const MAX_CHAT_SESSION_ROWS = 40;
    const CONVERSATION_VISIT_CLUSTER_MS = 3 * 60 * 60 * 1000;
    const DEFAULT_WORKSPACE_SPLIT_RATIO = 0.46;
    const MIN_WORKSPACE_SPLIT_RATIO = 0.32;
    const MAX_WORKSPACE_SPLIT_RATIO = 0.68;
    const WORKSPACE_DIVIDER_WIDTH = 14;
    const AGENT_LOADING_STAGES = {
      learning: [
        { chat: "正在检索与你问题最相关的依据...", status: "正在检索问题依据...", delay: 900 },
        { chat: "正在组织更自然的回答...", status: "正在组织回答重点...", delay: 1100 },
        { chat: "正在整理可选的补充参考...", status: "正在整理补充说明...", delay: 1200 },
      ],
      coach: [
        { chat: "正在定位当前版本里的相关片段...", status: "正在定位当前版本片段...", delay: 900 },
        { chat: "正在组织诊断和可执行动作...", status: "正在组织诊断与行动建议...", delay: 1100 },
        { chat: "正在整理补充参考...", status: "正在整理补充参考...", delay: 1200 },
      ],
      judge: [
        { chat: "正在回看当前版本里的薄弱点...", status: "正在锁定最该追问的薄弱点...", delay: 900 },
        { chat: "正在组织下一轮追问...", status: "正在组织下一轮追问...", delay: 1100 },
        { chat: "正在整理作答要求...", status: "正在整理作答要求...", delay: 1200 },
      ],
    };
    const agentLoadingTimers = { learning: 0, coach: 0, judge: 0 };
    const WORKSPACE_SPLIT_MIN_LEFT = 340;
    const WORKSPACE_SPLIT_MIN_RIGHT = 360;
    const PRIMARY_BROWSE_TABS = ["material", "analysis", "reasoning"];
    const SECONDARY_BROWSE_TABS = ["team", "evidence", "export"];
    const WORKSPACE_TAB_LABELS = {
      submit: "项目提交",
      material: "项目查看",
      team: "团队协作",
      analysis: "分析结果",
      evidence: "证据管理",
      reasoning: "推理链路",
      export: "数据导出",
    };

    const DEMO_CONVERSATIONS = {
      learning: {
        default: [
          { role: "user", content: "什么是 TAM / SAM / SOM，怎么写进商业计划书？" },
          { role: "assistant", content:
`### 概念定义
TAM/SAM/SOM 是市场规模逐层收敛：
- TAM：总市场容量
- SAM：可服务市场
- SOM：短期可获取市场

### 项目示例
- 如果你做校园订餐项目，TAM 不能直接写“全国大学生餐饮市场”。
- 你需要先缩到“当前能覆盖的校区、用户和配送半径”，再依次收敛到 SAM 和 SOM。

### 练习任务
- 先定义目标用户、地域范围和时间窗。
- 再记录每层数据来源与假设，保证别人能复算。`
          },
        ],
        idea_discovery: [
          { role: "user", content: "我发现宿舍里经常有人半夜取快递很麻烦，这能不能变成一个项目问题？" },
          { role: "assistant", content:
`### 问题场景
- 场景不是“快递很多”这么泛，而是“晚间取件不便、时间成本高、体验差”。

### 目标人群
- 最先值得观察的是晚课多、作息分散、宿舍距离驿站较远的学生。

### 现有替代方案
- 自己跑一趟、请同学代拿、集中周末再取。

### 下一步建议
- 先去验证：大家真正痛的是“距离远”、"营业时间不匹配"，还是“代拿不可靠”。`
          },
        ],
        trend_inspiration: [
          { role: "user", content: "我想做教育方向，能不能先给我几个适合学生团队观察的趋势型问题？" },
          { role: "assistant", content:
`### 相关趋势
- AI 学习工具普及后，学生不再缺内容，反而更缺“个性化纠错”和“持续陪练”。

### 典型痛点
- 练习过程碎片化，知道自己做错了，但不知道错因属于知识漏洞还是习惯问题。

### 可切入方向
- 错题归因、口语陪练、课堂知识复盘、竞赛训练反馈。

### 建议继续观察的场景
- 晚自习、考前冲刺、社团训练、实训课程。`
          },
        ],
      },
      coach: {
        default: [
          { role: "user", content: "我这版 BP 的第一优先级该修什么？" },
          { role: "assistant", content:
`### 当前诊断
- 当前最优先修的是“单位经济”，因为 CAC、LTV 和回本周期还没有闭环。
- 第二薄弱点是渠道转化，现有表述只有路径，没有阶段数据。

### 关键风险
- 如果继续缺少单位经济，评委会质疑项目是否真能跑通。

### 下一步任务
- 先补 1 张 CAC/LTV/回本周期测算表。
- 再为核心渠道补 1 组转化漏斗数据。`
          },
        ],
        idea_validation: [
          { role: "user", content: "我想做一个给大学生自动生成简历和面试建议的工具，你先帮我初评是不是伪需求。" },
          { role: "assistant", content:
`### 创意定义
- 这不是单纯“写简历工具”，而是“求职准备效率提升工具”。

### 替代方案
- 现有替代方案包括模板网站、求职博主、学校就业中心、通用大模型提示词。

### 伪需求风险
- 风险不在“没人需要简历”，而在于用户可能只在短期高频使用，留存弱。

### 下一步验证建议
- 优先验证：学生愿不愿意为“投递转化率提升”付费，而不是只为“生成一份简历”付费。`
          },
        ],
        business_canvas: [
          { role: "user", content: "请像商业模式画布一样追问我这个校园二手设备租赁项目。" },
          { role: "assistant", content:
`### 客户与付费方
- 先分清谁是使用者，谁是真正付钱的人，是学生本人还是社团/实验室。

### 渠道与成交
- 如果你写的是校内社群成交，就要继续问：谁负责触达、谁负责转化、复购怎么发生。

### 收入来源
- 不能只写“租赁费”，还要拆清押金、损耗、维修和周转率。

### 当前最大逻辑风险
- 如果设备利用率和损耗控制没有数字，盈利逻辑很容易被追问穿。`
          },
        ],
        logic_check: [
          { role: "user", content: "请检查我这个项目里有没有目标客群和营销渠道不匹配的问题。" },
          { role: "assistant", content:
`### 发现的矛盾点
- 你把核心客户写成高校采购部门，但渠道部分主要写的是短视频和校园社群传播。

### 为什么矛盾
- 如果真正决策者是学校采购或行政部门，单靠学生端传播不足以形成成交链条。

### 可能的修法
- 要么把客户改成学生个人/社团；要么补采购流程、关键人和正式触达路径。`
          },
        ],
        research_retro: [
          { role: "user", content: "帮我复盘这轮调研结论，别直接重写 BP。" },
          { role: "assistant", content:
`### 本轮调研结论
- 当前真正站得住的结论只有一条：目标用户确实觉得“设备调度慢、状态不可视”是高频问题。

### 结论依据
- 你已经给出了访谈原话和一线场景，但证据主要集中在“有问题”，还没有充分证明“愿不愿意付费解决”。

### 哪些属于推断
- “学校会愿意批量采购”这句目前还是推断，因为还没有采购链条和预算侧证据。

### 还缺什么证据
- 还缺采购角色访谈、预算区间和替代方案数据。

### 下一轮调研任务
- 下一轮只补一个关键问题：谁是真正决策者，以及他为什么会为这件事付费。`
          },
        ],
        market_analysis: [
          { role: "user", content: "请帮我做市场分析，看看这一版到底卡在用户、场景还是切口。" },
          { role: "assistant", content:
`### 市场判断
- 当前先不要放大市场规模，先把“谁最先会用、谁最先会买单”收窄到一个真实细分。

### 用户与场景
- 你最该先锁定的是“哪个场景下问题最频繁”，否则用户画像和渠道都会漂。

### 当前证据缺口
- 还缺 3 条真实样本、替代方案和可触达渠道证据，当前更多是推断，不是市场证明。

### 下一步动作
- D1：写清目标用户和触发场景。
- D2：补 3 条访谈或真实样本。
- D3：补 2 个替代方案，证明为什么现在值得切入。`
          },
        ],
        finance_analysis: [
          { role: "user", content: "请帮我做财务分析，重点看收入、成本和回本路径。" },
          { role: "assistant", content:
`### 财务判断
- 这轮先不要铺完整财务报表，先把一单怎么成交、谁付钱、多久回本讲清楚。

### 收入成本闭环
- 先区分使用方、决策方和付费方，再写收入口径。
- 至少补单价、成本、毛利和回本周期 4 个核心数字。

### 当前测算缺口
- 现在最大缺口是单位经济还不能复算，扩张和融资叙事先不要写太满。

### 下一步动作
- D1：写 1 条最小成交链路。
- D2：补 1 张单位经济表。
- D3：给每个数字标明来源或假设。`
          },
        ],
        copy_polish: [
          { role: "user", content: "请帮我做文字润色，把这一页改得更清楚、更像比赛材料。" },
          { role: "assistant", content:
`### 表达问题
- 当前最大问题不是没有内容，而是结论、数字和证据没有写在同一段里。

### 润色建议
- 每段先给结论，再补数字和来源。
- 删掉“显著、领先、全面”这类空泛大词。
- 团队与执行段补齐“负责人-任务-结果”。

### 参考改写
- 团队共 5 人，已完成 2 轮试点和 36 份有效访谈；CTO 负责平台稳定性，运营负责人负责渠道转化，当前转化率 12.4%，相关证据见《试点数据看板V2》和《用户访谈纪要-2026Q1》。

### 下一步动作
- 先重写 1 段最关键原文，再逐句补证据来源。`
          },
        ],
      },
      judge: {
        default: [
          { role: "user", content: "现在开始提问" },
          { role: "assistant", content:
`### 标准评委提问
你如何证明“团队执行力”不是口号？请按“负责人 - 任务 - 结果 - 证据页码”作答，并给出近 30 天的可复核数据。

### 作答要求
- 至少包含 2 条具体结果。
- 每条结果都要附页码、附件名或原始记录位置。`
          },
        ],
        judge_vc: [
          { role: "user", content: "请用激进 VC 的风格开始提问。" },
          { role: "assistant", content:
`### 激进 VC 追问
如果这个市场真的成立，为什么不是更强的团队先吃掉？你们凭什么在 12 个月内形成增长壁垒？

### 我会继续追问
- 市场空间是不是足够大
- 增长是不是可复制
- 团队为什么值得投`
          },
        ],
        judge_tech: [
          { role: "user", content: "请用技术专家的风格开始提问。" },
          { role: "assistant", content:
`### 技术专家追问
你提到的核心能力到底是工程集成，还是存在真正难以复制的技术壁垒？请给出实现路径、关键数据来源和验证结果。

### 我会重点看
- 技术方案是否可实现
- 数据来源是否可信
- 壁垒是不是只是功能堆叠`
          },
        ],
        judge_banker: [
          { role: "user", content: "请用保守型银行家的风格开始提问。" },
          { role: "assistant", content:
`### 保守型银行家追问
如果未来 6 个月收入不达预期，你们靠什么保证现金流不断裂？请直接回答固定成本、回本周期和最坏情形应对方案。

### 我会重点追问
- 现金流安全边际
- 回本周期
- 风险控制能力`
          },
        ],
        pitch_feedback: [
          { role: "user", content: "请对我刚才的回答做一轮路演复盘。" },
          { role: "assistant", content:
`### 逻辑性
- 你的回答结构完整，但“为什么现在能做成”这一步跳得太快。

### 感染力
- 有态度，但缺一个能被记住的具体用户故事。

### 数据支撑度
- 你提到增长和需求，但没有给出转化率或样本量。

### 下一轮建议
- 下一次回答时，把“结论-数据-证据位置”三件事一次说完整。`
          },
        ],
      },
    };
    const AGENT_INTROS = {
      learning: {
        title: "学习辅导 Agent",
        desc: "问概念、方法、调研判断，都可以直接开始。",
      },
      coach: {
        title: "项目教练 Agent",
        desc: "贴出当前版本最卡的一处，或直接让我做市场、财务、文字分析。",
      },
      judge: {
        title: "竞赛评委 Agent",
        desc: "用于模拟答辩追问，也可以一句话切换评委风格。",
      },
    };
    const AGENT_WORKFLOWS = {
      learning: [
        {
          id: "default",
          label: "基础答疑",
          name: "概念与方法辅导",
          module: "学习辅导",
          desc: "保留你当前的概念答疑和方法解释能力，适合直接问知识点、写法和训练任务。",
          outputs: ["概念拆解", "项目示例", "练习任务", "评估标准"],
          quickActions: [
            "请参考本地获奖项目，告诉我市场规模这一页一般怎么组织。",
            "什么是 TAM / SAM / SOM？写这一页时最容易混淆的点是什么？",
          ],
          prompt: "",
        },
        {
          id: "idea_discovery",
          label: "创意发现",
          name: "痛点挖掘机",
          module: "创意发现",
          desc: "把一个模糊观察拆成“问题场景-目标人群-现有替代方案-为什么还不够好”的真实创意起点。",
          outputs: ["问题场景", "目标人群", "现有替代方案", "待验证问题"],
          quickActions: [
            "请参考本地校园项目，帮我判断“宿舍半夜取快递很麻烦”能不能变成项目问题。",
            "结合本地获奖案例，带我把一个生活观察拆成可验证的需求线索。",
            "如果参考本地项目的做法，我这个场景下一步应该先访谈谁？",
          ],
          prompt: "请切换到“创意发现/痛点挖掘”模式，优先按“问题场景-目标人群-现有替代方案-为什么现有方案还不够好-下一步验证问题”结构回答。",
        },
        {
          id: "trend_inspiration",
          label: "趋势启发",
          name: "行业趋势启发",
          module: "趋势启发",
          desc: "在学生已有兴趣领域上，补一层行业趋势、技术痛点和潜在机会方向，帮助创意发散。",
          outputs: ["相关趋势", "典型痛点", "可切入方向", "建议继续观察的场景"],
          quickActions: [
            "请结合本地获奖案例和最近趋势，给我 3 个还值得继续观察的教育痛点。",
            "围绕养老/银发场景，如果参考本地案例，哪些方向更适合学生团队先做验证？",
            "请结合校园场景、本地案例和 AI 工具趋势，给我启发几个真实问题。",
          ],
          prompt: "请切换到“行业趋势启发”模式，结合领域趋势、典型痛点和学生团队可切入性给出结构化启发，不要直接跳到商业计划书大词。",
        },
      ],
      coach: [
        {
          id: "default",
          label: "版本诊断",
          name: "版本诊断与修正",
          module: "项目教练",
          desc: "承接原来项目教练最核心的版本诊断能力，适合直接问“这一版最该先修什么”。",
          outputs: ["当前诊断", "关键风险", "下一步任务", "验收标准"],
          quickActions: [
            "当前这一版最应该先修哪一个问题？",
            "请你重新刷新“分析结果”。",
          ],
          prompt: "",
        },
        {
          id: "market_analysis",
          label: "市场分析",
          name: "市场切口判断",
          module: "专项分析",
          desc: "只盯市场这一条线，专门看目标用户、使用场景、切入顺序和替代方案，不再拉多角色会商。",
          outputs: ["市场判断", "用户与场景", "当前证据缺口", "下一步动作"],
          quickActions: [
            "请帮我做市场分析，看看这一版到底卡在用户、场景还是市场切口。",
            "请只看市场这条线，判断我是不是把市场讲得太大了。",
            "围绕目标用户、场景和竞品，帮我判断这一版市场逻辑。",
          ],
          prompt: "",
        },
        {
          id: "finance_analysis",
          label: "财务分析",
          name: "收入成本诊断",
          module: "专项分析",
          desc: "专门检查收入、成本、毛利、回本周期和付费方，不再把财务问题混到多视角讨论里。",
          outputs: ["财务判断", "收入成本闭环", "当前测算缺口", "下一步动作"],
          quickActions: [
            "请帮我做财务分析，重点看收入、成本和回本路径。",
            "只从财务角度看这一版，告诉我单价、成本和回本周期哪里最危险。",
            "帮我判断这一版财务测算为什么不够稳。",
          ],
          prompt: "",
        },
        {
          id: "copy_polish",
          label: "文字润色",
          name: "表达润色与改写",
          module: "专项优化",
          desc: "专门处理表述不清、证据没跟上、句子太虚的问题，并给一段参考改写。",
          outputs: ["表达问题", "润色建议", "参考改写", "下一步动作"],
          quickActions: [
            "请帮我做文字润色，把这一页改得更清楚、更像比赛材料。",
            "请只看表达和结构，告诉我这段话该怎么改。",
            "帮我润色这一版，把结论、数字和证据写到同一段里。",
          ],
          prompt: "",
        },
        {
          id: "idea_validation",
          label: "创意初评",
          name: "可行性初评",
          module: "创意初评",
          desc: "对一个创意做伪需求初筛、替代方案判断和竞争环境初看，帮助学生判断值不值得继续做。",
          outputs: ["创意定义", "伪需求风险", "竞品/替代方案", "下一步验证建议"],
          quickActions: [
            "请帮我初评这个创意是不是伪需求，并给我替代方案视角。",
            "围绕我这个项目想法，先做一轮竞品和可行性初筛。",
            "请判断这个需求到底是真痛点还是看起来很热闹。",
          ],
          prompt: "请切换到“创意可行性初评”模式，优先输出“创意一句话定义-替代方案/竞品-伪需求风险-可切入场景-下一步验证建议”。",
        },
        {
          id: "business_canvas",
          label: "商业模型",
          name: "动态商业画布",
          module: "商业推演",
          desc: "围绕客户、付费、渠道、资源和收入来源做商业模式画布式追问，并指出最大薄弱环节。",
          outputs: ["客户与付费方", "触达渠道", "收入来源", "核心资源", "当前最大逻辑风险"],
          quickActions: [
            "请像商业模式画布一样，一项一项追问我的项目。",
            "帮我搭这个项目的商业模式，重点看谁付钱、怎么成交。",
            "请对我的盈利逻辑做压力测试。",
          ],
          prompt: "请切换到“商业模式画布/压力测试”模式，优先围绕“客户-付费方-渠道-收入来源-核心资源-关键风险”结构发起挑战性提问并给出判断。",
        },
        {
          id: "logic_check",
          label: "逻辑检查",
          name: "逻辑自洽性检查",
          module: "逻辑检查",
          desc: "既可检查 BP 里的链路冲突，也能检查你贴出的一段文字有没有因果跳步、论据不足或结论先行。",
          outputs: ["发现的矛盾点", "对应原文/页码", "为什么矛盾", "修改建议"],
          quickActions: [
            "请检查我的项目里有没有目标客群和营销渠道不匹配的问题。",
            "帮我找 BP 里前后逻辑打架的地方。",
            "请重点检查收费模式、用户画像和渠道是否一致。",
            "我写的这一段有没有逻辑问题？请指出因果跳步和证据不足。",
          ],
          prompt: "请切换到“逻辑自洽性检查”模式：如果我贴的是某一段文本，就先检查这段里的因果、论据、限定条件和跳步问题；如果我问的是整个项目，再排查用户画像、渠道、市场、商业模式、证据之间的冲突，并按“矛盾点-依据-原因-修改建议”输出。",
        },
        {
          id: "research_retro",
          label: "调研复盘",
          name: "调研结论复盘",
          module: "调研复盘",
          desc: "把这一轮调研里哪些结论已经站住、哪些只是推断、下一轮最该补什么样本，一次收束清楚。",
          outputs: ["本轮调研结论", "结论依据", "哪些属于推断", "还缺什么证据", "下一轮调研任务"],
          quickActions: [
            "帮我复盘这轮调研结论。",
            "请把我现在这轮访谈里已经能成立的结论和还不能成立的结论分开。",
            "围绕这一版材料，告诉我下一轮调研最小补证方案是什么。",
          ],
          prompt: "请切换到“调研复盘”模式，优先区分“已被证据支撑的结论”和“暂时只是推断的判断”，最后收束到下一轮最小调研任务。",
        },
      ],
      judge: [
        {
          id: "default",
          label: "标准评委",
          name: "标准答辩追问",
          module: "路演模拟",
          desc: "保留当前的竞赛评委问答能力，适合做常规路演提问与追问。",
          outputs: ["评委问题", "作答要求", "继续追问", "参考答案"],
          quickActions: [
            "现在开始提问，请先从我最薄弱的一项开始。",
            "继续追问我刚才回答里最站不住的一点。",
          ],
          prompt: "",
        },
        {
          id: "judge_vc",
          label: "激进VC",
          name: "激进型 VC 评委",
          module: "路演模拟",
          desc: "更关注市场空间、增长速度和融资逻辑，提问会更尖锐，追问速度更快。",
          outputs: ["高压追问", "市场/增长质询", "融资视角挑战", "答后反馈"],
          quickActions: [
            "现在开始提问，请用 VC 风格重点追问我的增长和市场空间。",
            "换成投资人视角，继续追问我 3 个最致命的问题。",
            "请用 VC 风格继续质疑我的商业模式。",
          ],
          prompt: "请切换到“激进型VC评委”模式，提问更尖锐，优先挑战市场空间、增长逻辑、融资价值和团队壁垒。",
        },
        {
          id: "judge_tech",
          label: "技术专家",
          name: "技术流专家评委",
          module: "路演模拟",
          desc: "更关注技术路线、可实现性、数据来源和壁垒真实性，适合压测技术项目。",
          outputs: ["技术质询", "实现路径质疑", "数据与壁垒检查", "答后反馈"],
          quickActions: [
            "现在开始提问，请用技术专家风格追问我的可实现性。",
            "换成技术专家风格，重点质疑我的技术壁垒和数据来源。",
            "请从实现难度和工程细节角度继续问我。",
          ],
          prompt: "请切换到“技术专家评委”模式，优先追问实现路径、技术壁垒、数据来源、可靠性和可复制性。",
        },
        {
          id: "judge_banker",
          label: "保守银行家",
          name: "保守型银行家评委",
          module: "路演模拟",
          desc: "更看重风险控制、现金流、回本周期和稳定性，适合测试财务与落地可信度。",
          outputs: ["财务审慎追问", "现金流/回本质询", "风险控制检查", "答后反馈"],
          quickActions: [
            "现在开始提问，请用保守财务风格追问我的回本和风险。",
            "换成保守财务风格，重点问我现金流、成本和回本周期。",
            "请从风控和稳定性角度做一轮压力测试。",
          ],
          prompt: "请切换到“保守型银行家评委”模式，优先追问现金流、回本周期、稳定性、风险控制和偿付能力。",
        },
        {
          id: "pitch_feedback",
          label: "路演复盘",
          name: "实时路演反馈",
          module: "路演复盘",
          desc: "不只继续追问，而是对学生刚才的回答做复盘，从逻辑性、感染力和数据支撑度三维度给出反馈。",
          outputs: ["逻辑性评分", "感染力评分", "数据支撑度评分", "最弱回答片段", "下一轮建议"],
          quickActions: [
            "请对我刚才的回答做复盘，按逻辑性、感染力、数据支撑度评分。",
            "请指出我刚才答辩里最空的一句话，并告诉我怎么改。",
            "请对我这一轮答辩做一个赛后复盘。",
          ],
          prompt: "请切换到“路演复盘反馈”模式，对刚才的回答按“逻辑性-感染力-数据支撑度-最弱回答片段-下一轮建议”结构输出。",
        },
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
    function shouldShowStableFallback(llmStatus) {
      const status = llmStatus && typeof llmStatus === "object" ? llmStatus : {};
      const mode = text(status.mode || "").trim();
      if (status.fallback === true) return true;
      if (["retrieval_fallback", "workflow_fallback", "judge_fallback", "coach_fallback"].includes(mode)) {
        return true;
      }
      if (mode === "structured_local_concept") {
        return false;
      }
      return Boolean(status.attempted === true && status.used === false && text(status.error || "").trim());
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

    function normalizeWorkspaceLayoutMode(mode) {
      const value = text(mode || "").trim();
      if (value === "left-focus" || value === "right-focus") return value;
      return "split";
    }

    function normalizeWorkspaceSplitRatio(value) {
      const num = Number(value);
      if (!Number.isFinite(num)) return DEFAULT_WORKSPACE_SPLIT_RATIO;
      return Math.max(MIN_WORKSPACE_SPLIT_RATIO, Math.min(MAX_WORKSPACE_SPLIT_RATIO, num));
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
      return { app, rect, paddingLeft, paddingRight, columnGap, innerWidth, availableWidth };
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
      const closeList = () => {
        if (listType) html.push(listType === "ol" ? "</ol>" : "</ul>");
        listType = "";
      };
      for (let index = 0; index < lines.length; index += 1) {
        const rawLine = lines[index];
        const line = rawLine.trimEnd();
        const trimmed = line.trim();
        if (!trimmed) {
          closeList();
          continue;
        }
        if (/^###\s+/.test(trimmed)) {
          closeList();
          html.push(`<h3>${applyInlineMarkdown(trimmed.replace(/^###\s+/, ""))}</h3>`);
          continue;
        }
        if (/^##\s+/.test(trimmed)) {
          closeList();
          html.push(`<h2>${applyInlineMarkdown(trimmed.replace(/^##\s+/, ""))}</h2>`);
          continue;
        }
        if (/^#\s+/.test(trimmed)) {
          closeList();
          html.push(`<h1>${applyInlineMarkdown(trimmed.replace(/^#\s+/, ""))}</h1>`);
          continue;
        }
        if (/^>\s+/.test(trimmed)) {
          closeList();
          html.push(`<blockquote>${applyInlineMarkdown(trimmed.replace(/^>\s+/, ""))}</blockquote>`);
          continue;
        }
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
        if (/^\d+\.\s+/.test(trimmed)) {
          if (listType !== "ol") {
            closeList();
            html.push("<ol>");
            listType = "ol";
          }
          html.push(`<li>${applyInlineMarkdown(trimmed.replace(/^\d+\.\s+/, ""))}</li>`);
          continue;
        }
        if (/^[-*]\s+/.test(trimmed)) {
          if (listType !== "ul") {
            closeList();
            html.push("<ul>");
            listType = "ul";
          }
          html.push(`<li>${applyInlineMarkdown(trimmed.replace(/^[-*]\s+/, ""))}</li>`);
          continue;
        }
        closeList();
        html.push(`<p>${applyInlineMarkdown(trimmed)}</p>`);
      }
      closeList();
      let output = html.join("");
      placeholders.forEach((block, idx) => {
        output = output.replace(`@@CODE_${idx}@@`, block);
      });
      return output || `<p>${escapeHtml(source)}</p>`;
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

    function parseAdviceSections(markdownText) {
      const source = String(markdownText || "").trim();
      const fallback = {
        next: source || "暂无",
        plan24: "暂无",
        plan: "暂无",
        evidence: "暂无",
        risk: "暂无",
      };
      if (!source) return fallback;
      const re = /^###\s*(.+?)\s*$/gm;
      const marks = [];
      let m;
      while ((m = re.exec(source)) !== null) {
        marks.push({ title: text(m[1]), start: m.index, bodyStart: re.lastIndex });
      }
      if (!marks.length) return fallback;

      const map = {};
      for (let i = 0; i < marks.length; i++) {
        const cur = marks[i];
        const end = i + 1 < marks.length ? marks[i + 1].start : source.length;
        map[cur.title] = source.slice(cur.bodyStart, end).trim();
      }
      return {
        next: map["下一步建议"] || fallback.next,
        plan24: map["24小时执行计划"] || fallback.plan24,
        plan: map["72小时执行计划"] || fallback.plan,
        evidence: map["关键证据清单"] || map["建议提供证据"] || fallback.evidence,
        risk: map["风险提醒"] || fallback.risk,
      };
    }

    function normalizeEvidenceText(raw) {
      return text(raw || "").toLowerCase().replace(/\s+/g, "").replace(/[^\u4e00-\u9fffa-z0-9]/g, "");
    }

    function dedupeIssuesForDisplay(rows, limit = 3) {
      if (!Array.isArray(rows) || !rows.length) return [];
      const seenQuotes = [];
      const seenReasons = [];
      const result = [];
      for (const item of rows) {
        const quote = text(item.llm_evidence_quote || item.problem_quote || item.problem_anchor || "");
        const norm = normalizeEvidenceText(quote);
        const reason = text(item.llm_reason || item.reason || item.description || "");
        const normReason = normalizeEvidenceText(reason).slice(0, 80);
        const duplicatedQuote = norm && seenQuotes.some(old => norm.includes(old) || old.includes(norm));
        const duplicatedReason = normReason && seenReasons.some(old => normReason.includes(old) || old.includes(normReason));
        if (duplicatedQuote || duplicatedReason) {
          continue;
        }
        result.push(item);
        if (norm) seenQuotes.push(norm);
        if (normReason) seenReasons.push(normReason);
        if (result.length >= limit) break;
      }
      if (!result.length) return rows.slice(0, limit);
      return result;
    }

    function normalizeIssueRuleId(item) {
      return text((item && item.rule_id) || "").trim().toUpperCase();
    }

    function isFallbackNoiseIssue(item) {
      const detail = `${text(item && item.reason)} ${text(item && item.description)} ${text(item && item.llm_reason)}`.trim();
      const isFallback = Boolean(item && item.is_fallback);
      return isFallback && /LLM判定不可用|LLM一致性判定失败|未完成规则判定|DeepSeek返回内容中未解析到合法JSON对象/i.test(detail);
    }

    function dedupeIssueRowsByRule(rows, limit = Number.POSITIVE_INFINITY) {
      const list = Array.isArray(rows) ? rows : [];
      const seen = new Set();
      const result = [];
      list.forEach(item => {
        if (!item || typeof item !== "object") return;
        const ruleId = normalizeIssueRuleId(item) || text(item.name || "").trim();
        if (!ruleId || seen.has(ruleId)) return;
        seen.add(ruleId);
        result.push(item);
      });
      return result.slice(0, limit);
    }

    function prepareIssuesForDisplay(rows, options = {}) {
      const includeFallbackNoise = Boolean(options.includeFallbackNoise);
      const limit = Number.isFinite(Number(options.limit)) ? Number(options.limit) : Number.POSITIVE_INFINITY;
      const deduped = dedupeIssueRowsByRule(dedupeIssuesForDisplay(rows, Number.POSITIVE_INFINITY), Number.POSITIVE_INFINITY);
      if (includeFallbackNoise) return deduped.slice(0, limit);
      const filtered = deduped.filter(item => !isFallbackNoiseIssue(item));
      return (filtered.length ? filtered : deduped).slice(0, limit);
    }

    function issuePageLabel(item) {
      const direct = text(item && item.llm_evidence_page).trim();
      if (direct && direct !== "未定位") return direct;
      const rawPage = text((item && (item.page || item.page_no || item.source_page || item.evidence_page)) || "").trim();
      if (rawPage) {
        const n = rawPage.match(/\d{1,4}/);
        if (n) return `第${n[0]}页`;
      }
      const quote = text((item && (item.llm_evidence_quote || item.problem_quote || item.problem_anchor || item.llm_reason || item.reason || item.description)) || "");
      const m1 = quote.match(/第\s*(\d{1,4})\s*页/);
      if (m1) return `第${m1[1]}页`;
      const m2 = quote.match(/\[(?:第)?\s*(\d{1,4})\s*页?\]/);
      if (m2) return `第${m2[1]}页`;
      const m3 = quote.match(/(\d{1,4})\s*页/);
      if (m3) return `第${m3[1]}页`;
      const m4 = quote.match(/[Pp]\s*(\d{1,4})/);
      if (m4) return `第${m4[1]}页`;
      return "未定位";
    }

    function formatIssueEvidence(item) {
      const quoteRaw = text(item.llm_evidence_quote || item.problem_quote || item.problem_anchor || item.llm_reason || item.reason || item.description || "").replace(/\s+/g, " ").trim();
      if (!quoteRaw) return "未返回可引用原文片段";
      const page = issuePageLabel(item);
      let value = quoteRaw;
      if (page !== "未定位" && !/^\[\s*第?\d+\s*页?\s*\]/.test(value)) {
        value = `[${page}] ${value}`;
      } else if (page === "未定位" && !/^\[\s*未定位\s*\]/.test(value)) {
        value = `[未定位] ${value}`;
      }
      return value.length > 92 ? `${value.slice(0, 92)}…` : value;
    }

    function issueDisplayKey(item) {
      return normalizeIssueRuleId(item) || [
        text(item && item.name).trim(),
        normalizeEvidenceText(item && (item.llm_reason || item.reason || item.description || "")),
      ].join("|");
    }

    function renderIssueCardsHtml(rows) {
      const list = Array.isArray(rows) ? rows : [];
      if (!list.length) return `<div class="muted">暂无问题数据</div>`;
      return `
        <div class="issue-stack">
          ${list.map(i => `
            <div class="card danger-line">
              <div><strong>${escapeHtml(i.rule_id)} | ${escapeHtml(i.severity)} | ${escapeHtml(i.name || "")}</strong></div>
              <div>${escapeHtml(i.llm_reason || i.reason || i.description || "")}</div>
              <div class="muted">证据：${escapeHtml(formatIssueEvidence(i))}</div>
            </div>
          `).join("")}
        </div>
      `;
    }

    function renderIssueListHtml(topRows, allRows) {
      const summaryRows = Array.isArray(topRows) ? topRows : [];
      const fullRows = Array.isArray(allRows) && allRows.length ? allRows : summaryRows;
      if (!fullRows.length) return `<div class="muted">暂无问题数据</div>`;
      const summaryKeys = new Set(summaryRows.map(issueDisplayKey));
      const extraRows = fullRows.filter(item => !summaryKeys.has(issueDisplayKey(item)));
      if (!extraRows.length) return renderIssueCardsHtml(summaryRows.length ? summaryRows : fullRows);
      return `
        ${renderIssueCardsHtml(summaryRows.length ? summaryRows : fullRows.slice(0, 3))}
        <details class="issue-expand">
          <summary>展开其余 ${extraRows.length} 条一致性问题</summary>
          ${renderIssueCardsHtml(extraRows)}
        </details>
      `;
    }

    const DEFAULT_DIMENSIONS = ["痛点发现", "用户画像", "市场规模", "竞争与替代", "价值主张", "商业模式", "单位经济", "证据强度", "团队与执行", "合规与风险"];

    function getDimensionNames(record = null) {
      const score = (((record || {}).system_output || {}).initial_score) || {};
      const details = Array.isArray(score.dimension_details) ? score.dimension_details : [];
      const fromScore = details.map(item => text((item || {}).name || "").trim()).filter(Boolean);
      if (fromScore.length) return fromScore;
      if (Array.isArray(state.rubricDimensions) && state.rubricDimensions.length) return state.rubricDimensions.slice();
      return DEFAULT_DIMENSIONS.slice();
    }

    function getScoreMap(record) {
      const dims = getDimensionNames(record);
      const scores = ((record || {}).system_output || {}).initial_score || {};
      const map = scores.dimension_scores || {};
      const normalized = {};
      dims.forEach(name => {
        const value = Number(map[name] || 0);
        normalized[name] = Number.isFinite(value) ? Math.max(0, Math.min(10, value)) : 0;
      });
      return normalized;
    }

    function getDimensionReasonMap(record) {
      const dims = getDimensionNames(record);
      const score = ((record || {}).system_output || {}).initial_score || {};
      const direct = (score.dimension_reasoning && typeof score.dimension_reasoning === "object") ? score.dimension_reasoning : {};
      const detailRows = Array.isArray(score.dimension_details) ? score.dimension_details : [];
      const merged = {};
      dims.forEach(name => {
        const found = detailRows.find(row => text((row || {}).name || "").trim() === name);
        const fromDetail = text((found || {}).display_rationale || (found || {}).llm_reason || "").trim();
        if (fromDetail) {
          merged[name] = fromDetail;
          return;
        }
        const fromDirect = text(direct[name] || "").trim();
        if (fromDirect) {
          merged[name] = fromDirect;
          return;
        }
        const score10 = Number((found || {}).display_score_10 || (found || {}).score || 0);
        const missing = Array.isArray((found || {}).display_missing_evidence) ? found.display_missing_evidence : (Array.isArray((found || {}).missing_evidence) ? found.missing_evidence : []);
        const trace = Array.isArray((found || {}).display_evidence_trace) ? found.display_evidence_trace : (Array.isArray((found || {}).evidence_trace) ? found.evidence_trace : []);
        merged[name] = `当前得分 ${score10.toFixed(2)}/10；主要待补：${text((missing[0] || "")).trim() || "暂无"}；证据定位：${text((trace[0] || "")).trim() || "暂无"}`;
      });
      return merged;
    }

    function getDisplayDimensionRows(record) {
      const score = ((record || {}).system_output || {}).initial_score || {};
      const rows = Array.isArray(score.dimension_details) ? score.dimension_details : [];
      return rows
        .map(item => {
          if (!item || typeof item !== "object") return null;
          const name = text(item.name || "").trim();
          if (!name) return null;
          const missing = Array.isArray(item.missing_evidence)
            ? item.missing_evidence.map(v => text(v).trim()).filter(Boolean)
            : (Array.isArray(item.display_missing_evidence) ? item.display_missing_evidence.map(v => text(v).trim()).filter(Boolean) : []);
          const trace = Array.isArray(item.display_evidence_trace)
            ? item.display_evidence_trace.map(v => text(v).trim()).filter(Boolean)
            : (Array.isArray(item.evidence_trace) ? item.evidence_trace.map(v => text(v).trim()).filter(Boolean) : []);
          return {
            name,
            score10: Number(item.display_score_10 || item.score || 0),
            score5: Number(item.display_score_5 || item.estimated_score_5 || item.estimated_score || 0),
            rationale: text(item.display_rationale || item.llm_reason || "").trim(),
            missing,
            trace,
            quote: text(item.evidence_anchor_quote || "").trim(),
            fix24: text(item.display_fix_24h || item.fix_24h || item.minimal_fix_24h || "").trim(),
            fix72: text(item.display_fix_72h || item.fix_72h || item.minimal_fix_72h || "").trim(),
          };
        })
        .filter(Boolean)
        .sort((a, b) => a.score5 - b.score5);
    }

    function getDimensionDetailMap(record) {
      const dims = getDimensionNames(record);
      const score = ((record || {}).system_output || {}).initial_score || {};
      const details = Array.isArray(score.dimension_details) ? score.dimension_details : [];
      const map = {};
      details.forEach(item => {
        if (!item || typeof item !== "object") return;
        const name = text(item.name || "").trim();
        if (!name) return;
        const missing = Array.isArray(item.display_missing_evidence)
          ? item.display_missing_evidence.map(v => text(v).trim()).filter(Boolean)
          : (Array.isArray(item.missing_evidence) ? item.missing_evidence.map(v => text(v).trim()).filter(Boolean) : []);
        const trace = Array.isArray(item.display_evidence_trace)
          ? item.display_evidence_trace.map(v => text(v).trim()).filter(Boolean)
          : (Array.isArray(item.evidence_trace) ? item.evidence_trace.map(v => text(v).trim()).filter(Boolean) : []);
        map[name] = {
          score: Number(item.score || 0),
          base: Number(item.base_score || 0),
          evidence: Number(item.evidence_score || 0),
          rationale: text(item.display_rationale || item.llm_reason || "").trim(),
          missing,
          trace,
        };
      });
      dims.forEach(name => {
        if (!map[name]) {
          const raw = Number((((score || {}).dimension_scores || {})[name]) || 0);
          map[name] = { score: raw, base: raw, evidence: raw, rationale: "", missing: [], trace: [] };
        }
      });
      return map;
    }

    function radarPoint(cx, cy, radius, idx, total, score) {
      const angle = (-Math.PI / 2) + (idx * 2 * Math.PI / total);
      const ratio = Math.max(0, Math.min(10, Number(score || 0))) / 10;
      return {
        x: cx + Math.cos(angle) * radius * ratio,
        y: cy + Math.sin(angle) * radius * ratio,
      };
    }

    function cleanRadarReason(raw) {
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

    function shortReason(raw) {
      const s = cleanRadarReason(raw);
      if (!s) return "该维度的评分依据已生成，可在逐维评分与证据追踪表中查看详细说明。";
      return s.length > 1800 ? `${s.slice(0, 1800)}…` : s;
    }

    function buildRadarTooltipParagraph(detail = {}, reasonText = "") {
      const mainReason = cleanRadarReason(reasonText || detail.rationale || "");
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

    function normalizeSentenceList(value, limit = 3) {
      if (Array.isArray(value)) {
        return value.map(v => text(v || "").trim()).filter(Boolean).slice(0, limit);
      }
      return text(value || "")
        .split(/[；;\n]+/)
        .map(v => text(v || "").trim())
        .filter(Boolean)
        .slice(0, limit);
    }

    function stripDisplayTail(value) {
      return text(value || "")
        .replace(/原文定位[:：][\s\S]*$/i, "")
        .replace(/关联问题[:：][\s\S]*$/i, "")
        .replace(/\s+/g, " ")
        .trim();
    }

    function compactFixText(value) {
      return text(value || "")
        .replace(/请直接围绕“[^”]+”这条原文/g, "请直接围绕当前命中的原文")
        .replace(/围绕“[^”]+”先补1条可复核证据/g, "围绕当前命中的原文先补1条可复核证据")
        .replace(/同时补齐与“[^”]+”相关的/g, "同时补齐与该原文相关的")
        .replace(/\s+/g, " ")
        .trim();
    }

    const ANALYSIS_ITEM_LIMIT = 4;

    function uniqueStrings(rows, limit = 3) {
      const seen = new Set();
      const result = [];
      (Array.isArray(rows) ? rows : []).forEach(item => {
        const value = text(item || "").trim();
        if (!value) return;
        const key = value.toLowerCase();
        if (seen.has(key)) return;
        seen.add(key);
        result.push(value);
      });
      return result.slice(0, limit);
    }

    function parseIssueTarget(fixText) {
      const matched = text(fixText || "").match(/围绕“([^”]+)”/);
      return matched ? text(matched[1] || "").trim() : "";
    }

    function simplifyFixInstruction(value) {
      return compactFixText(stripDisplayTail(value || ""))
        .replace(/^围绕“[^”]+”先补最小闭环[:：]?\s*/i, "")
        .replace(/^(缺少[^。]+)[。．]\s*/i, "")
        .replace(/^围绕当前命中的原文先补1条可复核证据[,，]?\s*/i, "先补1条可复核证据，")
        .replace(/^请直接围绕当前命中的原文补1条可复核证据[,，]?\s*/i, "围绕当前命中的原文补1条可复核证据，")
        .replace(/^同时补齐与该原文相关的/i, "同时补齐与该原文相关的")
        .replace(/\s+/g, " ")
        .trim();
    }

    function simplifyRationaleText(value) {
      return text(value || "")
        .replace(/^当前得分[^；。]*[；。]\s*/i, "")
        .replace(/^得分[^；。]*[；。]\s*/i, "")
        .replace(/证据[:：]\s*\[[^\]]+\]\s*/g, "")
        .replace(/证据[:：][^；。]*/g, "")
        .replace(/主要缺口[:：][\s\S]*$/i, "")
        .replace(/原文定位[:：][\s\S]*$/i, "")
        .replace(/关联问题[:：][\s\S]*$/i, "")
        .replace(/\s+/g, " ")
        .trim();
    }

    function getTraceHint(item) {
      const rows = Array.isArray((item || {}).trace) ? item.trace : [];
      return rows.find(v => !/^原文定位[:：]/.test(text(v || "").trim())) || "";
    }

    function buildCommonChips(item, includeScore = false) {
      const chips = [];
      if (includeScore) {
        chips.push(`当前 ${Number(item.score10 || 0).toFixed(2)}/10`);
      }
      if (item.quote) {
        chips.push(`原文定位：${quoteShort(item.quote)}`);
      }
      const traceHint = getTraceHint(item);
      if (traceHint) {
        chips.push(`证据线索：${quoteShort(traceHint)}`);
      }
      return uniqueStrings(chips, 3);
    }

    function quoteShort(value, maxLen = 15) {
      const s = text(value || "").replace(/\s+/g, " ").trim();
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

    function entry(title, subtitle = "", body = [], chips = []) {
      return {
        title: text(title || "").trim(),
        subtitle: text(subtitle || "").trim(),
        body: Array.isArray(body) ? body.map(v => text(v || "").trim()).filter(Boolean) : normalizeSentenceList(body, 4),
        chips: Array.isArray(chips) ? chips.map(v => text(v || "").trim()).filter(Boolean) : normalizeSentenceList(chips, 4),
      };
    }

    function summarizeDimensionReality(item) {
      const reason = cleanRadarReason(item && item.rationale || "");
      if (reason) return reason;
      const missing = Array.isArray(item && item.missing) ? item.missing : [];
      const traceHint = getTraceHint(item || {});
      return [
        missing.length ? `当前最需要补的是${missing.slice(0, 2).join("、")}` : "",
        traceHint ? `现有证据线索是${traceHint}` : "",
      ].filter(Boolean).join("。");
    }

    function dimensionAnchorText(item) {
      const quote = text((item && item.quote) || "").trim();
      if (quote) return `原文定位：${quoteShort(quote)}`;
      const traceHint = getTraceHint(item || {});
      if (traceHint) return `证据线索：${quoteShort(traceHint)}`;
      return "";
    }

    function dimensionActualContext(item) {
      const name = text((item && item.name) || "该维度").trim();
      const score = Number((item && item.score10) || 0);
      const missing = Array.isArray(item && item.missing) ? item.missing.map(v => text(v).trim()).filter(Boolean) : [];
      const quote = text((item && item.quote) || "").trim();
      const trace = Array.isArray(item && item.trace) ? item.trace.map(v => text(v).trim()).filter(Boolean) : [];
      const traceHint = getTraceHint(item || {});
      const anchor = quote || traceHint || "";
      const anchorLabel = quote ? `正文中的“${quoteShort(quote, 20)}”` : (traceHint ? `证据线索“${quoteShort(traceHint, 20)}”` : `${name}相关内容`);
      const missingLabel = missing.length ? missing.slice(0, 2).join("、") : "可复核证据";
      return {
        name,
        score,
        missing,
        quote,
        trace,
        rationale: text((item && item.rationale) || "").trim(),
        fix24: text((item && item.fix24) || "").trim(),
        fix72: text((item && item.fix72) || "").trim(),
        anchor,
        traceHint,
        anchorLabel,
        missingLabel,
      };
    }

    function splitClauses(value, limit = 3) {
      return text(value || "")
        .split(/[。！？；;\n]+/)
        .map(v => text(v || "").trim())
        .filter(Boolean)
        .slice(0, limit);
    }

    function extractQuotedTerms(value, limit = 3) {
      const source = text(value || "");
      const result = [];
      const regex = /[“"'‘’]([^“”"'‘’]{2,24})[”"'‘’]/g;
      let matched;
      while ((matched = regex.exec(source)) !== null) {
        const term = text(matched[1] || "").replace(/\s+/g, " ").trim();
        if (!term || /第\s*\d+\s*页|当前得分|折算|维度|规则/i.test(term)) continue;
        result.push(term);
      }
      return uniqueStrings(result, limit);
    }

    function extractTraceTags(traceRows) {
      const result = [];
      (Array.isArray(traceRows) ? traceRows : []).forEach(line => {
        const matched = text(line || "").match(/^文本命中[:：]\s*(.+)$/);
        if (!matched) return;
        matched[1]
          .split(/[、,，/]/)
          .map(v => text(v || "").trim())
          .filter(Boolean)
          .forEach(tag => result.push(tag));
      });
      return uniqueStrings(result, 3);
    }

    function cleanMissingNeed(value) {
      return text(value || "")
        .replace(/^缺少/, "")
        .replace(/^相关风险未闭环[:：]?\s*/, "")
        .replace(/^正文中缺少足够的维度关键词、数字或结构化论证$/, "关键数字和结构化论证")
        .replace(/^存在高风险表述[:：]?\s*/, "")
        .replace(/\s+/g, " ")
        .trim();
    }

    function extractLinkedIssue(traceRows) {
      const lines = Array.isArray(traceRows) ? traceRows.map(v => text(v || "").trim()).filter(Boolean) : [];
      const direct = lines.find(v => /^关联规则[:：]/.test(v)) || lines.find(v => /^关联问题[:：]/.test(v)) || "";
      return direct
        .replace(/^关联规则[:：]\s*/, "")
        .replace(/^关联问题[:：]\s*/, "")
        .split(/[；;。]/)[0]
        .trim();
    }

    function extractActionHint(value) {
      const normalized = text(value || "")
        .replace(/\s+/g, " ")
        .split(/请直接围绕|同时补齐|形成“结论-数据-来源-页码”闭环|并做一次复评/i)[0]
        .replace(/^围绕“[^”]+”先补最小闭环[:：]?\s*/i, "")
        .replace(/^围绕当前命中的原文先补1条可复核证据[,，]?\s*/i, "")
        .replace(/^请直接围绕当前命中的原文补1条可复核证据[,，]?\s*/i, "")
        .replace(/[。；;]+$/g, "")
        .trim();
      return /^(补|重算|做|列出|整理|输出|完成|建立|补齐|先补)/.test(normalized) ? normalized : "";
    }

    function resolveDimensionKey(name) {
      const label = text(name || "");
      if (/痛点/.test(label)) return "pain";
      if (/用户画像|用户/.test(label)) return "persona";
      if (/市场规模|市场/.test(label)) return "market";
      if (/竞争|替代/.test(label)) return "competition";
      if (/价值主张|价值/.test(label)) return "value";
      if (/商业模式|商业逻辑/.test(label)) return "business";
      if (/单位经济|财务/.test(label)) return "economics";
      if (/证据强度|证据/.test(label)) return "evidence";
      if (/团队|执行/.test(label)) return "team";
      if (/合规|风险/.test(label)) return "compliance";
      return "generic";
    }

    function defaultNeedByDimension(key) {
      switch (key) {
        case "pain": return "用户原话、问题频率和损失大小";
        case "persona": return "核心用户、决策链和触达路径";
        case "market": return "市场口径、拆解过程和可切入范围";
        case "competition": return "对比对象、替代方案和差异依据";
        case "value": return "用户收益、前后对比和验证结果";
        case "business": return "付费方、成交路径和收入验证";
        case "economics": return "单价、成本、获客成本和回本周期";
        case "evidence": return "原始记录、外部来源和附件索引";
        case "team": return "负责人、资源储备和里程碑结果";
        case "compliance": return "授权边界、资质状态和风险处置";
        default: return "可复核证据";
      }
    }

    function defaultEvidencePack(key) {
      switch (key) {
        case "pain": return ["访谈原话或问卷结果", "场景照片/工单/记录", "问题频率或损失数据"];
        case "persona": return ["核心用户卡片", "访谈样本与决策链", "渠道触达记录"];
        case "market": return ["TAM/SAM/SOM 拆解表", "市场来源链接与页码", "口径说明与测算过程"];
        case "competition": return ["竞品/替代方案对比表", "用户为什么选你的反馈", "差异化指标或案例"];
        case "value": return ["前后对比数据", "试用/测试反馈", "关键指标改善结果"];
        case "business": return ["报价单或定价页", "渠道/客户沟通记录", "付费或试点验证材料"];
        case "economics": return ["单笔测算表", "成本构成与假设", "回本/毛利敏感性表"];
        case "evidence": return ["证据目录表", "原始附件路径", "外部来源与页码"];
        case "team": return ["成员分工表", "过往成果或资源证明", "里程碑进度材料"];
        case "compliance": return ["授权书或合同", "资质/备案状态", "风险应对说明"];
        default: return ["关键结论对应证据", "数据来源", "附件页码"];
      }
    }

    function evidencePackFromMissing(ctx) {
      const rows = [];
      (ctx.needs || []).forEach(item => {
        if (/用户调研/.test(item)) rows.push("访谈/问卷原始记录和样本说明");
        if (/市场分析/.test(item)) rows.push("市场来源、口径拆解表和页码");
        if (/竞品分析/.test(item)) rows.push("竞品与替代方案对比矩阵");
        if (/财务测算/.test(item)) rows.push("单价、成本、毛利与回本测算表");
        if (/落地验证/.test(item)) rows.push("试点结果、合作记录或转化数据");
        if (/团队能力/.test(item)) rows.push("成员履历、分工与交付证明");
        if (/创新验证/.test(item)) rows.push("原型测试、实验结果或用户采纳反馈");
        if (/授权|合规|资质/.test(item)) rows.push("授权文件、资质或合规说明");
      });
      return uniqueStrings(rows.concat(defaultEvidencePack(ctx.key)), 3);
    }

    function buildNarrativeContext(item) {
      const ctx = dimensionActualContext(item);
      const key = resolveDimensionKey(ctx.name);
      const reason = cleanRadarReason(ctx.rationale || "");
      const reasonClauses = splitClauses(reason, 3);
      const terms = uniqueStrings(
        extractQuotedTerms(reason, 3)
          .concat(extractTraceTags(ctx.trace))
          .concat(extractQuotedTerms(ctx.quote, 2)),
        3
      );
      const needs = uniqueStrings((ctx.missing || []).map(cleanMissingNeed).filter(Boolean), 3);
      const cue = terms.length
        ? terms.slice(0, 2).map(v => `“${v}”`).join("、")
        : (ctx.quote ? `“${quoteShort(ctx.quote, 28)}”` : (ctx.traceHint ? `“${quoteShort(ctx.traceHint.replace(/^文本命中[:：]?\s*/, ""), 24)}”` : ""));
      const linkedIssue = extractLinkedIssue(ctx.trace);
      return {
        ...ctx,
        key,
        reason,
        reasonClauses,
        terms,
        cue,
        needs,
        needLead: needs.length ? needs.slice(0, 2).join("、") : defaultNeedByDimension(key),
        linkedIssue,
        action24: extractActionHint(ctx.fix24),
        action72: extractActionHint(ctx.fix72),
        evidencePack: evidencePackFromMissing({ ...ctx, key, needs }),
      };
    }

    function buildDimensionNarratives(item) {
      const ctx = buildNarrativeContext(item);
      const genericCueLine = ctx.cue ? `当前正文里最接近这一维度的内容是${ctx.cue}。` : "";
      switch (ctx.key) {
        case "pain":
          return {
            next: [
              ctx.cue ? `你现在提到的${ctx.cue}更像问题线索，但还没有把“谁在什么场景下反复遇到它”说透。` : "现在更像在描述背景和方案，痛点本身还没有单独钉住。",
              `下一步要补的是${ctx.needLead}，尤其要把用户原话、发生频率和不解决的代价写出来。`,
              ctx.action24 || "别再继续抽象描述，先把一个最典型的痛点场景写实。"
            ],
            plan24: [
              "今天先补 3 条一线样本：谁遇到问题、问题发生在什么环节、造成了什么损失。",
              ctx.cue ? `就围绕${ctx.cue}这段往下补，不需要重写整页背景。` : "优先处理正文里最接近用户场景的那一页。",
              "最少放进 1 句原话、1 个数字和 1 个来源位置。"
            ],
            plan72: [
              "72 小时内整理成一页“场景-痛点-频率-影响”摘要，让评委一眼看懂问题到底有多真实。",
              "把访谈、问卷或现场记录挂到附录，正文只保留最能代表问题的证据。",
              ctx.action72 || "如果不同人群痛点不同，要拆开写，不要混成一个大而全的问题。"
            ],
            evidence: [
              `优先准备：${ctx.evidencePack.join("、")}。`,
              "每条样本都标清对象、时间、来源和页码。",
              "如果只有结论没有原始记录，这一维度还是会被当成主观判断。"
            ],
            risk: [
              "痛点不够实，后面的方案、市场和商业推演都会显得像倒推出来的。",
              ctx.linkedIssue ? `这一块现在最容易被继续追问的是${ctx.linkedIssue}。` : "评委会最常追问的是：这个问题到底是谁在付出代价。",
            ],
          };
        case "persona":
          return {
            next: [
              ctx.cue ? `你已经写到${ctx.cue}这类人群或场景，但还不像一个可以直接触达的核心用户。` : "用户这块已经有方向，但核心人群还没有被写实。",
              `现在最需要补的是${ctx.needLead}，尤其是谁最先使用、谁决策、谁付款。`,
              ctx.action24 || "下一步不要再扩大人群范围，先把最核心的一类用户定下来。"
            ],
            plan24: [
              "今天先做 1 张用户卡片：身份、使用场景、决策角色、预算或支付能力。",
              "再补 2-3 条真实访谈，让“为什么会用、为什么现在用”有明确依据。",
              ctx.cue ? `如果${ctx.cue}只是宽泛标签，要继续往下收窄到一个具体细分。` : "避免把所有可能用户堆在同一段里。"
            ],
            plan72: [
              "72 小时内把用户分层、需求差异和触达方式整理到同一页。",
              "把核心用户、次级用户和影响决策的人分开写，避免“使用者”和“付费者”混在一起。",
              ctx.action72 || "补完后，这一页应该能直接支撑市场、商业模式和渠道三块。"
            ],
            evidence: [
              `优先准备：${ctx.evidencePack.join("、")}。`,
              "样本不要只写“有调研”，要能看出访谈了谁、覆盖了哪类人。",
              "如果画像要成立，至少要有一个可验证的细分群体，而不是泛泛的目标市场。"
            ],
            risk: [
              "用户画像一旦模糊，评委会很容易继续质疑价值主张和获客路径是不是对的。",
              ctx.linkedIssue ? `这一块已经和${ctx.linkedIssue}连在一起了。` : "最常见的扣分点是“写了人群，但不知道怎么触达，也不知道他们为什么会买单”。",
            ],
          };
        case "market":
          return {
            next: [
              ctx.cue ? `文本里已经冒出了${ctx.cue}这类市场线索，但口径还没有落到你真正能拿到的那一层。` : "市场这块有数字或行业表述，但还不是一套能复算的市场拆解。",
              `下一步重点不是再找更大的行业盘子，而是把${ctx.needLead}拆清楚。`,
              ctx.action24 || "至少要让评委看懂总盘子、可触达盘子和近期可成交盘子分别是多少。"
            ],
            plan24: [
              "今天先补 1 张口径表，把 TAM、SAM、SOM 或“总市场-可切入市场-近期成交市场”分开。",
              "每个数字都写清来源、年份、换算方法，别只留下一个总量结论。",
              ctx.cue ? `如果${ctx.cue}里已经有行业数字，就直接从那组数字回溯来源。` : "优先处理正文里已经出现过的规模数字。"
            ],
            plan72: [
              "72 小时内把市场页改成可复算版本，别人照着你的口径可以重新算出同样结果。",
              "再补一层“为什么你们团队现在切得到这块市场”，把渠道能力和市场规模连起来。",
              ctx.action72 || "如果口径跨了多个行业或多个国家，要明确排除过程。"
            ],
            evidence: [
              `优先准备：${ctx.evidencePack.join("、")}。`,
              "正文里只放结论，拆解过程和原始来源可以放附录，但必须能对上页码。",
              "没有口径说明的市场数字，评委通常不会按有效证据处理。"
            ],
            risk: [
              "市场规模如果只剩大数字，没有口径和落点，评委会默认这是包装而不是判断依据。",
              ctx.linkedIssue ? `当前这块还连着${ctx.linkedIssue}，会继续影响后面的商业推演。` : "最常见的追问是：这个市场看起来很大，但你到底能拿哪一部分。",
            ],
          };
        case "competition":
          return {
            next: [
              ctx.cue ? `你现在写到的是${ctx.cue}，更像在介绍自己，还没有把“用户不用你时会选谁”摆出来。` : "竞争这块还停留在自我描述，没有形成对比视角。",
              `下一步要补的是${ctx.needLead}，尤其是直接竞品、替代方案和你为什么会赢。`,
              ctx.action24 || "先把用户现有做法写出来，再讲你的差异，不然壁垒会显得很空。"
            ],
            plan24: [
              "今天先做 1 张对比表：列出 3 个对比对象，再加 1 个替代方案。",
              "比较维度不要只写功能，要写价格、交付速度、效果或使用门槛。",
              ctx.cue ? `如果${ctx.cue}已经在正文里出现，就把它放进同一张表里对照。` : "至少要让评委看到你不是在跟空气竞争。"
            ],
            plan72: [
              "72 小时内把竞品、替代方案和你的优势整合成一页，而不是散落在不同段落。",
              "最好再补 1 组用户选择理由，证明差异化不是团队自己定义出来的。",
              ctx.action72 || "如果你主打的是壁垒，要说明这层壁垒为什么短期内难以复制。"
            ],
            evidence: [
              `优先准备：${ctx.evidencePack.join("、")}。`,
              "对比对象最好能落到具体产品、机构或替代方式，而不是抽象的大类。",
              "有表格还不够，最好再补 1 条用户为什么选你或没选你的反馈。"
            ],
            risk: [
              "如果竞争部分只讲自己，评委会会直接把它理解成“没有验证过用户真实选择场景”。",
              ctx.linkedIssue ? `${ctx.linkedIssue}会让这块追问更集中到“你凭什么赢”。` : "最容易被追问的是：用户今天已经在用什么，为什么要换成你。",
            ],
          };
        case "value":
          return {
            next: [
              ctx.cue ? `现在能看到${ctx.cue}这类方案表达，但“为什么值得被选”还没有被证实。` : "价值主张已经说了方向，但缺少让人信服的结果对比。",
              `下一步要补的是${ctx.needLead}，最好落到更快、更省、更准或更稳这类可比较结果。`,
              ctx.action24 || "别只讲方案结构，先证明用户得到的具体收益。"
            ],
            plan24: [
              "今天先补 1 组前后对比：使用前的问题，使用后的改善，改善幅度是多少。",
              "如果没有完整实验，就先给 1 个最小测试结果或试用反馈。",
              ctx.cue ? `围绕${ctx.cue}那段去补结果，不要重新换一个卖点。` : "优先补正文里已经出现过的主张，而不是新增新卖点。"
            ],
            plan72: [
              "72 小时内把价值主张改成“用户问题-你的方案-结果差异”三段式。",
              "再补 2-3 条验证材料，让主张不只是团队自述。",
              ctx.action72 || "如果不同用户拿到的价值不同，要分开表述，不要混成一句万能收益。"
            ],
            evidence: [
              `优先准备：${ctx.evidencePack.join("、")}。`,
              "最好能拿出用户反馈或测试结果，而不是只由团队自己总结收益。",
              "每个价值点都要能对应到一条结果证据。"
            ],
            risk: [
              "价值主张一旦没有结果支撑，就会被认为只是产品介绍，没有证明用户真的在乎。",
              ctx.linkedIssue ? `这一块还会持续触发${ctx.linkedIssue}相关追问。` : "评委通常会继续问：你到底比现有做法好多少，证据在哪里。",
            ],
          };
        case "business":
          return {
            next: [
              ctx.cue ? `稿子里已经写到${ctx.cue}，说明你开始在讲怎么做生意，但交易链条还没有闭合。` : "商业模式已经有轮廓，但还看不见完整交易路径。",
              `当前最欠的是${ctx.needLead}，评委还看不清谁付费、在什么场景成交、收入怎么持续回来。`,
              ctx.action24 || "下一步不要再堆模式概念，直接把一条真实收费路径写实。"
            ],
            plan24: [
              "今天先补 1 条交易链：客户是谁、谁付钱、买的是什么、通过什么渠道成交。",
              "如果还没有真实成交，就拿试点、报价或意向沟通记录先做最小证明。",
              ctx.cue ? `最好就从${ctx.cue}这段往下补，把模式写成一个可执行动作。` : "把最接近收费或渠道的那一段扩成完整动作。"
            ],
            plan72: [
              "72 小时内把商业页改成“客户-付费方-渠道-收入来源-复购/扩展”五段。",
              "再补 2-3 条渠道或客户反馈，证明这条路径不是纸面想象。",
              ctx.action72 || "如果商业模式依赖某个关键渠道，也要补一条该渠道可达性的证据。"
            ],
            evidence: [
              `优先准备：${ctx.evidencePack.join("、")}。`,
              "如果暂时没有付费截图，也要给出明确的报价、沟通记录或试点验证。",
              "商业模式要成立，证据最好能同时覆盖“谁买”和“为什么买”。"
            ],
            risk: [
              "如果这里只停留在“有渠道、有模式”的表述，评委会更容易理解成方向感有了，但变现机制还没被证明。",
              ctx.linkedIssue ? `这块已经和${ctx.linkedIssue}挂上了，会直接拖累商业可信度。` : "最常见的追问是：第一个付费客户怎么来，第二个还能不能复制。",
            ],
          };
        case "economics":
          return {
            next: [
              ctx.cue ? `现在已经出现了${ctx.cue}这类财务片段，但还算不出一单到底赚不赚钱。` : "财务里有零散数据，但还没有形成单位经济模型。",
              `下一步最该补的是${ctx.needLead}，把单价、成本、获客成本和回本周期放到同一张表里。`,
              ctx.action24 || "评委要看的不是“有收入和成本词”，而是这套模型能不能跑通。"
            ],
            plan24: [
              "今天先算一个最小单位：卖一单、服务一单或部署一台设备，到底收入多少、成本多少。",
              "如果 CAC/LTV 还拿不到完整值，也先把假设、计算口径和数据来源写清楚。",
              ctx.cue ? `围绕${ctx.cue}对应的数据补，不要再换一套新的财务口径。` : "优先处理正文里已经出现过的收入或成本数字。"
            ],
            plan72: [
              "72 小时内把单位经济改成完整测算页，至少覆盖保守、基准两种情景。",
              "除了毛利，还要让人看见现金流、回本周期和规模放大后的变化。",
              ctx.action72 || "如果关键变量波动很大，顺手补一版敏感性分析。"
            ],
            evidence: [
              `优先准备：${ctx.evidencePack.join("、")}。`,
              "假设值也可以写，但必须标注它来自报价、访谈、历史交易还是公开数据。",
              "没有口径的财务数字，评委通常不会把它当成有效测算。"
            ],
            risk: [
              "单位经济不清，前面的市场和商业模式都会被追问成“规模越大，是不是亏得越多”。",
              ctx.linkedIssue ? `当前最敏感的追问已经落在${ctx.linkedIssue}。` : "这类项目最容易在答辩时被卡在单价、成本和回本周期三个问题上。",
            ],
          };
        case "evidence":
          return {
            next: [
              ctx.cue ? `现在材料里已经有${ctx.cue}这类内容，但关键判断大多还停留在项目方自述。` : "当前不是没有内容，而是关键结论还没有被证据链接住。",
              `下一步最该补的是${ctx.needLead}，让正文、附件和外部来源一一对上。`,
              ctx.action24 || "先把最关键的几条结论挂上证据，不要继续新增没有来源的新结论。"
            ],
            plan24: [
              "今天先挑 3 条最重要结论，各补 1 条可复核证据，并写清附件位置。",
              "优先补外部来源、第三方材料或原始记录，减少纯自述占比。",
              ctx.cue ? `从${ctx.cue}对应的结论开始做证据索引，最省改动。` : "从评委最先会看的结论开始挂证据。"
            ],
            plan72: [
              "72 小时内做出一张证据目录表：结论、证据类型、来源、附件、页码一一对应。",
              "把正文里的大结论都能追溯到原始材料，附件里再放完整记录。",
              ctx.action72 || "补完后，评委翻到任一结论都应该能马上找到出处。"
            ],
            evidence: [
              `优先准备：${ctx.evidencePack.join("、")}。`,
              "正文不是堆附件的地方，但每条重要判断都必须能追溯到附件。",
              "只要还停留在“我们认为”“我们判断”，证据强度就上不去。"
            ],
            risk: [
              "证据强度如果上不来，其他维度即使写得完整，也会被一起压分。",
              ctx.linkedIssue ? `${ctx.linkedIssue}背后通常也是证据不足，不只是写法问题。` : "评委会默认：没有来源的结论，可信度低于有来源但不完美的结论。",
            ],
          };
        case "team":
          return {
            next: [
              ctx.cue ? `现在已经写到${ctx.cue}这类团队或资源信息，但还看不出谁能把事情按时做完。` : "团队与执行这块有表述，但责任和交付关系还不够清楚。",
              `下一步重点补${ctx.needLead}，尤其是负责人、过往成果、现有资源和里程碑之间的对应关系。`,
              ctx.action24 || "别只写“团队很强”，先写清核心成员各自拿什么结果来支撑当前计划。"
            ],
            plan24: [
              "今天先列出核心 3 人：负责什么、做过什么、当前在项目里交付什么。",
              "再补 1 条近期里程碑，写清时间、负责人和可验收结果。",
              ctx.cue ? `如果${ctx.cue}只是资源口号，要继续往下落到具体人和具体任务。` : "优先处理最关键的岗位，而不是把所有成员平均铺开。"
            ],
            plan72: [
              "72 小时内把团队页改成“角色-能力-历史成果-当前任务-节点”结构。",
              "如果项目依赖外部资源，也要补上合作方、支持方式和当前状态。",
              ctx.action72 || "补完后，评委应该能直接看懂这件事为什么是你们来做。"
            ],
            evidence: [
              `优先准备：${ctx.evidencePack.join("、")}。`,
              "团队证据最好不是简历堆砌，而是能证明“这个人真的做过这类事”。",
              "执行计划要能对应到具体负责人和时间点。"
            ],
            risk: [
              "团队与执行写得太虚，会让整个项目像“想法不错，但落地不在你们手里”。",
              ctx.linkedIssue ? `${ctx.linkedIssue}会把追问集中到交付能力和节点可信度。` : "评委最常追问的是：项目很好，为什么偏偏是你们能做成。",
            ],
          };
        case "compliance":
          return {
            next: [
              ctx.cue ? `现在已经提到${ctx.cue}这类合规线索，但风险边界还没有写清。` : "合规与风险这块已经有提示，但哪些问题已解决、哪些仍在暴露并不清楚。",
              `下一步要补的是${ctx.needLead}，尤其要写明哪些内容已授权、哪些在申请、哪些暂时不能碰。`,
              ctx.action24 || "这一页最怕模糊表述，越是高风险内容越要直接写清状态。"
            ],
            plan24: [
              "今天先列 1 张风险清单：风险点、当前状态、已有措施、剩余缺口。",
              "如果涉及版权、数据、资质或供应链，先把最敏感的一条证据放上来。",
              ctx.cue ? `就围绕${ctx.cue}对应的风险先补，不要泛泛而谈“我们会注意合规”。` : "优先补当前最可能影响落地的那条合规问题。"
            ],
            plan72: [
              "72 小时内把合规页改成“风险点-证据-处理方式-时间状态”结构。",
              "把授权书、合同、资质状态或法务说明补进附录，正文只保留关键结论。",
              ctx.action72 || "如果某项风险还没解决，也要明确说清楚你的过渡方案。"
            ],
            evidence: [
              `优先准备：${ctx.evidencePack.join("、")}。`,
              "合规问题最忌讳“口头承诺”，没有文件状态的说明几乎不会被采信。",
              "每个高风险点都最好对应一条正式材料或明确状态。"
            ],
            risk: [
              "合规风险一旦写得含糊，评委会直接下调项目落地可信度。",
              ctx.linkedIssue ? `当前已经暴露出的敏感点是${ctx.linkedIssue}。` : "这类问题通常不是小扣分，而是会影响整个项目能不能被放心推进。",
            ],
          };
        default:
          return {
            next: [
              genericCueLine || `${ctx.name}这一块已经有初步内容，但关键判断还不够落地。`,
              `下一步把${ctx.needLead}补齐，并尽量接到正文已经写出的那段内容上。`,
              ctx.action24 || "优先补最容易被评委直接追问的一条证据。"
            ],
            plan24: [
              "今天先补 1 条最小可复核证据，让这一维度不再只停留在概念表述。",
              ctx.action24 || "优先处理最薄弱的那一页。",
              "做完后至少要能回答“结论是什么、数据来自哪、页码在哪里”。"
            ],
            plan72: [
              "72 小时内把正文和附件整理成完整证据链。",
              ctx.action72 || "把关键论证拆成更易复核的结构。",
              "确保每个判断都能找到对应来源。"
            ],
            evidence: [
              `优先准备：${ctx.evidencePack.join("、")}。`,
              "证据尽量和正文判断一一对应。",
              "没有来源位置的材料很难形成有效支撑。"
            ],
            risk: [
              "如果这一维度继续停留在概念层，后续提分空间会很有限。",
              ctx.linkedIssue ? `当前相关追问会集中在${ctx.linkedIssue}。` : "评委通常会优先追问这一维度的证据来源。",
            ],
          };
      }
    }

    function renderRichAnalysisPanel(entries, tone = "plan", emptyText = "暂无") {
      const rows = Array.isArray(entries)
        ? entries.filter(item => item && (text(item.title || "").trim() || (Array.isArray(item.body) && item.body.length)))
        : [];
      if (!rows.length) return `<div class="muted">${escapeHtml(emptyText)}</div>`;
      return `
        <div class="analysis-rich ${escapeHtml(tone)}">
          ${rows.map((item, idx) => `
            <div class="analysis-item">
              <div>
                <div class="analysis-item-head">${escapeHtml(text(item.title || `要点`))}</div>
                ${text(item.subtitle || "").trim() ? `<div class="analysis-item-sub">${escapeHtml(text(item.subtitle || ""))}</div>` : ""}
                <div class="analysis-item-body">
                  ${(Array.isArray(item.body) ? item.body : []).map(seg => `<div>${escapeHtml(seg)}</div>`).join("")}
                </div>
                ${(Array.isArray(item.chips) && item.chips.length) ? `<div class="analysis-meta">${item.chips.map(seg => `<span class="analysis-chip">${escapeHtml(seg)}</span>`).join("")}</div>` : ""}
              </div>
            </div>
          `).join("")}
        </div>
      `;
    }

    function getNextStepGrounding(record) {
      const output = ((record || {}).system_output || {});
      return (output.next_step_grounding && typeof output.next_step_grounding === "object") ? output.next_step_grounding : {};
    }

    function getTopIssuesForDisplay(record) {
      const output = ((record || {}).system_output || {});
      const rows = Array.isArray(output.consistency_issues_top3) && output.consistency_issues_top3.length
        ? output.consistency_issues_top3
        : (Array.isArray(output.consistency_issues) ? output.consistency_issues : []);
      return prepareIssuesForDisplay(rows, { includeFallbackNoise: false, limit: 3 });
    }

    function linesToMarkdown(rows, fallback = "暂无") {
      const list = Array.isArray(rows) ? rows.map(v => text(v || "").trim()).filter(Boolean) : [];
      return list.length ? list.join("\n") : fallback;
    }

    function buildGroundedNextSummary(record, aiText = "") {
      const dimRows = getDisplayDimensionRows(record);
      const rows = dimRows.slice(0, ANALYSIS_ITEM_LIMIT).map(item => {
        const ctx = buildNarrativeContext(item);
        const narrative = buildDimensionNarratives(item);
        return entry(
          ctx.name,
          `当前 ${ctx.score.toFixed(2)}/10`,
          narrative.next,
          [dimensionAnchorText(item)]
        );
      });
      if (!rows.length && text(aiText || "").trim()) {
        return [entry("下一步建议", "", normalizeSentenceList(aiText, 4), [])];
      }
      return rows;
    }

    function getNarrativeAnchorMention(ctx, maxLen = 26) {
      if (ctx.quote) return `“${quoteShort(ctx.quote, maxLen).replace(/^\[[^\]]+\]\s*/, "")}”`;
      if (Array.isArray(ctx.terms) && ctx.terms.length) {
        return ctx.terms.slice(0, 2).map(v => `“${quoteShort(v, maxLen)}”`).join("、");
      }
      if (ctx.traceHint) {
        return `“${quoteShort(ctx.traceHint.replace(/^文本命中[:：]?\s*/, ""), maxLen)}”`;
      }
      return "";
    }

    function getNarrativeGapClause(ctx) {
      const candidates = []
        .concat(Array.isArray(ctx.reasonClauses) ? ctx.reasonClauses : [])
        .concat(splitClauses(ctx.reason || "", 2))
        .map(v => text(v || "").replace(/^但问题在于/, "").replace(/^尤其是/, "").trim())
        .filter(Boolean);
      return candidates.find(v => /缺少|不足|没有|未能|未被|还没有|不够|断裂|不成立|不清楚|不明确|没/.test(v)) || "";
    }

    function getNeedPhrase(ctx, limit = 2) {
      const needs = Array.isArray(ctx.needs) ? ctx.needs.slice(0, limit) : [];
      return needs.length ? needs.join("、") : text(ctx.needLead || "").trim();
    }

    function getEvidenceFocus(ctx) {
      const pack = Array.isArray(ctx.evidencePack) ? ctx.evidencePack.filter(Boolean) : [];
      const needs = Array.isArray(ctx.needs) ? ctx.needs : [];
      if (!pack.length) return "可复核样本、来源和页码";
      if (needs.length) {
        return `${pack.slice(0, 2).join("、")}，优先对应${needs.slice(0, 2).join("、")}`;
      }
      return pack.slice(0, 2).join("、");
    }

    function getRiskConsequence(ctx) {
      switch (ctx.key) {
        case "pain": return "痛点如果还停留在概念层，后面的方案优势会像倒推结论。";
        case "persona": return "用户边界不清时，价值主张和渠道判断会一起变虚。";
        case "market": return "市场数字如果不能复算，规模判断会被当成包装口径。";
        case "competition": return "竞品和替代方案不落地时，差异化会被理解成自说自话。";
        case "value": return "价值主张没有结果对照，评委很容易把它当成功能介绍。";
        case "business": return "交易路径没有闭上，商业模式会被看成概念拼接。";
        case "economics": return "单位经济没算透，答辩时会直接被追问规模放大后是否更亏。";
        case "evidence": return "证据链一旦断开，其他维度即使写得完整也会被一起压分。";
        case "team": return "责任和里程碑不对应时，项目会显得主要靠设想推进。";
        case "compliance": return "风险边界说不清时，项目落地可信度会被整体下调。";
        default: return "如果还是停留在概念描述，这一块的提分空间会很有限。";
      }
    }

    function build72hLines(ctx) {
      const anchor = getNarrativeAnchorMention(ctx, 24);
      const gap = getNarrativeGapClause(ctx);
      const needPhrase = getNeedPhrase(ctx, 2);
      const action = text(ctx.action72 || "").trim();
      const lines = [];
      if (anchor) {
        lines.push(`72 小时内先不要另起一套新说法，直接围绕${anchor}这部分往下补，把现有表述扩成可复核的一页。`);
      } else {
        lines.push(`72 小时内先把 ${ctx.name} 这一块收拢成一页，不再分散写在不同段落里。`);
      }
      if (gap) {
        lines.push(`从现有内容看，真正卡住这一块的是${gap}，这 72 小时先把${needPhrase}补实。`);
      } else {
        lines.push(`这一轮重点不是扩写篇幅，而是把${needPhrase}补成“结论-数据-来源-页码”能对上的闭环。`);
      }
      lines.push(action || `整理完成后，正文里的判断、附件里的材料和引用页码应该可以一一对上。`);
      return uniqueStrings(lines, 3);
    }

    function buildEvidenceLines(ctx) {
      const anchor = getNarrativeAnchorMention(ctx, 24);
      const focus = getEvidenceFocus(ctx);
      const needPhrase = getNeedPhrase(ctx, 2);
      const lines = [];
      if (anchor) {
        lines.push(`如果正文里保留${anchor}这类表述，附件里就要补上能直接支撑它的材料，优先准备${focus}。`);
      } else {
        lines.push(`这一块不要平均补材料，先围绕最核心判断准备${focus}。`);
      }
      lines.push(`就当前缺口看，${needPhrase}最好分别落到具体样本、数据来源或对比表上，避免只留下总结性结论。`);
      lines.push("每份材料都尽量标清对象、时间、来源和页码，让老师翻到这里时能马上对上正文。");
      return uniqueStrings(lines, 3);
    }

    function buildRiskLines(ctx) {
      const gap = getNarrativeGapClause(ctx);
      const anchor = getNarrativeAnchorMention(ctx, 22);
      const lines = [];
      if (gap) {
        lines.push(`这一块当前暴露出来的风险主要在于${gap}。`);
      } else if (anchor) {
        lines.push(`虽然已经写到${anchor}，但如果没有后续支撑，这段内容在答辩里很容易被继续追问。`);
      } else {
        lines.push(`这一块目前最大的风险是判断已经提出，但支撑它的材料还不够稳。`);
      }
      if (ctx.linkedIssue) {
        lines.push(`它现在还和${ctx.linkedIssue}连在一起，一旦这条问题被问到，相关页面会被一起翻出来核对。`);
      }
      lines.push(getRiskConsequence(ctx));
      return uniqueStrings(lines, 3);
    }

    function build72hPlan(record, aiText = "") {
      const dimRows = getDisplayDimensionRows(record);
      const rows = dimRows.slice(0, ANALYSIS_ITEM_LIMIT).map((item) => {
        const ctx = buildNarrativeContext(item);
        return entry(
          ctx.name,
          "72 小时内形成完整闭环",
          build72hLines(ctx),
          [dimensionAnchorText(item)]
        );
      });
      if (rows.length) return rows;
      return text(aiText || "").trim() ? [entry("72小时执行计划", "", normalizeSentenceList(aiText, 4), [])] : [];
    }

    function buildEvidenceChecklist(record, aiText = "") {
      const dimRows = getDisplayDimensionRows(record);
      const rows = dimRows.slice(0, ANALYSIS_ITEM_LIMIT).map(item => {
        const ctx = buildNarrativeContext(item);
        return entry(
          ctx.name,
          "建议提供证据",
          buildEvidenceLines(ctx),
          [dimensionAnchorText(item)]
        );
      });
      if (rows.length) return rows;
      return text(aiText || "").trim() ? [entry("建议提供证据", "", normalizeSentenceList(aiText, 4), [])] : [];
    }

    function buildRiskReminder(record, aiText = "") {
      const dimRows = getDisplayDimensionRows(record);
      const topIssues = getTopIssuesForDisplay(record);
      const rows = dimRows.slice(0, ANALYSIS_ITEM_LIMIT).map(item => {
        const ctx = buildNarrativeContext(item);
        return entry(
          ctx.name,
          `当前 ${ctx.score.toFixed(2)}/10`,
          buildRiskLines(ctx),
          [dimensionAnchorText(item)]
        );
      });
      topIssues.slice(0, 1).forEach(item => {
        rows.push(entry(
          `${text(item.rule_id || "").trim()} ${text(item.name || "").trim()}`.trim() || "关键一致性风险",
          text(item.severity || "").trim() ? `风险等级：${text(item.severity || "").trim()}` : "",
          [
            text(item.impact || item.llm_reason || item.reason || item.description || "").trim() || "如果不修，对应维度会继续被压低。",
          ],
          [
            text(item.project_quote || item.problem_anchor || "").trim() ? `对应原文：${quoteShort(text(item.project_quote || item.problem_anchor || "").trim())}` : "",
          ]
        ));
      });
      if (rows.length) return rows;
      return text(aiText || "").trim() ? [entry("风险提醒", "", normalizeSentenceList(aiText, 4), [])] : [];
    }

    function bindRadarTooltip(activeMap, compareMap, activeReasonMap, compareReasonMap, activeDetailMap, compareDetailMap) {
      const wrap = $("scoreRadar").closest(".radar-wrap");
      const tip = $("radarTooltip");
      if (!wrap || !tip) return;

      let hideTimer = null;
      const clearHideTimer = () => {
        if (hideTimer) {
          window.clearTimeout(hideTimer);
          hideTimer = null;
        }
      };
      const hideTip = () => {
        clearHideTimer();
        tip.classList.add("hidden");
      };
      const hideTipDelayed = () => {
        clearHideTimer();
        hideTimer = window.setTimeout(() => tip.classList.add("hidden"), 700);
      };
      const moveTip = (evt) => {
        const rect = wrap.getBoundingClientRect();
        const left = evt.clientX - rect.left + 10;
        const top = evt.clientY - rect.top - 8;
        tip.style.left = `${Math.max(8, Math.min(left, rect.width - 340))}px`;
        tip.style.top = `${Math.max(8, Math.min(top, rect.height - 250))}px`;
      };
      const nodes = $("scoreRadar").querySelectorAll("circle[data-dim]");
      nodes.forEach(node => {
        node.addEventListener("mouseenter", (evt) => {
          clearHideTimer();
          const idx = Number(node.getAttribute("data-dim") || 0);
          const mode = node.getAttribute("data-mode") || "active";
          const dims = getDimensionNames(state.activeRecord);
          const dim = dims[idx] || "维度";
          const map = mode === "compare" ? (compareMap || {}) : (activeMap || {});
          const reasonMap = mode === "compare" ? (compareReasonMap || {}) : (activeReasonMap || {});
          const detailMap = mode === "compare" ? (compareDetailMap || {}) : (activeDetailMap || {});
          const detail = detailMap[dim] || { score: Number(map[dim] || 0), base: Number(map[dim] || 0), evidence: Number(map[dim] || 0) };
          const scoreLine = `得分${Number(detail.score || 0).toFixed(2)}（基准${Number(detail.base || 0).toFixed(2)}，证据得分${Number(detail.evidence || 0).toFixed(1)}）`;
          const versionLabel = mode === "compare" ? "对比版本" : "当前版本";
          tip.innerHTML = `
            <div class="t-head">
              <span class="t-tag">${escapeHtml(versionLabel)}</span>
              <span class="t-dim">${escapeHtml(dim)}</span>
              <span class="t-score">${escapeHtml(scoreLine)}</span>
            </div>
            <div class="t-reason">${escapeHtml(buildRadarTooltipParagraph(detail, reasonMap[dim]))}</div>
          `;
          tip.classList.remove("hidden");
          moveTip(evt);
        });
        node.addEventListener("mousemove", moveTip);
        node.addEventListener("mouseleave", hideTipDelayed);
      });
      tip.onmouseenter = clearHideTimer;
      tip.onmouseleave = hideTipDelayed;
      $("scoreRadar").onmouseleave = hideTipDelayed;
      wrap.onmouseleave = hideTipDelayed;
      wrap.onmouseenter = clearHideTimer;
    }

    function renderRadarChart(activeMap, compareMap = null, activeReasonMap = {}, compareReasonMap = {}, activeDetailMap = {}, compareDetailMap = {}) {
      const dims = getDimensionNames(state.activeRecord);
      const svg = $("scoreRadar");
      const legend = $("scoreRadarLegend");
      const width = 640;
      const height = 360;
      const cx = 320;
      const cy = 180;
      const radius = 118;
      const layers = 5;
      const total = dims.length;
      const colorA = "#0f4aa1";
      const colorB = "#ef4444";

      const layerPolys = [];
      for (let lv = 1; lv <= layers; lv++) {
        const r = radius * (lv / layers);
        const points = dims.map((_, idx) => {
          const angle = (-Math.PI / 2) + (idx * 2 * Math.PI / total);
          return `${(cx + Math.cos(angle) * r).toFixed(2)},${(cy + Math.sin(angle) * r).toFixed(2)}`;
        }).join(" ");
        layerPolys.push(`<polygon points="${points}" fill="none" stroke="#d7e2ef" stroke-width="1" />`);
      }

      const axisLines = dims.map((_, idx) => {
        const angle = (-Math.PI / 2) + (idx * 2 * Math.PI / total);
        const x = cx + Math.cos(angle) * radius;
        const y = cy + Math.sin(angle) * radius;
        return `<line x1="${cx}" y1="${cy}" x2="${x.toFixed(2)}" y2="${y.toFixed(2)}" stroke="#d7e2ef" stroke-width="1" />`;
      }).join("");

      const labels = dims.map((name, idx) => {
        const angle = (-Math.PI / 2) + (idx * 2 * Math.PI / total);
        const x = cx + Math.cos(angle) * (radius + 26);
        const y = cy + Math.sin(angle) * (radius + 26);
        return `<text x="${x.toFixed(2)}" y="${y.toFixed(2)}" text-anchor="middle" dominant-baseline="middle" font-size="12" fill="#334155">${escapeHtml(name)}</text>`;
      }).join("");

      const activePoints = dims.map((name, idx) => radarPoint(cx, cy, radius, idx, total, activeMap[name] || 0));
      const activePoly = activePoints.map(p => `${p.x.toFixed(2)},${p.y.toFixed(2)}`).join(" ");
      const activeNodes = activePoints.map((p, idx) => (
        `<circle cx="${p.x.toFixed(2)}" cy="${p.y.toFixed(2)}" r="4.2" fill="${colorA}" stroke="#fff" stroke-width="1.5" data-dim="${idx}" data-mode="active"></circle>`
      )).join("");

      let comparePolyHtml = "";
      let compareNodeHtml = "";
      if (compareMap) {
        const comparePoints = dims.map((name, idx) => radarPoint(cx, cy, radius, idx, total, compareMap[name] || 0));
        const comparePoly = comparePoints.map(p => `${p.x.toFixed(2)},${p.y.toFixed(2)}`).join(" ");
        comparePolyHtml = `<polygon points="${comparePoly}" fill="${colorB}" fill-opacity="0.12" stroke="${colorB}" stroke-width="2" />`;
        compareNodeHtml = comparePoints.map((p, idx) => (
          `<circle cx="${p.x.toFixed(2)}" cy="${p.y.toFixed(2)}" r="3.8" fill="${colorB}" stroke="#fff" stroke-width="1" data-dim="${idx}" data-mode="compare"></circle>`
        )).join("");
      }

      svg.innerHTML = `
        <rect x="0" y="0" width="${width}" height="${height}" fill="#fbfdff"></rect>
        ${layerPolys.join("")}
        ${axisLines}
        <polygon points="${activePoly}" fill="${colorA}" fill-opacity="0.16" stroke="${colorA}" stroke-width="2.5" />
        ${comparePolyHtml}
        ${activeNodes}
        ${compareNodeHtml}
        ${labels}
      `;

      legend.innerHTML = `
        <span><span class="radar-dot" style="background:${colorA};"></span>当前版本</span>
        ${compareMap ? `<span><span class="radar-dot" style="background:${colorB};"></span>对比版本</span>` : ""}
        <span class="muted">悬浮点位可查看维度得分与打分理由（不展示证据原文）</span>
      `;
      bindRadarTooltip(activeMap, compareMap, activeReasonMap, compareReasonMap, activeDetailMap, compareDetailMap);
    }

    function getDemoMessagesForWorkflow(agent, workflowId = "") {
      const workflowKey = text(workflowId || "").trim() || text(((state.agentModes || {})[agent]) || "default").trim() || "default";
      const scoped = (((DEMO_CONVERSATIONS || {})[agent] || {})[workflowKey]) || (((DEMO_CONVERSATIONS || {})[agent] || {}).default) || [];
      return Array.isArray(scoped) ? scoped.map(item => ({ ...item })) : [];
    }

    function ensureDemoMessages(agent, options = {}) {
      const rows = state.histories[agent] || [];
      const workflow = getCurrentAgentWorkflow(agent);
      const workflowId = text(options.workflowId || (workflow || {}).id || "default").trim() || "default";
      const force = Boolean(options.force);
      const kind = text((((state || {}).historyKinds || {})[agent]) || "").trim();
      const shouldRefreshDemo = !rows.length || /^demo:/.test(kind);
      if (!force && !shouldRefreshDemo) return;
      state.histories[agent] = getDemoMessagesForWorkflow(agent, workflowId);
      if (!state.historyKinds || typeof state.historyKinds !== "object") {
        state.historyKinds = { learning: "", coach: "", judge: "" };
      }
      state.historyKinds[agent] = `demo:${workflowId}`;
    }

    async function api(path, method = "GET", payload = null, asForm = false) {
      const options = { method, headers: {} };
      let url = path;
      if (method === "GET" && payload && typeof payload === "object") {
        const q = new URLSearchParams(payload).toString();
        if (q) url += `?${q}`;
      } else if (payload != null) {
        if (asForm) {
          options.body = payload;
        } else {
          options.headers["Content-Type"] = "application/json";
          options.body = JSON.stringify(payload);
        }
      }
      const resp = await fetch(url, options);
      let body = {};
      try { body = await resp.json(); } catch (_e) {}
      return body;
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
      $("competitionTemplate").innerHTML = options;
    }

    function renderEvidenceRubricOptions(selected = "") {
      const dims = getDimensionNames(state.activeRecord);
      const options = dims.map(name => `<option value="${escapeHtml(name)}" ${name === selected ? "selected" : ""}>${escapeHtml(name)}</option>`).join("");
      const filterOptions = `<option value="">全部维度</option>` + dims.map(name => `<option value="${escapeHtml(name)}">${escapeHtml(name)}</option>`).join("");
      $("evRubric").innerHTML = options;
      $("evFilterRubric").innerHTML = filterOptions;
    }

    async function loadRubricConfig() {
      const res = await api("/rubric/config", "GET");
      if (res.code !== 200) {
        state.rubricDimensions = DEFAULT_DIMENSIONS.slice();
        renderCompetitionTemplateOptions("innovation_entrepreneurship");
        renderEvidenceRubricOptions();
        return;
      }
      const data = res.data || {};
      const dims = Array.isArray(data.dimensions) ? data.dimensions : [];
      state.rubricDimensions = dims.map(item => text((item || {}).name || "").trim()).filter(Boolean);
      state.competitionTemplates = Array.isArray(data.competition_templates) ? data.competition_templates : [];
      renderCompetitionTemplateOptions(text(data.default_competition_template || "innovation_entrepreneurship").trim());
      renderEvidenceRubricOptions();
    }

    function setStatus(id, msg, type = "") {
      const el = $(id);
      el.className = `status ${type}`.trim();
      el.textContent = text(msg);
    }

    function writeStudentIdentity(studentName, studentId, options = {}) {
      const applyToEntry = options.applyToEntry !== false;
      const name = text(studentName).trim();
      const sid = text(studentId).trim();
      state.currentUserName = name;
      state.currentUserId = sid;
      if (applyToEntry) {
        $("entryStudentName").value = name;
        $("entryStudentId").value = sid;
      }
      $("studentName").value = name;
      $("studentId").value = sid;
    }

    function clearStudentIdentity(options = {}) {
      const preserveEntryFields = Boolean(options.preserveEntryFields);
      const previousStudentId = text(state.currentUserId || "").trim();
      state.userReady = false;
      state.currentUserName = "";
      state.currentUserId = "";
      state.conversationArchiveOwnerKey = "";
      state.conversationVisitOwnerKey = "";
      state.conversationVisitId = "";
      state.conversationVisitStartedAt = 0;
      state.conversationAutoRestore = { learning: false, coach: false, judge: false };
      state.conversationDrawerOpen = false;
      state.conversationDrawerLoading = false;
      state.conversationDrawerLoadingLabel = "";
      state.conversationDrawerView = "projects";
      state.conversationDrawerProjectKey = "";
      state.conversationDrawerVisitKey = "";
      state.worklogGraphModalOpen = false;
      state.worklogGraphModalGraph = null;
      state.worklogGraphModalTitle = "";
      state.worklogGraphModalSub = "";
      renderWorklogGraphModal();
      state.conversationDrawerFilter = "all";
      if (previousStudentId) {
        try {
          window.sessionStorage.removeItem(`venture_agent_student_chat_visit_v1::${previousStudentId}`);
        } catch (_e) {}
      }
      if (!preserveEntryFields) {
        $("entryStudentName").value = "";
        $("entryStudentId").value = "";
      }
      $("studentName").value = "";
      $("studentId").value = "";
    }

    function getStudentIdentitySnapshot() {
      const studentName = text(state.currentUserName || $("studentName").value || $("entryStudentName").value || "").trim();
      const studentId = text(state.currentUserId || $("studentId").value || $("entryStudentId").value || "").trim();
      return {
        studentName,
        studentId,
        hasIdentity: Boolean(studentName || studentId),
      };
    }

    function formatStudentIdentityLabel(identity = null) {
      const current = identity && typeof identity === "object" ? identity : getStudentIdentitySnapshot();
      if (current.studentName && current.studentId) return `${current.studentName} / ${current.studentId}`;
      return current.studentName || current.studentId || "未进入平台";
    }

    function persistStudentEntry(studentName, studentId) {
      try {
        const payload = {
          student_name: text(studentName).trim(),
          student_id: text(studentId).trim(),
        };
        window.localStorage.setItem(STUDENT_ENTRY_STORAGE_KEY, JSON.stringify(payload));
      } catch (_e) {}
    }

    function readPersistedStudentEntry() {
      try {
        const raw = window.localStorage.getItem(STUDENT_ENTRY_STORAGE_KEY) || "";
        if (!raw) return null;
        const data = JSON.parse(raw);
        const studentName = text(data.student_name || "").trim();
        const studentId = text(data.student_id || "").trim();
        if (!studentName || !studentId) return null;
        return { studentName, studentId };
      } catch (_e) {
        return null;
      }
    }

    function clearPersistedStudentEntry() {
      try {
        window.localStorage.removeItem(STUDENT_ENTRY_STORAGE_KEY);
      } catch (_e) {}
    }

    function readStudentEntryFromQuery() {
      try {
        const params = new URLSearchParams(window.location.search || "");
        const studentName = text(params.get("student_name") || "").trim();
        const studentId = text(params.get("student_id") || "").trim();
        if (!studentName || !studentId) return null;
        return { studentName, studentId };
      } catch (_e) {
        return null;
      }
    }

    function buildStudentWorkbenchUrl(studentName, studentId) {
      return "/student-workbench/app";
    }

    function setPreloadViewMode(mode) {
      const isApp = text(mode || "").trim() === "app";
      document.documentElement.classList.toggle("preload-app", isApp);
      document.documentElement.classList.toggle("preload-entry", !isApp);
    }

    async function validateStudentIdentity(studentName, studentId) {
      const res = await api("/public/validate_user", "POST", {
        role: "student",
        user_id: text(studentId).trim(),
        user_name: text(studentName).trim(),
      });
      return res;
    }

    async function loginStudentSession(studentName, studentId) {
      const res = await api("/web/session/login", "POST", {
        role: "student",
        user_id: text(studentId).trim(),
        user_name: text(studentName).trim(),
      });
      return res;
    }

    async function fetchStudentSessionIdentity() {
      const res = await api("/web/session/me");
      if (res.code !== 200 || !res.data || !res.data.user) return null;
      const user = res.data.user || {};
      if (text(user.role || "").trim() !== "student") return null;
      const studentName = text(user.user_name || "").trim();
      const studentId = text(user.user_id || user.student_id || "").trim();
      if (!studentName || !studentId) return null;
      return { studentName, studentId };
    }

    async function applyStudentIdentity(studentName, studentId, options = {}) {
      const skipLoad = Boolean(options.skipLoad);
      state.userReady = true;
      writeStudentIdentity(studentName, studentId);
      ensureConversationVisitContext(studentId, { forceNew: true });
      loadConversationArchive(true);
      state.conversationAutoRestore = { learning: false, coach: false, judge: false };
      ["learning", "coach", "judge"].forEach((agent) => clearConversationStateForAgent(agent, { render: false }));
      closeWorklogGraphModal();
      setPreloadViewMode("app");
      $("entryScreen").classList.add("hidden");
      $("workspaceApp").classList.remove("hidden");
      setStatus("entryStatus", "");
      renderBoardState();
      renderConversationHistory(state.agent);
      renderChat();
      if (!skipLoad) {
        await loadProjects();
        await checkStudentNotifications();
      }
    }

    async function restoreStudentEntryIfPossible() {
      const sessionEntry = await fetchStudentSessionIdentity();
      if (sessionEntry) {
        persistStudentEntry(sessionEntry.studentName, sessionEntry.studentId);
        const isAppPath = /\/student-workbench\/app\/?$/.test(window.location.pathname || "");
        if (isAppPath && window.location.search) {
          window.history.replaceState({}, "", buildStudentWorkbenchUrl(sessionEntry.studentName, sessionEntry.studentId));
        }
        await applyStudentIdentity(sessionEntry.studentName, sessionEntry.studentId, { skipLoad: false });
        return true;
      }
      const queryEntry = readStudentEntryFromQuery();
      if (queryEntry) {
        state.userReady = false;
        writeStudentIdentity(queryEntry.studentName, queryEntry.studentId);
        renderBoardState();
        const loginRes = await loginStudentSession(queryEntry.studentName, queryEntry.studentId);
        if (loginRes.code !== 200 || !loginRes.data || !loginRes.data.user) {
          clearPersistedStudentEntry();
          clearStudentIdentity({ preserveEntryFields: true });
          setPreloadViewMode("entry");
          $("entryScreen").classList.remove("hidden");
          $("workspaceApp").classList.add("hidden");
          setStatus("entryStatus", text(loginRes.msg || "学生身份校验失败"), "error");
          renderBoardState();
          return false;
        }
        const user = loginRes.data.user || {};
        const restoredName = text(user.user_name || queryEntry.studentName).trim();
        const restoredId = text(user.user_id || queryEntry.studentId).trim();
        persistStudentEntry(restoredName, restoredId);
        const isAppPath = /\/student-workbench\/app\/?$/.test(window.location.pathname || "");
        if (isAppPath) {
          window.history.replaceState({}, "", buildStudentWorkbenchUrl(restoredName, restoredId));
        }
        await applyStudentIdentity(restoredName, restoredId, { skipLoad: false });
        return true;
      }
      const saved = readPersistedStudentEntry();
      if (!saved) return false;
      state.userReady = false;
      writeStudentIdentity(saved.studentName, saved.studentId);
      renderBoardState();
      const loginRes = await loginStudentSession(saved.studentName, saved.studentId);
      if (loginRes.code !== 200 || !loginRes.data || !loginRes.data.user) {
        clearPersistedStudentEntry();
        clearStudentIdentity({ preserveEntryFields: true });
        setPreloadViewMode("entry");
        $("entryScreen").classList.remove("hidden");
        $("workspaceApp").classList.add("hidden");
        setStatus("entryStatus", text(loginRes.msg || "学生身份校验失败"), "error");
        renderBoardState();
        return false;
      }
      const user = loginRes.data.user || {};
      const restoredName = text(user.user_name || saved.studentName).trim();
      const restoredId = text(user.user_id || saved.studentId).trim();
      const isAppPath = /\/student-workbench\/app\/?$/.test(window.location.pathname || "");
      if (isAppPath) {
        window.history.replaceState({}, "", buildStudentWorkbenchUrl(restoredName, restoredId));
      }
      persistStudentEntry(restoredName, restoredId);
      await applyStudentIdentity(restoredName, restoredId, { skipLoad: false });
      return true;
    }

    function boundaryStatusText(boundaryType) {
      const key = text(boundaryType || "").trim();
      if (key === "invalid_input") return { msg: "未检测到有效问题，请按项目场景重新提问", type: "error" };
      if (key === "off_topic") return { msg: "当前提问已偏离双创场景，已自动拉回项目辅导边界", type: "error" };
      if (key === "emotional_distress") return { msg: "已切换为减压式最小步引导", type: "ok" };
      if (key === "safety_risk") return { msg: "已切换为安全优先提醒", type: "error" };
      if (key === "ghostwriting_blocked") return { msg: "检测到代写/重写请求，请先自己思考并写出初稿", type: "error" };
      return { msg: "", type: "" };
    }

    function renderRubricCellLines(value, fallback = "-") {
      const lines = Array.isArray(value)
        ? value.map(item => text(item || "").trim()).filter(Boolean)
        : text(value || "").split(/[；;\n]+/).map(item => text(item || "").trim()).filter(Boolean);
      if (!lines.length) return `<div class="muted">${escapeHtml(fallback)}</div>`;
      return lines.map(item => `<div>${escapeHtml(item)}</div>`).join("");
    }

    function cleanStudentEvidenceLine(value, mode = "plain") {
      const line = text(value || "").replace(/\s+/g, " ").trim();
      if (!line) return "";
      if (mode === "missing") {
        return line
          .replace(/；?\s*当前原文仅能定位到[:：][\s\S]*$/i, "")
          .replace(/；?\s*原文定位[:：][\s\S]*$/i, "")
          .trim();
      }
      if (mode === "trace") {
        if (/^原文定位[:：]/.test(line)) {
          return `原文定位：${quoteShort(line.replace(/^原文定位[:：]/, "").trim())}`;
        }
        if (/当前原文仅能定位到[:：]/.test(line)) {
          return `原文定位：${quoteShort(line.replace(/.*当前原文仅能定位到[:：]/, "").trim())}`;
        }
      }
      return line;
    }

    function buildStudentEvidenceLines(value, mode = "plain", fallback = "-") {
      const raw = Array.isArray(value) ? value : text(value || "").split(/[；;\n]+/);
      const seen = new Set();
      const rows = [];
      raw.forEach(item => {
        const line = cleanStudentEvidenceLine(item, mode);
        if (!line) return;
        const key = line.toLowerCase();
        if (seen.has(key)) return;
        seen.add(key);
        rows.push(line);
      });
      return rows.length ? rows.slice(0, 2) : [fallback];
    }

    function renderStudentScoreBreakdown(item) {
      return "";
    }

    function renderRationaleParagraph(value, fallback = "-") {
      const content = text(value || "").replace(/\s+/g, " ").trim();
      if (!content) return `<div class="muted">${escapeHtml(fallback)}</div>`;
      return `<div style="white-space:normal;line-height:1.7;">${escapeHtml(content)}</div>`;
    }

    function renderRubricTableHtml(dimDetails) {
      const rows = Array.isArray(dimDetails) ? dimDetails : [];
      if (!rows.length) return `<div class="muted">暂无逐项评分数据</div>`;
      return `
        <div class="muted" style="margin-bottom:6px;">“当前得分折算 /5”是把当前 /10 分等比例换算到 5 分制，便于和赛事 rubric 对标，不是修复后的预测分。</div>
        <div class="rubric-table-wrap">
        <table class="table">
          <thead>
            <tr>
              <th>维度</th>
              <th>权重</th>
              <th>当前得分 /10</th>
              <th>当前得分折算 /5</th>
              <th>评分依据</th>
              <th>缺失证据</th>
              <th>证据定位</th>
              <th>24小时修复</th>
              <th>72小时修复</th>
            </tr>
          </thead>
          <tbody>
            ${rows.map(item => {
              const estimated = Number(item.display_score_5 || item.estimated_score_5 || item.estimated_score || 0);
              const score10 = Number(item.display_score_10 || item.score || 0);
              const lowScoreStyle = estimated <= 2 ? ` style="background:#fff4f2;"` : "";
              return `
                <tr${lowScoreStyle}>
                  <td><strong>${escapeHtml(text(item.name || "-"))}</strong></td>
                  <td>${escapeHtml(Number(item.weight_percent || (Number(item.weight || 0) * 100)).toFixed(2))}%</td>
                  <td>${escapeHtml(score10.toFixed(2))}</td>
                  <td>${escapeHtml(estimated.toFixed(2))}</td>
                  <td>${renderRationaleParagraph(text(item.display_rationale || item.llm_reason || "-"), "-")}${renderStudentScoreBreakdown(item)}</td>
                  <td>${renderRubricCellLines(buildStudentEvidenceLines(item.display_missing_evidence || item.missing_evidence, "missing", "-"), "-")}</td>
                  <td>${renderRubricCellLines(buildStudentEvidenceLines(item.display_evidence_trace || item.evidence_trace || item.evidence_trace_text || "-", "trace", "-"), "-")}</td>
                  <td>${renderRubricCellLines(text(item.display_fix_24h || item.fix_24h || item.minimal_fix_24h || "-"), "-")}</td>
                  <td>${renderRubricCellLines(text(item.display_fix_72h || item.fix_72h || item.minimal_fix_72h || "-"), "-")}</td>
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

    function getRecordHypergraphView(record) {
      const output = ((record || {}).system_output || {});
      return (output.hypergraph_view && typeof output.hypergraph_view === "object") ? output.hypergraph_view : {};
    }

    function getRecordDiagnosticTrace(record) {
      const output = ((record || {}).system_output || {});
      return (output.diagnostic_trace && typeof output.diagnostic_trace === "object") ? output.diagnostic_trace : {};
    }

    function summarizeReasoningBoard(view, trace) {
      const nodes = Array.isArray((view || {}).nodes) ? view.nodes : [];
      const nodeRows = nodes.filter(item => item && item.kind === "node");
      const closureRows = Array.isArray((view || {}).closure) ? view.closure : [];
      const issueLinks = Array.isArray((view || {}).issue_links) ? view.issue_links : [];
      const traceStats = (trace && typeof trace.stats === "object") ? trace.stats : {};
      return {
        presentNodes: Number(traceStats.present_nodes || nodeRows.filter(item => item.status === "present").length || 0),
        missingNodes: Number(traceStats.missing_nodes || nodeRows.filter(item => item.status === "missing").length || 0),
        abnormalNodes: Number(traceStats.abnormal_nodes || nodeRows.filter(item => item.abnormal).length || 0),
        brokenEdges: Number(traceStats.broken_hyperedges || closureRows.filter(item => text((item || {}).status || "").trim() !== "closed").length || 0),
        closedEdges: Number(traceStats.closed_hyperedges || closureRows.filter(item => text((item || {}).status || "").trim() === "closed").length || 0),
        issueCount: Number(traceStats.issue_count || issueLinks.length || 0),
      };
    }

    function renderReasoningStats(view, trace) {
      const stats = summarizeReasoningBoard(view, trace);
      const cards = [
        { label: "已识别节点", value: stats.presentNodes },
        { label: "缺失节点", value: stats.missingNodes },
        { label: "异常节点", value: stats.abnormalNodes },
        { label: "断裂超边", value: stats.brokenEdges },
      ];
      return cards.map(item => `
        <div class="reasoning-stat">
          <div class="k">${escapeHtml(item.label)}</div>
          <div class="v">${escapeHtml(String(item.value))}</div>
        </div>
      `).join("");
    }

    function renderReasoningClosure(view) {
      const rows = Array.isArray((view || {}).closure) ? view.closure : [];
      if (!rows.length) return `<div class="muted">暂无闭环状态数据</div>`;
      return rows.map(item => {
        const edgeName = text((item || {}).hyperedge_type || "-").trim();
        const isClosed = text((item || {}).status || "").trim() === "closed";
        const missing = Array.isArray(item && item.missing_nodes) ? item.missing_nodes.map(v => text(v).trim()).filter(Boolean) : [];
        const rules = Array.isArray(item && item.rules) ? item.rules.map(v => text(v).trim()).filter(Boolean) : [];
        return `
          <div class="reasoning-card">
            <div class="reasoning-card-head">
              <div class="reasoning-card-title">${escapeHtml(edgeName || "-")}</div>
              <span class="reasoning-chip ${isClosed ? "ok" : "alert"}">${isClosed ? "已闭环" : "存在断裂"}</span>
            </div>
            <div class="reasoning-log-summary">缺失节点：${escapeHtml(missing.join("、") || "无")}</div>
            <div class="reasoning-chip-row">
              ${(rules.length ? rules : ["无关联规则"]).map(rule => `<span class="reasoning-chip">${escapeHtml(rule)}</span>`).join("")}
            </div>
          </div>
        `;
      }).join("");
    }

    function renderReasoningRuleChain(view) {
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

    function renderReasoningLogs(trace) {
      const steps = Array.isArray((trace || {}).steps) ? trace.steps : [];
      if (!steps.length) return `<div class="muted">暂无诊断日志</div>`;
      return steps.map(item => {
        const chips = Array.isArray(item && item.chips) ? item.chips.map(v => text(v).trim()).filter(Boolean) : [];
        const details = Array.isArray(item && item.details) ? item.details.map(v => text(v).trim()).filter(Boolean) : [];
        return `
          <div class="reasoning-log-item">
            <div class="reasoning-log-dot">${escapeHtml(String(item.step || "-"))}</div>
            <div class="reasoning-card">
              <div class="reasoning-card-title">${escapeHtml(text(item.title || "步骤"))}</div>
              <div class="reasoning-log-summary">${escapeHtml(text(item.summary || "暂无摘要"))}</div>
              ${details.length ? `<div class="reasoning-log-summary">${details.map(line => escapeHtml(line)).join("<br/>")}</div>` : ""}
              ${chips.length ? `<div class="reasoning-chip-row">${chips.map(chip => `<span class="reasoning-chip">${escapeHtml(chip)}</span>`).join("")}</div>` : ""}
            </div>
          </div>
        `;
      }).join("");
    }

    function adjustReasoningGraphZoom(containerId, delta = 0) {
      const node = $(containerId);
      if (!node) return;
      const current = Number(node.dataset.zoom || 0.88);
      const next = Math.min(1.9, Math.max(0.5, current + Number(delta || 0)));
      node.dataset.zoom = String(next);
      if (state && state.activeRecord) {
        renderReasoningGraph(containerId, getRecordHypergraphView(state.activeRecord));
      }
    }

    function resetReasoningGraphZoom(containerId) {
      const node = $(containerId);
      if (!node) return;
      node.dataset.zoom = "0.88";
      node.dataset.panX = "0";
      node.dataset.panY = "0";
      if (state && state.activeRecord) {
        renderReasoningGraph(containerId, getRecordHypergraphView(state.activeRecord));
      }
    }

    function clampReasoningGraphPan(root, panX, panY) {
      const stage = root.querySelector(".reasoning-visual-stage");
      if (!stage) return { panX, panY };
      const zoom = Number(root.dataset.zoom || 0.7) || 0.7;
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

    function applyReasoningGraphTransform(containerId) {
      const root = $(containerId);
      if (!root) return;
      const stage = root.querySelector(".reasoning-visual-stage");
      const svg = stage ? stage.querySelector("svg") : null;
      if (!stage || !svg) return;
      const zoom = Number(root.dataset.zoom || 0.7) || 0.7;
      const currentX = Number(root.dataset.panX || 0) || 0;
      const currentY = Number(root.dataset.panY || 0) || 0;
      const clamped = clampReasoningGraphPan(root, currentX, currentY);
      root.dataset.panX = String(clamped.panX);
      root.dataset.panY = String(clamped.panY);
      svg.style.transformOrigin = "top left";
      svg.style.transform = `translate(${clamped.panX}px, ${clamped.panY}px) scale(${zoom})`;
    }

    function bindReasoningGraphPan(containerId) {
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
        applyReasoningGraphTransform(containerId);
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
      applyReasoningGraphTransform(containerId);
    }

    function applyReasoningGraphFocus(containerId, edgeName) {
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

    function bindReasoningGraphFocus(containerId) {
      const root = $(containerId);
      if (!root) return;
      const setTransientFocus = (edgeName) => {
        if (text(root.dataset.pinnedEdge || "").trim()) return;
        applyReasoningGraphFocus(containerId, edgeName);
      };
      const togglePinnedFocus = (edgeName) => {
        const target = text(edgeName).trim();
        const current = text(root.dataset.pinnedEdge || "").trim();
        root.dataset.pinnedEdge = current === target ? "" : target;
        applyReasoningGraphFocus(containerId, root.dataset.pinnedEdge || "");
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

    function renderReasoningGraph(containerId, view) {
      const node = $(containerId);
      if (!node) return;
      const graph = (view && typeof view === "object") ? view : {};
      const nodes = Array.isArray(graph.nodes) ? graph.nodes : [];
      const edges = Array.isArray(graph.edges) ? graph.edges : [];
      const closureRows = Array.isArray(graph.closure) ? graph.closure : [];
      const legendMap = (graph.legend && typeof graph.legend === "object") ? graph.legend : {};
      const explainRows = Array.isArray(graph.explain) ? graph.explain : [];
      if (!nodes.length) {
        node.innerHTML = `<div class="file-empty">暂无图谱数据</div>`;
        return;
      }
      const cleanNodes = nodes.filter(item => item && typeof item === 'object');
      const nodeMap = new Map(cleanNodes.map(item => [String(item.id || ""), item]));
      const hyperedges = cleanNodes.filter(item => text(item.kind || "").trim() === "hyperedge");
      const zoom = Math.min(1.9, Math.max(0.5, Number(node.dataset.zoom || 0.88)));
      node.dataset.zoom = String(zoom);
      const closureMap = new Map(closureRows.filter(item => item && typeof item === "object").map(item => [text(item.hyperedge_type || "").trim(), item]));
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
            `<tspan x="${x}" dy="${index === 0 ? 0 : 14}">${escapeHtml(line)}</tspan>`
          )).join("");
          return `
            <g class="reasoning-hyperedge-hit" data-edge-name="${escapeHtml(edgeName)}" style="cursor:pointer;">
              <rect class="reasoning-hyperedge-node" data-edge-name="${escapeHtml(edgeName)}" data-edge-color="${escapeHtml(edgeColor)}" x="${(Number(x) - 18).toFixed(2)}" y="${(Number(y) - 18).toFixed(2)}" width="36" height="36" rx="8" fill="${escapeHtml(edgeColor)}" stroke="#ffffff" stroke-width="1.6"></rect>
              <text x="${x}" y="${(Number(y) - 30).toFixed(2)}" text-anchor="middle" font-size="11" font-weight="700" fill="#0f172a">${textSvg}</text>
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
              <button type="button" class="reasoning-zoom-btn" onclick="adjustReasoningGraphZoom('${containerId}', -0.12)">-</button>
              <span class="reasoning-zoom-label">${Math.round(zoom * 100)}%</span>
              <button type="button" class="reasoning-zoom-btn" onclick="adjustReasoningGraphZoom('${containerId}', 0.12)">+</button>
              <button type="button" class="reasoning-zoom-btn" onclick="resetReasoningGraphZoom('${containerId}')">重置</button>
            </div>
          </div>
          <div class="reasoning-graph-legend">
            <span class="reasoning-legend-item"><span class="reasoning-legend-square"></span>超边</span>
            <span class="reasoning-legend-item"><span class="reasoning-legend-dot" style="background:#1f77b4;"></span>已识别节点</span>
            <span class="reasoning-legend-item"><span class="reasoning-legend-dot" style="background:#bdbdbd;"></span>缺失节点</span>
            <span class="reasoning-legend-item"><span class="reasoning-legend-dot" style="background:#d62728;"></span>异常节点</span>
          </div>
          <div class="reasoning-visual-stage">
            <svg viewBox="0 0 ${width} ${height}" width="${svgWidthPx}" height="${svgHeightPx}" role="img" aria-label="推理链路图形视图" style="display:block;width:${svgWidthPx}px;height:${svgHeightPx}px;background:#fff;">
              <rect x="0" y="0" width="${width}" height="${height}" fill="#ffffff"></rect>
              <g>${clusterSvg}</g>
              <g>${edgeSvg}</g>
              <g>${nodeSvg}</g>
            </svg>
          </div>
          <div class="reasoning-map">${cards || `<div class="file-empty">暂无图谱数据</div>`}</div>
        </div>
      `;
      node.dataset.baseWidth = String(width);
      node.dataset.baseHeight = String(height);
      if (!node.dataset.panX) node.dataset.panX = "0";
      if (!node.dataset.panY) node.dataset.panY = "0";
      bindReasoningGraphPan(containerId);
      bindReasoningGraphFocus(containerId);
      applyReasoningGraphFocus(containerId, node.dataset.pinnedEdge || "");
    }

    function normalizeReasoningKgKind(rawType) {
      const kind = text(rawType || "").trim().toLowerCase();
      if (kind === "case") return "case";
      if (kind === "project") return "project";
      if (kind === "rule") return "rule";
      if (kind === "mistake") return "mistake";
      if (kind === "strategy") return "strategy";
      return "knowledge";
    }

    function normalizeReasoningRuleRows(record) {
      const output = ((record || {}).system_output || {});
      const rawRows = (
        Array.isArray(output.consistency_issues) && output.consistency_issues.length
          ? output.consistency_issues
          : (Array.isArray(output.consistency_issues_top3) ? output.consistency_issues_top3 : [])
      ).filter(item => item && typeof item === "object");
      const seen = new Set();
      const result = [];
      rawRows.forEach(item => {
        const key = text(item.rule_id || item.name || "").trim();
        if (!key || seen.has(key)) return;
        seen.add(key);
        result.push(item);
      });
      return result;
    }

    async function hydrateReasoningKgRelations(record) {
      if (!record || typeof record !== "object") return [];
      const relationInfo = (record.kg_relation_info && typeof record.kg_relation_info === "object") ? record.kg_relation_info : {};
      if (Array.isArray(relationInfo.related_cases) && relationInfo.related_cases.length) {
        return relationInfo.related_cases;
      }
      if (relationInfo._fetch_attempted) {
        return Array.isArray(relationInfo.related_cases) ? relationInfo.related_cases : [];
      }
      relationInfo._fetch_attempted = true;
      record.kg_relation_info = relationInfo;
      const ruleIds = normalizeReasoningRuleRows(record)
        .map(item => text(item.rule_id || "").trim())
        .filter(Boolean)
        .slice(0, 8);
      if (!ruleIds.length) {
        relationInfo.related_cases = [];
        return [];
      }
      const rows = [];
      const seen = new Set();
      const results = await Promise.all(ruleIds.map(ruleId => api("/kg_query/relation", "GET", { name: ruleId, track: "所有赛道" })));
      results.forEach((res, index) => {
        const ruleId = ruleIds[index];
        const dataRows = Array.isArray((res || {}).data) ? res.data : [];
        dataRows.forEach(item => {
          const targetType = text(item.target_type || "").trim().toLowerCase();
          let caseName = text(item.target || "").trim();
          if (!caseName || !["case", "project"].includes(targetType)) return;
          caseName = caseName.replace(/^AwardCase::/, "").replace(/__/g, " / ").trim();
          const dedupeKey = `${ruleId}::${caseName}`;
          if (seen.has(dedupeKey)) return;
          seen.add(dedupeKey);
          rows.push({
            rule_id: ruleId,
            case_name: caseName,
            source_file: text(item.source_file || "").trim(),
            evidence: text(item.evidence || "").trim(),
            relation_type: text(item.relation_type || "").trim() || "RELATED_TO",
          });
        });
      });
      relationInfo.related_cases = rows;
      return rows;
    }

    function buildReasoningKgView(record) {
      const artifact = ((record || {}).artifact_info || {});
      const output = ((record || {}).system_output || {});
      const relationInfo = (record && typeof record.kg_relation_info === "object") ? record.kg_relation_info : {};
      const projectName = text(artifact.project_name || "当前项目").trim() || "当前项目";
      const issueRows = normalizeReasoningRuleRows(record);
      const grounding = getNextStepGrounding(record);
      const kgHits = (Array.isArray(grounding.kg_hits) ? grounding.kg_hits : []).filter(item => item && typeof item === "object").slice(0, 10);
      const relatedCases = (Array.isArray(relationInfo.related_cases) ? relationInfo.related_cases : []).filter(item => item && typeof item === "object").slice(0, 14);
      const allMistakes = (Array.isArray(relationInfo.common_mistake) ? relationInfo.common_mistake : []).map(item => text(item || "").trim()).filter(Boolean).slice(0, 10);
      const allStrategies = (Array.isArray(relationInfo.fix_strategy) ? relationInfo.fix_strategy : []).map(item => text(item || "").trim()).filter(Boolean).slice(0, 10);
      if (!projectName && !issueRows.length && !kgHits.length && !relatedCases.length && !allMistakes.length && !allStrategies.length) {
        return { nodes: [], edges: [] };
      }

      const nodes = [];
      const edges = [];
      const seen = new Map();
      const seenEdges = new Set();
      const issueNodeIds = [];
      const strategyNodeIds = [];
      const ruleNodeMap = new Map();
      const projectId = `project::${projectName}`;

      function addNode(id, label, kind, meta = "") {
        const cleanId = text(id || "").trim();
        const cleanLabel = text(label || "").trim();
        if (!cleanId || !cleanLabel) return "";
        if (!seen.has(cleanId)) {
          const row = {
            id: cleanId,
            label: cleanLabel,
            kind: normalizeReasoningKgKind(kind),
            meta: text(meta || "").trim(),
          };
          seen.set(cleanId, row);
          nodes.push(row);
        }
        return cleanId;
      }

      function addEdge(source, target, label) {
        const src = text(source || "").trim();
        const tgt = text(target || "").trim();
        if (!src || !tgt || src === tgt) return;
        const edgeKey = `${src}>>${tgt}>>${text(label || "").trim()}`;
        if (seenEdges.has(edgeKey)) return;
        seenEdges.add(edgeKey);
        edges.push({ source: src, target: tgt, label: text(label || "").trim() });
      }

      addNode(projectId, projectName, "project", `当前版本 V${Number(artifact.version || 0) || "-"}`);

      const dedupedIssues = [];
      const issueSeen = new Set();
      issueRows.forEach((issue) => {
        const ruleId = text(issue.rule_id || "").trim() || text(issue.name || "").trim();
        if (!ruleId || issueSeen.has(ruleId)) return;
        issueSeen.add(ruleId);
        dedupedIssues.push(issue);
      });

      dedupedIssues.slice(0, 8).forEach((issue, index) => {
        const ruleId = text(issue.rule_id || "").trim();
        const issueName = text(issue.name || "").trim() || "命中问题";
        const issueMeta = text(issue.problem_anchor || issue.reason || issue.description || "").trim();
        const issueId = addNode(`rule::${ruleId || index}::${issueName}`, `${ruleId ? `${ruleId} ` : ""}${issueName}`.trim(), "rule", quoteShort(issueMeta || "本轮命中的一致性问题", 44));
        if (!issueId) return;
        issueNodeIds.push(issueId);
        if (ruleId) ruleNodeMap.set(ruleId, issueId);
        addEdge(projectId, issueId, "命中规则");

        const relation = (issue.kg_relation && typeof issue.kg_relation === "object") ? issue.kg_relation : {};
        const mistake = text(relation.common_mistake || "").trim();
        const strategy = text(relation.fix_strategy || issue.fix_direction || "").trim();
        let anchorId = issueId;
        if (mistake) {
          const mistakeId = addNode(`mistake::${mistake}`, mistake, "mistake", "规则映射出的典型误区");
          if (mistakeId) {
            addEdge(issueId, mistakeId, "对应误区");
            anchorId = mistakeId;
          }
        }
        if (strategy) {
          const strategyId = addNode(`strategy::${strategy}`, strategy, "strategy", "当前建议优先补的修正方向");
          if (strategyId) {
            strategyNodeIds.push(strategyId);
            addEdge(anchorId, strategyId, "修正策略");
          }
        }
      });

      const caseNodeIds = [];
      const knowledgeNodeIds = [];
      relatedCases.forEach((item) => {
        const caseName = text(item.case_name || "").trim();
        if (!caseName) return;
        const caseId = addNode(`case::${caseName}`, caseName, "case", text(item.evidence || item.source_file || "规则关联案例").trim());
        if (!caseId) return;
        caseNodeIds.push(caseId);
        const ruleId = text(item.rule_id || "").trim();
        const anchorId = (ruleId && ruleNodeMap.get(ruleId)) || projectId;
        addEdge(anchorId, caseId, "关联案例");
      });

      allMistakes.forEach((mistake) => {
        const mistakeId = addNode(`mistake::${mistake}`, mistake, "mistake", "当前项目命中的典型误区");
        if (!mistakeId) return;
        if (!edges.some(edge => edge.target === mistakeId)) {
          addEdge(projectId, mistakeId, "误区汇总");
        }
      });

      allStrategies.forEach((strategy) => {
        const strategyId = addNode(`strategy::${strategy}`, strategy, "strategy", "当前项目可调用的修正策略");
        if (!strategyId) return;
        if (!strategyNodeIds.includes(strategyId)) {
          strategyNodeIds.push(strategyId);
        }
        if (!edges.some(edge => edge.target === strategyId)) {
          addEdge(projectId, strategyId, "策略汇总");
        }
      });

      kgHits.forEach((hit, index) => {
        const hitType = normalizeReasoningKgKind(hit.type);
        const hitName = text(hit.name || "").trim();
        const summary = text(hit.summary || "").trim();
        if (!hitName) return;
        const nodeId = addNode(`${hitType}::${hitName}`, hitName, hitType, quoteShort(summary || "知识图谱命中节点", 44));
        if (!nodeId) return;
        if (hitType === "case") {
          caseNodeIds.push(nodeId);
          addEdge(projectId, nodeId, "检索案例");
        } else {
          knowledgeNodeIds.push(nodeId);
          const anchors = strategyNodeIds.length ? strategyNodeIds : (caseNodeIds.length ? caseNodeIds : (issueNodeIds.length ? issueNodeIds : [projectId]));
          addEdge(anchors[Math.min(index, anchors.length - 1)] || projectId, nodeId, strategyNodeIds.length ? "调用节点" : "关联节点");
        }
      });

      return {
        nodes,
        edges,
        stats: {
          issueCount: issueNodeIds.length,
          strategyCount: new Set(strategyNodeIds).size,
          referenceCount: new Set([...caseNodeIds, ...knowledgeNodeIds]).size,
        },
      };
    }

    function renderReasoningKgGraph(containerId, record) {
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
        project: { fill: "#e8f0fb", stroke: "#bfd2ea", accent: "#4c78a8", label: "当前项目" },
        rule: { fill: "#fdf2f1", stroke: "#efc9c1", accent: "#c96a4f", label: "命中规则" },
        mistake: { fill: "#fff7ec", stroke: "#edd8af", accent: "#b7791f", label: "典型误区" },
        strategy: { fill: "#eef8f1", stroke: "#c9e1d0", accent: "#4b8b6f", label: "修正策略" },
        case: { fill: "#f7f2fb", stroke: "#dacdea", accent: "#7b61a8", label: "案例节点" },
        knowledge: { fill: "#eef5fa", stroke: "#cad9e6", accent: "#5a84b1", label: "知识节点" },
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
        if (/\s/.test(char)) return 0.35;
        if (/[A-Z]/.test(char)) return 0.72;
        if (/[a-z0-9]/.test(char)) return 0.6;
        if (/[\u0000-\u00ff]/.test(char)) return 0.68;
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
        const normalized = text(value || "").replace(/\s+/g, " ").trim();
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
            current = /\s/.test(char) ? "" : char;
            units = /\s/.test(char) ? 0 : svgTextUnitWidth(char);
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
          <g class="reasoning-kg-edge-group" data-source="${escapeHtml(text(edge.source || "").trim())}" data-target="${escapeHtml(text(edge.target || "").trim())}">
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
          <g class="reasoning-kg-node" data-node-id="${escapeHtml(text(node.id || "").trim())}" tabindex="0" role="button" aria-label="${escapeHtml(text(node.label || "").trim())}">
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
      const nodeEls = Array.from(host.querySelectorAll(".reasoning-kg-node[data-node-id]"));
      const edgeEls = Array.from(host.querySelectorAll(".reasoning-kg-edge-group[data-source][data-target]"));
      let lockedNodeId = "";
      const clearVisualState = () => {
        nodeEls.forEach((el) => el.classList.remove("is-active", "is-related", "is-dimmed", "is-locked"));
        edgeEls.forEach((el) => el.classList.remove("is-related", "is-dimmed"));
      };
      const applyNodeState = (nodeId, { locked = false } = {}) => {
        const activeId = text(nodeId || "").trim();
        if (!activeId) {
          clearVisualState();
          return;
        }
        const relatedNodes = new Set([activeId]);
        edgeEls.forEach((edgeEl) => {
          const sourceId = text(edgeEl.dataset.source || "").trim();
          const targetId = text(edgeEl.dataset.target || "").trim();
          const match = sourceId === activeId || targetId === activeId;
          edgeEl.classList.toggle("is-related", match);
          edgeEl.classList.toggle("is-dimmed", !match);
          if (match) {
            if (sourceId) relatedNodes.add(sourceId);
            if (targetId) relatedNodes.add(targetId);
          }
        });
        nodeEls.forEach((nodeEl) => {
          const currentId = text(nodeEl.dataset.nodeId || "").trim();
          const isActive = currentId === activeId;
          const isRelated = relatedNodes.has(currentId);
          nodeEl.classList.toggle("is-active", isActive);
          nodeEl.classList.toggle("is-locked", locked && isActive);
          nodeEl.classList.toggle("is-related", !isActive && isRelated);
          nodeEl.classList.toggle("is-dimmed", !isRelated);
        });
      };
      const applyHoverState = (nodeId) => {
        if (lockedNodeId) return;
        applyNodeState(nodeId);
      };
      const clearHoverState = () => {
        if (lockedNodeId) {
          applyNodeState(lockedNodeId, { locked: true });
          return;
        }
        clearVisualState();
      };
      const toggleLockedState = (nodeId) => {
        const nextId = text(nodeId || "").trim();
        if (!nextId) {
          lockedNodeId = "";
          clearVisualState();
          return;
        }
        lockedNodeId = lockedNodeId === nextId ? "" : nextId;
        if (!lockedNodeId) {
          clearVisualState();
          return;
        }
        applyNodeState(lockedNodeId, { locked: true });
      };
      nodeEls.forEach((nodeEl) => {
        const nodeId = text(nodeEl.dataset.nodeId || "").trim();
        nodeEl.addEventListener("mouseenter", () => applyHoverState(nodeId));
        nodeEl.addEventListener("focus", () => applyHoverState(nodeId));
        nodeEl.addEventListener("mouseleave", clearHoverState);
        nodeEl.addEventListener("blur", clearHoverState);
        nodeEl.addEventListener("click", (event) => {
          event.preventDefault();
          event.stopPropagation();
          toggleLockedState(nodeId);
        });
        nodeEl.addEventListener("keydown", (event) => {
          if (event.key !== "Enter" && event.key !== " ") return;
          event.preventDefault();
          toggleLockedState(nodeId);
        });
      });
      const stage = host.querySelector(".reasoning-kg-stage");
      if (stage) {
        stage.addEventListener("mouseleave", clearHoverState);
        stage.addEventListener("click", (event) => {
          if (event.target.closest(".reasoning-kg-node[data-node-id]")) return;
          toggleLockedState("");
        });
      }
      const relationInfo = (record && typeof record.kg_relation_info === "object") ? record.kg_relation_info : {};
      if (!Array.isArray(relationInfo.related_cases) || !relationInfo.related_cases.length) {
        hydrateReasoningKgRelations(record).then((rows) => {
          if (!rows.length) return;
          if (state.activeRecord !== record) return;
          renderReasoningKgGraph(containerId, record);
        }).catch(() => {});
      }
    }

    function renderReasoningBoard(record) {
      const view = getRecordHypergraphView(record);
      const trace = getRecordDiagnosticTrace(record);
      $("reasoningStats").innerHTML = renderReasoningStats(view, trace);
      $("reasoningRuleChain").innerHTML = renderReasoningRuleChain(view);
      $("reasoningLogs").innerHTML = renderReasoningLogs(trace);
      renderReasoningGraph("reasoningGraph", view);
      renderReasoningKgGraph("reasoningKgGraph", record);
    }

    function build24hPlan(record, ai24hText = "", nextStepText = "") {
      const dimRows = getDisplayDimensionRows(record);
      const directRows = dimRows.slice(0, ANALYSIS_ITEM_LIMIT).map((item) => {
        const ctx = buildNarrativeContext(item);
        const narrative = buildDimensionNarratives(item);
        return entry(
          ctx.name,
          "今天先补最小闭环",
          narrative.plan24,
          [dimensionAnchorText(item)]
        );
      });
      if (directRows.length) return directRows;
      const aiPlan = text(ai24hText || "").trim();
      if (aiPlan) return [entry("24小时执行计划", "", normalizeSentenceList(aiPlan, 4), [])];
      const score = ((record || {}).system_output || {}).initial_score || {};
      const rows = Array.isArray(score.dimension_details) ? score.dimension_details.slice() : [];
      const prioritized = rows
        .map(item => ({
          name: text((item || {}).name || "").trim(),
          estimated: Number((item || {}).display_score_5 || (item || {}).estimated_score_5 || (item || {}).estimated_score || 0),
          fix24h: text((item || {}).display_fix_24h || (item || {}).fix_24h || (item || {}).minimal_fix_24h || "").trim(),
          missing: Array.isArray((item || {}).display_missing_evidence) ? item.display_missing_evidence.map(v => text(v).trim()).filter(Boolean) : (Array.isArray((item || {}).missing_evidence) ? item.missing_evidence.map(v => text(v).trim()).filter(Boolean) : []),
        }))
        .filter(item => item.name)
        .sort((a, b) => a.estimated - b.estimated);
      const lines = prioritized.slice(0, 3).map((item) => entry(
        item.name,
        "今天先补最小闭环",
        [
          item.missing.length ? `优先补 ${item.missing.slice(0, 2).join("、")}。` : "优先补 1 条最小可复核证据样本。",
          compactFixText(item.fix24h || "先补一个最小可复核证据样本。"),
          "完成标准：可定位到页码并能解释口径。",
        ],
        [item.missing.length ? `当前缺口：${item.missing.slice(0, 2).join("、")}` : ""]
      ));
      if (!lines.length) {
        const fallback = text(nextStepText || "").trim();
        return fallback ? [entry("24小时执行计划", "", normalizeSentenceList(fallback, 4), [])] : [];
      }
      return lines;
    }

    function getStudentNotificationKey(studentId) {
      return `venture_agent_student_notice_seen::${text(studentId).trim()}`;
    }

    function closeNotificationModal() {
      $("notificationModal").classList.add("hidden");
      state.notificationModalOpen = false;
      if (typeof state.notificationAck === "function") {
        state.notificationAck();
      }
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

    async function checkStudentNotifications() {
      const studentId = text((((state.activeRecord || {}).student_info || {}).student_id) || $("studentId").value || "").trim();
      if (!studentId || state.notificationModalOpen) return;
      const record = state.activeRecord || null;
      if (record && state.projectAccessGranted) {
        const artifact = record.artifact_info || {};
        const feedback = record.teacher_feedback || {};
        const feedbackTime = text(feedback.feedback_time || "").trim();
        const feedbackContent = text(feedback.feedback_content || "").trim();
        const feedbackKey = `venture_agent_student_feedback_seen::${text(record.project_id || "").trim()}::v${Number(artifact.version || 0)}`;
        const seenFeedbackAt = localStorage.getItem(feedbackKey) || "";
        if (feedbackTime && feedbackContent && feedbackTime > seenFeedbackAt) {
          const scoreText = text(feedback.final_score || feedback.adjusted_total_100 || "").trim();
          showNotificationModal(
            "教师反馈提醒",
            [{
              message: `《${text(artifact.project_name || "当前项目")}》V${Number(artifact.version || 0)} 已收到教师反馈${scoreText ? `，评分更新为 ${scoreText} 分` : ""}。`,
              created_at: feedbackTime
            }],
            () => { localStorage.setItem(feedbackKey, feedbackTime); }
          );
          return;
        }
      }
      const res = await api("/notifications", "GET", {
        audience: "student",
        student_id: studentId,
        limit: "20"
      });
      if (res.code !== 200) return;
      const rows = (res.data && Array.isArray(res.data.rows)) ? res.data.rows : [];
      if (!rows.length) return;
      const key = getStudentNotificationKey(studentId);
      const latestTs = text((rows[0] || {}).created_at || "");
      const lastSeen = localStorage.getItem(key) || "";
      if (!lastSeen) {
        if (latestTs) localStorage.setItem(key, latestTs);
        return;
      }
      const unseen = rows.filter(row => text(row.created_at || "") > lastSeen);
      if (!unseen.length) return;
      showNotificationModal(
        "教师反馈提醒",
        unseen.slice().reverse(),
        () => { if (latestTs) localStorage.setItem(key, latestTs); }
      );
    }

    function activeProjectName() {
      return text((((state.activeRecord || {}).artifact_info || {}).project_name) || "").trim();
    }

    function currentProjectOwnerId() {
      return text((((state.activeRecord || {}).student_info || {}).student_id) || "").trim();
    }

    function renderIdentityDock() {
      document.body.classList.remove("has-identity");
    }

    function hasBrowseSelection() {
      return Boolean(state.workspaceMode === "browse" && state.activeProjectId && state.activeVersion && state.activeRecord);
    }

    function getWorkspaceTabLabel(tab) {
      return WORKSPACE_TAB_LABELS[text(tab || "").trim()] || text(tab || "").trim() || "未命名";
    }

    function closeMoreTabsMenu() {
      state.moreTabsOpen = false;
      const menu = $("moreTabsMenu");
      const toggle = $("moreTabsToggle");
      if (menu) menu.classList.add("hidden");
      if (toggle) toggle.setAttribute("aria-expanded", "false");
    }

    function renderMoreTabs(extraTabs, visible = true) {
      const wrap = $("moreTabsWrap");
      const menu = $("moreTabsMenu");
      const toggle = $("moreTabsToggle");
      const label = $("moreTabsLabel");
      if (!wrap || !menu || !toggle || !label) return;
      const tabs = Array.isArray(extraTabs) ? extraTabs.slice() : [];
      wrap.classList.toggle("hidden", !(visible && tabs.length));
      if (!(visible && tabs.length)) {
        closeMoreTabsMenu();
        return;
      }
      const activeExtraTab = tabs.includes(state.currentTab) ? state.currentTab : "";
      label.textContent = activeExtraTab ? `更多 · ${getWorkspaceTabLabel(activeExtraTab)}` : "更多";
      toggle.classList.toggle("active", Boolean(activeExtraTab) || Boolean(state.moreTabsOpen));
      toggle.setAttribute("aria-expanded", state.moreTabsOpen ? "true" : "false");
      menu.classList.toggle("hidden", !state.moreTabsOpen);
      menu.innerHTML = tabs.map(tab => `
        <button type="button" class="tab-more-item ${tab === activeExtraTab ? "active" : ""}" data-more-tab="${escapeHtml(tab)}">
          ${escapeHtml(getWorkspaceTabLabel(tab))}
        </button>
      `).join("");
      menu.querySelectorAll("[data-more-tab]").forEach(btn => {
        btn.addEventListener("click", (event) => {
          event.preventDefault();
          state.moreTabsOpen = false;
          switchTab(text(btn.dataset.moreTab || "").trim());
        });
      });
    }

    function syncProjectAccess() {
      const studentId = resolveCurrentStudentId();
      if (!hasBrowseSelection() || !studentId) {
        state.projectAccessGranted = false;
        return;
      }
      const ownerId = currentProjectOwnerId();
      if (ownerId && ownerId === studentId) {
        state.projectAccessGranted = true;
        return;
      }
      const members = normalizeTeamMembers(state.currentTeamInfo || {});
      state.projectAccessGranted = members.some(member => member.student_id === studentId);
    }

    function getAvailableTabs() {
      if (state.workspaceMode === "submit") return ["submit"];
      if (state.workspaceMode === "browse" && state.projectAccessGranted && hasBrowseSelection()) {
        return ["material", "team", "analysis", "evidence", "reasoning", "export"];
      }
      return [];
    }

    function renderWorkspaceFrame() {
      const identity = getStudentIdentitySnapshot();
      const identityLabel = formatStudentIdentityLabel(identity);
      $("currentUserBadge").textContent = identity.hasIdentity && !state.userReady
        ? `${identityLabel}（校验中）`
        : identityLabel;

      const hasMode = Boolean(state.workspaceMode);
      $("modeChooser").classList.toggle("hidden", hasMode);
      $("backToModeBtn").classList.toggle("hidden", !hasMode);

      const inBrowseMode = state.workspaceMode === "browse";
      const inSubmitMode = state.workspaceMode === "submit";
      const hasSelection = Boolean(state.activeProjectId && state.activeVersion && state.activeRecord);
      const tabs = getAvailableTabs();
      const primaryTabs = inSubmitMode ? ["submit"] : PRIMARY_BROWSE_TABS.filter(tab => tabs.includes(tab));
      const extraTabs = inSubmitMode ? [] : SECONDARY_BROWSE_TABS.filter(tab => tabs.includes(tab));

      $("projectSelectors").classList.toggle("hidden", !inBrowseMode);
      $("timeline").classList.toggle("hidden", !inBrowseMode || !state.activeProjectId);
      $("tabsBar").classList.toggle("hidden", !(inBrowseMode && tabs.length));
      $("modePlaceholder").classList.toggle("hidden", hasMode && (inSubmitMode || hasSelection));
      $("accessDeniedPanel").classList.toggle("hidden", !(inBrowseMode && hasSelection && !state.projectAccessGranted));
      $("leaderManagePanel").classList.toggle("hidden", !(inBrowseMode && state.projectAccessGranted && isCurrentUserTeamLeader(state.currentTeamInfo)));

      if (!hasMode) {
        $("modePlaceholder").innerHTML = "请先在上方选择本次操作入口。负责人进入“提交项目”；团队成员或负责人查看历史项目时进入“查看现有项目”。";
      } else if (inBrowseMode && !hasSelection) {
        $("modePlaceholder").innerHTML = "已进入“查看现有项目”。请先在上方选择项目与版本；只有项目团队成员才能继续查看详细内容。";
      }

      document.querySelectorAll("#tabsBar .tab-btn[data-tab]").forEach(btn => {
        const tab = text(btn.dataset.tab || "").trim();
        const shouldShow = inSubmitMode ? tab === "submit" : primaryTabs.includes(tab);
        btn.classList.toggle("hidden", !shouldShow);
        btn.classList.toggle("active", shouldShow && tab === state.currentTab);
      });

      if (inSubmitMode) {
        state.currentTab = "submit";
      } else if (!tabs.includes(state.currentTab)) {
        state.currentTab = tabs[0] || "";
      }

      if (!extraTabs.includes(state.currentTab)) {
        closeMoreTabsMenu();
      }
      renderMoreTabs(extraTabs, inBrowseMode && Boolean(extraTabs.length));

      ["submit", "material", "team", "analysis", "evidence", "reasoning", "export"].forEach(name => {
        const shouldShow = inSubmitMode ? name === "submit" : (tabs.includes(name) && name === state.currentTab);
        $(`tab-${name}`).classList.toggle("hidden", !shouldShow);
      });
    }

    function resolveTeamLeader(team) {
      const members = normalizeTeamMembers(team);
      const leader = members.find(member => member.role === "负责人" || member.role === "创建者");
      const first = leader || members[0] || null;
      if (!first) return "未设置";
      return text((first && first.name) || first.student_id || first);
    }

    function normalizeTeamMembers(team) {
      const members = Array.isArray(team && team.members) ? team.members : [];
      const roles = (team && typeof team.roles === "object" && team.roles) ? team.roles : {};
      return members.map(member => {
        const sid = text((member && member.student_id) || member).trim();
        return {
          student_id: sid,
          name: text((member && (member.name || member.student_name)) || sid).trim() || sid,
          role: text((member && member.role) || roles[sid] || "成员").trim() || "成员",
        };
      }).filter(member => member.student_id);
    }

    function resolveCurrentStudentId() {
      return text(state.currentUserId || $("studentId").value || (((state.activeRecord || {}).student_info || {}).student_id) || "").trim();
    }

    function isCurrentUserTeamLeader(team) {
      const studentId = resolveCurrentStudentId();
      if (!studentId || !team || typeof team.roles !== "object" || !team.roles) return false;
      const role = text(team.roles[studentId] || "").trim();
      return role === "负责人" || role === "创建者";
    }

    function renderTeamManageSummary(team) {
      const box = $("teamManageSummary");
      if (!team) {
        box.innerHTML = `<div class="muted">当前未选择团队</div>`;
        return;
      }
      const members = normalizeTeamMembers(team);
      const currentStudentId = resolveCurrentStudentId();
      const canManage = isCurrentUserTeamLeader(team);
      box.innerHTML = `
        <div><strong>团队名称：</strong>${escapeHtml(text(team.team_name || "-"))}</div>
        <div><strong>项目负责人：</strong>${escapeHtml(resolveTeamLeader(team))}</div>
        <div><strong>团队成员：</strong>${escapeHtml(members.map(member => `${member.name}(${member.role})`).join("、") || "暂无成员")}</div>
        <div style="margin-top:10px;"><strong>成员管理：</strong></div>
        <div style="margin-top:8px;">
          ${members.length ? members.map(member => `
            <div class="card" style="margin:0 0 8px;padding:8px 10px;display:flex;align-items:center;justify-content:space-between;gap:12px;">
              <div>${escapeHtml(member.name)}<span class="muted">（${escapeHtml(member.role)} / ${escapeHtml(member.student_id)}）</span></div>
              ${canManage && member.student_id !== currentStudentId
                ? `<button data-action="remove-team-member" data-student-id="${escapeHtml(member.student_id)}">移除成员</button>`
                : `<span class="muted">${member.student_id === currentStudentId ? "当前本人" : "不可操作"}</span>`}
            </div>
          `).join("") : `<div class="muted">暂无成员</div>`}
        </div>
        ${canManage ? `<div class="muted">你当前为团队负责人，可移除其他成员。</div>` : `<div class="muted">仅团队负责人可管理成员。</div>`}
      `;
    }

    function renderTeamCollaboration(team) {
      const summary = $("teamCollabSummary");
      const membersBox = $("teamMembers");
      if (!team) {
        summary.innerHTML = `<div class="muted">当前项目未关联团队</div>`;
        membersBox.innerHTML = `<div class="muted">暂无团队成员信息</div>`;
        return;
      }
      const members = normalizeTeamMembers(team);
      const currentStudentId = resolveCurrentStudentId();
      const canManage = isCurrentUserTeamLeader(team);
      summary.innerHTML = `
        <div><strong>团队名称：</strong>${escapeHtml(text(team.team_name || "-"))}</div>
        <div><strong>项目负责人：</strong>${escapeHtml(resolveTeamLeader(team))}</div>
        <div><strong>团队成员：</strong>${escapeHtml(members.map(member => `${member.name}(${member.role})`).join("、") || "暂无成员")}</div>
      `;
      membersBox.innerHTML = members.length
        ? members.map(member => {
            return `
              <div class="card" style="margin:8px 0 0;display:flex;align-items:center;justify-content:space-between;gap:12px;">
                <div>${escapeHtml(member.name)}<span class="muted">（${escapeHtml(member.role)} / ${escapeHtml(member.student_id)}）</span></div>
                ${canManage && member.student_id !== currentStudentId
                  ? `<button data-action="remove-team-member" data-student-id="${escapeHtml(member.student_id)}">移除</button>`
                  : ""}
              </div>
            `;
          }).join("")
        : `<div class="muted">暂无团队成员信息</div>`;
    }

    async function refreshCurrentTeamInfo() {
      let team = null;
      if (state.activeProjectId) {
        const byProject = await api(`/team/info_by_project/${encodeURIComponent(state.activeProjectId)}`, "GET");
        if (byProject.code === 200 && byProject.data) {
          team = byProject.data;
        }
      }
      if (!team) {
        const inputTeamId = text($("teamId").value || "").trim();
        if (inputTeamId) {
          const byId = await api(`/team/info/${encodeURIComponent(inputTeamId)}`, "GET");
          if (byId.code === 200 && byId.data) {
            team = byId.data;
          }
        }
      }
      state.currentTeamInfo = team;
      currentTeamId = text((team && team.team_id) || $("teamId").value || "").trim();
      syncProjectAccess();
      if (team) {
        $("teamId").value = text(team.team_id || "");
        if (text(team.team_name || "").trim()) {
          $("teamName").value = text(team.team_name || "");
        }
      }
      renderTeamManageSummary(team);
      renderTeamCollaboration(team);
      if (currentTeamId && state.projectAccessGranted) {
        await loadTeamMessages();
      } else {
        $("teamChat").innerHTML = `<div class='muted'>暂无团队消息</div>`;
      }
      syncConversationScopeForAllAgents();
    }

    function renderProjectBaseInfo(record) {
      const box = $("projectBaseInfo");
      if (!record) {
        box.innerHTML = `<div class="muted">暂无项目信息</div>`;
        return;
      }
      const student = record.student_info || {};
      const artifact = record.artifact_info || {};
      const teamName = text(((state.currentTeamInfo || {}).team_name) || "").trim() || "未关联团队";
      box.innerHTML = `
        <div><strong>学生姓名：</strong>${escapeHtml(text(student.name || "-"))}</div>
        <div><strong>班级：</strong>${escapeHtml(text(student.class || "-"))}</div>
        <div><strong>学号：</strong>${escapeHtml(text(student.student_id || "-"))}</div>
        <div><strong>所属团队：</strong>${escapeHtml(teamName)}</div>
        <div><strong>项目名称：</strong>${escapeHtml(text(artifact.project_name || "-"))}</div>
        <div><strong>当前版本：</strong>V${escapeHtml(text(artifact.version || "-"))}</div>
      `;
    }

    function nextMessageId() {
      messageSeq += 1;
      return `msg_${Date.now()}_${messageSeq}`;
    }

    function ensureConversationArchiveState() {
      if (!state.activeConversationIds || typeof state.activeConversationIds !== "object") {
        state.activeConversationIds = { learning: "", coach: "", judge: "" };
      }
      if (!state.conversationRecords || typeof state.conversationRecords !== "object") {
        state.conversationRecords = { learning: [], coach: [], judge: [] };
      }
      if (!state.conversationAutoRestore || typeof state.conversationAutoRestore !== "object") {
        state.conversationAutoRestore = { learning: false, coach: false, judge: false };
      }
      ["learning", "coach", "judge"].forEach((agent) => {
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

    function nextConversationId() {
      return `conv_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
    }

    function nextConversationVisitId() {
      return `visit_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
    }

    function getConversationVisitStorageKey(studentId = "") {
      const target = text(studentId || resolveCurrentStudentId() || "").trim() || "guest";
      return `venture_agent_student_chat_visit_v1::${target}`;
    }

    function ensureConversationVisitContext(studentId = "", options = {}) {
      const storageKey = getConversationVisitStorageKey(studentId);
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

    function getChatArchiveStorageKey() {
      const studentId = text(resolveCurrentStudentId() || "").trim() || "guest";
      return `${CHAT_ARCHIVE_STORAGE_PREFIX}::${studentId}`;
    }

    function normalizeConversationTimestamp(raw) {
      const num = Number(raw);
      return Number.isFinite(num) && num > 0 ? num : Date.now();
    }

    function trimConversationTitle(value, limit = 24) {
      const chars = Array.from(text(value || "").replace(/\s+/g, " ").trim());
      if (!chars.length) return "";
      if (chars.length <= limit) return chars.join("");
      return `${chars.slice(0, Math.max(1, limit - 1)).join("")}…`;
    }

    function cloneConversationTracePayload(payload) {
      if (!payload || typeof payload !== "object") return null;
      const next = {};
      const queryTerms = uniqueStrings(payload.query_terms, 8);
      const projectMatchReasoning = uniqueStrings(payload.project_match_reasoning, 5);
      const localMaterialHits = (Array.isArray(payload.local_material_hits) ? payload.local_material_hits : []).map((item) => ({
        title: text((item || {}).title || "").trim(),
        material_type: text((item || {}).material_type || "").trim(),
        source_file: text((item || {}).source_file || "").trim(),
      })).filter((item) => item.title);
      const retrievedSnippets = uniqueStrings(payload.retrieved_snippets, 3);
      const kgNodes = uniqueStrings(payload.kg_nodes, 5);
      const kgCases = uniqueStrings(payload.kg_cases, 4);
      const retrievedTitles = uniqueStrings(payload.retrieved_titles, 4);
      const projectSnippets = (Array.isArray(payload.project_snippets) ? payload.project_snippets : []).map((item) => {
        const nextItem = {
          label: text((item || {}).label || "").trim(),
          quote: text((item || {}).quote || "").trim(),
          chunk_type: text((item || {}).chunk_type || "").trim(),
          matched_terms: uniqueStrings((item || {}).matched_terms, 4),
          reason_tags: uniqueStrings((item || {}).reason_tags, 4),
        };
        const pageStart = Number((item || {}).page_start || 0);
        const pageEnd = Number((item || {}).page_end || 0);
        const score = Number((item || {}).score || 0);
        if (Number.isFinite(pageStart) && pageStart > 0) nextItem.page_start = pageStart;
        if (Number.isFinite(pageEnd) && pageEnd > 0) nextItem.page_end = pageEnd;
        if (Number.isFinite(score) && score > 0) nextItem.score = score;
        return nextItem;
      }).filter((item) => item.quote);
      const kgHits = (Array.isArray(payload.kg_hits) ? payload.kg_hits : []).map((item) => {
        const nextItem = {
          type: text((item || {}).type || "").trim(),
          name: text((item || {}).name || "").trim(),
          summary: text((item || {}).summary || "").trim(),
          source_file: text((item || {}).source_file || "").trim(),
          mapping_origin: text((item || {}).mapping_origin || "").trim(),
          match_source: text((item || {}).match_source || "").trim(),
          matched_terms: uniqueStrings((item || {}).matched_terms, 4),
          relation_paths: (Array.isArray((item || {}).relation_paths) ? item.relation_paths : []).map((path) => ({
            relation_type: text((path || {}).relation_type || "").trim(),
            target: text((path || {}).target || "").trim(),
            summary: text((path || {}).summary || "").trim(),
          })).filter((path) => path.target || path.summary).slice(0, 2),
        };
        const score = Number((item || {}).score || 0);
        if (Number.isFinite(score) && score > 0) nextItem.score = score;
        return nextItem;
      }).filter((item) => item.name);
      const weakestDimensions = (Array.isArray(payload.weakest_dimensions) ? payload.weakest_dimensions : []).map((item) => ({
        name: text((item || {}).name || "").trim(),
        missing_evidence: uniqueStrings((item || {}).missing_evidence, 3),
      })).filter((item) => item.name);
      if (queryTerms.length) next.query_terms = queryTerms;
      if (projectMatchReasoning.length) next.project_match_reasoning = projectMatchReasoning;
      if (localMaterialHits.length) next.local_material_hits = localMaterialHits.slice(0, 3);
      if (retrievedSnippets.length) next.retrieved_snippets = retrievedSnippets;
      if (kgNodes.length) next.kg_nodes = kgNodes;
      if (kgCases.length) next.kg_cases = kgCases;
      if (retrievedTitles.length) next.retrieved_titles = retrievedTitles;
      if (projectSnippets.length) next.project_snippets = projectSnippets.slice(0, 3);
      if (kgHits.length) next.kg_hits = kgHits.slice(0, 5);
      if (weakestDimensions.length) next.weakest_dimensions = weakestDimensions.slice(0, 4);
      return Object.keys(next).length ? next : null;
    }

    function cloneConversationTrace(trace) {
      if (!trace || typeof trace !== "object") return null;
      const tracePayload = cloneConversationTracePayload(trace.tracePayload || null);
      return {
        id: text(trace.id || nextMessageId()).trim() || nextMessageId(),
        summary: text(trace.summary || "").trim(),
        routeLabel: text(trace.routeLabel || "").trim(),
        steps: (Array.isArray(trace.steps) ? trace.steps : []).map((step) => ({
          title: text((step || {}).title || "").trim(),
          detail: text((step || {}).detail || "").trim(),
          kind: text((step || {}).kind || "").trim(),
        })).filter((step) => step.title || step.detail),
        pending: false,
        expanded: false,
        activeIndex: -1,
        tracePayload,
      };
    }

    function cloneConversationSupport(support) {
      if (!support || typeof support !== "object") return null;
      const references = Array.isArray(support.references) ? support.references.map(item => text(item || "").trim()).filter(Boolean) : [];
      const actions = Array.isArray(support.actions) ? support.actions.map((item) => ({
        kind: text((item || {}).kind || "").trim(),
        label: text((item || {}).label || "").trim(),
        tab: text((item || {}).tab || "").trim(),
        value: text((item || {}).value || "").trim(),
      })).filter((item) => item.kind && item.label) : [];
      if (!references.length && !actions.length) return null;
      return { references, actions };
    }

    function sanitizeConversationRows(rows, options = {}) {
      const dropPending = options.dropPending !== false;
      const list = Array.isArray(rows) ? rows : [];
      const normalized = [];
      list.forEach((row) => {
        const role = text((row || {}).role || "").trim();
        if (role !== "user" && role !== "assistant") return;
        const pending = Boolean((row || {}).pending);
        const content = text((row || {}).content || "");
        if (dropPending && pending) return;
        if (dropPending && role === "assistant" && !content.trim() && ((row || {}).trace || {}).pending) return;
        const nextRow = {
          id: text((row || {}).id || "").trim() || nextMessageId(),
          role,
          content,
        };
        if (!dropPending && pending) nextRow.pending = true;
        const trace = cloneConversationTrace((row || {}).trace || null);
        if (trace) nextRow.trace = trace;
        const support = cloneConversationSupport((row || {}).support || null);
        if (support) nextRow.support = support;
        normalized.push(nextRow);
      });
      return normalized.slice(-MAX_CHAT_SESSION_ROWS);
    }

    function findAgentWorkflowRecord(agent, workflowId) {
      const target = text(workflowId || "").trim();
      const rows = getAgentWorkflowList(agent);
      return rows.find(item => item.id === target) || rows[0] || null;
    }

    function getAgentDefaultWorkflowId(agent) {
      const found = findAgentWorkflowRecord(agent, text(((state.agentModes || {})[agent]) || "").trim());
      return text((found || {}).id || "default").trim() || "default";
    }

    function buildConversationDefaultTitle(agent, workflowId, historyKind = "") {
      const workflow = findAgentWorkflowRecord(agent, workflowId);
      const label = text((workflow || {}).label || (workflow || {}).name || "").trim() || "默认";
      if (/^demo:/.test(text(historyKind || "").trim())) {
        return `示例 · ${label}`;
      }
      return `新会话 · ${label}`;
    }

    function buildConversationTitle(agent, rows, options = {}) {
      const question = text(options.question || "").trim();
      const list = Array.isArray(rows) ? rows : [];
      const firstUser = list.find(item => text((item || {}).role || "").trim() === "user" && text((item || {}).content || "").trim());
      const titleSource = text((firstUser || {}).content || question || "").trim();
      if (titleSource) return trimConversationTitle(titleSource, 26);
      return buildConversationDefaultTitle(agent, options.workflowId, options.historyKind);
    }

    function normalizeConversationRecord(agent, raw) {
      const createdAt = normalizeConversationTimestamp((raw || {}).createdAt);
      const updatedAt = normalizeConversationTimestamp((raw || {}).updatedAt || createdAt);
      const visitId = text((raw || {}).visitId || "").trim();
      const visitStartedAt = normalizeConversationTimestamp((raw || {}).visitStartedAt || createdAt);
      const workflowId = text((raw || {}).workflowId || getAgentDefaultWorkflowId(agent)).trim() || getAgentDefaultWorkflowId(agent);
      const historyKind = text((raw || {}).historyKind || "").trim();
      const rows = sanitizeConversationRows((raw || {}).rows, { dropPending: true });
      return {
        id: text((raw || {}).id || "").trim() || nextConversationId(),
        agent,
        scopeKey: text((raw || {}).scopeKey || "general").trim() || "general",
        scopeLabel: text((raw || {}).scopeLabel || "通用会话").trim() || "通用会话",
        workflowId,
        title: trimConversationTitle((raw || {}).title || "", 26) || buildConversationTitle(agent, rows, { workflowId, historyKind }),
        createdAt,
        updatedAt,
        visitId,
        visitStartedAt,
        sessionId: text((raw || {}).sessionId || "").trim(),
        historyKind,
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
        learning: sortConversationRecords(state.conversationRecords.learning).slice(0, MAX_CHAT_SESSIONS_PER_AGENT),
        coach: sortConversationRecords(state.conversationRecords.coach).slice(0, MAX_CHAT_SESSIONS_PER_AGENT),
        judge: sortConversationRecords(state.conversationRecords.judge).slice(0, MAX_CHAT_SESSIONS_PER_AGENT),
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
      state.activeConversationIds = { learning: "", coach: "", judge: "" };
      state.conversationRecords = { learning: [], coach: [], judge: [] };
      try {
        const raw = window.localStorage.getItem(key) || "";
        if (!raw) return;
        const data = JSON.parse(raw);
        ["learning", "coach", "judge"].forEach((agent) => {
          const rows = Array.isArray(data && data[agent]) ? data[agent] : [];
          state.conversationRecords[agent] = sortConversationRecords(rows.map(item => normalizeConversationRecord(agent, item))).slice(0, MAX_CHAT_SESSIONS_PER_AGENT);
        });
      } catch (_error) {}
    }

    function getConversationScopeInfo(agent = state.agent) {
      const projectId = text(state.activeProjectId || "").trim();
      const version = Number(state.activeVersion || 0);
      const projectName = trimConversationTitle(activeProjectName() || projectId, 18);
      if (projectId && version && state.projectAccessGranted) {
        return {
          key: `project:${projectId}::v${version}`,
          label: `${projectName || projectId} / V${version}`,
        };
      }
      return {
        key: "general",
        label: "通用会话",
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
      return sameYear
        ? `${date.getMonth() + 1}/${date.getDate()} ${hh}:${mm}`
        : `${date.getFullYear()}/${date.getMonth() + 1}/${date.getDate()}`;
    }

    function normalizeConversationDrawerFilter(value) {
      const next = text(value || "all").trim();
      return ["all", "learning", "coach", "judge"].includes(next) ? next : "all";
    }

    function normalizeConversationDrawerView(value) {
      const next = text(value || "").trim();
      return ["projects", "visits", "detail"].includes(next) ? next : "projects";
    }

    function getConversationAgentLabel(agent) {
      if (agent === "learning") return "学习辅导";
      if (agent === "coach") return "项目教练";
      if (agent === "judge") return "竞赛评委";
      return "会话";
    }

    function resolveConversationProjectLabel(projectId, fallback = "") {
      const target = text(projectId || "").trim();
      const fallbackLabel = text(fallback || "").trim();
      const found = (Array.isArray(state.projects) ? state.projects : []).find(item => text((item || {}).project_id || "").trim() === target);
      return text(((found || {}).project_name) || "").trim() || fallbackLabel || target || "未命名项目";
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
        const normalized = label || key;
        return {
          kind: "general",
          key,
          groupKey: key,
          projectId: "",
          version: 0,
          projectLabel: normalized,
          scopeLabel: normalized,
        };
      }
      const projectId = text(match[1] || "").trim();
      const version = Number(match[2] || 0);
      const labelWithoutVersion = label.replace(/\s*\/\s*V\d+\s*$/i, "").trim();
      const projectLabel = resolveConversationProjectLabel(projectId, labelWithoutVersion || projectId);
      return {
        kind: "project",
        key,
        groupKey: `project:${projectId}`,
        projectId,
        version,
        projectLabel,
        scopeLabel: label || `${projectLabel || projectId} / V${version}`,
      };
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
        user: normalizeLine((firstUser || {}).content || "这次没有明确的用户提问。"),
        assistant: normalizeLine((latestAssistant || {}).content || "这次还没有生成有效回答。"),
      };
    }

    function getConversationLatestAssistantRow(record) {
      const rows = Array.isArray((record || {}).rows) ? record.rows : [];
      for (let i = rows.length - 1; i >= 0; i -= 1) {
        const row = rows[i] || {};
        if (text((row || {}).role || "").trim() === "assistant") return row;
      }
      return null;
    }

    function getConversationTraceExpandKey(agent, conversationId) {
      return `${text(agent || "").trim()}::${text(conversationId || "").trim()}`;
    }

    function isConversationTraceExpanded(agent, conversationId) {
      const key = getConversationTraceExpandKey(agent, conversationId);
      return Boolean((state.conversationTraceExpanded || {})[key]);
    }

    function resolveConversationTraceExpanded(agent, conversationId, defaultOpen = false) {
      const key = getConversationTraceExpandKey(agent, conversationId);
      if (!key || key === "::") return Boolean(defaultOpen);
      if (Object.prototype.hasOwnProperty.call((state.conversationTraceExpanded || {}), key)) {
        return Boolean((state.conversationTraceExpanded || {})[key]);
      }
      return Boolean(defaultOpen);
    }

    function setConversationTraceExpanded(agent, conversationId, expanded) {
      const key = getConversationTraceExpandKey(agent, conversationId);
      if (!key || key === "::") return;
      state.conversationTraceExpanded = {
        ...(state.conversationTraceExpanded || {}),
        [key]: Boolean(expanded),
      };
      renderConversationHistory(state.agent);
    }

    function getConversationReplayStageDefinitions() {
      return [
        { id: "route", title: "问题识别", labels: ["问题识别", "任务识别"], kind: "route" },
        { id: "knowledge", title: "图谱命中", labels: ["图谱命中"], kind: "knowledge" },
        { id: "project", title: "项目定位", labels: ["项目定位"], kind: "project" },
        { id: "diagnosis", title: "诊断落点", labels: ["诊断落点"], kind: "diagnosis" },
        { id: "output", title: "回答输出", labels: ["回答输出", "输出方式"], kind: "output" },
        { id: "status", title: "当前状态", labels: ["当前状态"], kind: "status" },
      ];
    }

    function findConversationReplayStageValue(map, labels = []) {
      for (const label of (Array.isArray(labels) ? labels : [])) {
        const value = text(map.get(text(label || "").trim()) || "").trim();
        if (value) return value;
      }
      return "";
    }

    function conversationReplaySvgUnitWidth(char) {
      if (!char) return 0;
      if (/\s/.test(char)) return 0.35;
      if (/[A-Z]/.test(char)) return 0.72;
      if (/[a-z0-9]/.test(char)) return 0.6;
      if (/[\u0000-\u00ff]/.test(char)) return 0.68;
      return 1;
    }

    function measureConversationReplaySvgUnits(value) {
      return Array.from(text(value || "")).reduce((sum, char) => sum + conversationReplaySvgUnitWidth(char), 0);
    }

    function trimConversationReplaySvgLine(value, maxUnits) {
      const chars = Array.from(text(value || "").trimEnd());
      while (chars.length && measureConversationReplaySvgUnits(`${chars.join("")}...`) > maxUnits) {
        chars.pop();
      }
      return chars.join("");
    }

    function wrapConversationReplaySvgLines(value, maxUnits = 12, maxLines = 2) {
      const normalized = text(value || "").replace(/\s+/g, " ").trim();
      if (!normalized) return [];
      const chars = Array.from(normalized);
      const lines = [];
      let current = "";
      let units = 0;
      let index = 0;
      let truncated = false;
      while (index < chars.length) {
        const char = chars[index];
        const nextUnits = units + conversationReplaySvgUnitWidth(char);
        if (current && nextUnits > maxUnits) {
          lines.push(current.trimEnd());
          current = /\s/.test(char) ? "" : char;
          units = /\s/.test(char) ? 0 : conversationReplaySvgUnitWidth(char);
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
      if (index < chars.length) truncated = true;
      if (truncated && lines.length) {
        const lastIndex = Math.min(lines.length, maxLines) - 1;
        const trimmed = trimConversationReplaySvgLine(lines[lastIndex], maxUnits);
        lines[lastIndex] = `${trimmed || lines[lastIndex].slice(0, 1)}...`;
      }
      return lines.slice(0, maxLines);
    }

    function renderConversationReplaySvgText(className, x, y, lines, lineHeight) {
      if (!Array.isArray(lines) || !lines.length) return "";
      const xText = Number(x || 0).toFixed(2);
      const yText = Number(y || 0).toFixed(2);
      return `
        <text class="${className}" x="${xText}" y="${yText}">
          ${lines.map((line, idx) => `<tspan x="${xText}"${idx ? ` dy="${lineHeight}"` : ""}>${escapeHtml(line)}</tspan>`).join("")}
        </text>
      `;
    }

    function buildConversationGraphReplay(record) {
      const assistantRow = getConversationLatestAssistantRow(record);
      if (!assistantRow) return null;
      const scopeInfo = parseConversationScopeKey(record.scopeKey, record.scopeLabel);
      const trace = assistantRow.trace && typeof assistantRow.trace === "object" ? assistantRow.trace : {};
      const payload = trace.tracePayload && typeof trace.tracePayload === "object" ? trace.tracePayload : {};
      const support = assistantRow.support && typeof assistantRow.support === "object" ? assistantRow.support : {};
      const steps = Array.isArray(trace.steps) ? trace.steps : [];
      const routeLabel = text(trace.routeLabel || "").trim();
      const routeStep = steps.find((step) => /任务判定依据|评审口径依据/.test(text((step || {}).title || ""))) || null;
      const knowledgeStep = steps.find((step) => /知识命中依据/.test(text((step || {}).title || ""))) || null;
      const groundingStep = steps.find((step) => /原文定位依据|本地材料依据/.test(text((step || {}).title || ""))) || null;
      const diagnosisStep = steps.find((step) => /诊断依据/.test(text((step || {}).title || ""))) || null;
      const outputStep = steps.find((step) => /输出方式/.test(text((step || {}).title || ""))) || null;

      const kgHits = Array.isArray(payload.kg_hits) ? payload.kg_hits : [];
      const queryTerms = uniqueStrings(payload.query_terms, 8);
      const kgNodes = uniqueStrings(payload.kg_nodes, 5);
      const kgCases = uniqueStrings(payload.kg_cases, 4);
      const retrievedTitles = uniqueStrings(payload.retrieved_titles, 4);
      const localMaterialHits = Array.isArray(payload.local_material_hits) ? payload.local_material_hits : [];
      const retrievedSnippets = uniqueStrings(payload.retrieved_snippets, 3);
      const projectSnippets = Array.isArray(payload.project_snippets) ? payload.project_snippets : [];
      const projectMatchReasoning = uniqueStrings(payload.project_match_reasoning, 5);
      const weakestDimensions = Array.isArray(payload.weakest_dimensions) ? payload.weakest_dimensions : [];
      const supportReferences = Array.isArray(support.references) ? support.references.map((item) => text(item || "").trim()).filter(Boolean) : [];
      const scopeLabel = scopeInfo.kind === "project"
        ? `${scopeInfo.projectLabel}${scopeInfo.version ? ` / V${scopeInfo.version}` : ""}`
        : (scopeInfo.scopeLabel || "通用会话");
      const firstProjectSnippet = projectSnippets.find((item) => text(((item || {}).quote) || "").trim()) || null;
      const firstLocalMaterial = localMaterialHits.find((item) => text(((item || {}).title) || "").trim()) || null;

      const nodeItems = [];
      kgHits.forEach((item) => {
        const name = text((item || {}).name || "").trim();
        if (!name) return;
        const type = text((item || {}).type || "").trim();
        const terms = extractTraceTermsFromItem(item);
        const relation = formatTraceRelationPath((Array.isArray(item.relation_paths) ? item.relation_paths[0] : null) || null);
        const sourceFile = text((item || {}).source_file || "").trim();
        const matchSource = text((item || {}).match_source || "").trim();
        const meta = uniqueStrings([
          terms.length ? `命中词：${terms.join("、")}` : "",
          relation ? `关系：${relation}` : "",
          matchSource ? `命中方式：${matchSource}` : "",
          sourceFile ? `文件：${sourceFile.split(/[\\\\/]/).filter(Boolean).slice(-1)[0] || sourceFile}` : "",
        ], 4);
        nodeItems.push(`${type ? `${type} · ` : ""}${name}${meta.length ? ` · ${meta.join("；")}` : ""}`);
      });
      kgCases.forEach((name) => nodeItems.push(`案例 · ${name}`));
      kgNodes.forEach((name) => nodeItems.push(`知识节点 · ${name}`));
      retrievedTitles.forEach((name) => nodeItems.push(`检索结果 · ${name}`));
      supportReferences.forEach((item) => {
        if (/^(知识节点|案例节点|本地案例《)/.test(item)) nodeItems.push(item);
      });
      const normalizedNodeItems = uniqueStrings(nodeItems, 6);

      const groundingItems = [];
      groundingItems.push(...projectMatchReasoning);
      if (scopeInfo.kind === "project") {
        const snippetLabel = text(((firstProjectSnippet || {}).label) || "原文片段").trim();
        const snippetQuote = text(((firstProjectSnippet || {}).quote) || "").trim();
        const localTitle = text(((firstLocalMaterial || {}).title) || "").trim();
        groundingItems.push(
          `先锁定本地项目「${scopeLabel}」${snippetQuote
            ? `，因为命中了当前版本的${snippetLabel}：“${quoteShort(snippetQuote, 24)}”`
            : (localTitle ? `，因为命中了本地材料《${localTitle}》` : "，因此优先回看这个项目的当前版本与本地材料")}`
        );
      }
      localMaterialHits.forEach((item) => {
        const title = text((item || {}).title || "").trim();
        const materialType = text((item || {}).material_type || "").trim();
        if (!title) return;
        groundingItems.push(`本地材料《${title}》${materialType ? ` · ${materialType}` : ""}`);
      });
      projectSnippets.forEach((item) => {
        const label = text((item || {}).label || "原文片段").trim();
        const quote = text((item || {}).quote || "").trim();
        const page = formatTraceSnippetPage(item);
        const matchedTerms = extractTraceTermsFromItem(item);
        const reasonTags = uniqueStrings((item || {}).reason_tags, 4);
        const meta = uniqueStrings([
          page,
          matchedTerms.length ? `命中词：${matchedTerms.join("、")}` : "",
          ...reasonTags,
        ], 4);
        if (!quote) return;
        groundingItems.push(`${label}${meta.length ? ` · ${meta.join(" · ")}` : ""}：“${quoteShort(quote, 30)}”`);
      });
      retrievedSnippets.forEach((item) => groundingItems.push(`材料片段：“${quoteShort(item, 30)}”`));
      supportReferences.forEach((item) => {
        if (/^(本地项目《|原文片段|.*：“)/.test(item)) groundingItems.push(item);
      });
      const normalizedGroundingItems = uniqueStrings(groundingItems, 5);

      const diagnosisItems = [];
      weakestDimensions.forEach((item) => {
        const name = text((item || {}).name || "").trim();
        const missing = uniqueStrings((item || {}).missing_evidence, 3);
        if (!name) return;
        diagnosisItems.push(`${name}${missing.length ? ` · 待补：${missing.join("、")}` : ""}`);
      });
      supportReferences.forEach((item) => {
        if (/^优先补：/.test(item)) diagnosisItems.push(item);
      });
      const normalizedDiagnosisItems = uniqueStrings(diagnosisItems, 4);

      const sections = [];
      if (routeLabel || text((routeStep || {}).detail || "").trim()) {
        sections.push({
          title: "任务识别",
          items: uniqueStrings([
            routeLabel ? `本轮按“${routeLabel}”处理这次问题。` : "",
            text((routeStep || {}).detail || "").trim(),
          ], 2),
        });
      }
      if (normalizedNodeItems.length || text((knowledgeStep || {}).detail || "").trim()) {
        sections.push({
          title: "图谱命中",
          items: normalizedNodeItems.length
            ? uniqueStrings([
              queryTerms.length ? `问题词：${queryTerms.join("、")}` : "",
              ...normalizedNodeItems,
            ], 6)
            : [text((knowledgeStep || {}).detail || "").trim()],
        });
      }
      if (normalizedGroundingItems.length || text((groundingStep || {}).detail || "").trim()) {
        sections.push({
          title: "项目定位",
          items: normalizedGroundingItems.length ? normalizedGroundingItems : [text((groundingStep || {}).detail || "").trim()],
        });
      }
      if (normalizedDiagnosisItems.length || text((diagnosisStep || {}).detail || "").trim()) {
        sections.push({
          title: "诊断落点",
          items: normalizedDiagnosisItems.length ? normalizedDiagnosisItems : [text((diagnosisStep || {}).detail || "").trim()],
        });
      }
      if (text((outputStep || {}).detail || "").trim()) {
        sections.push({
          title: "输出方式",
          items: [text((outputStep || {}).detail || "").trim()],
        });
      }

      const graphSignal = normalizedNodeItems.length
        || normalizedGroundingItems.length
        || normalizedDiagnosisItems.length
        || (knowledgeStep && !/没有稳定命中|没有稳定的强相关知识命中|不强行拼接/.test(text(knowledgeStep.detail || "")));
      const hasSnapshot = Boolean(
        routeLabel
        || steps.length
        || Object.keys(payload).length
        || supportReferences.length
      );
      if (!graphSignal) {
        const fallbackItems = uniqueStrings([
          routeLabel ? `本轮按“${routeLabel}”处理问题。` : "",
          text((routeStep || {}).detail || "").trim(),
          text((outputStep || {}).detail || "").trim(),
          hasSnapshot ? "这轮没有稳定的图谱强命中，因此没有展开具体节点链路。" : "这条历史记录生成较早，系统当时还没有保存图谱依据快照。",
        ], 4);
        return {
          available: true,
          badgeText: hasSnapshot ? "图谱依据" : "无图谱快照",
          summary: hasSnapshot
            ? "这轮可查看任务识别和回答依据，但没有稳定的图谱强命中。"
            : "这条历史记录没有保存图谱依据快照，只能打开原会话查看内容。",
          flow: uniqueStrings([
            routeLabel ? `按“${routeLabel}”识别问题` : "",
            text((outputStep || {}).detail || "").trim() ? quoteShort(text((outputStep || {}).detail || "").trim(), 22) : "",
            hasSnapshot ? "未形成稳定图谱链路" : "旧记录未保存图谱快照",
          ], 3).map((value, idx) => ({
            label: idx === 0 ? "问题识别" : (idx === 1 ? "回答输出" : "当前状态"),
            value,
          })),
          sections: fallbackItems.length ? [{
            title: "当前状态",
            items: fallbackItems,
          }] : [],
        };
      }

      const flowItems = [
        routeLabel || text((routeStep || {}).detail || "").trim()
          ? { label: "问题识别", value: routeLabel || quoteShort(text((routeStep || {}).detail || "").trim(), 20) }
          : null,
        normalizedNodeItems.length || text((knowledgeStep || {}).detail || "").trim()
          ? {
            label: "图谱命中",
            value: normalizedNodeItems.length
              ? `${quoteShort(normalizedNodeItems[0], 24)}${normalizedNodeItems.length > 1 ? ` 等${normalizedNodeItems.length}条` : ""}`
              : quoteShort(text((knowledgeStep || {}).detail || "").trim(), 20),
          }
          : null,
        normalizedGroundingItems.length || text((groundingStep || {}).detail || "").trim()
          ? {
            label: "项目定位",
            value: normalizedGroundingItems.length
              ? quoteShort(normalizedGroundingItems[0], 28)
              : quoteShort(text((groundingStep || {}).detail || "").trim(), 20),
          }
          : null,
        normalizedDiagnosisItems.length || text((diagnosisStep || {}).detail || "").trim()
          ? { label: "诊断落点", value: normalizedDiagnosisItems.length ? `${normalizedDiagnosisItems.length} 个诊断落点` : quoteShort(text((diagnosisStep || {}).detail || "").trim(), 20) }
          : null,
        text((outputStep || {}).detail || "").trim()
          ? { label: "回答输出", value: quoteShort(text((outputStep || {}).detail || "").trim(), 22) }
          : null,
      ].filter(Boolean);

      return {
        available: true,
        badgeText: normalizedNodeItems.length ? `图谱 ${normalizedNodeItems.length} 节点` : "图谱依据",
        summary: routeLabel
          ? `按“${routeLabel}”回看这次回答如何命中图谱节点并定位到当前项目版本。`
          : (text(trace.summary || "").trim() || "回看这次回答使用过的图谱依据。"),
        flow: flowItems,
        sections: sections.filter((section) => Array.isArray(section.items) && section.items.filter(Boolean).length).map((section) => ({
          title: section.title,
          items: section.items.filter(Boolean),
        })),
      };
    }

    function buildConversationReplayGraphModel(replay) {
      if (!replay || !replay.available) return null;
      const flowMap = new Map();
      const sectionMap = new Map();
      (Array.isArray(replay.flow) ? replay.flow : []).forEach((item) => {
        const label = text((item || {}).label || "").trim();
        const value = text((item || {}).value || "").trim();
        if (label && value) flowMap.set(label, value);
      });
      (Array.isArray(replay.sections) ? replay.sections : []).forEach((section) => {
        const title = text((section || {}).title || "").trim();
        const items = uniqueStrings((section || {}).items, 4);
        if (title && items.length) sectionMap.set(title, items);
      });

      const nodes = [];
      const edges = [];
      const stages = [];
      let previousPrimaryId = "";
      getConversationReplayStageDefinitions().forEach((stage) => {
        const flowValue = findConversationReplayStageValue(flowMap, stage.labels);
        const sectionItems = stage.labels.reduce((found, label) => {
          if (found.length) return found;
          const items = sectionMap.get(label);
          return Array.isArray(items) ? items : [];
        }, []);
        const summary = flowValue || text(sectionItems[0] || "").trim() || (stage.id === "status" ? text(replay.summary || "").trim() : "");
        if (!summary && !sectionItems.length) return;

        const primaryId = `primary:${stage.id}`;
        const detailLimit = stage.id === "status" ? 2 : (stage.id === "knowledge" || stage.id === "project" ? 4 : 3);
        const detailItems = uniqueStrings(sectionItems, detailLimit);
        nodes.push({
          id: primaryId,
          label: stage.title,
          meta: quoteShort(summary || "暂无摘要", 42),
          kind: stage.kind,
          column: stage.id,
          primary: true,
        });
        if (previousPrimaryId) {
          edges.push({ source: previousPrimaryId, target: primaryId, label: "" });
        }
        previousPrimaryId = primaryId;
        detailItems.forEach((item, index) => {
          nodes.push({
            id: `detail:${stage.id}:${index}`,
            label: quoteShort(item, 44),
            meta: stage.title,
            kind: stage.kind,
            column: stage.id,
            primary: false,
          });
          edges.push({ source: primaryId, target: `detail:${stage.id}:${index}`, label: "" });
        });
        stages.push({
          ...stage,
          primaryId,
          summary,
          detailCount: detailItems.length,
        });
      });

      if (!nodes.length) return null;
      return {
        title: text(replay.badgeText || "图谱依据").trim() || "图谱依据",
        summary: text(replay.summary || "").trim(),
        nodes,
        edges,
        stages,
        stats: {
          stageCount: stages.length,
          detailCount: nodes.filter((node) => !node.primary).length,
          nodeCount: nodes.length,
        },
      };
    }

    function renderConversationReplayGraph(graph, options = {}) {
      if (!graph || !Array.isArray(graph.nodes) || !graph.nodes.length) {
        return `<div class="worklog-empty">暂无图谱依据</div>`;
      }
      const compact = Boolean(options.compact);
      const palette = {
        route: { fill: "#edf4ff", stroke: "#cad9ef", accent: "#4f6fad", label: "问题识别" },
        knowledge: { fill: "#eef8f4", stroke: "#c8e3d7", accent: "#2f7e68", label: "图谱命中" },
        project: { fill: "#fff7ea", stroke: "#ecd7ae", accent: "#b67a29", label: "项目定位" },
        diagnosis: { fill: "#fff1f1", stroke: "#efcbcb", accent: "#c35d5d", label: "诊断落点" },
        output: { fill: "#f6f2fb", stroke: "#dccfed", accent: "#7c66ab", label: "回答输出" },
        status: { fill: "#f6f8fb", stroke: "#d8e1eb", accent: "#5e7892", label: "当前状态" },
      };
      const stageRows = Array.isArray(graph.stages) ? graph.stages : [];
      const visibleNodes = compact
        ? graph.nodes.filter((node) => node && node.primary)
        : graph.nodes.slice();
      const visibleIds = new Set(visibleNodes.map((node) => text((node || {}).id || "").trim()).filter(Boolean));
      const visibleEdges = (Array.isArray(graph.edges) ? graph.edges : []).filter((edge) => visibleIds.has(text((edge || {}).source || "").trim()) && visibleIds.has(text((edge || {}).target || "").trim()));
      const cardWidth = compact ? 164 : 188;
      const cardHeight = compact ? 82 : 96;
      const columnGap = compact ? 36 : 54;
      const rowGap = compact ? 20 : 24;
      const columnLeft = compact ? 26 : 44;
      const stagePaddingY = compact ? 34 : 48;
      const width = columnLeft * 2 + stageRows.length * cardWidth + Math.max(0, stageRows.length - 1) * columnGap;
      const nodesByColumn = new Map();
      visibleNodes.forEach((node) => {
        const key = text((node || {}).column || "").trim();
        if (!nodesByColumn.has(key)) nodesByColumn.set(key, []);
        nodesByColumn.get(key).push(node);
      });
      const maxRows = compact ? 1 : Math.max(1, ...stageRows.map((stage) => (nodesByColumn.get(stage.id) || []).length));
      const height = compact ? 184 : Math.max(420, maxRows * (cardHeight + rowGap) + stagePaddingY * 2);
      const nodeMap = new Map();

      stageRows.forEach((stage, columnIndex) => {
        const x = columnLeft + cardWidth / 2 + columnIndex * (cardWidth + columnGap);
        const rows = (nodesByColumn.get(stage.id) || []).slice();
        const primary = rows.find((node) => node.primary) || rows[0];
        const details = rows.filter((node) => node !== primary);
        const topDetails = details.slice(0, Math.ceil(details.length / 2));
        const bottomDetails = details.slice(Math.ceil(details.length / 2));
        const ordered = compact ? [primary].filter(Boolean) : [...topDetails, primary, ...bottomDetails].filter(Boolean);
        const total = Math.max(1, ordered.length);
        ordered.forEach((node, index) => {
          const minY = stagePaddingY + cardHeight / 2;
          const maxY = height - stagePaddingY - cardHeight / 2;
          const y = total <= 1
            ? height / 2
            : minY + ((maxY - minY) / Math.max(1, total - 1)) * index;
          nodeMap.set(text(node.id || "").trim(), { ...node, x, y });
        });
      });

      const edgeSvg = visibleEdges.map((edge) => {
        const src = nodeMap.get(text((edge || {}).source || "").trim());
        const tgt = nodeMap.get(text((edge || {}).target || "").trim());
        if (!src || !tgt) return "";
        let startX = src.x + cardWidth / 2 - 10;
        let startY = src.y;
        let endX = tgt.x - cardWidth / 2 + 10;
        let endY = tgt.y;
        let path = "";
        if (Math.abs(src.x - tgt.x) < 1) {
          const direction = tgt.y >= src.y ? 1 : -1;
          startX = src.x + 18;
          startY = src.y + direction * (cardHeight / 2 - 12);
          endX = tgt.x + 18;
          endY = tgt.y - direction * (cardHeight / 2 - 12);
          const controlX = src.x + 56;
          path = `M ${startX.toFixed(2)} ${startY.toFixed(2)} C ${controlX.toFixed(2)} ${startY.toFixed(2)}, ${controlX.toFixed(2)} ${endY.toFixed(2)}, ${endX.toFixed(2)} ${endY.toFixed(2)}`;
        } else {
          const midX = (startX + endX) / 2;
          path = `M ${startX.toFixed(2)} ${startY.toFixed(2)} C ${(midX - 20).toFixed(2)} ${startY.toFixed(2)}, ${(midX + 20).toFixed(2)} ${endY.toFixed(2)}, ${endX.toFixed(2)} ${endY.toFixed(2)}`;
        }
        return `<path class="reasoning-kg-edge" d="${path}"></path>`;
      }).join("");

      const nodeSvg = Array.from(nodeMap.values()).map((node) => {
        const style = palette[text(node.kind || "").trim()] || palette.status;
        const x = node.x - cardWidth / 2;
        const y = node.y - cardHeight / 2;
        const titleLines = wrapConversationReplaySvgLines(text(node.label || "").trim() || style.label, node.primary ? 11.2 : 12.8, node.primary ? 2 : 3);
        const subLines = wrapConversationReplaySvgLines(text(node.meta || "").trim() || style.label, node.primary ? 14.4 : 15.8, 2);
        const titleX = x + 28;
        const titleY = y + 28;
        const subY = titleY + (Math.max(titleLines.length, 1) - 1) * 16 + 18;
        const opacity = node.primary ? 1 : 0.96;
        return `
          <g class="reasoning-kg-node" data-node-id="${escapeHtml(text(node.id || "").trim())}">
            <rect x="${x.toFixed(2)}" y="${y.toFixed(2)}" rx="${node.primary ? 18 : 16}" ry="${node.primary ? 18 : 16}" width="${cardWidth}" height="${cardHeight}" fill="${style.fill}" stroke="${style.stroke}" opacity="${opacity}"></rect>
            <rect x="${(x + 10).toFixed(2)}" y="${(y + 12).toFixed(2)}" rx="8" ry="8" width="8" height="${(cardHeight - 24).toFixed(2)}" fill="${style.accent}"></rect>
            ${renderConversationReplaySvgText("reasoning-kg-node-title", titleX, titleY, titleLines, 16)}
            ${renderConversationReplaySvgText("reasoning-kg-node-sub", titleX, subY, subLines, 14)}
            <title>${escapeHtml(`${text(node.label || "").trim()}${text(node.meta || "").trim() ? ` | ${text(node.meta || "").trim()}` : ""}`)}</title>
          </g>
        `;
      }).join("");

      const legend = Array.from(new Set(stageRows.map((stage) => text(stage.kind || "").trim()).filter(Boolean))).map((kind) => {
        const style = palette[kind] || palette.status;
        return `<span class="reasoning-kg-legend-item"><span class="reasoning-kg-legend-dot" style="background:${style.accent};"></span>${style.label}</span>`;
      }).join("");
      const stats = (graph.stats && typeof graph.stats === "object") ? graph.stats : {};

      return `
        <div class="reasoning-kg-shell worklog-replay-shell">
          <div class="reasoning-kg-toolbar">
            <div class="reasoning-kg-title">${compact ? "图谱依据预览" : "图谱依据链路"}</div>
            <div class="reasoning-kg-meta">
              <span class="reasoning-kg-chip">阶段 ${escapeHtml(String(Number(stats.stageCount || 0)))}</span>
              <span class="reasoning-kg-chip">节点 ${escapeHtml(String(Number(compact ? stageRows.length : stats.nodeCount || 0)))}</span>
              ${compact ? "" : `<span class="reasoning-kg-chip">依据 ${escapeHtml(String(Number(stats.detailCount || 0)))}</span>`}
            </div>
          </div>
          ${legend ? `<div class="reasoning-kg-legend">${legend}</div>` : ``}
          <div class="worklog-replay-stage ${compact ? "compact" : "full"}">
            <svg viewBox="0 0 ${width} ${height}" width="${width}" height="${height}" role="img" aria-label="图谱依据链路图">
              ${edgeSvg}
              ${nodeSvg}
            </svg>
          </div>
          ${compact ? "" : `<div class="worklog-replay-note">${escapeHtml(text(graph.summary || "").trim() || "放大视图会按“问题识别 → 图谱命中 → 项目定位 → 诊断落点 → 回答输出”回放这一轮依据链路。")}</div>`}
        </div>
      `;
    }

    function renderConversationGraphSections(replay) {
      if (!replay || !replay.available) return "";
      return `
        ${Array.isArray(replay.flow) && replay.flow.length ? `
          <div class="worklog-graph-flow">
            ${replay.flow.map((item) => `
              <div class="worklog-graph-flow-item">
                <div class="worklog-graph-flow-label">${escapeHtml(text((item || {}).label || ""))}</div>
                <div class="worklog-graph-flow-value">${escapeHtml(text((item || {}).value || ""))}</div>
              </div>
            `).join("")}
          </div>
        ` : ``}
        <div class="worklog-graph-grid">
          ${(Array.isArray(replay.sections) ? replay.sections : []).map((section) => `
            <section class="worklog-graph-section">
              <div class="worklog-graph-section-title">${escapeHtml(text((section || {}).title || ""))}</div>
              <div class="worklog-graph-list">
                ${(Array.isArray((section || {}).items) ? section.items : []).map((item) => `
                  <div class="worklog-graph-item">${escapeHtml(text(item || ""))}</div>
                `).join("")}
              </div>
            </section>
          `).join("")}
        </div>
      `;
    }

    function renderConversationGraphReplay(replay, options = {}) {
      if (!replay || !replay.available) return "";
      const graph = buildConversationReplayGraphModel(replay);
      return `
        <div class="worklog-graph-panel" data-worklog-trace-panel="true">
          <div class="worklog-graph-head">
            <div class="worklog-graph-kicker">图谱依据回放</div>
            <div class="worklog-graph-sub">${escapeHtml(text(replay.summary || ""))}</div>
          </div>
          ${graph ? renderConversationReplayGraph(graph, { compact: true }) : ``}
          ${renderConversationGraphSections(replay)}
        </div>
      `;
    }

    function renderWorklogGraphModal() {
      const overlay = $("worklogGraphModal");
      const titleEl = $("worklogGraphModalTitle");
      const subEl = $("worklogGraphModalSub");
      const body = $("worklogGraphModalBody");
      if (!overlay || !titleEl || !subEl || !body) return;
      overlay.classList.toggle("hidden", !state.worklogGraphModalOpen);
      overlay.setAttribute("aria-hidden", state.worklogGraphModalOpen ? "false" : "true");
      titleEl.textContent = text(state.worklogGraphModalTitle || "图谱依据视图").trim() || "图谱依据视图";
      subEl.textContent = text(state.worklogGraphModalSub || "放大查看当前会话的图谱依据链路").trim() || "放大查看当前会话的图谱依据链路";
      if (!state.worklogGraphModalOpen) {
        body.innerHTML = "";
        return;
      }
      const payload = state.worklogGraphModalGraph && typeof state.worklogGraphModalGraph === "object"
        ? state.worklogGraphModalGraph
        : null;
      if (!payload || !payload.graph || !payload.replay) {
        body.innerHTML = `<div class="worklog-empty">当前没有可展示的图谱依据。</div>`;
        return;
      }
      body.innerHTML = `
        ${renderConversationReplayGraph(payload.graph, { compact: false })}
        <div class="worklog-graph-modal-copy">
          <div class="worklog-graph-head">
            <div class="worklog-graph-kicker">文字依据回看</div>
            <div class="worklog-graph-sub">${escapeHtml(text((payload.replay || {}).summary || ""))}</div>
          </div>
          ${renderConversationGraphSections(payload.replay)}
        </div>
      `;
    }

    function openWorklogGraphModal(agent, conversationId) {
      const targetAgent = text(agent || "").trim();
      const targetId = text(conversationId || "").trim();
      if (!targetAgent || !targetId) return;
      const record = getConversationRecordById(targetAgent, targetId);
      if (!record) return;
      const replay = buildConversationGraphReplay(record);
      const graph = buildConversationReplayGraphModel(replay);
      if (!replay || !graph) {
        setStatus("leftStatus", "这条记录暂时没有可放大的图谱依据", "error");
        return;
      }
      state.worklogGraphModalOpen = true;
      state.worklogGraphModalTitle = `${getConversationAgentLabel(targetAgent)} · ${text(record.title || "未命名会话").trim() || "未命名会话"}`;
      state.worklogGraphModalSub = `${formatConversationTime(record.updatedAt)} · 放大查看当前会话的图谱依据链路`;
      state.worklogGraphModalGraph = { replay, graph, record };
      renderWorklogGraphModal();
    }

    function closeWorklogGraphModal() {
      state.worklogGraphModalOpen = false;
      state.worklogGraphModalTitle = "";
      state.worklogGraphModalSub = "";
      state.worklogGraphModalGraph = null;
      renderWorklogGraphModal();
    }

    function getConversationDrawerRecords(scopeKey = "") {
      const targetScope = text(scopeKey || getConversationScopeInfo(state.agent).key).trim();
      const records = [];
      ["learning", "coach", "judge"].forEach((agent) => {
        getScopedConversationRecords(agent, targetScope).forEach((record) => {
          records.push(normalizeConversationRecord(agent, record));
        });
      });
      return sortConversationRecords(records);
    }

    function getAllConversationDrawerRecords() {
      const records = [];
      ["learning", "coach", "judge"].forEach((agent) => {
        (state.conversationRecords[agent] || []).forEach((record) => {
          records.push(normalizeConversationRecord(agent, record));
        });
      });
      return sortConversationRecords(records);
    }

    function getConversationProjectGroups() {
      const groups = new Map();
      getAllConversationDrawerRecords().forEach((record) => {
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
            agentCounts: { learning: 0, coach: 0, judge: 0 },
            records: [],
          });
        }
        const entry = groups.get(key);
        entry.count += 1;
        entry.records.push(record);
        entry.agentCounts[record.agent] = Number(entry.agentCounts[record.agent] || 0) + 1;
        if (scope.version) {
          entry.versionSet.add(scope.version);
        }
        const updatedAt = Number(record.updatedAt || 0);
        if (!entry.latestRecord || updatedAt >= entry.latestUpdatedAt) {
          entry.latestUpdatedAt = updatedAt;
          entry.latestRecord = record;
          entry.latestVersion = Number(scope.version || 0);
          entry.title = scope.kind === "project"
            ? resolveConversationProjectLabel(scope.projectId, scope.projectLabel)
            : scope.projectLabel;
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

    function getConversationProjectGroup(groupKey = "") {
      const target = text(groupKey || "").trim();
      return getConversationProjectGroups().find(item => item.key === target) || null;
    }

    function getConversationVisitIdentity(record) {
      const explicitVisitId = text((record || {}).visitId || "").trim();
      const explicitVisitStartedAt = normalizeConversationTimestamp((record || {}).visitStartedAt || (record || {}).createdAt || (record || {}).updatedAt);
      if (explicitVisitId) {
        return {
          key: explicitVisitId,
          startedAt: explicitVisitStartedAt,
          legacy: false,
        };
      }
      const clusterStart = Math.floor(explicitVisitStartedAt / CONVERSATION_VISIT_CLUSTER_MS) * CONVERSATION_VISIT_CLUSTER_MS;
      return {
        key: `legacy_${clusterStart}`,
        startedAt: clusterStart,
        legacy: true,
      };
    }

    function formatConversationVisitRange(startTimestamp, endTimestamp = 0) {
      const start = normalizeConversationTimestamp(startTimestamp);
      const end = normalizeConversationTimestamp(endTimestamp || start);
      const startDate = new Date(start);
      const endDate = new Date(end);
      const now = new Date();
      const sameYear = startDate.getFullYear() === now.getFullYear();
      const sameDay = startDate.getFullYear() === endDate.getFullYear()
        && startDate.getMonth() === endDate.getMonth()
        && startDate.getDate() === endDate.getDate();
      const prev = new Date(now.getTime() - 24 * 60 * 60 * 1000);
      const isToday = startDate.getFullYear() === now.getFullYear()
        && startDate.getMonth() === now.getMonth()
        && startDate.getDate() === now.getDate();
      const isYesterday = startDate.getFullYear() === prev.getFullYear()
        && startDate.getMonth() === prev.getMonth()
        && startDate.getDate() === prev.getDate();
      const dayLabel = isToday
        ? "今天"
        : (isYesterday ? "昨天" : (sameYear ? `${startDate.getMonth() + 1}/${startDate.getDate()}` : `${startDate.getFullYear()}/${startDate.getMonth() + 1}/${startDate.getDate()}`));
      const startTime = `${String(startDate.getHours()).padStart(2, "0")}:${String(startDate.getMinutes()).padStart(2, "0")}`;
      const endTime = `${String(endDate.getHours()).padStart(2, "0")}:${String(endDate.getMinutes()).padStart(2, "0")}`;
      if (!sameDay) {
        return `${dayLabel} ${startTime} 起`;
      }
      if (Math.abs(end - start) < (60 * 1000)) {
        return `${dayLabel} ${startTime}`;
      }
      return `${dayLabel} ${startTime} - ${endTime}`;
    }

    function getConversationVisitGroups(projectGroup) {
      const rows = projectGroup && Array.isArray(projectGroup.records) ? projectGroup.records.slice() : [];
      const groups = new Map();
      rows.forEach((record) => {
        const scope = parseConversationScopeKey(record.scopeKey, record.scopeLabel);
        const visit = getConversationVisitIdentity(record);
        if (!groups.has(visit.key)) {
          groups.set(visit.key, {
            key: visit.key,
            projectKey: text((projectGroup || {}).key || "").trim(),
            projectId: text((projectGroup || {}).projectId || "").trim(),
            projectTitle: text((projectGroup || {}).title || "").trim(),
            startedAt: visit.startedAt,
            latestUpdatedAt: 0,
            earliestCreatedAt: Number.MAX_SAFE_INTEGER,
            latestCreatedAt: 0,
            latestRecord: null,
            versionsSet: new Set(),
            agentCounts: { learning: 0, coach: 0, judge: 0 },
            records: [],
          });
        }
        const entry = groups.get(visit.key);
        entry.records.push(record);
        entry.agentCounts[record.agent] = Number(entry.agentCounts[record.agent] || 0) + 1;
        entry.earliestCreatedAt = Math.min(entry.earliestCreatedAt, normalizeConversationTimestamp(record.createdAt));
        entry.latestCreatedAt = Math.max(entry.latestCreatedAt, normalizeConversationTimestamp(record.createdAt));
        entry.startedAt = Math.min(entry.startedAt, visit.startedAt, normalizeConversationTimestamp(record.createdAt));
        if (scope.version) entry.versionsSet.add(scope.version);
        const updatedAt = normalizeConversationTimestamp(record.updatedAt);
        if (!entry.latestRecord || updatedAt >= entry.latestUpdatedAt) {
          entry.latestUpdatedAt = updatedAt;
          entry.latestRecord = record;
        }
      });
      return Array.from(groups.values()).map((entry) => ({
        ...entry,
        records: sortConversationRecords(entry.records),
        versions: Array.from(entry.versionsSet).sort((a, b) => Number(b) - Number(a)),
      })).sort((a, b) => Number(b.latestUpdatedAt || 0) - Number(a.latestUpdatedAt || 0));
    }

    function getConversationVisitGroup(projectKey = "", visitKey = "") {
      const projectGroup = getConversationProjectGroup(projectKey);
      if (!projectGroup) return null;
      const target = text(visitKey || "").trim();
      return getConversationVisitGroups(projectGroup).find(item => item.key === target) || null;
    }

    function buildConversationVisitAgentSections(visitGroup) {
      const rows = visitGroup && Array.isArray(visitGroup.records) ? visitGroup.records : [];
      return ["learning", "coach", "judge"].map((agent) => ({
        agent,
        label: getConversationAgentLabel(agent),
        records: sortConversationRecords(rows.filter(item => item.agent === agent)),
      }));
    }

    function getConversationVisitPrimaryRecord(visitGroup) {
      const rows = visitGroup && Array.isArray(visitGroup.records) ? sortConversationRecords(visitGroup.records) : [];
      if (!rows.length) return null;
      return visitGroup && visitGroup.latestRecord ? visitGroup.latestRecord : rows[0];
    }

    function normalizeBrowsePreferredTab(value) {
      const next = text(value || "").trim();
      return ["material", "team", "analysis", "evidence", "reasoning", "export"].includes(next) ? next : "analysis";
    }

    async function loadProjectIntoBoard(projectId, version = 0, options = {}) {
      const targetProjectId = text(projectId || "").trim();
      const preferredVersion = Number(version || 0);
      const preferredTab = normalizeBrowsePreferredTab(options.preferredTab || "");
      if (!targetProjectId) return false;
      if (!state.userReady) {
        throw new Error("请先进入平台后再打开项目记录。");
      }
      const hasProject = (Array.isArray(state.projects) ? state.projects : []).some(item => text((item || {}).project_id || "").trim() === targetProjectId);
      if (!hasProject) {
        await loadProjects();
      }
      const exists = (Array.isArray(state.projects) ? state.projects : []).some(item => text((item || {}).project_id || "").trim() === targetProjectId);
      if (!exists) {
        throw new Error("当前记录对应的项目已不在可见列表中。");
      }
      if (state.workspaceMode !== "browse") {
        switchWorkspaceMode("browse", { preserveSelection: true, preferredTab });
      }
      if (state.activeProjectId !== targetProjectId) {
        state.activeProjectId = targetProjectId;
        $("projectSelect").value = targetProjectId;
        await loadVersions();
      } else if (!state.versions.length || !state.activeRecord) {
        await loadVersions();
      }
      const hasVersion = preferredVersion && state.versions.some(item => Number(((item || {}).artifact_info || {}).version || 0) === preferredVersion);
      if (hasVersion && Number(state.activeVersion || 0) !== preferredVersion) {
        state.activeVersion = preferredVersion;
        $("versionSelect").value = String(preferredVersion);
        syncActiveRecord();
        await refreshEvidenceSnapshot();
        await refreshCurrentTeamInfo();
        renderBoardState();
        renderTimeline();
        renderRightPanels();
        await checkStudentNotifications();
      }
      const availableTabs = getAvailableTabs();
      if (availableTabs.includes(preferredTab)) {
        switchTab(preferredTab);
      } else {
        renderWorkspaceFrame();
      }
      return true;
    }

    function getConversationRecordById(agent, conversationId) {
      ensureConversationArchiveState();
      const target = text(conversationId || "").trim();
      return (state.conversationRecords[agent] || []).find(item => item.id === target) || null;
    }

    function getScopedConversationRecords(agent, scopeKey = "") {
      ensureConversationArchiveState();
      const targetScope = text(scopeKey || getConversationScopeInfo(agent).key).trim();
      return sortConversationRecords((state.conversationRecords[agent] || []).filter(item => text((item || {}).scopeKey || "").trim() === targetScope));
    }

    function upsertConversationRecord(agent, record, options = {}) {
      ensureConversationArchiveState();
      const next = normalizeConversationRecord(agent, record);
      const rows = sortConversationRecords(
        [(state.conversationRecords[agent] || []).filter(item => item.id !== next.id), [next]]
          .flat()
      );
      state.conversationRecords[agent] = rows.slice(0, MAX_CHAT_SESSIONS_PER_AGENT);
      if (options.persist !== false) persistConversationArchive();
      return next;
    }

    function buildDemoConversationRecord(agent, options = {}) {
      const scopeInfo = options.scopeInfo || getConversationScopeInfo(agent);
      const workflowId = text(options.workflowId || getAgentDefaultWorkflowId(agent)).trim() || getAgentDefaultWorkflowId(agent);
      const workflow = findAgentWorkflowRecord(agent, workflowId);
      const label = text((workflow || {}).label || (workflow || {}).name || "").trim() || "默认";
      const visit = ensureConversationVisitContext();
      const now = Date.now();
      return normalizeConversationRecord(agent, {
        id: nextConversationId(),
        scopeKey: scopeInfo.key,
        scopeLabel: scopeInfo.label,
        workflowId,
        title: `示例 · ${label}`,
        createdAt: now,
        updatedAt: now,
        visitId: text((visit || {}).id || "").trim(),
        visitStartedAt: normalizeConversationTimestamp((visit || {}).startedAt || now),
        sessionId: "",
        historyKind: `demo:${workflowId}`,
        rows: getDemoMessagesForWorkflow(agent, workflowId),
      });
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
      const groups = getConversationProjectGroups();
      let view = normalizeConversationDrawerView(state.conversationDrawerView);
      let currentProject = getConversationProjectGroup(state.conversationDrawerProjectKey);
      let currentVisit = currentProject ? getConversationVisitGroup(currentProject.key, state.conversationDrawerVisitKey) : null;
      const loading = Boolean(state.conversationDrawerLoading);
      const loadingLabel = text(state.conversationDrawerLoadingLabel || "").trim();

      if ((view === "visits" || view === "detail") && !currentProject) {
        view = "projects";
        state.conversationDrawerProjectKey = "";
        state.conversationDrawerVisitKey = "";
      }
      if (view === "detail" && !currentVisit) {
        view = currentProject ? "visits" : "projects";
        state.conversationDrawerVisitKey = "";
      }
      state.conversationDrawerView = view;
      currentProject = getConversationProjectGroup(state.conversationDrawerProjectKey);
      currentVisit = currentProject ? getConversationVisitGroup(currentProject.key, state.conversationDrawerVisitKey) : null;
      toggleCount.textContent = String(groups.length);
      toggleBtn.classList.toggle("active", Boolean(state.conversationDrawerOpen));
      toggleBtn.setAttribute("aria-expanded", state.conversationDrawerOpen ? "true" : "false");
      drawer.classList.toggle("hidden", !state.conversationDrawerOpen);
      drawer.setAttribute("aria-hidden", state.conversationDrawerOpen ? "false" : "true");
      drawer.classList.toggle("pending", loading);
      backBtn.classList.toggle("hidden", view === "projects");
      backBtn.textContent = view === "detail" ? "返回时间轴" : "返回项目";
      filterBar.classList.add("hidden");
      filterBar.innerHTML = "";
      if (!groups.length) {
        titleEl.textContent = "项目索引";
        subEl.textContent = loadingLabel || "按项目、时间轴和智能体查看历史对话。";
        scopeEl.textContent = "暂无项目";
        countEl.textContent = "0 条";
        box.innerHTML = `<div class="worklog-empty">当前还没有沉淀下来的工作记录。左侧开始一轮对话后，这里会按项目自动归档。</div>`;
        return;
      }
      if (view === "projects") {
        titleEl.textContent = "项目索引";
        subEl.textContent = loadingLabel || "先定位项目，再进入该项目的时间轴记录。";
        scopeEl.textContent = "全部项目";
        countEl.textContent = loading ? "同步中..." : `${groups.length} 个项目分组`;
        box.innerHTML = groups.map((group) => {
          const latestRecord = group.latestRecord || {};
          const projectActive = group.kind === "project"
            ? text(state.activeProjectId || "").trim() === text(group.projectId || "").trim()
            : !text(state.activeProjectId || "").trim();
          const tags = [];
          if (group.kind === "project") {
            tags.push(group.versions.length > 1 ? `${group.versions.length} 个版本` : (group.latestVersion ? `V${group.latestVersion}` : "项目记录"));
          } else {
            tags.push("通用会话");
          }
          ["learning", "coach", "judge"].forEach((item) => {
            const count = Number(group.agentCounts[item] || 0);
            if (count > 0) tags.push(`${getConversationAgentLabel(item)} ${count}`);
          });
          const summary = `最近活跃：${formatConversationVisitRange(latestRecord.createdAt || latestRecord.updatedAt, latestRecord.updatedAt)}`;
          return `
            <article class="worklog-card project-index ${projectActive ? "active" : ""}" data-worklog-project="${escapeHtml(group.key)}" role="button" tabindex="0" aria-label="查看 ${escapeHtml(group.title || "项目")} 的时间轴记录">
              <button type="button" class="worklog-card-remove" data-worklog-remove-group="${escapeHtml(group.key)}" aria-label="删除项目记录">清空</button>
              <div class="worklog-card-kicker">${escapeHtml(group.kind === "project" ? "项目索引" : "通用会话")}</div>
              <div class="worklog-card-head">
                <div class="worklog-card-title">${escapeHtml(group.title || "未命名项目")}</div>
                <div class="worklog-card-time">${escapeHtml(formatConversationTime(group.latestUpdatedAt))}</div>
              </div>
              <div class="worklog-card-tags">
                ${tags.map((tag) => `<span class="worklog-card-tag">${escapeHtml(tag)}</span>`).join("")}
              </div>
              <div class="worklog-card-preview">${escapeHtml(summary)}</div>
              <div class="worklog-card-arrow">查看时间轴</div>
            </article>
          `;
        }).join("");
        return;
      }

      if (view === "visits" && currentProject) {
        const visits = getConversationVisitGroups(currentProject);
        titleEl.textContent = currentProject.title || "项目记录";
        subEl.textContent = loadingLabel || "先选择一次登录使用时间，再进入这次登录下按智能体整理的对话记录。继续在旧会话里聊天时，会自动更新到本次登录时间。";
        scopeEl.textContent = currentProject.kind === "project" ? "项目登录时间轴" : "通用登录时间轴";
        countEl.textContent = loading ? "同步中..." : `${visits.length} 次登录`;
        if (!visits.length) {
          box.innerHTML = `<div class="worklog-empty">当前项目还没有可展示的时间轴记录。</div>`;
          return;
        }
        box.innerHTML = `
          <div class="worklog-timeline-stack">
            ${visits.map((visit) => {
              const latestRecord = visit.latestRecord || {};
              const tags = [
                visit.versions.length > 1 ? `${visit.versions.length} 个版本` : (visit.versions[0] ? `V${visit.versions[0]}` : ""),
                `最近更新 ${formatConversationTime(visit.latestUpdatedAt)}`,
                Number(visit.agentCounts.learning || 0) ? `学习辅导 ${visit.agentCounts.learning}` : "",
                Number(visit.agentCounts.coach || 0) ? `项目教练 ${visit.agentCounts.coach}` : "",
                Number(visit.agentCounts.judge || 0) ? `竞赛评委 ${visit.agentCounts.judge}` : "",
                `${visit.records.length} 条`,
              ].filter(Boolean);
              return `
                <article class="worklog-card visit-entry" data-worklog-visit="${escapeHtml(visit.key)}" data-worklog-project="${escapeHtml(currentProject.key)}" role="button" tabindex="0" aria-label="查看 ${escapeHtml(formatConversationVisitRange(visit.startedAt, visit.latestUpdatedAt))} 的对话记录">
                  <button type="button" class="worklog-card-remove" data-worklog-remove-visit="${escapeHtml(visit.key)}" data-worklog-project="${escapeHtml(currentProject.key)}" aria-label="删除本次记录">清空</button>
                  <div class="worklog-card-kicker">时间轴记录</div>
                  <div class="worklog-card-head">
                    <div class="worklog-card-title">${escapeHtml(formatConversationVisitRange(visit.startedAt, visit.latestUpdatedAt))}</div>
                    <div class="worklog-card-time">${escapeHtml(formatConversationTime(visit.latestUpdatedAt))}</div>
                  </div>
                  <div class="worklog-card-tags">
                    ${tags.map((tag) => `<span class="worklog-card-tag">${escapeHtml(tag)}</span>`).join("")}
                  </div>
                  <div class="worklog-card-preview">${escapeHtml(`最近一条：${text(latestRecord.title || "未命名记录").trim() || "未命名记录"}`)}</div>
                  <div class="worklog-card-arrow">查看本次登录</div>
                </article>
              `;
            }).join("")}
          </div>
        `;
        return;
      }

      if (view === "detail" && currentProject && currentVisit) {
        const sections = buildConversationVisitAgentSections(currentVisit);
        titleEl.textContent = formatConversationVisitRange(currentVisit.startedAt, currentVisit.latestUpdatedAt);
        subEl.textContent = loadingLabel || "这是该次登录/使用下的全部对话，已按三个智能体分区。图谱依据默认压缩展示，需要时可直接放大查看，点击卡片仍可恢复原会话。";
        scopeEl.textContent = currentProject.kind === "project"
          ? `${currentProject.title}${currentVisit.versions.length ? ` · ${currentVisit.versions.map(v => `V${v}`).join(" / ")}` : ""}`
          : "通用会话";
        countEl.textContent = loading ? "同步中..." : `${currentVisit.records.length} 条记录`;
        box.innerHTML = `
          <div class="worklog-agent-groups">
            ${sections.map((section) => {
              const records = Array.isArray(section.records) ? section.records : [];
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
                        const workflow = findAgentWorkflowRecord(record.agent, record.workflowId);
                        const scope = parseConversationScopeKey(record.scopeKey, record.scopeLabel);
                        const snippet = buildConversationDialogSnippet(record);
                        const graphReplay = buildConversationGraphReplay(record);
                        const workflowLabel = text((workflow || {}).label || "").trim();
                        const active = text((state.activeConversationIds[record.agent] || "")).trim() === record.id;
                        const demo = /^demo:/.test(text(record.historyKind || "").trim());
                        const tags = [
                          scope.version ? `V${scope.version}` : "",
                          workflowLabel,
                          demo ? "示例" : "",
                          active ? "当前会话" : "",
                          graphReplay ? text(graphReplay.badgeText || "").trim() : "",
                        ].filter(Boolean);
                        return `
                          <article class="worklog-card record-entry ${escapeHtml(record.agent)} ${active ? "active" : ""}" data-worklog-open="${escapeHtml(record.id)}" data-worklog-agent="${escapeHtml(record.agent)}" role="button" tabindex="0" aria-label="打开 ${escapeHtml(text(record.title || "新会话"))}">
                            <button type="button" class="worklog-card-remove" data-worklog-remove="${escapeHtml(record.id)}" data-worklog-agent="${escapeHtml(record.agent)}" aria-label="删除工作记录">删除</button>
                            <div class="worklog-card-kicker">${escapeHtml(section.label)}</div>
                            <div class="worklog-card-head">
                              <div class="worklog-card-title">${escapeHtml(text(record.title || "新会话"))}</div>
                              <div class="worklog-card-time">${escapeHtml(formatConversationTime(record.updatedAt))}</div>
                            </div>
                            <div class="worklog-card-tags">
                              ${tags.map((tag) => `<span class="worklog-card-tag">${escapeHtml(tag)}</span>`).join("")}
                            </div>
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
                            ${graphReplay ? `
                              <div class="worklog-record-tools" data-worklog-trace-panel="true">
                                <span class="worklog-graph-badge">${escapeHtml(text(graphReplay.badgeText || "图谱依据"))}</span>
                                <div class="worklog-record-actions">
                                  <button
                                    type="button"
                                    class="worklog-graph-open-btn"
                                    data-worklog-graph-open="${escapeHtml(record.id)}"
                                    data-worklog-agent="${escapeHtml(record.agent)}"
                                  >放大图谱</button>
                                </div>
                              </div>
                            ` : ``}
                            <div class="worklog-card-arrow">${graphReplay ? "打开会话 / 放大图谱" : "打开会话"}</div>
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
    }

    function setConversationDrawerOpen(open) {
      state.conversationDrawerOpen = Boolean(open);
      if (!state.conversationDrawerOpen) {
        state.conversationDrawerLoading = false;
        state.conversationDrawerLoadingLabel = "";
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
      state.conversationDrawerLoadingLabel = "";
      state.conversationDrawerView = "projects";
      state.conversationDrawerProjectKey = "";
      state.conversationDrawerVisitKey = "";
      state.conversationDrawerFilter = "all";
      renderConversationHistory(state.agent);
    }

    function showConversationDrawerVisits(projectKey = state.conversationDrawerProjectKey) {
      const target = text(projectKey || "").trim();
      if (!target || !getConversationProjectGroup(target)) {
        showConversationDrawerProjects();
        return;
      }
      state.conversationDrawerLoading = false;
      state.conversationDrawerLoadingLabel = "";
      state.conversationDrawerView = "visits";
      state.conversationDrawerProjectKey = target;
      state.conversationDrawerVisitKey = "";
      renderConversationHistory(state.agent);
    }

    async function openConversationProjectGroup(groupKey) {
      const target = text(groupKey || "").trim();
      if (!target) return;
      const group = getConversationProjectGroup(target);
      if (!group) return;
      state.conversationDrawerView = "visits";
      state.conversationDrawerProjectKey = group.key;
      state.conversationDrawerVisitKey = "";
      state.conversationDrawerFilter = "all";
      state.conversationDrawerLoading = group.kind === "project";
      state.conversationDrawerLoadingLabel = group.kind === "project" ? `正在加载「${group.title}」的项目看板...` : "";
      renderConversationHistory(state.agent);
      if (group.kind === "project") {
        try {
          await loadProjectIntoBoard(group.projectId, Number(group.latestVersion || 0), {
            preferredTab: normalizeBrowsePreferredTab(state.currentTab || "analysis"),
          });
        } finally {
          state.conversationDrawerLoading = false;
          state.conversationDrawerLoadingLabel = "";
          renderConversationHistory(state.agent);
        }
      }
      renderConversationHistory(state.agent);
      setStatus("leftStatus", group.kind === "project" ? `已定位到项目「${group.title}」` : "已打开通用会话时间轴", "ok");
    }

    async function openConversationVisitGroup(projectKey, visitKey) {
      const project = getConversationProjectGroup(projectKey);
      if (!project) return;
      const visit = getConversationVisitGroup(project.key, visitKey);
      if (!visit) return;
      const primaryRecord = getConversationVisitPrimaryRecord(visit);
      const primaryScope = primaryRecord ? parseConversationScopeKey(primaryRecord.scopeKey, primaryRecord.scopeLabel) : null;
      const keepCurrentBoard = Boolean(state.workspaceMode === "browse" && state.projectAccessGranted && hasBrowseSelection());
      if (primaryRecord && getEffectiveWorkspaceLayoutMode() === "right-focus") {
        setWorkspaceLayoutMode("split");
      }
      state.conversationDrawerView = "detail";
      state.conversationDrawerProjectKey = project.key;
      state.conversationDrawerVisitKey = visit.key;
      state.conversationDrawerLoading = project.kind === "project";
      state.conversationDrawerLoadingLabel = project.kind === "project" ? `正在加载 ${project.title} 的这次登录记录...` : "";
      renderConversationHistory(state.agent);
      if (project.kind === "project") {
        try {
          const versionToLoad = primaryScope && primaryScope.kind === "project" && text(primaryScope.projectId || "").trim() === text(project.projectId || "").trim()
            ? Number(primaryScope.version || 0)
            : Number((visit.versions || [])[0] || project.latestVersion || 0);
          await loadProjectIntoBoard(project.projectId, versionToLoad, {
            preferredTab: normalizeBrowsePreferredTab(state.currentTab || "analysis"),
          });
        } finally {
          state.conversationDrawerLoading = false;
          state.conversationDrawerLoadingLabel = "";
          renderConversationHistory(state.agent);
        }
      }
      if (primaryRecord) {
        const targetAgent = text(primaryRecord.agent || "").trim() || state.agent;
        if (state.agent !== targetAgent) {
          switchAgent(targetAgent);
        }
        activateConversationRecord(targetAgent, primaryRecord, { syncWorkflow: true, render: true });
      }
      renderConversationHistory(state.agent);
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
      const keepCurrentBoard = Boolean(state.workspaceMode === "browse" && state.projectAccessGranted && hasBrowseSelection());
      if (getEffectiveWorkspaceLayoutMode() === "right-focus") {
        setWorkspaceLayoutMode("split");
      }
      if (state.agent !== targetAgent) {
        switchAgent(targetAgent);
      }
      const scope = parseConversationScopeKey(record.scopeKey, record.scopeLabel);
      activateConversationRecord(targetAgent, record, { syncWorkflow: true, render: true });
      setConversationDrawerOpen(false);
      if (scope.kind === "project") {
        setStatus("leftStatus", `正在加载 ${scope.projectLabel} / V${scope.version} ...`, "ok");
        await loadProjectIntoBoard(scope.projectId, scope.version, {
          preferredTab: normalizeBrowsePreferredTab(state.currentTab || "analysis"),
        });
      }
      setStatus(
        "leftStatus",
        scope.kind === "project"
          ? `已打开 ${scope.projectLabel} / V${scope.version} 的会话`
          : (keepCurrentBoard ? "已打开通用工作记录，左侧保留当前项目看板" : "已打开通用工作记录"),
        "ok"
      );
    }

    function removeConversationProjectGroup(groupKey) {
      const target = text(groupKey || "").trim();
      if (!target) return;
      const group = getConversationProjectGroup(target);
      if (!group) return;
      const label = group.kind === "project" ? group.title : "通用会话";
      const yes = window.confirm(`确认清空「${label}」下的全部工作记录吗？`);
      if (!yes) return;
      let removedActiveJudge = false;
      (Array.isArray(group.records) ? group.records : []).forEach((record) => {
        if (record.agent === "judge" && text(state.activeConversationIds.judge || "").trim() === text(record.id || "").trim()) {
          removedActiveJudge = true;
        }
        removeConversationRecord(record.agent, record.id);
      });
      ["learning", "coach", "judge"].forEach((agent) => {
        syncConversationScopeForAgent(agent, { render: state.agent === agent });
      });
      if (removedActiveJudge) resetJudgeTimer();
      if (state.conversationDrawerProjectKey === group.key) {
        state.conversationDrawerView = "projects";
        state.conversationDrawerProjectKey = "";
        state.conversationDrawerVisitKey = "";
        state.conversationDrawerFilter = "all";
      }
      renderConversationHistory(state.agent);
      setStatus("leftStatus", `已清空「${label}」的工作记录`, "ok");
    }

    function removeConversationVisitGroup(projectKey, visitKey) {
      const project = getConversationProjectGroup(projectKey);
      const visit = project ? getConversationVisitGroup(project.key, visitKey) : null;
      if (!project || !visit) return;
      const yes = window.confirm(`确认清空 ${formatConversationVisitRange(visit.startedAt, visit.latestUpdatedAt)} 这次登录下的全部记录吗？`);
      if (!yes) return;
      let removedActiveJudge = false;
      (Array.isArray(visit.records) ? visit.records : []).forEach((record) => {
        if (record.agent === "judge" && text(state.activeConversationIds.judge || "").trim() === text(record.id || "").trim()) {
          removedActiveJudge = true;
        }
        removeConversationRecord(record.agent, record.id);
      });
      ["learning", "coach", "judge"].forEach((currentAgent) => {
        syncConversationScopeForAgent(currentAgent, { render: state.agent === currentAgent });
      });
      if (removedActiveJudge) resetJudgeTimer();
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
      const yes = window.confirm(`确认删除会话“${text((current || {}).title || "未命名会话")}”吗？`);
      if (!yes) return;
      const removingActive = text(state.activeConversationIds[targetAgent] || "").trim() === targetId;
      removeConversationRecord(targetAgent, targetId);
      delete state.conversationTraceExpanded[getConversationTraceExpandKey(targetAgent, targetId)];
      syncConversationScopeForAgent(targetAgent, { render: state.agent === targetAgent });
      if (removingActive && targetAgent === "judge") resetJudgeTimer();
      renderConversationHistory(state.agent);
      setStatus("leftStatus", "工作记录已删除", "ok");
    }

    function activateConversationRecord(agent, record, options = {}) {
      if (!record) return null;
      ensureConversationArchiveState();
      const next = normalizeConversationRecord(agent, record);
      state.conversationAutoRestore[agent] = true;
      if (options.syncWorkflow !== false && findAgentWorkflowRecord(agent, next.workflowId)) {
        state.agentModes[agent] = next.workflowId;
      }
      state.activeConversationIds[agent] = next.id;
      state.sessions[agent] = text(next.sessionId || "").trim();
      state.historyKinds[agent] = text(next.historyKind || "").trim();
      state.histories[agent] = sanitizeConversationRows(next.rows, { dropPending: true });
      if (state.agent === agent && options.render !== false) {
        renderAgentWorkbench(agent);
        updateAgentHint(agent);
        renderJudgeTimer();
        renderConversationHistory(agent);
        renderChat();
      }
      return next;
    }

    function saveCurrentConversation(agent = state.agent, options = {}) {
      ensureConversationArchiveState();
      loadConversationArchive();
      const scopeInfo = getConversationScopeInfo(agent);
      const rows = sanitizeConversationRows(state.histories[agent], { dropPending: true });
      const currentId = text((((state || {}).activeConversationIds || {})[agent]) || "").trim();
      const existing = currentId ? getConversationRecordById(agent, currentId) : null;
      const visit = ensureConversationVisitContext();
      const workflowId = text((((state || {}).agentModes || {})[agent]) || getAgentDefaultWorkflowId(agent)).trim() || getAgentDefaultWorkflowId(agent);
      const historyKind = text((((state || {}).historyKinds || {})[agent]) || "").trim();
      const sessionId = text((((state || {}).sessions || {})[agent]) || "").trim();
      const now = Date.now();
      const record = normalizeConversationRecord(agent, {
        id: existing ? existing.id : nextConversationId(),
        scopeKey: scopeInfo.key,
        scopeLabel: scopeInfo.label,
        workflowId,
        title: text(options.title || "").trim() || buildConversationTitle(agent, rows, {
          question: text(options.question || "").trim(),
          workflowId,
          historyKind,
        }),
        createdAt: existing ? existing.createdAt : now,
        updatedAt: now,
        visitId: text((visit || {}).id || "").trim(),
        visitStartedAt: normalizeConversationTimestamp((visit || {}).startedAt || now),
        sessionId,
        historyKind,
        rows,
      });
      const saved = upsertConversationRecord(agent, record, { persist: options.persist !== false });
      state.conversationAutoRestore[agent] = true;
      state.activeConversationIds[agent] = saved.id;
      if (state.agent === agent && options.renderHistory) {
        renderConversationHistory(agent);
      }
      return saved;
    }

    function openNewConversation(agent = state.agent, options = {}) {
      ensureConversationArchiveState();
      loadConversationArchive();
      const scopeInfo = options.scopeInfo || getConversationScopeInfo(agent);
      const workflowId = text(options.workflowId || getAgentDefaultWorkflowId(agent)).trim() || getAgentDefaultWorkflowId(agent);
      const record = upsertConversationRecord(agent, buildDemoConversationRecord(agent, { scopeInfo, workflowId }), { persist: true });
      state.conversationAutoRestore[agent] = true;
      activateConversationRecord(agent, record, { syncWorkflow: true, render: state.agent === agent && options.render !== false });
      if (state.agent === agent && options.announce !== false) {
        setStatus("leftStatus", "已新建会话", "ok");
      }
      return record;
    }

    function beginFreshConversation(agent = state.agent, options = {}) {
      ensureConversationArchiveState();
      state.conversationAutoRestore[agent] = false;
      state.activeConversationIds[agent] = "";
      state.sessions[agent] = "";
      state.historyKinds[agent] = "";
      state.histories[agent] = [];
      if (state.agent === agent && options.render !== false) {
        renderAgentWorkbench(agent);
        updateAgentHint(agent);
        renderJudgeTimer();
        renderConversationHistory(agent);
        renderChat();
      }
      return null;
    }

    function clearConversationStateForAgent(agent, options = {}) {
      ensureConversationArchiveState();
      state.activeConversationIds[agent] = "";
      state.sessions[agent] = "";
      state.historyKinds[agent] = "";
      state.histories[agent] = [];
      if (state.agent === agent && options.render !== false) {
        renderAgentWorkbench(agent);
        updateAgentHint(agent);
        renderJudgeTimer();
        renderConversationHistory(agent);
        renderChat();
      }
      return null;
    }

    function removeConversationRecord(agent, conversationId) {
      ensureConversationArchiveState();
      const target = text(conversationId || "").trim();
      if (!target) return;
      state.conversationRecords[agent] = (state.conversationRecords[agent] || []).filter(item => item.id !== target);
      delete state.conversationTraceExpanded[getConversationTraceExpandKey(agent, target)];
      if (state.activeConversationIds[agent] === target) {
        state.activeConversationIds[agent] = "";
      }
      persistConversationArchive();
    }

    function syncConversationScopeForAgent(agent, options = {}) {
      ensureConversationArchiveState();
      loadConversationArchive();
      const scopeInfo = getConversationScopeInfo(agent);
      const current = getConversationRecordById(agent, state.activeConversationIds[agent]);
      const autoRestoreEnabled = Boolean((state.conversationAutoRestore || {})[agent]);
      if (current && text(current.scopeKey || "").trim() === scopeInfo.key) {
        if (state.agent === agent && options.render !== false) {
          renderConversationHistory(agent);
        }
        return current;
      }
      if (!autoRestoreEnabled && !options.forceRestore) {
        return clearConversationStateForAgent(agent, { render: state.agent === agent && options.render !== false });
      }
      const scoped = getScopedConversationRecords(agent, scopeInfo.key);
      if (scoped.length) {
        return activateConversationRecord(agent, scoped[0], { syncWorkflow: true, render: state.agent === agent && options.render !== false });
      }
      return clearConversationStateForAgent(agent, { render: state.agent === agent && options.render !== false });
    }

    function syncConversationScopeForAllAgents() {
      ["learning", "coach", "judge"].forEach((agent) => {
        syncConversationScopeForAgent(agent, { render: state.agent === agent });
      });
    }

    function coachHasRequestIntent(question) {
      const q = text(question || "").trim();
      return /(请帮我|帮我|请你|麻烦你|给我|想让你|请直接|只看|只从|重点看|专门看|分析一下|判断一下|润色一下|改一下|改写一下|重写一下)/.test(q);
    }

    function coachKeywordHitCount(question, keywords) {
      const q = text(question || "").trim().toLowerCase();
      let count = 0;
      const seen = new Set();
      (Array.isArray(keywords) ? keywords : []).forEach((item) => {
        const keyword = text(item || "").trim().toLowerCase();
        if (!keyword || seen.has(keyword)) return;
        seen.add(keyword);
        if (q.includes(keyword)) count += 1;
      });
      return count;
    }

    function coachModeScore(question, strongKeywords, supportKeywords) {
      const strongHits = coachKeywordHitCount(question, strongKeywords);
      const supportHits = coachKeywordHitCount(question, supportKeywords);
      return strongHits * 2 + Math.min(2, supportHits) + (strongHits > 0 ? 1 : 0) + (coachHasRequestIntent(question) ? 1 : 0);
    }

    function detectImplicitRoute(agent, question, workflow) {
      const q = text(question || "").trim();
      const currentId = text((workflow || {}).id || "").trim();
      if (currentId && currentId !== "default") {
        return {
          mode: currentId,
          label: text((workflow || {}).name || (workflow || {}).label || "").trim() || "当前模式",
        };
      }
      if (agent === "learning") {
        if (/(痛点|不便|麻烦|场景|能不能变成.*项目|项目问题|观察)/.test(q)) {
          return { mode: "idea_discovery", label: "痛点挖掘" };
        }
        if (/(趋势|赛道|方向|启发|机会|行业)/.test(q)) {
          return { mode: "trend_inspiration", label: "趋势启发" };
        }
        return { mode: "default", label: "概念辅导" };
      }
      if (agent === "coach") {
        const copyScore = coachModeScore(
          q,
          ["文字润色", "文案润色", "帮我润色", "润色这一段", "润色这段", "改写这一段", "改写这段", "重写这一段", "重写这段", "表达优化", "表述优化", "改稿", "重构表达"],
          ["润色", "改写", "重写", "表达", "表述", "改稿", "精简", "展开"]
        );
        const financeScore = coachModeScore(
          q,
          ["财务分析", "财务判断", "收入成本", "单位经济", "回本周期", "财务测算", "现金流测算", "只从财务角度", "只看财务"],
          ["收入", "成本", "毛利", "回本", "现金流", "单价", "定价", "盈利", "付费方", "ltv", "cac"]
        );
        const marketScore = coachModeScore(
          q,
          ["市场分析", "市场判断", "只看市场", "只从市场角度", "目标用户分析", "竞品分析", "市场规模分析", "渠道分析"],
          ["目标用户", "用户画像", "用户需求", "市场规模", "竞品", "替代方案", "渠道", "场景", "切口"]
        );
        if (/(先修|优先|还是|取舍|比较).*(市场|财务|表达|文案)|((市场|财务).*(还是|优先|先修|取舍|比较))/.test(q)) {
          return { mode: "default", label: "版本诊断" };
        }
        if (copyScore >= 2) {
          return { mode: "copy_polish", label: "文字润色" };
        }
        if (financeScore >= 3) {
          return { mode: "finance_analysis", label: "财务分析" };
        }
        if (marketScore >= 3) {
          return { mode: "market_analysis", label: "市场分析" };
        }
        if (/(调研|样本|访谈|复盘|结论)/.test(q)) {
          return { mode: "research_retro", label: "调研复盘" };
        }
        if (/(逻辑|矛盾|这段|这段话|因果|自洽|打架)/.test(q)) {
          return { mode: "logic_check", label: "逻辑检查" };
        }
        if (/(创意|伪需求|值不值得做|可行性|需求真假)/.test(q)) {
          return { mode: "idea_validation", label: "创意初评" };
        }
        if (/(商业模式|收入|付费|渠道|回本|盈利)/.test(q)) {
          return { mode: "business_canvas", label: "商业推演" };
        }
        return { mode: "default", label: "版本诊断" };
      }
      if (/(换成|改成|切到|改用).*(vc|投资人)/i.test(q)) {
        return { mode: "judge_vc", label: "激进VC追问" };
      }
      if (/(换成|改成|切到|改用).*(技术专家|技术|工程|实现)/.test(q)) {
        return { mode: "judge_tech", label: "技术专家追问" };
      }
      if (/(换成|改成|切到|改用).*(保守|银行家|财务|现金流|回本)/.test(q)) {
        return { mode: "judge_banker", label: "保守银行家追问" };
      }
      if (/(复盘|回答|刚才|表现|最弱)/.test(q)) {
        return { mode: "pitch_feedback", label: "路演复盘" };
      }
      if (/(vc|投资人|融资|增长)/i.test(q)) {
        return { mode: "judge_vc", label: "激进VC追问" };
      }
      if (/(技术|实现|壁垒|工程|数据)/.test(q)) {
        return { mode: "judge_tech", label: "技术专家追问" };
      }
      if (/(回本|现金流|保守|风险)/.test(q)) {
        return { mode: "judge_banker", label: "保守银行家追问" };
      }
      return { mode: "default", label: "标准评委追问" };
    }

    function traceProjectSnippet() {
      const record = state.activeRecord || {};
      const output = (record.system_output || {});
      const issues = Array.isArray(output.consistency_issues_top3) ? output.consistency_issues_top3 : (Array.isArray(output.consistency_issues) ? output.consistency_issues : []);
      const first = issues.find(item => item && typeof item === "object") || {};
      return text(first.llm_evidence_quote || first.problem_quote || first.problem_anchor || first.reason || "").trim();
    }

    function traceHypergraphHint() {
      const record = state.activeRecord || {};
      const trace = getRecordDiagnosticTrace(record);
      const stats = (trace && typeof trace.stats === "object") ? trace.stats : {};
      const broken = Number(stats.broken_hyperedges || 0);
      const issues = Number(stats.issue_count || 0);
      if (broken > 0) return `超图检测到 ${broken} 条待闭合链路，当前优先对照断裂处组织回答。`;
      if (issues > 0) return `超图已记录 ${issues} 条一致性问题，正在按风险高低筛选。`;
      return "超图链路会用于核对用户、证据、方案与商业路径是否闭环。";
    }

    function summarizeCoachRouteReason(question, route) {
      const q = text(question || "").trim();
      if (route.mode === "finance_analysis") {
        const hits = ["财务分析", "收入成本", "回本", "毛利", "现金流", "付费方", "单位经济"].filter(token => q.includes(token)).slice(0, 3);
        return hits.length ? `问题里明确出现了 ${hits.join("、")} 等财务信号，因此优先走专项财务判断。` : "这轮更像在单独追问收入、成本、回本链路，而不是做整版诊断。";
      }
      if (route.mode === "market_analysis") {
        const hits = ["市场分析", "目标用户", "市场规模", "竞品", "替代方案", "渠道", "场景"].filter(token => q.includes(token)).slice(0, 3);
        return hits.length ? `问题里明确出现了 ${hits.join("、")} 等市场信号，因此优先只看市场这一条线。` : "这轮更像在判断用户、场景、切口和竞品，而不是混合多个维度一起答。";
      }
      if (route.mode === "copy_polish") {
        const hits = ["润色", "改写", "重写", "表达优化", "表述优化", "改稿"].filter(token => q.includes(token)).slice(0, 3);
        return hits.length ? `问题里明确出现了 ${hits.join("、")} 等表达修改指令，因此优先做局部改写与润色。` : "这轮更像在改表达和结构，而不是继续扩写内容。";
      }
      if (/(先修|优先|还是|取舍|比较)/.test(q)) {
        return "问题本身带有取舍和优先级判断，更适合先做版本级诊断。";
      }
      if (/(这段|这页|这一段|这一页|逻辑|矛盾|因果|自洽|打架)/.test(q)) {
        return "问题更像在检查当前版本局部链路，因此优先回到原文和诊断结果，不直接套专项模板。";
      }
      return "当前更适合先看版本原文、超图短板和证据缺口，再决定回答结构。";
    }

    function extractTraceTermsFromSummary(summary) {
      const raw = text(summary || "").trim();
      const match = raw.match(/terms=([^\s;]+)/);
      if (!match) return [];
      return match[1].split("/").map(item => text(item).trim()).filter(Boolean).slice(0, 3);
    }

    function extractTraceTermsFromItem(item) {
      const direct = uniqueStrings((item || {}).matched_terms, 4);
      if (direct.length) return direct;
      return extractTraceTermsFromSummary((item || {}).summary || "");
    }

    function formatTraceSnippetPage(item) {
      const start = Number((item || {}).page_start || 0);
      const end = Number((item || {}).page_end || 0);
      if (Number.isFinite(start) && start > 0 && Number.isFinite(end) && end > 0) {
        return end > start ? `第${start}-${end}页` : `第${start}页`;
      }
      if (Number.isFinite(start) && start > 0) return `第${start}页`;
      if (Number.isFinite(end) && end > 0) return `第${end}页`;
      return "";
    }

    function formatTraceRelationPath(path) {
      const summary = text((path || {}).summary || "").trim();
      if (summary) return summary;
      const relationType = text((path || {}).relation_type || "").trim();
      const target = text((path || {}).target || "").trim();
      if (!relationType && !target) return "";
      return `${relationType || "关联"}${target ? ` -> ${target}` : ""}`;
    }

    function summarizeCoachKgHits(kgHits) {
      const rows = Array.isArray(kgHits) ? kgHits : [];
      if (!rows.length) return "这轮没有稳定的强相关知识命中，因此不强行拼接图谱节点。";
      return rows.slice(0, 2).map((item) => {
        const name = text(item.name || "").trim();
        const type = text(item.type || "").trim();
        const terms = extractTraceTermsFromItem(item);
        const relation = formatTraceRelationPath((Array.isArray(item.relation_paths) ? item.relation_paths[0] : null) || null);
        const termLine = terms.length ? `；命中词：${terms.join("、")}` : "";
        const relationLine = relation ? `；关系：${relation}` : "";
        return `${type ? `${type} ` : ""}${name}${termLine}${relationLine}`;
      }).join("；");
    }

    function summarizeOutputStrategy(agent, route, pending) {
      if (pending) {
        if (agent === "coach") return "会先整理原文、超图和知识命中，再生成回答；这里只展示可见依据。";
        if (agent === "learning") return "会先整理本地材料和知识节点，再给可执行启发；这里只展示可见依据。";
        return "会先确定评审口径，再收敛成下一轮追问；这里只展示可见依据。";
      }
      if (agent === "coach") {
        if (["market_analysis", "finance_analysis", "copy_polish"].includes(route.mode)) {
          return "回答会先给直接判断，再展开专项分析；这里只展示触发专项回答的依据。";
        }
        return "回答会先给直接判断，再补依据和动作建议；这里只展示可见依据。";
      }
      if (agent === "learning") return "回答会把命中的案例、方法和下一步动作收成启发式建议。";
      return "回答会把当前薄弱点转成更尖锐、更可回答的追问。";
    }

    function buildThinkingTrace(agent, question, workflow, options = {}) {
      const route = detectImplicitRoute(agent, question, workflow);
      const pending = Boolean(options.pending);
      const tracePayload = (options.tracePayload && typeof options.tracePayload === "object") ? options.tracePayload : {};
      const learningLocalHits = Array.isArray(tracePayload.local_material_hits) ? tracePayload.local_material_hits : [];
      const learningSnippet = text((Array.isArray(tracePayload.retrieved_snippets) ? tracePayload.retrieved_snippets[0] : "") || "").trim();
      const projectSnippets = Array.isArray(tracePayload.project_snippets) ? tracePayload.project_snippets : [];
      const kgHits = Array.isArray(tracePayload.kg_hits) ? tracePayload.kg_hits : [];
      const queryTerms = uniqueStrings(tracePayload.query_terms, 6);
      const projectMatchReasoning = uniqueStrings(tracePayload.project_match_reasoning, 4);
      const snippet = learningSnippet || text(((projectSnippets[0] || {}).quote) || "").trim() || traceProjectSnippet();
      const steps = [];
      if (agent === "learning") {
        const caseHits = kgHits
          .filter(item => text((item || {}).type || "").trim().toLowerCase() === "case")
          .map(item => text((item || {}).name || "").trim())
          .filter(Boolean);
        const firstProjectSnippet = projectSnippets.find(item => text(((item || {}).quote) || "").trim()) || null;
        steps.push({ title: "任务判定依据", detail: `本轮优先按“${route.label}”处理你的问题。`, kind: "route" });
        steps.push({
          title: "补充参考依据",
          detail: projectMatchReasoning.length
            ? projectMatchReasoning.slice(0, 2).join("；")
            : learningLocalHits.length
            ? `本轮补充参考了本地材料：${learningLocalHits.map(item => `《${text(item.title || "").trim()}》`).filter(Boolean).slice(0, 2).join("、")}${snippet ? `；相关片段：“${quoteShort(snippet, 28)}”` : ""}`
            : caseHits.length
            ? `如果需要类比，本轮还补查了案例：${caseHits.slice(0, 2).map(name => `《${name}》`).join("、")}。`
            : (snippet ? `当前没有稳定本地强命中时，仍以已抽取的相关片段为主：“${quoteShort(snippet, 34)}”` : "当前没有稳定本地强命中，回答仍以前面的问题和当前项目信息为主。"),
          kind: "grounding"
        });
        steps.push({
          title: "项目片段依据",
          detail: firstProjectSnippet
            ? `${text(firstProjectSnippet.label || "原文片段").trim()}${formatTraceSnippetPage(firstProjectSnippet) ? ` · ${formatTraceSnippetPage(firstProjectSnippet)}` : ""}：“${quoteShort(text(firstProjectSnippet.quote || "").trim(), 30)}”`
            : (snippet ? `当前可见片段：“${quoteShort(snippet, 34)}”` : "当前没有选中项目正文时，不会伪造项目片段。"),
          kind: "grounding"
        });
        steps.push({
          title: "知识补充依据",
          detail: `${queryTerms.length ? `问题词：${queryTerms.join("、")}；` : ""}${kgHits.length
            ? summarizeCoachKgHits(kgHits)
            : (Array.isArray(tracePayload.kg_nodes) && tracePayload.kg_nodes.length
              ? `命中节点：${tracePayload.kg_nodes.slice(0, 3).join("、")}`
              : (Array.isArray(tracePayload.retrieved_titles) && tracePayload.retrieved_titles.length ? `检索到：${tracePayload.retrieved_titles.slice(0, 3).join("、")}` : "没有稳定命中时，不会硬塞无关节点。"))}`,
          kind: "kg"
        });
        steps.push({ title: "输出方式", detail: summarizeOutputStrategy(agent, route, pending), kind: "answer" });
      } else if (agent === "coach") {
        steps.push({ title: "任务判定依据", detail: summarizeCoachRouteReason(question, route), kind: "route" });
        steps.push({
          title: "原文定位依据",
          detail: projectMatchReasoning.length
            ? projectMatchReasoning.slice(0, 2).join("；")
            : projectSnippets.length
            ? `已抽取原文：${projectSnippets.slice(0, 2).map(item => {
              const page = formatTraceSnippetPage(item);
              const matchedTerms = extractTraceTermsFromItem(item);
              const meta = uniqueStrings([page, matchedTerms.length ? `命中词：${matchedTerms.join("、")}` : ""], 2);
              return `${text(item.label || "").trim()}${page ? ` ${page}` : ""}“${quoteShort(text(item.quote || "").trim(), 20)}”${meta.length > 1 ? `（${meta.slice(1).join("；")}）` : ""}`;
            }).join("；")}`
            : (snippet ? `已优先抽取当前版本片段：“${quoteShort(snippet, 34)}”` : "如果没有稳定片段命中，就回退到当前版本的关键证据线索。"),
          kind: "grounding"
        });
        steps.push({
          title: "诊断依据",
          detail: Array.isArray(tracePayload.weakest_dimensions) && tracePayload.weakest_dimensions.length
            ? `当前优先核对：${tracePayload.weakest_dimensions.slice(0, 2).map(item => {
              const missing = Array.isArray(item.missing_evidence) && item.missing_evidence.length ? `（待补：${item.missing_evidence.join("、")}）` : "";
              return `${text(item.name || "").trim()}${missing}`;
            }).join("；")}`
            : traceHypergraphHint(),
          kind: "hypergraph"
        });
        steps.push({
          title: "知识补充依据",
          detail: `${queryTerms.length ? `问题词：${queryTerms.join("、")}；` : ""}${summarizeCoachKgHits(kgHits)}`,
          kind: "kg"
        });
        steps.push({ title: "输出方式", detail: summarizeOutputStrategy(agent, route, pending), kind: "answer" });
      } else {
        steps.push({ title: "评审口径依据", detail: `本轮优先按“${route.label}”发起追问。`, kind: "route" });
        steps.push({
          title: "本地与原文依据",
          detail: projectMatchReasoning.length
            ? projectMatchReasoning.slice(0, 2).join("；")
            : (projectSnippets.length
              ? `优先盯住当前版本片段：${projectSnippets.slice(0, 2).map(item => `${text(item.label || "原文片段").trim()}${formatTraceSnippetPage(item) ? ` ${formatTraceSnippetPage(item)}` : ""}“${quoteShort(text(item.quote || "").trim(), 18)}”`).join("；")}`
              : (snippet ? `优先盯住当前版本片段：“${quoteShort(snippet, 34)}”` : "优先对照当前版本里的薄弱表述和证据短板。")),
          kind: "grounding"
        });
        steps.push({
          title: "图谱补充依据",
          detail: `${queryTerms.length ? `问题词：${queryTerms.join("、")}；` : ""}${kgHits.length ? summarizeCoachKgHits(kgHits) : "这轮主要根据当前项目原文发起追问，不会硬拼无关案例节点。"}`,
          kind: "kg"
        });
        steps.push({ title: "输出方式", detail: summarizeOutputStrategy(agent, route, pending), kind: "answer" });
      }
      return {
        id: nextMessageId(),
        pending: pending,
        expanded: false,
        activeIndex: -1,
        tracePayload,
        routeLabel: route.label,
        summary: pending
          ? `正在按“${route.label}”整理可见依据`
          : `本轮按“${route.label}”生成回答；展开可查看可见依据与输出方式`,
        steps,
      };
    }

    function normalizeSupportActions(rows, limit = 4) {
      const seen = new Set();
      const result = [];
      (Array.isArray(rows) ? rows : []).forEach(item => {
        if (!item || typeof item !== "object") return;
        const kind = text(item.kind || "").trim();
        const label = text(item.label || "").trim();
        const tab = text(item.tab || "").trim();
        const value = text(item.value || "").trim();
        if (!kind || !label) return;
        const key = `${kind}|${tab}|${value}|${label}`.toLowerCase();
        if (seen.has(key)) return;
        seen.add(key);
        result.push({ kind, label, tab, value });
      });
      return result.slice(0, limit);
    }

    function buildAssistantSupport(agent, question, workflow, options = {}) {
      const tracePayload = (options.tracePayload && typeof options.tracePayload === "object") ? options.tracePayload : {};
      const route = detectImplicitRoute(agent, question, workflow);
      const references = [];
      const actions = [];
      const hasProjectContext = Boolean(hasBrowseSelection() && state.projectAccessGranted);

      if (agent === "learning") {
        const localHits = Array.isArray(tracePayload.local_material_hits) ? tracePayload.local_material_hits : [];
        const projectSnippets = Array.isArray(tracePayload.project_snippets) ? tracePayload.project_snippets : [];
        const kgHits = Array.isArray(tracePayload.kg_hits) ? tracePayload.kg_hits : [];
        const queryTerms = uniqueStrings(tracePayload.query_terms, 6);
        const projectMatchReasoning = uniqueStrings(tracePayload.project_match_reasoning, 3);
        const kgNodes = Array.isArray(tracePayload.kg_nodes) ? tracePayload.kg_nodes : [];
        const kgCases = Array.isArray(tracePayload.kg_cases) ? tracePayload.kg_cases : [];
        const retrievedTitles = Array.isArray(tracePayload.retrieved_titles) ? tracePayload.retrieved_titles : [];
        const caseHits = kgHits
          .filter(item => text((item || {}).type || "").trim().toLowerCase() === "case")
          .map(item => text((item || {}).name || "").trim())
          .filter(Boolean);
        const nodeHits = kgHits
          .filter(item => text((item || {}).type || "").trim().toLowerCase() !== "case")
          .map(item => text((item || {}).name || "").trim())
          .filter(Boolean);
        const firstTitle = text(((localHits[0] || {}).title) || caseHits[0] || kgCases[0] || retrievedTitles[0] || "").trim();
        if (queryTerms.length) {
          references.push(`问题词：${queryTerms.join("、")}`);
        }
        references.push(...projectMatchReasoning.map(item => text(item || "").trim()));
        references.push(...localHits.map(item => {
          const title = text((item || {}).title || "").trim();
          const materialType = text((item || {}).material_type || "").trim();
          return title ? `本地项目《${title}》${materialType ? ` · ${materialType}` : ""}` : "";
        }));
        references.push(...projectSnippets.map(item => {
          const quote = text((item || {}).quote || "").trim();
          const label = text((item || {}).label || "原文片段").trim();
          const page = formatTraceSnippetPage(item);
          return quote ? `${label}${page ? ` · ${page}` : ""}：“${quoteShort(quote, 22)}”` : "";
        }));
        references.push(...caseHits.map(name => `本地案例《${name}》`));
        references.push(...nodeHits.map(name => `知识节点：${name}`));
        references.push(...kgCases.map(name => text(name || "").trim() ? `案例节点：${text(name || "").trim()}` : ""));
        references.push(...kgNodes.map(name => text(name || "").trim() ? `方法节点：${text(name || "").trim()}` : ""));
        if (firstTitle) {
          actions.push({
            kind: "fill",
            label: "继续借案例追问",
            value: `请继续结合本地项目《${firstTitle}》告诉我，我下一步优先验证哪两个问题。`,
          });
        }
        actions.push({
          kind: "fill",
          label: "拆成行动问题",
          value: "请把上面的判断拆成 3 个我现在就能做的小问题。",
        });
        actions.push({
          kind: "fill",
          label: "落到当前项目",
          value: "请把上面的思路落到我当前项目上，先给我一个可执行版本。",
        });
      } else if (agent === "coach") {
        const projectSnippets = Array.isArray(tracePayload.project_snippets) ? tracePayload.project_snippets : [];
        const kgHits = Array.isArray(tracePayload.kg_hits) ? tracePayload.kg_hits : [];
        const weakestDimensions = Array.isArray(tracePayload.weakest_dimensions) ? tracePayload.weakest_dimensions : [];
        const queryTerms = uniqueStrings(tracePayload.query_terms, 6);
        const projectMatchReasoning = uniqueStrings(tracePayload.project_match_reasoning, 3);
        const caseNames = kgHits
          .filter(item => text((item || {}).type || "").trim().toLowerCase() === "case")
          .map(item => text((item || {}).name || "").trim())
          .filter(Boolean);
        const nodeNames = kgHits
          .filter(item => text((item || {}).type || "").trim().toLowerCase() !== "case")
          .map(item => text((item || {}).name || "").trim())
          .filter(Boolean);
        const firstWeakest = weakestDimensions.find(item => text((item || {}).name || "").trim()) || null;
        const firstCase = text(caseNames[0] || "").trim();
        if (queryTerms.length) {
          references.push(`问题词：${queryTerms.join("、")}`);
        }
        references.push(...projectMatchReasoning.map(item => text(item || "").trim()));
        references.push(...projectSnippets.map(item => {
          const label = text((item || {}).label || "原文片段").trim();
          const quote = text((item || {}).quote || "").trim();
          const page = formatTraceSnippetPage(item);
          const matchedTerms = extractTraceTermsFromItem(item);
          const meta = uniqueStrings([page, matchedTerms.length ? `命中词：${matchedTerms.join("、")}` : ""], 2);
          return quote ? `${label}${meta.length ? ` · ${meta.join(" · ")}` : ""}：“${quoteShort(quote, 22)}”` : "";
        }));
        references.push(...caseNames.map(name => `本地案例《${name}》`));
        references.push(...nodeNames.map(name => `知识节点：${name}`));
        references.push(...weakestDimensions.map(item => {
          const name = text((item || {}).name || "").trim();
          const missing = Array.isArray((item || {}).missing_evidence) ? item.missing_evidence.map(v => text(v).trim()).filter(Boolean) : [];
          return name ? `优先补：${name}${missing.length ? ` · ${missing.slice(0, 2).join("、")}` : ""}` : "";
        }));
        actions.push({ kind: "tab", tab: "reasoning", label: "看推理链路" });
        actions.push({ kind: "tab", tab: "evidence", label: "去补证据" });
        if (firstWeakest) {
          const dimName = text(firstWeakest.name || "").trim();
          actions.push({
            kind: "fill",
            label: "围绕薄弱点细化",
            value: `请围绕「${dimName}」告诉我这版应该先删什么、补什么，并引用我当前版本原文。`,
          });
        }
        if (firstCase) {
          actions.push({
            kind: "fill",
            label: "借本地案例对照",
            value: `请继续参考本地案例《${firstCase}》，告诉我这一页一般怎么组织。`,
          });
        }
      } else {
        const projectSnippets = Array.isArray(tracePayload.project_snippets) ? tracePayload.project_snippets : [];
        const kgHits = Array.isArray(tracePayload.kg_hits) ? tracePayload.kg_hits : [];
        const queryTerms = uniqueStrings(tracePayload.query_terms, 6);
        const projectMatchReasoning = uniqueStrings(tracePayload.project_match_reasoning, 3);
        const caseHits = kgHits
          .filter(item => text((item || {}).type || "").trim().toLowerCase() === "case")
          .map(item => text((item || {}).name || "").trim())
          .filter(Boolean);
        references.push(`当前口径：${route.label}`);
        if (queryTerms.length) {
          references.push(`问题词：${queryTerms.join("、")}`);
        }
        references.push(...projectMatchReasoning.map(item => text(item || "").trim()));
        references.push(...projectSnippets.map(item => {
          const quote = text((item || {}).quote || "").trim();
          const label = text((item || {}).label || "原文片段").trim();
          const page = formatTraceSnippetPage(item);
          return quote ? `${label}${page ? ` · ${page}` : ""}：“${quoteShort(quote, 22)}”` : "";
        }));
        references.push(...caseHits.map(name => `本地案例《${name}》`));
        references.push(...kgHits
          .filter(item => text((item || {}).type || "").trim().toLowerCase() !== "case")
          .map(item => text((item || {}).name || "").trim() ? `知识节点：${text((item || {}).name || "").trim()}` : ""));
        if (hasProjectContext) {
          actions.push({ kind: "tab", tab: "reasoning", label: "看推理链路" });
        }
        actions.push({
          kind: "fill",
          label: "继续追问最弱点",
          value: "请继续围绕我刚才最弱的一点追问，不要换题。",
        });
        actions.push({
          kind: "fill",
          label: "解释命中依据",
          value: "请继续解释你为什么命中本地案例和当前项目片段，并沿着这条线继续追问我。",
        });
        actions.push({
          kind: "fill",
          label: "切到 VC 风格",
          value: "现在开始提问，切换成 VC 评委风格继续追问。",
        });
        actions.push({
          kind: "fill",
          label: "切到技术风格",
          value: "现在开始提问，切换成技术专家评委风格继续追问。",
        });
      }

      const normalizedReferences = uniqueStrings(references, agent === "coach" || agent === "judge" ? 6 : 5);
      const normalizedActions = normalizeSupportActions(actions, agent === "coach" || agent === "judge" ? 4 : 3);
      if (!normalizedReferences.length && !normalizedActions.length) return null;
      return {
        references: normalizedReferences,
        showReferences: false,
        actions: normalizedActions,
      };
    }

    function getAgentLoadingStages(agent, question, workflow) {
      const route = detectImplicitRoute(agent, question, workflow);
      const routeLabel = text((route || {}).label || "").trim();
      const fallback = [{ chat: "正在生成回答...", status: "正在生成回答...", delay: 1000 }];
      const base = Array.isArray(AGENT_LOADING_STAGES[agent]) ? AGENT_LOADING_STAGES[agent] : fallback;
      return base.map((item, idx) => ({
        chat: idx === 0 && routeLabel ? `${text(item.chat || "").trim()}（按“${routeLabel}”处理）` : text(item.chat || "").trim(),
        status: idx === 0 && routeLabel ? `${text(item.status || "").trim()}（${routeLabel}）` : text(item.status || "").trim(),
        delay: Number(item.delay || 1000),
      }));
    }

    function clearAgentLoadingProgress(agent) {
      const timerId = Number(agentLoadingTimers[agent] || 0);
      if (timerId) {
        window.clearTimeout(timerId);
      }
      agentLoadingTimers[agent] = 0;
    }

    function updatePendingAssistantContent(agent, content) {
      const rows = Array.isArray(state.histories[agent]) ? state.histories[agent] : [];
      for (let index = rows.length - 1; index >= 0; index -= 1) {
        const row = rows[index] || {};
        if (text(row.role || "").trim() !== "assistant" || !row.pending) continue;
        rows[index] = { ...row, content: text(content || "").trim() };
        break;
      }
      if (state.agent === agent) renderChat();
    }

    function startAgentLoadingProgress(agent, question, workflow) {
      clearAgentLoadingProgress(agent);
      const stages = getAgentLoadingStages(agent, question, workflow);
      const applyStage = (index) => {
        const current = stages[Math.min(index, stages.length - 1)] || {};
        updatePendingAssistantContent(agent, text(current.chat || "正在生成回答...").trim());
        if (state.agent === agent) {
          setStatus("leftStatus", text(current.status || "正在生成回答...").trim());
        }
        if (index >= stages.length - 1) {
          agentLoadingTimers[agent] = 0;
          return;
        }
        agentLoadingTimers[agent] = window.setTimeout(() => applyStage(index + 1), Math.max(600, Number(current.delay || 1000)));
      };
      applyStage(0);
    }

    function beginPendingAssistant(agent, question, workflow, loadingQuestion = question) {
      const existing = Array.isArray(state.histories[agent]) ? state.histories[agent].slice() : [];
      const userRow = { id: nextMessageId(), role: "user", content: question };
      const stages = getAgentLoadingStages(agent, loadingQuestion, workflow);
      const assistantRow = { id: nextMessageId(), role: "assistant", content: text(((stages[0] || {}).chat) || "正在生成回答...").trim(), pending: true };
      state.histories[agent] = [...existing, userRow, assistantRow];
      renderChat();
      return existing;
    }

    function decorateFinalAssistantTrace(agent, rows, question, workflow, extra = {}) {
      const list = Array.isArray(rows) ? rows.map(row => ({ ...row, id: row.id || nextMessageId() })) : [];
      for (let index = list.length - 1; index >= 0; index--) {
        if (text((list[index] || {}).role || "") !== "assistant") continue;
        const trace = buildThinkingTrace(agent, question, workflow, extra);
        trace.pending = false;
        trace.expanded = false;
        trace.activeIndex = -1;
        list[index].trace = trace;
        list[index].support = buildAssistantSupport(agent, question, workflow, extra);
        break;
      }
      return list;
    }

    function renderThinkingTrace(trace, rowId) {
      const steps = Array.isArray((trace || {}).steps) ? trace.steps : [];
      const expanded = Boolean((trace || {}).expanded);
      const pending = Boolean((trace || {}).pending);
      return `
        <div class="thinking-trace ${pending ? "pending" : ""}">
          <div class="thinking-trace-head" data-trace-toggle="${escapeHtml(text(rowId || ""))}">
            <div class="thinking-trace-title">
              <span class="thinking-trace-dot"></span>
              <div style="min-width:0;">
                <div class="thinking-trace-label">${pending ? "处理中" : "本轮依据"}</div>
                <div class="thinking-trace-summary">${escapeHtml(text((trace || {}).summary || ""))}</div>
              </div>
            </div>
            <div class="thinking-trace-chevron">${expanded ? "收起" : "展开"}</div>
          </div>
          ${expanded ? `
            <div class="thinking-trace-body">
              ${steps.map((step, idx) => {
                const status = "done";
                return `
                  <div class="thinking-trace-row ${status}">
                    <div class="thinking-trace-index">${idx + 1}</div>
                    <div>
                      <div class="thinking-trace-step">${escapeHtml(text((step || {}).title || ""))}</div>
                      <div class="thinking-trace-detail">${escapeHtml(text((step || {}).detail || ""))}</div>
                    </div>
                  </div>
                `;
              }).join("")}
            </div>
          ` : ``}
        </div>
      `;
    }

    function renderAssistantSupport(support) {
      const showReferences = Boolean((support || {}).showReferences);
      const references = showReferences && Array.isArray((support || {}).references) ? support.references : [];
      const actions = Array.isArray((support || {}).actions) ? support.actions : [];
      if (!references.length && !actions.length) return "";
      return `
        <div class="assistant-support">
          ${references.length ? `
            <div class="assistant-support-row">
              <div class="assistant-support-label">本轮依据</div>
              <div class="assistant-support-chips">
                ${references.map(item => `<span class="assistant-support-chip">${escapeHtml(text(item || ""))}</span>`).join("")}
              </div>
            </div>
          ` : ``}
          ${actions.length ? `
            <div class="assistant-support-row">
              <div class="assistant-support-label">下一步</div>
              <div class="assistant-support-actions">
                ${actions.map(item => `
                  <button
                    type="button"
                    class="assistant-support-btn"
                    data-chat-action="${escapeHtml(text(item.kind || ""))}"
                    data-tab="${escapeHtml(text(item.tab || ""))}"
                    data-value="${escapeHtml(text(item.value || ""))}"
                  >${escapeHtml(text(item.label || ""))}</button>
                `).join("")}
              </div>
            </div>
          ` : ``}
        </div>
      `;
    }

    function getAgentWorkflowList(agent) {
      return Array.isArray(AGENT_WORKFLOWS[agent]) ? AGENT_WORKFLOWS[agent] : [];
    }

    function getCurrentAgentWorkflow(agent = state.agent) {
      const rows = getAgentWorkflowList(agent);
      if (!rows.length) return null;
      const selected = text(((state.agentModes || {})[agent]) || "").trim();
      return rows.find(item => item.id === selected) || rows[0];
    }

    function getAgentBaseHint(agent) {
      if (agent === "learning") return "学习辅导：概念、写法、调研和方向判断都可以直接问";
      if (agent === "coach") return "项目教练：版本问题、市场分析、财务分析和文字润色都可以直接问";
      return "竞赛评委：可以直接指定评委风格开始追问";
    }

    function updateAgentHint(agent = state.agent) {
      const workflow = getCurrentAgentWorkflow(agent);
      const baseHint = getAgentBaseHint(agent);
      $("agentHint").textContent = workflow && text((workflow || {}).id || "").trim() !== "default"
        ? `${baseHint} / ${text((workflow || {}).label || "").trim() || text((workflow || {}).name || "").trim()}`
        : baseHint;
    }

    function getAgentQuickExamples(agent, current) {
      const merged = [];
      getAgentWorkflowList(agent).forEach(item => {
        (Array.isArray(item.quickActions) ? item.quickActions : []).forEach(line => {
          const value = text(line || "").trim();
          if (value && !merged.includes(value)) merged.push(value);
        });
      });
      return merged.slice(0, 6);
    }

    function isAgentWorkbenchExpanded(agent = state.agent) {
      return Boolean((((state || {}).agentWorkbenchExpanded || {})[agent]));
    }

    function renderAgentWorkbench(agent = state.agent) {
      const host = $("agentWorkbench");
      if (!host) return;
      const rows = getAgentWorkflowList(agent);
      const current = getCurrentAgentWorkflow(agent);
      const expanded = isAgentWorkbenchExpanded(agent);
      const intro = AGENT_INTROS[agent] || {};
      const quickExamples = getAgentQuickExamples(agent, current);
      if (!rows.length || !current) {
        host.innerHTML = "";
        return;
      }
      const renderQuickActions = (limit = 3) => `
        <div class="agent-quick-actions">
          ${quickExamples.slice(0, limit).map((line, idx) => `
            <button type="button" class="agent-quick-btn" data-quick-index="${idx}">${escapeHtml(line)}</button>
          `).join("")}
        </div>
      `;
      const renderCollapsedHead = (title, note = "") => `
        <div class="agent-workbench-head">
          <div class="agent-workbench-agent">
            <div class="agent-workbench-title">${escapeHtml(title)}</div>
            ${note ? `<div class="agent-workbench-note">${escapeHtml(note)}</div>` : ``}
          </div>
          <button type="button" class="agent-workbench-toggle" data-workbench-toggle="expand">展开</button>
        </div>
      `;
      if (agent === "learning") {
        host.innerHTML = expanded ? `
          <div class="agent-workbench-head">
            <div class="agent-workbench-agent">
              <div class="agent-workbench-title">${escapeHtml(intro.title || "学习辅导 Agent")}</div>
              <div class="agent-workbench-note">${escapeHtml(intro.desc || "")}</div>
            </div>
            <button type="button" class="agent-workbench-toggle" data-workbench-toggle="collapse">收起</button>
          </div>
          <div class="agent-workbench-inline learning">
            <div class="agent-inline-lead">直接描述你的概念困惑、材料卡点或调研问题，我会顺着你的上下文继续追问。</div>
            <div class="agent-preview-label">点击下方一句即可填入输入框，你可以直接发，也可以再改一句。</div>
            ${renderQuickActions(3)}
          </div>
        ` : renderCollapsedHead(intro.title || "学习辅导 Agent");
        return;
      }
      if (agent === "coach") {
        host.innerHTML = expanded ? `
          <div class="agent-workbench-head">
            <div class="agent-workbench-agent">
              <div class="agent-workbench-title">${escapeHtml(intro.title || "项目教练 Agent")}</div>
              <div class="agent-workbench-note">${escapeHtml(intro.desc || "")}</div>
            </div>
            <button type="button" class="agent-workbench-toggle" data-workbench-toggle="collapse">收起</button>
          </div>
          <div class="agent-workbench-inline">
            <div class="agent-inline-lead">直接贴出页码、原文或你最想修的一处，也可以直接说“请帮我做财务分析 / 市场分析 / 文字润色”。</div>
            <div class="agent-preview-label">点击下方一句即可填入输入框。</div>
            ${renderQuickActions(4)}
          </div>
        ` : renderCollapsedHead(intro.title || "项目教练 Agent");
        return;
      }
      if (agent === "judge") {
        host.innerHTML = expanded ? `
          <div class="agent-workbench-head">
            <div class="agent-workbench-agent">
              <div class="agent-workbench-title">${escapeHtml(intro.title || "竞赛评委 Agent")}</div>
              <div class="agent-workbench-note">${escapeHtml(intro.desc || "")}</div>
            </div>
            <button type="button" class="agent-workbench-toggle" data-workbench-toggle="collapse">收起</button>
          </div>
          <div class="agent-workbench-inline">
            <div class="agent-inline-lead">可以直接说“现在开始提问”，也可以在同一句里补上你希望的评委风格。</div>
            <div class="agent-preview-label">例如下面这些开场。</div>
            ${renderQuickActions(4)}
          </div>
        ` : renderCollapsedHead(intro.title || "竞赛评委 Agent");
        return;
      }
      host.innerHTML = expanded ? `
        <div class="agent-workbench-head">
          <div class="agent-workbench-agent">
            <div class="agent-workbench-title">${escapeHtml(intro.title || "扩展能力模式")}</div>
            <div class="agent-workbench-note">${escapeHtml(intro.desc || "保留原有功能，在此基础上切换工作流")}</div>
          </div>
          <button type="button" class="agent-workbench-toggle" data-workbench-toggle="collapse">收起</button>
        </div>
        <div class="agent-mode-shell">
          <div class="agent-mode-list">
            ${rows.map(item => `
              <button type="button" class="agent-mode-btn ${item.id === current.id ? "active" : ""}" data-workflow="${escapeHtml(item.id)}">
                ${escapeHtml(item.label)}
              </button>
            `).join("")}
          </div>
          <div class="agent-summary-card">
            <div class="agent-summary-head">
              <div class="agent-summary-name">${escapeHtml(current.name)}</div>
              <div class="agent-summary-tag">${escapeHtml(current.module)}</div>
            </div>
            <div class="agent-summary-desc">${escapeHtml(current.desc)}</div>
            <div class="agent-summary-inline">
              <div class="agent-summary-row">
                <span class="agent-summary-label">这轮会给你</span>
                ${(current.outputs || []).map(line => `<span class="agent-output-chip">${escapeHtml(line)}</span>`).join("")}
              </div>
              <div class="agent-inline-note">先回答你的当前问题，再在必要处补结构化判断，不再强行像填表一样输出。</div>
              <div class="agent-preview-label">点击下方一句即可填入输入框，你可以直接发，也可以再改一句。</div>
              <div class="agent-quick-actions">
                ${quickExamples.map((line, idx) => `
                  <button type="button" class="agent-quick-btn" data-quick-index="${idx}">${escapeHtml(line)}</button>
                `).join("")}
              </div>
            </div>
          </div>
        </div>
      ` : `
        <div class="agent-workbench-head">
          <div class="agent-workbench-agent">
            <div class="agent-workbench-title">${escapeHtml(intro.title || "扩展能力模式")}</div>
            <div class="agent-workbench-note">${escapeHtml(intro.desc || "")}</div>
          </div>
          <button type="button" class="agent-workbench-toggle" data-workbench-toggle="expand">展开</button>
        </div>
        <div class="agent-workbench-compact">
          <div class="agent-compact-agent">当前模式</div>
          <div class="agent-compact-top">
            <div class="agent-compact-name">${escapeHtml(current.name)}</div>
            <div class="agent-summary-tag">${escapeHtml(current.module)}</div>
          </div>
          <div class="agent-compact-desc">${escapeHtml(current.desc)}</div>
        </div>
      `;
    }

    function setAgentWorkbenchExpanded(agent, expanded) {
      if (!state.agentWorkbenchExpanded || typeof state.agentWorkbenchExpanded !== "object") {
        state.agentWorkbenchExpanded = { learning: false, coach: false, judge: false };
      }
      state.agentWorkbenchExpanded[agent] = Boolean(expanded);
      renderAgentWorkbench(agent);
    }

    function resetAgentConversationForWorkflow(agent, workflowId) {
      openNewConversation(agent, { workflowId, announce: false, render: state.agent === agent });
    }

    function setAgentWorkflow(agent, workflowId) {
      if (!state.agentModes || typeof state.agentModes !== "object") {
        state.agentModes = { learning: "default", coach: "default", judge: "default" };
      }
      const rows = getAgentWorkflowList(agent);
      const found = rows.find(item => item.id === workflowId);
      if (!found) return;
      const previous = text((state.agentModes || {})[agent] || "").trim() || "default";
      state.agentModes[agent] = workflowId;
      if (previous !== workflowId) {
        resetAgentConversationForWorkflow(agent, workflowId);
      }
      renderAgentWorkbench(agent);
      updateAgentHint(agent);
      renderConversationHistory(agent);
      renderChat();
      setStatus("leftStatus", previous !== workflowId ? `已切换到「${found.name}」，并重置当前会话` : `已切换到「${found.name}」`, "ok");
    }

    function applyAgentQuickAction(index) {
      const workflow = getCurrentAgentWorkflow(state.agent);
      const rows = getAgentQuickExamples(state.agent, workflow);
      const value = text(rows[Number(index)] || "").trim();
      if (!value) return;
      $("chatInput").value = value;
      $("chatInput").focus();
      setStatus("leftStatus", "已填入快捷入口问题，可直接发送", "ok");
    }

    function openChatSupportTab(tab) {
      const target = text(tab || "").trim();
      if (!target) return;
      if (hasBrowseSelection() && state.projectAccessGranted) {
        if (state.workspaceMode !== "browse") {
          switchWorkspaceMode("browse", { preserveSelection: true, preferredTab: target });
        }
        switchTab(target);
        const labels = { analysis: "分析结果", evidence: "证据管理", reasoning: "推理链路" };
        setStatus("leftStatus", `已打开${labels[target] || "相关内容"}`, "ok");
        return;
      }
      setStatus("leftStatus", "请先在右侧选择当前项目版本后再查看这一项。", "error");
    }

    function applyAssistantSupportAction(target) {
      const kind = text(((target || {}).dataset || {}).chatAction || "").trim();
      if (!kind) return false;
      if (kind === "tab") {
        openChatSupportTab(text(target.dataset.tab || "").trim());
        return true;
      }
      if (kind === "fill") {
        const value = text(target.dataset.value || "").trim();
        if (!value) return false;
        $("chatInput").value = value;
        $("chatInput").focus();
        setStatus("leftStatus", "已填入输入框，可直接发送或继续改一句。", "ok");
        return true;
      }
      return false;
    }

    function buildWorkflowQuestion(agent, rawQuestion) {
      return text(rawQuestion || "").trim();
    }

    function isJudgeKickoffCommand(value) {
      const q = text(value || "").replace(/\s+/g, "").trim();
      return q.includes("现在开始提问");
    }

    function formatJudgeTimer(ms) {
      const total = Math.max(0, Math.ceil(ms / 1000));
      const min = Math.floor(total / 60);
      const sec = total % 60;
      return `${String(min).padStart(2, "0")}:${String(sec).padStart(2, "0")}`;
    }

    function clampJudgeTimerMinutes(value) {
      const num = Number(value);
      if (!Number.isFinite(num)) return DEFAULT_JUDGE_TIMER_MINUTES;
      return Math.max(1, Math.min(180, Math.round(num)));
    }

    function getJudgeTimerMinutesValue() {
      const input = $("judgeTimerMinutesInput");
      return clampJudgeTimerMinutes(input ? input.value : DEFAULT_JUDGE_TIMER_MINUTES);
    }

    function stopJudgeTimerTick() {
      if (judgeTimerInterval) {
        clearInterval(judgeTimerInterval);
        judgeTimerInterval = null;
      }
    }

    function clampJudgeTimerOffset(nextX, nextY) {
      const card = $("judgeTimerCard");
      if (!card || !card.parentElement) return { x: nextX, y: nextY };
      const hostRect = card.parentElement.getBoundingClientRect();
      const cardRect = card.getBoundingClientRect();
      const currentX = Number(state.judgeTimerOffsetX || 0);
      const currentY = Number(state.judgeTimerOffsetY || 0);
      const baseLeft = cardRect.left - currentX;
      const baseTop = cardRect.top - currentY;
      const nextLeft = baseLeft + nextX;
      const nextTop = baseTop + nextY;
      const minLeft = hostRect.left + 6;
      const maxLeft = hostRect.right - cardRect.width - 6;
      const minTop = hostRect.top + 6;
      const maxTop = hostRect.bottom - cardRect.height - 6;
      return {
        x: nextX + (Math.min(Math.max(nextLeft, minLeft), maxLeft) - nextLeft),
        y: nextY + (Math.min(Math.max(nextTop, minTop), maxTop) - nextTop),
      };
    }

    function applyJudgeTimerPosition() {
      const card = $("judgeTimerCard");
      if (!card) return;
      const clamped = clampJudgeTimerOffset(Number(state.judgeTimerOffsetX || 0), Number(state.judgeTimerOffsetY || 0));
      state.judgeTimerOffsetX = clamped.x;
      state.judgeTimerOffsetY = clamped.y;
      card.style.transform = `translate(${clamped.x}px, ${clamped.y}px)`;
    }

    function bindJudgeTimerDrag() {
      const card = $("judgeTimerCard");
      const handle = $("judgeTimerDragHandle");
      if (!card || !handle || handle.dataset.bound === "1") return;
      handle.dataset.bound = "1";
      let dragging = false;
      let startX = 0;
      let startY = 0;
      let originX = 0;
      let originY = 0;

      handle.addEventListener("pointerdown", (e) => {
        if (e.button !== 0) return;
        dragging = true;
        startX = e.clientX;
        startY = e.clientY;
        originX = Number(state.judgeTimerOffsetX || 0);
        originY = Number(state.judgeTimerOffsetY || 0);
        card.classList.add("dragging");
        handle.setPointerCapture(e.pointerId);
      });

      handle.addEventListener("pointermove", (e) => {
        if (!dragging) return;
        const next = clampJudgeTimerOffset(originX + (e.clientX - startX), originY + (e.clientY - startY));
        state.judgeTimerOffsetX = next.x;
        state.judgeTimerOffsetY = next.y;
        applyJudgeTimerPosition();
      });

      const release = (pointerId) => {
        dragging = false;
        card.classList.remove("dragging");
        if (pointerId !== undefined) {
          try { handle.releasePointerCapture(pointerId); } catch (_err) {}
        }
      };

      handle.addEventListener("pointerup", (e) => release(e.pointerId));
      handle.addEventListener("pointercancel", (e) => release(e.pointerId));
      window.addEventListener("resize", () => applyJudgeTimerPosition());
    }

    function renderJudgeTimer() {
      const card = $("judgeTimerCard");
      if (!card) return;
      const shouldShow = state.agent === "judge";
      card.classList.toggle("hidden", !shouldShow);
      if (!shouldShow) return;
      const badge = $("judgeTimerBadge");
      const clock = $("judgeTimerClock");
      const desc = $("judgeTimerDesc");
      const fill = $("judgeTimerFill");
      const toggleBtn = $("judgeTimerToggleBtn");
      const applyBtn = $("judgeTimerApplyBtn");
      const resetBtn = $("judgeTimerResetBtn");
      const minutesInput = $("judgeTimerMinutesInput");
      const total = Number(state.judgeTimerDurationMs || 0) || (15 * 60 * 1000);
      const totalMinutes = Math.max(1, Math.round(total / 60000));
      if (minutesInput && document.activeElement !== minutesInput) {
        minutesInput.value = String(totalMinutes);
      }
      applyJudgeTimerPosition();
      let left = Number(state.judgeTimerRemainingMs || total);
      if (state.judgeTimerRunning && state.judgeTimerEndAt) {
        left = Math.max(0, Number(state.judgeTimerEndAt) - Date.now());
        state.judgeTimerRemainingMs = left;
      }
      const percent = Math.max(0, Math.min(100, (left / total) * 100));
      const isWarning = left > 0 && left <= 60 * 1000;
      fill.classList.toggle("warning", isWarning && !state.judgeTimerExpired);
      fill.classList.toggle("ended", Boolean(state.judgeTimerExpired));
      clock.classList.toggle("warning", isWarning && !state.judgeTimerExpired);
      clock.classList.toggle("ended", Boolean(state.judgeTimerExpired));
      if (state.judgeTimerRunning && state.judgeTimerEndAt) {
        badge.textContent = "进行中";
        badge.className = `judge-timer-badge ${isWarning ? "warning" : "running"}`;
        clock.textContent = formatJudgeTimer(left);
        fill.style.width = `${percent}%`;
        desc.textContent = isWarning
          ? "最后 1 分钟，请收束回答。"
          : `${totalMinutes} 分钟模拟答辩进行中。`;
        toggleBtn.textContent = "停止";
        toggleBtn.disabled = false;
        applyBtn.disabled = false;
        resetBtn.disabled = false;
        if (left <= 0) {
          state.judgeTimerRunning = false;
          state.judgeTimerPaused = false;
          state.judgeTimerExpired = true;
          state.judgeTimerRemainingMs = 0;
          stopJudgeTimerTick();
          renderJudgeTimer();
        }
        return;
      }
      if (state.judgeTimerPaused) {
        badge.textContent = "已暂停";
        badge.className = `judge-timer-badge ${isWarning ? "warning" : "paused"}`;
        clock.textContent = formatJudgeTimer(left);
        fill.style.width = `${percent}%`;
        desc.textContent = "计时已暂停，可继续。";
        toggleBtn.textContent = "继续";
        toggleBtn.disabled = false;
        applyBtn.disabled = false;
        resetBtn.disabled = false;
        return;
      }
      if (state.judgeTimerExpired) {
        badge.textContent = "已结束";
        badge.className = "judge-timer-badge ended";
        clock.textContent = "00:00";
        fill.style.width = "0%";
        desc.textContent = `本轮已结束，重置后恢复到 ${formatJudgeTimer(total)}。`;
        toggleBtn.textContent = "停止";
        toggleBtn.disabled = true;
        applyBtn.disabled = false;
        resetBtn.disabled = false;
        return;
      }
      badge.textContent = "未开始";
      badge.className = "judge-timer-badge";
      clock.textContent = formatJudgeTimer(total);
      fill.style.width = "100%";
      desc.textContent = `发送“现在开始提问”后启动 ${totalMinutes} 分钟计时。`;
      toggleBtn.textContent = "停止";
      toggleBtn.disabled = true;
      applyBtn.disabled = false;
      resetBtn.disabled = false;
    }

    function startJudgeTimer(resetToFull = true) {
      state.judgeTimerDurationMs = Number(state.judgeTimerDurationMs || (DEFAULT_JUDGE_TIMER_MINUTES * 60 * 1000));
      const remain = resetToFull
        ? state.judgeTimerDurationMs
        : Math.max(0, Number(state.judgeTimerRemainingMs || 0));
      state.judgeTimerRemainingMs = remain || state.judgeTimerDurationMs;
      state.judgeTimerEndAt = Date.now() + state.judgeTimerRemainingMs;
      state.judgeTimerRunning = true;
      state.judgeTimerPaused = false;
      state.judgeTimerExpired = false;
      stopJudgeTimerTick();
      renderJudgeTimer();
      judgeTimerInterval = window.setInterval(() => {
        renderJudgeTimer();
      }, 1000);
    }

    function pauseJudgeTimer() {
      if (!state.judgeTimerRunning) return;
      state.judgeTimerRemainingMs = Math.max(0, Number(state.judgeTimerEndAt || 0) - Date.now());
      state.judgeTimerRunning = false;
      state.judgeTimerPaused = true;
      state.judgeTimerEndAt = 0;
      stopJudgeTimerTick();
      renderJudgeTimer();
    }

    function toggleJudgeTimer() {
      if (state.judgeTimerRunning) {
        pauseJudgeTimer();
        return;
      }
      if (state.judgeTimerPaused) {
        startJudgeTimer(false);
      }
    }

    function resetJudgeTimer() {
      stopJudgeTimerTick();
      state.judgeTimerEndAt = 0;
      state.judgeTimerRemainingMs = state.judgeTimerDurationMs || (15 * 60 * 1000);
      state.judgeTimerRunning = false;
      state.judgeTimerPaused = false;
      state.judgeTimerExpired = false;
      renderJudgeTimer();
    }

    function applyJudgeTimerDuration() {
      const minutes = getJudgeTimerMinutesValue();
      const duration = minutes * 60 * 1000;
      stopJudgeTimerTick();
      state.judgeTimerDurationMs = duration;
      state.judgeTimerRemainingMs = duration;
      state.judgeTimerEndAt = 0;
      state.judgeTimerRunning = false;
      state.judgeTimerPaused = false;
      state.judgeTimerExpired = false;
      renderJudgeTimer();
      setStatus("leftStatus", `已设置为 ${minutes} 分钟倒计时`, "ok");
    }

    function switchAgent(agent) {
      state.agent = agent;
      document.querySelectorAll(".agent-btn").forEach(btn => {
        btn.classList.toggle("active", btn.dataset.agent === agent);
      });
      $("restartJudgeBtn").classList.toggle("hidden", agent !== "judge");
      syncConversationScopeForAgent(agent, { render: false });
      renderAgentWorkbench(agent);
      updateAgentHint(agent);
      renderJudgeTimer();
      renderConversationHistory(agent);
      renderChat();
      setStatus("leftStatus", "");
    }

    function renderChat() {
      const rows = state.histories[state.agent] || [];
      const box = $("chatBox");
      if (!rows.length) {
        box.innerHTML = `<div class="muted">开始提问。学习辅导和项目教练会话互不干扰。</div>`;
        return;
      }
      box.innerHTML = rows.slice(-16).map(row => `
        <div class="msg ${row.role === "user" ? "user" : "assistant"}">
          ${row.role === "assistant" && row.trace ? renderThinkingTrace(row.trace, row.id || "") : ``}
          <div class="bubble ${row.role === "assistant" ? "markdown-body" : ""}">${
            row.role === "assistant"
              ? (text(row.content || "").trim() ? renderMarkdown(row.content) : `<div class="muted">回答生成中...</div>`)
              : escapeHtml(row.content)
          }</div>
          ${row.role === "assistant" ? renderAssistantSupport(row.support) : ``}
        </div>
      `).join("");
      box.scrollTop = box.scrollHeight;
    }

    function resetBrowseSelection() {
      state.activeProjectId = "";
      state.activeVersion = 0;
      state.activeRecord = null;
      state.versions = [];
      state.projectAccessGranted = false;
      state.currentTeamInfo = null;
      currentTeamId = "";
      $("projectSelect").value = "";
      $("versionSelect").innerHTML = `<option value="">未选择版本</option>`;
      $("timeline").innerHTML = "";
      clearBoardPanels();
      renderBoardState();
      syncConversationScopeForAllAgents();
    }

    async function onEnterWorkspace() {
      const studentName = $("entryStudentName").value.trim();
      const studentId = $("entryStudentId").value.trim();
      if (!studentName || !studentId) {
        setStatus("entryStatus", "请输入姓名和学号", "error");
        return;
      }
      setStatus("entryStatus", "正在校验学生身份...");
      const loginRes = await loginStudentSession(studentName, studentId);
      if (loginRes.code !== 200 || !loginRes.data || !loginRes.data.user) {
        clearPersistedStudentEntry();
        setStatus("entryStatus", text(loginRes.msg || "学生身份校验失败"), "error");
        return;
      }
      const user = loginRes.data.user || {};
      const resolvedName = text(user.user_name || studentName).trim();
      const resolvedId = text(user.user_id || studentId).trim();
      persistStudentEntry(resolvedName, resolvedId);
      window.location.href = buildStudentWorkbenchUrl(resolvedName, resolvedId);
    }

    function switchWorkspaceMode(mode, options = {}) {
      const preserveSelection = Boolean(options.preserveSelection);
      const preferredTab = text(options.preferredTab || "").trim();
      state.workspaceMode = mode;
      if (!mode) {
        state.currentTab = "";
        resetBrowseSelection();
        renderWorkspaceFrame();
        return;
      }
      if (mode === "submit") {
        state.currentTab = "submit";
        const canReuseActiveProject = state.projectAccessGranted && isCurrentUserTeamLeader(state.currentTeamInfo);
        if (!preserveSelection && !canReuseActiveProject) {
          resetBrowseSelection();
        }
      } else if (mode === "browse") {
        if (preferredTab) {
          state.currentTab = preferredTab;
        }
      }
      renderBoardState();
      renderWorkspaceFrame();
      syncConversationScopeForAllAgents();
      if (mode === "browse") {
        renderRightPanels();
      }
    }

    function ensureProjectAccessForAgent(label) {
      if (!state.activeProjectId || !state.activeVersion) {
        throw new Error(`请先在右侧选择项目版本后再使用${label}。`);
      }
      if (!state.projectAccessGranted) {
        throw new Error(`你不是当前项目团队成员，无法使用${label}。`);
      }
    }

    async function ask(question) {
      const agent = state.agent;
      const historyKind = text((((state || {}).historyKinds || {})[agent]) || "").trim();
      const history = (/^demo:/.test(historyKind) ? [] : (state.histories[agent] || []).slice(-20));
      const workflow = getCurrentAgentWorkflow(agent);
      const effectiveQuestion = buildWorkflowQuestion(agent, question);
      const implicitRoute = detectImplicitRoute(agent, effectiveQuestion, workflow);
      const explicitWorkflowMode = text((workflow || {}).id || "").trim();
      const activeWorkflowMode = explicitWorkflowMode && explicitWorkflowMode !== "default" ? explicitWorkflowMode : text(implicitRoute.mode || "default").trim() || "default";
      const activeWorkflowLabel = explicitWorkflowMode && explicitWorkflowMode !== "default"
        ? text((workflow || {}).name || "").trim()
        : text(implicitRoute.label || (workflow || {}).name || "").trim();
      const backupRows = Array.isArray(state.histories[agent]) ? state.histories[agent].slice() : [];
      const backupSessionId = text((((state || {}).sessions || {})[agent]) || "").trim();
      const backupHistoryKind = text((((state || {}).historyKinds || {})[agent]) || "").trim();
      beginPendingAssistant(agent, question, workflow, effectiveQuestion);
      startAgentLoadingProgress(agent, effectiveQuestion, workflow);
      let body;
      try {
        if (agent === "learning") {
          body = {
            question: effectiveQuestion,
            project_id: state.activeProjectId || null,
            version: state.activeVersion || null,
            student_id: resolveCurrentStudentId(),
            student_name: text(state.currentUserName || $("studentName").value || "").trim(),
            class_name: text($("studentClass").value || (((state.activeRecord || {}).student_info || {}).class) || "").trim(),
            session_id: state.sessions.learning || "",
            history: history,
            workflow_mode: activeWorkflowMode,
            workflow_label: activeWorkflowLabel,
          };
          const res = await api("/learning_coach/ask", "POST", body);
          if (res.code !== 200) throw new Error(text(res.msg) || "学习辅导请求失败");
          const data = res.data || {};
          clearAgentLoadingProgress(agent);
          state.sessions.learning = text(data.session_id || "");
          state.histories.learning = decorateFinalAssistantTrace(
            "learning",
            Array.isArray(data.history) && data.history.length
              ? data.history
              : [...history, { role: "user", content: question }, { role: "assistant", content: text(data.answer || "") }],
            question,
            workflow,
            { tracePayload: data.trace_payload || {} },
          );
          state.historyKinds.learning = "live";
          const boundary = boundaryStatusText(data.boundary_type || "");
          if (boundary.msg) {
            setStatus("leftStatus", boundary.msg, boundary.type);
          } else if (shouldShowStableFallback(data.llm_status)) {
            setStatus("leftStatus", stableFallbackMessage("学习辅导 "), "error");
          } else if (data.llm_status && text(data.llm_status.mode || "").trim() === "structured_local_concept") {
            setStatus("leftStatus", "已结合概念知识与本地案例作答", "ok");
          } else {
            setStatus("leftStatus", "回答成功", "ok");
          }
        } else if (agent === "coach") {
          ensureProjectAccessForAgent("项目教练");
          body = {
            project_id: state.activeProjectId,
            version: state.activeVersion,
            question: effectiveQuestion,
            session_id: state.sessions.coach || "",
            history: history,
            track: "所有赛道",
            workflow_mode: activeWorkflowMode,
            workflow_label: activeWorkflowLabel,
          };
          const res = await api("/project_coach/ask", "POST", body);
          if (res.code !== 200) throw new Error(text(res.msg) || "项目教练请求失败");
          const data = res.data || {};
          clearAgentLoadingProgress(agent);
          state.sessions.coach = text(data.session_id || "");
          state.histories.coach = decorateFinalAssistantTrace(
            "coach",
            Array.isArray(data.history) && data.history.length
              ? data.history
              : [...history, { role: "user", content: question }, { role: "assistant", content: text(data.answer || "") }],
            question,
            workflow,
            { tracePayload: data.trace_payload || {} },
          );
          state.historyKinds.coach = "live";
          const boundary = boundaryStatusText(data.boundary_type || "");
          if (boundary.msg) {
            setStatus("leftStatus", boundary.msg, boundary.type);
          } else if (data.analysis_refreshed) {
            await loadVersions();
            const pages = Array.isArray(data.focus_pages) ? data.focus_pages : [];
            if (pages.length) {
              setStatus("leftStatus", `已按指定页复核并更新分析：第${pages.join("、")}页`, "ok");
            } else {
              setStatus("leftStatus", "已重新刷新当前版本“分析结果”", "ok");
            }
          } else if (shouldShowStableFallback(data.llm_status)) {
            setStatus("leftStatus", stableFallbackMessage("项目教练 "), "error");
          } else if (text(data.focus_error || "").trim()) {
            setStatus("leftStatus", text(data.focus_error), "error");
          } else {
            setStatus("leftStatus", "回答成功", "ok");
          }
        } else {
          ensureProjectAccessForAgent("竞赛评委");
          body = {
            project_id: state.activeProjectId,
            version: state.activeVersion,
            question: effectiveQuestion,
            session_id: state.sessions.judge || "",
            history: history,
            track: "所有赛道",
            workflow_mode: activeWorkflowMode,
            workflow_label: activeWorkflowLabel,
          };
          const res = await api("/judge_agent/ask", "POST", body);
          if (res.code !== 200) throw new Error(text(res.msg) || "竞赛评委请求失败");
          const data = res.data || {};
          clearAgentLoadingProgress(agent);
          if (isJudgeKickoffCommand(question)) {
            startJudgeTimer();
          }
          state.sessions.judge = text(data.session_id || "");
          state.histories.judge = decorateFinalAssistantTrace(
            "judge",
            Array.isArray(data.history) && data.history.length
              ? data.history
              : [...history, { role: "user", content: question }, { role: "assistant", content: text(data.answer || "") }],
            question,
            workflow,
            { tracePayload: data.trace_payload || {} },
          );
          state.historyKinds.judge = "live";
          const boundary = boundaryStatusText(data.boundary_type || "");
          if (boundary.msg) {
            setStatus("leftStatus", boundary.msg, boundary.type);
          } else if (shouldShowStableFallback(data.llm_status)) {
            setStatus("leftStatus", stableFallbackMessage("评委追问 "), "error");
          } else {
            setStatus("leftStatus", "评委提问已更新", "ok");
          }
        }
      } catch (error) {
        clearAgentLoadingProgress(agent);
        state.histories[agent] = backupRows;
        state.sessions[agent] = backupSessionId;
        state.historyKinds[agent] = backupHistoryKind;
        renderChat();
        throw error;
      }
      saveCurrentConversation(agent, { question, renderHistory: true });
      renderChat();
    }

    async function loadProjects() {
      const studentId = resolveCurrentStudentId();
      const res = await api("/projects/list", "GET", {
        student_id: studentId,
      });
      if (res.code !== 200) {
        state.projects = [];
        const sel = $("projectSelect");
        sel.innerHTML = `<option value="">未选择项目</option>`;
        setStatus("leftStatus", text(res.msg || "项目列表读取失败"), "error");
        await loadVersions();
        return;
      }
      const rows = (res.code === 200 && res.data && Array.isArray(res.data.projects)) ? res.data.projects : [];
      state.projects = rows;
      const sel = $("projectSelect");
      sel.innerHTML = `<option value="">未选择项目</option>` + rows.map(p =>
        `<option value="${p.project_id}">${text(p.project_name || "未命名项目")}</option>`
      ).join("");
      if (state.activeProjectId && rows.some(r => r.project_id === state.activeProjectId)) {
        sel.value = state.activeProjectId;
      } else {
        state.activeProjectId = "";
        sel.value = "";
      }
      if (rows.length) {
        setStatus("leftStatus", `已加载 ${rows.length} 个项目`, "ok");
      } else {
        setStatus("leftStatus", "当前没有可见项目", "");
      }
      await loadVersions();
    }

    async function loadVersions() {
      const pid = state.activeProjectId;
      const sel = $("versionSelect");
      const studentId = resolveCurrentStudentId();
      if (!pid) {
        state.versions = [];
        state.activeVersion = 0;
        state.activeRecord = null;
        state.evidenceSnapshot = { rows: [], stats: { total: 0, status: {} } };
        sel.innerHTML = `<option value="">未选择版本</option>`;
        await refreshCurrentTeamInfo();
        renderBoardState();
        renderTimeline();
        renderRightPanels();
        return;
      }
      const res = await api(`/project_history/${encodeURIComponent(pid)}`, "GET", {
        student_id: studentId,
      });
      if (res.code !== 200) {
        state.versions = [];
        state.activeVersion = 0;
        state.activeRecord = null;
        sel.innerHTML = `<option value="">未选择版本</option>`;
        setStatus("leftStatus", text(res.msg || "项目版本读取失败"), "error");
        await refreshCurrentTeamInfo();
        renderBoardState();
        renderTimeline();
        renderRightPanels();
        return;
      }
      const rows = Array.isArray(res.data) ? res.data : [];
      rows.sort((a, b) => Number((b.artifact_info || {}).version || 0) - Number((a.artifact_info || {}).version || 0));
      state.versions = rows;
      sel.innerHTML = rows.length ? rows.map(r => {
        const ver = Number((r.artifact_info || {}).version || 0);
        const t = text((r.artifact_info || {}).submit_time || "");
        return `<option value="${ver}">V${ver} | ${t}</option>`;
      }).join("") : `<option value="">未选择版本</option>`;
      if (!rows.length) {
        state.activeVersion = 0;
        state.activeRecord = null;
      } else if (state.activeVersion && rows.some(r => Number((r.artifact_info || {}).version || 0) === state.activeVersion)) {
        sel.value = String(state.activeVersion);
      } else {
        state.activeVersion = Number((rows[0].artifact_info || {}).version || 0);
        sel.value = String(state.activeVersion);
      }
      syncActiveRecord();
      await refreshEvidenceSnapshot();
      await refreshCurrentTeamInfo();
      renderBoardState();
      renderTimeline();
      renderRightPanels();
      await checkStudentNotifications();
    }

    function syncActiveRecord() {
      state.activeRecord = state.versions.find(r => Number((r.artifact_info || {}).version || 0) === Number(state.activeVersion)) || null;
    }

    function renderBoardState() {
      const projectName = activeProjectName();
      const identity = getStudentIdentitySnapshot();
      if (!state.userReady && identity.hasIdentity) {
        $("boardState").textContent = "正在校验学生身份...";
      } else if (!state.workspaceMode) {
        $("boardState").textContent = "请先选择操作入口";
      } else if (state.workspaceMode === "submit") {
        $("boardState").textContent = "负责人模式：创建团队并提交项目";
      } else if (state.activeProjectId && state.activeVersion && state.projectAccessGranted) {
        $("boardState").textContent = `已打开：${projectName || "当前项目"} / V${state.activeVersion}`;
      } else if (state.activeProjectId && state.activeVersion) {
        $("boardState").textContent = "当前项目已选中，但你没有查看权限";
      } else {
        $("boardState").textContent = "查看模式：请选择项目与版本";
      }
      $("manageScope").textContent = state.activeProjectId && state.activeVersion
        ? `当前：${projectName || state.activeProjectId} / V${state.activeVersion}`
        : "当前：未选择项目";
      $("submitTargetHint").textContent = state.activeProjectId && state.workspaceMode === "submit"
        ? `当前将作为项目 ${projectName || state.activeProjectId} 的新版本提交。`
        : "当前将作为新项目提交。";
      renderIdentityDock();
      renderWorkspaceFrame();
    }

    function renderTimeline() {
      const rows = [...state.versions].sort((a, b) => Number((a.artifact_info || {}).version || 0) - Number((b.artifact_info || {}).version || 0));
      $("timeline").innerHTML = rows.map(r => {
        const ver = Number((r.artifact_info || {}).version || 0);
        const t = text((r.artifact_info || {}).submit_time || "");
        return `<span class="chip ${ver === Number(state.activeVersion) ? "active" : ""}">V${ver} · ${t}</span>`;
      }).join("");
    }

    function clearBoardPanels() {
      state.currentTeamInfo = null;
      state.projectAccessGranted = false;
      state.evidenceSnapshot = { rows: [], stats: { total: 0, status: {} } };
      $("projectBaseInfo").innerHTML = `<div class="muted">暂无项目信息</div>`;
      $("teamManageSummary").innerHTML = `<div class="muted">当前未选择团队</div>`;
      $("teamCollabSummary").innerHTML = `<div class="muted">当前项目未关联团队</div>`;
      $("teamMembers").innerHTML = `<div class="muted">暂无团队成员信息</div>`;
      $("teamChat").innerHTML = `<div class='muted'>暂无团队消息</div>`;
      $("matProject").textContent = "-";
      $("matVersion").textContent = "-";
      $("matFileState").textContent = "-";
      $("materialFileName").textContent = "未上传文件";
      $("materialFileMeta").innerHTML = `
        <div class="card" style="margin:0;">文件类型：-</div>
        <div class="card" style="margin:0;">文件大小：-</div>
      `;
      $("materialFileActions").innerHTML = "";
      $("materialFileViewer").innerHTML = `<div class="file-empty">当前没有选中项目版本。<br/>请先提交项目或在顶部选择版本。</div>`;
      renderEvidenceTable("materialEvidence", []);
      $("scoreTotal").textContent = "0";
      $("issueCount").textContent = "0";
      $("currentCompetition").textContent = "当前赛事口径：-";
      $("analysisRuntimeStatus").innerHTML = `<div class="muted">暂无运行状态数据</div>`;
      $("plan24Text").innerHTML = `<p>暂无</p>`;
      $("nextStepMain").innerHTML = `<p>暂无</p>`;
      $("plan72Text").innerHTML = `<p>暂无</p>`;
      $("evidenceHintText").innerHTML = `<p>暂无</p>`;
      $("riskText").innerHTML = `<p>暂无</p>`;
      $("reasoningStats").innerHTML = `<div class="muted">暂无推理链路数据</div>`;
      $("reasoningRuleChain").innerHTML = `<div class="muted">暂无规则触发链</div>`;
      $("reasoningLogs").innerHTML = `<div class="muted">暂无诊断日志</div>`;
      $("reasoningGraph").innerHTML = `<div class="file-empty">暂无图谱数据</div>`;
      $("reasoningKgGraph").innerHTML = `<div class="file-empty">暂无知识图谱数据</div>`;
      $("teacherFeedbackPanel").innerHTML = `<p>暂无教师反馈</p>`;
      $("issueList").innerHTML = `<div class="muted">暂无问题数据</div>`;
      $("compareVersionSelect").innerHTML = `<option value="">不对比</option>`;
      $("compareVerLabel").textContent = "-";
      $("compareSummary").textContent = "暂无可对比版本";
      renderRadarChart(getScoreMap(null), null, getDimensionReasonMap(null), {}, getDimensionDetailMap(null), {});
      $("evStatTotal").textContent = "0";
      $("evStatValid").textContent = "0";
      $("evStatRisk").textContent = "0";
      renderEvidenceTable("evidenceTable", []);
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
        box.innerHTML = `<div class="file-empty">${escapeHtml(String(error && error.message ? error.message : "文件预览失败"))}<br/>请使用上方“下载原文件”查看。</div>`;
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

    function renderMaterialFile(record) {
      const artifact = record ? (record.artifact_info || {}) : {};
      const projectId = text(record ? record.project_id : "");
      const version = Number(artifact.version || 0);
      const fileName = text(artifact.uploaded_file_name || "");
      const mediaType = text(artifact.uploaded_file_media_type || "");
      const fileContent = text(artifact.file_content || "");
      const hasFile = Boolean(text(artifact.uploaded_file_path || "").trim() && fileName && projectId && version);

      $("matProject").textContent = text(artifact.project_name || "-");
      $("matVersion").textContent = record ? `V${version}` : "-";
      $("matFileState").textContent = hasFile ? "已上传原文件" : "仅文本提交";
      $("materialFileName").textContent = hasFile ? fileName : "本版本为直接文本提交";
      $("materialFileMeta").innerHTML = `
        <div class="card" style="margin:0;">文件类型：${escapeHtml(mediaType || (fileName.split(".").pop() || "-"))}</div>
        <div class="card" style="margin:0;">文件大小：${escapeHtml(formatBytes(artifact.uploaded_file_size || 0))}</div>
      `;

      if (!hasFile) {
        $("materialFileActions").innerHTML = "";
        renderArtifactTextPreview("materialFileViewer", fileContent, "该版本是直接粘贴文本提交，但当前没有可显示的正文内容。");
        return;
      }

      const baseUrl = `/artifact_file/${encodeURIComponent(projectId)}/${encodeURIComponent(String(version))}`;
      $("materialFileActions").innerHTML = `
        <button class="btn" type="button" onclick="downloadArtifactFile('${encodeURIComponent(projectId)}','${encodeURIComponent(String(version))}','${encodeURIComponent(fileName)}')">下载原文件</button>
      `;
      if (canInlinePreview(fileName, mediaType)) {
        renderInlineArtifactPreview("materialFileViewer", projectId, version, fileName, mediaType);
      } else {
        clearArtifactPreviewUrl("materialFileViewer");
        $("materialFileViewer").innerHTML = `
          <div class="file-empty">
            当前文件类型浏览器通常不支持直接内嵌预览。<br/>
            请使用上方“下载原文件”查看。
          </div>
        `;
      }
    }

    function renderEvidenceTable(targetId, rows) {
      if (!Array.isArray(rows) || !rows.length) {
        $(targetId).innerHTML = `<div class="muted">暂无证据</div>`;
        return;
      }
      $(targetId).innerHTML = `
        <table class="table">
          <thead><tr><th>ID</th><th>类型</th><th>维度</th><th>状态</th><th>文件</th></tr></thead>
          <tbody>
            ${rows.map(r => `<tr>
              <td>${text(r.evidence_id)}</td>
              <td>${text(r.evidence_type)}</td>
              <td>${text(r.related_rubric)}</td>
              <td>${text(r.verify_status)}</td>
              <td>${text(r.file_name)}</td>
            </tr>`).join("")}
          </tbody>
        </table>
      `;
    }

    async function refreshEvidenceSnapshot() {
      if (!state.activeProjectId || !state.activeVersion) {
        state.evidenceSnapshot = { rows: [], stats: { total: 0, status: {} } };
        return;
      }
      const res = await api(`/evidence/list/${encodeURIComponent(state.activeProjectId)}`, "GET", {
        version: String(state.activeVersion)
      });
      if (res.code === 200 && res.data) {
        const rows = Array.isArray(res.data.rows) ? res.data.rows : [];
        const stats = (res.data.stats && typeof res.data.stats === "object") ? res.data.stats : { total: rows.length, status: {} };
        state.evidenceSnapshot = { rows, stats };
      } else {
        state.evidenceSnapshot = { rows: [], stats: { total: 0, status: {} } };
      }
    }

    function evidenceRowsFiltered() {
      const rows = Array.isArray(state.evidenceSnapshot.rows) ? state.evidenceSnapshot.rows : [];
      const status = text($("evFilterStatus").value || "").trim();
      const rubric = text($("evFilterRubric").value || "").trim();
      const keyword = text($("evFilterKeyword").value || "").trim().toLowerCase();
      return rows.filter(row => {
        if (status && text(row.verify_status) !== status) return false;
        if (rubric && text(row.related_rubric) !== rubric) return false;
        if (keyword) {
          const bag = [
            text(row.evidence_id),
            text(row.file_name),
            text(row.evidence_type),
            text(row.verify_result),
            text(row.verify_suggestion),
          ].join(" ").toLowerCase();
          if (!bag.includes(keyword)) return false;
        }
        return true;
      });
    }

    function renderEvidenceManager() {
      const stats = state.evidenceSnapshot.stats || { total: 0, status: {} };
      const statusMap = (stats.status && typeof stats.status === "object") ? stats.status : {};
      const validCount = Number(statusMap["有效"] || 0);
      const pendingCount = Number(statusMap["待补充"] || 0) + Number(statusMap["无效"] || 0) + Number(statusMap["待校验"] || 0);
      $("evStatTotal").textContent = String(Number(stats.total || 0));
      $("evStatValid").textContent = String(validCount);
      $("evStatRisk").textContent = String(pendingCount);

      const rows = evidenceRowsFiltered();
      if (!rows.length) {
        $("evidenceTable").innerHTML = `<div class="muted">当前筛选条件下暂无证据</div>`;
        return;
      }
      $("evidenceTable").innerHTML = `
        <table class="table">
          <thead><tr><th>ID</th><th>类型/维度</th><th>状态</th><th>校验说明</th><th>文件</th><th>操作</th></tr></thead>
          <tbody>
            ${rows.map(r => `<tr>
              <td>${escapeHtml(text(r.evidence_id))}</td>
              <td>${escapeHtml(text(r.evidence_type))}<br/><span class="muted">${escapeHtml(text(r.related_rubric))}</span></td>
              <td>${escapeHtml(text(r.verify_status))}</td>
              <td>${escapeHtml(text(r.verify_result || "-"))}<br/><span class="muted">${escapeHtml(text(r.verify_suggestion || ""))}</span></td>
              <td>${escapeHtml(text(r.file_name || "-"))}</td>
              <td>
                <button class="evidence-action-btn" data-action="reverify" data-eid="${escapeHtml(text(r.evidence_id))}">重验</button>
                <button class="evidence-action-btn" data-action="delete" data-eid="${escapeHtml(text(r.evidence_id))}">删除</button>
              </td>
            </tr>`).join("")}
          </tbody>
        </table>
      `;
    }

    function renderRightPanels() {
      const record = state.activeRecord;
      if (!record) {
        clearBoardPanels();
        renderBoardState();
        return;
      }
      if (state.workspaceMode === "browse" && !state.projectAccessGranted) {
        clearBoardPanels();
        renderBoardState();
        return;
      }
      const artifact = record ? (record.artifact_info || {}) : {};
      const output = record ? (record.system_output || {}) : {};
      const issues = Array.isArray(output.consistency_issues) ? output.consistency_issues : [];
      const topIssuesRaw = Array.isArray(output.consistency_issues_top3) ? output.consistency_issues_top3 : [];
      const allIssuesDisplay = prepareIssuesForDisplay(issues, { includeFallbackNoise: false, limit: Number.POSITIVE_INFINITY });
      const topIssues = prepareIssuesForDisplay(topIssuesRaw.length ? topIssuesRaw : issues, { includeFallbackNoise: false, limit: 3 });
      const displayIssueRows = dedupeIssueRowsByRule([...(topIssues || []), ...(allIssuesDisplay || [])], Number.POSITIVE_INFINITY);
      const score = (output.initial_score || {}).weighted_total_100 || 0;
      const scoreSnapshot = output.initial_score || {};
      const dimDetails = Array.isArray(scoreSnapshot.dimension_details) ? scoreSnapshot.dimension_details : [];
      const runtimeStatus = (record.runtime_status && typeof record.runtime_status === "object") ? record.runtime_status : {};
      const competitionName = normalizeCompetitionLabel(
        scoreSnapshot.competition_name || artifact.competition_name || artifact.competition_template || "-",
        artifact.competition_template || scoreSnapshot.competition_template || ""
      );
      if (artifact.competition_template) {
        renderCompetitionTemplateOptions(text(artifact.competition_template));
      }
      renderEvidenceRubricOptions();

      renderMaterialFile(record);
      renderProjectBaseInfo(record);
      renderEvidenceTable("materialEvidence", record ? (record.evidence_relation || []) : []);

      $("scoreTotal").textContent = String(score || 0);
      $("issueCount").textContent = String(displayIssueRows.length);
      $("currentCompetition").textContent = `当前赛事口径：${competitionName}`;
      $("analysisRuntimeStatus").innerHTML = renderAnalysisRuntimeStatus(runtimeStatus);
      const nextStep = text(output.next_step_advice || output.coach_response || "暂无");
      const adviceSections = parseAdviceSections(nextStep);
      $("plan24Text").innerHTML = renderRichAnalysisPanel(build24hPlan(record, adviceSections.plan24, adviceSections.next), "plan", "暂无24小时执行计划。");
      $("nextStepMain").innerHTML = renderRichAnalysisPanel(buildGroundedNextSummary(record, adviceSections.next), "advice", "暂无下一步建议。");
      $("plan72Text").innerHTML = renderRichAnalysisPanel(build72hPlan(record, adviceSections.plan), "plan", "暂无72小时执行计划。");
      $("evidenceHintText").innerHTML = renderRichAnalysisPanel(buildEvidenceChecklist(record, adviceSections.evidence), "evidence", "暂无建议提供证据。");
      $("riskText").innerHTML = renderRichAnalysisPanel(buildRiskReminder(record, adviceSections.risk), "risk", "暂无风险提醒。");
      renderReasoningBoard(record);
      const teacherFeedback = (record.teacher_feedback && typeof record.teacher_feedback === "object") ? record.teacher_feedback : {};
      const teacherDimScores = (teacherFeedback.dimension_scores && typeof teacherFeedback.dimension_scores === "object") ? teacherFeedback.dimension_scores : {};
      const feedbackContent = text(teacherFeedback.feedback_content || "").trim();
      if (!feedbackContent) {
        $("teacherFeedbackPanel").innerHTML = `<p>暂无教师反馈</p>`;
      } else {
        const dimLine = getDimensionNames(record).map(name => `${name} ${Number(teacherDimScores[name] || 0).toFixed(2)}`).join(" | ");
        $("teacherFeedbackPanel").innerHTML = `
          <div class="muted">提交时间：${escapeHtml(text(teacherFeedback.feedback_time || "-"))}</div>
          <div class="muted">调整后总分：${escapeHtml(text(teacherFeedback.final_score || teacherFeedback.adjusted_total_100 || "-"))}</div>
          <div class="muted">维度分：${escapeHtml(dimLine)}</div>
          <div style="margin-top:6px;">${renderMarkdown(feedbackContent)}</div>
        `;
      }
      $("issueList").innerHTML = renderIssueListHtml(topIssues, displayIssueRows);

      const compareSel = $("compareVersionSelect");
      const candidates = state.versions.filter(r => Number((r.artifact_info || {}).version || 0) !== Number(state.activeVersion));
      compareSel.innerHTML = `<option value="">不对比</option>` + candidates.map(r => {
        const v = Number((r.artifact_info || {}).version || 0);
        return `<option value="${v}">V${v}</option>`;
      }).join("");
      renderRadarChart(getScoreMap(record), null, getDimensionReasonMap(record), {}, getDimensionDetailMap(record), {});
      $("compareVerLabel").textContent = "-";
      $("compareSummary").textContent = "暂无可对比版本";
      renderEvidenceManager();
    }

    function switchTab(tab) {
      const tabs = getAvailableTabs();
      if (!tabs.includes(tab)) return;
      state.currentTab = tab;
      state.moreTabsOpen = false;
      document.querySelectorAll("#tabsBar .tab-btn[data-tab]").forEach(btn => btn.classList.toggle("active", btn.dataset.tab === tab));
      renderWorkspaceFrame();
      if ((tab === "analysis" || tab === "reasoning") && state.activeRecord && (state.workspaceMode !== "browse" || state.projectAccessGranted)) {
        renderRightPanels();
      }
    }

    function sleep(ms) {
      return new Promise(resolve => window.setTimeout(resolve, ms));
    }

    async function pollSubmitTask(taskId) {
      const maxRounds = 7200;
      for (let i = 0; i < maxRounds; i++) {
        const res = await api(`/submit_task/${encodeURIComponent(taskId)}`, "GET");
        if (res.code !== 200) {
          throw new Error(text(res.msg) || "任务查询失败");
        }
        const task = res.data || {};
        const status = text(task.status || "");
        const progress = text(task.progress || "");
        if (status === "done") {
          return task.result || {};
        }
        if (status === "failed") {
          const nestedMsg = text(((task.result || {}).msg) || "");
          throw new Error(text(task.error || nestedMsg || "任务执行失败"));
        }
        setStatus("submitStatus", `分析中... ${progress || "后台执行中"}`);
        await sleep(1000);
      }
      throw new Error("分析任务超时，请稍后重试");
    }

    async function onSubmitProject() {
      const fd = new FormData();
      fd.append("student_name", $("studentName").value.trim());
      fd.append("student_class", $("studentClass").value.trim());
      fd.append("student_id", $("studentId").value.trim());
      fd.append("project_name", $("projectName").value.trim());
      fd.append("artifact_type", $("artifactType").value);
      fd.append("competition_template", $("competitionTemplate").value || "innovation_entrepreneurship");
      if (state.activeProjectId) fd.append("project_id", state.activeProjectId);
      fd.append("manual_text", $("manualText").value || "");
      if ($("artifactFile").files[0]) fd.append("file", $("artifactFile").files[0]);
      setStatus("submitStatus", "提交中，创建分析任务...");
      try {
        const createRes = await api("/submit_artifact_web_async", "POST", fd, true);
        if (createRes.code !== 200) {
          setStatus("submitStatus", text(createRes.msg) || "提交失败", "error");
          return;
        }
        const taskId = text(((createRes.data || {}).task_id) || "");
        if (!taskId) {
          setStatus("submitStatus", "提交失败：任务ID为空", "error");
          return;
        }
        setStatus("submitStatus", `任务已创建（${taskId}），后台分析中...`);
        const finalRes = await pollSubmitTask(taskId);
        if (finalRes.code !== 200) {
          setStatus("submitStatus", text(finalRes.msg) || "提交失败", "error");
          return;
        }
        const data = finalRes.data || {};
        state.activeProjectId = text(data.project_id || "");
        state.activeVersion = Number(data.version || 0);
        setStatus("submitStatus", `提交成功：${state.activeProjectId} / V${state.activeVersion}`, "ok");
        await loadProjects();
        switchWorkspaceMode("browse", { preserveSelection: true, preferredTab: "analysis" });
      } catch (e) {
        setStatus("submitStatus", e.message || "提交失败", "error");
      }
    }

    async function onUploadEvidence() {
      if (!state.activeProjectId || !state.activeVersion) {
        setStatus("evidenceStatus", "请先选择项目版本", "error");
        return;
      }
      if (!state.projectAccessGranted) {
        setStatus("evidenceStatus", "你不是当前项目团队成员，无法上传证据", "error");
        return;
      }
      const file = $("evFile").files[0];
      if (!file) {
        setStatus("evidenceStatus", "请选择证据文件", "error");
        return;
      }
      const fd = new FormData();
      fd.append("evidence_type", $("evType").value);
      fd.append("related_concept", $("evConcept").value.trim() || "市场需求");
      fd.append("related_rubric", $("evRubric").value);
      fd.append("version", String(state.activeVersion));
      fd.append("file", file);
      setStatus("evidenceStatus", "上传中...");
      const res = await api(`/upload_evidence/${encodeURIComponent(state.activeProjectId)}`, "POST", fd, true);
      if (res.code !== 200) {
        setStatus("evidenceStatus", text(res.msg) || "上传失败", "error");
        return;
      }
      setStatus("evidenceStatus", "上传成功", "ok");
      await loadVersions();
    }

    async function onDeleteEvidence() {
      if (!state.activeProjectId || !state.activeVersion) {
        setStatus("evidenceStatus", "请先选择项目版本", "error");
        return;
      }
      if (!state.projectAccessGranted) {
        setStatus("evidenceStatus", "你不是当前项目团队成员，无法管理证据", "error");
        return;
      }
      const evidenceId = $("evDeleteId").value.trim();
      if (!evidenceId) {
        setStatus("evidenceStatus", "请输入证据ID", "error");
        return;
      }
      await deleteEvidenceById(evidenceId);
    }

    async function deleteEvidenceById(evidenceId) {
      const res = await api("/delete_evidence", "POST", {
        project_id: state.activeProjectId,
        version: state.activeVersion,
        evidence_id: text(evidenceId).trim()
      });
      if (res.code !== 200) {
        setStatus("evidenceStatus", text(res.msg) || "删除失败", "error");
        return;
      }
      setStatus("evidenceStatus", "删除成功", "ok");
      await loadVersions();
    }

    async function onReverifyEvidence(evidenceId = "") {
      if (!state.activeProjectId || !state.activeVersion) {
        setStatus("evidenceStatus", "请先选择项目版本", "error");
        return;
      }
      if (!state.projectAccessGranted) {
        setStatus("evidenceStatus", "你不是当前项目团队成员，无法重验证据", "error");
        return;
      }
      const body = {
        project_id: state.activeProjectId,
        version: state.activeVersion,
      };
      if (text(evidenceId).trim()) body.evidence_id = text(evidenceId).trim();
      setStatus("evidenceStatus", text(evidenceId).trim() ? "重验单条证据中..." : "重验全部证据中...");
      const res = await api("/evidence/reverify", "POST", body);
      if (res.code !== 200) {
        setStatus("evidenceStatus", text(res.msg) || "重验失败", "error");
        return;
      }
      setStatus("evidenceStatus", `重验完成：${text(((res.data || {}).updated) || 0)} 条`, "ok");
      await loadVersions();
    }

    async function onRefreshEvidence() {
      if (!state.activeProjectId || !state.activeVersion) {
        setStatus("evidenceStatus", "请先选择项目版本", "error");
        return;
      }
      if (!state.projectAccessGranted) {
        setStatus("evidenceStatus", "你不是当前项目团队成员，无法查看证据列表", "error");
        return;
      }
      await refreshEvidenceSnapshot();
      renderEvidenceManager();
      setStatus("evidenceStatus", "证据列表已刷新", "ok");
    }

    async function onDeleteVersion() {
      if (!state.activeProjectId || !state.activeVersion) {
        setStatus("manageStatus", "请先选择项目版本", "error");
        return;
      }
      if (!isCurrentUserTeamLeader(state.currentTeamInfo)) {
        setStatus("manageStatus", "仅负责人可管理项目数据", "error");
        return;
      }
      const yes = window.confirm(`确认删除 ${state.activeProjectId} 的 V${state.activeVersion} 吗？`);
      if (!yes) return;
      setStatus("manageStatus", "删除版本中...");
      const res = await api("/project/delete_version", "POST", {
        project_id: state.activeProjectId,
        version: state.activeVersion
      });
      if (res.code !== 200) {
        setStatus("manageStatus", text(res.msg) || "删除失败", "error");
        return;
      }
      setStatus("manageStatus", "版本删除成功", "ok");
      await loadProjects();
      switchWorkspaceMode("browse");
    }

    async function onDeleteProject() {
      if (!state.activeProjectId) {
        setStatus("manageStatus", "请先选择项目", "error");
        return;
      }
      if (!isCurrentUserTeamLeader(state.currentTeamInfo)) {
        setStatus("manageStatus", "仅负责人可管理项目数据", "error");
        return;
      }
      const yes = window.confirm(`确认删除项目 ${state.activeProjectId} 的全部版本吗？`);
      if (!yes) return;
      setStatus("manageStatus", "删除项目中...");
      const res = await api("/project/delete", "POST", {
        project_id: state.activeProjectId
      });
      if (res.code !== 200) {
        setStatus("manageStatus", text(res.msg) || "删除失败", "error");
        return;
      }
      state.activeProjectId = "";
      state.activeVersion = 0;
      setStatus("manageStatus", "项目删除成功", "ok");
      await loadProjects();
      switchWorkspaceMode("browse");
    }

    async function onClearAllProjects() {
      if (!isCurrentUserTeamLeader(state.currentTeamInfo)) {
        setStatus("manageStatus", "仅负责人可管理项目数据", "error");
        return;
      }
      const confirmText = $("manageClearConfirm").value.trim();
      if (confirmText !== "DELETE_ALL") {
        setStatus("manageStatus", "请输入 DELETE_ALL 作为确认口令", "error");
        return;
      }
      const yes = window.confirm("确认一键删除全部项目数据吗？此操作不可恢复。");
      if (!yes) return;
      setStatus("manageStatus", "正在清空...");
      const res = await api("/projects/clear_all", "POST", { confirm: confirmText });
      if (res.code !== 200) {
        setStatus("manageStatus", text(res.msg) || "清空失败", "error");
        return;
      }
      state.activeProjectId = "";
      state.activeVersion = 0;
      $("manageClearConfirm").value = "";
      setStatus("manageStatus", "已清空全部项目数据", "ok");
      await loadProjects();
      switchWorkspaceMode("browse");
    }

    async function onExport() {
      if (!state.activeProjectId || !state.activeVersion) {
        setStatus("exportStatus", "请先选择项目版本", "error");
        return;
      }
      if (!state.projectAccessGranted) {
        setStatus("exportStatus", "你不是当前项目团队成员，无法导出当前版本", "error");
        return;
      }
      setStatus("exportStatus", "导出中...");
      const res = await api(`/export_project/${encodeURIComponent(state.activeProjectId)}`, "POST", { version: state.activeVersion });
      if (res.code !== 200) {
        setStatus("exportStatus", text(res.msg) || "导出失败", "error");
        return;
      }
      const path = text((res.data || {}).zip_path || "");
      setStatus("exportStatus", `导出完成：${path}`, "ok");
    }

    function bindEvents() {
      document.querySelectorAll(".agent-btn").forEach(btn => btn.addEventListener("click", () => switchAgent(btn.dataset.agent)));
      document.querySelectorAll("#tabsBar .tab-btn[data-tab]").forEach(btn => btn.addEventListener("click", () => switchTab(btn.dataset.tab)));
      document.querySelectorAll("[data-layout-mode]").forEach(btn => {
        btn.addEventListener("click", () => setWorkspaceLayoutMode(btn.dataset.layoutMode || "split"));
      });
      $("workspaceDivider").addEventListener("pointerdown", beginWorkspaceLayoutResize);
      $("workspaceDivider").addEventListener("dblclick", () => {
        if (getEffectiveWorkspaceLayoutMode() !== "split") return;
        setWorkspaceSplitRatio(DEFAULT_WORKSPACE_SPLIT_RATIO);
      });
      window.addEventListener("resize", () => renderWorkspaceLayout());
      $("moreTabsToggle").addEventListener("click", (event) => {
        event.preventDefault();
        event.stopPropagation();
        const tabs = SECONDARY_BROWSE_TABS.filter(tab => getAvailableTabs().includes(tab));
        if (!tabs.length) return;
        state.moreTabsOpen = !state.moreTabsOpen;
        renderMoreTabs(tabs, true);
      });
      document.addEventListener("click", (event) => {
        const wrap = $("moreTabsWrap");
        if (!wrap || wrap.classList.contains("hidden")) return;
        if (wrap.contains(event.target)) return;
        if (!state.moreTabsOpen) return;
        closeMoreTabsMenu();
      });
      $("enterWorkspaceBtn").addEventListener("click", () => { onEnterWorkspace().catch(() => {}); });
      $("agentWorkbench").addEventListener("click", (e) => {
        const toggleBtn = e.target.closest("[data-workbench-toggle]");
        if (toggleBtn) {
          setAgentWorkbenchExpanded(state.agent, toggleBtn.dataset.workbenchToggle === "expand");
          return;
        }
        const workflowBtn = e.target.closest("[data-workflow]");
        if (workflowBtn) {
          setAgentWorkflow(state.agent, workflowBtn.dataset.workflow || "");
          return;
        }
        const quickBtn = e.target.closest("[data-quick-index]");
        if (quickBtn) {
          applyAgentQuickAction(quickBtn.dataset.quickIndex || "");
        }
      });
      $("worklogToggleBtn").addEventListener("click", () => {
        setConversationDrawerOpen(!state.conversationDrawerOpen);
      });
      $("worklogBackBtn").addEventListener("click", () => {
        if (state.conversationDrawerView === "detail") {
          showConversationDrawerVisits(state.conversationDrawerProjectKey);
          return;
        }
        showConversationDrawerProjects();
      });
      $("worklogCloseBtn").addEventListener("click", () => {
        setConversationDrawerOpen(false);
      });
      $("worklogFilterBar").addEventListener("click", (e) => {
        const filterBtn = e.target.closest("[data-worklog-filter]");
        if (!filterBtn) return;
        setConversationDrawerFilter(filterBtn.dataset.worklogFilter || "all");
      });
      $("worklogList").addEventListener("click", (e) => {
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
        const traceToggleBtn = e.target.closest("[data-worklog-trace-toggle]");
        if (traceToggleBtn) {
          const expanded = text(traceToggleBtn.getAttribute("aria-expanded") || "").trim() === "true";
          setConversationTraceExpanded(traceToggleBtn.dataset.worklogAgent || "", traceToggleBtn.dataset.worklogTraceToggle || "", !expanded);
          return;
        }
        const graphOpenBtn = e.target.closest("[data-worklog-graph-open]");
        if (graphOpenBtn) {
          openWorklogGraphModal(graphOpenBtn.dataset.worklogAgent || "", graphOpenBtn.dataset.worklogGraphOpen || "");
          return;
        }
        if (e.target.closest("[data-worklog-trace-panel]")) return;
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
      $("worklogList").addEventListener("keydown", (e) => {
        if (e.key !== "Enter" && e.key !== " ") return;
        if (e.target.closest("[data-worklog-remove-group]")) return;
        if (e.target.closest("[data-worklog-remove-visit]")) return;
        if (e.target.closest("[data-worklog-remove]")) return;
        if (e.target.closest("[data-worklog-trace-toggle]")) return;
        if (e.target.closest("[data-worklog-graph-open]")) return;
        if (e.target.closest("[data-worklog-trace-panel]")) return;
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
      $("worklogGraphModalCloseBtn").addEventListener("click", closeWorklogGraphModal);
      $("worklogGraphModal").addEventListener("click", (e) => {
        if (e.target === $("worklogGraphModal")) {
          closeWorklogGraphModal();
        }
      });
      $("chatBox").addEventListener("click", (e) => {
        const actionBtn = e.target.closest("[data-chat-action]");
        if (actionBtn) {
          if (applyAssistantSupportAction(actionBtn)) return;
        }
        const toggle = e.target.closest("[data-trace-toggle]");
        if (!toggle) return;
        const rowId = text(toggle.dataset.traceToggle || "").trim();
        if (!rowId) return;
        const rows = Array.isArray(state.histories[state.agent]) ? state.histories[state.agent] : [];
        const found = rows.find(row => text((row || {}).id || "").trim() === rowId);
        if (!found || !found.trace) return;
        found.trace.expanded = !Boolean(found.trace.expanded);
        renderChat();
      });
      bindJudgeTimerDrag();
      $("judgeTimerToggleBtn").addEventListener("click", () => toggleJudgeTimer());
      $("judgeTimerApplyBtn").addEventListener("click", () => applyJudgeTimerDuration());
      $("judgeTimerResetBtn").addEventListener("click", () => resetJudgeTimer());
      $("judgeTimerMinutesInput").addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          applyJudgeTimerDuration();
        }
      });
      $("entryStudentId").addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          onEnterWorkspace().catch(() => {});
        }
      });
      document.querySelectorAll(".mode-card").forEach(btn => btn.addEventListener("click", () => switchWorkspaceMode(btn.dataset.mode)));
      $("backToModeBtn").addEventListener("click", () => switchWorkspaceMode(""));

      $("projectSelect").addEventListener("change", async (e) => {
        state.activeProjectId = e.target.value;
        state.activeVersion = 0;
        state.currentTab = "";
        await loadVersions();
        syncConversationScopeForAllAgents();
        if (state.workspaceMode === "browse" && state.projectAccessGranted) {
          switchTab("material");
        }
      });
      $("versionSelect").addEventListener("change", async () => {
        state.activeVersion = Number($("versionSelect").value || 0);
        syncActiveRecord();
        await refreshEvidenceSnapshot();
        await refreshCurrentTeamInfo();
        renderBoardState();
        renderTimeline();
        renderRightPanels();
        syncConversationScopeForAllAgents();
        if (state.workspaceMode === "browse" && state.activeProjectId && state.activeVersion && state.projectAccessGranted) {
          switchTab("material");
        }
      });
      $("compareVersionSelect").addEventListener("change", () => {
        const compareVer = Number($("compareVersionSelect").value || 0);
        if (!compareVer || !state.activeRecord) {
          $("compareVerLabel").textContent = "-";
          $("compareSummary").textContent = "暂无可对比版本";
          renderRadarChart(getScoreMap(state.activeRecord), null, getDimensionReasonMap(state.activeRecord), {}, getDimensionDetailMap(state.activeRecord), {});
          return;
        }
        const compare = state.versions.find(r => Number((r.artifact_info || {}).version || 0) === compareVer);
        if (!compare) return;
        const scoreA = Number(((state.activeRecord.system_output || {}).initial_score || {}).weighted_total_100 || 0);
        const scoreB = Number(((compare.system_output || {}).initial_score || {}).weighted_total_100 || 0);
        const issuesA = Array.isArray((state.activeRecord.system_output || {}).consistency_issues) ? (state.activeRecord.system_output || {}).consistency_issues : [];
        const issuesB = Array.isArray((compare.system_output || {}).consistency_issues) ? (compare.system_output || {}).consistency_issues : [];
        const deltaScore = (scoreA - scoreB).toFixed(2);
        const deltaIssue = issuesA.length - issuesB.length;
        $("compareVerLabel").textContent = `V${compareVer}`;
        $("compareSummary").textContent = `总分变化 ${deltaScore >= 0 ? "+" : ""}${deltaScore}；问题数变化 ${deltaIssue >= 0 ? "+" : ""}${deltaIssue}`;
        renderRadarChart(
          getScoreMap(state.activeRecord),
          getScoreMap(compare),
          getDimensionReasonMap(state.activeRecord),
          getDimensionReasonMap(compare),
          getDimensionDetailMap(state.activeRecord),
          getDimensionDetailMap(compare)
        );
      });

      $("sendBtn").addEventListener("click", async () => {
        const q = $("chatInput").value.trim();
        if (!q) return;
        $("chatInput").value = "";
        setStatus("leftStatus", "生成中...");
        try {
          await ask(q);
        } catch (e) {
          setStatus("leftStatus", e.message || "请求失败", "error");
        }
      });
      $("chatInput").addEventListener("keydown", (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key === "Enter") $("sendBtn").click();
      });
      $("clearChatBtn").addEventListener("click", () => {
        beginFreshConversation(state.agent, { render: true });
        if (getEffectiveWorkspaceLayoutMode() === "right-focus") {
          setWorkspaceLayoutMode("split");
        }
        setStatus("leftStatus", "已开始新对话", "ok");
        if (state.agent === "judge") resetJudgeTimer();
      });
      $("worklogNewChatBtn").addEventListener("click", () => {
        beginFreshConversation(state.agent, { render: true });
        if (getEffectiveWorkspaceLayoutMode() === "right-focus") {
          setWorkspaceLayoutMode("split");
        }
        if (state.agent === "judge") resetJudgeTimer();
        setConversationDrawerOpen(false);
        setStatus("leftStatus", "已开始新对话", "ok");
      });
      $("restartJudgeBtn").addEventListener("click", async () => {
        if (state.agent !== "judge") return;
        const q = "再次开始提问";
        $("chatInput").value = "";
        setStatus("leftStatus", "生成中...");
        try {
          await ask(q);
        } catch (e) {
          setStatus("leftStatus", e.message || "请求失败", "error");
        }
      });

      $("submitProjectBtn").addEventListener("click", onSubmitProject);
      $("manageDeleteVersionBtn").addEventListener("click", onDeleteVersion);
      $("manageDeleteProjectBtn").addEventListener("click", onDeleteProject);
      $("manageClearAllBtn").addEventListener("click", onClearAllProjects);
      $("evUploadBtn").addEventListener("click", onUploadEvidence);
      $("evReverifyBtn").addEventListener("click", () => onReverifyEvidence(""));
      $("evRefreshBtn").addEventListener("click", onRefreshEvidence);
      $("evDeleteBtn").addEventListener("click", onDeleteEvidence);
      $("evFilterStatus").addEventListener("change", renderEvidenceManager);
      $("evFilterRubric").addEventListener("change", renderEvidenceManager);
      $("evFilterKeyword").addEventListener("input", renderEvidenceManager);
      $("evidenceTable").addEventListener("click", async (evt) => {
        const target = evt.target;
        if (!(target instanceof HTMLElement)) return;
        const action = text(target.dataset.action || "").trim();
        const evidenceId = text(target.dataset.eid || "").trim();
        if (!action || !evidenceId) return;
        if (action === "delete") {
          const yes = window.confirm(`确认删除证据 ${evidenceId} 吗？`);
          if (!yes) return;
          await deleteEvidenceById(evidenceId);
          return;
        }
        if (action === "reverify") {
          await onReverifyEvidence(evidenceId);
        }
      });
      $("exportBtn").addEventListener("click", onExport);

      // 团队管理按钮事件
      $("createTeamBtn").addEventListener("click", onCreateTeam);
      $("addTeamMemberBtn").addEventListener("click", onAddTeamMember);
      $("sendChatBtn").addEventListener("click", onSendTeamChat);
      $("chatMsg").addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey) {
          e.preventDefault();
          onSendTeamChat().catch(() => {});
        }
      });
      $("notificationCloseBtn").addEventListener("click", closeNotificationModal);
      $("studentId").addEventListener("change", () => { checkStudentNotifications().catch(() => {}); });
      $("teamId").addEventListener("change", () => { refreshCurrentTeamInfo().catch(() => {}); });
      const handleTeamMemberAction = async (evt) => {
        const target = evt.target;
        if (!(target instanceof HTMLElement)) return;
        if (text(target.dataset.action || "").trim() !== "remove-team-member") return;
        const memberId = text(target.dataset.studentId || "").trim();
        if (!memberId) return;
        await onRemoveTeamMember(memberId);
      };
      $("teamManageSummary").addEventListener("click", handleTeamMemberAction);
      $("teamMembers").addEventListener("click", handleTeamMemberAction);
    }

    let currentTeamId = "";

    async function onCreateTeam() {
      const teamId = $("teamId").value.trim();
      const teamName = $("teamName").value.trim();
      const studentId = resolveCurrentStudentId();
      if (!teamId || !teamName) {
        setStatus("teamStatus", "请输入团队ID和名称", "error");
        return;
      }
      if (!studentId) {
        setStatus("teamStatus", "请先填写学号", "error");
        return;
      }
      setStatus("teamStatus", "创建中...");
      const res = await api("/team/create", "POST", { 
        team_id: teamId, 
        team_name: teamName, 
        members: [studentId], 
        roles: { [studentId]: "创建者" },
        project_ids: state.activeProjectId ? [state.activeProjectId] : [],
        created_at: new Date().toISOString()
      });
      if (res.code === 200) {
        currentTeamId = teamId;
        setStatus("teamStatus", "团队创建成功", "ok");
        await refreshCurrentTeamInfo();
      } else {
        setStatus("teamStatus", res.msg || "创建失败", "error");
      }
    }

    async function onAddTeamMember() {
      const teamId = $("teamId").value.trim();
      const memberId = $("teamMemberId").value.trim();
      if (!teamId || !memberId) {
        setStatus("teamStatus", "请输入团队ID和成员学号", "error");
        return;
      }
      if (!isCurrentUserTeamLeader(state.currentTeamInfo)) {
        setStatus("teamStatus", "请先以负责人身份创建团队后再添加成员", "error");
        return;
      }
      setStatus("teamStatus", "加入中...");
      const res = await api("/team/join", "POST", { team_id: teamId, student_id: memberId });
      if (res.code === 200) {
        if (state.activeProjectId) {
          await api("/team/link_project", "POST", { team_id: teamId, project_id: state.activeProjectId });
        }
        currentTeamId = teamId;
        $("teamMemberId").value = "";
        setStatus("teamStatus", "成员添加成功", "ok");
        await refreshCurrentTeamInfo();
      } else {
        setStatus("teamStatus", res.msg || "成员添加失败", "error");
      }
    }

    async function onOpenTeamPanel() {
      await refreshCurrentTeamInfo();
      switchTab("team");
    }

    async function loadTeamMessages() {
      const projectId = text(state.activeProjectId || "").trim();
      if (!currentTeamId || !projectId) {
        $("teamChat").innerHTML = "<div class='muted'>请先选择项目版本</div>";
        return;
      }
      const res = await api(`/team/messages/${currentTeamId}`, "GET", { project_id: projectId });
      if (res.code === 200 && res.data && Array.isArray(res.data)) {
        const members = normalizeTeamMembers(state.currentTeamInfo || {});
        const nameMap = {};
        members.forEach(member => {
          nameMap[member.student_id] = member.name;
        });
        $("teamChat").innerHTML = res.data.map(m => 
          `<div style="margin:6px 0;"><b>${escapeHtml(nameMap[text(m.student_id || "")] || m.student_id || "")}:</b> ${escapeHtml(m.content || "")}</div>`
        ).join("");
        $("teamChat").scrollTop = $("teamChat").scrollHeight;
      } else {
        $("teamChat").innerHTML = "<div class='muted'>暂无消息</div>";
      }
    }

    async function onRemoveTeamMember(memberId) {
      const team = state.currentTeamInfo || null;
      const teamId = text(currentTeamId || (team && team.team_id) || $("teamId").value || "").trim();
      const currentStudentId = resolveCurrentStudentId();
      if (!teamId) {
        setStatus("teamStatus", "请先选择或创建团队", "error");
        return;
      }
      if (!isCurrentUserTeamLeader(team)) {
        setStatus("teamStatus", "仅团队负责人可移除成员", "error");
        return;
      }
      if (!memberId || memberId === currentStudentId) {
        setStatus("teamStatus", "不能移除当前负责人本人", "error");
        return;
      }
      const yes = window.confirm(`确认将成员 ${memberId} 移出当前团队吗？`);
      if (!yes) return;
      setStatus("teamStatus", "成员移除中...");
      const res = await api("/team/remove_member", "POST", { team_id: teamId, student_id: memberId });
      if (res.code === 200) {
        setStatus("teamStatus", `成员 ${memberId} 已移除`, "ok");
        await refreshCurrentTeamInfo();
      } else {
        setStatus("teamStatus", text(res.msg) || "成员移除失败", "error");
      }
    }

    async function onSendTeamChat() {
      const content = $("chatMsg").value.trim();
      const studentId = resolveCurrentStudentId();
      if (!content) {
        setStatus("teamChatStatus", "请输入消息内容", "error");
        return;
      }
      if (!studentId) {
        setStatus("teamChatStatus", "请先填写学号", "error");
        return;
      }
      const projectId = text(state.activeProjectId || "").trim();
      if (!projectId) {
        setStatus("teamChatStatus", "请先选择当前项目版本", "error");
        return;
      }
      if (!currentTeamId) {
        await refreshCurrentTeamInfo();
      }
      const teamId = text(currentTeamId || $("teamId").value || ((state.currentTeamInfo || {}).team_id) || "").trim();
      if (!teamId) {
        setStatus("teamChatStatus", "当前未关联团队，无法发送消息", "error");
        return;
      }
      setStatus("teamChatStatus", "发送中...");
      const res = await api("/team/send_message", "POST", { team_id: teamId, student_id: studentId, project_id: projectId, content });
      if (res.code === 200) {
        $("chatMsg").value = "";
        setStatus("teamChatStatus", "消息发送成功", "ok");
        await refreshCurrentTeamInfo();
      } else {
        setStatus("teamChatStatus", text(res.msg) || "消息发送失败", "error");
      }
    }

    async function bootstrap() {
      await loadRubricConfig();
      bindEvents();
      state.layoutMode = loadWorkspaceLayoutMode();
      state.splitRatio = loadWorkspaceSplitRatio();
      renderWorkspaceLayout();
      switchAgent("learning");
      clearBoardPanels();
      renderBoardState();
      renderWorkspaceFrame();
      renderChat();
      await restoreStudentEntryIfPossible();
      window.setInterval(() => { checkStudentNotifications().catch(() => {}); }, 30000);
      window.setInterval(() => {
        if (state.userReady && (state.activeProjectId || text($("teamId").value || "").trim())) {
          refreshCurrentTeamInfo().catch(() => {});
        }
      }, 15000);
    }

    bootstrap();
  