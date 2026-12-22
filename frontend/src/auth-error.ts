import { NETWORK_ERROR } from '@/api/http';
import i18n, { getLocale } from '@/locales';

// The auth API currently returns Chinese messages without distinct error codes.
const messageKeys = new Map([
  ['邮箱不能为空', 'auth.emailRequired'],
  ['邮箱格式不正确', 'auth.emailInvalid'],
  ['密码不能为空', 'auth.passwordRequired'],
  ['两次输入的密码不一致', 'auth.passwordMismatch'],
  ['邮箱验证码不能为空', 'auth.emailCodeRequired'],
  ['邮箱验证码错误', 'auth.emailCodeInvalid'],
  ['邮箱验证码已失效，请重新获取', 'auth.emailCodeExpired'],
  ['验证码错误或已失效，请重新获取', 'auth.resetCodeInvalid'],
  ['验证码错误', 'auth.captchaInvalid'],
  ['验证码已失效', 'auth.captchaExpired'],
  ['今日验证码发送次数过多，请稍后再试', 'auth.codeLimitReached'],
  ['用户不存在/密码错误', 'auth.invalidCredentials'],
  ['登录用户不存在', 'auth.invalidCredentials'],
  ['对不起，您的账号已停用', 'auth.accountDisabled'],
  ['新密码不能与旧密码相同', 'auth.passwordUnchanged'],
]);

export function formatAuthError(message: string): string {
  const { t } = i18n.global;
  if (message === NETWORK_ERROR) return t('auth.networkError');
  if (getLocale() !== 'en' || !/\p{Script=Han}/u.test(message)) return message;

  const text = message.trim();
  if (/^注册邮箱'.+'已被注册$/.test(text)) return t('auth.emailRegistered');
  const wait = /^验证码发送过于频繁，请(\d+)秒后重试$/.exec(text);
  if (wait) return t('auth.codeWait', { seconds: wait[1] });
  const length = /^密码长度必须在(\d+)-(\d+)个字符之间$/.exec(text);
  if (length) return t('auth.passwordLength', { min: length[1], max: length[2] });
  const lock = /^密码输入错误\d+次，[帐账]户锁定(\d+)分钟$/.exec(text);
  if (lock) return t('auth.accountLocked', { minutes: lock[1] });
  return t(messageKeys.get(text) ?? 'auth.requestFailed');
}
