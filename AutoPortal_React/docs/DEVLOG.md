# AutoPortal · React + Astryx 版

第四套界面：**真正的 React 组件 + Astryx 设计系统**，功能仍然调用同一套 Python 模块
（`login` / `tasks` / `diagnostics` / `settings` / `secrets_win` / `fonts` / `netprobe` / `browser` / `uia`）。

前一版（原生 HTML/CSS/JS，`.bak` 在 `AutoPortal_Neo/web.bak-20261118`）的源码和安装都保留可回退。

```
AutoPortal_React/
├─ src/
│  ├─ main.jsx            入口：导入 reset.css / astryx.css，挂 <Theme>
│  ├─ App.jsx             AppShell + TopNav（5 个页面）+ Banner 提示
│  ├─ usePortal.js        所有状态与动作（bootstrap / 事件轮询 / 保存 / 开关 / 字体 / 诊断）
│  ├─ api.js              pywebview 桥：ApiProxy.call(method, args)
│  ├─ components/LogList.jsx
│  ├─ pages/Home.jsx SettingsPage.jsx DiagnosePage.jsx LogsPage.jsx AboutPage.jsx
│  └─ themes/autoportal/  由 `astryx experimental theme editor` 生成
├─ astryx-themes.js       `astryx theme add` 生成的接线文件
├─ main_react.py          pywebview 入口：本地静态服务 + /fonts/ 路由
├─ build_react.py         PyInstaller 打包（含 dist 静态资源）
└─ apjs/bridge.py         Python 功能 → JS API（与上一版一致）
```

## 用的是哪些 Astryx 组件

| 区域 | 组件 |
| --- | --- |
| 外壳 | `AppShell`、`TopNav` + `TopNavItem`（自定义 `as` 把点击接回内部路由） |
| 结构 | `Grid`、`VStack`、`HStack`、`StackItem`、`Card`、`Divider` |
| 文本 | `Heading`、`Text`（`type="code"` 给日志用） |
| 表单 | `TextInput`、`Switch`、`Selector`、`SegmentedControl` + `SegmentedControlItem` |
| 反馈 | `ProgressBar`、`Badge`、`Banner`、`ScrollableArea` |
| 动作 | `Button`（primary / secondary / ghost / destructive，支持 `isLoading`、`isIconOnly`） |
| 图标 | `Icon` + `@heroicons/react` |
| 主题 | `Theme`（`theme={themes.autoportal}`、`mode="dark" | "light"`) |

按 Astryx 的规则：**没有手写 `<div>`**、没有自写 CSS 文件、没有硬编码色值/像素；
布局交给 Stack/Grid，颜色和圆角走主题 token。

## 主题：`autoportal`

用主题编辑器基于 `neutral` 派生，全部通过 dials 设置：

```
accent #7C5CFF · neutral #64748B · vibrancy 62
corners large · spacing compact · surfaces raised · type compact
```

> 编辑器的预览渲染在本项目里会报 `Unknown file extension ".css"`（它自己的渲染沙箱问题），
> 所以每次改完都直接 `npm run build` 后用真实窗口看效果。

## 构建 / 运行

```powershell
npm install          # 首次
npm run build        # 产物在 dist/

# 源码运行
$env:PYTHONPATH="C:\temp\pylibs_js;C:\temp\pylibs_uia"
python main_react.py

# 打包（产物在 release/AutoPortalReact/）
python build_react.py
```

打包后的程序部署在 `%LOCALAPPDATA%\Programs\AutoPortal\AutoPortal.exe`，
桌面快捷方式 **AutoPortal**；开机任务 `AutoPortal-AutoFill-Neo` → `AutoPortal.exe --run --quiet`。

## 自检

```
astryx doctor --built dist    → 全部 ok（仅 theme-fonts 一条无害 warn：外部字体 Figtree）
npm run build                 → ✓ built
python main_react.py          → 窗口正常，日志「界面已启动（React 版）」
APJS_DEBUG=save               → 日志「配置已保存。」（走真实 React 表单 → bridge.save）
Astryx 规则自查               → 源码中 0 个 <div>/<span>、0 个 .css 导入、0 个 #hex/px
```

## 调试开关

| 环境变量 | 作用 |
| --- | --- |
| `APJS_DEMO=settings,logs` | 启动后按顺序自动切页（截图用） |
| `APJS_DEBUG=save` | 启动后自动走一次保存配置 |

## 字体为什么之前没生效（已修）

React 版把渲染交给 Astryx，`document.body.style.fontFamily` 这套不生效——组件各自用主题里的
`--font-family-body / heading / code`，直接写 body 样式被覆盖，所以选完字体"看着没变化"。

修法（都在 `src/App.jsx`）：

1. 按当前设置用 **运行时 `defineTheme`** 生成主题：
   ```js
   defineTheme({name:'autoportal-live', extends: base,
     typography: {body: {family}, heading: {family}}})
   ```
   `<Theme theme={...}>` 一换，所有组件跟着变。
2. 上传的字体（.ttf / .otf）另注一条 `@font-face`（`/fonts/<文件>`），族名用 `APUser`，
   主题指向它；`.ttc` 浏览器不支持 `@font-face`，自动退回系统族名。

验证（`APJS_DEBUG=font` 会把实际生效情况写进 `logs/js-report.json`）：

```json
{"fontFamily":"KaiTi","fontFile":"","bodyFont":"KaiTi","headingFont":"KaiTi"}
{"fontFamily":"KaiTi","fontFile":"custom-c11c19b9bb.ttf","bodyFont":"APUser","faces":["…","APUser:loaded"]}
```

截图对照：默认（黑体）vs 楷体，字形明显不同。

## 快捷键（已接入）

上一版把快捷键写在 app.js 里，React 重写时漏了——页面那行只是提示文字。
现在在 `App.jsx` 里用捕获阶段的 `keydown` 监听（window + document 双保险）：

| 按键 | 动作 | 反馈 |
| --- | --- | --- |
| `F5` | 立即连接 | 顶部 Banner「收到 F5 → 正在执行」，跑完显示结果 |
| `Ctrl/⌘ + S` | 保存配置 | 优先用「设置」页当前表单值（`registerSaveHandler`），不在设置页时保存当前状态 |
| `Ctrl/⌘ + D` | 诊断 | 自动切到「诊断」页并开始跑报告 |
| `Esc` | 关闭顶部提示 | — |

监听用 `capture: true` + `preventDefault()`，避免 WebView2 把 F5 当刷新、Ctrl+S 当"保存网页"。

验证（合成按键，走的是同一条真实链路）：

```
APJS_DEBUG=keys  →  Ctrl+D  → [OK] 诊断完成，报告已显示在「诊断」页。
                     Ctrl+S  → [OK] 配置已保存。
                     F5      → [INFO] 开始检查认证页状态… → [OK] 已在线，跳过
安装版同样跑过一遍，结果一致。
```

## 全量对接审计（v1.2）

把后端能力与前端调用逐个对照（`bridge.py` 的公开方法 × `src/**` 的 `call(...)`）：

| 后端方法 | 之前 | 现在 |
| --- | --- | --- |
| `bootstrap` / `save` / `login` / `test_network` / `open_portal` / `diagnose` / `logs` / `poll_events` / `js_report` / `upload_font` / `delete_font` / `set_font` / `install_task` / `remove_task` / `ensure_autostart` / `save`(部分) / `uninstall` / `open_folder` | ✅ 已接 | — |
| **`set_theme`** | ❌ **后端根本没这个方法**，点主题只是本地换色，重启就回到旧色 | 补了 `Bridge.set_theme()`（写 settings + 记日志），前端点完即持久化 |
| **`refresh`** | ❌ 「刷新」按钮只重读了日志，状态没刷新 | 新增 `actions.refreshState()`：`refresh` + 静默测网 + 重读日志 |
| **`quit`** | ❌ 关于页没有退出入口 | 关于页加「退出程序」 |
| `open_folder('fonts')` | ❌ 只有 program/data/logs，「打开字体目录」跳的是 data | 后端加 `fonts` 映射，设置页改用它 |
| `clear_logs` | ❌ 「清空显示」实际把当天日志文件也清空了 | 改为只清界面（文件保留），与旧版一致 |

其它补齐：

* **提示自动收起**：Banner 成功/信息 5 秒、警告/错误 9 秒自动消失（也能手动关）；
* **主题 `system`**：`settings.theme == 'system'` 时把 `mode="system"` 交给 `<Theme>`，跟随系统；
* **关于页信息**：补上「配置状态 / 密码 / 开机自启」三项；
* **日志自动滚动**：新日志到达后自动滚到底（首页与日志页都加了）。

自检脚本结果：

```
后端有、前端没调：无
前端调了、后端没有：无（set_theme 已补）
缺 onClick 的 Button：0 个
```

验证：`APJS_DEBUG=audit` 会点一次主题按钮 + 调一次刷新，然后把结果写进 `logs/js-report.json`：

```
settings.json  theme: dark → light   （点完立即持久化）
js_report      online: true, task: 已开（任务）, logs: 23
安装版同样跑过，浅色主题与日志滚动均生效。
```

## 动效层（2026-11-19）

按 `ui-ux-pro-max` skill 查到的动效规范来做，再落到 Astryx 自带的动效基建上：

| 规范（skill） | 落地方式 |
| --- | --- |
| 页面过渡 200–300ms、`power1.inOut` 级别缓动、**出场快于入场** | `App.jsx` 用 WAAPI 给页面容器做 260ms `cubic-bezier(.22,1,.36,1)` 淡入上浮（不引入任何 CSS 文件） |
| 提示 300–400ms、位移 8–16px、只用透明度+小幅位移 | 换成 **Astryx `useToast`**：底部堆叠、自带进出场动画、`uniqueID` 去重；错误常驻直到手动关（WCAG 2.2.1） |
| 入场 ease-out、离场 ease-in、进度类用 linear | 页面/图标用 ease-out；`ProgressBar` 由 Astryx 内部 linear |
| 必须尊重 `prefers-reduced-motion` | 自写动画统一走 `reducedMotion()` 守卫，命中时直接跳过 |
| 图标微交互要有反馈 | 切页时导航图标弹一下（scale 1 → 1.18 → 1）、主题按钮图标转 180°；加载中的按钮用 Astryx `isLoading` 自带的 Spinner |

另外把主题动效档位写进 `defineTheme`：

```js
motion: {tempo: 1.08, character: 'crisp'}
```

它驱动所有组件（Switch 滑块、SegmentedControl 选中态、ProgressBar 填充、按钮按压）的过渡与弹簧，
比逐组件写动画更一致。

新增的 loading 动画：

* 「刷新」→ `refreshBusy`
* 「开始诊断」/首页「诊断」→ `diagBusy`
* 「立即连接」→ 原有 `busy`（连接中禁用）

验证：`APJS_DEBUG=toast` 连发三条提示，截图可见三条堆叠、错误常驻；`APJS_DEBUG=click` 真点导航，
页面过渡与图标弹跳都跑在真实链路上；安装版同样验过。


## 离线可用（2026-11-20）

之前的 React 版**必须要网**，根因是 Astryx 主题自带的字体样式：

```css
/* node_modules/@astryxdesign/theme-neutral/fonts.css */
@import url('https://fonts.googleapis.com/css2?family=Figtree:wght@400;500;600;700&display=swap');
```

`@import` 是**阻塞**的：没网时浏览器要等这条请求超时才继续解析样式，表现就是白屏 / 卡住不开。

### 修法

1. **字体本地化**：下载 Figtree 可变字体（`figtree-latin.woff2` 10 KB + `figtree-latin-ext.woff2` 20 KB）
   放进 `public/fonts/`，新建 `src/fonts/local-fonts.css` 用本地文件声明 `@font-face`；
   `vite.config.js` 里用 alias 把主题的 `fonts.css` 指向它：

   ```js
   alias: [{find: /^@astryxdesign\/theme-neutral\/fonts\.css$/, replacement: localFonts}]
   ```

   这样即使以后 `astryx theme add` 重新生成接线文件，也不会把远程 @import 带回来。

2. **静态路由让位**：程序里的本地服务器原先把所有 `/fonts/*` 都映射到 `data/fonts`（用户上传的字体），
   会拦住打包进 `dist/fonts` 的 Figtree。现在用户字体走 **`/userfonts/*`**，`/fonts/*` 留给静态资源。

3. **去掉启动时的同步联网探测**：`bootstrap()` 里原来会 `netprobe.is_online(timeout=1.2)`，
   没网时白等 1.2 秒才返回状态。现在直接返回，联网状态由前端启动后调用 `test_network`（线程里跑）
   通过 `test` 事件回填。

### 验证

```
dist 里远程地址：只剩一处文案里的 https://react.dev（React 报错信息），无任何网络请求
打包产物：dist/fonts/figtree-latin.woff2、figtree-latin-ext.woff2
本地服务器：GET /fonts/figtree-latin.woff2 → 200  font/woff2  10280 bytes
断网模拟（Edge --host-resolver-rules="MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"）：
   --dump-dom 成功，DOM 13 KB，含 AutoPortal 文案与 astryx 类名 → 样式与组件都正常渲染
安装版启动：窗口出现 1.22 秒
```

> 联网能力本身还在（测网络、认证、诊断照常），只是**打开界面不再依赖网络**。

## 视觉动效层（11 条对齐）

按需求清单逐条落到 React 版，代码集中在 `src/effects.js`（背景层与交互）与 `src/components/Gauge.jsx`（表盘）：

| # | 效果 | 实现 | 状态 |
| --- | --- | --- | --- |
| 1 | 鼠标跟随光斑 | 已按需求移除（`src/effects.js` 中不再生成光斑层与 rAF 循环） | ❌ 已删 |
| 2 | 网格缓慢漂移 | `background-position` 32px 循环 38s，边缘用径向渐变 fade（不用 mask-image） | ✅ |
| 3 | 卡片 3D 倾斜 | `pointermove` 按位置算 `rotateX ≤4° / rotateY ≤5°`，离开回正，`cubic-bezier(.22,1,.36,1)` 过渡 | ✅ |
| 4 | 按钮光斑 | 指针写入 `--ap-mx/--ap-my`，`::after` 径向高光跟随 | ✅ |
| 5 | SVG 表盘 | `stroke-dashoffset` 走弧 + 指针 `cubic-bezier(.34,1.4,.5,1)` 弹簧 + rAF 数字滚动（`font-variant-numeric: tabular-nums`） | ✅ |
| 6 | 开关回弹 | 交给 Astryx `Switch`（主题 `motion: {tempo: 1.08, character: 'crisp'}` 驱动弹簧） | ✅ 组件内置 |
| 7 | 日志行入场 | `.ap-log-line` 关键帧：左移 8px + 一次高亮衰减；MutationObserver 自动标记新行 | ✅ |
| 8 | Toast | 自建提示层：右上角滑入 + 底部进度条倒计时 + Esc 清空（`src/toast.js`） | ✅ |
| 9 | 骨架屏 | Astryx `Skeleton` × 5，`index` 递增形成波浪，诊断加载时出现 | ✅ |
| 10 | 状态脉冲 | 徽标左侧 SVG 状态点 `ap-dot-ping`（执行中扩散）；表盘外圈另有 `ap-ping` | ✅ |
| 11 | 页面入场 | 改成**只动 transform** 的 180ms 位移（4px），不再逐个子元素错峰、不再做整体透明度淡入 | ✅ 改为流畅版 |

刻意避开的渲染问题（照需求里的提醒）：

* 不用 `backdrop-filter` / `mask-image` / `drop-shadow`，淡出与光斑都用**纯径向渐变**；
* 所有动画先判断 `prefers-reduced-motion`，命中就退化为静态；
* 绑定不用固定 `setTimeout`：组件是异步渲染的，改了 `MutationObserver` 自动补绑，
  避免"绑定时卡片还不存在"（首版就是这个坑，`tiltBound` 一直是 0）。

自检（`APJS_DEBUG=fx` 回报动效挂载情况，安装版实测）：

```json
{"grid":1,"veil":1,"glow":1,"tilt":2,"tiltBound":2,"spot":2,"spotBound":2,
 "logLines":7,"gaugeArc":1,"needle":1,"animations":11}
```

数字含义：背景网格/遮罩/光斑各 1 层；2 张卡片已绑定倾斜、2 个按钮已绑定光斑；7 行日志挂上入场动画；
表盘弧与指针各 1；当前跑着 11 个动画。

### 8 与 10 两处已按原版改齐

**8) Toast → 自建提示层（`src/toast.js`）**

Astryx 的 `useToast` 位置和结构是组件内定的（右下、无倒计时条），所以改成自己的一层：

| 要求 | 实现 |
| --- | --- |
| 右上角滑入 | `.ap-toast-layer` 固定 `top/right: 16px`；入场 WAAPI `translateX(18px)→0`、320ms `cubic-bezier(.22,1,.36,1)` |
| 底部进度条倒计时 | `.ap-toast-bar` 2px，`ap-toast-shrink` 线性 `scaleX(1→0)`，与自动消失同步（4.2s） |
| 错误常驻 | `type=error` 不生成进度条、不自动消失 |
| Esc 一键清空 | `bindToastEscape()` 捕获阶段监听 → `clearToasts()`，逐个 180ms 淡出（出场快于入场） |
| 无障碍 | 关闭键为真 `<button>` 带 `aria-label`；容器 `role="region" aria-label="提示"` |
| Reduce Motion | 命中则跳过位移，只做淡入淡出 |

**10) 状态脉冲 → 徽标左侧的状态点**

`Badge` 没有可注入动画的插槽，所以在徽标左边放 10×10 SVG 圆点：静态点 + `ap-dot-ping` 扩散圈
（`scale(1→2.6)` + 透明衰减，1.8s 循环），仅 `ring.mode === 'run'` 时启用。

验证（`APJS_DEBUG=toastprobe`，安装版实测）：

```json
{"toastProbe":{"before":{"count":2,"bars":2},"after":{"count":0}}}
```

### 2026-11-20 精简：去掉光斑与错峰

用户反馈两处不顺：「鼠标跟随光斑」多余、「页面错峰入场」像内容在排队。

* **删掉光斑**：`effects.js` 里不再创建 `.ap-cursor-glow`，rAF 追光循环一并去掉（省一条常驻动画）。
* **页面入场改为单次位移**：210ms 的「淡入 + 上移」和 55ms 递增的错峰全部去掉，
  换成 180ms、只动 `transform: translateY(4px) → 0` 的一次动画。理由：
  * 错峰在数据多的页面（29 行日志）会让最后几个元素明显滞后；
  * **透明度淡入在 WebView2 上偶尔会卡在中间帧**，整页看起来发灰 —— 只动 transform 就没有这个问题。

同时修掉一个真实的层叠 bug：`.ap-bg-veil`（边缘淡出的径向渐变）原本 `z-index: 0` 且是定位元素，
会盖在未定位的卡片**上面**，导致整页发灰。现在背景层改 `z-index: -1`，并让内容容器
`isolation: isolate` 建立独立层叠上下文，背景再也跑不出来。

自检（`APJS_DEBUG=fx`，安装版）：

```json
{"grid":1,"veil":1,"tilt":2,"tiltBound":2,"spot":2,"spotBound":2,
 "logLines":29,"gaugeArc":1,"needle":1,"animations":1}
```

`animations` 从 19 降到 1（只剩网格漂移那条 CSS 动画），日志行动画改成 `fill-mode: backwards`，
跑完即释放，不再堆积。

### 2026-11-20 二改：导航 Q 弹 + 光斑铺满

**Q 弹按压（`bindSpringy`）**

导航项不再只靠组件自带的选中态，按下/松开有弹簧反馈：

| 阶段 | 动画 |
| --- | --- |
| 按下 | `scale(1 → 0.92)`，90ms 加速（ease-in，符合"离开加速"） |
| 松开 | `scale(0.92 → 1.05 → 0.985 → 1)`，460ms `cubic-bezier(0.34, 1.56, 0.52, 1)`，带过冲回弹 |
| 键盘 | Enter / Space 同样触发，不只有鼠标有反馈 |
| 中指/取消 | `pointercancel`、`pointerleave` 也要回正，避免卡在缩放态 |
| Reduce Motion | 命中直接跳过动画 |

**光斑铺满所有按钮**

之前只给两个按钮加了 `data-spot`，其余没有。现在 `bindSpotlight` 的选择器改成
`button, a[href], [role="button"], [data-spot]`，由 MutationObserver 在页面变化后自动补绑。

自检（`APJS_DEBUG=fx`，安装版）：

```json
{"buttons":14,"spotBound":14,"springBound":5,"animations":1}
```

### 2026-11-20 三改：日志行入场提速

**问题**：原来是每行挂一次 `.ap-log-line` 动画（380ms），带来两个副作用——
① 首屏 20+ 行同时播，整片日志闪一下；② 每次轮询重渲染又会重播。

**改法**（`effects.js` 的 `markLogLines`）：

| 项 | 之前 | 现在 |
| --- | --- | --- |
| 触发范围 | 每一行都播 | 按行文本去重，**只有新到的行**才播 |
| 首屏 | 全部一起闪 | 只登记不加动画（首屏零动画） |
| 时长 | 380ms | **200ms**，`cubic-bezier(0.2,0.8,0.2,1)` |
| 位移 | 8px | 6px（更快时位移要更小，否则像抖动） |
| 高亮 | 18% 强调色 → 透明 | 14% → 6% → 透明，三段衰减，收尾不突兀 |
| 多行同时到达 | 齐步走 | 最多错位 25ms×5，最多 6 行 |
| 去重集合 | 无上限 | 只留最近 600 条，长期运行不涨内存 |

自检（`APJS_DEBUG=logflow`，安装版）：

```json
{"firstPaint":{"anim":0,"static":9,"total":9},
 "afterNew":{"anim":1,"static":9,"total":10}}
```

首屏 9 行**零动画**；新增 1 行时恰好 1 行播动画，其余保持静态。

### 2026-11-20 修「上次结果」一直显示旧结果

**根因**：界面读的是 `state.lastError`，而这个文件（`logs/last-error.txt`）**只在失败时写、成功时从不清理**。
所以只要历史上失败过一次，「上次结果」就永远停在那次的失败原因上，后面成功多少次都不动。

**改法**（后端先落盘，界面再读）：

1. `Paths.last_result` → `data/last-result.json`，**用 property 实现**：
   构造时算死会被子类改写的 `data_dir` 绕过（`JsPaths` 就踩了这个坑，文件写进了 `AutoPortalPy\data`）。
2. `logging_utils.save_last_result()`：记录 `ok / message / detail / code / attempt / at / source`；
   **成功时顺带 `clear_last_error()`**，把历史失败记录清掉。
3. 三条执行路径都写：
   | 路径 | 位置 |
   | --- | --- |
   | 界面点「立即连接」 | `Bridge.login` 的 worker |
   | 开机任务（`--run`） | `login.run_with_retries` 成功 / 最终失败分支 |
   | 手动运行源码 | 同 `run_autofill` 调用方 |
4. `_state()` 增加 `lastResult`，随 `result` / `state` 事件一起回传，界面无需额外请求。
5. 首页「运行概览 → 上次结果」显示 `时间 · 来源` + `成功/失败 · 消息`；
   只有旧数据（没有 `last-result.json`）时才退回读 `last-error.txt`，并标为「历史失败」。

**验证（安装版）**：

```
data/last-result.json
{"ok": true, "message": "已在线，跳过", "attempt": 1, "maxAttempts": 4,
 "source": "gui", "at": "2026-11-20 23:24:32"}

logs/last-error.txt 存在: False    ← 成功后历史错误被清掉
界面：上次结果 · 11-20 23:24 · 手动   →   成功 · 已在线，跳过（绿色）
```

## 单文件版（2026-11-22）

```powershell
python build_react.py            # 目录版 → release/AutoPortalReact/（装到 Programs 用这个）
python build_react.py --onefile  # 单文件 → release-single/AutoPortalReact.exe
```

单文件就是 `--onefile`，界面资源（`dist/`）仍用 `--add-data` 打进去，运行时从
`sys._MEIPASS` 解包提供 —— `main_react.py` 里 `_ASSET_ROOT` 本来就是这么取的，所以不用改代码。

| | 目录版 | 单文件版 |
| --- | --- | --- |
| 体积 | 78.3 MB（一堆文件） | **36.4 MB（一个 exe）** |
| 启动（窗口出现） | 1.2 s | **1.85 s** |
| 分发 | 整个目录一起拷 | 只拷 exe |
| data / logs | 在 exe 旁边 | 同样在 exe 旁边（便携） |

差异原因：单文件每次启动要把内部压缩包解到 `%TEMP%` 再运行，所以慢约 0.6 秒；
换来的是一个文件就能带走。

首次运行会沿用已安装版的配置：`settings.json` + `secret.dat`（DPAPI 密码）会自动复制到
exe 旁边的 `data/`，实测账号、密码、字体设置都在，不用重新配。

### 已把「桌面版」整体换成单文件（2026-11-22）

`%LOCALAPPDATA%\Programs\AutoPortal` 现在只有一个 exe，没有 `_internal` 目录：

```
Programs\AutoPortal\
├─ AutoPortal.exe    36.4 MB   ← 单文件版（从 release-single 复制，改名）
├─ data\            （原样保留：settings.json / secret.dat / fonts / last-result.json）
└─ logs\            （原样保留）
```

| 项 | 状态 |
| --- | --- |
| 桌面快捷方式 `AutoPortal.lnk` | 目标仍是同一个 `AutoPortal.exe`，无需改 |
| 计划任务 `AutoPortal-AutoFill-Neo` | 命令仍是 `AutoPortal.exe --run --quiet` |
| 旧目录版备份 | `%LOCALAPPDATA%\Programs\AutoPortal.bak-20261122-1152`（78.3 MB，含 exe + _internal） |

验证：

* 双击启动，窗口 **1.85 秒** 出现，账号 / 密码 / 字体 / 日志全部沿用；
* 用单文件跑开机任务形态：`AutoPortal.exe --run --quiet` → 退出码 0、耗时 3.1 秒、
  `logs` 写入「第 1/4 次执行 → 已在线，跳过」，`data/last-result.json` 更新为 `source: task`。

回退：把 `.bak-20261122-1152` 里的 `AutoPortal.exe` 与 `_internal` 复制回 `Programs\AutoPortal` 覆盖即可。

## 独立无头浏览器（2026-11-26）

新的认证方式，替代「用系统默认浏览器打开认证页」那一步。

### 它是什么

| 要求 | 做法 |
| --- | --- |
| **与本机浏览器独立** | 启动时带 `--user-data-dir=<data>/headless-profile`，是程序自己的配置目录：不读你的书签/历史/登录态，也不写；用完按进程树 `taskkill /T /F` 关掉 |
| **无头（无窗口）** | `--headless=new`，不弹窗、不抢焦点，开机任务里跑完全没动静 |
| 无窗口怎么填表 | 无头页面没有原生窗口，UI Automation 抓不到控件，所以改走 **DevTools 协议**（CDP）：`/json` 拿调试地址 → 最小 WebSocket 客户端 → `Runtime.evaluate` 在页面里执行填表脚本 |
| 填表脚本 | 等账号/密码框出现（最多 30s）→ 用原生 setter 赋值并派发 `input/change`（React 受控组件也认）→ 找 `#login` / `button[type=submit]` / 文案含「登录」的按钮 → 点击 → 等页面出现「注销/登录成功/success」 |
| 失败怎么办 | 找不到浏览器、开不到调试端口、页面没有账号密码框 → 记一条 warn，**回退到原来的窗口方式**，不会因为新功能反而连不上 |

代码在 `AutoPortalPy/autoportal/headless.py`（约 380 行，纯标准库：`urllib` + 手写 WebSocket）。
`login.run_autofill` 里在「已在线跳过」之后先试无头，失败再走老流程。

### 开关

设置页 →「行为与清理」→ **独立无头浏览器**（默认开）。
保存后写进 `settings.json` 的 `headlessBrowser`；关掉就完全走原来的窗口方式。

### 实测

用本地测试页（模拟认证页结构）跑完整链路：

```
INFO  使用独立无头浏览器（独立配置 + 无窗口）
INFO  启动独立无头浏览器：msedge.exe（端口 62292）
DEBUG 无头浏览器已打开：http://127.0.0.1:58123/portal_test.html
OK    独立无头浏览器登录成功          ← 填表 + 点击 + 结果判定全过
DEBUG 已关闭无头浏览器
```

用安装版 exe（`--run --quiet` 任务形态）跑同一条链路：退出码 0、耗时 **3.4 秒**，
`data/last-result.json` 写成 `"message": "登录成功（无头浏览器）", "source": "task"`。
exe 内 PYZ 里确认含 `autoportal.headless`，不是只在源码里能用。

## 日志整理（2026-11-26）

### 1) 「界面已启动」出现两条：真因是前端重复收（已修）

排查顺序与结论：

1. 先看**文件本身**：当天日志 47 行里，每个 pid 只有一对启动行（7 次启动 7 个不同 pid）——文件没有重复写；
2. 但界面上那两行连着出现两次、且 **pid 完全相同**，说明是同一份数据被前端收了两次。

链路是这样：`Bridge` 先订阅 logger → `logger.section("界面启动")` 写入文件并推一条 `log` 事件进队列
→ 窗口起来、前端 `bootstrap()` 从文件读到这两行 → 紧接着 `poll_events()` 又把队列里那两条事件发过来
→ 前端一追加，界面上就成两条了。

两侧都改了：

| 位置 | 改动 |
| --- | --- |
| `apjs/bridge.py` | `bootstrap()` 取完文件快照后 `_drain_events()` 清队列——快照已经包含这些行，事件不该再补一次 |
| `src/usePortal.js` | `log` 事件处理时，若与上一条（时间+级别+内容）完全相同就直接丢弃，兜底防重复 |

另外单实例守卫（`autoportal/single_instance.py`）保留：双击两次确实会起两份进程，虽然那是两行不同 pid，
但同样会造成"开了两个窗口抢同一份 data"的混乱。

### 2) 日志本身的改进

| 改动 | 说明 |
| --- | --- |
| 启动分节 | 每次启动写 `============ 界面启动 ============` + `AutoPortal 2.4.0 · pid 1234 · 界面（React 版）`，一眼能看出每次启动的分界 |
| 重复行抑制 | 同一句话 1.5 秒内重复只留一条，之后再出现时补一行 `上一条重复了 N 次，已省略`（轮询/重试最容易刷屏） |
| 旧日志清理 | 启动时 `clear_old_logs(days=7)`，只留最近 7 天 |
| 长 URL 截断 | `已获取到本次会话的认证地址` / `正在用默认浏览器打开` / `无头浏览器已打开` 这几条把查询串截到 96 字符，不再一行糊满界面 |
| 界面渲染 | 日志行改成三列：时间、级别不换行，内容独占一列折行——长地址换行时会在内容列缩进，不会跑回时间戳下面 |

### 实测

```
连开两次（安装版）：
  新增日志行: 2        ← 只有分节线 + 一行启动信息，没有第二条「已启动」
  进程: 只剩一个带窗口的 AutoPortal

任务形态：
  AutoPortal.exe --run --quiet → 退出码 0，日志正常追加
```

## 面板铺满窗口（2026-11-26）

日志页、诊断页原来给滚动区写死高度（520 / 460 px），窗口一大下面就空出一大块，很难看。

改成按实际位置量：新增 `src/useFillHeight.js`，

```
height = window.innerHeight − 元素距顶部的距离 − 底部留白（28px）
```

* 首帧 + 160ms 各量一次（等字体与卡片入场动画稳定）；
* 监听 `resize`，并用 `ResizeObserver` 盯住父容器，窗口缩放、换页面自动重算；
* 小于 240px 时给个下限，避免窗口被压扁时滚动区消失。

日志页和诊断页都换成了这个 hook（诊断页的报告区也一起铺满）。

实测（1266×800 的逻辑视口，innerHeight=763）：

```json
{"boxTop":105,"boxHeight":630,"cardBottom":745,"innerHeight":763}
```

630 = 763 − 105 − 28，卡片底部离窗口底只剩 18px 的内边距——原来固定 520 时这里空了 100 多像素。

## 右键拖拽复制（2026-11-26）

日志页、诊断页都可以**按住鼠标右键拖拽框选**，松手自动进剪贴板；右键单击某一行只复制那一行。

实现：`src/useRightDragCopy.js`

| 行为 | 做法 |
| --- | --- |
| 右键按住 | 落点命中哪一行就整行高亮（`rgba(124,92,255,.22)`），作为起点 |
| 拖动 | 实时算终点行，区间内整行高亮；上下反向拖也对 |
| 松手 | 把选中行拼成 `时间 级别 内容`（一行一条）写剪贴板，并弹提示「已复制 N 行」 |
| 右键单击 | 只复制落点那一行 |
| 右键菜单 | 面板内 `contextmenu` 一律拦掉，不会弹系统菜单 |
| Esc | 取消框选、清掉高亮 |
| 行标记 | 日志行本来就有 `data-log-line`；诊断报告每行也补了这个标记，走同一套逻辑 |

两个踩过的坑，记一下：

1. **不能用 ref 当依赖**：`useEffect(..., [ref])` 里 `ref.current` 首帧是 `null`，effect 只跑一次就再也不会绑定——
   现在 hook 接收**元素**（`useState` 存下来），元素一出现就绑。
2. **不要依赖原生 Selection**：日志行是三列 flex，`caretRangeFromPoint` 在列之间命中不稳，
   拖半天 `selection.toString()` 还是空的。改成按行矩形命中，稳定且能整行复制。

实测（安装版，真实右键拖拽）：

```
剪贴板行数: 6
2026-11-26 22:40:09 INFO ============ 界面启动 ============
2026-11-26 22:40:09 INFO AutoPortal 2.4.0 · pid 19692 · 界面（React 版）
…（共 6 行，一行一条，不再被拆成"时间/级别/内容"三行）
```

界面右上角同时弹出「已复制 6 行」提示（截图即为此状态）。

## 背景统一（2026-11-26）

现象：关于页、设置页滚到底，网格背景到某一行就断了，下面是一整块纯色 —— 看起来像"两种背景拼在一起"。

两个原因叠在一起：

| 原因 | 说明 | 改法 |
| --- | --- | --- |
| 容器只到内容高度 | `.ap-bg-grid` 是 `inset:0` 绝对定位，父容器（页面 Section）高度 = 卡片总高，内容比窗口矮时网格自然只到那儿 | `mountGrid()` 里按 `window.innerHeight − 顶部偏移 − 24` 给容器设 `minHeight`，内容再短背景也铺满；`resize` + `ResizeObserver` 自动重算 |
| 暗角遮罩把底部压成纯色 | `.ap-bg-veil` 的径向渐变从 62% 就开始往 `--color-background-body` 压，到 96% 完全不透明 | 改成轻暗角：58% 之前透明，最外圈只叠 26% 底色，网格始终保持可见 |

结果：关于页、设置页从顶到底都是同一张网格，没有分界线。

## 背景那道缝隙（2026-11-26 收尾）

上一版把网格层塞进页面 Section 里、再给 Section 撑高，结果底部还是留一条不带网格的窄边。
用 `document.elementFromPoint(x, innerHeight-6)` 探了一下，画那条边的是 **`.astryx-layout-content`**：

```
{ tag: "div", cls: "astryx-layout-content x9f619…", bg: "rgb(29, 38, 52)", bottom: 762, height: 719 }
```

它就是 AppShell 的内容区，自己带一层底色；页面 Section 只占它的一部分，
Section 之外（底部 20 多像素）露出的是这层纯色 —— 这才是"两种背景"的真身。
之前伸出去的 `inset: 0 0 -180px 0` 也白费，因为 Section 和内容区都会裁掉溢出。

### 最终做法

`mountGrid()` 改成**直接把网格画在内容区那层画布上**：

```js
const canvas = container.closest('.astryx-layout-content') || container;
canvas.style.backgroundImage = [轻暗角, 横向网格线, 纵向网格线].join(',');
canvas.style.backgroundSize = 'auto, 32px 32px, 32px 32px';
canvas.style.backgroundPosition = `0 0, ${offsetX}px ${offsetY}px, ${offsetX}px ${offsetY}px`;
```

* 一块画布铺满整个内容区，底边、左右边都在里面，不会再出现"另一块"
* `backgroundPosition` 按 Section 的偏移量对齐，切页时线条不会跳
* `resize` + `ResizeObserver` 重新对齐
* 顺手抹掉了两处副作用：内容区横向多 1px 导致的横条滚动条、`html/body` 本身的原生滚动条

实测（安装版 关于页）：

```
底部最后 70px 放大 4 倍 → 网格线一直画到窗口最底边，没有纯色条
右侧边缘 → 无滚动条
```

## 账号模板（2026-11-27）

设置页「认证页与账号」卡片最上面多了一行：**账号模板** 选择器 + 「自定义模板」+「删除模板」（选择和字体那排同款 `Selector`）。

### 一条模板存什么

`认证页地址 / 登录页标题关键字 / 账号 / 密码`，四样打包成一条。选模板 → 这四项一次性换掉。

### 加密

存放位置 `data/templates.json`，只有 `id / name / created / updated` 是明文，内容是**整块 DPAPI 加密**后 base64：

```json
{"id": "tpl-e19e42ef", "name": "学校", "created": "...", "blob": "AQAAANCMnd8BFdERjHoAwE/Cl+sBAAAA…"}
```

* 换 Windows 用户、换机器都解不开（和 `secret.dat` 同等待遇）
* 实测：文件里搜不到账号 `19170195855` 也搜不到密码明文
* 解不开的老模板在下拉里标「解不开（换了 Windows 用户？）」，不会让整个列表崩掉

### 自定义模板弹窗

点「自定义模板」→ `Dialog`：模板名（必填，同名覆盖）+ 地址 / 标题 / 账号 / 密码，默认用当前表单内容打底；密码留空表示沿用已保存的密码。

### 套用行为

选中即生效（不用再点保存）：

1. 后端把 `url / pageTitle / username` 写回 `settings.json`
2. 密码用 `secrets_win.save_password` 写回 `secret.dat`
3. 返回最新 state，表单自动同步

代码：`autoportal/templates.py`（存储与加解密）、`apjs/bridge.py` 的 `list_templates / save_template / apply_template / delete_template`、`src/components/TemplateDialog.jsx`、`src/pages/SettingsPage.jsx`。

### 实测（真实界面点击，非模拟）

```
自定义模板 → 弹窗出现 → 5 个输入框 → 保存 → 弹窗关闭
后端模板数 1，含「自动化模板」
下拉项显示「自动化模板 / tpluser」
选中后 settings.json = http://127.0.0.1:9999/login | 测试标题 | tpluser
secret.dat 解开 = tplpass
删除模板 → 列表为空
```

### 「存为模板」快捷按钮（2026-11-27 追加）

模板那一行现在是三个按钮：

```
账号模板 [ 选择模板自动套用 ▾ ]  [+ 自定义模板]  [🔖 存为模板]  [🗑 删除模板]
```

* **自定义模板**：弹窗里可以改名、改地址/标题/账号/密码（先填好再存）
* **存为模板**：直接用**表单里当前填的内容**存一条，弹窗只问「模板名」，并把将要保存的四项列出来给人核对
  （密码那一行显示「用表单里刚填的密码 / 用已保存的密码 / 还没有密码」，不会把密码回显出来）
* 存完自动把新模板设为当前选中项

组件：`src/components/TemplateNameDialog.jsx`（只问名字的轻量弹窗）与 `TemplateDialog.jsx`（完整编辑）并存。

实测（真实点击，把地址框改成 `http://marker.local/typed-value` 后点「存为模板」）：

```
弹窗只 1 个输入框，文案含「将要保存的内容 / 地址 / 标题关键字 / 账号 / 密码」
弹窗预览含 marker.local
保存 → 后端模板：快速模板:19170195855、改址模板:19170195855
套用「改址模板」→ settings.json 的 url = http://marker.local/typed-value
```

最后一行是关键：存进去的是**表单里刚输入的值**，不是 settings.json 里的旧值。

## 全量自检（2026-11-27）

用三个调试钩子（`APJS_DEBUG=audit2/audit3/audit4`）在真机跑了一遍，覆盖功能面、流畅度、以及这几次新加的东西。

### 覆盖到的检查项

| 类别 | 项目 | 结果 |
| --- | --- | --- |
| 页面 | 连接 / 设置 / 诊断 / 日志 / 关于 五个路由 | 全部 `routed: true`，hash 正确 |
| 桥接 | 25 个 API 方法是否都在 | 缺失 0 |
| 模板 | 新建 / 列表 / 套用 / 删除 | 全部 ok，套用后 url 正确 |
| 日志 | 行数、相邻重复、面板铺满、右键绑定 | 36 行、重复 0、铺满、已绑定 |
| 无头开关 | state 里类型与值 | boolean / true，开关 1 个 |
| 热键 | F5 / Ctrl+D / Ctrl+S / Esc | 未报错，Ctrl+D 正确跳诊断页 |
| 诊断 | 真跑一次 | 21 行报告，2 行以上耗时 0.9s |
| 网络 | 测试网络、立即连接 | 都成功：日志出现"网络已连通"、"当前网络已在线，无需登录" |
| 复制 | 复制日志、复制报告 | 剪贴板实测：1612 字符 / 623 字符 |
| 字体 | 切到楷体再切回 | 两次都 ok |
| 流畅度 | 空转 1.2s + 卡片上滑 1.2s | 平均 6.06 ms/帧、最大 6.3 ms、掉帧 0 |
| 启动 | DOM 就绪 / 冷启动到窗口出现 | 117 ms / 1.80 s（内存 123 MB） |
| 错误 | window.error + unhandledrejection | 0 条 |

### 发现并修掉的问题

1. **两个模板弹窗常驻 DOM** —— 关闭状态下 `<dialog>` 内容仍在渲染，设置页凭空多出「保存模板 / 取消 / 保存」等隐藏按钮（无障碍和首帧渲染都受影响）。
   改成按需渲染 `{open ? <Dialog/> : null}`，实测 `dialogsInDom: 0`、残留按钮 0。
2. **复制日志 / 复制报告原来静默失败** —— `.catch(() => {})` 把 WebView2 剪贴板被拒的情况吞了，用户只会觉得"点了没反应"。
   抽出 `src/clipboard.js`（标准 API → textarea+execCommand 兜底），三处复制（日志页按钮、诊断页按钮、右键拖拽）统一走它，并给出「已复制 N 行」提示。
   实测剪贴板真的拿到了 28 行日志 / 21 行报告。
3. **日志页「重新读取」没有加载反馈** —— 接上已有的 `refreshBusy`，按钮现在会转圈。

顺手补的两处：模板选择器为空时给 `emptyText`（"还没有模板：点右边『存为模板』或『自定义模板』新建一条"）；
`audit2` 自己的还原逻辑改成用审计开始时的配置快照，不再写死地址（之前会把 wlanuserip 等查询串弄丢）。

## 无头模式 `no-submit` 修复（2026-11-27）

### 现象

真机日志出现：

```
INFO  使用独立无头浏览器（独立配置 + 无窗口）
DEBUG 无头浏览器已打开：http://182.98.163.154:1500/a79.htm?…
ERROR 独立无头浏览器提交后没有看到成功标志
```

界面提示「无头浏览器认证未成功 / 阶段=no-submit」，页面文案是正常的登录页（保存密码 / 江西科技学院 / 账号 密码）。
也就是说：**账号密码框找到了、也填进去了，但没找到"提交"控件**。

### 怎么会找不到提交控件

把门户页面抓下来看：`a79.htm` 的 `<body>` 是**空的**，整页由 `a41.js` 里 `page.run()` 动态生成（Dr.COM 门户）。
旧脚本的候选只覆盖 `button[type=submit]`、`input[type=submit]`、`button`、`a`，并且要求文本匹配 `登录|登陆|连接|上网`；
Dr.COM 这类门户常把提交做成 `input[type=button]`（`name="0MKKey"`），按钮文字还是「登 录」这种带空格的写法，两个条件都不满足 → 一个都匹配不上。

顺带发现另外两个隐患：门户可能把表单放在同源 iframe 里（脚本只看主文档），以及有些门户只认回车提交。

### 改法（`autoportal/headless.py` 的 `_FILL_JS` 重写）

| 环节 | 现在的做法 |
| --- | --- |
| 找输入框 | 优先 Dr.COM 的 `input[name="DDDDD"]` / `input[name="upass"]`，再按 `name/id/type` 兜底 |
| 搜索范围 | 主文档 + 所有能访问的同源 `iframe`（`contentDocument`） |
| 找提交控件 | 阶梯：`input[name="0MKKey"]` → `input[type=submit]` → `input[type=button]` → `input[type=image]` → `button` → `[role=button]` → `a` → `[onclick]` → class 含 `login/submit/btn` |
| 文本匹配 | 先去掉所有空白再比，所以「登 录」「注 销」「连 接」都认 |
| 找不到按钮 | 依次试：回车 keydown → `page.login()` / `doLogin()` / `submitLogin()` → `form.requestSubmit()` / `form.submit()` |
| 已登录 | 页面出现「您已经成功登录 / 注销 / 已登录」直接算成功，不再硬填 |
| 成功判定 | 文案命中，或 URL 出现门户配置里的成功标志 `Dr.COMWebLoginID_3.htm` |
| 认不出结构 | **回退到常规窗口方式**（返回 None），不再直接判失败；日志里写出尝试过的动作 + 页面可见控件清单，下次一眼能看出按钮长什么样 |

> 顺带修了个时机问题：门户整页是异步渲染的，一进页面就读正文会读到空文本，
> 之前"已登录"判断因此失效。现在把"等密码框"和"等已登录文案"放在同一个循环里，谁先到算谁。

### 实测

| 场景 | 结果 |
| --- | --- |
| 本地页，提交是 `input[type="button"] value="登 录"`（带空格） | 登录成功 |
| 本地页，**没有按钮**、只能回车提交 | 登录成功（走 `enter`） |
| 真实门户（当时在线，页面是注销页） | `已在线（页面显示已登录）` |
| 完整流程 `login.run_autofill`（本地 HTTP 页） | 2.2 s 成功，日志干净 |

安装版已确认打包了这段新逻辑（PYZ 里 `already-online / 0MKKey / requestSubmit / contentDocument / submit-form` 都在）。

## 记住选中的模板（2026-11-27）

需求：保存设置时，也把「当前选中哪条模板」一起存下来，下次打开界面下拉还停在那一项。

### 落到哪

`settings.json` 新增一个键 `templateId`（默认空串）：

```json
{"url": "http://…", "pageTitle": "上网登录页", "username": "19170195855",
 "templateId": "tpl-c531a7fb", "...": "..."}
```

三处会写它：

| 动作 | 行为 |
| --- | --- |
| 点「保存配置」 | 表单里当前的 `templateId` 一起落盘 |
| 选中模板（自动套用） | 后端 `apply_template` 直接把这条 id 写进设置，界面刷新后下拉不会跳回空 |
| 删除模板 | 删掉的正好是选中项时，自动把 `templateId` 清空，不留一条指向不存在模板的悬空值 |

前端把原来独立的 `templateId` 局部 state 并进了表单 `form.templateId`，这样「保存配置」天然带着它走；
「存为模板」建完新条目后也会自动选中它，再点保存就记下来了。

### 实测

```
存为模板「__persist2__」→ 保存配置
  state.settings.templateId = tpl-c531a7fb
  settings.json 里 templateId  = tpl-c531a7fb
重启应用 → 设置页下拉显示「__persist2__」，state 里仍是 tpl-c531a7fb
删除这条模板 → settings.json 的 templateId 变回空串
```

### 老配置的自动认领

升级上来的 `settings.json` 里还没有 `templateId`（安装版就是这种情况：只有一条模板「宽带」，但键是空的）。
为了不让用户以为"模板没记住"，`_settings_view()` 加了一条只读兜底：

> 找不到 `templateId` 时，如果某条模板的**账号**和当前账号一致（模板里存了地址就再比一次地址），
> 就把这条当作"已选中"返回给界面。**只影响显示，不写盘**——用户点一次「保存配置」才会真正落盘。

实测（安装版数据，只读检查）：`界面会显示的 templateId = tpl-353b114c`，`settings.json` 里仍然没有这个键，
即"认出来但不偷偷改文件"。

### 启动耗时（这次顺带复测）

单文件 exe 冷启动到窗口出现，连测两次三个版本：

```
旧版 00:46（无模板）   4.33s / 4.04s
上一版 07:24（有模板） 4.36s / 3.99s
当前版 07:26          4.22s / 4.02s
```

三版基本一致 —— 说明模板这几项功能**没有拖慢启动**；之前记的 1.80s 是偶发（那次的窗口其实来自前一个实例）。
这 4 秒里大部分是 onefile 自解压（每次启动都要把 36 MB 解开到临时目录）。想更快可以改成 onedir 分发
（解压只做一次），代价是一个文件夹而不是单个 exe —— 需要的话我可以另出一版 `release\` 目录版对比。

## 密码框「显示密码」（2026-11-27）

设置页「认证页与账号」里的密码输入框右侧多了一个按钮：

* 默认 `type="password"`，只看到圆点
* 点「显示密码」→ 切成 `type="text"`，明文显示，按钮变成「隐藏密码」
* 再点一次切回圆点；只切换显示方式，不改值、不影响保存

实现是一个小复用组件 `src/components/PasswordField.jsx`（`TextInput` + 右侧 `Button`，`align="end"` 对齐），
设置页和「自定义模板」弹窗里的密码框都换成了它，两处行为一致。

实测（真机点击）：

```
初始类型 password → 点「显示密码」→ text，值可读（test-visible-123）→ 点「隐藏密码」→ 回 password
模板弹窗里的密码框同样是 password 类型、同样有「显示密码」按钮
版式：输入框中心 362 / 按钮中心 362，dy = 0，间距 15px
```

### 密码框改造（2026-11-27，最终方案见下方「背景显示」）

原来的密码框是空的，只有一句 placeholder「留空表示不修改已保存的密码」。
改成：**进设置页就把已保存的密码填进去**（以圆点显示），点右侧「显示密码」才看得见明文。

| 环节 | 做法 |
| --- | --- |
| 取值 | 新增桥接方法 `reveal_password()`，本地 DPAPI 解密 `secret.dat` 后交给界面；**不放进 `_state()`**，避免明文跟着每次状态刷新到处传 |
| 预填 | `usePortal` 在 bootstrap 后（`hasPassword` 为真）取一次，存进 `savedPassword`；设置页收到后填进 `form.password`，用户手动改过就不再覆盖（`pwdTouched`） |
| 显示 | `PasswordField` 已有开关：`type` 在 `password` / `text` 之间切，值不变 |
| 保存 | 如果表单里的密码和已保存的一致，`saveSettings` 会按「未修改」发送（空串），不重复重写 DPAPI 文件 |

实测：

```
设置页打开 → input.type=password，已预填（长度 7）
点「显示密码」 → type=text，值与预填一致
点「保存配置」 → hasPassword 仍为 true，secret.dat 的 SHA256 与操作前完全一致（没被无谓重写）
```

### 再修：密码框里的圆点会自己消失（2026-11-27）

第一版预填有个毛病：密码框先显示圆点，过一两秒又变回占位符「留空表示不修改已保存的密码」。

原因是 `useEffect([state?.settings])` 里直接 `setForm(toForm(state.settings))`：
而 `toForm()` 里 `password` 恒为空串，**每次状态刷新都会把密码框清空一次**；
负责预填的那个 effect 只依赖 `[savedPassword, pwdTouched]`，清空后不会重新填，于是就成了空框。

改法两条：

1. 同步设置时保留密码：`setForm(prev => ({...toForm(state.settings), password: prev.password}))`
2. 表单里不再存"预填值"，改成**派生显示值**：
   `passwordValue = pwdTouched ? form.password : (form.password || savedPassword)`
   —— 用户没动过就显示已保存的密码（`type=password` 天然是圆点），动过就显示输入内容。
   这样无论状态刷新多少次，圆点都在。

保存语义没变：`form.password` 依旧是"用户新输入的密码"，没动过就是空串，`saveSettings` 按"未修改"发送，
不会重复重写 `secret.dat`。占位符也改成按状态提示（有密码时提示"如需修改密码，直接在这里输入新密码"）。

实测（安装版 exe，连跑四次量：

```
刚打开        type=password  len=6
状态刷新后    type=password  len=6      ← 不再消失
点显示密码后  type=text      len=6      ← 明文可见
点隐藏密码后  type=password  len=6
再刷新一次后  type=password  len=6
```

## 密码「放进输入框背景」而不是填进输入框（2026-11-27 定稿）

用户要的效果：输入框**值保持空**（"留空 = 不修改"的语义不变），已保存的密码以**背景文字**的形式浮在框里；
点右侧「显示密码」把背景文字换成明文，再点回圆点。

实现（`src/components/PasswordField.jsx` + `src/pages/SettingsPage.jsx`）：

| 状态 | 输入框 value | 背景文字（placeholder） |
| --- | --- | --- |
| 有已保存密码，默认 | 空 | `••••••••`（固定 8 个圆点，不泄露真实长度） |
| 点了「显示密码」 | 空 | 已保存密码的明文 |
| 用户开始输入 | 输入内容 | 被输入内容盖住（浏览器行为） |
| 没有已保存密码 | 空 | 「请输入密码」 |

* `PasswordField` 新增 `maskedPlaceholder` / `shownPlaceholder`，按显示开关二选一传给 `TextInput` 的 placeholder
* 设置页不再把密码写进 `form.password`；`saveSettings` 里它仍是空串 → 按"未修改"处理，不重写 `secret.dat`
* 模板弹窗同理：密码框留空即沿用已保存的密码

实测（安装版 exe）：

```
刚打开        type=password  value=""            placeholder="••••••••"
状态刷新后    type=password  value=""            placeholder="••••••••"   ← 不会消失
点显示密码后  type=text      value=""            placeholder="（明文密码）"  ← 背景可见
点隐藏密码后  type=password  value=""            placeholder="••••••••"
输入新密码后  type=password  value="newpass-test" placeholder="••••••••"   ← 输入内容盖住背景
输入后点显示  type=text      value="newpass-test" placeholder="（明文密码）"
```

顺带修了个自检脚本的副作用：`audit2` 套用测试模板时会把 `secret.dat` 写成模板里的密码，
现在会在审计前把密码也快照下来，结束后一并还原。

### 圆点间距（2026-11-27）

截图里圆点拉得很开，原因不是字距，而是**字体**：界面字体是仿宋，仿宋里 `•` 的宽度是 **14px/个**，
换成 Figtree 只有 5.69px —— 同一个字符串宽度差 2.5 倍。

两步修：

```css
input[autocomplete="new-password"]::placeholder {
  font-family: "Segoe UI", "Microsoft YaHei UI", sans-serif;  /* 西文点最窄的系统字体 */
  letter-spacing: -1.6px;                                      /* 再收一点 */
}
```

* 只作用于密码框的 placeholder，输入的文字字体不受影响（中文提示「请输入密码」走系统回退，照常显示）
* 点数从 8 个改成 10 个，间距收紧后长度也不显得空

实测（安装版，界面字体是仿宋）：

| | 改之前 | 改之后 |
| --- | --- | --- |
| placeholder 字体 | 仿宋 | Segoe UI |
| 单点宽 | 14 px | 5.69 px |
| 字距 | 0 | −1.6 px |
| 总宽（8 点 → 10 点） | 112 px | 40.9 px |

同样的点数下窄了约 1/3，看上去就是正常密码框那种密集圆点。

## 首次启动免责声明（2026-11-27）

第一次打开（`settings.disclaimerAccepted` 还是 false）会弹一个**关不掉**的声明窗口，点「确认并开始使用」之后才进主界面。

### 窗口里有什么

* 四条说明：只在你的电脑上运行（密码 DPAPI 加密、不上传）；请自行确认所在环境是否允许自动化登录；
  门户改版可能失效但不会损坏数据；出问题请把日志发作者邮箱
* 作者与邮箱（来自 `autoportal/__init__.py` 的 `__author__` / `__author_email__`）
* 按钮：**复制作者邮箱**、**打开日志目录**（方便一次性把日志/截图打包发出去）、**确认并开始使用**
* `purpose="required"`：Esc 和点遮罩都关不掉，必须点确认

### 记住状态

点确认 → 桥接 `accept_disclaimer()` 把 `disclaimerAccepted = true` 写进 `settings.json`，以后不再弹。
「关于」页也加了一行作者与邮箱，方便用户随时找到联系方式。

### 实测

```
首次启动：弹窗出现 = true，含确认/复制邮箱/打开日志三个按钮
按 Esc    → stillOpenAfterEsc = true（关不掉）
点确认    → 关闭，state 里 disclaimerAccepted = true，settings.json 同步写入
第二次启动：shown = false
安装版冷启动同样弹窗（作者 YG / 邮箱 yg@example.com），确认后写盘
```

> 作者信息集中在 `AutoPortalPy/autoportal/__init__.py`，改一次两处都生效：
>
> ```python
> __author__ = "离心田"
> __author_email__ = "3364354579@qq.com"        # 主邮箱
> __author_email2__ = "xintiandeng59@gmail.com" # 备选邮箱
> ```
>
> 声明弹窗和「关于」页会同时显示两个邮箱，「复制作者邮箱」一次复制两个（`qq; gmail`）。
