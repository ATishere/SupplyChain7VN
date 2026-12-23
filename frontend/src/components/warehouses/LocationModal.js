import { useState, useEffect, useCallback, useRef } from "react";
import { apiFetch, apiPost, apiPatch } from "../../api/client";
import { Modal, Spinner, GlassInput, GlassSelect, Label, showToast } from "../ui";
import { Tag, Notice, boxStyle, muted } from "../ui/notice";

const newKey = () => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
const place = (l) => [["Khu", l.Zone], ["Dãy", l.Aisle], ["Kệ", l.Rack], ["Tầng", l.Shelf]]
  .filter(([, v]) => v).map(([k, v]) => `${k} ${v}`).join(" · ");
const EMPTY = { Code: "", Zone: "", Aisle: "", Rack: "", Shelf: "" };
const stockKey = (s) => s.LotCode ? `${s.ProductID}|${s.LotCode}` : s.ProductID;
const lotText = (s) => s.LotCode ? ` · lô ${s.LotCode}${s.ExpiryDate ? ` (hạn ${s.ExpiryDate})` : ""}` : "";

export const LocationModal = ({ warehouse, onClose }) => {
  const base = `/warehouses/${warehouse.WarehouseID}`;
  const [locations, setLocations] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState(EMPTY);
  const [move, setMove] = useState({ Item: "", FromLocation: "", ToLocation: "", Quantity: "" });
  // Giữ nguyên khóa cho đến khi chuyển thành công, để bấm lại sau lỗi mạng không chuyển hai lần.
  const requestKey = useRef(newKey());

  const load = useCallback(
    () => apiFetch(`${base}/locations`).then(setLocations)
      .catch(e => setError(e.message || "Không tải được vị trí.")),
    [base]);
  useEffect(() => { load(); }, [load]);

  const act = async (call, done) => {
    setBusy(true);
    setError("");
    let ok = false;
    try {
      await call();
      showToast(done);
      ok = true;
    } catch (e) {
      setError(e.message || "Thao tác thất bại.");
    }
    await load();
    setBusy(false);
    return ok;
  };

  const add = async () => {
    if (await act(() => apiPost(`${base}/locations`, form), "Đã thêm vị trí.")) setForm(EMPTY);
  };
  const transfer = async () => {
    const { Item, ...rest } = move;
    const [ProductID, LotCode] = Item.split("|");
    const body = { ...rest, ProductID, ...(LotCode ? { LotCode } : {}), Quantity: Number(move.Quantity), RequestKey: requestKey.current };
    if (await act(() => apiPost(`${base}/transfers`, body), "Đã chuyển vị trí.")) {
      requestKey.current = newKey();
      setMove({ Item: "", FromLocation: "", ToLocation: "", Quantity: "" });
    }
  };
  const pick = (patch) => { requestKey.current = newKey(); setMove(m => ({ ...m, ...patch })); };

  const list = locations || [];
  const source = list.find(l => l.Code === move.FromLocation);
  const available = source?.Stock.find(s => stockKey(s) === move.Item)?.Quantity || 0;
  const quantity = Number(move.Quantity);
  const ready = move.Item && move.ToLocation && Number.isInteger(quantity) && quantity > 0 && quantity <= available;

  return (
    <Modal title={`Vị trí trong kho · ${warehouse.WarehouseName}`} onClose={onClose} wide>
      <div style={{ display: "grid", gap: 12 }}>
        {error && <Notice tone="danger" role="alert">{error}</Notice>}
        {!locations && !error && <Spinner />}
        {list.map(l => (
          <div key={l.Code} style={{ ...boxStyle, display: "grid", gap: 4 }}>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", fontSize: 13 }}>
              <b>{l.Code}</b>
              {l.Code === "DEFAULT" && <span style={muted}>khu nhận hàng mặc định</span>}
              {place(l) && <span style={muted}>{place(l)}</span>}
              {l.Status !== "Active" && <Tag tone="neutral">Đã tắt</Tag>}
              {l.Code !== "DEFAULT" && !l.Stock.length && (
                <button type="button" className="btn-ghost" disabled={busy} style={{ padding: "3px 10px", fontSize: 12, marginLeft: "auto" }}
                  onClick={() => act(() => apiPatch(`${base}/locations/${l.Code}`, { Status: l.Status === "Active" ? "Inactive" : "Active" }), "Đã cập nhật vị trí.")}>
                  {l.Status === "Active" ? "Tắt" : "Bật lại"}
                </button>
              )}
            </div>
            <div style={muted}>{l.Stock.length ? l.Stock.map(s => `${s.ProductName} (${s.ProductID})${lotText(s)} × ${s.Quantity}`).join(", ") : "Trống"}</div>
          </div>
        ))}

        {locations && (
          <>
            <div style={{ ...boxStyle, display: "grid", gap: 8 }}>
              <b style={{ fontSize: 13 }}>Chuyển hàng giữa hai vị trí</b>
              <div><Label>TỪ VỊ TRÍ</Label>
                <GlassSelect aria-label="Từ vị trí" value={move.FromLocation} onChange={e => pick({ FromLocation: e.target.value, Item: "" })} style={{ width: "100%" }}>
                  <option value="">— chọn —</option>
                  {list.filter(l => l.Stock.length).map(l => <option key={l.Code} value={l.Code}>{l.Code}</option>)}
                </GlassSelect>
              </div>
              <div><Label>SẢN PHẨM</Label>
                <GlassSelect aria-label="Sản phẩm" value={move.Item} onChange={e => pick({ Item: e.target.value })} style={{ width: "100%" }}>
                  <option value="">— chọn —</option>
                  {(source?.Stock || []).map(s => <option key={stockKey(s)} value={stockKey(s)}>{s.ProductName}{lotText(s)} (có {s.Quantity})</option>)}
                </GlassSelect>
              </div>
              <div><Label>ĐẾN VỊ TRÍ</Label>
                <GlassSelect aria-label="Đến vị trí" value={move.ToLocation} onChange={e => pick({ ToLocation: e.target.value })} style={{ width: "100%" }}>
                  <option value="">— chọn —</option>
                  {list.filter(l => l.Status === "Active" && l.Code !== move.FromLocation).map(l => <option key={l.Code} value={l.Code}>{l.Code}</option>)}
                </GlassSelect>
              </div>
              <div><Label>SỐ LƯỢNG</Label>
                <GlassInput type="number" min={1} max={available} aria-label="Số lượng chuyển" value={move.Quantity} onChange={e => pick({ Quantity: e.target.value })} />
              </div>
              <div><button type="button" className="btn-primary" disabled={busy || !ready} onClick={transfer}>Chuyển</button></div>
            </div>

            <div style={{ ...boxStyle, display: "grid", gap: 8 }}>
              <b style={{ fontSize: 13 }}>Thêm vị trí</b>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(100px, 1fr))", gap: 8 }}>
                {[["Code", "Mã vị trí"], ["Zone", "Khu"], ["Aisle", "Dãy"], ["Rack", "Kệ"], ["Shelf", "Tầng"]].map(([k, label]) => (
                  <GlassInput key={k} aria-label={label} placeholder={label} maxLength={20} value={form[k]} onChange={e => setForm({ ...form, [k]: e.target.value })} />
                ))}
              </div>
              <div><button type="button" className="btn-teal" disabled={busy || !form.Code.trim()} onClick={add}>Thêm vị trí</button></div>
            </div>
          </>
        )}
        <div><button type="button" className="btn-ghost" onClick={onClose}>Đóng</button></div>
      </div>
    </Modal>
  );
};
