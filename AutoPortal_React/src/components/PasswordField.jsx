import {useState} from 'react';
import {Button} from '@astryxdesign/core/Button';
import {Icon} from '@astryxdesign/core/Icon';
import {TextInput} from '@astryxdesign/core/TextInput';
import {HStack, StackItem} from '@astryxdesign/core/Stack';
import {EyeIcon, EyeSlashIcon} from '@heroicons/react/24/outline';

/**
 * 密码输入框 + 右侧「显示密码」按钮。
 *
 * 空框时用"背景文字"（placeholder）显示已保存的密码：默认是一串圆点，
 * 点「显示密码」后换成明文 —— 密码本身不进输入框的值，所以"留空 = 不修改"的语义不变。
 */
export function PasswordField({
  label,
  value,
  onChange,
  description,
  placeholder,
  maskedPlaceholder,
  shownPlaceholder,
  ...rest
}) {
  const [show, setShow] = useState(false);

  return (
    <HStack gap={2} align="end" wrap="wrap">
      <StackItem size="fill">
        <TextInput
          label={label}
          type={show ? 'text' : 'password'}
          value={value}
          onChange={onChange}
          description={description}
          placeholder={show ? shownPlaceholder || placeholder : maskedPlaceholder || placeholder}
          autoComplete="new-password"
          {...rest}
        />
      </StackItem>
      <Button
        label={show ? '隐藏密码' : '显示密码'}
        variant="secondary"
        icon={<Icon icon={show ? EyeSlashIcon : EyeIcon} />}
        aria-pressed={show}
        onClick={() => setShow((prev) => !prev)}
      />
    </HStack>
  );
}