/**
 * SearchEngine 模块：负责搜题核心逻辑
 * 已适配异步任务轮询模式
 */
const SearchEngine = {
    // 1. 文本搜题主逻辑
    async processAndSolve() {
        const rawText = document.getElementById('rawText').value.trim();
        if (!rawText) return alert("请输入题目内容或上传图片");

        const validationError = this.validateInput(rawText);
        if (validationError) return alert(validationError);

        this.updateStatus(true, "正在智能检索中...");
        try {
            const result = await TaskPoller.submitAndPoll('/api/search', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ query: rawText })
            });

            if (result.success) {
                this.displayResult(result.data);
                if (typeof Dashboard !== 'undefined' && Dashboard.pieChart) Dashboard.loadData();
            } else {
                alert("搜索失败: " + result.message);
                if (result.require_login) {
                    window.location.href = '/login';
                }
            }
        } catch (error) {
            console.error("搜索异常:", error);
            alert("系统繁忙，请稍后再试");
        } finally {
            this.updateStatus(false);
        }
    },

    // 前端防呆校验：即时拦截无效输入，避免无意义的网络请求
    validateInput(text) {
        // 1. 剥离首尾礼貌用语，提取核心文本
        const core = text
            .replace(/^(你好|您好|请问|请|麻烦问一下|老师好|求助)[\s，,。！!？?]*/g, '')
            .replace(/[\s，,。！!？?]*(谢谢|谢谢你|谢谢哈|多谢|感恩|非常感谢)$/g, '')
            .trim();

        // 2. 最小有效长度：中文字符 + 英文单词 + 数字组 + 数学符号
        const cjk = core.match(/[\u4e00-\u9fa5]/g) || [];
        const words = core.match(/[a-zA-Z]+/g) || [];
        const nums = core.match(/\d+/g) || [];
        const mathSyms = core.match(/[+\*\/=><|&~^%√\\π\-]/g) || []; // 把 - 挪到最后，绝对安全
        if (cjk.length + words.length + nums.length + mathSyms.length < 4) {
            return "输入内容过短，无法识别为有效题目（若为公式请补充完整）";
        }

        // 2.5 内容密度检测：防止纯符号堆砌（如 a#@$%^&*()_+）
        const contentCharCount = (core.match(/[\u4e00-\u9fa5a-zA-Z0-9]/g) || []).length;
        const nonSpaceLen = Array.from(core.replace(/\s/g, '')).length;
        if (nonSpaceLen > 3 && contentCharCount / nonSpaceLen < 0.2) {
            return "输入包含大量无意义符号，请输入具体题目内容";
        }

        // 3. 乱码检测：剔除所有合法字符后，异常残留占比 > 50% 视为乱码
        const stripped = core.replace(/[\s\u4e00-\u9fa5a-zA-Z0-9，。？！、；：""''（）【】《》…—.?!,;:()\[\]+\*\/=><|&~^%√\\π\-]/g, '');
        const coreLength = Array.from(core).length;
        const strippedLength = Array.from(stripped).length;

        if (coreLength > 0 && strippedLength / coreLength > 0.5) {
            return "输入包含大量异常字符，无法解析";
        }

        // 4. 连续辅音堆叠检测（无意义英文乱码）
        const longWords = core.toLowerCase().match(/[a-z]{6,}/g) || [];
        for (const w of longWords) {
            const vowels = [...w].filter(c => 'aeiouy'.includes(c)).length;
            if (vowels / w.length < 0.15) return "输入包含无意义乱码内容";
        }

        // 5. 闲聊关键词拦截（含数字或运算符时跳过，保护数学题）
        if (!/\d+/.test(core) && !/[+\*\/=><\-]/.test(core)) {
            const lower = core.toLowerCase();
            const blacklist = [
                '你是谁', '你叫什么', '你好', '在吗', '你是机器人', '你是ai',
                '今天天气', '天气怎样', '吃什么', '外卖', '好吃的', '推荐餐厅',
                '几点了', '现在时间', '讲个笑话', '唱首歌', '聊聊天',
                '无聊', '陪我', '谢谢', '再见', '拜拜', '晚安', '早安',
                '帮我写作业', '代写', '枪手',
            ];
            if (lower.length < 25) {
                for (const kw of blacklist) {
                    if (lower.includes(kw)) return "输入内容与学科无关哦，请输入一道具体的题目~";
                }
            }
        }

        return null;
    },

    // 2. 渲染搜索结果
    displayResult(data) {
        const resultArea = document.getElementById('resultArea');
        const targetAnswer = document.getElementById('targetAnswer'); // 答案容器
        const explanation = document.getElementById('explanation');   // 解析容器
        const sourceBadge = document.getElementById('sourceBadge');

        if (!resultArea || !targetAnswer) return;

        // 1. 显示结果区域
        resultArea.style.display = 'block';

        // 2.  Markdown 与 MathJax 混合解析
        const renderMarkdownWithMath = (text) => {
            if (!text) return "";
            let t = String(text).trim();
            // 启发式判断裸公式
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
            let html = typeof marked !== 'undefined' ? marked.parse(processedText, { breaks: true }) : processedText;

            if (html.startsWith('<p>') && html.endsWith('</p>\n')) {
                const count = (html.match(/<p>/g) || []).length;
                if (count === 1) html = html.substring(3, html.length - 5);
            }

            return html.replace(/@@MATH_BLOCK_(\d+)@@/g, (match, index) => mathBlocks[index]);
        };

        if (typeof marked !== 'undefined') {
            targetAnswer.innerHTML = renderMarkdownWithMath(data.answer || "无答案内容");
            explanation.innerHTML = renderMarkdownWithMath(data.reason || "暂无详细解析");
        } else {
            targetAnswer.innerText = data.answer;
            explanation.innerText = data.reason;
        }

        // 2. 学科显示
        const category = data.category || "其他";
        const source = data.source || "智能检索";
        sourceBadge.innerText = `${category} (${source})`;
        sourceBadge.className = data.source === '本地匹配' ? 'badge bg-success' : 'badge bg-primary';

        // 3. 错题本按钮逻辑
        const starBtn = document.getElementById('toggleMistakeBtn');
        if (starBtn) {
            // 每次展示新结果时，先重置为未收藏的默认状态，避免继承上一题的状态
            starBtn.className = "btn btn-sm btn-outline-secondary ms-2";
            starBtn.innerHTML = '<i class="far fa-star"></i>';
            starBtn.title = "加入错题本";

            starBtn.onclick = () => {
                // 利用页面顶部的退出按钮来判断是否已登录
                const isLoggedIn = document.querySelector('.btn-logout') !== null;
                if (!isLoggedIn) {
                    window.location.href = '/login';
                    return;
                }
                
                if (!data.id) {
                    alert('数据未同步，暂无法收藏');
                    return;
                }
                Notebook.toggleStatus(data.id, 'mistake');
            };

            // 如果后端明确返回已收藏，再点亮按钮
            if (data.is_mistake) {
                starBtn.className = "btn btn-sm btn-danger ms-2";
                starBtn.innerHTML = '<i class="fas fa-star"></i>';
                starBtn.title = "已加入错题本 (点击移除)";
            }
        }

        // 4. 通知 MathJax 重新渲染数学公式
        if (window.MathJax) {
            MathJax.typesetPromise([resultArea]).catch((err) => console.dir(err));
        }
    },

    // 3. 图片搜题处理
    async handleImageUpload() {
        const fileInput = document.getElementById('imageUpload');
        const file = fileInput ? fileInput.files[0] : null;
        if (!file) {
            console.error("错误：没有检测到已选择的文件");
            return;
        }

        const formData = new FormData();
        formData.append('file', file);

        this.updateStatus(true, "正在识别图片题目，请稍候...");

        try {
            const result = await TaskPoller.submitAndPoll('/api/solve-image', {
                method: 'POST',
                body: formData
            });

            const finalData = result.success ? result.data : result;

            if (result.require_login) {
                throw new Error("REQUIRE_LOGIN:" + (result.message || "需要登录"));
            }

            if (finalData && finalData.answer) {
                // 将识别出的题目回填到输入框
                const rawText = document.getElementById('rawText');
                if (rawText && finalData.question) rawText.value = finalData.question;

                const resultArea = document.getElementById('resultArea');
                if (resultArea) resultArea.style.display = 'block';

                this.displayResult({
                    id: finalData.id || 0,
                    answer: finalData.answer,
                    reason: finalData.reason || "暂无详细解析",
                    category: finalData.category || "其他",
                    source: finalData.source || "图片识别",
                    is_mistake: finalData.is_mistake || false
                });

                if (resultArea) resultArea.scrollIntoView({ behavior: 'smooth' });
                if (typeof Dashboard !== 'undefined' && Dashboard.pieChart) Dashboard.loadData();
            } else {
                throw new Error(result.message || "后端未返回有效答案");
            }

        } catch (error) {
            console.error("× 流程异常:", error);
            if (error.message && error.message.startsWith("REQUIRE_LOGIN:")) {
                alert(error.message.replace("REQUIRE_LOGIN:", ""));
                window.location.href = '/login';
            } else if (error.message !== "识别失败") {
                alert("识别出错了: " + error.message);
            }
        } finally {
            this.updateStatus(false);
            if (fileInput) fileInput.value = '';
        }
    },

    // 4. 文档解析处理 (PDF/DOCX)
    async handleDocUpload() {
        const fileInput = document.getElementById('docUpload');
        if (!fileInput || !fileInput.files.length) return;

        const file = fileInput.files[0];
        const formData = new FormData();
        formData.append('file', file);

        this.updateStatus(true, `正在深度解析文档: ${file.name}...`);

        try {
            const result = await TaskPoller.submitAndPoll('/api/upload-doc', {
                method: 'POST',
                body: formData
            });

            if (result.success) {
                document.getElementById('rawText').value = result.full_text;
                setTimeout(() => this.processAndSolve(), 800);
            } else {
                alert("文档解析失败: " + result.message);
            }
        } catch (error) {
            alert("文档服务异常");
        } finally {
            this.updateStatus(false);
            fileInput.value = '';
        }
    },

    // 状态更新辅助
    updateStatus(show, text = "") {
        const statusMsg = document.getElementById('statusMessage');
        const statusText = document.getElementById('statusText');
        const submitBtn = document.getElementById('submitBtn');
        if (submitBtn) submitBtn.disabled = show;
        if (!statusMsg) return;

        if (show) {
            statusMsg.style.display = 'block';
            if (statusText) statusText.innerText = text;
            else statusMsg.innerText = text;
        } else {
            statusMsg.style.display = 'none';
        }
    },
};