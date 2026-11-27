import {useEffect, useState} from 'react';
import {Button} from '@astryxdesign/core/Button';
import {Dialog, DialogHeader} from '@astryxdesign/core/Dialog';
import {HStack, VStack} from '@astryxdesign/core/Stack';
import {Text} from '@astryxdesign/core/Text';
import {TextInput} from '@astryxdesign/core/TextInput';

/**
 * 「存为模板」用的轻量弹窗：只问模板名。
 *
 * 内容直接取设置页表单里当前填的东西（地址 / 标题关键字 / 账号 / 密码），
 * 所以这里只做一件事 —— 让用户起个名字，顺便把「将要存什么」列出来给人确认。
 */
export function TemplateNameDialog({isOpen, onOpenChange, preview, hasSavedPassword, onSave}) {
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (isOpen) setName('');
  }, [isOpen]);

  const canSave = name.trim().length > 0 && !busy;

  const submit = async () => {
    if (!canSave) return;
    setBusy(true);
    const ok = await onSave(name.trim());
    setBusy(false);
    if (ok) onOpenChange(false);
  };

  const passwordNote = preview?.password
    ? '用表单里刚填的密码'
    : hasSavedPassword
      ? '用已保存的密码'
      : '还没有密码';

  return (
    <Dialog isOpen={isOpen} onOpenChange={onOpenChange} purpose="form" width={460}>
      <DialogHeader
        title="存为模板"
        subtitle="把当前填写的内容存成一条模板，内容会用 DPAPI 加密"
        onOpenChange={onOpenChange}
      />
      <VStack gap={3}>
        <TextInput
          label="模板名"
          value={name}
          onChange={setName}
          isRequired
          placeholder="例如：学校 / 家里 / 实验室"
          description="同名会覆盖已有模板"
        />

        <VStack gap={1}>
          <Text type="supporting">将要保存的内容</Text>
          <Text type="code" color="secondary">
            地址：{preview?.url || '（空）'}
          </Text>
          <Text type="code" color="secondary">
            标题关键字：{preview?.pageTitle || '（空）'}
          </Text>
          <Text type="code" color="secondary">
            账号：{preview?.username || '（空）'}
          </Text>
          <Text type="code" color="secondary">
            密码：{passwordNote}
          </Text>
        </VStack>

        <HStack gap={2} wrap="wrap">
          <Button label={busy ? '保存中…' : '保存'} variant="primary" onClick={submit} isDisabled={!canSave} />
          <Button label="取消" variant="ghost" onClick={() => onOpenChange(false)} />
        </HStack>
      </VStack>
    </Dialog>
  );
}