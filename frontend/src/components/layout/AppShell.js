import { Fragment, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useTheme } from "../../theme/ThemeContext";
import { ROLE_VI } from "../../utils/format";
import { ToastContainer, ColdStartBanner } from "../ui";
import { Icon } from "../ui/icons";

export const AppShell = ({
  navItems,
  activePage,
  pendingCount,
  navOpen,
  setNavOpen,
  user,
  orgView,
  orgContext,
  onLogout,
  children,
}) => {
  const { theme, toggleTheme } = useTheme();
  const [collapsed, setCollapsed] = useState(() => {
    try { return localStorage.getItem("sc7_sidebar_collapsed") === "1"; } catch { return false; }
  });
  useEffect(() => {
    try { localStorage.setItem("sc7_sidebar_collapsed", collapsed ? "1" : "0"); } catch { /* bỏ qua */ }
  }, [collapsed]);
  const displayName = user?.full_name || user?.username || "admin";
  const displayRole = ROLE_VI[user?.role] || "Quản trị viên";
  const orgName = user?.organization?.OrganizationName || null;
  const displayOrg = orgName || (user?.organization_id ? `${user.organization_id} · ${displayName}` : "SupplyChain7VN");
  const displayEmail = `${user?.username || "admin"}@supplychain7vn.vn`;

  return (
    <>
      <ToastContainer />
      <div className={collapsed ? "app-collapsed" : ""} style={{ display: "flex", minHeight: "100vh", position: "relative", zIndex: 1 }}>
        <div className="app-topbar">
          <button type="button" className="btn-ghost" aria-label={navOpen ? "Đóng menu" : "Mở menu"} aria-expanded={navOpen} aria-controls="app-sidebar"
            onClick={() => setNavOpen(o => !o)} style={{ padding: "6px 12px", fontSize: 18 }}>☰</button>
          <span style={{ fontFamily: "var(--font-head)", fontWeight: 700, fontSize: 16 }}>
            Supply<span style={{ color: "var(--primary)" }}>Chain7VN</span>
          </span>
          <button type="button" className="btn-ghost" onClick={toggleTheme}
            aria-label={theme === "dark" ? "Chuyển giao diện sáng" : "Chuyển giao diện tối"}
            style={{ marginLeft: "auto", padding: "5px 10px", fontSize: 13 }}>
            {theme === "dark" ? "☀️" : "🌙"}
          </button>
        </div>

        {navOpen && <div className="app-backdrop" onClick={() => setNavOpen(false)} />}

        <aside id="app-sidebar" className={`app-sidebar${navOpen ? " open" : ""}`}>
          <div className="sidebar-head" style={{ padding: "22px 18px 18px", borderBottom: "1px solid var(--border)", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <div style={{ width: 38, height: 38, background: "linear-gradient(135deg, var(--primary), #FFCD00)", borderRadius: 10, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 18, color: "#FFFFFF" }} aria-hidden="true">⬡</div>
              <div className="brand-text">
                <div style={{ fontFamily: "var(--font-head)", fontSize: 17, fontWeight: 700 }}>
                  Supply<span style={{ color: "var(--primary)" }}>Chain7VN</span>
                </div>
                <div style={{ fontSize: 10, color: "var(--text-muted)", letterSpacing: 1.4 }}>ERP &amp; WMS</div>
              </div>
            </div>
            <div style={{ display: "flex", gap: 4 }}>
              <button type="button" className="btn-ghost sidebar-theme" onClick={toggleTheme}
                aria-label={theme === "dark" ? "Chuyển giao diện sáng" : "Chuyển giao diện tối"}
                title={theme === "dark" ? "Giao diện sáng" : "Giao diện tối"}
                style={{ padding: "4px 8px", minHeight: 30, fontSize: 13 }}>
                {theme === "dark" ? "☀️" : "🌙"}
              </button>
              <button type="button" className="btn-ghost sidebar-toggle" onClick={() => setCollapsed(c => !c)}
                aria-label={collapsed ? "Mở rộng thanh menu" : "Thu gọn thanh menu"} aria-expanded={!collapsed}
                title={collapsed ? "Mở rộng menu" : "Thu gọn menu"}
                style={{ padding: "4px 8px", minHeight: 30, fontSize: 14, alignItems: "center" }}>
                <Icon name="panel" size={16} />
              </button>
            </div>
          </div>

          <nav aria-label="Điều hướng chính" style={{ flex: 1, padding: "12px 10px", overflowY: "auto" }}>
            {!navItems.some(n => n.group) && (
              <div style={{ fontSize: 10, color: "var(--text-muted)", letterSpacing: 2, padding: "0 10px", marginBottom: 10 }}>ĐIỀU HƯỚNG</div>
            )}
            {navItems.map((n, idx) => (
              <Fragment key={n.id}>
                {n.group && n.group !== navItems[idx - 1]?.group && (
                  <div className="nav-group">{n.group.toUpperCase()}</div>
                )}
                <Link to={`/${n.id}`} title={n.label} className={`nav-item ${activePage === n.id ? "active" : ""}`}
                  aria-current={activePage === n.id ? "page" : undefined} style={{ textDecoration: "none" }}>
                  <Icon name={n.id} fallback={n.icon} />
                  <span className="nav-label">{n.label}</span>
                  {n.id === "orders" && pendingCount > 0 && (
                    <span className="tabular-nums nav-badge-text" style={{ marginLeft: "auto", background: "var(--primary)", borderRadius: 8, padding: "1px 7px", fontSize: 11, color: "var(--primary-fg)" }}>{pendingCount}</span>
                  )}
                  {activePage === n.id && n.id !== "orders" && (
                    <span aria-hidden="true" className="nav-chevron" style={{ marginLeft: "auto", color: "var(--primary-soft-text)", fontWeight: 700 }}>›</span>
                  )}
                </Link>
              </Fragment>
            ))}
          </nav>

          <div className="sidebar-foot" style={{ padding: "14px 16px", borderTop: "1px solid var(--border)", display: "flex", alignItems: "center", gap: 10 }}>
            <div style={{ width: 34, height: 34, background: "var(--primary)", color: "var(--primary-fg)", borderRadius: 10, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 15, flexShrink: 0 }} aria-hidden="true"><Icon name="user" size={17} /></div>
            <div className="user-meta" style={{ minWidth: 0 }}>
              <div style={{ fontSize: 13, fontWeight: 600, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{displayName}</div>
              <div style={{ fontSize: 11, color: "var(--text-muted)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }} title={displayEmail}>
                {displayRole}{orgView ? ` · ${displayOrg}` : ""}
              </div>
            </div>
            <button type="button" aria-label="Đăng xuất" title="Đăng xuất" onClick={onLogout} className="btn-danger"
              style={{ marginLeft: "auto", width: 32, height: 32, padding: 0, flexShrink: 0 }}>
              <Icon name="logout" size={16} />
            </button>
          </div>
        </aside>

        <main id="main-content" className="app-main">
          <ColdStartBanner />
          {orgView && (
            <div className="glass" style={{ padding: "14px 20px", marginBottom: 20, display: "flex", flexWrap: "wrap", gap: "14px 24px", alignItems: "center", borderLeft: "3px solid var(--primary)" }}>
              <div>
                <div style={{ fontFamily: "var(--font-head)", fontSize: 16, fontWeight: 700 }}>{orgContext?.OrganizationName || orgName || "Doanh nghiệp"}</div>
                <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 3 }}>
                  MST: {orgContext?.TaxCode || "—"} · Mã khách hàng doanh nghiệp: {orgContext?.CustomerID || "—"}
                </div>
              </div>
              <div style={{ borderLeft: "1px solid var(--border)", paddingLeft: 24 }}>
                <div style={{ fontSize: 13, fontWeight: 600 }}>Người dùng: {displayName}</div>
                <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 3 }}>Vai trò: {displayRole}</div>
              </div>
              <div style={{ marginLeft: "auto", fontSize: 11, color: "var(--text-muted)", letterSpacing: 1.5 }}>CỔNG GIAO DỊCH B2B</div>
            </div>
          )}
          {children}
        </main>
      </div>
    </>
  );
};
