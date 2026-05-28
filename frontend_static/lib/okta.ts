// lib/okta.ts
/**
 * Client-side Okta authentication for static S3 deployment.
 * 
 * This replaces NextAuth for static export mode. It handles:
 * 1. OAuth PKCE flow initiation
 * 2. Authorization code exchange
 * 3. Token management
 * 
 * IMPORTANT: This is a PUBLIC OAuth client (no client_secret).
 * You must configure your Okta application as a "Single Page Application (SPA)"
 * and enable PKCE.
 * 
 * Required environment variables (set at build time):
 * - NEXT_PUBLIC_OKTA_ISSUER: Your Okta issuer URL (e.g., https://your-domain.okta.com)
 * - NEXT_PUBLIC_OKTA_CLIENT_ID: Your Okta SPA application client ID
 * - NEXT_PUBLIC_OKTA_REDIRECT_URI: OAuth callback URL (e.g., https://your-app.com/callback/)
 */

// =============================================================================
// CONFIGURATION
// =============================================================================

const OKTA_ISSUER = process.env.NEXT_PUBLIC_OKTA_ISSUER || "";
const OKTA_CLIENT_ID = process.env.NEXT_PUBLIC_OKTA_CLIENT_ID || "";
const OKTA_REDIRECT_URI = process.env.NEXT_PUBLIC_OKTA_REDIRECT_URI || 
  (typeof window !== "undefined" ? `${window.location.origin}/callback/` : "");

// Okta endpoints (derived from issuer)
const getOktaEndpoints = () => {
  const issuer = OKTA_ISSUER.replace(/\/$/, ""); // Remove trailing slash
  return {
    authorization: `${issuer}/v1/authorize`,
    token: `${issuer}/v1/token`,
    userinfo: `${issuer}/v1/userinfo`,
    logout: `${issuer}/v1/logout`,
  };
};

// =============================================================================
// PKCE UTILITIES
// =============================================================================

/**
 * Generate a random string for PKCE code verifier
 */
function generateCodeVerifier(): string {
  const array = new Uint8Array(32);
  crypto.getRandomValues(array);
  return base64UrlEncode(array);
}

/**
 * Generate code challenge from verifier using SHA-256
 */
async function generateCodeChallenge(verifier: string): Promise<string> {
  const encoder = new TextEncoder();
  const data = encoder.encode(verifier);
  const hash = await crypto.subtle.digest("SHA-256", data);
  return base64UrlEncode(new Uint8Array(hash));
}

/**
 * Base64 URL encode (RFC 4648)
 */
function base64UrlEncode(buffer: Uint8Array): string {
  let binary = "";
  for (let i = 0; i < buffer.length; i++) {
    binary += String.fromCharCode(buffer[i]);
  }
  return btoa(binary)
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");
}

/**
 * Generate a random state parameter for CSRF protection
 */
function generateState(): string {
  const array = new Uint8Array(16);
  crypto.getRandomValues(array);
  return base64UrlEncode(array);
}

// =============================================================================
// STORAGE KEYS
// =============================================================================

const STORAGE_KEYS = {
  CODE_VERIFIER: "okta_code_verifier",
  STATE: "okta_state",
  NONCE: "okta_nonce",
} as const;

// =============================================================================
// OKTA CLIENT
// =============================================================================

export interface OktaTokens {
  access_token: string;
  id_token: string;
  token_type: string;
  expires_in: number;
  scope: string;
}

export interface OktaUserInfo {
  sub: string;
  email: string;
  email_verified?: boolean;
  name?: string;
  given_name?: string;
  family_name?: string;
}

export const oktaClient = {
  /**
   * Check if Okta is configured
   */
  isConfigured(): boolean {
    return !!(OKTA_ISSUER && OKTA_CLIENT_ID);
  },

  /**
   * Get the current configuration (for debugging)
   */
  getConfig() {
    return {
      issuer: OKTA_ISSUER,
      clientId: OKTA_CLIENT_ID,
      redirectUri: OKTA_REDIRECT_URI,
      endpoints: getOktaEndpoints(),
    };
  },

  /**
   * Initiate the OAuth PKCE login flow
   * Redirects the user to Okta's authorization endpoint
   */
  async login(): Promise<void> {
    if (!this.isConfigured()) {
      throw new Error("Okta is not configured. Check NEXT_PUBLIC_OKTA_* environment variables.");
    }

    // Generate PKCE values
    const codeVerifier = generateCodeVerifier();
    const codeChallenge = await generateCodeChallenge(codeVerifier);
    const state = generateState();
    const nonce = generateState(); // Also use for nonce

    // Store PKCE values for callback
    sessionStorage.setItem(STORAGE_KEYS.CODE_VERIFIER, codeVerifier);
    sessionStorage.setItem(STORAGE_KEYS.STATE, state);
    sessionStorage.setItem(STORAGE_KEYS.NONCE, nonce);

    // Build authorization URL
    const endpoints = getOktaEndpoints();
    const params = new URLSearchParams({
      client_id: OKTA_CLIENT_ID,
      redirect_uri: OKTA_REDIRECT_URI,
      response_type: "code",
      scope: "openid email profile",
      state: state,
      nonce: nonce,
      code_challenge: codeChallenge,
      code_challenge_method: "S256",
    });

    const authUrl = `${endpoints.authorization}?${params.toString()}`;
    
    console.log("[OKTA] Redirecting to Okta for authentication...");
    console.log("[OKTA] Auth URL:", authUrl.replace(OKTA_CLIENT_ID, "***"));
    
    // Redirect to Okta
    window.location.href = authUrl;
  },

  /**
   * Handle the OAuth callback
   * Exchanges the authorization code for tokens
   */
  async handleCallback(callbackUrl: string): Promise<OktaTokens> {
    const url = new URL(callbackUrl);
    const code = url.searchParams.get("code");
    const state = url.searchParams.get("state");
    const error = url.searchParams.get("error");
    const errorDescription = url.searchParams.get("error_description");

    // Check for OAuth errors
    if (error) {
      console.error("[OKTA] OAuth error:", error, errorDescription);
      throw new Error(errorDescription || error);
    }

    // Validate required parameters
    if (!code) {
      throw new Error("Missing authorization code in callback");
    }

    // Validate state (CSRF protection)
    const storedState = sessionStorage.getItem(STORAGE_KEYS.STATE);
    if (!storedState || storedState !== state) {
      console.error("[OKTA] State mismatch:", { stored: storedState, received: state });
      throw new Error("Invalid state parameter - possible CSRF attack");
    }

    // Get code verifier
    const codeVerifier = sessionStorage.getItem(STORAGE_KEYS.CODE_VERIFIER);
    if (!codeVerifier) {
      throw new Error("Missing code verifier - login flow may have been interrupted");
    }

    // Exchange code for tokens
    const endpoints = getOktaEndpoints();
    const tokenParams = new URLSearchParams({
      grant_type: "authorization_code",
      client_id: OKTA_CLIENT_ID,
      redirect_uri: OKTA_REDIRECT_URI,
      code: code,
      code_verifier: codeVerifier,
    });

    console.log("[OKTA] Exchanging authorization code for tokens...");

    const response = await fetch(endpoints.token, {
      method: "POST",
      headers: {
        "Content-Type": "application/x-www-form-urlencoded",
      },
      body: tokenParams.toString(),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      console.error("[OKTA] Token exchange failed:", errorData);
      throw new Error(errorData.error_description || "Failed to exchange code for tokens");
    }

    const tokens: OktaTokens = await response.json();
    console.log("[OKTA] Token exchange successful");

    // Clear PKCE values
    sessionStorage.removeItem(STORAGE_KEYS.CODE_VERIFIER);
    sessionStorage.removeItem(STORAGE_KEYS.STATE);
    sessionStorage.removeItem(STORAGE_KEYS.NONCE);

    return tokens;
  },

  /**
   * Get user info from Okta using the access token
   */
  async getUserInfo(accessToken: string): Promise<OktaUserInfo> {
    const endpoints = getOktaEndpoints();
    
    const response = await fetch(endpoints.userinfo, {
      headers: {
        Authorization: `Bearer ${accessToken}`,
      },
    });

    if (!response.ok) {
      throw new Error("Failed to get user info from Okta");
    }

    return response.json();
  },

  /**
   * Initiate Okta logout (optional - clears Okta session)
   */
  async logout(idToken?: string): Promise<void> {
    if (!this.isConfigured()) {
      return;
    }

    const endpoints = getOktaEndpoints();
    const params = new URLSearchParams({
      post_logout_redirect_uri: typeof window !== "undefined" ? window.location.origin : "",
    });

    if (idToken) {
      params.set("id_token_hint", idToken);
    }

    // Redirect to Okta logout
    window.location.href = `${endpoints.logout}?${params.toString()}`;
  },

  /**
   * Check if we're on the callback page with OAuth parameters
   */
  isCallback(): boolean {
    if (typeof window === "undefined") return false;
    const url = new URL(window.location.href);
    return !!(url.searchParams.get("code") || url.searchParams.get("error"));
  },

  /**
   * Check if there's an active PKCE flow (user initiated login but hasn't completed)
   */
  hasPendingLogin(): boolean {
    if (typeof window === "undefined") return false;
    return !!sessionStorage.getItem(STORAGE_KEYS.CODE_VERIFIER);
  },

  /**
   * Clear any pending PKCE flow
   */
  clearPendingLogin(): void {
    if (typeof window === "undefined") return;
    sessionStorage.removeItem(STORAGE_KEYS.CODE_VERIFIER);
    sessionStorage.removeItem(STORAGE_KEYS.STATE);
    sessionStorage.removeItem(STORAGE_KEYS.NONCE);
  },
};

export default oktaClient;

