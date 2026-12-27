export async function installAuthApiMock(
  page: Page,
  signedIn = false,
  home: 'ledger' | 'chat' = 'ledger',
) {
  if (home === 'ledger') {
    // The original business suite exercises the ledger at /app on the Vite test server.
    await page.context().route(/\/src\/modules\/agent\/home\.ts(?:\?.*)?$/, (route) =>
      route.fulfill({
        contentType: 'application/javascript',
        body: "export { default } from '../home/manifest.ts';",
      }),
    );
  }
