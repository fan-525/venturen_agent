/**
 * 知识图谱功能增强模块
 * 为管理端添加：图谱诊断报告 + 知识节点搜索
 */

(function() {
    'use strict';
    
    // 状态管理
    let kgDiagnosisReport = null;
    let kgSearchResults = null;
    
    // 等待DOM加载完成
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initKgEnhance);
    } else {
        setTimeout(initKgEnhance, 100);
    }
    
    function initKgEnhance() {
        // 检查是否在图谱视图页面
        const kgPanel = document.getElementById('view-kg');
        if (!kgPanel) return;
        
        // 添加CSS样式
        injectStyles();
        
        // 添加诊断和搜索模态框
        injectDiagnosisModal();
        injectSearchModal();
        
        console.log('知识图谱增强模块已加载');
    }
    
    // 注入CSS样式
    function injectStyles() {
        const style = document.createElement('style');
        style.textContent = `
            .kg-enhance-modal {
                position: fixed;
                inset: 0;
                z-index: 200;
                background: rgba(15, 23, 42, 0.6);
                display: flex;
                align-items: center;
                justify-content: center;
                padding: 20px;
            }
            .kg-enhance-modal.hidden {
                display: none;
            }
            .kg-enhance-shell {
                background: #fff;
                border-radius: 20px;
                width: min(900px, 100%);
                max-height: 90vh;
                display: flex;
                flex-direction: column;
                overflow: hidden;
                box-shadow: 0 20px 40px rgba(15, 23, 42, 0.2);
            }
            .kg-enhance-head {
                padding: 16px 20px;
                border-bottom: 1px solid #edf2f7;
                display: flex;
                align-items: center;
                justify-content: space-between;
                background: linear-gradient(135deg, #f8fafc 0%, #f1f5f9 100%);
            }
            .kg-enhance-head h2 {
                margin: 0;
                font-size: 18px;
                color: #10233c;
            }
            .kg-enhance-close {
                background: none;
                border: none;
                font-size: 24px;
                cursor: pointer;
                color: #64748b;
                padding: 4px 8px;
            }
            .kg-enhance-close:hover {
                color: #10233c;
            }
            .kg-enhance-body {
                padding: 20px;
                overflow: auto;
                flex: 1;
            }
            .kg-enhance-section {
                margin-bottom: 20px;
            }
            .kg-enhance-section h3 {
                font-size: 14px;
                color: #10233c;
                margin: 0 0 10px 0;
                padding-bottom: 8px;
                border-bottom: 2px solid #e2e8f0;
            }
            .kg-score-badge {
                display: inline-flex;
                align-items: center;
                justify-content: center;
                width: 80px;
                height: 80px;
                border-radius: 50%;
                font-size: 28px;
                font-weight: 800;
                color: #fff;
                margin: 10px 0;
            }
            .kg-score-excellent { background: linear-gradient(135deg, #059669, #047857); }
            .kg-score-good { background: linear-gradient(135deg, #0891b2, #0e7490); }
            .kg-score-warning { background: linear-gradient(135deg, #d97706, #b45309); }
            .kg-score-danger { background: linear-gradient(135deg, #dc2626, #b91c1c); }
            .kg-issue-item {
                padding: 12px;
                margin: 8px 0;
                border-radius: 10px;
                border-left: 4px solid;
            }
            .kg-issue-high { background: #fef2f2; border-color: #dc2626; }
            .kg-issue-medium { background: #fffbeb; border-color: #d97706; }
            .kg-issue-low { background: #f0fdf4; border-color: #22c55e; }
            .kg-issue-item strong { display: block; margin-bottom: 4px; }
            .kg-issue-item p { margin: 4px 0 0 0; font-size: 13px; color: #64748b; }
            .kg-stat-grid {
                display: grid;
                grid-template-columns: repeat(3, 1fr);
                gap: 12px;
                margin: 10px 0;
            }
            .kg-stat-card {
                background: #f8fafc;
                border-radius: 10px;
                padding: 12px;
                text-align: center;
            }
            .kg-stat-card .value {
                font-size: 24px;
                font-weight: 700;
                color: #10233c;
            }
            .kg-stat-card .label {
                font-size: 12px;
                color: #64748b;
                margin-top: 4px;
            }
            .kg-search-bar {
                display: flex;
                gap: 10px;
                margin-bottom: 16px;
                flex-wrap: wrap;
            }
            .kg-search-bar input {
                flex: 1;
                min-width: 200px;
                padding: 10px 14px;
                border: 1px solid #cbd5e1;
                border-radius: 8px;
                font-size: 14px;
            }
            .kg-search-bar select {
                padding: 10px 12px;
                border: 1px solid #cbd5e1;
                border-radius: 8px;
                font-size: 14px;
                min-width: 120px;
            }
            .kg-search-bar button {
                padding: 10px 20px;
                background: linear-gradient(135deg, #7c3aed, #6d28d9);
                color: #fff;
                border: none;
                border-radius: 8px;
                font-weight: 600;
                cursor: pointer;
            }
            .kg-search-results {
                max-height: 400px;
                overflow: auto;
            }
            .kg-result-item {
                padding: 12px;
                margin: 8px 0;
                background: #f8fafc;
                border-radius: 10px;
                cursor: pointer;
                transition: all 0.2s;
            }
            .kg-result-item:hover {
                background: #eef2f7;
                transform: translateX(4px);
            }
            .kg-result-item strong {
                color: #10233c;
                font-size: 14px;
            }
            .kg-result-item .type-tag {
                display: inline-block;
                padding: 2px 8px;
                background: #e0e7ff;
                color: #4338ca;
                border-radius: 4px;
                font-size: 11px;
                margin-left: 8px;
            }
            .kg-result-item p {
                margin: 6px 0 0 0;
                font-size: 12px;
                color: #64748b;
            }
            .kg-action-buttons {
                display: flex;
                gap: 8px;
                margin-top: 10px;
                flex-wrap: wrap;
            }
            .kg-action-btn {
                padding: 6px 12px;
                border-radius: 6px;
                font-size: 12px;
                font-weight: 600;
                cursor: pointer;
                border: none;
            }
            .kg-action-btn.primary {
                background: #059669;
                color: #fff;
            }
            .kg-action-btn.secondary {
                background: #e2e8f0;
                color: #475569;
            }
            .kg-empty {
                text-align: center;
                padding: 40px;
                color: #64748b;
            }
            .kg-loading {
                text-align: center;
                padding: 40px;
                color: #64748b;
            }
            .kg-suggestion-item {
                padding: 10px;
                margin: 6px 0;
                background: #f0fdf4;
                border-radius: 8px;
                border-left: 3px solid #22c55e;
            }
            .kg-coverage-bar {
                margin: 8px 0;
            }
            .kg-coverage-label {
                display: flex;
                justify-content: space-between;
                font-size: 12px;
                margin-bottom: 4px;
            }
            .kg-coverage-track {
                height: 8px;
                background: #e2e8f0;
                border-radius: 4px;
                overflow: hidden;
            }
            .kg-coverage-fill {
                height: 100%;
                border-radius: 4px;
                transition: width 0.3s;
            }
        `;
        document.head.appendChild(style);
    }
    
    // 诊断模态框
    function injectDiagnosisModal() {
        const modal = document.createElement('div');
        modal.id = 'kgDiagnosisModal';
        modal.className = 'kg-enhance-modal hidden';
        modal.innerHTML = `
            <div class="kg-enhance-shell">
                <div class="kg-enhance-head">
                    <h2>📊 图谱质量诊断报告</h2>
                    <button class="kg-enhance-close" onclick="closeKgDiagnosisModal()">×</button>
                </div>
                <div class="kg-enhance-body" id="kgDiagnosisBody">
                    <div class="kg-loading">正在加载诊断报告...</div>
                </div>
            </div>
        `;
        document.body.appendChild(modal);
    }
    
    // 搜索模态框
    function injectSearchModal() {
        const modal = document.createElement('div');
        modal.id = 'kgSearchModal';
        modal.className = 'kg-enhance-modal hidden';
        modal.innerHTML = `
            <div class="kg-enhance-shell">
                <div class="kg-enhance-head">
                    <h2>🔍 知识节点搜索</h2>
                    <button class="kg-enhance-close" onclick="closeKgSearchModal()">×</button>
                </div>
                <div class="kg-enhance-body">
                    <div class="kg-search-bar">
                        <input type="text" id="kgSearchInput" placeholder="输入关键词搜索知识节点..." onkeypress="if(event.key==='Enter')performKgSearch()">
                        <select id="kgSearchTypeSelect">
                            <option value="">全部类型</option>
                            <option value="concept">概念</option>
                            <option value="method">方法</option>
                            <option value="case">案例</option>
                            <option value="evidence">证据</option>
                            <option value="rule">规则</option>
                            <option value="chapter">章节</option>
                        </select>
                        <button onclick="performKgSearch()">搜索</button>
                    </div>
                    <div id="kgSearchResults" class="kg-search-results">
                        <div class="kg-empty">请输入关键词进行搜索</div>
                    </div>
                </div>
            </div>
        `;
        document.body.appendChild(modal);
    }
    
    // 打开诊断模态框
    window.openKgDiagnosisModal = async function() {
        const modal = document.getElementById('kgDiagnosisModal');
        const body = document.getElementById('kgDiagnosisBody');
        if (!modal || !body) return;
        
        modal.classList.remove('hidden');
        body.innerHTML = '<div class="kg-loading">正在加载诊断报告...</div>';
        
        try {
            const res = await fetch('/admin/kg_quality/report?actor_role=admin');
            const data = await res.json();
            
            if (data.code !== 200) {
                body.innerHTML = `<div class="kg-empty">诊断失败: ${data.msg || '未知错误'}</div>`;
                return;
            }
            
            kgDiagnosisReport = data.data || {};
            renderDiagnosisReport(kgDiagnosisReport);
        } catch (e) {
            body.innerHTML = `<div class="kg-empty">加载失败: ${e.message}</div>`;
        }
    };
    
    // 关闭诊断模态框
    window.closeKgDiagnosisModal = function() {
        const modal = document.getElementById('kgDiagnosisModal');
        if (modal) modal.classList.add('hidden');
    };
    
    // 打开搜索模态框
    window.openKgSearchModal = function() {
        const modal = document.getElementById('kgSearchModal');
        if (modal) modal.classList.remove('hidden');
    };
    
    // 关闭搜索模态框
    window.closeKgSearchModal = function() {
        const modal = document.getElementById('kgSearchModal');
        if (modal) modal.classList.add('hidden');
    };
    
    // 执行搜索
    window.performKgSearch = async function() {
        const input = document.getElementById('kgSearchInput');
        const typeSelect = document.getElementById('kgSearchTypeSelect');
        const resultsDiv = document.getElementById('kgSearchResults');
        
        if (!input || !resultsDiv) return;
        
        const keyword = input.value.trim();
        const nodeType = typeSelect ? typeSelect.value : '';
        
        if (!keyword) {
            resultsDiv.innerHTML = '<div class="kg-empty">请输入关键词进行搜索</div>';
            return;
        }
        
        resultsDiv.innerHTML = '<div class="kg-loading">正在搜索...</div>';
        
        try {
            const params = new URLSearchParams({ keyword, actor_role: 'admin' });
            if (nodeType) params.set('node_type', nodeType);
            
            const res = await fetch(`/admin/kg_search/nodes?${params}`);
            const data = await res.json();
            
            if (data.code !== 200) {
                resultsDiv.innerHTML = `<div class="kg-empty">搜索失败: ${data.msg || '未知错误'}</div>`;
                return;
            }
            
            kgSearchResults = data.data || {};
            renderSearchResults(kgSearchResults);
        } catch (e) {
            resultsDiv.innerHTML = `<div class="kg-empty">搜索失败: ${e.message}</div>`;
        }
    };
    
    // 渲染诊断报告
    function renderDiagnosisReport(report) {
        const body = document.getElementById('kgDiagnosisBody');
        if (!body || !report) return;
        
        const score = report.quality_score || 0;
        let scoreClass = 'kg-score-danger';
        let scoreLabel = '危险';
        if (score >= 80) { scoreClass = 'kg-score-excellent'; scoreLabel = '优秀'; }
        else if (score >= 60) { scoreClass = 'kg-score-good'; scoreLabel = '良好'; }
        else if (score >= 40) { scoreClass = 'kg-score-warning'; scoreLabel = '警告'; }
        
        const suggestions = Array.isArray(report.suggestions) ? report.suggestions : [];
        const coverage = Array.isArray(report.coverage) ? report.coverage : [];
        const orphans = Array.isArray(report.orphan_nodes) ? report.orphan_nodes : [];
        const relations = report.relation_stats || {};
        
        body.innerHTML = `
            <div class="kg-enhance-section">
                <h3>综合质量评分</h3>
                <div style="text-align: center;">
                    <div class="kg-score-badge ${scoreClass}">${score.toFixed(0)}</div>
                    <div style="font-size: 14px; color: #64748b;">${scoreLabel}</div>
                    <p style="font-size: 12px; color: #64748b; margin-top: 8px;">${report.summary || '图谱整体运行正常'}</p>
                </div>
            </div>
            
            <div class="kg-enhance-section">
                <h3>图谱规模统计</h3>
                <div class="kg-stat-grid">
                    <div class="kg-stat-card">
                        <div class="value">${report.total_nodes || 0}</div>
                        <div class="label">节点总数</div>
                    </div>
                    <div class="kg-stat-card">
                        <div class="value">${report.total_relations || 0}</div>
                        <div class="label">关系总数</div>
                    </div>
                    <div class="kg-stat-card">
                        <div class="value">${report.total_node_types || 0}</div>
                        <div class="label">节点类型</div>
                    </div>
                </div>
                <div class="kg-stat-grid">
                    <div class="kg-stat-card">
                        <div class="value">${relations.avg_degree || 0}</div>
                        <div class="label">平均度数</div>
                    </div>
                    <div class="kg-stat-card">
                        <div class="value">${relations.relation_types || 0}</div>
                        <div class="label">关系类型</div>
                    </div>
                    <div class="kg-stat-card">
                        <div class="value">${report.coverage_issues || 0}</div>
                        <div class="label">覆盖问题</div>
                    </div>
                </div>
            </div>
            
            ${coverage.length ? `
            <div class="kg-enhance-section">
                <h3>节点类型覆盖率</h3>
                ${coverage.map(item => `
                    <div class="kg-coverage-bar">
                        <div class="kg-coverage-label">
                            <span>${item.type || '未知类型'}</span>
                            <span>${((item.coverage || 0) * 100).toFixed(1)}%</span>
                        </div>
                        <div class="kg-coverage-track">
                            <div class="kg-coverage-fill" style="width: ${(item.coverage || 0) * 100}%; background: ${item.coverage >= 0.7 ? '#22c55e' : item.coverage >= 0.4 ? '#f59e0b' : '#ef4444'};"></div>
                        </div>
                    </div>
                `).join('')}
            </div>
            ` : ''}
            
            ${orphans.length ? `
            <div class="kg-enhance-section">
                <h3>孤立节点 (${orphans.length}个)</h3>
                ${orphans.slice(0, 10).map(node => `
                    <div class="kg-issue-item kg-issue-medium">
                        <strong>${node.name || node.id || '未命名节点'}</strong>
                        <p>类型: ${node.type || '未知'} | 没有关联关系</p>
                    </div>
                `).join('')}
                ${orphans.length > 10 ? `<div class="kg-empty">还有 ${orphans.length - 10} 个孤立节点...</div>` : ''}
            </div>
            ` : ''}
            
            ${suggestions.length ? `
            <div class="kg-enhance-section">
                <h3>改进建议</h3>
                ${suggestions.map(item => `
                    <div class="kg-suggestion-item">
                        <strong>${item.priority || '建议'}</strong>
                        <p>${item.suggestion || item.message || ''}</p>
                    </div>
                `).join('')}
            </div>
            ` : ''}
            
            <div class="kg-action-buttons" style="margin-top: 20px;">
                <button class="kg-action-btn secondary" onclick="exportDiagnosisReport()">📥 导出报告</button>
                <button class="kg-action-btn secondary" onclick="refreshDiagnosisReport()">🔄 重新诊断</button>
                <button class="kg-action-btn primary" onclick="closeKgDiagnosisModal()">关闭</button>
            </div>
        `;
    }
    
    // 渲染搜索结果
    function renderSearchResults(results) {
        const resultsDiv = document.getElementById('kgSearchResults');
        if (!resultsDiv) return;
        
        const nodes = Array.isArray(results.nodes) ? results.nodes : [];
        
        if (!nodes.length) {
            resultsDiv.innerHTML = '<div class="kg-empty">未找到匹配的节点</div>';
            return;
        }
        
        resultsDiv.innerHTML = `
            <div style="margin-bottom: 12px; color: #64748b; font-size: 13px;">
                找到 ${nodes.length} 个匹配节点
            </div>
            ${nodes.map(node => `
                <div class="kg-result-item" onclick="focusKgNode('${node.id || ''}')">
                    <strong>${node.name || node.id || '未命名'}</strong>
                    <span class="type-tag">${node.type || 'unknown'}</span>
                    <p>${node.summary || node.description || node.name || ''}</p>
                    ${node.relations ? `<p style="color: #059669;">关联: ${node.relations} 条关系</p>` : ''}
                </div>
            `).join('')}
        `;
    }
    
    // 聚焦节点
    window.focusKgNode = function(nodeId) {
        if (!nodeId) return;
        
        // 设置当前选中的节点
        if (typeof setKgSelectedId === 'function') {
            setKgSelectedId(nodeId);
        }
        if (typeof setKgModalSelectedId === 'function') {
            setKgModalSelectedId(nodeId);
        }
        
        // 关闭搜索模态框
        closeKgSearchModal();
        
        // 切换到知识图谱视图
        const kgView = document.getElementById('view-kg');
        if (kgView) {
            const kgTab = document.querySelector('[data-view="kg"]');
            if (kgTab) kgTab.click();
        }
        
        // 重新渲染图谱
        if (typeof renderKgGraph === 'function') renderKgGraph();
        if (typeof renderKgInspector === 'function') renderKgInspector();
        if (typeof renderKgModal === 'function') renderKgModal();
    };
    
    // 导出诊断报告
    window.exportDiagnosisReport = function() {
        if (!kgDiagnosisReport) {
            alert('暂无报告可导出');
            return;
        }
        
        const report = JSON.stringify(kgDiagnosisReport, null, 2);
        const blob = new Blob([report], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `kg_quality_report_${new Date().toISOString().slice(0,10)}.json`;
        a.click();
        URL.revokeObjectURL(url);
    };
    
    // 刷新诊断报告
    window.refreshDiagnosisReport = async function() {
        await openKgDiagnosisModal();
    };
    
    // ESC键关闭模态框
    document.addEventListener('keydown', function(e) {
        if (e.key === 'Escape') {
            closeKgDiagnosisModal();
            closeKgSearchModal();
        }
    });
    
})();
