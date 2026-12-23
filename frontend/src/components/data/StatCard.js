import { Card3D } from "../ui";

export const StatCard = ({ label, value, sub, gradient, icon }) => (
  <Card3D gradient={gradient} style={{ padding: 20 }}>
    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 10 }}>
      <span style={{ fontSize: 12, color: "var(--text-muted)", fontWeight: 600 }}>{label}</span>
      {icon && <span style={{ fontSize: 20 }} aria-hidden="true">{icon}</span>}
    </div>
    <div className="tabular-nums" style={{ fontFamily: "var(--font-head)", fontSize: 28, fontWeight: 700, color: "var(--text)", lineHeight: 1.2 }}>
      {value}
    </div>
    {sub && <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 6 }}>{sub}</div>}
  </Card3D>
);
