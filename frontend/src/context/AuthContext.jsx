import { createContext, useContext, useEffect, useState } from "react";
import api, { tokenStore } from "../api/client.js";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!tokenStore.get()) {
      setLoading(false);
      return;
    }
    api
      .get("/auth/me")
      .then((res) => setUser(res.data))
      .catch(() => tokenStore.clear())
      .finally(() => setLoading(false));
  }, []);

  const login = async (email, password) => {
    const res = await api.post("/auth/login", { email, password });
    tokenStore.set(res.data.access_token);
    setUser(res.data.user);
    return res.data.user;
  };

  const logout = () => {
    tokenStore.clear();
    setUser(null);
  };

  const isAdmin = user?.role === "admin";
  const isWriter = isAdmin || user?.role === "upload";

  return (
    <AuthContext.Provider value={{ user, loading, login, logout, isAdmin, isWriter }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
