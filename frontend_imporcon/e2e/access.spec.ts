import { expect, test } from '@playwright/test';

test('muestra el formulario de acceso', async ({ page }) => {
  await page.goto('/login');

  await expect(page.getByPlaceholder('Usuario')).toBeVisible();
  await expect(page.getByPlaceholder('Contraseña')).toBeVisible();
  await expect(page.getByRole('button', { name: /iniciar sesión/i })).toBeVisible();
});

test('redirige al login cuando no existe una sesión activa', async ({ page }) => {
  await page.goto('/dashboard');

  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByPlaceholder('Usuario')).toBeVisible();
});

test('publica el estado de salud del staging', async ({ request }) => {
  const response = await request.get('/health/');

  expect(response.ok()).toBeTruthy();
  await expect(response.json()).resolves.toEqual({ status: 'ok' });
});
