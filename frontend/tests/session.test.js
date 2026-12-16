import assert from 'node:assert/strict';
import test from 'node:test';

const items = new Map();
globalThis.localStorage = {
  getItem: key => items.get(key) ?? null,
  setItem: (key, value) => items.set(key, value),
  removeItem: key => items.delete(key),
};

test('a private request cannot borrow another tab’s credentials', async () => {
  const { loginUser, fetchQuestions } = await import('../src/api.js');
  globalThis.fetch = async () => new Response(JSON.stringify({ access_token: 'first-token', user: { id: 'first' } }));
  await loginUser('first@example.com', 'test');
  const key = [...items.keys()].find(name => items.get(name).includes('first-token'));
  items.set(key, items.get(key).replace('first-token', 'second-token'));
  globalThis.fetch = async () => assert.fail('The request should stop before fetch');
  await assert.rejects(fetchQuestions(1), { code: 'SESSION_CHANGED' });
});

test('a pending response is discarded after switching accounts', async () => {
  items.clear();
  const { loginUser, fetchQuestions } = await import('../src/api.js?pending');
  globalThis.fetch = async () => new Response(JSON.stringify({ access_token: 'first-token', user: { id: 'first' } }));
  await loginUser('first@example.com', 'test');
  let complete;
  globalThis.fetch = () => new Promise(resolve => { complete = resolve; });
  const pending = fetchQuestions(1);
  const key = [...items.keys()].find(name => items.get(name).includes('first-token'));
  items.set(key, items.get(key).replace('first-token', 'second-token'));
  complete(new Response(JSON.stringify({ items: ['private'] })));
  await assert.rejects(pending, { code: 'SESSION_CHANGED' });
});
