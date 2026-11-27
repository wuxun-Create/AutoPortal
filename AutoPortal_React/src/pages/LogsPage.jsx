import {useEffect, useRef, useState} from 'react';
import {Button} from '@astryxdesign/core/Button';
import {Card} from '@astryxdesign/core/Card';
import {Heading} from '@astryxdesign/core/Heading';
import {Icon} from '@astryxdesign/core/Icon';
import {ScrollableArea} from '@astryxdesign/core/ScrollableArea';
import {Text} from '@astryxdesign/core/Text';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Stack';
import {ArrowPathIcon, ClipboardDocumentIcon, FolderOpenIcon} from '@heroicons/react/24/outline';
import {LogList} from '../components/LogList.jsx';
import {useFillHeight} from '../useFillHeight.js';
import {useRightDragCopy} from '../useRightDragCopy.js';
import {copyLines} from '../clipboard.js';

export function LogsPage({portal}) {
  const {logs, actions, refreshBusy} = portal;
  const logRef = useRef(null);
  const [logHost, setLogHost] = useState(null);
  const height = useFillHeight(logRef, {bottomGap: 28});

  // 右键拖拽框选 → 松手自动复制
  useRightDragCopy(logHost, {
    onCopied: (ok, text, lines) => {
      portal.setNotice({
        status: ok ? 'success' : 'error',
        title: ok ? `已复制 ${lines} 行` : '复制失败',
        description: ok ? text.split('\n')[0].slice(0, 40) : '剪贴板不可用',
        at: Date.now(),
      });
    },
  });

  useEffect(() => {
    const el = logRef.current;
    if (el && typeof el.scrollTop === 'number') el.scrollTop = el.scrollHeight;
  }, [logs]);

  return (
    <Card elevation="low">
      <VStack gap={3}>
        <HStack gap={2} align="center" wrap="wrap">
          <StackItem size="fill">
            <Heading level={3}>今天的日志文件</Heading>
          </StackItem>
          <Button
            label="重新读取"
            variant="primary"
            icon={<Icon icon={ArrowPathIcon} />}
            isLoading={refreshBusy}
            onClick={() => actions.refreshLogs()}
          />
          <Button
            label="复制日志"
            icon={<Icon icon={ClipboardDocumentIcon} />}
            onClick={async () => {
              await copyLines(
                logs.map((l) => `${l.stamp} [${l.level}] ${l.message}`),
                {
                  label: '行',
                  onResult: (ok, text, count) =>
                    portal.setNotice({
                      status: ok ? 'success' : 'error',
                      title: ok ? `已复制 ${count} 行日志` : '复制失败',
                      description: ok ? (text.split('\n')[0] || '').slice(0, 40) : '剪贴板不可用',
                      at: Date.now(),
                    }),
                },
              );
            }}
          />
          <Button label="打开目录" variant="ghost" icon={<Icon icon={FolderOpenIcon} />} onClick={() => actions.openFolder('logs')} />
        </HStack>

        <Text type="supporting">右键按住拖拽可框选复制；右键单击某一行只复制那一行。</Text>

        <ScrollableArea
          label="日志内容"
          height={height}
          ref={(el) => {
            logRef.current = el;
            setLogHost(el);
          }}
        >
          <LogList lines={logs} />
        </ScrollableArea>
      </VStack>
    </Card>
  );
}