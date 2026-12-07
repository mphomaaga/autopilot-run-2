import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth/AuthContext";
import RequireRole from "./auth/RequireRole";
import { homeFor } from "./auth/session";
import Layout from "./components/Layout";
import AdminBookingsPage from "./pages/AdminBookingsPage";
import LoginPage from "./pages/LoginPage";
import MyBookingsPage from "./pages/MyBookingsPage";
import ResetRequestsPage from "./pages/ResetRequestsPage";
import SetPasswordPage from "./pages/SetPasswordPage";
import SlotsPage from "./pages/SlotsPage";

/** `/` and unknown paths: logged-in users go to their home page, everyone else to /login. */
function HomeRedirect() {
  const { user } = useAuth();
  return <Navigate to={user ? homeFor(user) : "/login"} replace />;
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/reset-password/:token" element={<SetPasswordPage />} />
          <Route path="/" element={<HomeRedirect />} />
          <Route element={<RequireRole role="student" />}>
            <Route element={<Layout />}>
              <Route path="/slots" element={<SlotsPage />} />
              <Route path="/my-bookings" element={<MyBookingsPage />} />
            </Route>
          </Route>
          <Route element={<RequireRole role="admin" />}>
            <Route element={<Layout />}>
              <Route path="/admin" element={<AdminBookingsPage />} />
              <Route path="/admin/reset-requests" element={<ResetRequestsPage />} />
            </Route>
          </Route>
          <Route path="*" element={<HomeRedirect />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
