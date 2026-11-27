import {useState} from 'react';
import {Button} from '@astryxdesign/core/Button';
import {Card} from '@astryxdesign/core/Card';
import {Divider} from '@astryxdesign/core/Divider';
import {Grid} from '@astryxdesign/core/Grid';
import {Heading} from '@astryxdesign/core/Heading';
import {Icon} from '@astryxdesign/core/Icon';
import {HStack, VStack} from '@astryxdesign/core/Stack';
import {Text} from '@astryxdesign/core/Text';
import {FolderOpenIcon, TrashIcon} from '@heroicons/react/24/outline';

function PathRow({label, value}) {
  return (
    <VStack gap={0.5}>
      <Text type="supporting">{label}</Text>
      <Text type="code">{value || '—'}</Text>
    </VStack>
  );
}

export function AboutPage({portal}) {
  const {state, actions} = portal;
  const [armed, setArmed] = useState(false);

  return (
    <VStack gap={4}>
      <Grid columns={{minWidth: 360, max: 2}} gap={4}>
        <Card elevation="low">
          <VStack gap={3}>
            <HStack gap={2} align="center">
              <Heading level={3}>AutoPortal</Heading>
              <Text type="supporting">v{state?.version || '—'}</Text>
            </HStack>
            <Text type="supporting">
              界面是 React + Astryx 组件，窗口用 WebView2 承载；功能调用同一套 Python 模块
              （login / tasks / diagnostics / settings / secrets_win / fonts / netprobe / browser / uia）。
            </Text>
            <Divider />
            <HStack gap={2} wrap="wrap">
              <Text type="supporting">配置状态</Text>
              <Text weight="semibold">{state?.configured ? '已配置' : '未配置'}</Text>
              <Text type="supporting">·</Text>
              <Text type="supporting">密码</Text>
              <Text weight="semibold">{state?.hasPassword ? '已保存（DPAPI）' : '未保存'}</Text>
              <Text type="supporting">·</Text>
              <Text type="supporting">开机自启</Text>
              <Text weight="semibold">{state?.task?.installed ? state.task.summary : '未开'}</Text>
            </HStack>
            <PathRow label="程序目录" value={state?.root} />
            <PathRow label="配置文件" value={state?.configPath} />
            <PathRow label="日志目录" value={state?.logDir} />
            <HStack gap={2} wrap="wrap">
              <Button label="打开程序目录" icon={<Icon icon={FolderOpenIcon} />} onClick={() => actions.openFolder('program')} />
              <Button label="打开配置目录" icon={<Icon icon={FolderOpenIcon} />} onClick={() => actions.openFolder('data')} />
              <Button label="打开日志目录" icon={<Icon icon={FolderOpenIcon} />} onClick={() => actions.openFolder('logs')} />
              <Button
                label="退出程序"
                variant="ghost"
                onClick={() => actions.quit()}
              />
              <Button
                label={armed ? '再点一次确认卸载' : '完全卸载'}
                variant="destructive"
                icon={<Icon icon={TrashIcon} />}
                onClick={async () => {
                  if (!armed) {
                    setArmed(true);
                    window.setTimeout(() => setArmed(false), 3200);
                    return;
                  }
                  setArmed(false);
                  await actions.uninstall();
                }}
              />
            </HStack>
          </VStack>
        </Card>

        <Card elevation="low">
          <VStack gap={2}>
            <Heading level={3}>功能一览</Heading>
            <Text type="supporting">功能核心不变，界面换成 React + Astryx；新增「独立无头浏览器」认证方式</Text>
            <Divider />
            <VStack gap={1}>
              <Text weight="semibold">连接</Text>
              <Text type="supporting">自动定位认证页并填表提交；已在线自动跳过；支持只填写不提交；失败重试、等待网络、关闭策略。</Text>
            </VStack>
            <VStack gap={1}>
              <Text weight="semibold">独立无头浏览器</Text>
              <Text type="supporting">
                用程序自己的浏览器配置目录、无窗口运行，不碰你平时用的浏览器；通过 DevTools 协议直接填表提交。
                认得 Dr.COM 门户的 DDDDD/upass/0MKKey，也支持 iframe、input[type=button]、[onclick]、回车提交和表单直接提交；
                页面显示"已登录"时直接算成功，实在认不出结构就自动退回原来的窗口方式。
              </Text>
            </VStack>
            <VStack gap={1}>
              <Text weight="semibold">作者与反馈</Text>
              <Text type="supporting">
                作者：{portal.state?.author || '离心田'} · 邮箱：{portal.state?.authorEmail || '—'}
                {portal.state?.authorEmail2 ? `　或者　${portal.state.authorEmail2}` : ''}。
                遇到问题把 logs 目录里的日志（必要时加截图）发到上面邮箱即可。
              </Text>
            </VStack>
            <VStack gap={1}>
              <Text weight="semibold">配置与诊断</Text>
              <Text type="supporting">账号密码 DPAPI 加密；自定义字体上传 / 删除；环境、窗口、控件全量诊断；开机自启失败会退回启动文件夹。</Text>
            </VStack>
          </VStack>
        </Card>
      </Grid>

      <Card elevation="low">
        <VStack gap={2}>
          <Heading level={4}>这一版用了什么</Heading>
          <Text type="supporting">
            React 组件化（每个页面一个组件）、Astryx 设计系统（AppShell / TopNav / Section / Switch / Selector /
            SegmentedControl / ProgressBar / ScrollableArea / Banner），主题用 Astryx 自建的 autoportal 主题（靛蓝紫 + 大圆角 + 紧凑排版），
            深浅色由 Theme 提供。
          </Text>
        </VStack>
      </Card>
    </VStack>
  );
}