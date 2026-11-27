"""AutoPortal · 校园网自动认证（功能核心）。

界面在 AutoPortal_React/，通过 apjs/bridge.py 调用这里；本包不含任何界面代码：
  * 配置读写 / DPAPI 加密密码（data/secret.dat）
  * 网络探测（裸请求、在线判定、TCP 可达、会话地址刷新）
  * 两种认证方式：UI Automation 驱动浏览器窗口；或独立无头浏览器（DevTools 协议）
  * 账号模板（地址 / 标题 / 账号 / 密码整块加密）
  * 开机自启计划任务（注册 / 修复 / 删除）
  * 失败重试（新进程重启 / 原地重试）、日志与失败报告
"""

__version__ = "2.4.0"
__author__ = "离心田"
# 换联系方式只改这三行；首次启动的免责声明和「关于」页都读它
__author_email__ = "3364354579@qq.com"
__author_email2__ = "xintiandeng59@gmail.com"   # 备选邮箱（Gmail 更稳，QQ 更快）
__app_name__ = "AutoPortal"
__app_title__ = "AutoPortal · 校园网自动认证"
