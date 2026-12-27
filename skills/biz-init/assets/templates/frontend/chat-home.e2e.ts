test('chat home opens without a ledger request after local login', async ({ page }) => {
  const state = await installAuthApiMock(page, false, 'chat');
  await page.route('**/api/agent/app', (route) =>
    route.fulfill({
      json: { viewer_key: 'test', name: '助手', welcome: '请提问', suggestions: [], tools: [] },
    }),
  );
  await page.route('**/api/agent/sessions', (route) => route.fulfill({ json: [] }));
  await page.goto((process.env.PUBLIC_PATH ?? '/').replace(/\/?$/, '/') + 'app');
  await signIn(page);
  await expect(page.getByRole('region', { name: '智能助手' })).toBeVisible();
  await expect(page.getByRole('textbox', { name: '本轮问题' })).toBeVisible();
  expect(state.ledgerCalls).toBe(0);
});

test('a member manager without chat can still manage and sign out', async ({ page }) => {
  const state = await installAuthApiMock(page, true, 'chat');
  state.members[0].roles = [state.roles[1]];
  const calls: string[] = [];
  await page.route('**/api/agent/**', (route) => {
    calls.push(route.request().url());
    return route.abort();
  });
  await page.goto((process.env.PUBLIC_PATH ?? '/').replace(/\/?$/, '/') + 'app');
  await expect(page.getByText('尚未获得助手权限')).toBeVisible();
  await menu(page, '成员管理');
  await expect(page.getByText('一线操作员')).toBeVisible();
  await menu(page, '退出登录');
  await expect(page).toHaveURL(/\/login$/);
  expect(state.ledgerCalls).toBe(0);
  expect(calls).toEqual([]);
});
