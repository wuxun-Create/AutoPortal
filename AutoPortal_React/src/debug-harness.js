/**
 * 开发调试自检：`APJS_DEBUG=<名字>` 启动时，界面加载后自动跑一段探测脚本，
 * 结果通过 window.pywebview.api.call('js_report', [...])回传到 logs/js-report.json。
 *
 * 这里只服务于联调 / 回归，普通用户不会触发；从 App.jsx 原样搬过来，行为不变。
 * 原本是二十多个各自判断 portal.state?.debug 的 useEffect，
 * 现在合成一个：同一时刻 debug 只能是一个值，switch 分发等价且省掉一堆空跑的 effect。
 */
import {useEffect} from 'react';
import {showToast} from './toast.js';

/**
 * @param {object} portal usePortal() 返回的状态与动作
 * @param {(page: string) => void} go 切页入口（保留参数以便后续探测需要切页）
 */
export function useDebugHarness(portal, go) {
  useEffect(() => {
    const debug = portal.state?.debug;
    switch (debug) {
      case 'save': {
        // 调试：APJS_DEBUG=save 时启动后自动走一次「保存配置」
        const timer = window.setTimeout(() => {
          const settings = portal.state.settings;
          portal.actions.saveSettings({
            url: settings.url,
            pageTitle: settings.pageTitle,
            username: settings.username,
            password: '',
            waitSeconds: String(settings.waitSeconds ?? 60),
            maxAttempts: String(settings.maxAttempts ?? 4),
            retryDelaySec: String(settings.retryDelaySec ?? 30),
            closeWaitSeconds: String(settings.closeWaitSeconds ?? 8),
            delaySeconds: String(settings.delaySeconds ?? 20),
            closeBrowserPolicy: settings.closeBrowserPolicy || 'auto',
            fontFamily: settings.fontFamily || '',
          });
        }, 1500);
        return () => window.clearTimeout(timer);
      }
      case 'click': {
        // 调试：APJS_DEBUG=click 时，按顺序"真点击"顶部导航，验证点击链路
        const hit = (text) => {
          const link = [...document.querySelectorAll('header a, nav a')].find((el) => el.textContent?.trim() === text);
          link?.click();
        };
        const timers = [
          window.setTimeout(() => hit('设置'), 1500),
          window.setTimeout(() => hit('日志'), 3500),
          window.setTimeout(() => hit('关于'), 5500),
        ];
        return () => timers.forEach(window.clearTimeout);
      }
      case 'font': {
        // 调试：APJS_DEBUG=font 时把字体生效情况回传给后端（logs/js-report.json）
        const timer = window.setTimeout(async () => {
          const settings = portal.state?.settings || {};
          const entry = (portal.state?.fonts || []).find((f) => f.value === settings.fontFamily);
          const faces = [];
          document.fonts?.forEach?.((face) => faces.push(`${face.family}:${face.status}`));
          const probe = {
            fontFamily: settings.fontFamily,
            fontFile: entry?.file || settings.fontFile || '',
            bodyFont: getComputedStyle(document.body).fontFamily,
            headingFont: getComputedStyle(document.querySelector('h1,h2,h3') || document.body).fontFamily,
            faces,
          };
          await portal.actions.report?.('fontProbe', probe);
          await window.pywebview?.api?.call?.('js_report', [{fontProbe: probe}]);
        }, 2500);
        return () => window.clearTimeout(timer);
      }
      case 'keys': {
        const press = (init) => window.dispatchEvent(new KeyboardEvent('keydown', {bubbles: true, ...init}));
        const timers = [
          window.setTimeout(() => press({key: 'd', ctrlKey: true}), 1500),
          window.setTimeout(() => press({key: 's', ctrlKey: true}), 3500),
          window.setTimeout(() => press({key: 'F5'}), 5500),
        ];
        return () => timers.forEach(window.clearTimeout);
      }
      case 'tplsave': {
        // 调试：APJS_DEBUG=tplsave —— 选模板 → 保存配置 → 确认 templateId 落盘
        const wait = (ms) => new Promise((r) => window.setTimeout(r, ms));
        const api = (m, a) => window.pywebview?.api?.call?.(m, a);
        const run = async () => {
          await wait(2600);
          const out = {};
          location.hash = '#settings';
          await wait(900);
          const st = (await api('bootstrap', []))?.settings || {};
          out.templateIdInState = st.templateId || '';
          const triggers = Array.from(document.querySelectorAll('[role="combobox"], [aria-haspopup="listbox"], button[aria-label]'))
            .map((c) => ((c.getAttribute('aria-label') || '') + '|' + (c.innerText || '')).trim());
          out.triggers = triggers.slice(0, 8);
          out.selectedShown = triggers.some((t) => t.includes('__persist2__'));
          await api('js_report', [{tplshow: out}]);
        };
        const timer = window.setTimeout(run, 700);
        return () => window.clearTimeout(timer);
      }
      case 'audit4': {
        // 调试：APJS_DEBUG=audit4 —— 验证修复项：弹窗按需渲染、复制按钮、诊断产出
        const wait = (ms) => new Promise((r) => window.setTimeout(r, ms));
        const btnByText = (text) =>
          Array.from(document.querySelectorAll('button')).find((b) => (b.innerText || '').trim() === text);
        const run = async () => {
          await wait(2400);
          const out = {};
          location.hash = '#home';
          await wait(800);
          const go = btnByText('立即连接');
          out.foundConnect = Boolean(go);
          out.hash = location.hash;
          go?.click();
          await wait(9000);
          const state = await window.pywebview?.api?.call?.('bootstrap', []);
          out.online = state?.online;
          out.lastResult = state?.lastResult?.message || '';
          out.ringText = (document.querySelector('[data-gauge], .ap-gauge')?.innerText || '').slice(0, 40);
          out.bodyHasOnline = document.body.innerText.includes('已在线');
          const net = await window.pywebview?.api?.call?.('test_network', [false]);
          out.testQueued = Boolean(net?.ok);
          await wait(2500);
          out.onlineAfterTest = Boolean(document.body.innerText.includes('在线'));
          await window.pywebview?.api?.call?.('js_report', [{audit6: out}]);
        };
        const timer = window.setTimeout(run, 600);
        return () => window.clearTimeout(timer);
      }
      case 'audit3': {
        // 调试：APJS_DEBUG=audit3 —— 热键、诊断、测试网络、字体切换、按钮清单
        const errors = [];
        const onError = (e) => errors.push(String(e.message || e.reason || e));
        window.addEventListener('error', onError);
        window.addEventListener('unhandledrejection', onError);

        const wait = (ms) => new Promise((r) => window.setTimeout(r, ms));
        const call = (m, a) => window.pywebview?.api?.call?.(m, a);
        const btnByText = (text) =>
          Array.from(document.querySelectorAll('button, a')).find((b) => (b.innerText || '').trim() === text);

        const key = (k, opts = {}) =>
          window.dispatchEvent(new KeyboardEvent('keydown', {key: k, bubbles: true, ...opts}));

        const run = async () => {
          await wait(2000);
          const out = {buttons: {}, hotkeys: {}, api: {}, timings: {}};

          // 启动耗时（导航 → 现在）
          const nav = performance.getEntriesByType('navigation')[0];
          out.timings = {
            domReady: nav ? Math.round(nav.domContentLoadedEventEnd) : null,
            loadEvent: nav ? Math.round(nav.loadEventEnd) : null,
            nowMs: Math.round(performance.now()),
          };

          // 各页按钮清单
          for (const label of ['连接', '设置', '诊断', '日志', '关于']) {
            btnByText(label)?.click();
            await wait(600);
            out.buttons[label] = Array.from(document.querySelectorAll('button'))
              .map((b) => (b.innerText || '').trim())
              .filter(Boolean);
          }

          // 测试网络
          const net = await call('test_network', [true]);
          out.api.testNetwork = {ok: net?.ok, online: net?.online};

          // 诊断（真跑一次）
          const t0 = performance.now();
          const diag = await call('diagnose', []);
          out.api.diagnose = {
            ok: diag?.ok,
            ms: Math.round(performance.now() - t0),
            lines: (diag?.lines || []).length,
            first: (diag?.lines || [])[0]?.text || '',
          };

          // 字体切换：先换成楷体，再还原
          const set1 = await call('set_theme', [{fontFamily: '楷体'}]);
          const set2 = await call('set_theme', [{fontFamily: ''}]);
          out.api.fontSwitch = {to: set1?.ok, back: set2?.ok};

          // 热键
          key('F5');
          await wait(500);
          key('d', {ctrlKey: true});
          await wait(1500);
          key('s', {ctrlKey: true});
          await wait(800);
          key('Escape');
          await wait(300);
          out.hotkeys = {fired: true, hash: location.hash.replace('#', '')};

          // 日志页那排按钮在不在
          btnByText('日志')?.click();
          await wait(600);
          out.buttons['日志页'] = Array.from(document.querySelectorAll('button'))
            .map((b) => (b.innerText || '').trim())
            .filter(Boolean);

          out.errors = errors.slice(0, 6);
          await call('js_report', [{audit3: out}]);
          window.removeEventListener('error', onError);
          window.removeEventListener('unhandledrejection', onError);
        };

        const timer = window.setTimeout(run, 800);
        return () => window.clearTimeout(timer);
      }
      case 'pw': {
        // 调试：APJS_DEBUG=pw —— 验证密码框的「显示密码」开关
        const wait = (ms) => new Promise((r) => window.setTimeout(r, ms));
        const run = async () => {
          await wait(2600);
          location.hash = '#settings';
          await wait(1000);
          const el = document.querySelector('input[autocomplete="new-password"]');
          const cs = el ? getComputedStyle(el) : null;
          const ph = el ? getComputedStyle(el, '::placeholder') : null;
          const ctx = document.createElement('canvas').getContext('2d');
          const phFamily = ph ? ph.fontFamily : (cs ? cs.fontFamily : 'sans-serif');
          const phSize = ph ? ph.fontSize : (cs ? cs.fontSize : '14px');
          if (cs) ctx.font = `${cs.fontStyle} ${cs.fontWeight} ${phSize} ${phFamily}`;
          const dots = el?.placeholder || '';
          const spacing = ph ? parseFloat(ph.letterSpacing) || 0 : 0;
          const charW = ctx.measureText('•').width;
          await window.pywebview?.api?.call?.('js_report', [{
            dots: {
              placeholder: dots,
              count: dots.length,
              charWidth: Number(charW.toFixed(2)),
              letterSpacing: spacing,
              totalWidth: Number(((charW + spacing) * dots.length).toFixed(1)),
              font: phFamily.split(',')[0],
              inputFont: cs?.fontFamily?.split(',')[0] || '',
            },
          }]);
        };
        const timer = window.setTimeout(run, 700);
        return () => window.clearTimeout(timer);
      }
      case 'disc': {
        // 调试：APJS_DEBUG=disc —— 免责声明：是否弹出、Esc 关不关、确认后是否落盘
        const wait = (ms) => new Promise((r) => window.setTimeout(r, ms));
        const btnByText = (text, root = document) =>
          Array.from(root.querySelectorAll('button')).find((b) => (b.innerText || '').trim() === text);

        const run = async () => {
          await wait(2600);
          const out = {};
          const dlg = document.querySelector('dialog[open]');
          out.shown = Boolean(dlg);
          out.text = (dlg?.innerText || '').replace(/\s+/g, ' ').slice(0, 160);
          out.hasConfirm = Boolean(btnByText('确认并开始使用', dlg || document));
          out.hasCopyEmail = Boolean(btnByText('复制作者邮箱', dlg || document));
          out.hasOpenLogs = Boolean(btnByText('打开日志目录', dlg || document));

          // Esc 应该关不掉
          window.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}));
          await wait(500);
          out.stillOpenAfterEsc = Boolean(document.querySelector('dialog[open]'));

          btnByText('确认并开始使用', dlg || document)?.click();
          await wait(1600);
          out.closedAfterConfirm = !document.querySelector('dialog[open]');
          const st = await window.pywebview?.api?.call?.('bootstrap', []);
          out.acceptedInState = st?.settings?.disclaimerAccepted;
          out.author = st?.author;
          out.email = st?.authorEmail;
          out.email2 = st?.authorEmail2;
          const body = (dlg?.innerText || '') + ' ' + (document.body.innerText || '');
          out.hasAuthorName = body.includes('离心田');
          out.hasQQ = body.includes('3364354579@qq.com');
          out.hasGmail = body.includes('xintiandeng59@gmail.com');

          await window.pywebview?.api?.call?.('js_report', [{disc: out}]);
        };
        const timer = window.setTimeout(run, 700);
        return () => window.clearTimeout(timer);
      }
      case 'audit2': {
        // 调试：APJS_DEBUG=audit2 —— 全面自检：桥接方法、五个页面、新功能、流畅度
        const errors = [];
        const onError = (e) => errors.push(String(e.message || e.reason || e));
        const onRejection = (e) => errors.push(String(e.reason || e));
        window.addEventListener('error', onError);
        window.addEventListener('unhandledrejection', onRejection);

        const wait = (ms) => new Promise((r) => window.setTimeout(r, ms));
        const api = () => window.pywebview?.api;
        const call = (m, a) => api()?.call?.(m, a);
        const btnByText = (text) =>
          Array.from(document.querySelectorAll('button, a')).find((b) => (b.innerText || '').trim() === text);

        const frames = async (ms) => {
          const deltas = [];
          let last = performance.now();
          const end = last + ms;
          await new Promise((resolve) => {
            const tick = (now) => {
              deltas.push(now - last);
              last = now;
              if (now >= end) resolve();
              else requestAnimationFrame(tick);
            };
            requestAnimationFrame(tick);
          });
          const clean = deltas.slice(1);
          const avg = clean.reduce((a, b) => a + b, 0) / Math.max(1, clean.length);
          const max = clean.reduce((a, b) => Math.max(a, b), 0);
          const dropped = clean.filter((d) => d > 32).length;
          return {frames: clean.length, avg: Number(avg.toFixed(2)), max: Number(max.toFixed(2)), dropped};
        };

        const run = async () => {
          await wait(2200);
          const out = {pages: {}, api: {}, features: {}, perf: {}};

          // ---- 1) 桥接方法是否都在
          const expected = [
            'bootstrap', 'save', 'logs', 'poll_events', 'js_report', 'set_theme', 'set_font', 'upload_font',
            'delete_font', 'open_folder', 'open_portal', 'test_network', 'diagnose', 'login', 'refresh',
            'install_task', 'remove_task', 'ensure_autostart', 'uninstall', 'quit', 'clear_logs',
            'list_templates', 'save_template', 'apply_template', 'delete_template',
          ];
          const present = new Set(Object.keys(api() || {}));
          out.api.missing = expected.filter((m) => !present.has(m) && !present.has('call'));
          out.api.hasCall = present.has('call');
          out.api.count = present.size;

          // ---- 2) 五个页面
          for (const [label, marker] of [
            ['连接', '立即连接'],
            ['设置', '认证页与账号'],
            ['诊断', '环境 / 窗口 / 控件快照'],
            ['日志', '今天的日志文件'],
            ['关于', '功能一览'],
          ]) {
            btnByText(label)?.click();
            await wait(520);
            out.pages[label] = {
              routed: document.body.innerText.includes(marker),
              hash: location.hash.replace('#', ''),
            };
          }

          // ---- 3) 新功能：模板增删查套用（先把当前配置记下来，测完原样还原）
          const before = (await call('bootstrap', []))?.settings || {};
          const snapshot = {url: before.url || '', pageTitle: before.pageTitle || '', username: before.username || ''};
          // 套用模板会顺带改 secret.dat，这里把原密码也记下来
          const pwdSnapshot = (await call('reveal_password', []))?.password || '';
          const tpl = {};
          const saved = await call('save_template', [{name: '__audit__', url: 'http://audit.local/x', pageTitle: '审计', username: 'audituser', password: 'auditpw'}]);
          tpl.save = Boolean(saved?.ok);
          tpl.count = (saved?.items || []).length;
          const mine = (saved?.items || []).find((i) => i.name === '__audit__');
          const applied = mine ? await call('apply_template', [mine.id]) : null;
          tpl.apply = Boolean(applied?.ok);
          tpl.appliedUrl = applied?.state?.settings?.url || '';
          const del = mine ? await call('delete_template', [mine.id]) : null;
          tpl.delete = Boolean(del?.ok);
          // 还原被审计改掉的设置（用审计开始时的快照，别写死地址）
          await call('save', [{...snapshot, password: pwdSnapshot}]);
          out.features.templates = tpl;

          // ---- 4) 日志：去重、面板铺满、右键复制是否绑定
          btnByText('日志')?.click();
          await wait(900);
          const logsData = await call('logs', []);
          const lines = logsData?.lines || [];
          let dup = 0;
          for (let i = 1; i < lines.length; i += 1) {
            if (lines[i].stamp === lines[i - 1].stamp && lines[i].message === lines[i - 1].message) dup += 1;
          }
          const pane = document.querySelector('[aria-label="日志内容"]');
          const rect = pane?.getBoundingClientRect();
          out.features.logs = {
            lines: lines.length,
            duplicatedPairs: dup,
            paneFills: rect ? Math.abs(window.innerHeight - rect.bottom) < 40 : null,
            paneBottom: rect ? Math.round(rect.bottom) : null,
            viewport: window.innerHeight,
            rightDragBound: Boolean(window.__apRdrag?.attached),
          };

          // ---- 5) 设置页：无头开关是否读得到
          btnByText('设置')?.click();
          await wait(700);
          out.features.headless = {
            inState: typeof portal.state?.settings?.headlessBrowser,
            value: portal.state?.settings?.headlessBrowser,
            switchCount: document.querySelectorAll('[role="switch"]').length,
            templateSelector: Boolean(document.querySelector('[aria-label="账号模板"], [aria-label="Clear 账号模板"]')),
          };

          // ---- 6) 流畅度：空转 + 卡片上滑动
          out.perf.idle = await frames(1200);
          const card = document.querySelector('[data-tilt]') || document.querySelector('.astryx-card') || document.body;
          const box = card.getBoundingClientRect();
          for (let i = 0; i < 30; i += 1) {
            card.dispatchEvent(new PointerEvent('pointermove', {
              bubbles: true, clientX: box.left + 10 + i * 5, clientY: box.top + 20 + i * 3, pointerType: 'mouse',
            }));
          }
          out.perf.hover = await frames(1200);

          out.errors = errors.slice(0, 6);
          await call('js_report', [{audit2: out}]);
          window.removeEventListener('error', onError);
          window.removeEventListener('unhandledrejection', onRejection);
        };

        const timer = window.setTimeout(run, 800);
        return () => window.clearTimeout(timer);
      }
      case 'audit': {
        // 调试：APJS_DEBUG=audit —— 点主题、刷新状态，然后把结果回传
        const t1 = window.setTimeout(() => {
          const btn = document.querySelector('[aria-label="切换浅色"], [aria-label="切换深色"]');
          btn?.click();
        }, 1500);
        const t2 = window.setTimeout(() => portal.actions.refreshState(), 3200);
        const t3 = window.setTimeout(async () => {
          await window.pywebview?.api?.call?.('js_report', [{
            audit: {
              themeInState: portal.state?.theme,
              bodyClass: document.body.className,
              online: portal.state?.online,
              task: portal.state?.task?.summary || '',
              logs: portal.logs.length,
            },
          }]);
        }, 5200);
        return () => [t1, t2, t3].forEach(window.clearTimeout);
      }
      case 'fx': {
        // 调试：APJS_DEBUG=fx —— 统计动效层是否真的挂上
        const timer = window.setTimeout(async () => {
          await window.pywebview?.api?.call?.('js_report', [{
            fx: {
              grid: document.querySelectorAll('.ap-bg-grid').length,
              veil: document.querySelectorAll('.ap-bg-veil').length,
              tilt: document.querySelectorAll('[data-tilt]').length,
              tiltBound: document.querySelectorAll('.ap-tilt').length,
              buttons: document.querySelectorAll('button, a[href], [role="button"]').length,
              spotBound: document.querySelectorAll('.ap-spot').length,
              springBound: document.querySelectorAll('[data-spring-bound]').length,
              logLines: document.querySelectorAll('.ap-log-line').length,
              gaugeArc: document.querySelectorAll('.ap-gauge-arc').length,
              needle: document.querySelectorAll('.ap-gauge-needle').length,
              animations: document.getAnimations().length,
            },
          }]);
        }, 6000);
        return () => window.clearTimeout(timer);
      }
      case 'toastprobe': {
        // 调试：APJS_DEBUG=toastprobe —— 发两条提示，量进度条，再按 Esc 清空
        const t1 = window.setTimeout(() => {
          showToast({title: '连接成功', description: '认证流程完成', duration: 4200});
          showToast({title: '正在测试网络…', duration: 4200});
        }, 1200);
        const t2 = window.setTimeout(async () => {
          const before = {
            count: document.querySelectorAll('.ap-toast').length,
            bars: document.querySelectorAll('.ap-toast-bar').length,
            layerPos: document.getElementById('ap-toast-layer') ? getComputedStyle(document.getElementById('ap-toast-layer')).top : null,
          };
          window.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}));
          await new Promise((r) => window.setTimeout(r, 500));
          const after = {count: document.querySelectorAll('.ap-toast').length};
          await window.pywebview?.api?.call?.('js_report', [{toastProbe: {before, after}}]);
        }, 2600);
        return () => [t1, t2].forEach(window.clearTimeout);
      }
      case 'logflow': {
        // 调试：APJS_DEBUG=logflow —— 首屏不该有动画，新增日志才播
        const snap = () => ({
          anim: document.querySelectorAll('.ap-log-line:not(.ap-log-line--static)').length,
          static: document.querySelectorAll('.ap-log-line--static').length,
          total: document.querySelectorAll('[data-log-line]').length,
        });
        const t1 = window.setTimeout(() => { window.__logFirst = snap(); }, 3000);
        const t2 = window.setTimeout(() => portal.actions.testNetwork(), 3600);
        const t3 = window.setTimeout(async () => {
          await new Promise((r) => window.setTimeout(r, 400));
          await window.pywebview?.api?.call?.('js_report', [{
            logflow: {firstPaint: window.__logFirst || null, afterNew: snap()},
          }]);
        }, 5200);
        return () => [t1, t2, t3].forEach(window.clearTimeout);
      }
      case 'connect': {
        // 调试：APJS_DEBUG=connect —— 只触发一次「立即连接」，不夹带诊断/保存
        const timer = window.setTimeout(() => portal.actions.connect(false), 1500);
        return () => window.clearTimeout(timer);
      }
      case 'layout': {
        // 调试：APJS_DEBUG=layout —— 量一下日志页的实际高度链路
        const timer = window.setTimeout(async () => {
          const box = document.querySelector('[aria-label="日志内容"], [data-astryx-scrollable-area]');
          const card = box?.closest('[class*="astryx-card"]') || box?.parentElement?.parentElement;
          const info = {
            innerHeight: window.innerHeight,
            bodyClient: document.body.clientHeight,
            boxTop: box ? Math.round(box.getBoundingClientRect().top) : null,
            boxHeight: box ? Math.round(box.getBoundingClientRect().height) : null,
            cardTop: card ? Math.round(card.getBoundingClientRect().top) : null,
            cardBottom: card ? Math.round(card.getBoundingClientRect().bottom) : null,
          };
          await window.pywebview?.api?.call?.('js_report', [{layout: info}]);
        }, 2200);
        return () => window.clearTimeout(timer);
      }
      case 'rdrag': {
        // 调试：APJS_DEBUG=rdrag —— 在日志区合成一次右键拖拽，回报结果
        const timer = window.setTimeout(async () => {
          const host = document.querySelector('[aria-label="日志内容"], [data-astryx-scrollable-area]');
          let info = {step: 'no-host'};
          if (host) {
            const rect = host.getBoundingClientRect();
            const x = rect.left + 40;
            const y1 = rect.top + 20;
            const y2 = rect.top + 120;
            const opts = (y) => ({bubbles: true, cancelable: true, button: 2, buttons: 2, clientX: x, clientY: y, pointerType: 'mouse'});
            host.dispatchEvent(new PointerEvent('pointerdown', opts(y1)));
            window.dispatchEvent(new PointerEvent('pointermove', {...opts(y2), buttons: 2}));
            await new Promise((r) => window.setTimeout(r, 120));
            window.dispatchEvent(new PointerEvent('pointerup', {...opts(y2), buttons: 0}));
            await new Promise((r) => window.setTimeout(r, 400));
            info = {
              step: 'done',
              hostFound: true,
              selection: (window.getSelection()?.toString() || '').slice(0, 80),
              counter: window.__apRdrag || null,
              rows: host.querySelectorAll('[data-log-line]').length,
              lastText: window.__apRdrag?.lastText || '',
            };
          }
          await window.pywebview?.api?.call?.('js_report', [{rdrag: info}]);
        }, 1800);
        return () => window.clearTimeout(timer);
      }
      case 'bgfit': {
        const timer = window.setTimeout(async () => {
          const y = window.innerHeight - 6;
          const el = document.elementFromPoint(Math.round(window.innerWidth / 2), y);
          const chain = [];
          let cur = el;
          while (cur && chain.length < 6) {
            const cs = getComputedStyle(cur);
            const r = cur.getBoundingClientRect();
            chain.push({
              tag: cur.tagName.toLowerCase(),
              cls: String(cur.className || '').slice(0, 30),
              bg: cs.backgroundColor,
              bgImg: cs.backgroundImage.slice(0, 40),
              bottom: Math.round(r.bottom),
              height: Math.round(r.height),
              overflow: cs.overflowY,
            });
            cur = cur.parentElement;
          }
          await window.pywebview?.api?.call?.('js_report', [{innerHeight: window.innerHeight, chain}]);
        }, 1800);
        return () => window.clearTimeout(timer);
      }
      case 'tpl': {
        // 调试：APJS_DEBUG=tpl —— 走一遍「自定义模板 → 保存 → 列表刷新」的界面流程
        const timer = window.setTimeout(async () => {
          const log = [];
          const wait = (ms) => new Promise((r) => window.setTimeout(r, ms));
          const btnByText = (text, root = document) =>
            Array.from(root.querySelectorAll('button')).find((b) => (b.innerText || '').includes(text));

          const open = btnByText('自定义模板');
          log.push(['找到自定义模板按钮', Boolean(open)]);
          open?.click();
          await wait(700);

          const dialog = document.querySelector('dialog[open]');
          log.push(['弹窗出现', Boolean(dialog)]);
          const inputs = dialog ? Array.from(dialog.querySelectorAll('input')) : [];
          log.push(['输入框数量', inputs.length]);

          const setVal = (el, v) => {
            const d = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value');
            d.set.call(el, v);
            el.dispatchEvent(new Event('input', {bubbles: true}));
          };
          if (inputs.length >= 4) {
            setVal(inputs[0], '自动化模板');
            setVal(inputs[1], 'http://127.0.0.1:9999/login');
            setVal(inputs[2], '测试标题');
            setVal(inputs[3], 'tpluser');
            if (inputs[4]) setVal(inputs[4], 'tplpass');
            await wait(200);
            const save = btnByText('保存模板', dialog);
            log.push(['保存按钮可点', Boolean(save) && !save.disabled]);
            save?.click();
            await wait(1600);
          }
          log.push(['弹窗已关闭', !document.querySelector('dialog[open]')]);

          const listed = await window.pywebview.api.call('list_templates', []);
          const items = listed?.items || [];
          log.push(['后端模板数', items.length]);
          log.push(['含自动化模板', items.some((i) => i.name === '自动化模板')]);

          const trigger = document.querySelector('[aria-label="账号模板"], [role="combobox"]');
          log.push(['模板选择器存在', Boolean(trigger)]);

          await window.pywebview.api.call('js_report', [{tpl: log}]);
        }, 2200);
        return () => window.clearTimeout(timer);
      }
      case 'tpl2': {
        // 调试：APJS_DEBUG=tpl2 —— 在选择器里选模板，确认自动套用
        const timer = window.setTimeout(async () => {
          const log = [];
          const wait = (ms) => new Promise((r) => window.setTimeout(r, ms));

          const combos = Array.from(document.querySelectorAll('[role="combobox"], [aria-haspopup="listbox"], button[aria-label]'));
          log.push(['候选控件', combos.map((c) => `${c.getAttribute('aria-label') || ''}|${(c.innerText || '').trim().slice(0, 12)}`)]);
          const tpl = combos.find((c) => ((c.getAttribute('aria-label') || '') + (c.innerText || '')).includes('模板'));
          log.push(['找到模板触发器', Boolean(tpl)]);
          tpl?.click();
          await wait(600);
          const options = Array.from(document.querySelectorAll('[role="option"]'));
          log.push(['选项', options.map((o) => (o.innerText || '').trim().slice(0, 14))]);
          const target = options.find((o) => (o.innerText || '').includes('自动化模板'));
          log.push(['命中目标', Boolean(target)]);
          target?.click();
          await wait(1500);
          const state = await window.pywebview.api.call('bootstrap', []);
          const st = state?.settings || {};
          log.push(['套用后', `${st.url} | ${st.pageTitle} | ${st.username}`]);
          await window.pywebview.api.call('js_report', [{tpl3: log}]);
        }, 2500);
        return () => window.clearTimeout(timer);
      }
      case 'tpl3': {
        // 调试：APJS_DEBUG=tpl3 —— 验证「存为模板」：只问名字，内容取表单当前值
        const timer = window.setTimeout(async () => {
          const log = [];
          const wait = (ms) => new Promise((r) => window.setTimeout(r, ms));
          const btnByText = (text, root = document) =>
            Array.from(root.querySelectorAll('button')).find((b) => (b.innerText || '').trim() === text);
          const setVal = (el, v) => {
            const d = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value');
            d.set.call(el, v);
            el.dispatchEvent(new Event('input', {bubbles: true}));
          };

          // 直接改「认证页地址」输入框（表单第一个文本输入）
          const inputs = Array.from(document.querySelectorAll('input')).filter(
            (el) => el.type !== 'password' && !el.closest('dialog'),
          );
          log.push(['文本输入框数量', inputs.length]);
          const urlInput = inputs[0];
          setVal(urlInput, 'http://marker.local/typed-value');
          await wait(350);
          log.push(['地址框现值', urlInput.value]);

          btnByText('存为模板')?.click();
          await wait(700);
          const dialog = document.querySelector('dialog[open]');
          const nameInput = dialog?.querySelector('input');
          log.push(['弹窗里的预览含新地址', (dialog?.innerText || '').includes('marker.local')]);
          if (nameInput) {
            setVal(nameInput, '改址模板');
            await wait(150);
            btnByText('保存', dialog)?.click();
            await wait(1600);
          }
          const listed = await window.pywebview.api.call('list_templates', []);
          log.push(['后端模板', (listed?.items || []).map((i) => `${i.name}:${i.account}`)]);

          // 套用这条模板，看看地址是不是 marker.local
          const mine = (listed?.items || []).find((i) => i.name === '改址模板');
          if (mine) {
            const r = await window.pywebview.api.call('apply_template', [mine.id]);
            log.push(['套用后地址', r?.state?.settings?.url || '']);
          }
          await window.pywebview.api.call('js_report', [{tpl5: log}]);
        }, 2400);
        return () => window.clearTimeout(timer);
      }
      case 'toast': {
        // 调试：APJS_DEBUG=toast —— 连发三条提示，检查动画与堆叠
        const timers = [
          window.setTimeout(() => portal.setNotice({status: 'success', title: '连接成功', description: '认证流程完成', at: Date.now()}), 1200),
          window.setTimeout(() => portal.setNotice({status: 'info', title: '正在测试网络…', description: '204 探针', at: Date.now()}), 2200),
          window.setTimeout(() => portal.setNotice({status: 'error', title: '连接失败', description: '未找到认证页输入框', at: Date.now()}), 3200),
        ];
        return () => timers.forEach(window.clearTimeout);
      }
      default: {
        // 没开调试 / 名字写错：什么都不做
        return undefined;
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [portal.state?.debug]);
}
