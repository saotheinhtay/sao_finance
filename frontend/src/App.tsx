import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { QRCodeSVG } from "qrcode.react";
import { ApiClient } from "./api";
import type { TokenPair } from "./api";
import "./styles.css";

type Tab =
  | "overview"
  | "partners"
  | "members"
  | "invitations"
  | "merchants"
  | "payments"
  | "providers"
  | "settlements"
  | "ledger"
  | "commercial"
  | "loyalty"
  | "security";

type Organization = {
  organization_id: string;
  name: string;
  code: string;
  type: "holding" | "partner";
  role: string;
  branch_id: string | null;
};

type User = {
  id: string;
  email: string;
  full_name: string;
  is_platform_user: boolean;
  mfa_enabled: boolean;
};

type LoginResponse = {
  access_token?: string | null;
  refresh_token?: string | null;
  token_type?: string;
  mfa_required?: boolean;
  mfa_challenge_token?: string | null;
  mfa_challenge_purpose?: "login" | "privileged_enrollment" | null;
};

type DataObject = Record<string, unknown>;

type SecurityActivity = { id: string; action: string; resource_type: string; created_at: string };

type DeviceSession = {
  id: string;
  current: boolean;
  created_at: string;
  last_used_at: string | null;
  expires_at: string;
  revoked_at: string | null;
  active: boolean;
  user_agent: string;
  ip_address: string | null;
};

const navigation: { id: Tab; label: string; icon: string; group: string }[] = [
  { id: "overview", label: "Overview", icon: "⌂", group: "Workspace" },
  { id: "partners", label: "Partners", icon: "◇", group: "Workspace" },
  { id: "members", label: "Members", icon: "◎", group: "Network" },
  { id: "invitations", label: "Invitations", icon: "✉", group: "Network" },
  { id: "merchants", label: "Merchants", icon: "▦", group: "Network" },
  { id: "payments", label: "POS payments", icon: "↗", group: "Operations" },
  { id: "providers", label: "Providers", icon: "⇆", group: "Operations" },
  { id: "settlements", label: "Settlements", icon: "⇄", group: "Operations" },
  { id: "ledger", label: "Accounting", icon: "▤", group: "Finance" },
  { id: "commercial", label: "Commercial", icon: "◈", group: "Finance" },
  { id: "loyalty", label: "Loyalty", icon: "✧", group: "Engagement" },
  { id: "security", label: "Account security", icon: "⌑", group: "Account" },
];

const apiBase = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";

function titleCase(value: string) {
  return value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function displayValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "boolean") return value ? "Active" : "Inactive";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function DataTable({ rows }: { rows: DataObject[] }) {
  if (rows.length === 0) {
    return <div className="empty-state"><span className="empty-icon">▤</span><strong>No records yet</strong><span>Records will appear here when this module has data.</span></div>;
  }
  const columns = Object.keys(rows[0]).filter((key) => !key.endsWith("_id") || key === "id").slice(0, 7);
  return (
    <div className="table-wrap">
      <table>
        <thead><tr>{columns.map((column) => <th key={column}>{titleCase(column)}</th>)}</tr></thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={String(row.id ?? index)}>
              {columns.map((column) => {
                const value = row[column];
                const isStatus = column === "status";
                return <td key={column}>{isStatus ? <span className={`status status-${String(value).toLowerCase()}`}>{displayValue(value)}</span> : displayValue(value)}</td>;
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function DataView({ data }: { data: unknown }) {
  if (Array.isArray(data)) return <DataTable rows={data as DataObject[]} />;
  if (data && typeof data === "object") {
    const entries = Object.entries(data as DataObject);
    return (
      <div className="data-sections">
        {entries.map(([key, value]) => (
          <section className="panel" key={key}>
            <div className="panel-heading"><div><span className="eyebrow">SAO FINANCE</span><h3>{titleCase(key)}</h3></div></div>
            {Array.isArray(value) ? <DataTable rows={value as DataObject[]} /> :
              value && typeof value === "object" ? <pre className="json-view">{JSON.stringify(value, null, 2)}</pre> :
              <div className="detail-value">{displayValue(value)}</div>}
          </section>
        ))}
      </div>
    );
  }
  return <div className="empty-state"><strong>No data available</strong></div>;
}

function Login({
  onLogin, onVerifyMfa, onConfirmRequiredMfa, onFinishRequiredMfa, onCancelMfa,
  onRequestPasswordReset, onCompletePasswordReset,
  onRequestEmailVerification, onConfirmEmailVerification,
  challengeToken, challengePurpose, requiredEnrollment, error, busy,
}: {
  onLogin: (email: string, password: string) => void;
  onVerifyMfa: (code: string, recoveryCode?: string) => void;
  onConfirmRequiredMfa: (code: string) => Promise<string[]>;
  onFinishRequiredMfa: () => void;
  onCancelMfa: () => void;
  onRequestPasswordReset: (email: string) => Promise<void>;
  onCompletePasswordReset: (token: string, password: string) => Promise<void>;
  onRequestEmailVerification: (email: string) => Promise<void>;
  onConfirmEmailVerification: (token: string) => Promise<void>;
  challengeToken: string | null;
  challengePurpose: "login" | "privileged_enrollment" | null;
  requiredEnrollment: { secret: string; provisioning_uri: string; issuer: string } | null;
  error: string;
  busy: boolean;
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [recoveryCode, setRecoveryCode] = useState("");
  const [useRecovery, setUseRecovery] = useState(false);
  const [recoveryCodes, setRecoveryCodes] = useState<string[]>([]);
  const [resetMode, setResetMode] = useState<"login" | "request" | "complete" | "verification-request" | "verify">(() => { const params = new URLSearchParams(window.location.search); return params.has("verify_email_token") ? "verify" : params.has("reset_token") ? "complete" : "login"; });
  const [resetPassword, setResetPassword] = useState("");
  const [resetConfirm, setResetConfirm] = useState("");
  const [resetNotice, setResetNotice] = useState("");
  const [resetError, setResetError] = useState("");
  const [resetBusy, setResetBusy] = useState(false);
  const resetToken = new URLSearchParams(window.location.search).get("reset_token") ?? "";
  const verificationToken = new URLSearchParams(window.location.search).get("verify_email_token") ?? "";
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (challengePurpose === "privileged_enrollment") {
      const issued = await onConfirmRequiredMfa(code);
      setRecoveryCodes(issued);
      return;
    }
    if (challengeToken) onVerifyMfa(useRecovery ? "" : code, useRecovery ? recoveryCode : undefined);
    else onLogin(email, password);
  };
  if (resetMode !== "login" && !challengeToken) {
    return (
      <main className="login-screen">
        <div className="login-art"><div className="brand-mark large">S</div><div className="login-art-copy"><span className="eyebrow light">SAO HOLDING · ACCOUNT SECURITY</span><h1>Secure access.<br />Account recovery.</h1><p>Password reset links expire after 15 minutes and can be used only once.</p></div></div>
        <div className="login-form-side">
          <form className="login-card" onSubmit={async (event) => {
            event.preventDefault(); setResetBusy(true); setResetError(""); setResetNotice("");
            try {
              if (resetMode === "request") {
                await onRequestPasswordReset(email);
                setResetNotice("If the account exists, password reset instructions will be sent.");
              } else if (resetMode === "verification-request") {
                await onRequestEmailVerification(email);
                setResetNotice("If the account exists and needs verification, instructions will be sent.");
              } else if (resetMode === "verify") {
                if (!verificationToken) throw new Error("Email verification link is missing.");
                await onConfirmEmailVerification(verificationToken);
                setResetNotice("Email address verified. You can now sign in.");
                setResetMode("login");
                window.history.replaceState({}, "", window.location.pathname);
              } else {
                if (!resetToken) throw new Error("Password reset link is missing.");
                if (resetPassword !== resetConfirm) throw new Error("Passwords do not match.");
                await onCompletePasswordReset(resetToken, resetPassword);
                setResetNotice("Password reset successfully. Sign in with your new password.");
                setResetPassword(""); setResetConfirm("");
                setResetMode("login");
                window.history.replaceState({}, "", window.location.pathname);
              }
            } catch (err) { setResetError(err instanceof Error ? err.message : "Account recovery failed"); }
            finally { setResetBusy(false); }
          }}>
            <div className="brand-mark">S</div><span className="eyebrow">ACCOUNT RECOVERY</span>
            <h2>{resetMode === "request" ? "Reset your password" : resetMode === "verification-request" ? "Verify your email" : resetMode === "verify" ? "Activate your account" : "Choose a new password"}</h2>
            <p className="muted">{resetMode === "request" ? "Enter your account email. If it is registered, we will send a one-time recovery link." : resetMode === "verification-request" ? "Enter your account email. If verification is still required, we will send a new activation link." : resetMode === "verify" ? "Confirm your email address to activate your SAO Finance account." : "Use at least 12 characters. Your other sessions will be signed out after the reset."}</p>
            {resetMode === "request" || resetMode === "verification-request" ? <label>Email address<input type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="name@company.com" required /></label> : resetMode === "verify" ? <p className="muted">Your verification link is one-time and expires after 24 hours.</p> : <>
              <label>New password<input type="password" autoComplete="new-password" minLength={12} value={resetPassword} onChange={(event) => setResetPassword(event.target.value)} required /></label>
              <label>Confirm new password<input type="password" autoComplete="new-password" minLength={12} value={resetConfirm} onChange={(event) => setResetConfirm(event.target.value)} required /></label>
            </>}
            {resetNotice && <div className="success-banner">{resetNotice}</div>}
            {resetError && <div className="error-banner">{resetError}</div>}
            <button className="primary-button full" type="submit" disabled={resetBusy || (resetMode === "request" || resetMode === "verification-request" ? !email : resetMode === "verify" ? !verificationToken : resetPassword.length < 12 || resetConfirm.length < 12)}>{resetBusy ? "Please wait…" : resetMode === "request" ? "Send reset instructions" : resetMode === "verification-request" ? "Send verification link" : resetMode === "verify" ? "Verify email address" : "Update password"} <span>→</span></button>
            <button type="button" className="text-button" onClick={() => { setResetMode("login"); setResetNotice(""); setResetError(""); window.history.replaceState({}, "", window.location.pathname); }}>Back to sign in</button>
          </form>
        </div>
      </main>
    );
  }
  return (
    <main className="login-screen">
      <div className="login-art">
        <div className="brand-mark large">S</div>
        <div className="login-art-copy">
          <span className="eyebrow light">SAO HOLDING · FINANCIAL NETWORK</span>
          <h1>One network.<br />Clear financial control.</h1>
          <p>Connect partners, branches, merchants and members through a secure financial operations platform.</p>
          <div className="login-art-footer"><span className="live-dot" /> Multi-tenant platform foundation</div>
        </div>
      </div>
      <div className="login-form-side">
        <form className="login-card" onSubmit={submit}>
          <div className="brand-mark">S</div>
          <span className="eyebrow">{challengeToken ? (challengePurpose === "privileged_enrollment" ? "SECURITY SETUP REQUIRED" : "SECOND FACTOR REQUIRED") : "WELCOME BACK"}</span>
          <h2>{challengeToken ? (challengePurpose === "privileged_enrollment" ? (recoveryCodes.length ? "Save your recovery codes" : "Set up authenticator MFA") : "Verify your identity") : "Sign in to SAO Finance"}</h2>
          <p className="muted">{challengeToken ? (challengePurpose === "privileged_enrollment" ? (recoveryCodes.length ? "These one-time codes are shown only once. Store them securely before continuing." : "Your role requires MFA. Scan the QR code, then verify the six-digit code from your authenticator app.") : "Enter the six-digit code from your authenticator app.") : "Use your organization account to continue."}</p>
          {resetNotice && !challengeToken && <div className="success-banner">{resetNotice}</div>}
          {!challengeToken ? (
            <>
              <label>Email address<input type="email" autoComplete="username" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="name@company.com" required /></label>
              <label>Password<input type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} placeholder="Enter your password" required /></label>
            </>
          ) : challengePurpose === "privileged_enrollment" ? (
            recoveryCodes.length ? (
              <div className="recovery-codes"><ul>{recoveryCodes.map((item) => <li key={item}>{item}</li>)}</ul></div>
            ) : requiredEnrollment ? (
              <>
                <div className="mfa-qr-code" role="img" aria-label="Required authenticator enrollment QR code"><QRCodeSVG value={requiredEnrollment.provisioning_uri} size={220} level="M" includeMargin /></div>
                <div className="secret-value">{requiredEnrollment.secret}</div>
                <label>Six-digit authenticator code<input inputMode="numeric" pattern="[0-9]{6}" maxLength={6} value={code} onChange={(event) => setCode(event.target.value.replace(/\\D/g, ""))} required /></label>
              </>
            ) : <p className="muted">Preparing secure enrollment…</p>
          ) : useRecovery ? (
            <label>Recovery code<input autoComplete="one-time-code" value={recoveryCode} onChange={(event) => setRecoveryCode(event.target.value)} placeholder="Enter one unused recovery code" required /></label>
          ) : (
            <label>Authenticator code<input inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} value={code} onChange={(event) => setCode(event.target.value.replace(/\D/g, ""))} placeholder="000000" required /></label>
          )}
          {error && <div className="error-banner">{error}</div>}
          {!(challengePurpose === "privileged_enrollment" && recoveryCodes.length > 0) && (
            <button className="primary-button full" type="submit" disabled={busy || (challengeToken ? (challengePurpose === "privileged_enrollment" ? code.length !== 6 : (useRecovery ? recoveryCode.length < 12 : code.length !== 6)) : !email || !password)}>
              {busy ? "Verifying…" : challengeToken ? (challengePurpose === "privileged_enrollment" ? "Confirm MFA enrollment" : "Verify and sign in") : "Sign in"} <span>→</span>
            </button>
          )}
          {challengePurpose === "privileged_enrollment" && recoveryCodes.length > 0 && (
            <button className="primary-button full" type="button" onClick={onFinishRequiredMfa}>I saved my recovery codes — continue <span>→</span></button>
          )}
          {!challengeToken && <><button type="button" className="text-button" onClick={() => { setResetMode("request"); setResetNotice(""); setResetError(""); }}>Forgot password?</button><button type="button" className="text-button" onClick={() => { setResetMode("verification-request"); setResetNotice(""); setResetError(""); }}>Resend email verification</button></>}
          {challengeToken && challengePurpose !== "privileged_enrollment" && (
            <div className="mfa-login-actions">
              <button type="button" className="text-button" onClick={() => setUseRecovery((value) => !value)}>{useRecovery ? "Use authenticator code" : "Use a recovery code"}</button>
              <button type="button" className="text-button" onClick={onCancelMfa}>Back to password sign in</button>
            </div>
          )}
          <div className="login-security"><span>⌑</span> Secured with token rotation and multi-factor authentication.</div>
        </form>
        <div className="login-version">SAO Finance · Private platform access</div>
      </div>
    </main>
  );
}

function SecuritySettings({ api, user, onUserUpdate, onLogout }: {
  api: ApiClient;
  user: User;
  onUserUpdate: (user: User) => void;
  onLogout: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [enrollment, setEnrollment] = useState<{ secret: string; provisioning_uri: string; issuer: string } | null>(null);
  const [codes, setCodes] = useState<string[]>([]);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [recoveryCode, setRecoveryCode] = useState("");
  const [useRecovery, setUseRecovery] = useState(false);
  const [sessions, setSessions] = useState<DeviceSession[]>([]);
  const [sessionsBusy, setSessionsBusy] = useState(false);
  const [sessionMessage, setSessionMessage] = useState("");
  const [activity, setActivity] = useState<SecurityActivity[]>([]);
  const [activityBusy, setActivityBusy] = useState(false);

  async function loadSessions() {
    setSessionsBusy(true);
    try {
      setSessions(await api.get<DeviceSession[]>("/auth/sessions"));
      setSessionMessage("");
    } catch (err) {
      setSessionMessage(err instanceof Error ? err.message : "Unable to load sessions");
    } finally {
      setSessionsBusy(false);
    }
  }

  async function loadActivity() {
    setActivityBusy(true);
    try {
      setActivity(await api.get<SecurityActivity[]>("/auth/security/activity"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load security activity");
    } finally {
      setActivityBusy(false);
    }
  }

  useEffect(() => { void loadSessions(); void loadActivity(); }, [api]);

  async function revokeSession(sessionId: string) {
    setSessionsBusy(true); setSessionMessage("");
    try {
      const selected = sessions.find((session) => session.id === sessionId);
      await api.delete<void>(`/auth/sessions/${sessionId}`);
      if (selected?.current) {
        await onLogout();
        return;
      }
      await loadSessions();
      setSessionMessage("The selected session has been revoked.");
    } catch (err) {
      setSessionMessage(err instanceof Error ? err.message : "Unable to revoke session");
    } finally { setSessionsBusy(false); }
  }

  async function revokeOtherSessions() {
    setSessionsBusy(true); setSessionMessage("");
    try {
      const result = await api.delete<{ revoked_count: number }>("/auth/sessions/revoke-others");
      await loadSessions();
      setSessionMessage(`${result.revoked_count} other session(s) revoked. This session remains active.`);
    } catch (err) {
      setSessionMessage(err instanceof Error ? err.message : "Unable to revoke other sessions");
    } finally { setSessionsBusy(false); }
  }

  async function startEnrollment() {
    setBusy(true); setError(""); setMessage("");
    try {
      const result = await api.post<{ secret: string; provisioning_uri: string; issuer: string }>("/auth/mfa/enroll", {});
      setEnrollment(result);
      setMessage("Add this account to an authenticator app, then verify the current code.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to start MFA enrollment");
    } finally { setBusy(false); }
  }

  async function confirmEnrollment(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(""); setMessage("");
    try {
      const result = await api.post<{ enabled: boolean; recovery_codes: string[] }>("/auth/mfa/confirm", { code });
      onUserUpdate({ ...user, mfa_enabled: true });
      setCodes(result.recovery_codes);
      setEnrollment(null); setCode("");
      setMessage("MFA is enabled. Save these recovery codes in a secure location.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to confirm MFA");
    } finally { setBusy(false); }
  }

  async function regenerateCodes(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(""); setMessage("");
    try {
      const result = await api.post<{ recovery_codes: string[] }>("/auth/mfa/recovery-codes", { code });
      setCodes(result.recovery_codes); setCode("");
      setMessage("Recovery codes were rotated. Previously issued codes are no longer valid.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to regenerate recovery codes");
    } finally { setBusy(false); }
  }

  async function disableMfa(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(""); setMessage("");
    try {
      await api.post("/auth/mfa/disable", {
        password,
        ...(useRecovery ? { recovery_code: recoveryCode } : { code }),
      });
      onUserUpdate({ ...user, mfa_enabled: false });
      setCodes([]); setPassword(""); setCode(""); setRecoveryCode("");
      setMessage("MFA has been disabled. Existing refresh sessions were revoked; sign in again.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to disable MFA");
    } finally { setBusy(false); }
  }

  return (
    <section className="panel data-panel security-panel">
      <div className="panel-heading"><div><span className="eyebrow">ACCOUNT PROTECTION</span><h3>Multi-factor authentication</h3></div><span className={user.mfa_enabled ? "healthy-badge" : "status"}>{user.mfa_enabled ? "Enabled" : "Not enabled"}</span></div>
      <div className="security-content">
        <div className="session-management">
          <div className="panel-heading">
            <div><span className="eyebrow">RECENT ACCOUNT EVENTS</span><h4>Security activity</h4></div>
            <button className="secondary-button" type="button" onClick={() => void loadActivity()} disabled={activityBusy}>Refresh</button>
          </div>
          <p className="muted">Recent authentication, password, MFA, and session events recorded for this account.</p>
          {activityBusy && activity.length === 0 ? <div className="loading-line" /> : activity.length === 0 ? <p className="muted">No security activity recorded yet.</p> : (
            <div className="session-list">
              {activity.map((item) => (
                <div className="security-status-row" key={item.id}>
                  <span className="status-symbol">•</span>
                  <div className="session-details">
                    <strong>{item.action.replaceAll(".", " · ").replaceAll("_", " ")}</strong>
                    <span>{new Date(item.created_at).toLocaleString()} · {item.resource_type}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
        <div className="session-management">
          <div className="panel-heading">
            <div><span className="eyebrow">ACTIVE DEVICES</span><h4>Signed-in sessions</h4></div>
            <button className="secondary-button" type="button" onClick={() => void loadSessions()} disabled={sessionsBusy}>Refresh</button>
          </div>
          <p className="muted">Review browsers and devices using your account. Revoking a session blocks its refresh token and invalidates its session-bound access tokens immediately.</p>
          {sessionMessage && <div className="success-banner">{sessionMessage}</div>}
          {sessionsBusy && sessions.length === 0 ? <div className="loading-line" /> : sessions.length === 0 ? <p className="muted">No session records found.</p> : (
            <div className="session-list">
              {sessions.map((session) => (
                <div className="security-status-row" key={session.id}>
                  <span className="status-symbol">{session.active ? "✓" : "○"}</span>
                  <div className="session-details">
                    <strong>{session.user_agent} {session.current ? "· This device" : ""}</strong>
                    <span>{session.ip_address ?? "IP unavailable"} · Signed in {new Date(session.created_at).toLocaleString()}</span>
                    <span>{session.active ? "Active" : session.revoked_at ? `Revoked ${new Date(session.revoked_at).toLocaleString()}` : "Expired"}</span>
                  </div>
                  {session.active && <button className="danger-button" type="button" onClick={() => void revokeSession(session.id)} disabled={sessionsBusy}>{session.current ? "Sign out this device" : "Revoke"}</button>}
                </div>
              ))}
            </div>
          )}
          {sessions.some((session) => session.active && !session.current) && (
            <button className="danger-button" type="button" onClick={() => void revokeOtherSessions()} disabled={sessionsBusy}>Sign out all other devices</button>
          )}
        </div>
        <p className="muted">Use an authenticator app as a second factor when signing in. Recovery codes are single-use and are displayed only when issued.</p>
        {error && <div className="error-banner">{error}</div>}
        {message && <div className="success-banner">{message}</div>}
        {!user.mfa_enabled && !enrollment && (
          <button className="primary-button" type="button" onClick={() => void startEnrollment()} disabled={busy}>{busy ? "Preparing…" : "Enable authenticator MFA"} <span>→</span></button>
        )}
        {enrollment && (
          <form className="security-form" onSubmit={(event) => void confirmEnrollment(event)}>
            <h4>1. Add SAO Finance to your authenticator</h4>
            <p>Scan this QR code with your authenticator app, or enter the setup key manually. Keep both private.</p>
            <div className="mfa-qr-code" role="img" aria-label="Authenticator enrollment QR code">
              <QRCodeSVG value={enrollment.provisioning_uri} size={220} level="M" includeMargin />
            </div>
            <div className="secret-value">{enrollment.secret}</div>
            <label>Provisioning URI<input readOnly value={enrollment.provisioning_uri} onFocus={(event) => event.currentTarget.select()} /></label>
            <h4>2. Verify the authenticator</h4>
            <label>Six-digit code<input inputMode="numeric" pattern="[0-9]{6}" maxLength={6} value={code} onChange={(event) => setCode(event.target.value.replace(/\D/g, ""))} required /></label>
            <button className="primary-button" type="submit" disabled={busy || code.length !== 6}>{busy ? "Verifying…" : "Confirm and enable MFA"} <span>→</span></button>
          </form>
        )}
        {user.mfa_enabled && (
          <>
            <div className="security-status-row"><span className="status-symbol">✓</span><div><strong>Authenticator sign-in is active</strong><span>Password login now requires a second factor. Existing refresh sessions were revoked when MFA was enabled.</span></div></div>
            <form className="security-form" onSubmit={(event) => void regenerateCodes(event)}>
              <h4>Regenerate recovery codes</h4>
              <label>Current authenticator code<input inputMode="numeric" pattern="[0-9]{6}" maxLength={6} value={code} onChange={(event) => setCode(event.target.value.replace(/\D/g, ""))} required /></label>
              <button className="secondary-button" type="submit" disabled={busy || code.length !== 6}>Replace recovery codes</button>
            </form>
            <form className="security-form" onSubmit={(event) => void disableMfa(event)}>
              <h4>Disable MFA</h4>
              <label>Account password<input type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} required /></label>
              {!useRecovery ? (
                <label>Authenticator code<input inputMode="numeric" pattern="[0-9]{6}" maxLength={6} value={code} onChange={(event) => setCode(event.target.value.replace(/\D/g, ""))} required /></label>
              ) : (
                <label>Unused recovery code<input value={recoveryCode} onChange={(event) => setRecoveryCode(event.target.value)} required /></label>
              )}
              <button type="button" className="text-button" onClick={() => setUseRecovery((value) => !value)}>{useRecovery ? "Use authenticator code" : "Use a recovery code"}</button>
              <button className="danger-button" type="submit" disabled={busy || !password || (useRecovery ? recoveryCode.length < 12 : code.length !== 6)}>Disable MFA</button>
            </form>
          </>
        )}
        {codes.length > 0 && (
          <div className="recovery-codes">
            <div><strong>Save your recovery codes now</strong><button type="button" className="text-button" onClick={() => void navigator.clipboard.writeText(codes.join("\n"))}>Copy all</button></div>
            <p>Each code works once. These codes will not be shown again after you leave this screen.</p>
            <ul>{codes.map((item) => <li key={item}>{item}</li>)}</ul>
          </div>
        )}
      </div>
    </section>
  );
}

export default function App() {
  const api = useMemo(() => new ApiClient(apiBase), []);
  const [user, setUser] = useState<User | null>(null);
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [organizationId, setOrganizationId] = useState("");
  const [tab, setTab] = useState<Tab>("overview");
  const [data, setData] = useState<unknown>(null);
  const [loading, setLoading] = useState(false);
  const [authBusy, setAuthBusy] = useState(false);
  const [error, setError] = useState("");
  const [authError, setAuthError] = useState("");
  const [mfaChallengeToken, setMfaChallengeToken] = useState<string | null>(null);
  const [mfaChallengePurpose, setMfaChallengePurpose] = useState<"login" | "privileged_enrollment" | null>(null);
  const [requiredEnrollment, setRequiredEnrollment] = useState<{ secret: string; provisioning_uri: string; issuer: string } | null>(null);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<"cashier" | "branch_manager" | "member">("cashier");
  const [inviteBranchId, setInviteBranchId] = useState("");
  const [inviteToken, setInviteToken] = useState("");
  const [inviteBusy, setInviteBusy] = useState(false);
  const [memberIdToUpdate, setMemberIdToUpdate] = useState("");
  const [memberStatus, setMemberStatus] = useState<"active" | "suspended">("suspended");
  const [memberStatusBusy, setMemberStatusBusy] = useState(false);
  const [partnerName, setPartnerName] = useState("");
  const [partnerCode, setPartnerCode] = useState("");
  const [partnerAdminUserId, setPartnerAdminUserId] = useState("");
  const [partnerBusy, setPartnerBusy] = useState(false);
  const [partnerIdToUpdate, setPartnerIdToUpdate] = useState("");
  const [partnerActive, setPartnerActive] = useState(true);
  const [partnerStatusBusy, setPartnerStatusBusy] = useState(false);
  const [branchName, setBranchName] = useState("");
  const [branchCode, setBranchCode] = useState("");
  const [branchBusy, setBranchBusy] = useState(false);
  const [branchIdToUpdate, setBranchIdToUpdate] = useState("");
  const [branchActive, setBranchActive] = useState(true);
  const [branchStatusBusy, setBranchStatusBusy] = useState(false);
  const [merchantBranchId, setMerchantBranchId] = useState("");
  const [merchantCode, setMerchantCode] = useState("");
  const [merchantName, setMerchantName] = useState("");
  const [merchantCategory, setMerchantCategory] = useState("");
  const [merchantPhone, setMerchantPhone] = useState("");
  const [merchantEmail, setMerchantEmail] = useState("");
  const [merchantBusy, setMerchantBusy] = useState(false);
  const [merchantIdToUpdate, setMerchantIdToUpdate] = useState("");
  const [merchantStatus, setMerchantStatus] = useState<"active" | "suspended">("active");
  const [merchantStatusBusy, setMerchantStatusBusy] = useState(false);
  const [paymentMerchantId, setPaymentMerchantId] = useState("");
  const [paymentAmount, setPaymentAmount] = useState("");
  const [paymentCurrency, setPaymentCurrency] = useState<"MMK" | "THB">("MMK");
  const [paymentMemberId, setPaymentMemberId] = useState("");
  const [paymentBusy, setPaymentBusy] = useState(false);
  const [paymentResult, setPaymentResult] = useState<DataObject | null>(null);

  const organization = organizations.find((item) => item.organization_id === organizationId);

  useEffect(() => {
    if (tab !== "invitations") setInviteToken("");
  }, [tab, organizationId]);

  async function login(email: string, password: string) {
    setAuthBusy(true);
    setAuthError("");
    try {
      const result = await api.post<LoginResponse>("/auth/login", { email, password });
      if (result.mfa_required && result.mfa_challenge_token) {
        setMfaChallengeToken(result.mfa_challenge_token);
        const purpose = result.mfa_challenge_purpose ?? "login";
        setMfaChallengePurpose(purpose);
        if (purpose === "privileged_enrollment") {
          const enrollment = await api.post<{ secret: string; provisioning_uri: string; issuer: string }>(
            "/auth/mfa/required/enroll", { challenge_token: result.mfa_challenge_token },
          );
          setRequiredEnrollment(enrollment);
        }
        return;
      }
      if (!result.access_token || !result.refresh_token) throw new Error("Authentication response is incomplete");
      setMfaChallengeToken(null); setMfaChallengePurpose(null); setRequiredEnrollment(null);
      api.setTokens(result as TokenPair);
      const [profile, orgs] = await Promise.all([
        api.get<User>("/auth/me"),
        api.get<Organization[]>("/organizations/mine"),
      ]);
      setUser(profile);
      setOrganizations(orgs);
      setOrganizationId(orgs[0]?.organization_id ?? "");
      setTab("overview");
    } catch (err) {
      api.clearTokens();
      setAuthError(err instanceof Error ? err.message : "Unable to sign in");
    } finally {
      setAuthBusy(false);
    }
  }

  async function requestPasswordReset(email: string) {
    await api.post<{ message: string }>("/auth/password-reset/request", { email });
  }

  async function completePasswordReset(token: string, password: string) {
    await api.post<{ message: string }>("/auth/password-reset/confirm", {
      token, new_password: password,
    });
  }

  async function requestEmailVerification(email: string) {
    await api.post<{ message: string }>("/auth/email-verification/request", { email });
  }

  async function confirmEmailVerification(token: string) {
    await api.post<{ message: string }>("/auth/email-verification/confirm", { token });
  }

  async function verifyMfa(code: string, recoveryCode?: string) {
    if (!mfaChallengeToken) return;
    setAuthBusy(true); setAuthError("");
    try {
      const tokens = await api.post<TokenPair>("/auth/login/mfa", {
        challenge_token: mfaChallengeToken,
        ...(recoveryCode ? { recovery_code: recoveryCode } : { code }),
      });
      api.setTokens(tokens);
      const [profile, orgs] = await Promise.all([
        api.get<User>("/auth/me"),
        api.get<Organization[]>("/organizations/mine"),
      ]);
      setUser(profile); setOrganizations(orgs);
      setOrganizationId(orgs[0]?.organization_id ?? "");
      setTab("overview"); setMfaChallengeToken(null); setMfaChallengePurpose(null); setRequiredEnrollment(null);
    } catch (err) {
      api.clearTokens();
      setAuthError(err instanceof Error ? err.message : "MFA verification failed");
    } finally { setAuthBusy(false); }
  }

  async function confirmRequiredMfa(code: string): Promise<string[]> {
    if (!mfaChallengeToken) return [];
    setAuthBusy(true); setAuthError("");
    try {
      const result = await api.post<TokenPair & { recovery_codes: string[] }>("/auth/mfa/required/confirm", {
        challenge_token: mfaChallengeToken, code,
      });
      api.setTokens(result);
      return result.recovery_codes;
    } catch (err) {
      api.clearTokens();
      setAuthError(err instanceof Error ? err.message : "Required MFA enrollment failed");
      return [];
    } finally { setAuthBusy(false); }
  }

  async function finishRequiredMfa() {
    setAuthBusy(true); setAuthError("");
    try {
      const [profile, orgs] = await Promise.all([
        api.get<User>("/auth/me"), api.get<Organization[]>("/organizations/mine"),
      ]);
      setUser(profile); setOrganizations(orgs);
      setOrganizationId(orgs[0]?.organization_id ?? ""); setTab("overview");
      setMfaChallengeToken(null); setMfaChallengePurpose(null); setRequiredEnrollment(null);
    } catch (err) {
      api.clearTokens();
      setAuthError(err instanceof Error ? err.message : "Unable to finish MFA enrollment");
    } finally { setAuthBusy(false); }
  }

  function cancelMfa() {
    api.clearTokens(); setMfaChallengeToken(null); setMfaChallengePurpose(null);
    setRequiredEnrollment(null); setAuthError("");
  }

  async function createPayment(event: FormEvent) {
    event.preventDefault();
    if (!organizationId || !paymentMerchantId || !paymentAmount) return;
    const branchId = String((data as DataObject | null)?.branch_id ?? "");
    if (!branchId) return;
    const amount = Number(paymentAmount);
    if (!Number.isSafeInteger(amount) || amount <= 0) {
      setError("Enter a valid amount in currency minor units.");
      return;
    }
    setPaymentBusy(true);
    setPaymentResult(null);
    setError("");
    try {
      const intent = await api.post<DataObject>(
        "/organizations/" + organizationId + "/branches/" + branchId + "/payment-intents",
        {
          merchant_id: paymentMerchantId,
          member_id: paymentMemberId || null,
          amount_minor: amount,
          currency: paymentCurrency,
          idempotency_key: crypto.randomUUID().replaceAll("-", ""),
        },
      );
      const attempt = await api.post<DataObject>(
        "/organizations/" + organizationId + "/payment-intents/" + String(intent.id) + "/attempts",
        { provider: "mock", idempotency_key: crypto.randomUUID().replaceAll("-", "") },
      );
      setPaymentResult({ intent, attempt });
      setPaymentAmount("");
      const [payment_intents, merchants] = await Promise.all([
        api.get("/organizations/" + organizationId + "/branches/" + branchId + "/payment-intents"),
        api.get("/organizations/" + organizationId + "/branches/" + branchId + "/merchants"),
      ]);
      setData({ payment_intents, merchants, branch_id: branchId });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to create POS payment");
    } finally {
      setPaymentBusy(false);
    }
  }

  async function updateMerchantStatus(event: FormEvent) {
    event.preventDefault();
    if (!organizationId || !merchantIdToUpdate) return;
    setMerchantStatusBusy(true);
    setError("");
    try {
      await api.request("/organizations/" + organizationId + "/merchants/" + merchantIdToUpdate + "/status", {
        method: "PATCH", body: JSON.stringify({ status: merchantStatus }),
      });
      const [merchants, branches] = await Promise.all([
        api.get("/organizations/" + organizationId + "/merchants"),
        api.get("/organizations/" + organizationId + "/branches"),
      ]);
      setData({ merchants, branches });
      setMerchantIdToUpdate("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update merchant status");
    } finally {
      setMerchantStatusBusy(false);
    }
  }

  async function createMerchant(event: FormEvent) {
    event.preventDefault();
    if (!organizationId) return;
    setMerchantBusy(true);
    setError("");
    try {
      const payload: DataObject = {
        branch_id: merchantBranchId,
        merchant_code: merchantCode,
        display_name: merchantName,
        category: merchantCategory || null,
        contact_phone: merchantPhone || null,
        contact_email: merchantEmail || null,
      };
      const [merchants, branches] = await Promise.all([
        api.post("/organizations/" + organizationId + "/merchants", payload),
        api.get("/organizations/" + organizationId + "/branches"),
      ]);
      setData({ merchants, branches });
      setMerchantCode("");
      setMerchantName("");
      setMerchantCategory("");
      setMerchantPhone("");
      setMerchantEmail("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to create merchant");
    } finally {
      setMerchantBusy(false);
    }
  }

  async function updatePartnerStatus(event: FormEvent) {
    event.preventDefault();
    if (!partnerIdToUpdate) return;
    setPartnerStatusBusy(true);
    setError("");
    try {
      await api.request("/organizations/partners/" + partnerIdToUpdate + "/status", {
        method: "PATCH",
        body: JSON.stringify({ is_active: partnerActive }),
      });
      setData(await api.get("/organizations/partners"));
      setPartnerIdToUpdate("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update partner status");
    } finally {
      setPartnerStatusBusy(false);
    }
  }

  async function createBranch(event: FormEvent) {
    event.preventDefault();
    if (!organizationId) return;
    setBranchBusy(true);
    setError("");
    try {
      await api.post("/organizations/" + organizationId + "/branches", { name: branchName, code: branchCode });
      setBranchName("");
      setBranchCode("");
      setData(await api.get("/organizations/" + organizationId + "/branches"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to create branch");
    } finally {
      setBranchBusy(false);
    }
  }

  async function updateBranchStatus(event: FormEvent) {
    event.preventDefault();
    if (!organizationId || !branchIdToUpdate) return;
    setBranchStatusBusy(true);
    setError("");
    try {
      await api.request("/organizations/" + organizationId + "/branches/" + branchIdToUpdate + "/status", {
        method: "PATCH",
        body: JSON.stringify({ is_active: branchActive }),
      });
      setData(await api.get("/organizations/" + organizationId + "/branches"));
      setBranchIdToUpdate("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update branch status");
    } finally {
      setBranchStatusBusy(false);
    }
  }

  async function createPartner(event: FormEvent) {
    event.preventDefault();
    if (!organizationId) return;
    setPartnerBusy(true);
    setError("");
    try {
      await api.post("/organizations/partners", {
        parent_id: organizationId,
        name: partnerName,
        code: partnerCode,
        initial_admin_user_id: partnerAdminUserId,
      });
      setPartnerName("");
      setPartnerCode("");
      setPartnerAdminUserId("");
      setData(await api.get("/organizations/partners"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to create partner");
    } finally {
      setPartnerBusy(false);
    }
  }

  async function updateMemberStatus(event: FormEvent) {
    event.preventDefault();
    if (!organizationId || !memberIdToUpdate) return;
    setMemberStatusBusy(true);
    setError("");
    try {
      await api.request("/organizations/" + organizationId + "/members/" + memberIdToUpdate + "/status", {
        method: "PATCH",
        body: JSON.stringify({ status: memberStatus }),
      });
      setData(await api.get("/organizations/" + organizationId + "/members"));
      setMemberIdToUpdate("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update member status");
    } finally {
      setMemberStatusBusy(false);
    }
  }

  async function createInvitation(event: FormEvent) {
    event.preventDefault();
    if (!organizationId) return;
    setInviteBusy(true);
    setInviteToken("");
    setError("");
    try {
      const payload: DataObject = { email: inviteEmail, role: inviteRole };
      if (inviteRole !== "member") payload.branch_id = inviteBranchId;
      const created = await api.post<{ invitation_token: string }>(
        "/organizations/" + organizationId + "/invitations", payload,
      );
      setInviteToken(created.invitation_token);
      setInviteEmail("");
      const [invitations, branches] = await Promise.all([
        api.get("/organizations/" + organizationId + "/invitations"),
        api.get("/organizations/" + organizationId + "/branches"),
      ]);
      setData({ invitations, branches });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to create invitation");
    } finally {
      setInviteBusy(false);
    }
  }

  async function logout() {
    try {
      const refreshToken = api.getRefreshToken();
      if (refreshToken) await api.post("/auth/logout", { refresh_token: refreshToken });
    } catch {
      // Clear the local session even if the server is unavailable.
    }
    api.clearTokens();
    setUser(null);
    setOrganizations([]);
    setOrganizationId("");
    setData(null);
  }

  useEffect(() => {
    if (!user || !organizationId) {
      setData(null);
      return;
    }
    let cancelled = false;
    async function load() {
      setLoading(true);
      setError("");
      try {
        const root = `/organizations/${organizationId}`;
        let result: unknown;
        if (tab === "partners") {
          result = organization?.type === "holding"
            ? await api.get("/organizations/partners")
            : await api.get(`${root}/branches`);
        } else if (tab === "members") {
          result = await api.get(`${root}/members`);
        } else if (tab === "invitations") {
          const [invitations, branches] = await Promise.all([
            api.get(`${root}/invitations`),
            api.get(`${root}/branches`),
          ]);
          result = { invitations, branches };
        } else if (tab === "merchants") {
          const [merchants, branches] = await Promise.all([
            api.get(`${root}/merchants`),
            api.get(`${root}/branches`),
          ]);
          result = { merchants, branches };
        } else if (tab === "providers") {
          result = await api.get("/providers/capabilities");
        } else if (tab === "settlements") {
          result = await api.get(`${root}/settlements/batches`);
        } else if (tab === "ledger") {
          const [accounts, entries] = await Promise.all([
            api.get(`${root}/ledger/accounts`),
            api.get(`${root}/ledger/journal-entries`),
          ]);
          result = { accounts, journal_entries: entries };
        } else if (tab === "commercial") {
          const [plans, rules, subscription] = await Promise.allSettled([
            api.get(`${root}/commercial/plans`),
            api.get(`${root}/commercial/commission-rules`),
            api.get(`${root}/commercial/subscription`),
          ]);
          result = {
            plans: plans.status === "fulfilled" ? plans.value : [],
            commission_rules: rules.status === "fulfilled" ? rules.value : [],
            subscription: subscription.status === "fulfilled" ? subscription.value : { detail: "No active subscription" },
          };
        } else if (tab === "loyalty") {
          const [programs, profile] = await Promise.allSettled([
            api.get(`${root}/loyalty/programs`),
            api.get(`${root}/loyalty/me`),
          ]);
          result = {
            programs: programs.status === "fulfilled" ? programs.value : [],
            member_profile: profile.status === "fulfilled" ? profile.value : { detail: "Member profile not available for this account" },
          };
        } else if (tab === "payments") {
          let branchId = organization?.branch_id ?? "";
          if (!branchId) {
            const branches = await api.get<{ id: string; name: string; code: string }[]>(`${root}/branches`);
            branchId = branches[0]?.id ?? "";
          }
          if (branchId) {
            const [payment_intents, merchants] = await Promise.all([
              api.get(`${root}/branches/${branchId}/payment-intents`),
              api.get(`${root}/branches/${branchId}/merchants`),
            ]);
            result = { payment_intents, merchants, branch_id: branchId };
          } else {
            result = { detail: "No accessible branch is assigned to this account." };
          }
        } else if (tab === "overview") {
          if (organization?.type === "holding") {
            const partners = await api.get("/organizations/partners");
            result = { partners };
          } else {
            const [members, merchants, settlements, branches] = await Promise.allSettled([
              api.get(`${root}/members`),
              api.get(`${root}/merchants`),
              api.get(`${root}/settlements/batches`),
              api.get(`${root}/branches`),
            ]);
            result = {
              members: members.status === "fulfilled" ? members.value : [],
              merchants: merchants.status === "fulfilled" ? merchants.value : [],
              settlements: settlements.status === "fulfilled" ? settlements.value : [],
              branches: branches.status === "fulfilled" ? branches.value : [],
            };
          }
        }
        if (!cancelled) setData(result ?? null);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Unable to load this module");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => { cancelled = true; };
  }, [api, user, organizationId, tab, organization?.type, organization?.branch_id]);

  if (!user) return <Login
    onLogin={(email, password) => void login(email, password)}
    onVerifyMfa={(code, recoveryCode) => void verifyMfa(code, recoveryCode)}
    onConfirmRequiredMfa={confirmRequiredMfa}
    onFinishRequiredMfa={() => void finishRequiredMfa()}
    onCancelMfa={cancelMfa}
    onRequestPasswordReset={requestPasswordReset}
    onCompletePasswordReset={completePasswordReset}
    onRequestEmailVerification={requestEmailVerification}
    onConfirmEmailVerification={confirmEmailVerification}
    challengeToken={mfaChallengeToken}
    challengePurpose={mfaChallengePurpose}
    requiredEnrollment={requiredEnrollment}
    error={authError}
    busy={authBusy}
  />;

  const isHolding = organization?.type === "holding";
  const overviewData = (data ?? {}) as DataObject;
  const metrics = isHolding
    ? [{ label: "Partner organizations", value: Array.isArray(overviewData.partners) ? overviewData.partners.length : 0, note: "Connected tenants", icon: "◇" }]
    : [
        { label: "Members", value: Array.isArray(overviewData.members) ? overviewData.members.length : 0, note: "Registered profiles", icon: "◎" },
        { label: "Merchants", value: Array.isArray(overviewData.merchants) ? overviewData.merchants.length : 0, note: "Onboarded businesses", icon: "▦" },
        { label: "Branches", value: Array.isArray(overviewData.branches) ? overviewData.branches.length : 0, note: "Operating locations", icon: "⌖" },
        { label: "Settlement batches", value: Array.isArray(overviewData.settlements) ? overviewData.settlements.length : 0, note: "Provider reconciliation", icon: "⇄" },
      ];

  const activeItem = navigation.find((item) => item.id === tab);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <div className="brand-mark">S</div>
          <div><strong>SAO Finance</strong><span>FINANCIAL NETWORK</span></div>
        </div>
        <div className="workspace-label">WORKSPACE</div>
        <div className="org-mini">
          <div className="org-avatar">{organization?.name?.slice(0, 1) ?? "S"}</div>
          <div className="org-mini-copy"><strong>{organization?.name ?? "Select organization"}</strong><span>{titleCase(organization?.role ?? "no role")}</span></div>
          <span className="chevron">⌄</span>
        </div>
        {["Workspace", "Network", "Operations", "Finance", "Engagement", "Account"].map((group) => (
          <div className="nav-group" key={group}>
            <div className="nav-group-label">{group}</div>
            {navigation.filter((item) => item.group === group).map((item) => (
              <button key={item.id} className={`nav-item ${tab === item.id ? "active" : ""}`} onClick={() => setTab(item.id)}>
                <span className="nav-icon">{item.icon}</span><span>{item.label}</span>
                {tab === item.id && <span className="nav-active-mark" />}
              </button>
            ))}
          </div>
        ))}
        <div className="sidebar-bottom">
          <div className="secure-card"><span className="secure-icon">⌑</span><div><strong>Secure workspace</strong><span>Tenant isolation enabled</span></div><span className="secure-check">✓</span></div>
          <button className="profile-button" onClick={() => void logout()}>
            <div className="user-avatar">{user.full_name.slice(0, 1).toUpperCase()}</div>
            <div className="profile-copy"><strong>{user.full_name}</strong><span>{user.email}</span></div>
            <span className="logout-icon">↗</span>
          </button>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumbs"><span>SAO Finance</span><b>/</b><strong>{activeItem?.label ?? "Overview"}</strong></div>
          <div className="topbar-actions">
            <div className="environment-pill"><span className="live-dot" /> Platform workspace</div>
            <label className="org-select-label"><span>Organization</span>
              <select value={organizationId} onChange={(event) => setOrganizationId(event.target.value)}>
                {organizations.map((org) => <option key={org.organization_id} value={org.organization_id}>{org.name} · {org.role.replaceAll("_", " ")}</option>)}
              </select>
            </label>
            <button className="icon-button" title="Sign out" onClick={() => void logout()}>↗</button>
          </div>
        </header>

        <div className="page-content">
          <div className="page-heading">
            <div>
              <span className="eyebrow">{organization?.code ?? "SAO FINANCE"}</span>
              <h1>{tab === "overview" ? "Good day, " + user.full_name.split(" ")[0] : activeItem?.label}</h1>
              <p>{tab === "overview" ? "Here is the latest view of your financial network." : `Manage and review ${activeItem?.label.toLowerCase()} for this organization.`}</p>
            </div>
            <div className="heading-actions"><span className="date-chip">◷ Live workspace</span></div>
          </div>

          {error && <div className="error-banner page-error">{error}</div>}
          {tab === "overview" ? (
            <>
              <div className="metrics-grid">
                {metrics.map((metric) => (
                  <div className="metric-card" key={metric.label}>
                    <div className="metric-top"><span>{metric.label}</span><span className="metric-icon">{metric.icon}</span></div>
                    <div className="metric-value">{loading ? "—" : metric.value.toLocaleString()}</div>
                    <div className="metric-note"><span className="metric-dot" />{metric.note}</div>
                  </div>
                ))}
              </div>
              <div className="overview-grid">
                <section className="panel wide-panel">
                  <div className="panel-heading"><div><span className="eyebrow">NETWORK ACTIVITY</span><h3>{isHolding ? "Partner organizations" : "Recent settlements"}</h3></div><button className="text-button" onClick={() => setTab(isHolding ? "partners" : "settlements")}>View all →</button></div>
                  {loading ? <div className="loading-line" /> : isHolding
                    ? <DataTable rows={(Array.isArray(overviewData.partners) ? overviewData.partners : []) as DataObject[]} />
                    : <DataTable rows={(Array.isArray(overviewData.settlements) ? overviewData.settlements : []) as DataObject[]} />}
                </section>
                <section className="panel status-panel">
                  <div className="panel-heading"><div><span className="eyebrow">PLATFORM STATUS</span><h3>Control environment</h3></div><span className="healthy-badge">Operational</span></div>
                  <div className="status-row"><span className="status-symbol">✓</span><div><strong>Tenant authorization</strong><span>Organization and branch scope checks enabled</span></div></div>
                  <div className="status-row"><span className="status-symbol">✓</span><div><strong>Accounting integrity</strong><span>Immutable, balanced journal entries</span></div></div>
                  <div className="status-row"><span className="status-symbol">✓</span><div><strong>Provider security</strong><span>Signed webhook verification enabled</span></div></div>
                  <div className="status-footnote">Provider live processing depends on approved credentials and integration specifications.</div>
                </section>
              </div>
            </>
          ) : tab === "security" ? (
            <SecuritySettings api={api} user={user} onUserUpdate={setUser} onLogout={logout} />
          ) : (
            <section className="panel data-panel">
              <div className="panel-heading"><div><span className="eyebrow">{activeItem?.group.toUpperCase()}</span><h3>{activeItem?.label} directory</h3></div><span className="record-count">{loading ? "Loading…" : Array.isArray(data) ? `${data.length} records` : "Live data"}</span></div>
              {tab === "payments" && (organization?.role === "cashier" || organization?.role === "branch_manager") && (
                <form className="invite-form" onSubmit={(event) => void createPayment(event)}>
                  <div className="invite-form-heading">
                    <div><span className="eyebrow">POINT OF SALE</span><strong>Create payment request</strong><span>Development uses the mock provider only. No live funds move through this sandbox flow.</span></div>
                  </div>
                  <div className="invite-fields payment-fields">
                    <label>Active merchant<select value={paymentMerchantId} onChange={(event) => setPaymentMerchantId(event.target.value)} required><option value="">Select merchant</option>{(((data as DataObject | null)?.merchants as DataObject[] | undefined) ?? []).map((merchant) => <option key={String(merchant.id)} value={String(merchant.id)}>{String(merchant.display_name)} · {String(merchant.merchant_code)}</option>)}</select></label>
                    <label>Amount in minor units<input type="number" min="1" step="1" value={paymentAmount} onChange={(event) => setPaymentAmount(event.target.value)} placeholder="e.g. 25000" required /></label>
                    <label>Currency<select value={paymentCurrency} onChange={(event) => setPaymentCurrency(event.target.value as "MMK" | "THB")}><option value="MMK">MMK</option><option value="THB">THB (satang)</option></select></label>
                    <label>Member ID (optional)<input value={paymentMemberId} onChange={(event) => setPaymentMemberId(event.target.value)} placeholder="Member UUID" /></label>
                    <button className="primary-button invite-submit" type="submit" disabled={paymentBusy || !(((data as DataObject | null)?.merchants as DataObject[] | undefined) ?? []).length}>{paymentBusy ? "Creating…" : "Create mock payment"} <span>→</span></button>
                  </div>
                  <div className="form-hint">MMK amounts use kyat units. THB amounts use satang (100 satang = 1 baht). A mock QR payload is not a real payment QR.</div>
                  {paymentResult && <div className="invite-token"><div><strong>Mock payment request created</strong><span>Intent {String((paymentResult.intent as DataObject).id)} · {String((paymentResult.intent as DataObject).amount_minor)} {String((paymentResult.intent as DataObject).currency)}</span><code>{String((paymentResult.attempt as DataObject).qr_payload ?? "No QR payload returned")}</code></div></div>}
                </form>
              )}
              {tab === "merchants" && organization?.role === "partner_admin" && (
                <form className="invite-form" onSubmit={(event) => void createMerchant(event)}>
                  <div className="invite-form-heading">
                    <div><span className="eyebrow">MERCHANT ONBOARDING</span><strong>Register a merchant</strong><span>Partner administrators can attach a merchant to an active branch.</span></div>
                  </div>
                  <div className="invite-fields">
                    <label>Branch<select value={merchantBranchId} onChange={(event) => setMerchantBranchId(event.target.value)} required><option value="">Select branch</option>{(((data as DataObject | null)?.branches as DataObject[] | undefined) ?? []).map((branch) => <option key={String(branch.id)} value={String(branch.id)}>{String(branch.name)} · {String(branch.code)}</option>)}</select></label>
                    <label>Merchant code<input value={merchantCode} onChange={(event) => setMerchantCode(event.target.value.toUpperCase())} placeholder="SHOP_001" pattern="[A-Za-z0-9_-]{2,40}" required /></label>
                    <label>Display name<input value={merchantName} onChange={(event) => setMerchantName(event.target.value)} placeholder="Merchant name" minLength={2} required /></label>
                    <label>Category<input value={merchantCategory} onChange={(event) => setMerchantCategory(event.target.value)} placeholder="Retail, grocery…" /></label>
                    <label>Contact phone<input value={merchantPhone} onChange={(event) => setMerchantPhone(event.target.value)} placeholder="+95…" /></label>
                    <label>Contact email<input type="email" value={merchantEmail} onChange={(event) => setMerchantEmail(event.target.value)} placeholder="merchant@example.com" /></label>
                    <button className="primary-button invite-submit" type="submit" disabled={merchantBusy}>{merchantBusy ? "Creating…" : "Register merchant"} <span>→</span></button>
                  </div>
                </form>
              )}
              {tab === "merchants" && organization?.role === "partner_admin" && (
                <form className="invite-form status-action-form" onSubmit={(event) => void updateMerchantStatus(event)}>
                  <div className="invite-form-heading"><div><span className="eyebrow">MERCHANT APPROVAL</span><strong>Activate or suspend merchant</strong><span>Copy the merchant ID from the directory below. Only active merchants can receive POS payment intents.</span></div></div>
                  <div className="invite-fields">
                    <label>Merchant ID<input value={merchantIdToUpdate} onChange={(event) => setMerchantIdToUpdate(event.target.value)} placeholder="Merchant UUID" required /></label>
                    <label>New status<select value={merchantStatus} onChange={(event) => setMerchantStatus(event.target.value as "active" | "suspended")}><option value="active">Active</option><option value="suspended">Suspended</option></select></label>
                    <button className="primary-button invite-submit" type="submit" disabled={merchantStatusBusy}>{merchantStatusBusy ? "Updating…" : "Update status"} <span>→</span></button>
                  </div>
                </form>
              )}
              {tab === "members" && organization?.type === "partner" && organization?.role === "partner_admin" && (
                <form className="invite-form status-action-form" onSubmit={(event) => void updateMemberStatus(event)}>
                  <div className="invite-form-heading"><div><span className="eyebrow">MEMBER LIFECYCLE</span><strong>Activate or suspend member</strong><span>Suspension also disables the member's organization-level access. Member records remain available for audit and reactivation.</span></div></div>
                  <div className="invite-fields">
                    <label>Member ID<input value={memberIdToUpdate} onChange={(event) => setMemberIdToUpdate(event.target.value)} placeholder="Member UUID" required /></label>
                    <label>New status<select value={memberStatus} onChange={(event) => setMemberStatus(event.target.value as "active" | "suspended")}><option value="active">Active</option><option value="suspended">Suspended</option></select></label>
                    <button className="primary-button invite-submit" type="submit" disabled={memberStatusBusy}>{memberStatusBusy ? "Updating…" : "Update member status"} <span>→</span></button>
                  </div>
                </form>
              )}
              {tab === "partners" && organization?.type === "partner" && organization?.role === "partner_admin" && (
                <>
                  <form className="invite-form" onSubmit={(event) => void createBranch(event)}>
                    <div className="invite-form-heading"><div><span className="eyebrow">BRANCH OPERATIONS</span><strong>Create branch</strong><span>Register a branch under this partner organization.</span></div></div>
                    <div className="invite-fields">
                      <label>Branch name<input value={branchName} onChange={(event) => setBranchName(event.target.value)} placeholder="Branch name" minLength={2} required /></label>
                      <label>Branch code<input value={branchCode} onChange={(event) => setBranchCode(event.target.value.toUpperCase())} placeholder="BRANCH_001" pattern="[A-Za-z0-9_-]{2,50}" required /></label>
                      <button className="primary-button invite-submit" type="submit" disabled={branchBusy}>{branchBusy ? "Creating…" : "Create branch"} <span>→</span></button>
                    </div>
                  </form>
                  <form className="invite-form status-action-form" onSubmit={(event) => void updateBranchStatus(event)}>
                    <div className="invite-form-heading"><div><span className="eyebrow">BRANCH LIFECYCLE</span><strong>Activate or deactivate branch</strong><span>Inactive branches remain visible for reactivation.</span></div></div>
                    <div className="invite-fields">
                      <label>Branch ID<input value={branchIdToUpdate} onChange={(event) => setBranchIdToUpdate(event.target.value)} placeholder="Branch UUID" required /></label>
                      <label>New status<select value={branchActive ? "active" : "inactive"} onChange={(event) => setBranchActive(event.target.value === "active")}><option value="active">Active</option><option value="inactive">Inactive</option></select></label>
                      <button className="primary-button invite-submit" type="submit" disabled={branchStatusBusy}>{branchStatusBusy ? "Updating…" : "Update branch status"} <span>→</span></button>
                    </div>
                  </form>
                </>
              )}
              {tab === "partners" && organization?.type === "holding" && organization?.role === "super_admin" && (
                <form className="invite-form status-action-form" onSubmit={(event) => void updatePartnerStatus(event)}>
                  <div className="invite-form-heading"><div><span className="eyebrow">PARTNER LIFECYCLE</span><strong>Activate or suspend partner</strong><span>Suspended partners remain in the directory for review and reactivation. Their existing tenant data is retained.</span></div></div>
                  <div className="invite-fields">
                    <label>Partner ID<input value={partnerIdToUpdate} onChange={(event) => setPartnerIdToUpdate(event.target.value)} placeholder="Partner UUID" required /></label>
                    <label>New status<select value={partnerActive ? "active" : "inactive"} onChange={(event) => setPartnerActive(event.target.value === "active")}><option value="active">Active</option><option value="inactive">Suspended</option></select></label>
                    <button className="primary-button invite-submit" type="submit" disabled={partnerStatusBusy}>{partnerStatusBusy ? "Updating…" : "Update partner status"} <span>→</span></button>
                  </div>
                </form>
              )}
              {tab === "partners" && organization?.type === "holding" && organization?.role === "super_admin" && (
                <form className="invite-form" onSubmit={(event) => void createPartner(event)}>
                  <div className="invite-form-heading">
                    <div><span className="eyebrow">PARTNER ONBOARDING</span><strong>Create partner organization</strong><span>The initial partner administrator must already have a registered SAO Finance account.</span></div>
                  </div>
                  <div className="invite-fields partner-fields">
                    <label>Partner name<input value={partnerName} onChange={(event) => setPartnerName(event.target.value)} placeholder="Partner company name" minLength={2} required /></label>
                    <label>Partner code<input value={partnerCode} onChange={(event) => setPartnerCode(event.target.value.toUpperCase())} placeholder="PARTNER_001" pattern="[A-Za-z0-9_-]{2,50}" required /></label>
                    <label>Initial admin user ID<input value={partnerAdminUserId} onChange={(event) => setPartnerAdminUserId(event.target.value)} placeholder="Registered user UUID" required /></label>
                    <button className="primary-button invite-submit" type="submit" disabled={partnerBusy}>{partnerBusy ? "Creating…" : "Create partner"} <span>→</span></button>
                  </div>
                </form>
              )}
              {tab === "invitations" && organization?.role === "partner_admin" && (
                <form className="invite-form" onSubmit={(event) => void createInvitation(event)}>
                  <div className="invite-form-heading">
                    <div><span className="eyebrow">TEAM ACCESS</span><strong>Invite a person</strong><span>Partner admins can invite branch managers, cashiers and members.</span></div>
                  </div>
                  <div className="invite-fields">
                    <label>Email address<input type="email" value={inviteEmail} onChange={(event) => setInviteEmail(event.target.value)} placeholder="person@company.com" required /></label>
                    <label>Role<select value={inviteRole} onChange={(event) => setInviteRole(event.target.value as "cashier" | "branch_manager" | "member")}><option value="cashier">Cashier</option><option value="branch_manager">Branch manager</option><option value="member">Member</option></select></label>
                    {inviteRole !== "member" && <label>Branch<select value={inviteBranchId} onChange={(event) => setInviteBranchId(event.target.value)} required><option value="">Select branch</option>{(((data as DataObject | null)?.branches as DataObject[] | undefined) ?? []).map((branch) => <option key={String(branch.id)} value={String(branch.id)}>{String(branch.name)} · {String(branch.code)}</option>)}</select></label>}
                    <button className="primary-button invite-submit" type="submit" disabled={inviteBusy}>{inviteBusy ? "Creating…" : "Create invitation"} <span>→</span></button>
                  </div>
                  {inviteToken && <div className="invite-token"><div><strong>One-time invitation token</strong><span>Send this securely to the invited person. It is shown only once.</span><code>{inviteToken}</code></div><button type="button" onClick={() => void navigator.clipboard.writeText(inviteToken)}>Copy token</button></div>}
                </form>
              )}
              {loading ? <div className="loading-state"><div className="spinner" />Loading organization data…</div> : data === null ? <div className="empty-state"><strong>Select an organization</strong></div> : <DataView data={data} />}
            </section>
          )}
          <footer className="page-footer"><span>SAO Finance · Platform v1.0</span><span>MMK and THB ledgers remain separate · No implicit FX</span></footer>
        </div>
      </main>
    </div>
  );
}
