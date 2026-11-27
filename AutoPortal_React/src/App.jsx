import {useEffect, useMemo, useRef, useState} from 'react';
import {AppShell} from '@astryxdesign/core/AppShell';
import {DisclaimerDialog} from './components/DisclaimerDialog.jsx';
import {Section} from '@astryxdesign/core/Section';
import {TopNav, TopNavItem} from '@astryxdesign/core/TopNav';

import {Button} from '@astryxdesign/core/Button';
import {Heading} from '@astryxdesign/core/Heading';
import {Icon} from '@astryxdesign/core/Icon';
import {HStack} from '@astryxdesign/core/Stack';
import {Theme, defineTheme} from '@astryxdesign/core/theme';
import {themes, defaultThemeSlug} from '../astryx-themes.js';
import {BoltIcon, MoonIcon, SunIcon} from '@heroicons/react/24/outline';
import {usePortal} from './usePortal.js';
import {installAutoBind, mountGrid} from './effects.js';
import {bindToastEscape, showToast} from './toast.js';
import {Home} from './pages/Home.jsx';
import {SettingsPage} from './pages/SettingsPage.jsx';
import {DiagnosePage} from './pages/DiagnosePage.jsx';
import {LogsPage} from './pages/LogsPage.jsx';
import {AboutPage} from './pages/AboutPage.jsx';
import {useDebugHarness} from './debug-harness.js';
import {apIconPop, apIconSpin, apPageAnimation} from './motion.js';

const NAV = [
  ['home', '连接'],
  ['settings', '设置'],
  ['diagnose', '诊断'],
  ['logs', '日志'],
  ['about', '关于'],
];

export default function App() {
  const portal = usePortal();

  useEffect(() => {
    installAutoBind();
    bindToastEscape();
  }, []);
  const [page, setPage] = useState('home');
  const pageRef = useRef(null);

  // 切页：容器淡入上浮 + 导航图标弹一下
  useEffect(() => {
    apPageAnimation(pageRef.current);
    // 3/4/7/11：倾斜、按钮光斑、日志行入场、子元素错峰浮起
    const timer = window.setTimeout(() => mountGrid(pageRef.current), 60);
    // 导航图标弹一下（原先误写在 return 之后，是执行不到的死代码）
    const active = document.querySelector('[aria-current="page"] svg, [data-astryx-selected="true"] svg');
    apIconPop(active);
    return () => window.clearTimeout(timer);
  }, [page]);

  // 导航：TopNavItem 负责改 hash，这里听 hashchange（不用自定义 onClick，避免被组件内部属性覆盖）
  useEffect(() => {
    const fromHash = () => {
      const name = (window.location.hash || '').replace(/^#/, '');
      if (NAV.some(([id]) => id === name) && name !== page) {
        setPage(name);
        portal.setPage(name);
      }
    };
    fromHash();
    window.addEventListener('hashchange', fromHash);
    return () => window.removeEventListener('hashchange', fromHash);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page]);

  useEffect(() => {
    // 调试用：APJS_DEMO=settings,logs 时自动切页（截图 / 联调）
    const demo = portal.demo;
    if (!demo?.length) return undefined;
    const timers = demo.map((name, index) => window.setTimeout(() => go(name), 1500 + index * 2400));
    return () => timers.forEach(window.clearTimeout);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [portal.demo]);

  // 开发调试自检：APJS_DEBUG=<名字> 时跑一段探测脚本（见 debug-harness.js）
  useDebugHarness(portal, go);

  // 全局快捷键：F5 连接 / Ctrl+S 保存 / Ctrl+D 诊断 / Esc 关提示
  useEffect(() => {
    const onKey = (event) => {
      const key = event.key;
      if (key === 'F5') {
        event.preventDefault();
        event.stopPropagation();
        portal.setNotice({status: 'info', title: '收到 F5', description: '正在执行「立即连接」…', at: Date.now()});
        portal.actions.connect(false);
        return;
      }
      if ((event.ctrlKey || event.metaKey) && key.toLowerCase() === 's') {
        event.preventDefault();
        event.stopPropagation();
        portal.actions.saveNow();
        return;
      }
      if ((event.ctrlKey || event.metaKey) && key.toLowerCase() === 'd') {
        event.preventDefault();
        event.stopPropagation();
        go('diagnose');
        portal.actions.runDiagnose();
        return;
      }
      if (key === 'Escape') portal.setNotice(null);
    };
    window.addEventListener('keydown', onKey, true);
    document.addEventListener('keydown', onKey, true);
    return () => {
      window.removeEventListener('keydown', onKey, true);
      document.removeEventListener('keydown', onKey, true);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [portal.actions]);

  function go(next) {
    if (!NAV.some(([id]) => id === next)) return;
    setPage(next);
    portal.setPage(next);
    const wanted = `#${next}`;
    if (window.location.hash !== wanted) window.location.hash = wanted;
  }

  // 提示层：右上角滑入 + 底部倒计时条；错误常驻，Esc 清空
  useEffect(() => {
    const notice = portal.notice;
    if (!notice) return;
    showToast({
      title: notice.title,
      description: notice.description || undefined,
      type: notice.status === 'error' ? 'error' : 'info',
      duration: 4200,
    });
    portal.setNotice(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [portal.notice]);

  const themeMode = portal.state?.theme === 'light' ? 'light' : portal.state?.theme === 'system' ? 'system' : 'dark';
  const dark = themeMode !== 'light';

  // 字体：系统字体直接换 family；上传的字体走 typography.url，由 Astryx 生成 @font-face
  // 上传的字体：@font-face 指向本地 /fonts/<文件>（ttc 浏览器不支持，退回系统族名）
  useEffect(() => {
    const family = portal.state?.settings?.fontFamily || '';
    const entry = (portal.state?.fonts || []).find((f) => f.value === family);
    const usable = entry && entry.kind === 'user' && entry.file && !/\.ttc$/i.test(entry.file);
    let style = document.getElementById('ap-user-face');
    if (usable) {
      if (!style) {
        style = document.createElement('style');
        style.id = 'ap-user-face';
        document.head.appendChild(style);
      }
      style.textContent = `@font-face{font-family:"APUser";src:url("/userfonts/${encodeURIComponent(entry.file)}");font-display:swap;}`;
    } else if (style) {
      style.remove();
    }
  }, [portal.state?.settings?.fontFamily, portal.state?.fonts]);

  const theme = useMemo(() => {
    const base = themes.autoportal || themes[defaultThemeSlug];
    const family = portal.state?.settings?.fontFamily || '';
    if (!family) return base;
    const entry = (portal.state?.fonts || []).find((f) => f.value === family);
    const isFaceFont = entry && entry.kind === 'user' && entry.file && !/\.ttc$/i.test(entry.file);
    const face = {family: isFaceFont ? 'APUser' : family};
    try {
      return defineTheme({
        name: 'autoportal-live',
        extends: base,
        typography: {body: face, heading: face},
        // 动效：稍快 + 干净利落（Astryx 用它驱动所有组件的过渡与弹簧）
        motion: {tempo: 1.08, character: 'crisp'},
      });
    } catch (err) {
      console.error('font theme failed', err);
      return base;
    }
  }, [portal.state?.settings?.fontFamily, portal.state?.fonts]);
  const notice = portal.notice;

  return (
    <Theme theme={theme} mode={themeMode}>
      <AppShell
        height="fill"
        contentPadding={0}
        topNav={
          <TopNav
            label="主导航"
            heading={
              <HStack gap={2} align="center">
                <Icon icon={BoltIcon} color="accent" />
                <Heading level={1}>AutoPortal</Heading>
              </HStack>
            }
            startContent={NAV.map(([id, label]) => (
              <TopNavItem key={id} label={label} href={`#${id}`} isSelected={page === id} data-spring="1" />
            ))}
            endContent={
              <Button
                label={dark ? '切换浅色' : '切换深色'}
                isIconOnly
                variant="ghost"
                icon={<Icon icon={dark ? SunIcon : MoonIcon} />}
                onClick={(event) => {
                  apIconSpin(event.currentTarget.querySelector('svg'));
                  portal.actions.switchTheme(dark ? 'light' : 'dark');
                }}
              />
            }
          />
        }>

        <Section variant="transparent" padding={4} ref={pageRef} key={page}>
          {page === 'home' ? <Home portal={portal} go={go} /> : null}
          {page === 'settings' ? <SettingsPage portal={portal} /> : null}
          {page === 'diagnose' ? <DiagnosePage portal={portal} /> : null}
          {page === 'logs' ? <LogsPage portal={portal} /> : null}
          {page === 'about' ? <AboutPage portal={portal} /> : null}
        </Section>
      </AppShell>

    <DisclaimerDialog
      isOpen={Boolean(portal.state) && !portal.state?.settings?.disclaimerAccepted}
      author={portal.state?.author}
      email={portal.state?.authorEmail}
      email2={portal.state?.authorEmail2}
      onAccept={() => portal.actions.acceptDisclaimer()}
      onOpenLogs={() => portal.actions.openFolder('logs')}
    />
    </Theme>
  );
}