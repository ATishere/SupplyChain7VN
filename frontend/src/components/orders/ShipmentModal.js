import { useState, useEffect, useCallback } from "react";
import { apiFetch, apiPost, apiPatch } from "../../api/client";
import { Modal, Spinner, GlassInput, askConfirm, showToast } from "../ui";
import { Tag, Notice, boxStyle, muted } from "../ui/notice";
import { fmtVnd } from "../../utils/format";

const STATE = {
  NotShipped: ["Chưa giao", "neutral"], PartiallyShipped: ["Giao một phần", "warning"],
  Shipped: ["Đã xuất hết", "info"], Delivered: ["Đã giao xong", "success"],
};
const STATUS = {
  Draft: ["Nháp", "neutral"], Picking: ["Đang soạn hàng", "info"], Packed: ["Đã đóng gói", "info"],
  Dispatched: ["Đã xuất kho", "warning"], Delivered: ["Đã giao", "success"], Cancelled: ["Đã hủy", "neutral"],
};
const NEXT = {
  Draft: ["Picking", "Bắt đầu soạn"], Picking: ["Packed", "Đã đóng gói"],
  Packed: ["Dispatched", "Xuất kho"], Dispatched: ["Delivered", "Xác nhận đã giao"],
};
const OPEN = ["Draft", "Picking", "Packed"];
const Status = ({ of: map, value }) => <Tag tone={map[value]?.[1]}>{map[value]?.[0] || value}</Tag>;

// Admin lập và chuyển đợt giao; khách/tổ chức chỉ xem (server không trả kho, lịch sử nội bộ).
export const ShipmentModal = ({ order, isAdmin, onClose, onChanged }) => {
  const [view, setView] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [qty, setQty] = useState({});
  const [reason, setReason] = useState("");

  const load = useCallback(
    () => apiFetch(`/orders/${order.OrderID}/shipments`).then(setView)
      .catch(e => setError(e.message || "Không tải được đợt giao.")),
    [order.OrderID]);
  useEffect(() => { load(); }, [load]);

  const act = async (call, done) => {
    setBusy(true);
    setError("");
    try {
      await call();
      showToast(done);
      setQty({});
      setReason("");
      onChanged?.();
    } catch (e) {
      setError(e.message || "Thao tác thất bại.");
    }
    await load();
    setBusy(false);
  };

  const names = Object.fromEntries((view?.Lines || []).map(l => [l.LineNo, l.ProductName]));
  const plannable = view?.Plannable || [];
  const warehouses = [...new Set(plannable.map(p => p.WarehouseID))];
  const active = ["Accepted", "Processing"].includes(view?.OrderStatus);
  const shippedSome = (view?.Lines || []).some(l => l.Shipped > 0);

  const plan = (warehouse) => {
    const items = plannable.filter(p => p.WarehouseID === warehouse)
      .map(p => ({ LineNo: p.LineNo, Quantity: Number(qty[`${warehouse}/${p.LineNo}`] ?? p.Quantity) }))
      .filter(i => i.Quantity > 0);
    act(() => apiPost(`/orders/${order.OrderID}/shipments`, { WarehouseID: warehouse, Items: items }), "Đã lập đợt giao.");
  };

  const move = async (shipment, status, extra = {}) => {
    if (status === "Dispatched" && !await askConfirm(`Xuất kho đợt ${shipment.ShipmentID}? Tồn kho sẽ bị trừ và đợt này không hủy được nữa.`)) return;
    act(() => apiPatch(`/shipments/${shipment.ShipmentID}/status`, { Status: status, ...extra }), "Đã cập nhật đợt giao.");
  };

  const closeShort = async () => {
    if (!await askConfirm(`Đóng phần còn lại của đơn ${order.OrderID}? Hàng chưa xuất được nhả và không giao nữa.`, { danger: true })) return;
    act(() => apiPost(`/orders/${order.OrderID}/close-short`, { Reason: reason.trim() }), "Đã đóng phần còn lại.");
  };

  return (
    <Modal title={`Đợt giao · ${order.OrderID}`} onClose={onClose} wide>
      <div style={{ display: "grid", gap: 12 }}>
        {error && <Notice tone="danger" role="alert">{error}</Notice>}
        {!view && !error && <Spinner />}
        {view && (
          <>
            <div><Status of={STATE} value={view.State} /></div>
            {view.Lines.map(l => (
              <div key={l.LineNo} style={{ ...boxStyle, fontSize: 13 }}>
                <b>{l.ProductName || l.ProductID}</b>
                <div style={muted}>Đặt {l.Ordered} · đã xuất {l.Shipped} · đang chuẩn bị {l.Planned} · {view.Closure ? "không giao" : "còn lại"} {l.Remaining}</div>
              </div>
            ))}
            {view.Closure && (
              <Notice tone="neutral">
                Đã đóng phần còn lại. Lý do: {view.Closure.Reason}. Giảm trừ {fmtVnd(view.Closure.ReducedSubtotal + view.Closure.ReducedVat)} (gồm VAT).
              </Notice>
            )}

            {view.Shipments.map(s => (
              <div key={s.ShipmentID} style={{ ...boxStyle, display: "grid", gap: 6 }}>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", fontSize: 13 }}>
                  <b>{s.ShipmentID}</b>{s.WarehouseID && <span>kho {s.WarehouseID}</span>}<Status of={STATUS} value={s.Status} />
                </div>
                <div style={muted}>{s.Items.map(i => `${names[i.LineNo] || `Dòng ${i.LineNo}`} × ${i.Quantity}`).join(", ")}</div>
                {isAdmin && (NEXT[s.Status] || OPEN.includes(s.Status)) && (
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                    {NEXT[s.Status] && (
                      <button type="button" className="btn-primary" disabled={busy} onClick={() => move(s, NEXT[s.Status][0])} style={{ padding: "5px 12px", fontSize: 12 }}>
                        {NEXT[s.Status][1]}
                      </button>
                    )}
                    {OPEN.includes(s.Status) && (
                      <button type="button" className="btn-danger" disabled={busy || !reason.trim()} title="Nhập lý do ở ô bên dưới" onClick={() => move(s, "Cancelled", { Reason: reason.trim() })} style={{ padding: "5px 12px", fontSize: 12 }}>
                        Hủy đợt
                      </button>
                    )}
                  </div>
                )}
              </div>
            ))}

            {isAdmin && warehouses.map(w => (
              <div key={w} style={{ ...boxStyle, display: "grid", gap: 8 }}>
                <b style={{ fontSize: 13 }}>Đợt mới từ kho {w}</b>
                {plannable.filter(p => p.WarehouseID === w).map(p => (
                  <label key={p.LineNo} style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 13 }}>
                    <span style={{ flex: 1 }}>{names[p.LineNo]} (tối đa {p.Quantity})</span>
                    <GlassInput type="number" min={0} max={p.Quantity} aria-label={`Số lượng dòng ${p.LineNo} kho ${w}`}
                      value={qty[`${w}/${p.LineNo}`] ?? p.Quantity} onChange={e => setQty({ ...qty, [`${w}/${p.LineNo}`]: e.target.value })} style={{ width: 100 }} />
                  </label>
                ))}
                <div><button type="button" className="btn-teal" disabled={busy} onClick={() => plan(w)}>Lập đợt giao từ {w}</button></div>
              </div>
            ))}

            {isAdmin && active && (
              <div style={{ display: "grid", gap: 8 }}>
                <GlassInput aria-label="Lý do hủy đợt hoặc đóng đơn" placeholder="Lý do (bắt buộc khi hủy đợt hoặc đóng phần còn lại)" maxLength={255} value={reason} onChange={e => setReason(e.target.value)} />
                {shippedSome && (
                  <div><button type="button" className="btn-danger" disabled={busy || !reason.trim()} onClick={closeShort}>Đóng phần còn lại</button></div>
                )}
              </div>
            )}
          </>
        )}
        <div><button type="button" className="btn-ghost" onClick={onClose}>Đóng</button></div>
      </div>
    </Modal>
  );
};
