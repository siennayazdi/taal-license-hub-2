import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { LICENSE_SCREENS } from "../api";
import { LANGS, useI18n } from "../i18n";
import { useSession } from "../session";
import { Loading } from "./ui";

// Screens backed by live TA'AL data. The license, billing, seat, alert and audit screens are added only when
// VITE_LICENSE_SCREENS=on (server version); they never show made-up records.
const NAV: { to: string; key: string; end?: boolean }[] = [
  { to: "/", key: "navOverview", end: true },
  { to: "/accounts", key: "navSites" },
];
const LICENSE_NAV: { to: string; key: string; end?: boolean }[] = [
  { to: "/portfolio", key: "navPortfolio" }, { to: "/purchase", key: "navPurchase" }, { to: "/seats", key: "navSeats" },
  { to: "/utilization", key: "navUtilization" }, { to: "/billing", key: "navBilling" }, { to: "/renewal", key: "navRenewal" },
  { to: "/audit", key: "navAudit" }, { to: "/alerts", key: "navAlerts" }, { to: "/users", key: "navUsers" },
];

export default function Layout() {
  const { t, lang, setLang } = useI18n();
  const { user, search, setSearch, signOut } = useSession();
  const [open, setOpen] = useState(false);
  const items = LICENSE_SCREENS ? [...NAV, ...LICENSE_NAV] : NAV;

  const links = (onClick?: () => void) =>
    items.map((n) => (
      <NavLink key={n.to} to={n.to} end={n.end} className={({ isActive }) => "navlink" + (isActive ? " active" : "")} onClick={onClick}>
        {t(n.key)}
      </NavLink>
    ));

  return (
    <>
      <header className="topbar">
        <button className="iconbtn menubtn" aria-label={t("menu")} onClick={() => setOpen(true)}>☰</button>
        <span className="brand">{t("appName")}</span>
        <select aria-label={t("language")} value={lang} onChange={(e) => setLang(e.target.value as any)}>
          {LANGS.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
        </select>
        <button className="iconbtn" onClick={() => void signOut()}>{t("signOut")}</button>
      </header>
      <div className="searchbar">
        <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder={t("search")} aria-label={t("search")} />
      </div>

      <div className="shell">
        <nav className="sidebar" aria-label="Main">{links()}</nav>
        <main className="main">
          {user ? <Outlet /> : <Loading />}
        </main>
      </div>

      <nav className="tabbar" aria-label="Quick">
        <NavLink to="/" end className={({ isActive }) => (isActive ? "active" : "")}>{t("navOverview")}</NavLink>
        <NavLink to="/accounts" className={({ isActive }) => (isActive ? "active" : "")}>{t("navSites")}</NavLink>
        <button onClick={() => setOpen(true)}>{t("menu")}</button>
      </nav>

      {open && (
        <div className="drawer" role="dialog" aria-modal="true" aria-label={t("menu")}>
          <div className="scrim" onClick={() => setOpen(false)} />
          <nav>
            <div className="row between" style={{ marginBottom: ".5rem" }}>
              <strong>{user?.name}</strong>
              <button className="btn small secondary" onClick={() => setOpen(false)}>{t("close")}</button>
            </div>
            {links(() => setOpen(false))}
          </nav>
        </div>
      )}
    </>
  );
}
