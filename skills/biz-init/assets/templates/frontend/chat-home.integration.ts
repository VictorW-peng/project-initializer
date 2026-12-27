// Keep the original business scenarios on a separate test-only route.
vi.mock('@/modules/agent/home', async (original) => {
  const { default: home } = await original<typeof import('@/modules/agent/home')>();
  const { default: ledger } = await import('@/modules/home/manifest');
  return {
    default: {
      ...home,
      routes: [...home.routes, { ...ledger.routes[0], path: '/app/ledger' }],
    },
  };
});

it('keeps the authenticated shell for a member without chat permission', async () => {
  server.use(http.get('/api/auth/me', () => HttpResponse.json({ user, expires_in: 300 })));
  await start('/app');
  expect(await screen.findByText('尚未获得助手权限')).toBeTruthy();
  expect(screen.getByRole('button', { name: '用户菜单' })).toBeTruthy();
  expect(screen.queryByText('校准治具')).toBeNull();
});
