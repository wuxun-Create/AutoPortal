/**
 * 自定义提示条（对应需求 8：右上角滑入 + 底部进度条倒计时 + Esc 一键清空）。
 *
 * 为什么不用 Astryx 的 useToast：它的位置和结构由组件内定，右下角、无倒计时条，
 * 也没有"全部清空"的入口。这里在自己的一层 DOM 里实现，视觉仍用主题 token。
 */

const LAYER_ID = 'ap-toast-layer';
const STYLE_ID = 'ap-toast-style';

const CSS = `
.ap-toast-layer {
  position: fixed;
  top: 16px;
  right: 16px;
  z-index: 9999;
  display: flex;
  flex-direction: column;
  gap: 8px;
  width: min(360px, calc(100vw - 32px));
  pointer-events: none;
}

.ap-toast {
  pointer-events: auto;
  display: flex;
  gap: 10px;
  align-items: flex-start;
  padding: 12px 14px 14px;
  border-radius: var(--radius-element, 10px);
  background: var(--color-background-surface, #1b2130);
  color: var(--color-text-primary, #fff);
  border: 1px solid color-mix(in srgb, var(--color-text-primary) 14%, transparent);
  box-shadow: 0 10px 30px color-mix(in srgb, #000 32%, transparent);
  position: relative;
  overflow: hidden;
}

.ap-toast[data-type="error"] {
  border-color: color-mix(in srgb, var(--color-text-error, #ff6b81) 55%, transparent);
}

.ap-toast-body { flex: 1; min-width: 0; }
.ap-toast-title { font-weight: 600; font-size: 14px; line-height: 1.35; }
.ap-toast-desc {
  margin-top: 2px;
  font-size: 12px;
  line-height: 1.45;
  color: var(--color-text-secondary, rgba(255,255,255,.7));
  word-break: break-word;
}

.ap-toast-close {
  border: 0;
  background: transparent;
  color: inherit;
  opacity: .55;
  cursor: pointer;
  font-size: 16px;
  line-height: 1;
  padding: 2px 4px;
  border-radius: 6px;
}
.ap-toast-close:hover { opacity: 1; background: color-mix(in srgb, currentColor 12%, transparent); }

/* 底部倒计时条 */
.ap-toast-bar {
  position: absolute;
  left: 0; right: 0; bottom: 0;
  height: 2px;
  transform-origin: left center;
  background: var(--color-accent, #7c5cff);
}
@keyframes ap-toast-shrink { from { transform: scaleX(1); } to { transform: scaleX(0); } }
`;

function ensureLayer() {
  if (!document.getElementById(STYLE_ID)) {
    const style = document.createElement('style');
    style.id = STYLE_ID;
    style.textContent = CSS;
    document.head.appendChild(style);
  }
  let layer = document.getElementById(LAYER_ID);
  if (!layer) {
    layer = document.createElement('div');
    layer.className = 'ap-toast-layer';
    layer.setAttribute('role', 'region');
    layer.setAttribute('aria-label', '提示');
    document.body.appendChild(layer);
  }
  return layer;
}

const reduced = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

const open = new Set();

export function dismissToast(node, instant = false) {
  if (!node || !node.isConnected) return;
  open.delete(node);
  const done = () => node.remove();
  if (instant || reduced()) {
    done();
    return;
  }
  // 出场比入场快（skill 的规则：exit faster than enter）
  node.animate(
    [
      {opacity: 1, transform: 'translateX(0)'},
      {opacity: 0, transform: 'translateX(10px)'},
    ],
    {duration: 180, easing: 'cubic-bezier(0.4, 0, 1, 1)'},
  ).finished.then(done).catch(done);
}

export function clearToasts() {
  Array.from(open).forEach((node) => dismissToast(node));
}

export function showToast({title, description, type = 'info', duration = 4200} = {}) {
  if (typeof document === 'undefined' || !title) return;
  const layer = ensureLayer();

  const node = document.createElement('div');
  node.className = 'ap-toast';
  node.dataset.type = type;

  const body = document.createElement('div');
  body.className = 'ap-toast-body';
  const titleEl = document.createElement('div');
  titleEl.className = 'ap-toast-title';
  titleEl.textContent = title;
  body.appendChild(titleEl);
  if (description) {
    const descEl = document.createElement('div');
    descEl.className = 'ap-toast-desc';
    descEl.textContent = description;
    body.appendChild(descEl);
  }

  const close = document.createElement('button');
  close.type = 'button';
  close.className = 'ap-toast-close';
  close.setAttribute('aria-label', '关闭提示');
  close.textContent = '×';
  close.addEventListener('click', () => dismissToast(node));

  node.append(body, close);

  const isError = type === 'error';
  let bar = null;
  if (!isError) {
    bar = document.createElement('div');
    bar.className = 'ap-toast-bar';
    bar.style.animation = `ap-toast-shrink ${duration}ms linear forwards`;
    node.appendChild(bar);
  }

  layer.appendChild(node);
  open.add(node);

  // 入场：右上角滑入（300–400ms，ease-out）
  if (!reduced()) {
    node.animate(
      [
        {opacity: 0, transform: 'translateX(18px) translateY(-4px)'},
        {opacity: 1, transform: 'translateX(0) translateY(0)'},
      ],
      {duration: 320, easing: 'cubic-bezier(0.22, 1, 0.36, 1)'},
    );
  }

  if (!isError) window.setTimeout(() => dismissToast(node), duration);
  return node;
}

/** Esc：一键清空 */
export function bindToastEscape() {
  if (window.__apToastEscBound) return;
  window.__apToastEscBound = true;
  window.addEventListener(
    'keydown',
    (event) => {
      if (event.key === 'Escape') clearToasts();
    },
    true,
  );
}