import { expect, test } from "@playwright/test";

test("customer refund is approved and the reply appears", async ({ browser }) => {
  const customer = await browser.newContext();
  const staff = await browser.newContext();
  const customerPage = await customer.newPage();
  const staffPage = await staff.newPage();

  await customerPage.goto("/chat");
  await customerPage.getByTestId("persona-aarav.shah@example.test").click();
  await customerPage.getByTestId("composer").fill("Please refund order ord_aarav_hoodie. It arrived damaged.");
  await customerPage.getByTestId("send").click();
  await expect(customerPage.getByTestId("ticket-status")).toContainText("waiting for approval", { timeout: 20_000 });

  await staffPage.goto("/desk");
  await staffPage.getByTestId("persona-agent@example.test").click();
  await staffPage.getByTestId("ticket-link").first().click();
  await staffPage.getByTestId("approve").click();
  await expect(staffPage.getByTestId("reply")).toContainText("We refunded", { timeout: 20_000 });

  await customerPage.reload();
  await expect(customerPage.getByTestId("reply")).toContainText("We refunded", { timeout: 20_000 });

  await customer.close();
  await staff.close();
});
