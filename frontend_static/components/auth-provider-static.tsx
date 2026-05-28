"use client";

// =============================================================================
// AUTH PROVIDER - JWT username/password for Semantic RAG Chat
// =============================================================================
// Uses JWT token authentication. Login/register with username, email, password.
// =============================================================================

import React, {
  createContext,
  useContext,
  useEffect,
  useState,
  useCallback,
} from "react";
import { authApi } from "@/lib/api";
import type { User, AuthState } from "@/lib/types";

interface AuthContextType extends AuthState {
  login: (username: string, password: string) => Promise<void>;
  register: (username: string, email: string, password: string) => Promise<void>;
  logout: () => void;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | null>(null);

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}

export function AuthProviderStatic({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const isAuthenticated = !!token && !!user;
  const isAdmin = user?.role === "admin";

  useEffect(() => {
    const initAuth = async () => {
      const storedToken =
        typeof window !== "undefined" ? localStorage.getItem("token") : null;

      if (storedToken) {
        setToken(storedToken);
        try {
          const userData = await authApi.getMe();
          setUser(userData);
        } catch {
          localStorage.removeItem("token");
          setToken(null);
          setUser(null);
        }
      }
      setIsLoading(false);
    };

    initAuth();
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const response = await authApi.login(username, password);
    const { access_token } = response;
    localStorage.setItem("token", access_token);
    setToken(access_token);
    const userData = await authApi.getMe();
    setUser(userData);
  }, []);

  const register = useCallback(
    async (username: string, email: string, password: string) => {
      await authApi.register(username, email, password);
      // Register doesn't return token - user must login
      const response = await authApi.login(username, password);
      const { access_token } = response;
      localStorage.setItem("token", access_token);
      setToken(access_token);
      const userData = await authApi.getMe();
      setUser(userData);
    },
    []
  );

  const logout = useCallback(() => {
    localStorage.removeItem("token");
    setToken(null);
    setUser(null);
  }, []);

  const refreshUser = useCallback(async () => {
    if (token) {
      try {
        const userData = await authApi.getMe();
        setUser(userData);
      } catch {
        logout();
      }
    }
  }, [token, logout]);

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        isLoading,
        isAuthenticated,
        isAdmin,
        login,
        register,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export default AuthProviderStatic;
