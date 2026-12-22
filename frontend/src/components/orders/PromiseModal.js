import { useState, useEffect } from "react";
import { apiFetch } from "../../api/client";
import { Modal, Spinner } from "../ui";
import { Tag, Notice, boxStyle, muted } from "../ui/notice";
import { fmtDay, PROMISE_STATE } from "../../utils/promise";

// Khách/tổ chức: chỉ ngày của đơn mình, không có nguồn hàng hay lý do nội bộ.
export const PromiseModal = ({ order, products = [], onClose }) => {
  const [view, setView] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    apiFetch(`/orders/${order.OrderID}/promise`)
      .then(v => { if (!cancelled) setView(v); })
      .catch(e => { if (!cancelled) setError(e.message || "Không tải được ngày giao."); });
    return () => { cancelled = true; };
  }, [order.OrderID]);

  const lines = (view?.Lines || []).filter(l => l.Status !== "Void");

  return (
    <Modal title={`Ngày giao · ${order.OrderID}`} onClose={onClose}>
      <div style={{ display: "grid", gap: 12 }}>
        {error && <Notice tone="danger" role="alert">{error}</Notice>}
        {!view && !error && <Spinner />}
        {view && (
          <>
            {view.RequestedDate && <div style={{ fontSize: 13 }}>Ngày bạn muốn nhận: <b>{fmtDay(view.RequestedDate)}</b></div>}
            {!lines.length && <Notice tone="neutral">Đơn này không còn lịch giao.</Notice>}
            {lines.map(l => {
              const state = PROMISE_STATE[l.Status] || PROMISE_STATE.NotPromised;
              return (
                <div key={l.LineNo} style={{ ...boxStyle, display: "grid", gap: 4 }}>
                  <div style={{ fontSize: 13, fontWeight: 600 }}>{products.find(p => p.ProductID === l.ProductID)?.ProductName || l.ProductID} · SL {l.Quantity}</div>
                  <div><Tag tone={state.tone}>{state.label}</Tag></div>
                  {l.PromisedDate && <div>Ngày giao đã hứa: <b>{fmtDay(l.PromisedDate)}</b></div>}
                  {l.Status === "NeedsReconfirmation" && l.LastPromisedDate && (
                    <div style={muted}>Ngày đã báo trước đó ({fmtDay(l.LastPromisedDate)}) không còn chắc chắn. Chúng tôi sẽ cập nhật sau khi xác nhận lại.</div>
                  )}
                </div>
              );
            })}
          </>
        )}
        <div><button type="button" className="btn-ghost" onClick={onClose}>Đóng</button></div>
      </div>
    </Modal>
  );
};
