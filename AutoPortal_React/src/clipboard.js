/**
 * 统一剪贴板写入。
 *
 * WebView2 里 `navigator.clipboard.writeText` 有时会被拒（没有焦点、权限问题），
 * 以前各处 `.catch(() => {})` 一吞了事，用户只会觉得"点了没反应"。
 * 这里先走标准 API，失败退回隐藏 textarea + execCommand，再把成功与否返回给调用方显示提示。
 */
export async function writeClipboard(text) {
  const value = String(text ?? '');
  if (!value) return false;

  try {
    await navigator.clipboard.writeText(value);
    return true;
  } catch {
    try {
      const area = document.createElement('textarea');
      area.value = value;
      area.setAttribute('readonly', '');
      area.style.position = 'fixed';
      area.style.top = '-1000px';
      area.style.opacity = '0';
      document.body.appendChild(area);
      area.select();
      const ok = document.execCommand('copy');
      area.remove();
      return ok;
    } catch {
      return false;
    }
  }
}

/** 复制若干行，并把结果做成一条提示 */
export async function copyLines(lines, {label = '行', onResult} = {}) {
  const text = (lines || []).filter(Boolean).join('\n');
  const ok = await writeClipboard(text);
  onResult?.(ok, text, (lines || []).filter(Boolean).length, label);
  return ok;
}