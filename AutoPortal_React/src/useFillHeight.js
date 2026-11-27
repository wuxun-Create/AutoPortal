import {useEffect, useState} from 'react';

/**
 * 让某个滚动区的高度正好铺到窗口底部。
 *
 * 之前用固定像素（520 / 460），窗口一大下面就空出一大片。
 * 这里按"该元素距顶部的距离"算：height = 窗口高 − 顶部偏移 − 底部留白，
 * 窗口缩放、换字号、切页面都会重新量一次。
 *
 * 传进来的是 ScrollableArea 的 ref（它指向滚动视口本身）。
 */
export function useFillHeight(ref, {bottomGap = 28, min = 240, fallback = 520} = {}) {
  const [height, setHeight] = useState(fallback);

  useEffect(() => {
    let frame = 0;

    const measure = () => {
      const el = ref.current;
      if (!el) return;
      const top = el.getBoundingClientRect().top;
      if (top <= 0) return;
      const next = Math.max(min, Math.round(window.innerHeight - top - bottomGap));
      setHeight((prev) => (Math.abs(prev - next) > 1 ? next : prev));
    };

    const schedule = () => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        measure();
      });
    };

    // 首帧布局可能还没稳定（字体、卡片入场动画），量两次兜底
    schedule();
    const timer = window.setTimeout(schedule, 160);

    window.addEventListener('resize', schedule);
    const observer = new ResizeObserver(schedule);
    if (ref.current?.parentElement) observer.observe(ref.current.parentElement);

    return () => {
      window.clearTimeout(timer);
      window.removeEventListener('resize', schedule);
      observer.disconnect();
      if (frame) cancelAnimationFrame(frame);
    };
  }, [ref, bottomGap, min]);

  return height;
}