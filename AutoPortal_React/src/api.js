/** pywebview 桥：所有 UI 动作都走 ApiProxy.call(method, args) */
export function bridge() {
  return (typeof window !== 'undefined' && window.pywebview && window.pywebview.api) || null;
}

export async function call(method, ...args) {
  const api = bridge();
  if (!api) return {ok: false, message: '后端还没准备好'};
  try {
    const result =
      typeof api[method] === 'function' ? await api[method](...args) : await api.call(method, args);
    return result ?? null;
  } catch (err) {
    return {ok: false, message: String(err)};
  }
}

export function waitForBridge(timeoutMs = 20000) {
  return new Promise((resolve) => {
    const started = Date.now();
    const tick = () => {
      const api = bridge();
      if (api && (api.call || api.bootstrap)) {
        resolve(api);
        return;
      }
      if (Date.now() - started > timeoutMs) {
        resolve(null);
        return;
      }
      window.setTimeout(tick, 100);
    };
    tick();
  });
}

export const nowStamp = () => {
  const d = new Date();
  const p = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
};

export const trimLine = (item) => ({
  level: String(item?.level || 'INFO').toUpperCase(),
  stamp: item?.stamp || '',
  message: item?.message || item?.text || '',
});