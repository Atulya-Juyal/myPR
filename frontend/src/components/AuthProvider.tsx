"use client";

import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";
import { fetchAuthStatus, logoutAuth } from "@/lib/api";
import type { AuthStatusResponse } from "@/lib/types";

const DEFAULT_AUTH_STATUS: AuthStatusResponse = {
  enabled: false,
  authenticated: false,
  user: null,
  csrf_token: null,
  app_install_url: null,
};

interface AuthContextValue {
  status: AuthStatusResponse;
  loading: boolean;
  refresh: () => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue>({
  status: DEFAULT_AUTH_STATUS,
  loading: true,
  refresh: async () => {},
  logout: async () => {},
});

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatusResponse>(DEFAULT_AUTH_STATUS);
  const [loading, setLoading] = useState(true);

  const loadStatus = useCallback(async (signal?: AbortSignal) => {
    try {
      const next = await fetchAuthStatus(signal);
      if (!signal?.aborted) {
        setStatus(next);
      }
    } catch {
      if (!signal?.aborted) {
        setStatus(DEFAULT_AUTH_STATUS);
      }
    } finally {
      if (!signal?.aborted) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    fetchAuthStatus(controller.signal)
      .then((next) => {
        if (!controller.signal.aborted) {
          setStatus(next);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setStatus(DEFAULT_AUTH_STATUS);
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, []);

  const refresh = useCallback(async () => {
    setLoading(true);
    await loadStatus();
  }, [loadStatus]);

  const logout = useCallback(async () => {
    await logoutAuth(status.csrf_token);
    setStatus((prev) => ({
      ...prev,
      authenticated: false,
      user: null,
      csrf_token: null,
    }));
  }, [status.csrf_token]);

  return (
    <AuthContext.Provider value={{ status, loading, refresh, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  return useContext(AuthContext);
}
