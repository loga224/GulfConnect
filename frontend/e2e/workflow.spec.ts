import { readFile } from "node:fs/promises";
import { expect, test, type Page } from "@playwright/test";

const credentials = JSON.parse(
  process.env.GULFCONNECT_TEST_CREDENTIALS ?? "{}",
);
async function login(page: Page, user: string, reload = true) {
  if (reload) await page.goto("/");
  await page.getByLabel("Username").fill(user);
  await page.getByLabel("Password").fill(credentials[user]);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
}
async function logout(page: Page) {
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
}
async function navigate(page: Page, name: string) {
  await page
    .getByRole("navigation", { name: "Workspace" })
    .getByRole("button", { name, exact: true })
    .click();
}
test("facility, identity, restricted exchange, retry visibility and responsive session", async ({
  page,
}) => {
  await login(page, "administrator");
  await navigate(page, "Healthcare facilities");
  await expect(page.getByText("GulfConnect Demo Hospital Dubai")).toBeVisible();
  await navigate(page, "Patient identity");
  const patients = page
    .getByRole("row")
    .filter({ hasText: "Demo Example0001" });
  await expect(patients).toHaveCount(2);
  const ids = await patients.evaluateAll((rows) =>
    rows.map((row) => row.querySelector("td.identifier")!.textContent!),
  );
  const source = ids[0],
    target = ids[1];
  await page.getByLabel("Source patient ID").fill(source);
  await page.getByLabel("Target patient ID").fill(target);
  await page
    .getByLabel("Review rationale")
    .fill("Reviewed matching synthetic enrolments");
  await page.getByRole("button", { name: "Approve identity link" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Saved" }),
  ).toBeVisible();
  await logout(page);
  await login(page, "clinician-abudhabi");
  await page.getByLabel("Patient name or identifier").fill("SYNTH-ALT-0001");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page.getByRole("button", { name: "Open timeline" })).toHaveCount(
    1,
  );
  await page.getByRole("button", { name: "Open timeline" }).click();
  await expect(
    page.getByText(/GulfConnect Demo Hospital Abu Dhabi/),
  ).toBeVisible();
  await expect(page.getByText(/GulfConnect Demo Hospital Dubai/)).toHaveCount(
    0,
  );
  await logout(page);
  await login(page, "administrator");
  await navigate(page, "Consent management");
  await page.getByLabel("Patient ID", { exact: true }).fill(target);
  await page.getByLabel("Source facility ID").fill("dubai");
  await page.getByLabel("Recipient facility ID").fill("abudhabi");
  await page.getByLabel("Resource category").selectOption("*");
  await page.getByLabel("Consent state").selectOption("permitted");
  await page.getByRole("button", { name: "Save consent decision" }).click();
  await expect(page.getByRole("cell", { name: "permitted" })).toBeVisible();
  await navigate(page, "Regional profiles");
  const malaffi = page.locator("section").filter({
    has: page.getByRole("heading", {
      name: "MALAFFI-inspired profile",
      exact: true,
    }),
  });
  await malaffi.getByLabel("Failure mode").selectOption("unavailable");
  await malaffi.getByRole("button", { name: "Update simulator" }).click();
  await expect(malaffi.getByText(/Mode unavailable/)).toBeVisible();
  await logout(page);
  await login(page, "engineer-dubai");
  await navigate(page, "Data submission");
  const payload = {
    resourceType: "Bundle",
    type: "collection",
    entry: [
      {
        fullUrl: "https://gulfconnect.example/fhir/Patient/browser-test",
        resource: {
          resourceType: "Patient",
          id: "browser-test",
          identifier: [
            {
              system: "https://gulfconnect.example/id/mrn",
              value: "SYNTH-BROWSER",
            },
          ],
          name: [{ family: "BrowserFixture" }],
        },
      },
    ],
  };
  await page.getByLabel("Bundle JSON").fill(JSON.stringify(payload));
  await page.getByRole("button", { name: "Submit Bundle" }).click();
  await expect(page.getByText("Submission processed")).toBeVisible({
    timeout: 55000,
  });
  const uploaded = structuredClone(payload);
  uploaded.entry[0].fullUrl =
    "https://gulfconnect.example/fhir/Patient/browser-upload";
  uploaded.entry[0].resource.id = "browser-upload";
  uploaded.entry[0].resource.identifier[0].value = "SYNTH-BROWSER-UPLOAD";
  await page.getByLabel("Bundle file").setInputFiles({
    name: "synthetic-bundle.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(uploaded)),
  });
  await expect(page.getByLabel("Bundle JSON")).toHaveValue(
    /SYNTH-BROWSER-UPLOAD/,
  );
  await page.getByRole("button", { name: "Submit Bundle" }).click();
  await expect(page.getByText("Submission processed")).toBeVisible();
  await navigate(page, "Data quality");
  await expect(
    page.getByRole("heading", { name: "Submission results" }),
  ).toBeVisible();
  await navigate(page, "Exchange monitor");
  await page.getByLabel("Recipient facility ID").fill("abudhabi");
  await page.getByLabel("Resource type").selectOption("Observation");
  await page.getByLabel("Source resource ID").fill("synth-1-glucose");
  await page.getByRole("button", { name: "Queue delivery" }).click();
  await expect(page.getByText("Delivery queued")).toBeVisible();
  await expect(async () => {
    await page.getByRole("button", { name: "Refresh", exact: true }).click();
    await expect(
      page.getByRole("cell", { name: "failed", exact: true }),
    ).toBeVisible({ timeout: 700 });
  }).toPass({ timeout: 7000 });
  await logout(page);
  await login(page, "administrator");
  await navigate(page, "Regional profiles");
  await malaffi.getByLabel("Failure mode").selectOption("healthy");
  await malaffi.getByRole("button", { name: "Update simulator" }).click();
  await expect(malaffi.getByText(/Mode healthy/)).toBeVisible();
  await logout(page);
  await login(page, "engineer-dubai");
  await navigate(page, "Exchange monitor");
  await page.getByRole("button", { name: "Retry", exact: true }).click();

  await expect(async () => {
    await page.getByRole("button", { name: "Refresh", exact: true }).click();
    await expect(
      page.getByRole("cell", { name: "delivered", exact: true }),
    ).toBeVisible({ timeout: 700 });
  }).toPass({ timeout: 7000 });
  await page.getByRole("button", { name: "Receipt", exact: true }).click();
  await expect(page.locator("pre")).toContainText("digest");
  await logout(page);
  await login(page, "clinician-abudhabi");
  await page.getByLabel("Patient name or identifier").fill("SYNTH-ALT-0001");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page.getByRole("button", { name: "Open timeline" })).toHaveCount(
    1,
  );
  await page.getByRole("button", { name: "Open timeline" }).click();
  await expect(
    page.getByText(/GulfConnect Demo Hospital Dubai/).first(),
  ).toBeVisible();
  const observation = page.getByTestId(
    "record-dubai-Observation-synth-1-glucose",
  );
  await observation.getByText("FHIR resource", { exact: true }).click();
  const download = page.waitForEvent("download");
  await observation.getByRole("button", { name: "Download FHIR JSON" }).click();
  const file = await download;
  expect(file.suggestedFilename()).toBe("Observation-synth-1-glucose.json");
  expect(await readFile((await file.path())!, "utf8")).toContain(
    '"value":98.125',
  );

  await logout(page);
  await expect(
    page.getByTestId("record-dubai-Observation-synth-1-glucose"),
  ).toHaveCount(0);
  await login(page, "administrator", false);
  await expect(
    page.getByTestId("record-dubai-Observation-synth-1-glucose"),
  ).toHaveCount(0);
  await expect(
    page.getByRole("heading", { name: "Clinical exchange activity" }),
  ).toBeVisible();
  await navigate(page, "Users and roles");
  await expect(
    page.getByRole("heading", { name: "Accounts", exact: true }),
  ).toBeVisible();
  await navigate(page, "Exchange routing");
  await expect(
    page.getByRole("heading", { name: "Facility routing policies" }),
  ).toBeVisible();
  await navigate(page, "System health");
  await expect(
    page.getByRole("heading", { name: "Gateway status" }),
  ).toBeVisible();
  await navigate(page, "Consent management");
  await page.getByLabel("Patient ID", { exact: true }).fill(target);
  await page.getByLabel("Source facility ID").fill("dubai");
  await page.getByLabel("Recipient facility ID").fill("abudhabi");
  await page.getByLabel("Resource category").selectOption("*");
  await page.getByLabel("Consent state").selectOption("revoked");
  await page.getByRole("button", { name: "Save consent decision" }).click();
  await expect(page.getByRole("cell", { name: "revoked" })).toBeVisible();
  await logout(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await login(page, "clinician-abudhabi");
  await page.getByLabel("Patient name or identifier").fill("SYNTH-ALT-0001");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page.getByRole("button", { name: "Open timeline" })).toHaveCount(
    1,
  );
  await page.getByRole("button", { name: "Open timeline" }).click();
  await expect(
    page.getByText(/GulfConnect Demo Hospital Abu Dhabi/),
  ).toBeVisible();
  await expect(page.getByText(/GulfConnect Demo Hospital Dubai/)).toHaveCount(
    0,
  );
  await page.getByRole("button", { name: "Toggle theme" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.getByRole("button", { name: "Toggle navigation" }).click();
  await expect(page.getByRole("navigation", { name: "Workspace" })).toHaveCount(
    0,
  );
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await logout(page);
});

test("tablet audit export and read-only navigation", async ({ page }) => {
  await page.setViewportSize({ width: 820, height: 1000 });
  await login(page, "auditor");
  await navigate(page, "Audit logs");
  await expect(
    page.getByRole("button", { name: "Data submission", exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Users and roles", exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("cell", { name: "auditor", exact: true }).first(),
  ).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export JSON", exact: true }).click();
  const file = await download;
  expect(file.suggestedFilename()).toBe("gulfconnect-audit.json");
  const exported = JSON.parse(await readFile((await file.path())!, "utf8"));
  expect(
    exported.some(
      (row: { actor: string; action: string }) =>
        row.actor === "auditor" && row.action === "login",
    ),
  ).toBe(true);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(820);
  await logout(page);
});
