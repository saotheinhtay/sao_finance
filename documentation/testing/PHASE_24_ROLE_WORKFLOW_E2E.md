# Phase 24 — Role-specific frontend workflow coverage

## Scope

This phase expands browser-level regression coverage for the operational forms that appear according to the active organization membership role. The browser tests mock API responses; backend authorization remains the security boundary and is tested separately by backend integration tests.

## Covered role workflows

- Partner administrator: complete the mandatory MFA enrollment challenge, enter the partner workspace, access merchant onboarding, and confirm the holding-only partner creation form is not available.
- Cashier: complete the mandatory MFA enrollment challenge, access the POS payment request workflow, confirm the interface labels the provider flow as mock-only, and confirm merchant onboarding is not available.

## Run locally

    cd frontend
    npm install
    npx playwright install chromium
    npm run test:e2e

The frontend CI workflow installs Chromium, runs the TypeScript/Vite build, executes all Playwright tests, and builds the frontend container.

## Test boundaries

- The role workflow tests mock API responses and do not prove that a real user can successfully complete the corresponding backend operations.
- Backend authorization, tenant scoping, and privileged MFA enforcement remain authoritative.
- Mock payment intent UI is not a live provider integration and does not move money.
- This phase does not replace a full browser test suite against a deployed staging environment with seeded tenant data, real PostgreSQL, Redis, and provider sandbox credentials.
