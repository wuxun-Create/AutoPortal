import {useEffect, useState} from 'react';
import {Button} from '@astryxdesign/core/Button';
import {Dialog, DialogHeader} from '@astryxdesign/core/Dialog';
import {HStack, VStack} from '@astryxdesign/core/Stack';
import {Text} from '@astryxdesign/core/Text';
import {TextInput} from '@astryxdesign/core/TextInput';
import {PasswordField} from './PasswordField.jsx';

/** 自定义模板弹窗：给模板起名字，顺便确认要存进去的地址 / 标题 / 账号 / 密码 */
export function TemplateDialog({isOpen, onOpenChange, initial, hasSavedPassword, onSave}) {
  const [name, setName] = useState('');
  const [url, setUrl] = useState('');
  const [pageTitle, setPageTitle] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);

  // 每次打开都用当前表单内容打底，省得重新输一遍
  useEffect(() => {
    if (!isOpen) return;
    setName('');
    setUrl(initial?.url || '');
    setPageTitle(initial?.pageTitle || '');
    setUsername(initial?.username || '');
    setPassword(initial?.password || '');
  }, [isOpen, initial]);

  const canSave = name.trim().length > 0 && (url.trim() || username.trim()) && !busy;

  const submit = async () => {
    if (!canSave) return;
    setBusy(true);
    const ok = await onSave({name: name.trim(), url, pageTitle, username, password});
    setBusy(false);
    if (ok) onOpenChange(false);
  };

  return (
    <Dialog isOpen={isOpen} onOpenChange={onOpenChange} purpose="form" width={520}>
      <DialogHeader title="自定义模板" subtitle="模板内容会用 DPAPI 加密后存在 data/templates.json" onOpenChange={onOpenChange} />
      <VStack gap={3}>
        <TextInput
          label="模板名"
          value={name}
          onChange={setName}
          isRequired
          placeholder="例如：学校 / 家里 / 实验室"
          description="同名会覆盖已有模板"
        />
        <TextInput label="认证页地址" value={url} onChange={setUrl} description="留空表示套用时不动这一项" />
        <TextInput label="登录页标题关键字" value={pageTitle} onChange={setPageTitle} />
        <TextInput label="账号（学号 / 手机号）" value={username} onChange={setUsername} />
        <PasswordField
          label="密码"
          value={password}
          onChange={setPassword}
          placeholder="留空表示用当前已保存的密码"
          description={hasSavedPassword ? '已保存密码，可以直接留空' : '还没有保存密码，建议这里填上'}
        />
        <Text type="supporting">套用模板时，地址、标题关键字、账号会写回设置，密码写回加密文件。</Text>
        <HStack gap={2} wrap="wrap">
          <Button label={busy ? '保存中…' : '保存模板'} variant="primary" onClick={submit} isDisabled={!canSave} />
          <Button label="取消" variant="ghost" onClick={() => onOpenChange(false)} />
        </HStack>
      </VStack>
    </Dialog>
  );
}