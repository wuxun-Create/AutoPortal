import {useEffect, useRef} from 'react';
import {Badge} from '@astryxdesign/core/Badge';
import {Card} from '@astryxdesign/core/Card';
import {Button} from '@astryxdesign/core/Button';
import {Heading} from '@astryxdesign/core/Heading';
import {Icon} from '@astryxdesign/core/Icon';
import {ProgressBar} from '@astryxdesign/core/ProgressBar';
import {ScrollableArea} from '@astryxdesign/core/ScrollableArea';
import {Section} from '@astryxdesign/core/Section';
import {Grid} from '@astryxdesign/core/Grid';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Stack';
import {Switch} from '@astryxdesign/core/Switch';
import {Text} from '@astryxdesign/core/Text';
import {
  ArrowPathIcon,
  ArrowTopRightOnSquareIcon,
  BoltIcon,
  MagnifyingGlassCircleIcon,
} from '@heroicons/react/24/outline';
import {LogList} from '../components/LogList.jsx';
import {Gauge} from '../components/Gauge.jsx';

const RING_VARIANT = {idle: 'neutral', run: 'accent', ok: 'success', fail: 'error'};

function Fact({label, value}) {
  return (
    <VStack gap={0.5}>
      <Text type="supporting">{label}</Text>
      <Text weight="semibold">{value || '—'}</Text>
    </VStack>
  );
}

function StatusRow({label, value, progress, variant}) {
  return (
    <VStack gap={1}>
      <HStack gap={2} align="center">
        <StackItem size="fill">
          <Text>{label}</Text>
        </StackItem>
        <Text weight="semibold">{value}</Text>
      </HStack>
      <ProgressBar label={label} value={progress} variant={variant} isLabelHidden />
    </VStack>
  );
}

export function Home({portal, go}) {
  const {state, ring, busy, logs, actions, diagBusy, refreshBusy} = portal;
  const logRef = useRef(null);

  useEffect(() => {
    const el = logRef.current;
    if (el && typeof el.scrollTop === 'number') el.scrollTop = el.scrollHeight;
  }, [logs]);
  if (!state) {
    return (
      <Section padding={4}>
        <Text>正在读取状态…</Text>
      </Section>
    );
  }

  const online = state.online === true;
  const task = state.task || {};
  const lastRun = state.lastResult;
  const lastError = state.lastError;
  const lastOk = Boolean(lastRun && lastRun.ok);
  const lastText = lastRun
    ? `${lastRun.ok ? '成功' : '失败'} · ${(lastRun.message || '').slice(0, 14)}`
    : lastError
      ? `历史失败 · ${(lastError['原因'] || '').slice(0, 12)}`
      : '—';
  const lastTime = lastRun?.at ? String(lastRun.at).slice(5, 16) : '';
  const lastSource = lastRun?.source === 'task' ? '开机任务' : lastRun ? '手动' : '';

  return (
    <VStack gap={4}>
      <Grid columns={{minWidth: 360, max: 2}} gap={4} align="start">
        <VStack gap={4}>
        <Card elevation="low" data-tilt="1">
          <VStack gap={4}>
            <HStack gap={3} align="center">
              <StackItem size="fill">
                <VStack gap={1}>
                  <HStack gap={2} align="center">
                    <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true" style={{overflow: 'visible'}}>
                      <circle cx="5" cy="5" r="3" fill="var(--color-accent)" opacity="0.95" />
                      <circle
                        className={ring.mode === 'run' ? 'ap-dot-ping' : undefined}
                        cx="5"
                        cy="5"
                        r="3"
                        fill="var(--color-accent)"
                        opacity={ring.mode === 'run' ? '0.6' : '0'}
                      />
                    </svg>
                    <Badge
                      variant={ring.mode === 'ok' ? 'success' : ring.mode === 'fail' ? 'error' : ring.mode === 'run' ? 'info' : 'neutral'}
                      label={{idle: '待命', run: '执行中', ok: '已完成', fail: '失败'}[ring.mode]}
                    />
                    <Text type="supporting">{state.settings.username || '未设置账号'}</Text>
                  </HStack>
                  <Heading level={2}>{ring.title}</Heading>
                  <Text type="supporting">{ring.sub}</Text>
                </VStack>
              </StackItem>
              <VStack gap={0} align="center">
                <Gauge value={ring.value} mode={ring.mode} caption="进度" />
              </VStack>
            </HStack>

            <ProgressBar
              label="连接进度"
              value={ring.value}
              variant={RING_VARIANT[ring.mode] || 'accent'}
              hasValueLabel
            />

            <Grid columns={3} gap={3}>
              <Fact label="账号" value={state.settings.username} />
              <Fact label="认证页" value={state.portalHost} />
              <Fact label="登录页" value={state.settings.pageTitle} />
            </Grid>
          </VStack>
        </Card>

          <Card elevation="low">
            <VStack gap={3}>
              <HStack gap={2} wrap="wrap">
                <Button
                  label="立即连接"
                  variant="primary"
                  data-spot="1"
                  icon={<Icon icon={BoltIcon} />}
                  isLoading={busy}
                  onClick={() => actions.connect(false)}
                />
                <Button
              label="测试网络"
              icon={<Icon icon={MagnifyingGlassCircleIcon} />}
              isDisabled={busy}
              onClick={() => actions.testNetwork()}
            />
                <Button label="打开认证页" data-spot="1" icon={<Icon icon={ArrowTopRightOnSquareIcon} />} onClick={() => actions.openPortal()} />
                <Button
              label="诊断"
              icon={<Icon icon={ArrowPathIcon} />}
              isLoading={diagBusy}
              onClick={() => go('diagnose')}
            />
              </HStack>
              <Text type="supporting">F5 立即连接 · Ctrl+S 保存配置 · Ctrl+D 诊断</Text>
            </VStack>
          </Card>
        </VStack>

        <VStack gap={4}>
          <Card elevation="low" data-tilt="1">
            <VStack gap={3}>
              <Heading level={3}>快捷开关</Heading>
              <Switch
                label="已在线则跳过"
                value={Boolean(state.settings.skipWhenOnline)}
                onChange={(next) => actions.toggleSetting('skipWhenOnline', next)}
              />
              <Switch
                label="自动提交"
                value={Boolean(state.settings.submit)}
                onChange={(next) => actions.toggleSetting('submit', next)}
              />
              <Switch
                label="登录后关页面"
                value={Boolean(state.settings.closeAfterLogin)}
                onChange={(next) => actions.toggleSetting('closeAfterLogin', next)}
              />
              <Switch
                label="开机自启"
                value={Boolean(task.installed)}
                onChange={(next) => actions.toggleAutostart(next)}
                description={task.installed ? task.summary : '未开启'}
              />
            </VStack>
          </Card>

          <Card elevation="low">
            <VStack gap={3}>
              <HStack gap={2} align="center">
                <StackItem size="fill">
                  <Heading level={3}>运行概览</Heading>
                </StackItem>
                <Button
                  label="刷新"
                  size="sm"
                  variant="ghost"
                  icon={<Icon icon={ArrowPathIcon} />}
                  isLoading={refreshBusy}
                  onClick={() => actions.refreshState()}
                />
              </HStack>
              <StatusRow
                label="网络"
                value={online ? '已在线' : state.online === false ? '未认证' : '检测中…'}
                progress={online ? 100 : state.online === false ? 45 : 20}
                variant={online ? 'success' : state.online === false ? 'warning' : 'neutral'}
              />
              <StatusRow
                label="开机自启"
                value={task.installed ? task.summary || '已开' : '未开'}
                progress={task.installed ? 100 : 25}
                variant={task.installed ? 'success' : 'neutral'}
              />
              <StatusRow
                label={lastTime ? `上次结果 · ${lastTime}${lastSource ? ` · ${lastSource}` : ''}` : '上次结果'}
                value={lastText}
                progress={lastRun ? (lastOk ? 100 : 45) : lastError ? 30 : 8}
                variant={lastRun ? (lastOk ? 'success' : 'error') : lastError ? 'warning' : 'neutral'}
              />
              <Text type="supporting">
                {task.installed
                  ? '开机自启：计划任务，被系统拒绝时自动改用启动文件夹。'
                  : '开机自启未开启；开启后登录 Windows 会延迟执行一次自动认证。'}
              </Text>
            </VStack>
          </Card>
        </VStack>
      </Grid>


      <Card elevation="low">
        <VStack gap={2}>
          <HStack gap={2} align="center">
            <StackItem size="fill">
              <Heading level={3}>运行日志</Heading>
            </StackItem>
            <Button label="清空显示" size="sm" variant="ghost" onClick={() => actions.clearLogs()} />
            <Button label="打开目录" size="sm" variant="ghost" onClick={() => actions.openFolder('logs')} />
          </HStack>
          <ScrollableArea label="运行日志" height={260} ref={logRef}>
            <LogList lines={logs} />
          </ScrollableArea>
        </VStack>
      </Card>
    </VStack>
  );
}