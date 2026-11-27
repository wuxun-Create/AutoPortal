import {HStack, StackItem, VStack} from '@astryxdesign/core/Stack';
import {Text} from '@astryxdesign/core/Text';

const COLOR = {
  OK: 'accent',
  WARN: 'warning',
  ERROR: 'error',
  DEBUG: 'secondary',
  INFO: 'secondary',
};

/** 时间与级别不换行，长内容在自己的列里折行 */
const NOWRAP = {whiteSpace: 'nowrap'};

/** 日志行：时间 + 级别 + 内容（等宽）。
 *
 * 内容单独占一列（fill），长 URL 换行时会在自己的列里折行，
 * 不会跑回时间戳下面 —— 以前用 wrap="wrap" 就是那个效果，看起来像丢了前缀。
 */
export function LogList({lines}) {
  if (!lines?.length) {
    return (
      <Text type="supporting" color="disabled">
        （还没有日志）
      </Text>
    );
  }
  return (
    <VStack gap={0.5}>
      {lines.map((line, index) => (
        <HStack data-log-line="1" key={`${line.stamp}-${index}`} gap={2} align="start">
          <StackItem size="static" style={NOWRAP}>
            <Text type="code" color="disabled">
              {line.stamp || '—'}
            </Text>
          </StackItem>
          <StackItem size="static" style={NOWRAP}>
            <Text type="code" weight="semibold" color={COLOR[line.level] || 'secondary'}>
              {line.level}
            </Text>
          </StackItem>
          <StackItem size="fill">
            <Text type="code">{line.message}</Text>
          </StackItem>
        </HStack>
      ))}
    </VStack>
  );
}