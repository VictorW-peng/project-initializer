test('the generated login mode isolates a pending first visit without any API request', async ({
  page,
}) => {
  const calls: string[] = [];
  await page.route((url) => url.pathname.startsWith(base + 'api/'), (route) => {
    calls.push(new URL(route.request().url()).pathname);
    return route.abort();
  });
  await page.goto(base + 'login#xj-pending');
  await expect(page.getByRole('heading', { name: '账号待管理员授权' })).toBeVisible();
  expect(calls).toEqual([]);
  await page.reload();
  await expect(page.getByRole('heading', { name: '账号待管理员授权' })).toBeVisible();
  expect(calls).toEqual([]);
});
