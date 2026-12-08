import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, tokenStore } from "./api";
import type { Operator, Role, User } from "./types";

interface AuthState {
  user: User | null;
  operators: Operator[];
  ready: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  can: (...roles: Role[]) => boolean;
  operatorName: (id: number | null | undefined) => string;
  refreshOperators: () => Promise<void>;
}

const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [operators, setOperators] = useState<Operator[]>([]);
  const [ready, setReady] = useState(false);

  const loadOperators = useCallback(async (u: User | null) => {
    if (!u || u.role === "service") {
      setOperators([]);
      return;
    }
    try {
      setOperators(await api.operators());
    } catch {
      setOperators([]);
    }
  }, []);

  const logout = useCallback(() => {
    tokenStore.clear();
    setUser(null);
    setOperators([]);
  }, []);

  useEffect(() => {
    const onUnauthorized = () => logout();
    window.addEventListener("kr:unauthorized", onUnauthorized);
    return () => window.removeEventListener("kr:unauthorized", onUnauthorized);
  }, [logout]);

  useEffect(() => {
    if (!tokenStore.get()) {
      setReady(true);
      return;
    }
    api
      .me()
      .then(async (u) => {
        setUser(u);
        await loadOperators(u);
      })
      .catch(() => tokenStore.clear())
      .finally(() => setReady(true));
  }, [loadOperators]);

  const login = useCallback(
    async (email: string, password: string) => {
      const { access_token } = await api.login(email, password);
      tokenStore.set(access_token);
      const u = await api.me();
      setUser(u);
      await loadOperators(u);
    },
    [loadOperators],
  );

  const value = useMemo<AuthState>(
    () => ({
      user,
      operators,
      ready,
      login,
      logout,
      // admin selalu diizinkan, sama seperti require_roles di backend
      can: (...roles) => !!user && (user.role === "admin" || roles.includes(user.role)),
      operatorName: (id) => (id ? operators.find((o) => o.id === id)?.name ?? `Operator #${id}` : "–"),
      refreshOperators: () => loadOperators(user),
    }),
    [user, operators, ready, login, logout, loadOperators],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthState {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAuth di luar AuthProvider");
  return v;
}
