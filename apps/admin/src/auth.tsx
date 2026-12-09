import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, tokenStore } from "./api";
import type { Me, Role } from "./types";

interface AuthState {
  me: Me | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  can: (...roles: Role[]) => boolean;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [token, setToken] = useState(tokenStore.get());
  const me = useQuery({
    queryKey: ["me", token],
    queryFn: () => api.get<Me>("/api/auth/me"),
    enabled: !!token,
    retry: false,
  });

  const logout = useCallback(() => {
    tokenStore.set(null);
    setToken(null);
    queryClient.clear();
  }, [queryClient]);

  useEffect(() => {
    const onLogout = () => setToken(null);
    window.addEventListener("iaa:logout", onLogout);
    return () => window.removeEventListener("iaa:logout", onLogout);
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const result = await api.post<{ access_token: string }>("/api/auth/login", { email, password });
    tokenStore.set(result.access_token);
    setToken(result.access_token);
  }, []);

  const value: AuthState = {
    me: token ? (me.data ?? null) : null,
    loading: !!token && me.isLoading,
    login,
    logout,
    can: (...roles) => !!me.data && roles.includes(me.data.role),
  };
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components -- the hook belongs with its provider
export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}
