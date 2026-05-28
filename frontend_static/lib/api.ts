const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

// ============================================================================
// LOGGING UTILITY
// ============================================================================
const LOG_PREFIX = "[API]";

function logRequest(method: string, endpoint: string, body?: unknown) {
  const timestamp = new Date().toISOString();
  console.log(`${LOG_PREFIX} ${timestamp} ➡️  ${method} ${endpoint}`);
  if (body) {
    console.log(`${LOG_PREFIX} Request Body:`, JSON.stringify(body, null, 2));
  }
}

function logResponse(
  method: string,
  endpoint: string,
  status: number,
  data?: unknown,
  duration?: number
) {
  const timestamp = new Date().toISOString();
  const durationStr = duration ? ` (${duration}ms)` : "";
  if (status >= 200 && status < 300) {
    console.log(
      `${LOG_PREFIX} ${timestamp} ✅ ${method} ${endpoint} → ${status}${durationStr}`
    );
  } else {
    console.error(
      `${LOG_PREFIX} ${timestamp} ❌ ${method} ${endpoint} → ${status}${durationStr}`
    );
  }
  if (data) {
    console.log(
      `${LOG_PREFIX} Response:`,
      typeof data === "string" ? data : JSON.stringify(data, null, 2)
    );
  }
}

function logError(method: string, endpoint: string, error: unknown) {
  const timestamp = new Date().toISOString();
  console.error(`${LOG_PREFIX} ${timestamp} 💥 ${method} ${endpoint} FAILED`);
  console.error(`${LOG_PREFIX} Error:`, error);
}

class ApiError extends Error {
  constructor(
    public status: number,
    message: string
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function fetchWithAuth(
  endpoint: string,
  options: RequestInit = {}
): Promise<Response> {
  const token =
    typeof window !== "undefined" ? localStorage.getItem("token") : null;

  const headers: HeadersInit = {
    "Content-Type": "application/json",
    ...options.headers,
  };

  if (token) {
    (headers as Record<string, string>)["Authorization"] = `Bearer ${token}`;
  }

  const method = options.method || "GET";
  const startTime = performance.now();

  logRequest(
    method,
    endpoint,
    options.body ? JSON.parse(options.body as string) : undefined
  );

  try {
    const response = await fetch(`${API_BASE_URL}${endpoint}`, {
      ...options,
      headers,
    });

    const duration = Math.round(performance.now() - startTime);

    if (!response.ok) {
      const error = await response.json().catch(() => ({
        detail: "Request failed",
      }));
      logResponse(method, endpoint, response.status, error, duration);
      if (response.status === 401 && typeof window !== "undefined") {
        localStorage.removeItem("token");
        window.location.href = "/login/";
      }
      throw new ApiError(
        response.status,
        typeof error.detail === "string" ? error.detail : "Request failed"
      );
    }

    return response;
  } catch (error) {
    if (!(error instanceof ApiError)) {
      logError(method, endpoint, error);
    }
    throw error;
  }
}

// Auth API - JWT token authentication
export const authApi = {
  async login(username: string, password: string) {
    console.log(`${LOG_PREFIX} 🔑 Logging in user: ${username}`);
    const startTime = performance.now();
    const response = await fetchWithAuth("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
    const data = await response.json();
    const duration = Math.round(performance.now() - startTime);
    logResponse("POST", "/api/auth/login", response.status, {
      token: data.access_token ? "***" : "missing",
    }, duration);
    console.log(`${LOG_PREFIX} ✅ Login successful for ${username}`);
    return data;
  },

  async register(username: string, email: string, password: string) {
    console.log(`${LOG_PREFIX} 🔐 Registering user: ${username}`);
    const startTime = performance.now();
    const response = await fetchWithAuth("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ username, email, password }),
    });
    const data = await response.json();
    const duration = Math.round(performance.now() - startTime);
    logResponse("POST", "/api/auth/register", response.status, data, duration);
    console.log(`${LOG_PREFIX} ✅ Registration successful for ${username}`);
    return data;
  },

  async getMe() {
    console.log(`${LOG_PREFIX} 👤 Fetching current user...`);
    const startTime = performance.now();
    const response = await fetchWithAuth("/api/auth/me");
    const data = await response.json();
    const duration = Math.round(performance.now() - startTime);
    logResponse("GET", "/api/auth/me", response.status, data, duration);
    return data;
  },
};

// Chat API - matches our backend: POST { message } → { answer, meta? }
export interface ChatResponse {
  answer: string;
  meta?: {
    latency_seconds: number;
    cache_layer: string;
    entry_id: string | null;
    agent_routed?: string | null;
    tools_used?: string[];
  };
}

export const chatApi = {
  async sendMessage(message: string): Promise<ChatResponse> {
    console.log(`${LOG_PREFIX} 💬 Sending message...`);
    const startTime = performance.now();
    const response = await fetchWithAuth("/api/chat", {
      method: "POST",
      body: JSON.stringify({ message }),
    });
    const data = await response.json();
    const duration = Math.round(performance.now() - startTime);
    logResponse("POST", "/api/chat", response.status, {
      answerLength: data.answer?.length,
      hasMeta: !!data.meta,
    }, duration);
    return data;
  },

  // History - kept for future backend support; returns empty for now
  async getHistory(): Promise<{ id: string; title: string; createdAt: string }[]> {
    try {
      const response = await fetchWithAuth("/api/history");
      const data = await response.json();
      return Array.isArray(data) ? data : [];
    } catch {
      return [];
    }
  },

  // Get chat - kept for future backend support; returns empty for now
  async getChat(chatId: string) {
    try {
      const response = await fetchWithAuth(`/api/chat/${chatId}`);
      return response.json();
    } catch {
      return { id: chatId, title: "New Chat", messages: [], createdAt: new Date().toISOString() };
    }
  },
};

// Admin API - cache management (admin only)
export interface CacheEntry {
  id: string;
  layer: string;
  query_text?: string;
  response_text?: string;
  tool_name?: string;
  parameters?: Record<string, unknown>;
  result?: string | Record<string, unknown>;
  created_at?: string;
  ttl_seconds?: number;
}

export const adminApi = {
  async listCacheEntries(params?: {
    layer?: string;
    limit?: number;
    search?: string;
  }): Promise<CacheEntry[]> {
    const searchParams = new URLSearchParams();
    if (params?.layer) searchParams.set("layer", params.layer);
    if (params?.limit) searchParams.set("limit", String(params.limit));
    if (params?.search) searchParams.set("search", params.search);
    const query = searchParams.toString();
    const response = await fetchWithAuth(
      `/api/admin/cache${query ? `?${query}` : ""}`
    );
    return response.json();
  },

  async invalidateEntry(layer: string, entryId: string): Promise<void> {
    await fetchWithAuth(`/api/admin/cache/${layer}/${entryId}`, {
      method: "DELETE",
    });
  },

  async clearCache(params?: {
    layer?: string;
    clear_all?: boolean;
  }): Promise<{ count?: number; status?: string }> {
    const searchParams = new URLSearchParams();
    if (params?.clear_all) searchParams.set("clear_all", "true");
    if (params?.layer) searchParams.set("layer", params.layer);
    const query = searchParams.toString();
    const response = await fetchWithAuth(
      `/api/admin/cache${query ? `?${query}` : ""}`,
      { method: "DELETE" }
    );
    return response.json();
  },
};

export { ApiError };
