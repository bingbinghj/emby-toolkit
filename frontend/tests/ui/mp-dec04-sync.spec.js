import { test, expect } from './fixtures.js';
import { measureReadingContrast } from './reading-contrast.js';

for (const width of [320, 390, 1440]) for (const theme of ['light', 'dark']) {
  test(`MP 关联艺人网格与普通材质底栏可读 ${theme} ${width}`, async ({ page, api }, testInfo) => {
    await page.setViewportSize({ width, height: 1000 });
    await page.addInitScript(theme => localStorage.setItem('moviepilot-theme-customizer', JSON.stringify({
      theme, glassEnabled: false, layout: 'vertical',
    })), theme);
    api.respond('GET', '/api/music/library', { items: [], total: 0 });
    api.respond('POST', '/api/music/query/explore', { items: [{ media_source: 'musicbrainz', media_id: 'album', music_type: 'album', title: '专辑' }] });
    api.respond('POST', '/api/music/query/detail', { media_source: 'musicbrainz', media_id: 'album', music_type: 'album', title: '专辑', artists: ['歌手'], artist_ids: ['artist-id'] });
    api.respond('POST', '/api/music/query/related', request => ({ items: request.body.kind === 'artist'
      ? Array.from({ length: 8 }, (_, index) => ({ media_source: 'musicbrainz', media_id: `artist-${index}`, name: `关联歌手 ${index}`, artist_type: 'Person' })) : [] }));
    await page.goto('/music');
    if (width === 390 && theme === 'light') {
      const label = page.locator('.footer-nav-btn .btn-content > span').first();
      await expect(label).toBeVisible();
      for (const reading of await measureReadingContrast(page, [{ role: '浅色底栏', locator: label }])) expect(reading.contrast).toBeGreaterThanOrEqual(4.5);
      const fill = await page.locator('.footer-nav-card').first().evaluate(node => getComputedStyle(node).backgroundColor);
      expect(fill).not.toBe('rgba(0, 0, 0, 0)');
    }
    await page.getByRole('tab', { name: '探索', exact: true }).click();
    await page.locator('.music-card').click();
    const grid = page.locator('.music-related-artists');
    await expect(grid.locator('.music-artist-card')).toHaveCount(8);
    await grid.scrollIntoViewIfNeeded();
    const geometry = await grid.evaluate(node => {
      const style = getComputedStyle(node), width = node.clientWidth, gap = parseFloat(style.columnGap), min = innerWidth < 600 ? 104 : 144;
      return { columns: style.gridTemplateColumns.split(' ').length, expected: Math.max(1, Math.floor((width + gap) / (min + gap))), gap,
        fits: [...node.querySelectorAll('.music-artist-card-avatar')].every(avatar => {
          const box = avatar.getBoundingClientRect(), card = avatar.closest('.music-artist-card').getBoundingClientRect();
          return box.left >= card.left && box.right <= card.right;
        }) };
    });
    expect(geometry.columns).toBe(geometry.expected);
    expect(geometry.gap).toBe(width < 600 ? 8 : 16);
    expect(geometry.fits).toBe(true);
    await expect(grid.locator('.music-artist-card-name').first()).toHaveAttribute('title', '关联歌手 0');
    for (const reading of await measureReadingContrast(page, [
      { role: '艺人名称', locator: grid.locator('.music-artist-card-name').first() },
      { role: '艺人类型', locator: grid.locator('.music-artist-card-subtitle').first() },
      { role: '艺术家说明', locator: grid.locator('.music-artist-card-kind').first() },
    ])) expect(reading.contrast, reading.role).toBeGreaterThanOrEqual(4.5);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width + 1);
    await page.screenshot({ path: testInfo.outputPath('artists.png') });
  });
}
