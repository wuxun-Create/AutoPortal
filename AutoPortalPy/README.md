# AutoPortalPy —— 功能核心

纯 Python，不含任何界面代码。`AutoPortal_React/apjs/bridge.py` 把这里的模块包装成前端可调用的方法。

## 模块

| 模块 | 职责 |
| --- | --- |
| `login.py` | 认证主流程：找认证页 → 填表 → 提交 → 按策略关页面；含无头浏览器分支与回退 |
| `headless.py` | 独立无头浏览器：自己的 user-data-dir + DevTools 协议填表（DDDD/upass、MNKey、iframe、回车、表单提交） |
| `netprobe.py` | 在线判定、TCP 可达、会话认证地址刷新 |
| `uia.py` | UI Automation：找认证页窗口、找输入框、点提交、关页面 |
| `templates.py` | 账号模板：地址 / 标题 / 账号 / 密码整块 DPAPI 加密，存 `data/templates.json` |
| `settings.py` | 配置读写、默认值、字段校验 |
| `secrets_win.py` | Windows DPAPI 加解密（`secret.dat`） |
| `logging_utils.py` | 日志：文件 + 事件订阅、重复行抑制、按天分文件 |
| `tasks.py` | 开机自启计划任务（注册 / 修复 / 删除 / 回退启动文件夹） |
| `diagnostics.py` | 环境 / 窗口 / 控件快照 |
| `single_instance.py` | 单实例互斥（命名互斥量 + 唤起已有窗口） |
| `app_paths.py` | 数据目录解析（源码运行 / 打包运行 / 安装版） |
| `browser.py` / `proc.py` | 打开默认浏览器、进程枚举 |
| `fonts.py` | 用户字体导入与系统字体枚举 |
| `uninstall.py` | 完全卸载（清任务、快捷方式、目录） |

入口是 `AutoPortal_React/main_react.py`；单独引用本包时，`autoportal/` 的上级目录要在 `sys.path` 里。

## 依赖

```powershell
pip install -r requirements.txt
```

只在运行时需要 `pywebview` / `pythonnet` / `clr_loader` / `bottle`；`uiautomation` 与 `pillow` 供窗口自动化与截图使用。

## 自测

`tests/portal_mock.html` 与 `tests/portal_mock_e2e.html` 是模拟认证页（表单 id `userId` / `passwd`，按钮文字「登 录」），可以直接用浏览器打开，配合 `--check` / `--run` 调无头模式。

目前没有自动化测试套件，只有上面的 mock 页面；改认证流程时建议手动跑一遍真实网络 + mock 两条路。
