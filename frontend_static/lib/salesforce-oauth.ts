/**
 * Salesforce OAuth Flow Handler
 * 
 * Handles the popup-based OAuth flow for Salesforce authentication:
 * 1. Calls /oauth/initiate to create session and get state_token
 * 2. Appends state_token to OAuth URL
 * 3. Opens OAuth URL in popup window
 * 4. Listens for postMessage from callback page
 * 5. Resolves promise when auth completes
 * 
 * The callback page (/oauth/callback) sends a postMessage with:
 * { event: 'salesforce_auth_complete', success: true, correlation_id: '...' }
 */

import { generateUUID } from "./utils";

const LOG_PREFIX = "[SF-OAUTH]";
const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface SalesforceOAuthResult {
  success: boolean;
  correlationId?: string;
  error?: string;
}

interface OAuthMessage {
  event: string;
  success: boolean;
  correlation_id?: string;
}

interface OAuthInitiateResponse {
  correlation_id: string;
  authorization_url: string;
  state_token: string;
  nonce: string;
  expires_in: number;
  message: string;
}

interface FreshAuthResponse {
  oauth_required: boolean;
  oauth_url: string | null;
  message: string;
}

/**
 * Fetch a FRESH OAuth URL from the backend using a TEMPORARY session.
 * 
 * This is critical for retries after OAuth failure. The agent CACHES
 * ELICITATIONS per session, so if the first OAuth attempt fails and
 * we retry with the SAME session, the agent returns empty or cached response.
 * 
 * By using a NEW temporary session (new UUID), we force the agent to
 * generate a completely fresh ELICITATION with a new PAR token.
 * 
 * @returns Fresh OAuth URL or null if fetch failed
 */
export async function fetchFreshOAuthUrlWithTempSession(): Promise<string | null> {
  // Generate a TEMPORARY session ID - this is key!
  // Using a new session means the agent has no cached ELICITATION
  const tempSessionId = generateUUID();
  console.log(`${LOG_PREFIX} Fetching fresh OAuth URL with TEMPORARY session ${tempSessionId.substring(0, 8)}...`);
  
  const token = localStorage.getItem("auth_token");
  if (!token) {
    console.error(`${LOG_PREFIX} No auth token for fresh OAuth request`);
    return null;
  }
  
  try {
    const response = await fetch(`${API_BASE_URL}/api/salesforce/refresh-auth`, {
      method: "POST",
      headers: {
        "Authorization": `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        chat_id: tempSessionId, // Use temporary session!
      }),
    });
    
    if (!response.ok) {
      console.error(`${LOG_PREFIX} Fresh OAuth request failed: ${response.status}`);
      return null;
    }
    
    const data: FreshAuthResponse = await response.json();
    
    if (data.oauth_required && data.oauth_url) {
      console.log(`${LOG_PREFIX} Got fresh OAuth URL from temporary session`);
      return data.oauth_url;
    } else {
      console.warn(`${LOG_PREFIX} Fresh auth returned no OAuth URL`);
      return null;
    }
  } catch (error) {
    console.error(`${LOG_PREFIX} Error fetching fresh OAuth URL:`, error);
    return null;
  }
}

/**
 * Call /oauth/initiate to create a session and get state_token.
 * 
 * @param correlationId - Unique ID to correlate this OAuth flow
 * @param userToken - Okta access token for session binding
 * @param originalQuery - The user's original query (for auto-retry)
 * @returns OAuthInitiateResponse with state_token
 */
async function initiateOAuthSession(
  correlationId: string,
  userToken: string,
  originalQuery?: string
): Promise<OAuthInitiateResponse> {
  console.log(`${LOG_PREFIX} Initiating OAuth session...`);
  console.log(`${LOG_PREFIX} Correlation ID: ${correlationId.substring(0, 8)}...`);
  
  const response = await fetch(`${API_BASE_URL}/oauth/initiate`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      correlation_id: correlationId,
      user_token: userToken,
      web_origin: window.location.origin,
      original_query: originalQuery,
    }),
  });

  if (!response.ok) {
    const errorText = await response.text();
    console.error(`${LOG_PREFIX} Failed to initiate OAuth:`, errorText);
    throw new Error(`Failed to initiate OAuth session: ${response.status}`);
  }

  const data = await response.json();
  console.log(`${LOG_PREFIX} OAuth session created, got state_token`);
  return data;
}

/**
 * Append state parameter to OAuth URL.
 * 
 * @param oauthUrl - The original OAuth URL from the agent
 * @param stateToken - The signed JWT state token from /oauth/initiate
 * @returns Modified OAuth URL with state parameter
 */
function addStateToOAuthUrl(oauthUrl: string, stateToken: string): string {
  const url = new URL(oauthUrl);
  url.searchParams.set("state", stateToken);
  return url.toString();
}

/**
 * Get the Okta access token from localStorage.
 */
function getOktaToken(): string | null {
  return localStorage.getItem("okta_access_token");
}

/**
 * Start Salesforce OAuth flow in a popup window.
 * 
 * This function:
 * 1. Calls /oauth/initiate to create a session and get state_token
 * 2. Appends state_token to the OAuth URL
 * 3. Opens popup with the modified URL
 * 4. Waits for postMessage from callback page
 * 
 * @param oauthUrl - The OAuth authorization URL from the agent
 * @param originalQuery - The user's original query (for auto-retry after auth)
 * @param timeoutMs - Maximum time to wait for auth (default: 5 minutes)
 * @returns Promise that resolves when OAuth completes or times out
 */
export async function startSalesforceOAuth(
  oauthUrl: string,
  originalQuery?: string,
  chatId?: string,
  timeoutMs: number = 300000 // 5 minutes
): Promise<SalesforceOAuthResult> {
  console.log(`${LOG_PREFIX} Starting OAuth flow IMMEDIATELY (no delay)...`);
  console.log(`${LOG_PREFIX} OAuth URL: ${oauthUrl.substring(0, 80)}...`);

  // Get Okta token from localStorage
  const oktaToken = getOktaToken();
  if (!oktaToken) {
    console.error(`${LOG_PREFIX} No Okta token found in localStorage`);
    return {
      success: false,
      error: "Not authenticated. Please log in first.",
    };
  }

  // NOTE: We do NOT call fetchFreshOAuthUrl here because:
  // 1. The agent CACHES the ELICITATION - it won't generate a new PAR token
  // 2. The extra API call adds ~5 seconds delay, wasting precious PAR token time
  // 3. The best strategy is to open the popup IMMEDIATELY with the original URL
  const effectiveOAuthUrl = oauthUrl;
  console.log(`${LOG_PREFIX} Using original OAuth URL immediately (fastest path)`);

  // Generate correlation ID for this OAuth flow
  const correlationId = generateUUID();
  console.log(`${LOG_PREFIX} Generated correlation ID: ${correlationId.substring(0, 8)}...`);

  try {
    // Step 1: Call /oauth/initiate to create session and get state_token
    const initiateResponse = await initiateOAuthSession(
      correlationId,
      oktaToken,
      originalQuery
    );

    const stateToken = initiateResponse.state_token;
    if (!stateToken) {
      console.error(`${LOG_PREFIX} No state_token returned from /oauth/initiate`);
      return {
        success: false,
        error: "Failed to create OAuth session. Please try again.",
      };
    }

    // Step 2: Append state to OAuth URL (using fresh or original URL)
    const modifiedUrl = addStateToOAuthUrl(effectiveOAuthUrl, stateToken);
    console.log(`${LOG_PREFIX} Modified OAuth URL with state parameter`);

    // Step 3: Open popup with modified URL
    return new Promise((resolve) => {
      const width = 600;
      const height = 700;
      const left = window.screenX + (window.outerWidth - width) / 2;
      const top = window.screenY + (window.outerHeight - height) / 2;

      const popup = window.open(
        modifiedUrl,
        "SalesforceAuth",
        `width=${width},height=${height},left=${left},top=${top},menubar=no,toolbar=no,status=no,scrollbars=yes`
      );

      if (!popup) {
        console.error(`${LOG_PREFIX} Failed to open popup - may be blocked`);
        resolve({
          success: false,
          error: "Popup blocked. Please allow popups for this site and try again.",
        });
        return;
      }

      console.log(`${LOG_PREFIX} Popup opened, waiting for auth completion...`);

      let resolved = false;

      // Cleanup function
      const cleanup = () => {
        window.removeEventListener("message", messageHandler);
        clearTimeout(timeoutId);
        clearInterval(closedCheckInterval);
      };

      // Message handler for postMessage from callback page
      const messageHandler = (event: MessageEvent<OAuthMessage>) => {
        console.log(`${LOG_PREFIX} Received message from ${event.origin}:`, event.data);

        if (event.data?.event === "salesforce_auth_complete") {
          resolved = true;
          cleanup();

          if (popup && !popup.closed) {
            popup.close();
          }

          if (event.data.success) {
            console.log(`${LOG_PREFIX} ✅ OAuth completed successfully!`);
            resolve({
              success: true,
              correlationId: event.data.correlation_id || correlationId,
            });
          } else {
            console.log(`${LOG_PREFIX} ❌ OAuth failed`);
            resolve({
              success: false,
              error: "OAuth authentication failed",
            });
          }
        }
      };

      window.addEventListener("message", messageHandler);

      // Timeout handler
      const timeoutId = setTimeout(() => {
        if (!resolved) {
          resolved = true;
          cleanup();

          if (popup && !popup.closed) {
            popup.close();
          }

          console.log(`${LOG_PREFIX} ⏰ OAuth timed out after ${timeoutMs / 1000}s`);
          resolve({
            success: false,
            error: `Authentication timed out after ${Math.round(timeoutMs / 60000)} minutes. Please try again.`,
          });
        }
      }, timeoutMs);

      // Check if popup was closed manually
      const closedCheckInterval = setInterval(() => {
        if (popup && popup.closed && !resolved) {
          resolved = true;
          cleanup();

          console.log(`${LOG_PREFIX} Popup closed by user`);
          resolve({
            success: false,
            error: "Authentication window was closed. Please try again.",
          });
        }
      }, 500);
    });
  } catch (error) {
    console.error(`${LOG_PREFIX} Error in OAuth flow:`, error);
    return {
      success: false,
      error: error instanceof Error ? error.message : "OAuth flow failed",
    };
  }
}

/**
 * Check if a message content indicates OAuth is required.
 * This is a client-side fallback in case the structured response isn't used.
 * 
 * Updated to match Nova Lite's response format as well as Claude's.
 */
export function isOAuthRequired(content: string): boolean {
  // Check for OAuth URL pattern
  const hasOAuthUrl = content.includes("https://bedrock-agentcore");
  
  // Check for various auth-required phrases (Claude and Nova formats)
  const hasAuthPhrase = 
    content.includes("Salesforce Authentication Required") ||
    content.includes("authenticate with Salesforce") ||
    content.includes("authentication URL") ||
    content.includes("need you to authenticate");
  
  return hasOAuthUrl && hasAuthPhrase;
}

/**
 * Extract OAuth URL from message content.
 * This is a client-side fallback in case the structured response isn't used.
 * IMPORTANT: Exclude ) and ] to avoid capturing markdown link syntax like [text](url)
 */
export function extractOAuthUrl(content: string): string | null {
  const match = content.match(
    /(https:\/\/bedrock-agentcore\.[a-z0-9-]+\.amazonaws\.com\/identities\/oauth2\/authorize\?[^\s<>\)\]]+)/
  );
  return match ? match[1] : null;
}
