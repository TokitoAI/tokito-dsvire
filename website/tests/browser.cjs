const { chromium } = require("playwright"),
  assert = require("node:assert");
async function checkDrawing(page) {
  const box = await page.locator("#drawing svg").boundingBox();
  assert(box.y >= 0 && box.y + box.height <= page.viewportSize().height, JSON.stringify(box));
}
(async () => {
  const b = await chromium.launch({});
  try {
    for (let width of [1280, 390, 320, 667, 760, 900]) {
      const page = await b.newPage({
        viewport: { width, height: width === 320 ? 568 : width === 667 ? 375 : 960 },
        colorScheme: width === 390 ? "light" : "dark",
        reducedMotion: "reduce",
      });
      let errors = [],
        requests = [];
      page.on("pageerror", (e) => errors.push(e.message));
      page.on("request", (r) => requests.push(r.url()));
      await page.route("**/*", (r) => {
        const url = new URL(r.request().url());
        assert.equal(url.origin, "https://example.test");
        const p = url.pathname;
        assert(p === "/" || /^\/assets\/[a-z0-9.-]+$/i.test(p));
        return r.fulfill({
          path: (process.env.SITE_ROOT || "website/public") + (p === "/" ? "/index.html" : p),
        });
      });
      await page.goto("https://example.test/");
      assert.equal(await page.locator("link[rel=canonical]").getAttribute("href"), "https://tokito.dev/dsvire/");
      await page.evaluate(() => document.fonts.ready);
      const count = requests.length;
      assert.deepEqual(errors, []);
      if (width < 851) {
        await page.click("#menu");
        await page.keyboard.press("Escape");
        assert((await page.locator("#menu").getAttribute("aria-expanded")) === "false");
      }
      const buttons = await page.locator("#parts button").all();
      assert.equal(buttons.length, 4);
      for (const button of buttons) {
        await button.click();
        if (await page.locator(".row").count()) {
          const lastPin = page.locator(".row").last();
          if (width === 320 || width === 667) await lastPin.evaluate((el) => el.scrollIntoView({ block: "end" }));
          await lastPin.click();
          if (width === 320 || width === 667) await checkDrawing(page);
          assert.match(await page.innerText("#status"), /Pin 8/);
        } else assert.equal(await page.innerText("#status"), "No match");
        for (const v of [1, 2, 0]) {
          await page.locator(".views button").nth(v).click();
          assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
          if (v === 1 && (await page.locator(".region").count())) {
            assert.equal(await page.locator(".region").count(), 3);
            const lastRegion = page.locator(".region").last();
            if (width === 320 || width === 667) await lastRegion.evaluate((el) => el.scrollIntoView({ block: "end" }));
            await lastRegion.focus();
            await page.keyboard.press("Enter");
            assert.match(await page.innerText("#status"), /example 3/);
            assert.match(await page.innerText("#legend"), /Bounds/);
            if (width === 320 || width === 667) await checkDrawing(page);
          }
          if (v === 2) assert(JSON.parse(await page.innerText("#detail pre")).demo_only);
        }
      }
      assert.equal(requests.length, count);
      assert.deepEqual(errors, []);
      console.log(width, "passed");
      await page.close();
    }
  } finally {
    await b.close();
  }
})();
