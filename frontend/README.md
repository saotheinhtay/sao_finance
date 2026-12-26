# SAO Finance Frontend

React 19 + TypeScript + Vite dashboard for the SAO Finance API.

## Setup

    cd frontend
    cp .env.example .env
    npm install
    npm run dev

The backend API defaults to http://localhost:8000/api/v1. Override it with VITE_API_BASE_URL.

## Authentication

The access and refresh tokens are held in application memory and rotated through POST /auth/refresh after an API 401. Tokens are not written to localStorage. Refreshing the browser clears the in-memory session and requires a new sign-in. A production deployment should move refresh-token handling to Secure, HttpOnly, SameSite cookies and configure a strict CORS allowlist.

## Current dashboard modules

- Overview and holding partner directory
- Members and merchants
- Branch POS payment intents
- Settlement batches
- Chart of accounts and journal entries
- Commercial plans and commission rules
- Loyalty programs and member profile

The dashboard is an operational UI foundation. Provider live checkout and provider-specific MMPay/PromptPay behavior remain gated on official provider specifications and credentials.
