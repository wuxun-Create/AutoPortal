import {useRef, useState} from 'react';
import {Button} from '@astryxdesign/core/Button';
import {Skeleton} from '@astryxdesign/core/Skeleton';
import {useFillHeight} from '../useFillHeight.js';
import {useRightDragCopy} from '../useRightDragCopy.js';
import {copyLines} from '../clipboard.js';
import {Card} from '@astryxdesign/core/Card';
import {Heading} from '@astryxdesign/core/Heading';
import {Icon} from '@astryxdesign/core/Icon';
import {ScrollableArea} from '@astryxdesign/core/ScrollableArea';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Stack';
import {Text} from '@astryxdesign/core/Text';
import {ArrowPathIcon, ClipboardDocumentIcon, FolderOpenIcon} from '@heroicons/react/24/outline';

const COLOR = {ok: 'accent', warn: 'warning', err: 'error', error: 'error'};


export function DiagnosePage({portal}) {
  const {diagLines, actions, diagBusy} = portal;
  const reportRef = useRef(null);
  const [reportHost, setReportHost] = useState(null);
  const height = useFillHeight(reportRef, {bottomGap: 28});

  useRightDragCopy(reportHost, {
    onCopied: (ok, text, lines) => {
      portal.setNotice({
        status: ok ? 'success' : 'error',
        title: ok ? `已复制 ${lines} 行报告` : '复制失败',
        description: ok ? text.split('\n')[0].slice(0, 40) : '剪贴板不可用',
        at: Date.now(),
      });
    },
  });

  return (
    <Card elevation="low">
      <VStack gap={3}>
        <HStack gap={2} align="center" wrap="wrap">
          <StackItem size="fill">
            <Heading level={3}>环境 / 窗口 / 控件快照</Heading>
          </StackItem>
          <Button label="开始诊断" variant="primary" icon={<Icon icon={ArrowPathIcon} />} isLoading={diagBusy} onClick={() => actions.runDiagnose()} />
          <Button
            label="复制报告"
            icon={<Icon icon={ClipboardDocumentIcon} />}
            onClick={async () => {
              await copyLines(
                diagLines.map((l) => l.text),
                {
                  label: '行',
                  onResult: (ok, text, count) =>
                    portal.setNotice({
                      status: ok ? 'success' : 'error',
                      title: ok ? `已复制 ${count} 行报告` : '复制失败',
                      description: ok ? (text.split('\n')[0] || '').slice(0, 40) : '剪贴板不可用',
                      at: Date.now(),
                    }),
                },
              );
            }}
          />
          <Button label="打开日志目录" variant="ghost" icon={<Icon icon={FolderOpenIcon} />} onClick={() => actions.openFolder('logs')} />
        </HStack>
        <Text type="supporting">右键按住拖拽可框选复制；右键单击某一行只复制那一行。</Text>

        {diagBusy && diagLines.length === 0 ? (
          <VStack gap={2}>
            {[0, 1, 2, 3, 4].map((i) => (
              <Skeleton key={i} index={i} width="fill" height={16} />
            ))}
          </VStack>
        ) : null}
        <ScrollableArea
          label="诊断报告"
          height={height}
          ref={(el) => {
            reportRef.current = el;
            setReportHost(el);
          }}
        >
          {diagLines.length ? (
            <VStack gap={0.5}>
              {diagLines.map((line, index) =>
                line.level === 'title' ? (
                  <Text key={index} weight="semibold" color="accent" data-log-line="1">
                    — {line.text} —
                  </Text>
                ) : (
                  <Text key={index} type="code" color={COLOR[line.level] || 'secondary'} data-log-line="1">
                    {line.text}
                  </Text>
                ),
              )}
            </VStack>
          ) : (
            <Text type="supporting" color="disabled">
              还没有报告，点「开始诊断」。
            </Text>
          )}
        </ScrollableArea>
      </VStack>
    </Card>
  );
}