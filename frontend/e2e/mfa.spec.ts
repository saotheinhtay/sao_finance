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


test("password recovery requests a generic email response and completes a one-time reset", async ({ page }) => {
  const calls: string[] = [];
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace("/api/v1", "");
    calls.push(request.method() + " " + path);
    if (request.method() === "POST" && path === "/auth/password-reset/request") {
      return route.fulfill({ status: 202, json: {
        message: "If the account exists, password reset instructions will be sent.",
      } });
    }
    if (request.method() === "POST" && path === "/auth/password-reset/confirm") {
      const body = request.postDataJSON() as { token: string; new_password: string };
      expect(body.token).toBe("test-one-time-reset-token");
      expect(body.new_password).toBe("New-Strong-Password-2026!");
      return route.fulfill({ json: { message: "Password reset successfully. Sign in with your new password." } });
    }
    return route.fulfill({ json: { detail: "Unexpected request" }, status: 404 });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Forgot password?" }).click();
  await page.getByLabel("Email address").fill("member@example.com");
  await page.getByRole("button", { name: "Send reset instructions" }).click();
  await expect(page.getByText("If the account exists, password reset instructions will be sent.")).toBeVisible();

  await page.goto("/?reset_token=test-one-time-reset-token");
  await expect(page.getByRole("heading", { name: "Choose a new password" })).toBeVisible();
  await page.getByLabel("New password", { exact: true }).fill("New-Strong-Password-2026!");
  await page.getByLabel("Confirm new password", { exact: true }).fill("New-Strong-Password-2026!");
  await page.getByRole("button", { name: "Update password" }).click();
  await expect(page.getByText("Password reset successfully. Sign in with your new password.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Sign in to SAO Finance" })).toBeVisible();

  expect(calls).toContain("POST /auth/password-reset/request");
  expect(calls).toContain("POST /auth/password-reset/confirm");
});


test("email verification blocks unverified login and activates account through one-time link", async ({ page }) => {
  const calls: string[] = [];
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace("/api/v1", "");
    calls.push(request.method() + " " + path);
    if (request.method() === "POST" && path === "/auth/login") {
      return route.fulfill({ status: 403, json: {
        detail: { code: "email_verification_required", message: "Verify your email address before signing in." },
      } });
    }
    if (request.method() === "POST" && path === "/auth/email-verification/request") {
      return route.fulfill({ status: 202, json: {
        message: "If the account exists and needs verification, instructions will be sent.",
      } });
    }
    if (request.method() === "POST" && path === "/auth/email-verification/confirm") {
      const body = request.postDataJSON() as { token: string };
      expect(body.token).toBe("test-email-verification-token");
      return route.fulfill({ json: { message: "Email address verified. You can now sign in." } });
    }
    return route.fulfill({ json: { detail: "Unexpected request" }, status: 404 });
  });

  await page.goto("/");
  await page.getByLabel("Email address").fill("member@example.com");
  await page.getByLabel("Password").fill("Strong-Password-2026!");
  await page.getByRole("button", { name: /sign in/i }).click();
  await expect(page.getByText(/Verify your email address before signing in/)).toBeVisible();

  await page.getByRole("button", { name: "Resend email verification" }).click();
  await expect(page.getByRole("heading", { name: "Verify your email" })).toBeVisible();
  await page.getByLabel("Email address").fill("member@example.com");
  await page.getByRole("button", { name: "Send verification link" }).click();
  await expect(page.getByText("If the account exists and needs verification, instructions will be sent.")).toBeVisible();

  await page.goto("/?verify_email_token=test-email-verification-token");
  await expect(page.getByRole("heading", { name: "Activate your account" })).toBeVisible();
  await page.getByRole("button", { name: "Verify email address" }).click();
  await expect(page.getByText("Email address verified. You can now sign in.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Sign in to SAO Finance" })).toBeVisible();

  expect(calls).toContain("POST /auth/email-verification/request");
  expect(calls).toContain("POST /auth/email-verification/confirm");
});


test("account security lists devices and revokes a remote session", async ({ page }) => {
  const calls: string[] = [];
  const currentId = "current-session-001";
  const remoteId = "remote-session-002";
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace("/api/v1", "");
    const method = request.method();
    calls.push(method + " " + path);

    if (method === "POST" && path === "/auth/login") {
      return route.fulfill({ json: {
        access_token: "session-test-access", refresh_token: "session-test-refresh", token_type: "bearer",
      } });
    }
    if (method === "GET" && path === "/auth/me") {
      return route.fulfill({ json: {
        id: "user-1", email: "member@example.com", full_name: "Session Member",
        is_platform_user: false, mfa_enabled: false,
      } });
    }
    if (method === "GET" && path === "/organizations/mine") {
      return route.fulfill({ json: [{
        organization_id: "org-1", name: "Partner One", code: "P1",
        type: "partner", role: "partner_admin", branch_id: null,
      }] });
    }
    if (method === "GET" && path === "/auth/sessions") {
      return route.fulfill({ json: [
        {
          id: currentId, current: true, created_at: "2026-12-27T01:00:00Z",
          last_used_at: "2026-12-27T02:00:00Z", expires_at: "2027-01-03T01:00:00Z",
          revoked_at: null, active: true, user_agent: "Chrome on Linux", ip_address: "192.0.2.10",
        },
        {
          id: remoteId, current: false, created_at: "2026-12-26T01:00:00Z",
          last_used_at: "2026-12-26T02:00:00Z", expires_at: "2027-01-02T01:00:00Z",
          revoked_at: null, active: true, user_agent: "Firefox on Android", ip_address: "192.0.2.20",
        },
      ] });
    }
    if (method === "DELETE" && path === `/auth/sessions/${remoteId}`) {
      return route.fulfill({ status: 204, body: "" });
    }
    if (method === "POST" && path === "/auth/logout") {
      return route.fulfill({ status: 204, body: "" });
    }
    return route.fulfill({ json: [] });
  });

  await page.goto("/");
  await page.getByLabel("Email address").fill("member@example.com");
  await page.getByLabel("Password").fill("Session-Test-Password-2026!");
  await page.getByRole("button", { name: /sign in/i }).click();
  await expect(page.getByRole("heading", { name: /Good day, Session/ })).toBeVisible();

  await page.getByRole("button", { name: "Account security" }).click();
  await expect(page.getByRole("heading", { name: "Signed-in sessions" })).toBeVisible();
  await expect(page.getByText("Chrome on Linux · This device")).toBeVisible();
  await expect(page.getByText("Firefox on Android")).toBeVisible();

  await page.getByRole("button", { name: "Revoke", exact: true }).click();
  await expect(page.getByText("The selected session has been revoked.")).toBeVisible();
  expect(calls).toContain(`DELETE /auth/sessions/${remoteId}`);
});
