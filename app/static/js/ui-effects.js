/**
 * UI 模块：樱花 + 果冻时钟
 */
const UIEffects = {
    _clockInterval: null,
    _sakuraInterval: null,
    // --- 1. 果冻时钟逻辑 ---
    initClock() {
        if (this._clockInterval) clearInterval(this._clockInterval);
        const hourEl = document.getElementById('hour');
        const minEl = document.getElementById('minute');
        const secEl = document.getElementById('second');

        if (!hourEl || !minEl || !secEl) return;

        let lastH = '', lastM = '', lastS = '';

        const updateTime = () => {
            const now = new Date();
            const h = String(now.getHours()).padStart(2, '0');
            const m = String(now.getMinutes()).padStart(2, '0');
            const s = String(now.getSeconds()).padStart(2, '0');

            const updateUnit = (el, newVal, oldVal) => {
                if (newVal !== oldVal) {
                    el.innerText = newVal;
                    el.classList.remove('jelly-animate');
                    void el.offsetWidth;
                    el.classList.add('jelly-animate');
                }
            };

            updateUnit(hourEl, h, lastH);
            updateUnit(minEl, m, lastM);
            updateUnit(secEl, s, lastS);

            lastH = h; lastM = m; lastS = s;
        };

        updateTime();
        this._clockInterval = setInterval(updateTime, 1000);
    },

    // --- 2. 樱花特效逻辑  ---
    initSakura() {
        if (this._sakuraInterval) clearInterval(this._sakuraInterval);
        const container = document.getElementById('sakura-container');
        if (!container) return;
        container.innerHTML = '';

        const createSakura = (isInitial = false, parent = container) => {
            const sakura = document.createElement('div');
            sakura.classList.add('sakura');
            const size = Math.random() * 10 + 15;
            sakura.style.width = `${size}px`;
            sakura.style.height = `${size}px`;
            sakura.style.left = `${Math.random() * 100}%`;
            sakura.style.top = isInitial ? `${Math.random() * 100}%` : `-10%`;
            const duration = Math.random() * 5 + 6;
            sakura.style.animationDuration = `${duration}s`;
            sakura.style.opacity = Math.random() * 0.5 + 0.3;
            
            parent.appendChild(sakura);
            
            setTimeout(() => {
                if (sakura && sakura.parentNode) sakura.remove();
            }, duration * 1000);
        };
        const fragment = document.createDocumentFragment();
        for (let i = 0; i < 5; i++) { // 初始数量
            createSakura(true, fragment);
        }
        container.appendChild(fragment);

        this._sakuraInterval = setInterval(() => createSakura(false), 4000); // 频率降低
    }
};

document.addEventListener('DOMContentLoaded', () => {
    UIEffects.initClock();
    UIEffects.initSakura();
    console.log("UI Effects 模块已启动 (原版果冻时钟 + 樱花)");
    
    if (window.MathJax && window.MathJax.typesetPromise) {
        window.MathJax.typesetPromise().catch((err) => console.error('MathJax error:', err));
    }
});