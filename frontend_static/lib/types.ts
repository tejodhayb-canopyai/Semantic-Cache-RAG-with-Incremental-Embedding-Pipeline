export interface User {
  id: number;
  username: string;
  email: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface Chat {
  id: string;
  title: string;
  createdAt: string;
  messages?: Message[];
}

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: string[];
  createdAt: string;
  meta?: ChatMeta;
}

export interface ChatMeta {
  latency_seconds: number;
  cache_layer: string;
  entry_id: string | null;
  agent_routed?: string | null;
  tools_used?: string[];
}

export interface AuthState {
  user: User | null;
  token: string | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  isAdmin: boolean;
}
