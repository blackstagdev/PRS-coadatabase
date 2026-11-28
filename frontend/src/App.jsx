import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout.jsx";
import ProtectedRoute from "./components/ProtectedRoute.jsx";
import { useAuth } from "./context/AuthContext.jsx";
import ApiKeys from "./pages/ApiKeys.jsx";
import CoaDetail from "./pages/CoaDetail.jsx";
import CoaLibrary from "./pages/CoaLibrary.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import Login from "./pages/Login.jsx";
import Products from "./pages/Products.jsx";
import Settings from "./pages/Settings.jsx";
import Upload from "./pages/Upload.jsx";
import Users from "./pages/Users.jsx";

// Role guards here MIRROR the backend's require_admin / require_writer /
// require_any. Changing a role rule means editing both sides.
const WRITERS = ["admin", "upload"];
const ADMINS = ["admin"];

export default function App() {
  const { loading } = useAuth();
  if (loading) return <div className="center-screen"><span className="spinner" /></div>;

  const guard = (roles, el) => <ProtectedRoute roles={roles}>{el}</ProtectedRoute>;

  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<ProtectedRoute><Layout /></ProtectedRoute>}>
        <Route path="/" element={<Dashboard />} />
        <Route path="/coas" element={<CoaLibrary />} />
        <Route path="/coas/:id" element={<CoaDetail />} />
        <Route path="/upload" element={guard(WRITERS, <Upload />)} />
        <Route path="/products" element={<Products />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/api-keys" element={guard(ADMINS, <ApiKeys />)} />
        <Route path="/users" element={guard(ADMINS, <Users />)} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
