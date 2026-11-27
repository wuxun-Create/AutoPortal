import {useEffect, useRef} from 'react';
import {writeClipboard} from './clipboard.js';

/**
 * 右键拖拽框选 → 松手自动复制（日志 / 诊断面板共用）。
 *
 * 为什么不用原生 Selection：
 * 日志行是「时间 / 级别 / 内容」三列 flex，`caretRangeFromPoint` 在列之间的命中很不稳定，
 * 拖半天 selection 还是空的。这里改成**按行命中**：
 *
 *   · 右键按下：找出落点在哪个行矩形里，记为起点，整行高亮
 *   · 按住移动：实时算终点行，区间内整行高亮（上下反向拖都行）
 *   · 松手：把这些行拼成文本写进剪贴板，并提示复制了多少行
 *   · 右键单击（没拖）：只复制落点那一行
 *
 * 行元素默认取 `[data-log-line]`；没有标记时退化成"滚动区里第一层容器的子元素"，
 * 这样诊断报告那种纯文本列表也能直接用。
 */

const ROW_ATTR = '[data-log-line]';
const HIGHLIGHT = 'rgba(124, 92, 255, .22)';
const oneLine = (el) => el.innerText.replace(/\s*\n\s*/g, ' ').trim();

export function useRightDragCopy(hostElement, {onCopied} = {}) {
  const callbackRef = useRef(onCopied);
  callbackRef.current = onCopied;

  useEffect(() => {
    const host = hostElement;
    if (!host) return undefined;

    let dragging = false;
    let startIndex = -1;
    let endIndex = -1;
    let rows = [];

    const collectRows = () => {
      let list = Array.from(host.querySelectorAll(ROW_ATTR));
      if (!list.length) {
        // 没有标记的列表（诊断报告）：取滚动区里最内层容器的直接子元素
        const inner = host.firstElementChild?.firstElementChild ?? host.firstElementChild;
        list = inner ? Array.from(inner.children) : [];
      }
      return list.filter((el) => el.innerText && el.innerText.trim());
    };

    const indexAt = (x, y) => {
      for (let i = 0; i < rows.length; i += 1) {
        const rect = rows[i].getBoundingClientRect();
        if (y >= rect.top && y <= rect.bottom && x >= rect.left - 8 && x <= rect.right + 8) return i;
      }
      // 落在行与行之间的空隙：找纵向最近的一行
      let best = -1;
      let bestDist = Infinity;
      for (let i = 0; i < rows.length; i += 1) {
        const rect = rows[i].getBoundingClientRect();
        const dist = y < rect.top ? rect.top - y : y - rect.bottom;
        if (dist < bestDist) {
          bestDist = dist;
          best = i;
        }
      }
      return best;
    };

    const paint = () => {
      rows.forEach((row, i) => {
        const picked = startIndex >= 0 && i >= Math.min(startIndex, endIndex) && i <= Math.max(startIndex, endIndex);
        row.style.backgroundColor = picked ? HIGHLIGHT : '';
        row.style.borderRadius = picked ? '6px' : '';
      });
    };

    const clear = () => {
      rows.forEach((row) => {
        row.style.backgroundColor = '';
        row.style.borderRadius = '';
      });
    };

    const stat = (key) => {
      const box = (window.__apRdrag = window.__apRdrag || {down: 0, move: 0, up: 0, copied: 0, attached: 0});
      box[key] = (box[key] || 0) + 1;
    };
    stat('attached');

    const onContextMenu = (event) => event.preventDefault();

    const onPointerDown = (event) => {
      if (event.button !== 2) return;
      event.preventDefault();
      stat('down');

      rows = collectRows();
      if (!rows.length) return;
      const index = indexAt(event.clientX, event.clientY);
      if (index < 0) return;

      dragging = true;
      startIndex = index;
      endIndex = index;
      paint();
      host.style.cursor = 'text';
      try {
        host.setPointerCapture?.(event.pointerId);
      } catch {
        /* 不支持就算了 */
      }
    };

    const onPointerMove = (event) => {
      if (!dragging) return;
      stat('move');
      const index = indexAt(event.clientX, event.clientY);
      if (index >= 0 && index !== endIndex) {
        endIndex = index;
        paint();
      }
    };

    const finish = async (event) => {
      if (!dragging) return;
      dragging = false;
      stat('up');
      host.style.cursor = '';

      const from = Math.min(startIndex, endIndex);
      const to = Math.max(startIndex, endIndex);
      const picked = rows.slice(from, to + 1).map(oneLine).filter(Boolean);
      clear();

      const text = picked.join('\n');
      startIndex = -1;
      endIndex = -1;
      if (!text) return;

      const ok = await writeClipboard(text);
      stat('copied');
      window.__apRdrag.lastText = text;
      callbackRef.current?.(ok, text, picked.length);
    };

    const onKeyDown = (event) => {
      if (event.key !== 'Escape' || !dragging) return;
      dragging = false;
      clear();
      host.style.cursor = '';
    };

    host.addEventListener('contextmenu', onContextMenu);
    host.addEventListener('pointerdown', onPointerDown);
    window.addEventListener('pointermove', onPointerMove);
    window.addEventListener('pointerup', finish);
    window.addEventListener('pointercancel', finish);
    window.addEventListener('keydown', onKeyDown);

    return () => {
      host.removeEventListener('contextmenu', onContextMenu);
      host.removeEventListener('pointerdown', onPointerDown);
      window.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('pointerup', finish);
      window.removeEventListener('pointercancel', finish);
      window.removeEventListener('keydown', onKeyDown);
      host.style.cursor = '';
    };
  }, [hostElement]);
}