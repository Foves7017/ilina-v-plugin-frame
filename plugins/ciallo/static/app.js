/* ============================================================
   ciallo 示例页的脚本
   只干三件事：
     1. canvas 上飘一层彩虹光点（点页面会在鼠标处爆一簇）
     2. 点标题重放一次彩虹 + 弹一下
     3. 底部跑一个已运行计时，证明 JS 确实在跑
   ============================================================ */

(() => {
    'use strict';

    /* ── 1. 光点 ──────────────────────────────────────── */

    const canvas = document.getElementById('sparkles');
    const ctx = canvas.getContext('2d');
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    const HUES = [340, 25, 52, 150, 195, 265];
    const TAU = Math.PI * 2;

    let W = 0;
    let H = 0;
    let dpr = 1;
    let sparks = [];
    let start = performance.now();

    function fit() {
        dpr = Math.min(window.devicePixelRatio || 1, 2);
        W = canvas.clientWidth;
        H = canvas.clientHeight;
        canvas.width = Math.round(W * dpr);
        canvas.height = Math.round(H * dpr);
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function makeSpark(x, y, opts = {}) {
        const burst = opts.burst || false;
        const hue = HUES[(Math.random() * HUES.length) | 0];
        const angle = burst ? Math.random() * TAU : 0;
        const speed = burst ? 1.1 + Math.random() * 2.6 : 0;

        return {
            x,
            y,
            vx: Math.cos(angle) * speed,
            vy: burst ? Math.sin(angle) * speed : -(0.12 + Math.random() * 0.42),
            r: 0.9 + Math.random() * 2.1,
            hue,
            // 每个点自己的闪烁频率和相位，避免整片一起呼吸
            speed: 0.8 + Math.random() * 1.9,
            phase: Math.random() * TAU,
            drag: burst ? 0.945 : 1,
            left: burst ? 1 : Infinity, // 爆簇的点有寿命，背景点是无限的
        };
    }

    function seed() {
        const count = Math.round(Math.min(90, (W * H) / 24000));
        sparks = [];
        for (let i = 0; i < count; i++) {
            sparks.push(makeSpark(Math.random() * W, Math.random() * H));
        }
    }

    function draw(now) {
        const t = (now - start) / 1000;
        ctx.clearRect(0, 0, W, H);
        ctx.globalCompositeOperation = 'lighter';

        for (let i = sparks.length - 1; i >= 0; i--) {
            const s = sparks[i];

            s.x += s.vx;
            s.y += s.vy;
            s.vx *= s.drag;
            s.vy *= s.drag;

            if (s.left !== Infinity) {
                s.left -= 0.012;
                if (s.left <= 0) {
                    sparks.splice(i, 1);
                    continue;
                }
            }

            // 飘出上边界就绕回底部，背景层永远不空
            if (s.y < -12) {
                if (s.left === Infinity) {
                    s.y = H + 12;
                    s.x = Math.random() * W;
                } else {
                    sparks.splice(i, 1);
                    continue;
                }
            }

            const twinkle = 0.45 + 0.55 * Math.sin(t * s.speed + s.phase);
            const life = s.left === Infinity ? 1 : s.left;
            const alpha = twinkle * life * 0.85;

            const glow = ctx.createRadialGradient(s.x, s.y, 0, s.x, s.y, s.r * 5);
            glow.addColorStop(0, `hsla(${s.hue}, 100%, 78%, ${alpha})`);
            glow.addColorStop(0.4, `hsla(${s.hue}, 100%, 62%, ${alpha * 0.35})`);
            glow.addColorStop(1, `hsla(${s.hue}, 100%, 60%, 0)`);

            ctx.fillStyle = glow;
            ctx.beginPath();
            ctx.arc(s.x, s.y, s.r * 5, 0, TAU);
            ctx.fill();

            ctx.fillStyle = `hsla(${s.hue}, 100%, 92%, ${alpha})`;
            ctx.beginPath();
            ctx.arc(s.x, s.y, s.r * 0.55, 0, TAU);
            ctx.fill();
        }

        requestAnimationFrame(draw);
    }

    /* ── 2. 点一下重放 ────────────────────────────────── */

    const title = document.querySelector('.ciallo');

    function replay() {
        if (reduceMotion) return;
        title.classList.remove('replay');
        void title.offsetWidth; // 强制重排，否则动画不会被重新触发
        title.classList.add('replay');
    }

    function burstAt(x, y) {
        if (reduceMotion) return;
        for (let i = 0; i < 26; i++) {
            sparks.push(makeSpark(x, y, { burst: true }));
        }
    }

    window.addEventListener('pointerdown', (e) => {
        burstAt(e.clientX, e.clientY);
        replay();
    });

    window.addEventListener('keydown', (e) => {
        if (e.key === 'r' || e.key === 'R') {
            burstAt(W / 2, H / 2);
            replay();
        }
    });

    /* ── 3. 已运行计时 ────────────────────────────────── */

    const uptimeEl = document.getElementById('uptime');
    const opened = performance.now();

    setInterval(() => {
        const sec = Math.floor((performance.now() - opened) / 1000);
        const mm = String(Math.floor(sec / 60)).padStart(2, '0');
        const ss = String(sec % 60).padStart(2, '0');
        uptimeEl.textContent = `${mm}:${ss}`;
    }, 1000);

    /* ── 启动 ─────────────────────────────────────────── */

    fit();
    seed();

    if (reduceMotion) {
        draw(performance.now()); // 画一帧静态的，不循环
    } else {
        requestAnimationFrame(draw);
    }

    window.addEventListener('resize', () => {
        fit();
        seed();
    });
})();
