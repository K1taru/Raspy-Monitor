import { beforeEach, expect, jest, test } from '@jest/globals';
import axios from 'axios';
import { protectedPost, refreshSession } from '../src/api.js';

beforeEach(() => {
  jest.restoreAllMocks();
  globalThis.document = { cookie: '__Host-raspy-csrf=initial' };
  globalThis.window = new EventTarget();
  Object.defineProperty(globalThis, 'navigator', {
    configurable: true,
    value: { locks: { request: (_name, callback) => callback() } },
  });
});

test('concurrent callers share one refresh and later calls recheck the session', async () => {
  const verify = jest.spyOn(axios, 'get')
    .mockResolvedValueOnce({ status: 401, data: { code: 'access_expired' } })
    .mockResolvedValueOnce({ status: 200 });
  const post = jest.spyOn(axios, 'post').mockResolvedValue({ status: 200 });

  await expect(Promise.all([refreshSession(), refreshSession()])).resolves.toEqual([true, true]);
  expect(verify).toHaveBeenCalledTimes(1);
  expect(post).toHaveBeenCalledTimes(1);
  expect(post).toHaveBeenCalledWith('/auth/refresh', {}, expect.objectContaining({
    headers: { 'X-CSRF-Token': 'initial' },
  }));
  await expect(refreshSession()).resolves.toBe(true);
  expect(verify).toHaveBeenCalledTimes(2);
  expect(post).toHaveBeenCalledTimes(1);
});

test('a rejected session signals sign-out and prevents the protected write', async () => {
  jest.spyOn(axios, 'get').mockResolvedValue({ status: 401, data: { code: 'access_missing' } });
  const post = jest.spyOn(axios, 'post').mockResolvedValue({ status: 401 });
  const signedOut = jest.fn();
  window.addEventListener('raspy-signed-out', signedOut);

  await expect(protectedPost('/cicd/check')).rejects.toThrow('Sign in again');
  expect(signedOut).toHaveBeenCalledTimes(1);
  expect(post.mock.calls.map(([url]) => url)).toEqual(['/auth/refresh']);
});

test('the protected write uses the rotated CSRF cookie and propagates a write failure', async () => {
  jest.spyOn(axios, 'get').mockResolvedValue({ status: 401, data: { code: 'access_expired' } });
  const post = jest.spyOn(axios, 'post').mockImplementationOnce(async () => {
    document.cookie = '__Host-raspy-csrf=rotated';
    return { status: 200 };
  }).mockRejectedValue(new Error('Release check failed'));

  await expect(protectedPost('/cicd/check')).rejects.toThrow('Release check failed');
  expect(post).toHaveBeenCalledTimes(2);
  expect(post).toHaveBeenLastCalledWith('/cicd/check', {}, { headers: { 'X-CSRF-Token': 'rotated' } });
});
