import {useEffect, useMemo, useState} from 'react';
import {Button} from '@astryxdesign/core/Button';
import {Card} from '@astryxdesign/core/Card';
import {Grid} from '@astryxdesign/core/Grid';
import {Heading} from '@astryxdesign/core/Heading';
import {Icon} from '@astryxdesign/core/Icon';
import {SegmentedControl, SegmentedControlItem} from '@astryxdesign/core/SegmentedControl';
import {Switch} from '@astryxdesign/core/Switch';
import {Selector} from '@astryxdesign/core/Selector';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Stack';
import {TextInput} from '@astryxdesign/core/TextInput';
import {Text} from '@astryxdesign/core/Text';
import {TemplateDialog} from '../components/TemplateDialog.jsx';
import {TemplateNameDialog} from '../components/TemplateNameDialog.jsx';
import {PasswordField} from '../components/PasswordField.jsx';
import {ArrowUpTrayIcon, ArrowUturnLeftIcon, FolderOpenIcon, TrashIcon, PlusIcon, BookmarkIcon } from '@heroicons/react/24/outline';

const POLICY = [
  ['auto', '自动'],
  ['always', '总是关'],
  ['never', '只关标签页'],
];

function toForm(settings) {
  return {
    url: settings.url || '',
    pageTitle: settings.pageTitle || '',
    username: settings.username || '',
    password: '',
    waitSeconds: String(settings.waitSeconds ?? 60),
    maxAttempts: String(settings.maxAttempts ?? 4),
    retryDelaySec: String(settings.retryDelaySec ?? 30),
    closeWaitSeconds: String(settings.closeWaitSeconds ?? 8),
    delaySeconds: String(settings.delaySeconds ?? 20),
    closeBrowserPolicy: settings.closeBrowserPolicy || 'auto',
    headlessBrowser: Boolean(settings.headlessBrowser ?? true),
    templateId: settings.templateId || '',
    fontFamily: settings.fontFamily || '',
  };
}

export function SettingsPage({portal}) {
  const {state, actions, fontOptions, templates, savedPassword} = portal;
  const [form, setForm] = useState(() => toForm(state?.settings || {}));
  const [armedDelete, setArmedDelete] = useState(false);
  const [armedTemplateDelete, setArmedTemplateDelete] = useState(false);
  const [templateOpen, setTemplateOpen] = useState(false);
  const [pwdTouched, setPwdTouched] = useState(false);
  const [nameOpen, setNameOpen] = useState(false);

  useEffect(() => {
    // 注意保留 password：state 每刷新一次都会重建 settings 对象，
    // 直接 toForm() 会把密码框清空（之前"预填的圆点一闪就没了"就是这个原因）
    if (state?.settings) setForm((prev) => ({...toForm(state.settings), password: prev.password}));
  }, [state?.settings]);

  // 让 Ctrl+S 用当前表单值保存
  useEffect(() => portal.registerSaveHandler(() => actions.saveSettings(form)), [form, portal]);

  const set = (key) => (value) => setForm((prev) => ({...prev, [key]: value}));
  const font = useMemo(
    () => fontOptions.find((f) => f.value === form.fontFamily) || fontOptions[0],
    [fontOptions, form.fontFamily],
  );

  const isUserFont = Boolean(state?.fonts?.some((f) => f.value === form.fontFamily && f.kind === 'user'));

  return (
    <VStack gap={4}>
      <Grid columns={{minWidth: 360, max: 2}} gap={4}>
        <Card elevation="low">
          <VStack gap={3}>
            <Heading level={3}>认证页与账号</Heading>
            <HStack gap={2} wrap="wrap" align="end">
              <Selector
                label="账号模板"
                options={(templates || []).map((t) => ({
                  value: t.id,
                  label: t.name,
                  description: t.broken ? '解不开（换了 Windows 用户？）' : t.account || '未存账号',
                }))}
                value={form.templateId}
                onChange={async (value) => {
                  setForm((prev) => ({...prev, templateId: value || ''}));
                  if (value) await actions.applyTemplate(value);
                }}
                placeholder={(templates || []).length ? '选择模板自动套用' : '还没有模板'}
                emptyText="还没有模板：点右边「存为模板」或「自定义模板」新建一条"
                hasClear
                size="sm"
                variant="secondary"
              />
              <Button
                label="自定义模板"
                icon={<Icon icon={PlusIcon} />}
                onClick={() => setTemplateOpen(true)}
              />
              <Button
                label="存为模板"
                variant="secondary"
                icon={<Icon icon={BookmarkIcon} />}
                onClick={() => setNameOpen(true)}
              />
              <Button
                label={armedTemplateDelete ? '再点一次确认删除' : '删除模板'}
                variant="destructive"
                icon={<Icon icon={TrashIcon} />}
                isDisabled={!form.templateId}
                disabledMessage="先选一个模板"
                onClick={async () => {
                  if (!armedTemplateDelete) {
                    setArmedTemplateDelete(true);
                    window.setTimeout(() => setArmedTemplateDelete(false), 3000);
                    return;
                  }
                  setArmedTemplateDelete(false);
                  const ok = await actions.deleteTemplate(form.templateId);
                  if (ok) setForm((prev) => ({...prev, templateId: ''}));
                }}
              />
            </HStack>
            <TextInput label="认证页地址" value={form.url} onChange={set('url')} description="一般不用改" />
            <Grid columns={{minWidth: 220, max: 2}} gap={3}>
              <TextInput label="登录页标题关键字" value={form.pageTitle} onChange={set('pageTitle')} />
              <TextInput label="账号（学号 / 手机号）" value={form.username} onChange={set('username')} />
            </Grid>
            <PasswordField
              label="密码"
              value={form.password}
              onChange={(value) => {
                setPwdTouched(true);
                set('password')(value);
              }}
              placeholder="请输入密码"
              maskedPlaceholder={state?.hasPassword ? '••••••••••' : ''}
              shownPlaceholder={state?.hasPassword ? savedPassword : ''}
              description={
                state?.hasPassword
                  ? '已保存密码（DPAPI 加密）· 已预填，点右侧按钮可查看'
                  : '还没有保存密码'
              }
            />
          </VStack>
        </Card>

        <Card elevation="low">
          <VStack gap={3}>
            <Heading level={3}>行为与清理</Heading>
            <Grid columns={{minWidth: 200, max: 2}} gap={3}>
              <TextInput label="等待网络秒数" value={form.waitSeconds} onChange={set('waitSeconds')} />
              <TextInput label="最多尝试次数" value={form.maxAttempts} onChange={set('maxAttempts')} />
              <TextInput label="首次重试间隔（秒）" value={form.retryDelaySec} onChange={set('retryDelaySec')} />
              <TextInput label="关闭等待（秒）" value={form.closeWaitSeconds} onChange={set('closeWaitSeconds')} />
              <TextInput label="开机延迟（秒）" value={form.delaySeconds} onChange={set('delaySeconds')} />
            </Grid>
            <Switch
              label="独立无头浏览器"
              value={form.headlessBrowser}
              onChange={set('headlessBrowser')}
              description="用程序自己的浏览器配置、无窗口运行，不碰你平时用的浏览器"
            />
            <VStack gap={1}>
              <Text type="supporting">登录后关页面策略</Text>
              <SegmentedControl
                label="登录后关页面策略"
                value={form.closeBrowserPolicy}
                onChange={set('closeBrowserPolicy')}
                layout="fill">
                {POLICY.map(([value, label]) => (
                  <SegmentedControlItem key={value} value={value} label={label} />
                ))}
              </SegmentedControl>
            </VStack>
          </VStack>
        </Card>
      </Grid>

      <Card elevation="low">
        <VStack gap={3}>
          <HStack gap={2} align="center">
            <StackItem size="fill">
              <Heading level={3}>外观 · 字体</Heading>
            </StackItem>
            <Text type="supporting">只对本程序生效；选完点「保存配置」生效</Text>
          </HStack>
          <HStack gap={2} wrap="wrap" align="end">
            <Selector
              label="界面字体"
              options={fontOptions}
              value={font?.value ?? ''}
              onChange={set('fontFamily')}
              hasSearch
            />
            <Button label="上传字体…" icon={<Icon icon={ArrowUpTrayIcon} />} onClick={() => actions.uploadFont()} />
            <Button
              label="恢复默认"
              variant="ghost"
              icon={<Icon icon={ArrowUturnLeftIcon} />}
              onClick={() => actions.resetFont()}
            />
            <Button
              label={armedDelete ? '再点一次确认删除' : '删除所选字体'}
              variant="destructive"
              icon={<Icon icon={TrashIcon} />}
              isDisabled={!isUserFont}
              disabledMessage="只有自己上传的字体能删除"
              onClick={async () => {
                if (!armedDelete) {
                  setArmedDelete(true);
                  window.setTimeout(() => setArmedDelete(false), 3000);
                  return;
                }
                setArmedDelete(false);
                await actions.deleteFont(form.fontFamily);
              }}
            />
            <Button
              label="打开字体目录"
              variant="ghost"
              icon={<Icon icon={FolderOpenIcon} />}
              onClick={() => actions.openFolder('fonts')}
            />
          </HStack>
          <Card variant="muted">
            <Text>AutoPortal 校园网自动认证 0123 ABC —— 中文字体预览</Text>
          </Card>
        </VStack>
      </Card>

      {nameOpen ? <TemplateNameDialog
        isOpen={nameOpen}
        onOpenChange={setNameOpen}
        preview={{url: form.url, pageTitle: form.pageTitle, username: form.username, password: form.password}}
        hasSavedPassword={Boolean(state?.hasPassword)}
        onSave={async (name) => {
          const res = await actions.saveTemplate({
            name,
            url: form.url,
            pageTitle: form.pageTitle,
            username: form.username,
            password: form.password,
          });
          if (res?.ok) {
            const saved = (res.items || []).find((item) => item.name === name);
            if (saved) setForm((prev) => ({...prev, templateId: saved.id}));
          }
          return Boolean(res?.ok);
        }}
      /> : null}

      {templateOpen ? <TemplateDialog
        isOpen={templateOpen}
        onOpenChange={setTemplateOpen}
        initial={{url: form.url, pageTitle: form.pageTitle, username: form.username, password: ''}}
        hasSavedPassword={Boolean(state?.hasPassword)}
        onSave={async (payload) => {
          const res = await actions.saveTemplate(payload);
          if (res?.ok) await actions.refreshTemplates();
          return Boolean(res?.ok);
        }}
      /> : null}

      <Card elevation="low">
        <HStack gap={2} wrap="wrap" align="center">
          <Button label="保存配置" variant="primary" onClick={() => actions.saveSettings(form)} />
          <Button
            label="恢复已保存"
            variant="secondary"
            onClick={() => {
              setForm((prev) => ({...toForm(state.settings), password: prev.password}));
              setPwdTouched(false);
              portal.setNotice({status: 'info', title: '已恢复为已保存的配置'});
            }}
          />
          <Button label="只填写不提交" variant="secondary" onClick={() => actions.connect(true)} />
        </HStack>
      </Card>
    </VStack>
  );
}