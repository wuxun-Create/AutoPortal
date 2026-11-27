import {useState} from 'react';
import {Button} from '@astryxdesign/core/Button';
import {Dialog, DialogHeader} from '@astryxdesign/core/Dialog';
import {Divider} from '@astryxdesign/core/Divider';
import {Icon} from '@astryxdesign/core/Icon';
import {ScrollableArea} from '@astryxdesign/core/ScrollableArea';
import {HStack, VStack} from '@astryxdesign/core/Stack';
import {Text} from '@astryxdesign/core/Text';
import {ClipboardDocumentIcon, FolderOpenIcon} from '@heroicons/react/24/outline';
import {writeClipboard} from '../clipboard.js';

const POINTS = [
  ['只在你的电脑上运行', '所有配置、日志和密码都存在本机：密码用 Windows DPAPI 加密后写入 data/secret.dat，不上传任何东西。'],
  ['请自行确认是否允许使用', '不同学校/单位的校园网使用规定不一样。请先确认你所在环境允许这类自动化登录，用不用、怎么用由你自己决定。'],
  ['自动化可能随门户改版失效', '工具靠识别浏览器界面和系统控件来填表，学校门户一改版就可能点不到按钮。这种情况不会损坏任何数据，但可能导致登录失败——重试或改回手动登录即可。'],
  ['出问题请把日志发给作者', 'logs 目录里是按天写的日志，必要时加一张截图，发到下面的作者邮箱，比描述现象有用得多。'],
];

/** 首次启动的免责声明：purpose="required" 时 Esc 和点遮罩都关不掉，必须点确认 */
export function DisclaimerDialog({isOpen, author, email, email2, onAccept, onOpenLogs}) {
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);

  const accept = async () => {
    setBusy(true);
    await onAccept();
    setBusy(false);
  };

  const copyEmail = async () => {
    const ok = await writeClipboard([email, email2].filter(Boolean).join('; '));
    setCopied(ok);
    window.setTimeout(() => setCopied(false), 2000);
  };

  return (
    <Dialog isOpen={isOpen} onOpenChange={() => {}} purpose="required" width={620}>
      <DialogHeader title="使用前请阅读" subtitle="AutoPortal · 校园网自动认证" />
      <VStack gap={3}>
        <ScrollableArea label="免责声明" height={300}>
          <VStack gap={3}>
            {POINTS.map(([title, body]) => (
              <VStack gap={1} key={title}>
                <Text weight="semibold">{title}</Text>
                <Text type="supporting">{body}</Text>
              </VStack>
            ))}
            <Divider />
            <VStack gap={1}>
              <Text weight="semibold">作者与反馈</Text>
              <Text type="supporting">
                作者：{author || '离心田'}
              </Text>
              <Text type="supporting">邮箱：{email || '—'}{email2 ? `　或者　${email2}` : ''}</Text>
              <Text type="supporting">
                遇到问题欢迎把 logs 目录里的日志（可附带截图）发到上面的邮箱，说明一下系统版本和当时的操作，会好定位很多。
              </Text>
            </VStack>
          </VStack>
        </ScrollableArea>

        <HStack gap={2} wrap="wrap" align="center">
          <Button label="复制作者邮箱" variant="ghost" icon={<Icon icon={ClipboardDocumentIcon} />} onClick={copyEmail} />
          <Button label="打开日志目录" variant="ghost" icon={<Icon icon={FolderOpenIcon} />} onClick={onOpenLogs} />
          {copied ? <Text type="supporting">邮箱已复制</Text> : null}
        </HStack>

        <Divider />

        <HStack gap={2} align="center" wrap="wrap">
          <Text type="supporting">点「确认」表示你已阅读并接受以上说明。</Text>
          <Button label={busy ? '正在保存…' : '确认并开始使用'} variant="primary" onClick={accept} isLoading={busy} />
        </HStack>
      </VStack>
    </Dialog>
  );
}