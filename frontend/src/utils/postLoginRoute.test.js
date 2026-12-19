import { isSafeInternalPath, resolvePathAfterAuth } from './postLoginRoute';

describe('isSafeInternalPath', () => {
  it.each(['/customer', '/book/abc?slot=1', '/connect/muse?client_id=x&state=y'])('allows %s', (path) => {
    expect(isSafeInternalPath(path)).toBe(true);
  });

  it.each([
    '//evil.com',
    '/\\evil.com',
    '/\tevil.com',
    'https://evil.com',
    'javascript:alert(1)',
    '',
    null,
  ])('blocks %p', (path) => {
    expect(isSafeInternalPath(path)).toBe(false);
  });
});

describe('resolvePathAfterAuth', () => {
  const customer = { full_name: 'Ann', phone: '555', profile_completed: true, role: 'customer' };

  it('ignores an off-site next and falls back to the app', () => {
    expect(resolvePathAfterAuth('//evil.com/phish', customer, [])).not.toContain('evil.com');
  });
});
