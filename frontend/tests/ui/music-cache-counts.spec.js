import { test, expect } from './fixtures.js';
import { measureReadingContrast } from './reading-contrast.js';

for (const width of [390, 1440]) for (const theme of ['light', 'dark']) {
  test(`空识别列表仍显示资料缓存且清空无需重复加载 ${theme} ${width}`, async ({ page, api }) => {
    await page.setViewportSize({ width, height: 1000 });
    await page.addInitScript(theme => localStorage.setItem('moviepilot-theme-customizer', JSON.stringify({ theme, glassEnabled: false })), theme);
    api.respond('GET', '/api/music/library', { items: [], total: 0 });
    api.respond('POST', '/api/music/query/cache', request => ({ items: [], request_cache_count: request.body.clear ? 0 : 12 }));
    await page.goto('/music');
    await page.getByRole('tab', { name: '识别缓存', exact: true }).click();
    const count = page.getByRole('status', { name: 'MusicBrainz 缓存统计' });
    await expect(count).toHaveText('识别结果 0 条 · 资料请求缓存 12 条');
    for (const reading of await measureReadingContrast(page, [{ role: '缓存数量', locator: count }])) expect(reading.contrast).toBeGreaterThanOrEqual(4.5);
    const clear = page.getByRole('button', { name: '清空识别缓存', exact: true });
    await expect(clear).toBeEnabled();
    await clear.click();
    await expect(page.getByRole('dialog')).toContainText('识别结果 0 条及资料请求缓存 12 条');
    await page.getByRole('button', { name: '清空', exact: true }).click();
    await expect(page.getByRole('dialog')).toHaveCount(0);
    await expect(count).toHaveText('识别结果 0 条 · 资料请求缓存 0 条');
    await expect(clear).toBeDisabled();
    expect(api.requests.filter(request => request.path === '/api/music/query/cache').map(request => request.body)).toEqual([{}, { clear: true }]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width + 1);
  });
}

test('清空失败保留缓存数量并允许重试，迟到响应不覆盖其他页', async ({ page, api }) => {
  api.respond('GET', '/api/music/library', { items: [], total: 0 });
  api.respond('POST', '/api/music/query/cache', { items: [], request_cache_count: 3 });
  api.respond('POST', '/api/music/query/explore', { items: [{ media_source: 'musicbrainz', media_id: 'album', music_type: 'album', title: '新榜单专辑' }] });
  await page.goto('/music');
  await page.getByRole('tab', { name: '识别缓存', exact: true }).click();
  await expect(page.getByRole('status', { name: 'MusicBrainz 缓存统计' })).toContainText('资料请求缓存 3 条');
  await page.getByRole('button', { name: '清空识别缓存', exact: true }).click();
  api.respond('POST', '/api/music/query/cache', { message: '缓存暂时无法清空' }, 500);
  await page.getByRole('button', { name: '清空', exact: true }).click();
  await expect(page.locator('.v-alert')).toContainText('缓存暂时无法清空');
  await expect(page.getByRole('status', { name: 'MusicBrainz 缓存统计' })).toContainText('资料请求缓存 3 条');
  let finish;
  api.respond('POST', '/api/music/query/cache', () => new Promise(resolve => { finish = resolve; }));
  await page.getByRole('button', { name: '清空', exact: true }).click();
  await expect.poll(() => typeof finish).toBe('function');
  await page.getByRole('button', { name: '取消', exact: true }).click();
  await page.getByRole('tab', { name: '探索', exact: true }).click();
  await expect(page.locator('.music-card')).toContainText('新榜单专辑');
  finish({ items: [], request_cache_count: 0 });
  await expect.poll(() => api.requests.filter(request => request.path === '/api/music/query/cache').length).toBe(3);
  await expect(page.locator('.music-card')).toContainText('新榜单专辑');
});
