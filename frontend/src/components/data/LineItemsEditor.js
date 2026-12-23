import { GlassInput, GlassSelect } from "../ui";
import { fmtVnd } from "../../utils/format";

export const LineItemsEditor = ({
  items,
  products,
  onChange,
  showPrice = false,
  addLabel = "+ Thêm dòng",
}) => {
  const updateRow = (idx, patch) => {
    const next = items.map((row, i) => (i === idx ? { ...row, ...patch } : row));
    onChange(next);
  };
  const removeRow = (idx) => {
    if (items.length <= 1) return;
    onChange(items.filter((_, i) => i !== idx));
  };
  const addRow = () => onChange([...items, { ProductID: "", Quantity: 1, UnitPrice: 0 }]);

  const totalQty = items.reduce((s, r) => s + (Number(r.Quantity) || 0), 0);
  const totalAmt = items.reduce((s, r) => s + (Number(r.Quantity) || 0) * (Number(r.UnitPrice) || 0), 0);

  return (
    <div style={{ border: "1px solid var(--border)", borderRadius: 10, overflow: "hidden" }}>
      <div style={{ overflowX: "auto" }}>
        <table style={{ width: "100%", borderCollapse: "collapse" }}>
          <thead>
            <tr style={{ background: "var(--surface-subtle)", borderBottom: "1px solid var(--border)" }}>
              <th scope="col" style={{ padding: "10px 12px", textAlign: "left", fontSize: 12, color: "var(--text-secondary)" }}>Sản phẩm</th>
              <th scope="col" style={{ padding: "10px 12px", textAlign: "right", fontSize: 12, color: "var(--text-secondary)", width: 110 }}>Số lượng</th>
              {showPrice && <th scope="col" style={{ padding: "10px 12px", textAlign: "right", fontSize: 12, color: "var(--text-secondary)", width: 140 }}>Đơn giá</th>}
              {showPrice && <th scope="col" style={{ padding: "10px 12px", textAlign: "right", fontSize: 12, color: "var(--text-secondary)", width: 140 }}>Thành tiền</th>}
              <th scope="col" style={{ padding: "10px 12px", width: 52 }}><span className="sr-only">Xóa</span></th>
            </tr>
          </thead>
          <tbody>
            {items.map((row, idx) => (
              <tr key={idx} style={{ borderBottom: "1px solid var(--border)" }}>
                <td style={{ padding: "8px 10px" }}>
                  <GlassSelect aria-label={`Sản phẩm dòng ${idx + 1}`} value={row.ProductID} onChange={e => updateRow(idx, { ProductID: e.target.value })}>
                    <option value="">-- Chọn sản phẩm --</option>
                    {products.map(p => <option key={p.ProductID} value={p.ProductID}>{p.ProductName}</option>)}
                  </GlassSelect>
                </td>
                <td style={{ padding: "8px 10px" }}>
                  <GlassInput aria-label={`Số lượng dòng ${idx + 1}`} type="number" min="1" value={row.Quantity} onChange={e => updateRow(idx, { Quantity: Number(e.target.value) })} style={{ textAlign: "right" }} />
                </td>
                {showPrice && (
                  <td style={{ padding: "8px 10px" }}>
                    <GlassInput aria-label={`Đơn giá dòng ${idx + 1}`} type="number" min="0" value={row.UnitPrice ?? 0} onChange={e => updateRow(idx, { UnitPrice: Number(e.target.value) })} style={{ textAlign: "right" }} />
                  </td>
                )}
                {showPrice && (
                  <td className="tabular-nums" style={{ padding: "8px 10px", textAlign: "right", fontWeight: 600 }}>
                    {fmtVnd((Number(row.Quantity) || 0) * (Number(row.UnitPrice) || 0))}
                  </td>
                )}
                <td style={{ padding: "8px 10px", textAlign: "center" }}>
                  <button type="button" className="btn-danger" aria-label={`Xóa dòng ${idx + 1}`} disabled={items.length <= 1} onClick={() => removeRow(idx)} style={{ padding: "4px 8px", minHeight: 30 }}>✕</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div style={{ padding: "10px 12px", background: "var(--surface-subtle)", display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
        <button type="button" className="btn-ghost" onClick={addRow} style={{ fontSize: 12, padding: "5px 12px" }}>{addLabel}</button>
        <div className="tabular-nums" style={{ fontSize: 13, color: "var(--text-secondary)", fontWeight: 600 }}>
          Tổng SL: {totalQty}{showPrice ? ` · Tổng tiền: ${fmtVnd(totalAmt)}` : ""}
        </div>
      </div>
    </div>
  );
};
