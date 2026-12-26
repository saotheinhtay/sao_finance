import { expect, test } from "@playwright/test";

test("MFA login and authenticator enrollment render a QR code", async ({ page }) => {
  const calls: string[] = [];
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace("/api/v1", "");
    const method = request.method();
    calls.push(method + " " + path);

    if (method === "POST" && path === "/auth/login") {
      return route.fulfill({ json: { mfa_required: true, mfa_challenge_token: "test-challenge" } });
    }
    if (method === "POST" && path === "/auth/login/mfa") {
      return route.fulfill({ json: { access_token: "test-access", refresh_token: "test-refresh", token_type: "bearer" } });
    }
    if (method === "GET" && path === "/auth/me") {
      return route.fulfill({ json: {
        id: "user-1", email: "admin@example.com", full_name: "SAO Admin",
        is_platform_user: true, mfa_enabled: false,
      } });
    }
    if (method === "GET" && path === "/organizations/mine") {
      return route.fulfill({ json: [{
        organization_id: "org-1", name: "SAO Holding", code: "SAO",
        type: "holding", role: "super_admin", branch_id: null,
      }] });
    }
    if (method === "GET" && path === "/organizations/partners") {
      return route.fulfill({ json: [] });
    }
    if (method === "POST" && path === "/auth/mfa/enroll") {
      return route.fulfill({ json: {
        secret: "JBSWY3DPEHPK3PXP",
        provisioning_uri: "otpauth://totp/SAO%20Finance:admin%40example.com?secret=JBSWY3DPEHPK3PXP&issuer=SAO%20Finance",
        issuer: "SAO Finance",
      } });
    }
    if (method === "POST" && path === "/auth/mfa/confirm") {
      return route.fulfill({ json: { enabled: true, recovery_codes: ["recovery-code-0001", "recovery-code-0002"] } });
    }
    if (path.startsWith("/auth/")) {
      return route.fulfill({ json: { detail: "Unexpected authentication request" }, status: 404 });
    }
    return route.fulfill({ json: [] });
  });

  await page.goto("/");
  await page.getByLabel("Email address").fill("admin@example.com");
  await page.getByLabel("Password").fill("TestPassword123!");
  await page.getByRole("button", { name: /sign in/i }).click();
  await expect(page.getByRole("heading", { name: "Verify your identity" })).toBeVisible();

  await page.getByLabel("Authenticator code").fill("123456");
  await page.getByRole("button", { name: "Verify and sign in" }).click();
  await expect(page.getByRole("heading", { name: "Good day, SAO" })).toBeVisible();
  expect(calls).toContain("POST /auth/login/mfa");

  await page.getByRole("button", { name: "Account security" }).click();
  await page.getByRole("button", { name: "Enable authenticator MFA" }).click();
  await expect(page.getByRole("img", { name: "Authenticator enrollment QR code" })).toBeVisible();
  await expect(page.locator(".mfa-qr-code svg path").first()).toBeVisible();
  await expect(page.getByText("JBSWY3DPEHPK3PXP")).toBeVisible();

  await page.getByLabel("Six-digit code").fill("654321");
  await page.getByRole("button", { name: "Confirm and enable MFA" }).click();
  await expect(page.getByText("recovery-code-0001")).toBeVisible();
  await expect(page.getByText(/MFA is enabled/)).toBeVisible();
  expect(calls).toContain("POST /auth/mfa/enroll");
  expect(calls).toContain("POST /auth/mfa/confirm");
});


test("privileged role completes mandatory MFA enrollment before entering workspace", async ({ page }) => {
  const calls: string[] = [];
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace("/api/v1", "");
    const method = request.method();
    calls.push(method + " " + path);

    if (method === "POST" && path === "/auth/login") {
      return route.fulfill({ json: {
        mfa_required: true,
        mfa_challenge_token: "privileged-challenge",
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
        access_token: "privileged-access",
        refresh_token: "privileged-refresh",
        token_type: "bearer",
        recovery_codes: ["recovery-code-0001", "recovery-code-0002"],
      } });
    }
    if (method === "GET" && path === "/auth/me") {
      return route.fulfill({ json: {
        id: "user-privileged", email: "admin@example.com", full_name: "SAO Admin",
        is_platform_user: true, mfa_enabled: true,
      } });
    }
    if (method === "GET" && path === "/organizations/mine") {
      return route.fulfill({ json: [{
        organization_id: "org-1", name: "SAO Holding", code: "SAO",
        type: "holding", role: "super_admin", branch_id: null,
      }] });
    }
    return route.fulfill({ json: [] });
  });

  await page.goto("/");
  await page.getByLabel("Email address").fill("admin@example.com");
  await page.getByLabel("Password").fill("TestPassword123!");
  await page.getByRole("button", { name: /sign in/i }).click();

  await expect(page.getByRole("heading", { name: "Set up authenticator MFA" })).toBeVisible();
  await expect(page.getByRole("img", { name: "Required authenticator enrollment QR code" })).toBeVisible();
  await page.getByLabel("Six-digit authenticator code").fill("123456");
  await page.getByRole("button", { name: "Confirm MFA enrollment" }).click();

  await expect(page.getByRole("heading", { name: "Save your recovery codes" })).toBeVisible();
  await expect(page.getByText("recovery-code-0001")).toBeVisible();
  await page.getByRole("button", { name: /I saved my recovery codes/i }).click();
  await expect(page.getByRole("heading", { name: "Good day, SAO" })).toBeVisible();

  expect(calls).toContain("POST /auth/mfa/required/enroll");
  expect(calls).toContain("POST /auth/mfa/required/confirm");
  expect(calls).toContain("GET /auth/me");
});
