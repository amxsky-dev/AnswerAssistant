/**
 * 公式手册逻辑模块 (Clean UI + MathJax 3)
 */
const FormulaManager = {
    state: {
        category: '',
        grade: '',
        keyword: '',
        page: 1,
        perPage: 12,
        hasMore: true,
        isLoading: false,
        isSemantic: false,
        modal: null
    },

    init() {
        this.loadFormulas();
        this.initModal();
        this.initGeminiSearch();
    },

    // 缓存工具：读取带 TTL 的 localStorage 数据
    _cacheGet(key) {
        try {
            const raw = localStorage.getItem(key);
            if (!raw) return null;
            const { data, expire } = JSON.parse(raw);
            if (expire && Date.now() > expire) {
                localStorage.removeItem(key);
                return null;
            }
            return data;
        } catch { return null; }
    },
    // 缓存工具：写入带 TTL 的数据，ttl 单位毫秒，0 表示永久
    _cacheSet(key, data, ttl = 600000) {
        try {
            const expire = ttl > 0 ? Date.now() + ttl : 0;
            localStorage.setItem(key, JSON.stringify({ data, expire }));
        } catch { /* 存储满时静默失败 */ }
    },

    initModal() {
        const el = document.getElementById('detailModal');
        if (el) {
            // Handle SPA/Turbo navigation: only re-initialize if the DOM element changed
            if (!this.state.modal || this.state.modal._element !== el) {
                this.state.modal = (typeof bootstrap !== 'undefined') ? (bootstrap.Modal.getInstance(el) || new bootstrap.Modal(el)) : null;
                
                // Modal 完全显示后再渲染 MathJax，替代不可靠的 setTimeout
                // 确保只绑定一次
                el.addEventListener('shown.bs.modal', () => {
                    if (window.MathJax && typeof MathJax.typesetPromise === 'function') {
                        MathJax.typesetPromise([el]);
                    }
                });
            }
        }
    },

    // 初始化 Gemini 搜索框组件
    initGeminiSearch() {
        if (typeof GeminiSearch !== 'undefined') {
            GeminiSearch.init({
                inputId: 'searchInput',
                aiToggleId: 'geminiAiToggle',
                onSearch: (query, isAIMode) => {
                    this.state.keyword = query;
                    this.state.isSemantic = isAIMode;
                    this.state.page = 1;
                    this.state.hasMore = true;
                    this.loadFormulas(true);
                }
            });

            // AI 按钮点击时同步状态
            const aiBtn = document.getElementById('geminiAiToggle');
            if (aiBtn) {
                aiBtn.addEventListener('click', () => {
                    setTimeout(() => {
                        this.state.isSemantic = GeminiSearch.isAIMode;
                        this.search();
                    }, 50);
                });
            }
        }
    },

    // 切换分类
    setCategory(cat) {
        if (this.state.category === cat) return;
        this.state.category = cat;
        this.state.page = 1;
        this.state.hasMore = true;
        // 保持语义搜索状态，不重置 isSemantic

        // 更新 Tab 样式 
        document.querySelectorAll('#formulaTabs .nav-link').forEach(btn => btn.classList.remove('active'));
        const tabId = cat === '' ? 'tab-all' :
            cat === '数学' ? 'tab-math' :
                cat === '物理' ? 'tab-physics' : 'tab-chemistry';
        document.getElementById(tabId)?.classList.add('active');

        this.loadFormulas(true);
    },

    // 切换学段 
    setGrade(g) {
        if (this.state.grade === g) return;
        this.state.grade = g;
        this.state.page = 1;
        this.state.hasMore = true;

        // 更新 Chips 样式
        const gradeMap = {'': 'grade-all', '小学': 'grade-primary', '初中': 'grade-junior', '高中': 'grade-high', '大学': 'grade-univ'};

        // 重置所有按钮样式
        Object.values(gradeMap).forEach(id => {
            const btn = document.getElementById(id);
            if (btn) {
                btn.classList.remove('btn-secondary', 'active', 'text-white');
                btn.classList.add('btn-outline-secondary');
            }
        });

        // 激活当前按钮
        const activeId = gradeMap[g];
        const activeBtn = document.getElementById(activeId);
        if (activeBtn) {
            activeBtn.classList.remove('btn-outline-secondary');
            activeBtn.classList.add('btn-secondary', 'active', 'text-white');
        }

        this.loadFormulas(true);
    },

    // 搜索
    search() {
        const val = document.getElementById('searchInput').value.trim();
        this.state.keyword = val;
        this.state.page = 1;
        this.state.hasMore = true;
        this.loadFormulas(true);
    },

    // 加载数据
    async loadFormulas(reset = false) {
        if (this.state.isLoading) return;
        const container = document.getElementById('formulaList');
        const loadMoreBtn = document.getElementById('loadMoreContainer');

        if (reset) {
            container.innerHTML = '<div class="loading-spinner"><div class="spinner-border text-primary"></div></div>';
            loadMoreBtn.style.display = 'none';
        }

        this.state.isLoading = true;

        try {
            let data;
            // 判断是用语义搜索还是普通列表
            if (this.state.isSemantic && this.state.keyword) {
                // 语义搜索不走缓存
                const res = await fetch('/api/formulas/search', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({
                        query: this.state.keyword,
                        category: this.state.category,
                        grade: this.state.grade
                    })
                });
                const json = await res.json();
                data = {
                    data: json.data || [],
                    total: (json.data || []).length,
                    pages: 1
                };
                this.state.hasMore = false;
            } else {
                const params = new URLSearchParams({
                    page: this.state.page,
                    per_page: this.state.perPage,
                    category: this.state.category,
                    grade: this.state.grade,
                    keyword: this.state.keyword
                });
                // 尝试读取缓存
                const cacheKey = `formula_list_${params}`;
                const cached = this._cacheGet(cacheKey);
                if (cached) {
                    data = cached;
                } else {
                    const res = await fetch(`/api/formulas?${params}`);
                    data = await res.json();
                    this._cacheSet(cacheKey, data, 600000); // 10 分钟
                }
                this.state.hasMore = this.state.page < data.pages;
            }

            if (reset) container.innerHTML = '';

            if (!data.data || data.data.length === 0) {
                if (reset) container.innerHTML = '<div class="text-center text-muted py-5">暂无相关公式</div>';
            } else {
                this.renderList(data.data);
            }

            // 更新加载更多按钮
            loadMoreBtn.style.display = this.state.hasMore ? 'block' : 'none';

        } catch (e) {
            console.error(e);
            if (reset) container.innerHTML = '<div class="text-center text-danger py-5">加载失败，请重试</div>';
        } finally {
            this.state.isLoading = false;
        }
    },

    loadMore() {
        if (!this.state.hasMore) return;
        this.state.page++;
        this.loadFormulas(false);
    },

    // 清洗 LaTeX 字符串 
    cleanLatex(str) {
        if (!str) return '';
        return str.replace(/\\\\/g, '\\');
    },

    // 渲染列表
    renderList(formulas) {
        const container = document.getElementById('formulaList');

        const html = formulas.map(f => {
            const displayLatex = this.cleanLatex(f.latex || f.formula);
            return `
            <div class="col-md-6 col-lg-4 animate__animated animate__fadeIn">
                <div class="card formula-card h-100 border-0 shadow-sm p-4" onclick="FormulaManager.showDetail(${f.id})">
                    <div class="d-flex justify-content-between align-items-center mb-3">
                        <span class="badge bg-light text-dark border">${f.category || '通用'}</span>
                        ${f.score ? `<span class="badge bg-success-subtle text-success">匹配 ${(f.score*100).toFixed(0)}%</span>` : ''}
                    </div>
                    
                    <h5 class="fw-bold mb-3 text-center text-dark">${f.name}</h5>
                    
                    <div class="formula-preview my-3 text-center">
                        $${displayLatex}$
                    </div>
                    
                    <div class="mt-auto text-center">
                        <small class="text-primary fw-bold">查看详情 <i class="fas fa-arrow-right ms-1"></i></small>
                    </div>
                </div>
            </div>
        `}).join('');

        container.insertAdjacentHTML('beforeend', html);

        // 触发 MathJax 渲染
        if (window.MathJax && typeof window.MathJax.typesetPromise === 'function') {
            MathJax.typesetPromise([container]).catch((err) => console.log('MathJax error:', err));
        }
    },

    // 显示详情
    async showDetail(id) {
        try {
            // 优先读取详情缓存
            const cacheKey = `formula_detail_${id}`;
            let json = this._cacheGet(cacheKey);
            if (!json) {
                const res = await fetch(`/api/formulas/${id}`);
                json = await res.json();
                if (json.success) {
                    this._cacheSet(cacheKey, json, 0); // 永久缓存
                }
            }

            if (json.success) {
                const f = json.data;
                document.getElementById('detailTitle').innerText = f.name;
                document.getElementById('detailCategory').innerText = f.category || '数学';
                document.getElementById('detailGrade').innerText = f.grade || '通用';
                const tagsContainer = document.getElementById('detailCode'); // ID 保持不变，内容变更
                if (f.tags && f.tags.length > 0) {
                    tagsContainer.innerHTML = f.tags.map(t =>
                        `<span class="badge bg-info-subtle text-info-emphasis me-1 border border-info-subtle">${t}</span>`
                    ).join('');
                } else {
                    tagsContainer.innerText = '';
                }

                //  动态设置视频链接
                const videoBtn = document.getElementById('videoLinkBtn');
                if (videoBtn) {
                    // 默认策略：跳转到 Bilibili 搜索该公式
                    const searchQuery = encodeURIComponent(f.name + ' 公式讲解');
                    videoBtn.href = `https://search.bilibili.com/all?keyword=${searchQuery}`;
                }

                // 渲染 LaTeX 容器
                const detailLatex = this.cleanLatex(f.latex || f.formula);
                const latexContainer = document.getElementById('detailLatex');
                latexContainer.innerText = `$$${detailLatex}$$`;

                // 变量
                const varsHtml = (f.variables || []).map(v => `
                    <div class="d-flex justify-content-between border-bottom py-2">
                        <span class="fw-bold text-primary font-monospace">$${this.cleanLatex(v.name)}$</span>
                        <span class="text-muted">${v.description || ''}</span>
                    </div>
                `).join('');
                document.getElementById('detailVars').innerHTML = varsHtml || '<span class="text-muted small">无变量说明</span>';

                document.getElementById('detailConditions').innerText = f.conditions || '无特殊条件';
                document.getElementById('detailNotes').innerText = f.derivation || f.notes || '暂无推导过程';

                // 确保在显示之前 modal 已初始化并关联到最新的 DOM 节点
                this.initModal();
                if (this.state.modal) {
                    this.state.modal.show();
                } else {
                    console.error('Modal instance not found');
                }

                // 记录当前 ID
                this.state.currentFormulaId = id;

                // 重置 Tab 和 AI 内容
                const firstTabEl = document.querySelector('#detailTabs button:first-child');
                if(firstTabEl) new bootstrap.Tab(firstTabEl).show();

                document.getElementById('aiResponseArea').innerHTML = `
                    <div class="text-muted text-center py-4">
                        <i class="fas fa-robot fa-2x mb-2 text-secondary opacity-50"></i>
                        <p>点击上方按钮，帮你深入理解</p>
                    </div>
                `;
                // MathJax 渲染已由 initModal 的 shown.bs.modal 事件统一处理
            }
        } catch (e) {
            console.error(e);
            alert('获取详情失败');
        }
    },

    // AI 助手交互
    async askAI(type) {
        if (!this.state.currentFormulaId) return;

        const area = document.getElementById('aiResponseArea');
        area.innerHTML = `
            <div class="d-flex justify-content-center align-items-center py-5">
                <div class="spinner-border text-primary me-3" role="status"></div>
                <span class="text-primary fw-bold">正在讲解中...</span>
            </div>
        `;

        try {
            const json = await TaskPoller.submitAndPoll('/api/formulas/explain', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({
                    id: this.state.currentFormulaId,
                    type: type
                })
            });

            if (json.success) {
                let htmlContent = '';

                const formatMath = (text) => {
                    if (!text) return '';
                    let t = String(text).trim();
                    if (!t.startsWith('$') && !t.startsWith('\\[') && !t.startsWith('\\(') && !t.includes('$')) {
                        let hasMathFeatures = t.includes('\\') || t.includes('^');
                        if (hasMathFeatures) {
                            let chineseCount = (t.match(/[\u4e00-\u9fa5]/g) || []).length;
                            if (chineseCount <= 2 || chineseCount / t.length < 0.15) {
                                t = '$$' + t + '$$';
                            } else {
                                t = t.replace(/((?:[a-zA-Z0-9_.=+\-*/()]+)?(?:\\[a-zA-Z]+(?:\{[^}]*\})*|[a-zA-Z0-9_]+\^[a-zA-Z0-9_{}.+\-]+)(?:[a-zA-Z0-9_.=+\-*/(){}\\^]*(?:\\[a-zA-Z]+(?:\{[^}]*\})*|[a-zA-Z0-9_]+\^[a-zA-Z0-9_{}.+\-]+))*(?:[a-zA-Z0-9_.=+\-*/()]*)?)/g, (match) => {
                                    if (/\\[a-zA-Z]|\^/.test(match)) return '$' + match + '$';
                                    return match;
                                });
                            }
                        }
                    }

                    const mathBlocks = [];
                    const mathRegex = /(\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\)|\$[^$\n]*?\$)/g;
                    let processedText = t.replace(mathRegex, (match) => {
                        mathBlocks.push(match.replace(/</g, '&lt;').replace(/>/g, '&gt;'));
                        return `@@MATH_BLOCK_${mathBlocks.length - 1}@@`;
                    });

                    let html = typeof window.marked !== 'undefined' ? marked.parse(processedText, { breaks: true }) : processedText;

                    if (html.startsWith('<p>') && html.endsWith('</p>\n')) {
                        const count = (html.match(/<p>/g) || []).length;
                        if (count === 1) html = html.substring(3, html.length - 5);
                    }
                    return html.replace(/@@MATH_BLOCK_(\d+)@@/g, (m, i) => mathBlocks[i]);
                };

                if (type === 'explain') {
                    // 解析模式：Markdown 渲染
                    htmlContent = formatMath(json.data);
                } else if (type === 'example') {
                    // 例题模式：结构化展示
                    const q = json.data;
                    const optsHtml = (q.options || []).map(o => `<div class="p-2 border rounded mb-2 bg-white mathjax-process">${formatMath(o)}</div>`).join('');

                    htmlContent = `
                        <div class="card border-success border-opacity-25 mb-3">
                            <div class="card-header bg-success-subtle text-success fw-bold">
                                <i class="fas fa-file-alt me-2"></i> 生成例题 (已入库)
                            </div>
                            <div class="card-body">
                                <h6 class="card-title fw-bold mb-3 mathjax-process" style="line-height: 1.6;">${formatMath(q.question)}</h6>
                                <div class="mb-3">${optsHtml}</div>
                                
                                <div class="alert alert-light border mathjax-process">
                                    <strong class="d-block mb-1">√ 答案：</strong> 
                                    <div class="mt-2">${formatMath(q.answer)}</div>
                                </div>
                                <div class="small text-muted mathjax-process">
                                    <strong class="d-block mb-1">💡 解析：</strong> 
                                    <div class="text-secondary mt-2" style="font-size: 0.95em;">${formatMath(q.reason)}</div>
                                </div>
                            </div>
                        </div>
                    `;
                }

                area.innerHTML = htmlContent;

                // 渲染公式
                if (window.MathJax && typeof window.MathJax.typesetPromise === 'function') {
                    MathJax.typesetPromise([area]);
                }
            } else {
                area.innerHTML = `<div class="alert alert-danger">生成失败: ${json.message}</div>`;
            }
        } catch(e) {
            area.innerHTML = `<div class="alert alert-danger">网络错误: ${e.message}</div>`;
        }
    },

    copyLatex() {
        const latex = document.getElementById('detailLatex').innerText.replace(/\$\$/g, '');
        navigator.clipboard.writeText(latex).then(() => {
            alert('LaTeX 代码已复制！');
        });
    }
};

document.addEventListener('DOMContentLoaded', () => {
    FormulaManager.init();
});
