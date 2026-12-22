import assert from 'node:assert/strict';
import { after, test } from 'node:test';
import { computed } from 'vue';
import { closeFrontendHarness, loadFrontendModule } from './scripted-pywebview-bridge.mjs';

after(closeFrontendHarness);

Object.defineProperty(globalThis, 'localStorage', {
  configurable: true,
  value: { getItem: () => null, setItem: () => {} },
});

const { formatAuthError } = await loadFrontendModule('/src/auth-error.ts');
const { setLocale } = await loadFrontendModule('/src/locales/index.ts');
const { NETWORK_ERROR } = await loadFrontendModule('/src/api/http.ts');

test('duplicate registration follows locale changes without repeating the email in English', () => {
  const message = "注册邮箱'player+test@example.com'已被注册";
  const banner = computed(() => formatAuthError(message));
  setLocale('zh-CN');
  assert.equal(banner.value, message);
  setLocale('en');
  assert.equal(banner.value, 'This email is already registered. Log in or reset your password.');
  setLocale('zh-CN');
  assert.equal(banner.value, message);
});

test('English auth errors distinguish captcha, email and reset codes and retain limits', () => {
  setLocale('en');
  assert.match(formatAuthError('验证码错误'), /captcha/i);
  assert.match(formatAuthError('邮箱验证码错误'), /email code/i);
  assert.match(formatAuthError('验证码错误或已失效，请重新获取'), /reset code is invalid or has expired/);
  assert.match(formatAuthError('验证码发送过于频繁，请45秒后重试'), /45s/);
  assert.match(formatAuthError('密码长度必须在5-20个字符之间'), /5 and 20/);
  assert.match(formatAuthError('密码输入错误5次，帐户锁定10分钟'), /10 min/);
  assert.equal(formatAuthError('用户不存在/密码错误'), 'Incorrect email or password.');
});

test('unknown Chinese messages use a fallback only in English, preserving network errors', () => {
  setLocale('en');
  assert.equal(formatAuthError(''), '');
  assert.equal(formatAuthError('Please try later.'), 'Please try later.');
  assert.match(formatAuthError('未知错误'), /^Could not complete/);
  assert.match(formatAuthError(NETWORK_ERROR), /Network error/);
  setLocale('zh-CN');
  assert.equal(formatAuthError('未知错误'), '未知错误');
  assert.match(formatAuthError(NETWORK_ERROR), /网络错误/);
});
