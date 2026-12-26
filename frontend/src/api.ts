export type TokenPair = {
  access_token: string;
  refresh_token: string;
  token_type: string;
};

export class ApiClient {
  private accessToken: string | null = null;
  private refreshToken: string | null = null;
  private readonly baseUrl: string;

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl.replace(/\/$/, "");
  }

  setTokens(tokens: TokenPair | null) {
    this.accessToken = tokens?.access_token ?? null;
    this.refreshToken = tokens?.refresh_token ?? null;
  }

  getRefreshToken() { return this.refreshToken; }

  clearTokens() {
    this.setTokens(null);
  }

  private async refresh(): Promise<boolean> {
    if (!this.refreshToken) return false;
    const response = await fetch(`${this.baseUrl}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: this.refreshToken }),
    });
    if (!response.ok) {
      this.clearTokens();
      return false;
    }
    this.setTokens((await response.json()) as TokenPair);
    return true;
  }

  async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const execute = () => {
      const headers = new Headers(init.headers);
      if (init.body && !headers.has("Content-Type")) {
        headers.set("Content-Type", "application/json");
      }
      if (this.accessToken) headers.set("Authorization", `Bearer ${this.accessToken}`);
      return fetch(`${this.baseUrl}${path}`, { ...init, headers });
    };

    let response = await execute();
    if (response.status === 401 && !path.startsWith("/auth/")) {
      const refreshed = await this.refresh();
      if (refreshed) response = await execute();
    }

    if (!response.ok) {
      let message = `Request failed (${response.status})`;
      try {
        const payload = (await response.json()) as { detail?: string | { message?: string } };
        if (typeof payload.detail === "string") message = payload.detail;
        else if (payload.detail && typeof payload.detail.message === "string") message = payload.detail.message;
      } catch {
        // Keep the HTTP status message when the response has no JSON body.
      }
      throw new Error(message);
    }
    if (response.status === 204) return undefined as T;
    return (await response.json()) as T;
  }

  get<T>(path: string) {
    return this.request<T>(path);
  }

  post<T>(path: string, body: unknown) {
    return this.request<T>(path, { method: "POST", body: JSON.stringify(body) });
  }

  delete<T>(path: string) {
    return this.request<T>(path, { method: "DELETE" });
  }
}
