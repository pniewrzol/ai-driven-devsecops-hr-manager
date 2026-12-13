import { actionResponse, expect, ledger, mutation, navigate, origin, test } from './fixtures';

test('Deployment health, portal assets and Keycloak exposure', { tag: '@smoke' }, async ({ request }) => {
  const paths = [
    ['/health', 200],
    ['/portal', 200],
    ['/portal/static/favicon.svg', 200],
    ['/identity/admin/', 403],
    ['/identity/realms/master/.well-known/openid-configuration', 403],
    ['/identity/realms/hr/.well-known/openid-configuration', 200],
  ] as const;
  for (const [path, status] of paths) {
    const response = await request.get(origin + path, { maxRedirects: 0, timeout: 15_000 });
    expect(response.status(), path).toBe(status);
    if (path === '/health') expect(await response.json()).toMatchObject({ status: 'ok' });
    if (path.startsWith('/identity/realms/hr/')) {
      expect(await response.json()).toMatchObject({ issuer: origin + '/identity/realms/hr' });
    }
  }
});

test('E08 admin directory shows the newly created employee immediately', { tag: '@extended' }, async ({ signIn, marker }, info) => {
  const admin = await signIn('qa.admin');
  const { page } = admin;
  const email = marker.toLowerCase() + '@example.test';
  await navigate(page, 'administration');
  await page.locator('#adminAddEmployee').click();
  const form = page.locator('#employeeForm');
  await form.getByLabel('Imię', { exact: true }).fill('QA');
  await form.getByLabel('Nazwisko').fill(marker);
  await form.getByLabel('Adres e-mail').fill(email);
  ledger(info, marker, { action: 'employee-create-intent', actor: admin.alias, email });
  const response = await actionResponse(page, '/employees', 'POST', () => form.getByRole('button', { name: 'Dodaj pracownika' }).click());
  const employee = await mutation(response, 201);
  ledger(info, marker, { action: 'employee-created', id: employee.id, actor: admin.alias, email });
  await expect(page.locator('#feedback')).toContainText('Dodano pracownika');
  const row = page.locator('#adminEmployees tbody tr')
    .filter({ has: page.getByRole('cell', { name: email, exact: true }) });
  await expect(row).toHaveCount(1);
  await expect(row).toContainText(marker);
});
