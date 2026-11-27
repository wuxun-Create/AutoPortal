/**
 * 视觉动效层（对应需求里的 11 条）。
 *
 * 原则：
 * · 全部走 CSS 变量 / 主题 token，不写死色值；
 * · 布局仍由 Astryx 组件负责，这里只加「背景层 + 交互反馈」；
 * · 避免 backdrop-filter / mask-image / drop-shadow —— WebView2 合成层容易丢帧白屏；
 * · 统一尊重 prefers-reduced-motion。
 */

const STYLE_ID = 'ap-effects-style';

/** 页面内容底部与窗口之间保留的空隙，量高度时减掉 */
// AppShell 底部还有 24px contentPadding，容器高度要扣掉它，否则会多出一条滚动条；
// 背景层自己用负的 bottom 溢出到那块内边距上，铺满到窗口底边。
const BOTTOM_GAP = 24;
const BLEED = 180;

const CSS = `
/* 内容层压在光斑之上 */
#root { position: relative; z-index: 2; }

/* ---------------------------------------------------------------- 2) 网格漂移 */
@keyframes ap-grid-drift {
  from { background-position: 0 0, 0 0; }
  to   { background-position: 32px 32px, 32px 32px; }
}
.ap-bg-grid {
  position: absolute;
  inset: 0 0 calc(-1 * 180px) 0;
  z-index: -1;
  pointer-events: none;
  background-image:
    linear-gradient(to right, color-mix(in srgb, var(--color-text-primary) 10%, transparent) 1px, transparent 1px),
    linear-gradient(to bottom, color-mix(in srgb, var(--color-text-primary) 10%, transparent) 1px, transparent 1px);
  background-size: 32px 32px, 32px 32px;
  animation: ap-grid-drift 38s linear infinite;
  opacity: .55;
}
/* 边缘用径向渐变淡出（不用 mask-image，避免合成层问题） */
.ap-bg-veil {
  position: absolute;
  inset: 0 0 calc(-1 * 180px) 0;
  z-index: -1;
  pointer-events: none;
  /* 只做轻微暗角：以前 62% 就开始往纯色压，底部整片变成"另一种背景" */
  background: radial-gradient(circle at 50% 30%,
    transparent 0%,
    transparent 58%,
    color-mix(in srgb, var(--color-background-body) 26%, transparent) 100%);
}

/* 全局：桌面窗口里页面本身不该出现第二根原生滚动条 */
html, body, #root { overflow: hidden !important; }

/* 密码框背景里的圆点：默认字距太散（Figtree 里 • 有 5.7px），收紧一点 */
input[autocomplete="new-password"]::placeholder {
  /* 圆点在不同字体里宽度差很多：Figtree 5.7px、仿宋 14px —— 用界面字体就会散成一片。
     这里固定成 Segoe UI（西文点最窄的系统字体），再收一点字距，中文提示字走系统回退不受影响。 */
  font-family: "Segoe UI", "Microsoft YaHei UI", sans-serif;
  letter-spacing: -1.6px;
}

/* ---------------------------------------------------------------- 4) 按钮光斑 */
.ap-spot { position: relative; overflow: hidden; }
.ap-spot::after {
  content: "";
  position: absolute;
  inset: 0;
  pointer-events: none;
  opacity: 0;
  transition: opacity .18s ease;
  background: radial-gradient(140px circle at var(--ap-mx, 50%) var(--ap-my, 50%),
    color-mix(in srgb, var(--color-text-primary) 22%, transparent), transparent 65%);
}
.ap-spot:hover::after { opacity: 1; }

/* ---------------------------------------------------------------- 3) 卡片倾斜 */
.ap-tilt {
  transform-style: preserve-3d;
  transition: transform .45s cubic-bezier(.22, 1, .36, 1);
  will-change: transform;
}

/* ---------------------------------------------------------------- 7) 日志行入场 */
/* 只给"新到的那几行"用：200ms，位移 6px，高亮 14%→0，太快会闪、太慢会滞后 */
@keyframes ap-log-in {
  0%   { opacity: .45; transform: translateX(-6px); background-color: color-mix(in srgb, var(--color-accent) 14%, transparent); }
  55%  { opacity: 1;   transform: translateX(0);    background-color: color-mix(in srgb, var(--color-accent) 6%, transparent); }
  100% { opacity: 1;   transform: none;             background-color: transparent; }
}
.ap-log-line {
  animation: ap-log-in .2s cubic-bezier(0.2, 0.8, 0.2, 1) backwards;
  border-radius: 6px;
}

/* ---------------------------------------------------------------- 9) 骨架 shimmer */
@keyframes ap-shimmer {
  from { background-position: 140% 0; }
  to   { background-position: -40% 0; }
}
.ap-skeleton {
  border-radius: 6px;
  background-image: linear-gradient(90deg,
    color-mix(in srgb, var(--color-text-primary) 6%, transparent) 25%,
    color-mix(in srgb, var(--color-text-primary) 16%, transparent) 37%,
    color-mix(in srgb, var(--color-text-primary) 6%, transparent) 63%);
  background-size: 300% 100%;
  animation: ap-shimmer 1.4s ease infinite;
}

/* ---------------------------------------------------------------- 10) 状态脉冲 */
@keyframes ap-ping {
  0%   { box-shadow: 0 0 0 0 color-mix(in srgb, var(--color-accent) 55%, transparent); }
  70%  { box-shadow: 0 0 0 8px transparent; }
  100% { box-shadow: 0 0 0 0 transparent; }
}
.ap-pulse { animation: ap-ping 1.9s ease-out infinite; }

/* 10b) 状态点扩散脉冲（SVG 圆，用 transform 缩放） */
@keyframes ap-dot-ping {
  0%   { transform: scale(1);   opacity: .65; }
  70%  { transform: scale(2.6); opacity: 0; }
  100% { transform: scale(2.6); opacity: 0; }
}
.ap-dot-ping {
  transform-box: fill-box;
  transform-origin: center;
  animation: ap-dot-ping 1.8s ease-out infinite;
}

/* ---------------------------------------------------------------- 5) 表盘 */
.ap-gauge-needle { transition: transform .85s cubic-bezier(.34, 1.4, .5, 1); transform-origin: center; }
.ap-gauge-arc { transition: stroke-dashoffset .9s cubic-bezier(.22, 1, .36, 1); }

@media (prefers-reduced-motion: reduce) {
  .ap-bg-grid, .ap-log-line, .ap-skeleton, .ap-pulse, .ap-dot-ping { animation: none !important; }
  .ap-tilt { transition: none !important; }
}
`;

export function installEffects() {
  if (typeof document === 'undefined') return;
  if (!document.getElementById(STYLE_ID)) {
    const style = document.createElement('style');
    style.id = STYLE_ID;
    style.textContent = CSS;
    document.head.appendChild(style);
  }

  // 背景层（网格 + 边缘淡出）
}

/** 2) 网格：挂进内容容器，卡片缝隙里可见 */
export function mountGrid(container) {
  if (!container) return;

  // 真正的画布是 AppShell 的内容区（.astryx-layout-content）：它自己有一层底色，
  // 页面 Section 只占它的一部分，Section 之外的边就露出那层纯色 —— 也就是"两种背景"。
  // 所以直接把网格画在内容区上，位置对齐 Section，一次铺满整块画布。
  const canvas = container.closest('.astryx-layout-content') || container;
  const PAINTED = 'apGridPainted';

  const paint = () => {
    if (canvas.dataset[PAINTED]) return;
    canvas.dataset[PAINTED] = '1';
    canvas.style.backgroundImage = [
      // 轻暗角
      'radial-gradient(circle at 50% 30%, transparent 0%, transparent 58%, color-mix(in srgb, var(--color-background-body) 26%, transparent) 100%)',
      // 网格（1px 线，32px 一格）
      'linear-gradient(to right, color-mix(in srgb, var(--color-text-primary) 6%, transparent) 1px, transparent 1px)',
      'linear-gradient(to bottom, color-mix(in srgb, var(--color-text-primary) 6%, transparent) 1px, transparent 1px)',
    ].join(',');
    canvas.style.backgroundSize = 'auto, 32px 32px, 32px 32px';
    canvas.style.backgroundRepeat = 'no-repeat, repeat, repeat';
  };

  const align = () => {
    const canvasRect = canvas.getBoundingClientRect();
    const rect = container.getBoundingClientRect();
    // 让网格与 Section 的左上角对齐，切页时线条不会跳
    canvas.style.backgroundPosition = `0 0, ${Math.round(rect.left - canvasRect.left)}px ${Math.round(rect.top - canvasRect.top)}px, ${Math.round(rect.left - canvasRect.left)}px ${Math.round(rect.top - canvasRect.top)}px`;
  };

  paint();
  align();

  if (!container.dataset.gridFitted) {
    container.dataset.gridFitted = '1';
    window.addEventListener('resize', align);
    const observer = new ResizeObserver(() => align());
    observer.observe(canvas);
    container.__apAlign = align;
  }
}

/** 3) 卡片倾斜：指针在卡片内移动时按位置算 rotateX/rotateY，离开回正 */
export function bindTilt(root = document) {
  root.querySelectorAll('[data-tilt]').forEach((card) => {
    if (card.dataset.tiltBound) return;
    card.dataset.tiltBound = '1';
    card.classList.add('ap-tilt');
    card.addEventListener('pointermove', (event) => {
      if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return;
      const rect = card.getBoundingClientRect();
      const px = (event.clientX - rect.left) / rect.width - 0.5;
      const py = (event.clientY - rect.top) / rect.height - 0.5;
      card.style.transform = `perspective(900px) rotateX(${(-py * 4).toFixed(2)}deg) rotateY(${(px * 5).toFixed(2)}deg) translateY(-2px)`;
    });
    card.addEventListener('pointerleave', () => {
      card.style.transform = '';
    });
  });
}

/** 4) 按钮光斑：所有可点元素都绑，指针位置写进 CSS 变量 */
const SPOT_SELECTOR = 'button, a[href], [role="button"], [data-spot]';

export function bindSpotlight(root = document) {
  root.querySelectorAll(SPOT_SELECTOR).forEach((el) => {
    if (el.dataset.spotBound) return;
    el.dataset.spotBound = '1';
    el.classList.add('ap-spot');
    el.addEventListener('pointermove', (event) => {
      const rect = el.getBoundingClientRect();
      el.style.setProperty('--ap-mx', `${(event.clientX - rect.left).toFixed(0)}px`);
      el.style.setProperty('--ap-my', `${(event.clientY - rect.top).toFixed(0)}px`);
    });
  });
}

/**
 * 12) Q 弹按压：按下缩一下，松开带过冲回弹（弹簧曲线）。
 * 键盘触发也走同一套（Enter/Space），保证不是只有鼠标有反馈。
 */
const SPRING = 'cubic-bezier(0.34, 1.56, 0.52, 1)';
const SPRING_SELECTOR = '[data-spring], top-nav a, nav a, [role="tab"]';

export function bindSpringy(root = document) {
  root.querySelectorAll(SPRING_SELECTOR).forEach((el) => {
    if (el.dataset.springBound) return;
    el.dataset.springBound = '1';
    el.setAttribute('data-spring-bound', '1');
    el.style.transformOrigin = 'center';

    const press = () => {
      if (reducedMotion()) return;
      el.animate([{transform: 'scale(1)'}, {transform: 'scale(0.92)'}], {
        duration: 90,
        easing: 'cubic-bezier(0.4, 0, 1, 1)',
        fill: 'forwards',
      });
    };
    const release = () => {
      if (reducedMotion()) return;
      el.animate(
        [
          {transform: 'scale(0.92)'},
          {transform: 'scale(1.05)'},
          {transform: 'scale(0.985)'},
          {transform: 'scale(1)'},
        ],
        {duration: 460, easing: SPRING, fill: 'forwards'},
      );
    };

    el.addEventListener('pointerdown', press);
    el.addEventListener('pointerup', release);
    el.addEventListener('pointercancel', release);
    el.addEventListener('pointerleave', () => {
      if (el.matches(':active')) return;
      el.getAnimations().forEach((a) => a.cancel());
      el.style.transform = '';
    });
    el.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' || event.key === ' ') press();
    });
    el.addEventListener('keyup', (event) => {
      if (event.key === 'Enter' || event.key === ' ') release();
    });
  });
}

const reducedMotion = () =>
  typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

/**
 * 7) 日志行入场：只有"真的新到"的行才播动画。
 *
 * 之前的做法是每行挂一次动画，副作用是：首次渲染 37 行、以及每次轮询重渲染，
 * 整片日志都会跟着闪一下。这里按行内容去重，首屏整批直接标记为 static，
 * 之后新增的行才走 ap-log-in（200ms）。
 */
const seenLines = new Set();
let logPrimed = false;

export function markLogLines(root) {
  if (!root) return;
  const rows = Array.from(root.querySelectorAll('[data-log-line]'));
  if (!rows.length) return;
  const fresh = [];

  rows.forEach((el) => {
    if (el.dataset.logBound) return;
    el.dataset.logBound = '1';
    const key = `${el.textContent || ''}`;
    if (seenLines.has(key)) {
      el.classList.add('ap-log-line--static');
      return;
    }
    seenLines.add(key);
    if (!logPrimed) {
      // 首屏已存在的行：只登记，不播动画
      el.classList.add('ap-log-line--static');
      return;
    }
    fresh.push(el);
  });

  if (rows.length) logPrimed = true;

  // 一次进来多行时给一点点错位，避免整齐地"齐步走"
  fresh.slice(-6).forEach((el, index) => {
    el.classList.add('ap-log-line');
    if (fresh.length > 1) el.style.animationDelay = `${Math.min(index, 5) * 25}ms`;
  });

  // 去重集合别无限长：只留最近 600 条
  if (seenLines.size > 600) {
    const overflow = seenLines.size - 600;
    let dropped = 0;
    for (const key of seenLines) {
      seenLines.delete(key);
      if (++dropped >= overflow) break;
    }
  }
}

/**
 * 组件是异步渲染的（bootstrap 回来才有卡片），所以在 DOM 变化时自动补绑一次。
 * 不用固定 setTimeout，避免"绑定时元素还不存在"。
 */
export function installAutoBind() {
  if (typeof document === 'undefined' || autoBindTimer) return;
  const run = () => {
    autoBindTimer = 0;
    bindTilt(document);
    bindSpotlight(document);
    bindSpringy(document);
    markLogLines(document);
  };
  observer = new MutationObserver(() => {
    if (autoBindTimer) return;
    autoBindTimer = window.setTimeout(run, 80);
  });
  observer.observe(document.body, {childList: true, subtree: true});
  run();
}

let observer = null;
let autoBindTimer = 0;

export function uninstallEffects() {
  document.getElementById(STYLE_ID)?.remove();
  document.querySelectorAll('.ap-bg-grid, .ap-bg-veil').forEach((el) => el.remove());
  observer?.disconnect();
  observer = null;
}