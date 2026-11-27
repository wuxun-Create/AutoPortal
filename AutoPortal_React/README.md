# AutoPortal_React

AutoPortal 的界面层：React 19 + Vite + Astryx，跑在 pywebview（WebView2）里。功能全部来自上一级的 `AutoPortalPy/`。

## 结构

| 路径 | 作用 |
| --- | --- |
| `src/App.jsx` | 外壳：AppShell + TopNav、主题切换、快捷键、提示层 |
| `src/pages/` | 连接 / 设置 / 诊断 / 日志 / 关于五个页面 |
| `src/usePortal.js` | 状态与动作：bootstrap、事件轮询、保存、模板、诊断、字体 |
| `src/debug-harness.js` | `APJS_DEBUG=<名字>` 触发的自检脚本（开发用） |
| `src/motion.js` | 页面与图标动效 |
| `src/themes/autoportal/` | 主题构建产物 |
| `themes/autoportal/` | 主题源工程（编辑器写出的 settings / palette / tokens） |
| `apjs/bridge.py` | Python ↔ JS 桥接：前端只调 `ApiProxy.call(method, args)` |
| `main_react.py` | 入口：起本地静态服务（禁缓存）、开窗口、单实例 |
| `build_react.py` | PyInstaller 打包（把 `dist/` 一起带走） |
| `docs/DEVLOG.md` | 开发日志：每次改动的原因与实测记录 |

## 构建与运行

```powershell
npm install
npm run build                     # → dist/
python main_react.py              # 源码运行
```

打包见上一级 [README](../README.md)。

## 约定

- 只用 Astryx 组件，不手写 `<div>` 布局；颜色、圆角、间距走主题 token
- 前端不直接碰系统 API，一切经 `bridge`；新增能力时两边一起加
- 调试脚本统一放 `debug-harness.js`，不要写回 `App.jsx`

顶层说明、依赖安装与常见问题：[../README.md](../README.md)
