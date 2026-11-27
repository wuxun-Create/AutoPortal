import {useCallback, useEffect, useRef, useState} from 'react';
import {call, nowStamp, trimLine, waitForBridge} from './api.js';

const FALLBACK_FONTS = [
  {label: '默认（跟随系统）', value: ''},
  {label: '微软雅黑', value: 'Microsoft YaHei UI'},
  {label: '宋体', value: 'SimSun'},
  {label: '黑体', value: 'SimHei'},
  {label: '楷体', value: 'KaiTi'},
  {label: '等线', value: 'DengXian'},
  {label: '仿宋', value: 'FangSong'},
];

const MAX_LINES = 600;

export function usePortal() {
  const [ready, setReady] = useState(false);
  const [state, setState] = useState(null);
  const [logs, setLogs] = useState([]);
  const [templates, setTemplates] = useState([]);
  const [savedPassword, setSavedPassword] = useState('');
  const [diagLines, setDiagLines] = useState([]);
  const [busy, setBusy] = useState(false);
  const [diagBusy, setDiagBusy] = useState(false);
  const [refreshBusy, setRefreshBusy] = useState(false);
  const [notice, setNotice] = useState(null);
  const [demo, setDemo] = useState([]);
  const [ring, setRing] = useState({value: 0, mode: 'idle', title: '准备就绪', sub: '点「立即连接」开始；也可以直接等开机任务自动执行。'});

  const stateRef = useRef(null);
  stateRef.current = state;
  const pageRef = useRef('home');

  // Ctrl+S：优先用「设置」页当前的表单值，不在设置页就存当前状态
  const saveHandlerRef = useRef(null);
  const registerSaveHandler = useCallback((fn) => {
    saveHandlerRef.current = fn;
    return () => {
      if (saveHandlerRef.current === fn) saveHandlerRef.current = null;
    };
  }, []);

  const say = useCallback((status, title, description) => {
    setNotice({status, title, description, at: Date.now()});
  }, []);

  const applyState = useCallback((patch) => {
    setState((prev) => {
      if (!prev) return prev;
      const fonts = patch?.fonts && patch.fonts.length ? patch.fonts : prev.fonts;
      return {...prev, ...patch, fonts};
    });
  }, []);

  /* ------------------------------------------------------------ 事件 */
  const onEvent = useCallback(
    (payload) => {
      const {event, data} = payload || {};
      if (!event) return;
      if (event === 'log') {
        const line = trimLine(data);
        const entry = {...line, stamp: line.stamp || nowStamp()};
        setLogs((prev) => {
          // 同一行（时间+级别+内容）贴着重复时丢掉：文件快照 + 实时事件有可能各来一次
          const last = prev[prev.length - 1];
          if (last && last.stamp === entry.stamp && last.message === entry.message && last.level === entry.level) {
            return prev;
          }
          return [...prev.slice(-MAX_LINES + 1), entry];
        });
      } else if (event === 'busy') {
        setBusy(Boolean(data));
      } else if (event === 'result') {
        setBusy(false);
        if (data?.state) applyState(data.state);
        const ok = Boolean(data?.success);
        setRing({
          value: ok ? 100 : 38,
          mode: ok ? 'ok' : 'fail',
          title: data?.message || (ok ? '连接成功' : '连接失败'),
          sub: ok ? '认证流程完成；需要再来一次就点「立即连接」。' : (data?.detail || '详情见日志与 logs 目录。'),
        });
        say(ok ? 'success' : 'error', data?.message || (ok ? '连接成功' : '连接失败'), ok ? '认证流程完成。' : data?.detail);
      } else if (event === 'state') {
        if (data?.version) applyState(data);
      } else if (event === 'test') {
        setState((prev) => (prev ? {...prev, online: Boolean(data?.online)} : prev));
        if (!data?.quiet) {
          say(data?.online ? 'success' : 'warning', data?.online ? '网络已连通' : '还没认证', '204 探针' + (data?.online ? '通过' : '未通过'));
        }
      } else if (event === 'diagnose_start') {
        setDiagLines([]);
      } else if (event === 'diagnose_progress') {
        setNotice({status: 'info', title: '诊断进行中', description: data?.text || '处理中…', at: Date.now()});
      } else if (event === 'diagnose') {
        setDiagLines((data?.lines || []).map((l) => ({level: String(l.level || 'text').toLowerCase(), text: l.text || ''})));
      }
    },
    [applyState, say],
  );

  useEffect(() => {
    let timer = 0;
    let stopped = false;
    (async () => {
      const api = await waitForBridge();
      if (!api || stopped) {
        if (!stopped) say('error', '没有连上 Python 后端', '请从 exe 或 python 启动。');
        return;
      }
      const st = await call('bootstrap');
      if (!st?.version) {
        say('error', '后端没有返回状态', '请查看 logs 目录。');
        return;
      }
      setState(st);
      setLogs((st.logs || []).map(trimLine));
      setRing({
        value: 0,
        mode: 'idle',
        title: '准备就绪',
        sub: '点「立即连接」开始；也可以直接等开机任务自动执行。',
      });
      setReady(true);
      // 挂载时后端还没连上，那次取模板会返回空；这里补一次
      refreshTemplates();
      if (st.hasPassword) loadPassword();
      call('test_network', true);
      const repaired = await call('ensure_autostart');
      if (repaired?.task) {
        applyState({task: repaired.task});
        if (repaired.repaired && repaired.task.installed) say('success', '开机自启已自动补装', repaired.task.summary);
        else if (repaired.repaired) say('warning', '开机自启没能装成功', '见日志。');
      }
      if (st.demo?.length) setDemo(st.demo);
      timer = window.setInterval(async () => {
        const items = await call('poll_events');
        if (Array.isArray(items)) items.forEach(onEvent);
      }, 280);
    })();
    return () => {
      stopped = true;
      window.clearInterval(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /* ------------------------------------------------------------ 动作 */
  const connect = useCallback(
    async (fillOnly = false) => {
      if (busy) return;
      setBusy(true);
      setRing({value: 72, mode: 'run', title: '正在连接…', sub: '正在打开认证页并填写表单，请稍候。'});
      const res = await call('login', Boolean(fillOnly));
      if (res && res.ok === false) {
        setBusy(false);
        setRing({value: 0, mode: 'idle', title: '准备就绪', sub: '点「立即连接」开始。'});
        say('error', res.message || '无法开始', res.needSettings ? '请先在「设置」里填账号密码。' : null);
      }
    },
    [busy, say],
  );

  const testNetwork = useCallback(async () => {
    say('info', '正在测试网络…', '204 探针');
    await call('test_network', false);
  }, [say]);

  const runDiagnose = useCallback(async () => {
    setDiagLines([]);
    setDiagBusy(true);
    await call('diagnose');
    // 结果走事件；这里只负责把按钮的 loading 关掉
    window.setTimeout(() => setDiagBusy(false), 800);
  }, []);

  const refreshState = useCallback(async () => {
    setRefreshBusy(true);
    try {
      await call('refresh');
      await call('test_network', true);
      await refreshLogsRef.current?.();
    } finally {
      setRefreshBusy(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const refreshLogsRef = useRef(null);

  const refreshLogs = useCallback(async () => {
    const res = await call('logs');
    if (Array.isArray(res?.lines)) setLogs(res.lines.map(trimLine));
  }, []);

  const saveNow = useCallback(async () => {
    if (saveHandlerRef.current) return saveHandlerRef.current();
    const s = stateRef.current?.settings || {};
    return saveSettings({
      url: s.url,
      pageTitle: s.pageTitle,
      username: s.username,
      password: '',
      waitSeconds: String(s.waitSeconds ?? 60),
      maxAttempts: String(s.maxAttempts ?? 4),
      retryDelaySec: String(s.retryDelaySec ?? 30),
      closeWaitSeconds: String(s.closeWaitSeconds ?? 8),
      delaySeconds: String(s.delaySeconds ?? 20),
      closeBrowserPolicy: s.closeBrowserPolicy || 'auto',
      headlessBrowser: Boolean(s.headlessBrowser),
      templateId: s.templateId || '',
      fontFamily: s.fontFamily || '',
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /* ------------------------------------------------------------ 免责声明 */
  const acceptDisclaimer = useCallback(async () => {
    const res = await call('accept_disclaimer');
    if (res?.state) applyState(res.state);
    if (!res?.ok) say('error', '没能保存确认状态', res?.message || '见日志');
    return Boolean(res?.ok);
  }, [applyState, say]);

  /* ------------------------------------------------------------ 已保存的密码 */
  const loadPassword = useCallback(async () => {
    const res = await call('reveal_password');
    const value = res?.ok ? String(res.password || '') : '';
    setSavedPassword(value);
    return value;
  }, []);

  /* ------------------------------------------------------------ 账号模板 */
  const refreshTemplates = useCallback(async () => {
    const res = await call('list_templates');
    if (Array.isArray(res?.items)) setTemplates(res.items);
    return res?.items || [];
  }, []);

  useEffect(() => {
    refreshTemplates();
  }, [refreshTemplates]);

  const saveTemplate = useCallback(
    async (payload) => {
      const res = await call('save_template', payload);
      if (Array.isArray(res?.items)) setTemplates(res.items);
      say(res?.ok ? 'success' : 'error', res?.ok ? '模板已保存' : '模板没存上', res?.message);
      return res || {ok: false};
    },
    [say],
  );

  const applyTemplate = useCallback(
    async (templateId) => {
      if (!templateId) return false;
      const res = await call('apply_template', templateId);
      if (Array.isArray(res?.items)) setTemplates(res.items);
      if (res?.state) applyState(res.state);
      say(res?.ok ? 'success' : 'error', res?.ok ? '已套用模板' : '套用失败', res?.message);
      return Boolean(res?.ok);
    },
    [applyState, say],
  );

  const deleteTemplate = useCallback(
    async (templateId) => {
      const res = await call('delete_template', templateId);
      if (Array.isArray(res?.items)) setTemplates(res.items);
      say(res?.ok ? 'info' : 'error', res?.ok ? '模板已删除' : '删除失败', res?.message);
      return Boolean(res?.ok);
    },
    [say],
  );

  const saveSettings = useCallback(
    async (payload) => {
      const next = {...payload};
      if (next.password && savedPassword && next.password === savedPassword) next.password = '';
      const res = await call('save', next);
      if (res?.state) applyState(res.state);
      if (!res || res.ok) say('success', '配置已保存', payload?.password ? '密码已加密保存（DPAPI）。' : null);
      else say('error', '保存失败', (res.errors || []).join('；') || res.message);
      return res;
    },
    [applyState, say, savedPassword],
  );

  const toggleSetting = useCallback(
    async (key, value) => {
      applyState({settings: {...stateRef.current.settings, [key]: value}});
      const res = await call('save', {[key]: value});
      if (res?.state) applyState(res.state);
    },
    [applyState],
  );

  const toggleAutostart = useCallback(
    async (value) => {
      const res = await call(value ? 'install_task' : 'remove_task');
      if (res?.task) applyState({task: res.task, settings: {...stateRef.current.settings, autoStart: Boolean(res.task.installed)}});
      if (value && !res?.task?.installed) say('error', '开机自启没能装成功', res?.task?.summary);
      else say('success', value ? '已开启开机自启' : '已关闭开机自启', res?.task?.summary);
    },
    [applyState, say],
  );

  const switchTheme = useCallback(
    async (theme) => {
      applyState({theme});
      await call('set_theme', theme);
    },
    [applyState],
  );

  const uploadFont = useCallback(async () => {
    const res = await call('upload_font');
    if (!res || res.ok === false) {
      say('warning', '没有安装字体', res?.message);
      return;
    }
    applyState({fonts: res.fonts, settings: {...stateRef.current.settings, fontFamily: res.family, fontFile: res.file}});
    say('success', `已安装并启用字体：${res.family}`, '只在程序内生效。');
  }, [applyState, say]);

  const deleteFont = useCallback(
    async (family) => {
      const res = await call('delete_font', family);
      if (!res || res.ok === false) {
        say('warning', '删除失败', res?.message);
        return;
      }
      applyState({fonts: res.fonts});
      say('success', `已删除字体：${family}`, null);
    },
    [applyState, say],
  );

  const resetFont = useCallback(async () => {
    await call('set_font', '');
    applyState({settings: {...stateRef.current.settings, fontFamily: ''}});
    say('success', '已恢复默认字体', null);
  }, [applyState, say]);

  const fontOptions = (state?.fonts || []).length
    ? [{label: '默认（跟随系统）', value: ''}].concat(
        state.fonts.map((f) => ({
          label: f.kind === 'user' ? `${f.display}（自定义）` : f.display,
          value: f.value,
        })),
      )
    : FALLBACK_FONTS;

  return {
    ready,
    demo,
    diagBusy,
    refreshBusy,
    state,
    logs,
    diagLines,
    busy,
    notice,
    ring,
    setNotice,
    setRing,
    setPage: (p) => {
      pageRef.current = p;
      call('js_report', {page: p, at: nowStamp()});
    },
    registerSaveHandler,
    actions: {
      saveNow,
      connect,
      testNetwork,
      runDiagnose,
      refreshLogs,
      refreshState,
      saveSettings,
      toggleSetting,
      toggleAutostart,
      switchTheme,
      uploadFont,
      deleteFont,
      resetFont,
      loadPassword,
      acceptDisclaimer,
      refreshTemplates,
      saveTemplate,
      applyTemplate,
      deleteTemplate,
      openPortal: () => call('open_portal'),
      openFolder: (kind) => call('open_folder', kind),
      clearLogs: async () => {
        // 只清界面显示，日志文件保留（与旧版一致）
        setLogs([]);
        say('info', '已清空显示', '日志文件仍在 logs 目录里。');
      },
      uninstall: () => call('uninstall'),
      quit: () => call('quit'),
    },
    fontOptions,
    templates,
    savedPassword,
  };
}