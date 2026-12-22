export const PageHeader = ({ crumb, title, sub, action }) => (
  <div style={{
    background: "var(--surface)",
    border: "1px solid var(--border)",
    borderRadius: 12,
    boxShadow: "var(--shadow-sm)",
    padding: "16px 24px",
    display: "flex",
    flexWrap: "wrap",
    gap: 12,
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 24,
  }}>
    <div>
      <div style={{ fontSize: 12, color: "var(--text-muted)", marginBottom: 4 }}>SupplyChain7VN › {crumb}</div>
      <h1 style={{ fontFamily: "var(--font-head)", fontSize: 22, fontWeight: 700, color: "var(--text)" }}>{title}</h1>
      {sub && <div style={{ color: "var(--text-muted)", fontSize: 13, marginTop: 4 }}>{sub}</div>}
    </div>
    {action}
  </div>
);
