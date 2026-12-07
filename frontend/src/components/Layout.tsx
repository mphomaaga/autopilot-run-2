import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import styles from "./Layout.module.css";

function linkClass({ isActive }: { isActive: boolean }): string {
  return isActive ? `${styles.link} ${styles.active}` : styles.link;
}

/** Page frame for logged-in users. Students get links to the slot picker and My bookings, admins to Bookings and Reset requests. */
export default function Layout() {
  const { user } = useAuth();
  return (
    <>
      <header className={styles.header}>
        <p className={styles.title}>Lab booking</p>
        {user && !user.is_admin && (
          <nav className={styles.nav} aria-label="Main">
            <NavLink to="/slots" className={linkClass}>
              Book a slot
            </NavLink>
            <NavLink to="/my-bookings" className={linkClass}>
              My bookings
            </NavLink>
          </nav>
        )}
        {user?.is_admin && (
          <nav className={styles.nav} aria-label="Main">
            {/* `end`, or "Bookings" would also light up on /admin/reset-requests */}
            <NavLink to="/admin" end className={linkClass}>
              Bookings
            </NavLink>
            <NavLink to="/admin/reset-requests" className={linkClass}>
              Reset requests
            </NavLink>
          </nav>
        )}
        {user && <span className={styles.who}>{user.student_number}</span>}
      </header>
      <main className={styles.main}>
        <Outlet />
      </main>
    </>
  );
}
