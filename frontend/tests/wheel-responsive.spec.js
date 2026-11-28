import { test, expect } from "./fixtures.js";

for (const width of [360, 768, 1440]) {
  test(`all 17 wheel positions keep page and controls within ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 1000 });
    await page.emulateMedia({ reducedMotion: "reduce" });
    const credentials = {
      email: `wheel-responsive-${crypto.randomUUID()}@example.test`,
      password: "Synthetic-wheel-responsive-123!",
    };
    await page.request.post("/api/accounts", { data: credentials });
    const { token } = await (
      await page.request.post("/api/sessions", { data: credentials })
    ).json();
    await page.request.post("/api/inventory", {
      headers: { Authorization: `Bearer ${token}` },
      data: { name: "milk", quantity: 1, unit: "L" },
    });
    await page.goto("/");
    await page.evaluate(
      (session) =>
        sessionStorage.setItem("fridgely.session", JSON.stringify(session)),
      {
        token,
        email: credentials.email,
      },
    );
    await page.reload();
    await page.getByRole("link", { name: "Find recipes", exact: true }).click();
    // Controlled display batch matches the real 17-card production trigger;
    // this test measures layout and never calls an external model.
    const recipes = Array.from({ length: 17 }, (_, index) => ({
      id: (index + 1).toString(16).padStart(32, "0"),
      title: `Warm milk variation ${index + 1}`,
      ingredients: ["milk"],
      ingredientAmounts: ["200 ml"],
      steps: ["Warm the milk."],
      cookingMinutes: 3,
      caloriesPerServing: 100,
      servings: 1,
    }));
    await page.route("**/api/recipes/generate", (route) =>
      route.fulfill({ json: recipes }),
    );
    await page
      .getByRole("button", { name: "Generate recipes", exact: true })
      .click();
    await expect(page.getByRole("article")).toHaveCount(17);
    const wheel = page.getByRole("region", {
      name: "Surprise me recipe wheel",
    });
    for (let index = 0; index < recipes.length; index++) {
      await page.evaluate(
        ({ index, count }) => {
          crypto.getRandomValues = (values) => {
            values[0] = Math.floor(((index + 0.5) / count) * 4294967296);
            return values;
          };
        },
        { index, count: recipes.length },
      );
      await wheel
        .getByRole("button", { name: "Spin the wheel", exact: true })
        .click();
      await expect(wheel.getByRole("heading", { level: 3 })).toHaveText(
        recipes[index].title,
      );
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
        `wheel position ${index + 1} must not require horizontal page scrolling`,
      ).toBeLessThanOrEqual(width);
      const bounds = await wheel
        .getByRole("button", { name: "View selected recipe", exact: true })
        .boundingBox();
      expect(bounds.x).toBeGreaterThanOrEqual(0);
      expect(bounds.x + bounds.width).toBeLessThanOrEqual(width);
    }
  });
}
