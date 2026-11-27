# AutoPortal · 校园网自动认证

[![CI](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=white)](https://react.dev/)
[![Platform](https://img.shields.io/badge/Platform-Windows-0078D4?logo=windows&logoColor=white)](#)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

一套跑在自己电脑上的校园网 Portal 自动登录工具：Python 负责找认证页、填账号密码、提交、按策略关页面；界面是 React + Astryx，装在 pywebview（WebView2）里。

没有云服务、没有账号同步。密码用 Windows DPAPI 加密后只存在本机，程序只在你自己的网络里发请求。

> 仅限在你有权使用的网络与设备上使用。请先确认所在环境允许这类自动化登录，出了事别赖工具。

## 功能

- **自动认证**：定位认证页窗口 → 填账号密码 → 提交 → 按策略关闭页面；检测到已在线就跳过
- **独立无头浏览器**：自带浏览器配置、无窗口运行，走 DevTools 协议填表；页面结构认不出来时自动回退到窗口方式
- **账号模板**：把「认证页地址 + 标题关键字 + 账号 + 密码」存成模板，一键切换；整块 DPAPI 加密
- **开机自启**：注册计划任务，失败时回退到启动文件夹
- **失败重试**：新进程重启 / 原地重试，按配置的次数与间隔
- **诊断与日志**：环境 / 窗口 / 控件快照，按天分文件，日志可框选复制
- **界面**：深浅主题、自定义字体上传、动效统一由 Astryx 主题驱动

## 工作原理

```
┌──────────────────────────────┐        ┌──────────────────────────────┐
│ 界面 AutoPortal_React/       │        │ 功能核心 AutoPortalPy/       │
│ React 19 + Vite + Astryx     │◀───▶  │ autoportal/（纯 Python）     │
│ pywebview / WebView2         │  bridge │ 登录 · UIA · 无头浏览器 ·    │
└──────────────────────────────┘        │ 模板 · 设置 · 日志 · 自启    │
                                        └──────────────────────────────┘
```

- 前端所有动作都走 `ApiProxy.call(method, args)` → `apjs/bridge.py`，前端不直接碰系统 API
- 认证有两条路：UI Automation 驱动浏览器窗口（稳），或自带的 headless 浏览器走 DevTools 协议（快、不闪窗）
- 运行时数据（`data/`、`logs/`）落在程序目录或安装目录，**不会进仓库**

## 目录结构

```
.
├─ AutoPortal_React/          # 界面 + 入口 + 打包
│  ├─ src/
│  │  ├─ App.jsx              # 外壳：导航、主题、快捷键
│  │  ├─ pages/               # 连接 / 设置 / 诊断 / 日志 / 关于
│  │  ├─ components/          # 提示框、模板弹窗、仪表盘、密码框…
│  │  ├─ usePortal.js         # 所有状态与动作（bootstrap / 事件轮询 / 保存 / 诊断）
│  │  ├─ motion.js            # 页面与图标动效
│  │  ├─ debug-harness.js     # APJS_DEBUG 自检脚本（开发用，生产不触发）
│  │  ├─ themes/autoportal/   # 主题构建产物（js / css / 类型声明）
│  │  └─ effects.js           # 背景、光斑、倾斜等视觉增强
│  ├─ themes/autoportal/      # 主题源工程（编辑器写的 settings / palette / tokens）
│  ├─ apjs/bridge.py          # Python ↔ JS 桥接层
│  ├─ main_react.py           # 入口：本地静态服务 + 开窗口
│  ├─ build_react.py          # PyInstaller 打包
│  └─ docs/DEVLOG.md          # 开发日志（每次改动的原因与实测记录）
└─ AutoPortalPy/
   ├─ autoportal/             # 功能核心：login / headless / uia / netprobe / …
   ├─ assets/                 # 图标
   └─ tests/                  # 认证页 mock（无头模式联调用）
```

## 快速开始

环境要求：Windows 10/11（需要 WebView2，Win11 自带）、Python 3.10+、Node 20+（只在构建界面时需要）。

```powershell
# 1) Python 依赖
pip install -r AutoPortalPy/requirements.txt

# 2) 构建界面
cd AutoPortal_React
npm install
npm run build          # 产物在 dist/

# 3) 启动
cd ..
python AutoPortal_React/main_react.py
```

第一次打开会弹免责声明，确认后进设置页填认证页地址和账号密码，点「立即连接」试一次。

### 命令行

```powershell
python AutoPortal_React/main_react.py --run --quiet   # 静默跑一次（开机任务用的就是这条）
python AutoPortal_React/main_react.py --check         # 不开窗口，打印一次状态自检 JSON
python AutoPortal_React/main_react.py --demo=settings,logs   # 调试：自动依次切页
```

## 打包

```powershell
cd AutoPortal_React
python build_react.py --onefile   # 单文件 exe → release-single/
python build_react.py             # 文件夹 → release/
python build_react.py --install   # 打包后覆盖安装到 %LOCALAPPDATA%\Programs
```

需要先 `npm run build` 生成 `dist/`。依赖装在独立目录时用环境变量指过去：

```powershell
$env:APJS_PYLIBS = "D:\pylibs"
```

## 开发

```powershell
# Python：静态检查 + 语法校验
pip install ruff
ruff check AutoPortalPy AutoPortal_React/apjs
python -m compileall -q AutoPortalPy AutoPortal_React/apjs

# 前端：开发服务器（默认浏览器里预览，接口走真实 pywebview 时才有数据）
cd AutoPortal_React && npm run dev
```

调试开关走环境变量 `APJS_DEBUG=<名字>`，例如 `layout`（面板高度）、`audit2`（全量自检）、`pw`（密码框）、`disc`（免责声明）。全部清单见 `src/debug-harness.js`。

## 隐私与安全

- 账号密码用 Windows DPAPI 加密，绑定当前 Windows 用户，换用户或换机器解不开
- 程序不联网上传任何东西；只有访问你自己的校园网认证页和网络探测地址
- 仓库里不含任何真实账号、密码、日志，`.gitignore` 已排除 `data/`、`logs/`、`secret.dat` 等运行期文件
- 发现安全问题请邮件联系作者（见下），不要直接开公开 issue

## 已知限制

- 只在 Windows 上验证过（依赖 UI Automation、DPAPI、WebView2）
- 各校认证页结构不同，遇到认不出的页面需要补规则；无头模式失败会自动回退窗口模式
- 目前没有自动化测试，`tests/` 下是两个 mock 认证页，供无头模式手动联调

## 许可证

[MIT](LICENSE)

## 作者

离心田 · [3364354579@qq.com](mailto:3364354579@qq.com) · [xintiandeng59@gmail.com](mailto:xintiandeng59@gmail.com)

遇到问题，把 `logs/` 里的日志（必要时加截图）发到上面邮箱，说明系统版本和当时的操作，会好定位很多。
