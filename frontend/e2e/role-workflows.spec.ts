import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

async function signInAsPrivilegedRole(page: Page, role: "partner_admin" | "cashier") {
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace("/api/v1", "");
    const method = request.method();

    if (method === "POST" && path === "/auth/login") {
      return route.fulfill({ json: {
        mfa_required: true,
        mfa_challenge_token: "role-workflow-challenge",
        mfa_challenge_purpose: "privileged_enrollment",
      } });
    }
    if (method === "POST" && path === "/auth/mfa/required/enroll") {
      return route.fulfill({ json: {
        secret: "JBSWY3DPEHPK3PXP",
        provisioning_uri: "otpauth://totp/SAO%20Finance:admin%40example.com?secret=JBSWY3DPEHPK3PXP&issuer=SAO%20Finance",
        issuer: "SAO Finance",
      } });
    }
    if (method === "POST" && path === "/auth/mfa/required/confirm") {
      return route.fulfill({ json: {
        access_token: "role-workflow-access",
        refresh_token: "role-workflow-refresh",
        token_type: "bearer",
        recovery_codes: ["role-recovery-code-0001", "role-recovery-code-0002"],
      } });
    }
    if (method === "GET" && path === "/auth/me") {
      return route.fulfill({ json: {
        id: "user-role-workflow",
        email: "operator@example.com",
        full_name: "SAO Operator",
        is_platform_user: false,
        mfa_enabled: true,
      } });
    }
    if (method === "GET" && path === "/organizations/mine") {
      return route.fulfill({ json: [{
        organization_id: "partner-org-1",
        name: "Example Partner",
        code: "EXAMPLE",
        type: "partner",
        role,
        branch_id: "branch-1",
      }] });
    }
    if (method === "GET" && path === "/organizations/partner-org-1/branches") {
      return route.fulfill({ json: [{ id: "branch-1", name: "Central", code: "CENTRAL", is_active: true }] });
    }
    if (method === "POST" && path === "/organizations/partner-org-1/branches") {
      return route.fulfill({ status: 201, json: { id: "branch-2", name: "North", code: "NORTH" } });
    }
    if (method === "PATCH" && path === "/organizations/partner-org-1/members/member-1/status") {
      return route.fulfill({ json: { id: "member-1", status: "suspended", changed: true } });
    }
    if (method === "PATCH" && path === "/organizations/partner-org-1/branches/branch-1/status") {
      return route.fulfill({ json: { id: "branch-1", is_active: false, changed: true } });
    }
    return route.fulfill({ json: [] });
  });

  await page.goto("/");
  await page.getByLabel("Email address").fill("operator@example.com");
  await page.getByLabel("Password").fill("TestPassword123!");
  await page.getByRole("button", { name: /sign in/i }).click();

  await expect(page.getByRole("heading", { name: "Set up authenticator MFA" })).toBeVisible();
  await page.getByLabel("Six-digit authenticator code").fill("123456");
  await page.getByRole("button", { name: "Confirm MFA enrollment" }).click();
  await expect(page.getByRole("heading", { name: "Save your recovery codes" })).toBeVisible();
  await page.getByRole("button", { name: /I saved my recovery codes/i }).click();
  await expect(page.getByRole("heading", { name: "Good day, SAO" })).toBeVisible();
}

test("partner administrator sees merchant onboarding but not holding partner creation", async ({ page }) => {
  await signInAsPrivilegedRole(page, "partner_admin");

  await page.getByRole("button", { name: "Merchants" }).click();
  await expect(page.getByText("Register a merchant")).toBeVisible();

  await page.getByRole("button", { name: "Partners" }).click();
  await expect(page.getByText("Create partner organization")).toHaveCount(0);
});

test("cashier sees POS payment workflow but not merchant onboarding", async ({ page }) => {
  await signInAsPrivilegedRole(page, "cashier");

  await page.getByRole("button", { name: "POS payments" }).click();
  await expect(page.getByText("Create payment request")).toBeVisible();
  await expect(page.getByText(/Development uses the mock provider only/)).toBeVisible();

  await page.getByRole("button", { name: "Merchants" }).click();
  await expect(page.getByText("Register a merchant")).toHaveCount(0);
});


test("partner administrator can create and deactivate a branch", async ({ page }) => {
  await signInAsPrivilegedRole(page, "partner_admin");
  await page.getByRole("button", { name: "Partners" }).click();

  await expect(page.getByText("Create branch")).toBeVisible();
  await expect(page.getByText("Central")).toBeVisible();

  await page.getByLabel("Branch name").fill("North");
  await page.getByLabel("Branch code").fill("NORTH");
  await page.getByRole("button", { name: /Create branch/i }).click();

  await page.getByLabel("Branch ID").fill("branch-1");
  await page.getByLabel("New status").last().selectOption("inactive");
  await page.getByRole("button", { name: /Update branch status/i }).click();
});


test("partner administrator can suspend a member from the directory", async ({ page }) => {
  await signInAsPrivilegedRole(page, "partner_admin");
  await page.getByRole("button", { name: "Members" }).click();

  await expect(page.getByText("Activate or suspend member")).toBeVisible();
  await page.getByLabel("Member ID").fill("member-1");
  await page.getByLabel("New status").selectOption("suspended");
  await page.getByRole("button", { name: /Update member status/i }).click();
});
