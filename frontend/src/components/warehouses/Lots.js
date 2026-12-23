import { useState, useEffect, useCallback } from "react";
import { apiFetch, apiPost, apiPatch } from "../../api/client";
import { Modal, Spinner, GlassInput, GlassSelect, Label, showToast } from "../ui";
import { Tag, Notice, boxStyle, muted } from "../ui/notice";

export const isTracked = (product) => Boolean(product?.TrackingMode && product.TrackingMode !== "none");

/** Mỗi dòng một lô: "MÃ, số lượng, hạn (YYYY-MM-DD)". Serial không ghi số lượng: "SERIAL, hạn". */
export const parseLots = (text, serial) => String(text || "").split("\n").map(l => l.trim()).filter(Boolean).map(line => {
  const [code, ...rest] = line.split(",").map(x => x.trim());
  const date = rest.find(x => /^\d{4}-\d{2}-\d{2}$/.test(x));
  const count = rest.find(x => /^\d+$/.test(x));
  return { Code: code, Quantity: serial ? 1 : Number(count || 0), ...(date ? { ExpiryDate: date } : {}) };
});

export const lotHint = (product) => {
  if (!product) return "MÃ, số lượng (serial: chỉ ghi mã)";
  const date = product.HasExpiry ? ", 2027-12-31" : "";
  return product.TrackingMode === "serial" ? `Mỗi dòng một serial: SN001${date}` : `Mỗi dòng một lô: LO001, 10${date}`;
};

export const LotTextarea = ({ label, value, onChange, placeholder }) => (
  <textarea className="glass-input" aria-label={label} rows={3} value={value} placeholder={placeholder}
    onChange={e => onChange(e.target.value)} style={{ width: "100%", resize: "vertical" }} />
);

export const TrackingModal = ({ product, onClose, onSaved }) => {
  const [mode, setMode] = useState(product.TrackingMode || "none");
  const [expiry, setExpiry] = useState(Boolean(product.HasExpiry));
  const [error, setError] = useState("");
  const save = async () => {
    try {
      await apiPatch(`/products/${product.ProductID}/tracking`, { Mode: mode, HasExpiry: mode !== "none" && expiry });
      showToast("Đã đổi cách theo dõi.");
      onSaved();
    } catch (e) { setError(e.message || "Không đổi được."); }
  };
  return (
    <Modal title={`Theo dõi lô · ${product.ProductName}`} onClose={onClose}>
      <div style={{ display: "grid", gap: 12 }}>
        {error && <Notice tone="danger" role="alert">{error}</Notice>}
        <div style={muted}>Chỉ đổi được khi sản phẩm không còn tồn kho.</div>
        <div><Label>CÁCH THEO DÕI</Label>
          <GlassSelect aria-label="Cách theo dõi" value={mode} onChange={e => setMode(e.target.value)} style={{ width: "100%" }}>
            <option value="none">Không theo dõi</option>
            <option value="lot">Theo lô</option>
            <option value="serial">Theo số serial</option>
          </GlassSelect>
        </div>
        {mode !== "none" && (
          <label style={{ fontSize: 13, display: "flex", gap: 8, alignItems: "center" }}>
            <input type="checkbox" checked={expiry} onChange={e => setExpiry(e.target.checked)} /> Có hạn dùng
          </label>
        )}
        <div style={{ display: "flex", gap: 10 }}>
          <button type="button" className="btn-primary" onClick={save}>Lưu</button>
          <button type="button" className="btn-ghost" onClick={onClose}>Hủy</button>
        </div>
      </div>
    </Modal>
  );
};

const STATUS = { Expired: ["danger", "Hết hạn"], Expiring: ["warning", "Sắp hết hạn"], OK: ["neutral", "Còn hạn"] };
const MOVES = { GoodsReceipt: "Nhận hàng", SalesIssue: "Xuất bán", SalesReturn: "Khách trả", ManualAdjustment: "Hủy / điều chỉnh", StocktakeAdjustment: "Kiểm kê", IssueReversal: "Hoàn kho" };

export const LotsModal = ({ onClose, onChanged }) => {
  const [lots, setLots] = useState(null);
  const [error, setError] = useState("");
  const [target, setTarget] = useState(null);          // lô đang hủy hàng
  const [form, setForm] = useState({ Quantity: "", Reason: "" });
  const [trace, setTrace] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => apiFetch("/lots").then(setLots).catch(e => setError(e.message || "Không tải được lô.")), []);
  useEffect(() => { load(); }, [load]);

  const writeOff = async () => {
    setBusy(true);
    setError("");
    try {
      await apiPost("/lots/write-off", {
        ProductID: target.ProductID, WarehouseID: target.WarehouseID, LotCode: target.LotCode,
        Quantity: Number(form.Quantity), Reason: form.Reason,
      });
      showToast("Đã hủy hàng.");
      setTarget(null);
      await load();
      if (onChanged) onChanged();
    } catch (e) { setError(e.message || "Hủy hàng thất bại."); }
    setBusy(false);
  };
  const showTrace = async (lot) => {
    try {
      const rows = await apiFetch(`/lots/trace?ProductID=${encodeURIComponent(lot.ProductID)}&LotCode=${encodeURIComponent(lot.LotCode)}`);
      setTrace({ lot, rows });
    } catch (e) { setError(e.message || "Không truy vết được."); }
  };

  return (
    <Modal title="Lô, serial và hạn dùng" onClose={onClose} wide>
      <div style={{ display: "grid", gap: 10 }}>
        {error && <Notice tone="danger" role="alert">{error}</Notice>}
        {!lots && !error && <Spinner />}
        {lots && !lots.length && <div style={muted}>Chưa có lô nào còn tồn.</div>}
        {(lots || []).map(l => {
          const key = `${l.ProductID}|${l.LotCode}|${l.WarehouseID}`;
          const [tone, text] = STATUS[l.Status];
          return (
            <div key={key} style={{ ...boxStyle, display: "grid", gap: 6 }}>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", fontSize: 13 }}>
                <b>{l.LotCode}</b> <span>{l.ProductName}</span>
                <span style={muted}>{l.WarehouseID} · còn {l.Quantity}{l.ExpiryDate ? ` · hạn ${l.ExpiryDate}` : ""}</span>
                {l.ExpiryDate && <Tag tone={tone}>{text}</Tag>}
                <span style={{ marginLeft: "auto", display: "flex", gap: 6 }}>
                  <button type="button" className="btn-ghost" style={{ padding: "3px 10px", fontSize: 12 }} onClick={() => showTrace(l)}>Truy vết</button>
                  <button type="button" className="btn-danger" style={{ padding: "3px 10px", fontSize: 12 }}
                    onClick={() => { setTarget(l); setForm({ Quantity: String(l.Quantity), Reason: l.Status === "Expired" ? "Hết hạn" : "" }); }}>Hủy hàng</button>
                </span>
              </div>
              {target && key === `${target.ProductID}|${target.LotCode}|${target.WarehouseID}` && (
                <div style={{ display: "grid", gridTemplateColumns: "90px 1fr auto", gap: 8 }}>
                  <GlassInput type="number" min={1} max={l.Quantity} aria-label="Số lượng hủy" value={form.Quantity} onChange={e => setForm({ ...form, Quantity: e.target.value })} />
                  <GlassInput aria-label="Lý do hủy" placeholder="Lý do" maxLength={200} value={form.Reason} onChange={e => setForm({ ...form, Reason: e.target.value })} />
                  <button type="button" className="btn-danger" disabled={busy || !form.Reason.trim() || !(Number(form.Quantity) > 0)} onClick={writeOff}>Xác nhận hủy</button>
                </div>
              )}
              {trace && key === `${trace.lot.ProductID}|${trace.lot.LotCode}|${trace.lot.WarehouseID}` && (
                <div style={muted}>
                  {trace.rows.map((t, i) => (
                    <div key={i}>{MOVES[t.Type] || t.Type} {t.Quantity > 0 ? `+${t.Quantity}` : t.Quantity} · {t.WarehouseID}{t.Reference ? ` · ${t.Reference}` : ""}{t.OrderID ? ` · đơn ${t.OrderID}` : ""}</div>
                  ))}
                </div>
              )}
            </div>
          );
        })}
        <div><button type="button" className="btn-ghost" onClick={onClose}>Đóng</button></div>
      </div>
    </Modal>
  );
};
