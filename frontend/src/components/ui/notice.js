export const Tag = ({ tone = "neutral", children }) => (
  <span style={{ display: "inline-block", background: `var(--status-${tone}-bg)`, color: `var(--status-${tone}-fg)`, border: `1px solid var(--status-${tone}-border)`, padding: "2px 8px", borderRadius: 6, fontSize: 11, fontWeight: 600 }}>
    {children}
  </span>
);

export const Notice = ({ tone = "warning", children, ...props }) => (
  <div {...props} style={{ background: `var(--status-${tone}-bg)`, color: `var(--status-${tone}-fg)`, border: `1px solid var(--status-${tone}-border)`, borderRadius: 8, padding: "10px 14px", fontSize: 13 }}>
    {children}
  </div>
);

export const Facts = ({ items }) => (
  <dl style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 8 }}>
    {items.map(([label, value]) => (
      <div key={label} style={{ background: "var(--surface-subtle)", border: "1px solid var(--border)", borderRadius: 8, padding: "8px 12px" }}>
        <dt style={{ fontSize: 11, color: "var(--text-muted)", fontWeight: 600 }}>{label}</dt>
        <dd style={{ fontSize: 15, fontWeight: 700 }}>{value}</dd>
      </div>
    ))}
  </dl>
);

export const boxStyle = { border: "1px solid var(--border)", borderRadius: 10, padding: "10px 12px" };
export const muted = { fontSize: 12, color: "var(--text-muted)" };
