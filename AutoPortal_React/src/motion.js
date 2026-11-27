/**
 * 动效小工具：页面入场 + 图标微动效。
 * 统一走 Web Animations API，并且一律只动 transform —— 在 WebView2 上动 opacity
 * 偶尔会卡在中间帧发灰；顺便都尊重系统的「减少动态效果」。
 */

export const reducedMotion = () =>
  typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

/**
 * 页面入场：只动 transform，不碰 opacity —— 淡入在 WebView2 上偶尔会卡在中间帧发灰。
 * 180ms、位移 4px，够用且不抢戏。
 */
export function apPageAnimation(el) {
  if (!el || reducedMotion()) return;
  el.animate(
    [
      {transform: 'translateY(4px)'},
      {transform: 'translateY(0)'},
    ],
    {duration: 180, easing: 'cubic-bezier(0.2, 0.8, 0.2, 1)', fill: 'none'},
  );
}

/** 图标微动效：切换时小弹一下 / 图标按钮转一圈 */
export function apIconPop(el) {
  if (!el || reducedMotion()) return;
  el.animate(
    [{transform: 'scale(1)'}, {transform: 'scale(1.18)'}, {transform: 'scale(1)'}],
    {duration: 320, easing: 'cubic-bezier(0.34, 1.56, 0.5, 1)'},
  );
}

export function apIconSpin(el) {
  if (!el || reducedMotion()) return;
  el.animate([{transform: 'rotate(0deg)'}, {transform: 'rotate(180deg)'}], {
    duration: 340,
    easing: 'cubic-bezier(0.34, 1.56, 0.5, 1)',
  });
}
