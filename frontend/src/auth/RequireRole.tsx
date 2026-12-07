import { Navigate, Outlet } from "react-router-dom";
import { useAuth } from "./AuthContext";
import { homeFor } from "./session";

/**
 * Route guard. Not logged in: /login. Wrong role: that role's own home page
 * (US-1, rule 5.16). Otherwise renders the nested routes.
 */
export default function RequireRole({ role }: { role: "student" | "admin" }) {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  if (user.is_admin !== (role === "admin")) return <Navigate to={homeFor(user)} replace />;
  return <Outlet />;
}
