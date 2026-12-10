async (page) => {
  const results = [];
  const check = (name, passed) => results.push({ name, passed });
  if (await page.locator('#top-k').count()) {
    await page.getByRole('tab', { name: 'Search run', exact: true }).click();
    await page.locator('#run-event').selectOption('reset');
    await page.locator('#apply-event').click();
    await page.evaluate(() => { location.hash = 'run/paused'; });
    await page.waitForFunction(() => location.hash === '#run/paused');
    if (await page.getByRole('button', { name: 'Pause at boundary', exact: true }).count()) {
      await page.getByRole('button', { name: 'Pause at boundary', exact: true }).click();
      await page.locator('#run-event').selectOption('boundary');
      await page.locator('#apply-event').click();
    }
    await page.getByRole('button', { name: 'Resume search', exact: true }).click();
    await page.getByRole('tab', { name: 'Leaderboard', exact: true }).click();
    await page.goBack();
    await page.waitForFunction(() => location.hash === '#run/paused');
    check('Back preserves a resumed run', await page.locator('#ledger-state').textContent() === 'Running');
    await page.evaluate(() => { location.hash = 'context/mismatch'; });
    await page.waitForFunction(() => document.querySelector('#context-tab').getAttribute('aria-selected') === 'true');
    await page.locator('#chart-context').selectOption('mismatch');
    await page.locator('#restore-context').click();
    await page.getByRole('tab', { name: 'Search run', exact: true }).click();
    await page.goBack();
    await page.waitForFunction(() => location.hash === '#context/mismatch');
    check('Back preserves recovered context', await page.locator('#chart-context').inputValue() === 'match');
    await page.getByRole('tab', { name: 'Leaderboard', exact: true }).click();
    await page.locator('#results-sort').selectOption('win');
    await page.locator('#top-k').fill('0');
    await page.locator('#results-sort').selectOption('score');
    const scores = await page.locator('#results-rows tr td:nth-child(3)').allTextContents();
    check('Sort uses the last valid K during invalid editing', scores.join(',') === '92.4,88.1,84.7');
    await page.locator('#top-k').fill('');
    check('Unfinished K input does not raise an alert', !(await page.locator('#k-error').isVisible()));
    await page.locator('#top-k').press('Tab');
    check('Leaving invalid K exposes the inline error', await page.locator('#k-error').isVisible());
    await page.locator('#top-k').fill('10');
    await page.setViewportSize({ width: 390, height: 844 });
    const region = page.getByRole('region', { name: 'Scrollable experiment results' });
    await region.evaluate(el => { el.scrollLeft = el.scrollWidth; });
    check('Experiment identity stays visible beside scrolled metrics', await region.evaluate(el => {
      const container = el.getBoundingClientRect();
      const identity = el.querySelector('td:nth-child(2)').getBoundingClientRect();
      return identity.left >= container.left && identity.right <= container.right;
    }));
  } else {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.locator('.mode[data-view="discovery"]').click();
    await page.locator('[data-discovery-tab="leaderboard"]').click();
    await page.locator('#leaderboardSort').selectOption('drawdown');
    const drawdowns = await page.locator('.leaderboard tbody tr:not(.detail-row)').evaluateAll(rows => rows.map(row => Math.abs(Number(row.dataset.drawdown))));
    check('Drawdown magnitude sorts low to high', drawdowns.every((value, index) => index === 0 || value >= drawdowns[index - 1]));
    await page.locator('[data-discovery-tab="build"]').click();
    await page.locator('.policy-row .seg-btn').first().click();
    check('Policy exposes the selected state', await page.locator('.policy-row .seg-btn').first().getAttribute('aria-checked') === 'true');
    check('Majority hides unused weights', !(await page.locator('.composer-weights').isVisible()));
    if (await page.locator('.policy-row [role="radio"]').count()) {
      await page.locator('.policy-row [role="radio"]').first().press('ArrowRight');
      check('Policy keyboard selection restores weighted controls', await page.locator('.composer-weights').isVisible());
    }
    await page.locator('.mode[data-view="backtest"]').click();
    await page.locator('.trade-table tbody tr').nth(5).click();
    check('Selected trade retains its own prices', await page.locator('#tradeEntry').textContent() === '68,120.00');
    check('Unmapped trade markers are withheld', !(await page.locator('#backtest-chart [data-selected-marker], #backtest-chart circle').count()) && !(await page.locator('#backtest-chart').getAttribute('data-selected-marker')));
    check('Missing marker mapping is visible', (await page.locator('.chart-panel').textContent()).includes('Markers not mapped'));
    await page.locator('.mode[data-view="discovery"]').click();
    await page.getByRole('button', { name: 'Pause at boundary', exact: true }).click();
    const dismiss = page.getByRole('button', { name: 'Dismiss notification', exact: true });
    await dismiss.focus();
    await page.waitForTimeout(6200);
    const retained = await dismiss.count() === 1;
    check('Focused toast survives automatic expiry', retained);
    if (retained) {
      await dismiss.click();
      check('Toast dismissal restores stable focus', await page.locator('.mode.active').evaluate(el => el === document.activeElement));
    }
    for (const name of ['realtime', 'discovery', 'backtest', 'news']) {
      await page.setViewportSize({ width: 320, height: 225 });
      await page.locator(`.mode[data-view="${name}"]`).click();
      check(`${name} reflows at 320px`, await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      check(`${name} retains reachable content at short height`, await page.locator(`.view[data-panel="${name}"]`).evaluate(el => el.getBoundingClientRect().height >= 200));
    }
  }
  const failed = results.filter(result => !result.passed);
  if (failed.length) throw new Error(JSON.stringify({ failed, results }));
  return { passed: results.length, results };
}
