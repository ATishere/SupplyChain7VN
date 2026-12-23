import { useState, useEffect, useCallback } from "react";
import { apiFetch, apiPost } from "../../api/client";
import { GlassCard, Modal, Spinner, showToast } from "../ui";
import { Tag, Notice, muted } from "../ui/notice";

const SANDBOX = "https://sandbox.vnpayment.vn/";
const STATUS = { Pending: ["Đang chờ", "warning"], Success: ["Đã thanh toán", "success"], Failed: ["Không thành công", "danger"],
  Expired: ["Hết hạn", "neutral"], Review: ["Cần kiểm tra", "info"] };
const money = (n) => `${Number(n || 0).toLocaleString("vi-VN")} ₫`;
const row = { display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", justifyContent: "space-between" };
const StatusTag = ({ status }) => { const [label, tone] = STATUS[status] || [status, "neutral"]; return <Tag tone={tone}>{label}</Tag>; };

const PayModal = ({ orderId, onClose, go }) => {
  const [state, setState] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    apiFetch(`/orders/${orderId}/payment`).then(setState).catch(e => setError(e.message || "Không tải được."));
  }, [orderId]);
  const pay = async () => {
    setBusy(true);
    try {
      const { PaymentUrl } = await apiPost(`/orders/${orderId}/pay`, {});
      if (!String(PaymentUrl).startsWith(SANDBOX)) throw new Error("Địa chỉ thanh toán không hợp lệ.");
      go(PaymentUrl);
    } catch (e) { setError(e.message || "Không tạo được thanh toán."); setBusy(false); }
  };
  return (
    <Modal title={`Thanh toán · ${orderId}`} onClose={onClose}>
      <div style={{ display: "grid", gap: 10 }}>
        <Notice tone="info">Môi trường thử nghiệm VNPay: không trừ tiền thật.</Notice>
        {error && <Notice tone="danger" role="alert">{error}</Notice>}
        {!state && !error && <Spinner />}
        {state && (
          <>
            <div style={row}>
              <strong>Còn phải trả {money(state.Outstanding)}</strong>
              <span style={muted}>{state.InvoiceNo}</span>
            </div>
            {!state.Enabled && <div style={muted}>Thanh toán trực tuyến chưa được bật. Vui lòng chuyển khoản.</div>}
            {state.Enabled && Number(state.Outstanding) > 0 &&
              <button type="button" className="btn-primary" disabled={busy} onClick={pay}>Thanh toán qua VNPay</button>}
            {state.Transactions.map(t => (
              <div key={t.TxnRef} style={row}>
                <span style={muted}>{t.TxnRef} · {money(t.Amount)}</span>
                <StatusTag status={t.Status} />
              </div>
            ))}
          </>
        )}
      </div>
    </Modal>
  );
};

export const PayButton = ({ orderId, style, go = (url) => window.location.assign(url) }) => {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="btn-ghost" style={style} onClick={() => setOpen(true)}>Thanh toán</button>
      {open && <PayModal orderId={orderId} go={go} onClose={() => setOpen(false)} />}
    </>
  );
};

// Trang VNPay chuyển về. Chỉ dùng mã giao dịch trên URL; trạng thái luôn đọc từ máy chủ.
export const PaymentReturn = ({ txnRef, onClose }) => {
  const [txn, setTxn] = useState(null);
  const [error, setError] = useState("");
  const load = useCallback(() => {
    apiFetch(`/payments/vnpay/result/${encodeURIComponent(txnRef)}`)
      .then(t => { setTxn(t); setError(""); }).catch(e => setError(e.message || "Không tải được."));
  }, [txnRef]);
  useEffect(() => { load(); }, [load]);
  return (
    <div style={{ maxWidth: 440, margin: "60px auto", padding: 16 }}>
      <GlassCard style={{ display: "grid", gap: 12 }}>
        <h1 style={{ fontSize: 18, margin: 0 }}>Kết quả thanh toán</h1>
        {error && <Notice tone="danger" role="alert">{error} Nếu đã hết phiên, hãy đăng nhập lại và xem ở đơn hàng.</Notice>}
        {!txn && !error && <Spinner />}
        {txn && (
          <>
            <div style={row}><strong>{money(txn.Amount)}</strong><StatusTag status={txn.Status} /></div>
            <div style={muted}>Đơn {txn.OrderID} · Hóa đơn {txn.InvoiceNo} · Mã {txn.TxnRef}</div>
            {txn.Status === "Pending" && <div style={muted}>Đang chờ VNPay xác nhận. Tiền chỉ được ghi khi có xác nhận.</div>}
          </>
        )}
        <div style={row}>
          <button type="button" className="btn-ghost" onClick={load}>Kiểm tra lại</button>
          <button type="button" className="btn-primary" onClick={onClose}>Về ứng dụng</button>
        </div>
      </GlassCard>
    </div>
  );
};

export const GatewayTransactions = ({ onChanged }) => {
  const [rows, setRows] = useState([]);
  const [error, setError] = useState("");
  const load = useCallback(() => {
    apiFetch("/payments/vnpay/transactions").then(d => setRows(Array.isArray(d) ? d : []))
      .catch(e => setError(e.message || "Không tải được giao dịch."));
  }, []);
  useEffect(() => { load(); }, [load]);
  const reconcile = async (t) => {
    try {
      const { Status } = await apiPost(`/payments/vnpay/transactions/${t.TxnRef}/reconcile`, {});
      showToast(`Đối soát ${t.TxnRef}: ${(STATUS[Status] || [Status])[0]}.`);
      setError(""); load(); onChanged();
    } catch (e) { setError(e.message || "Không đối soát được."); }
  };
  if (!rows.length && !error) return null;
  return (
    <GlassCard style={{ display: "grid", gap: 10 }}>
      <strong>Giao dịch VNPay (thử nghiệm)</strong>
      {error && <Notice tone="danger" role="alert">{error}</Notice>}
      {rows.map(t => (
        <div key={t.TxnRef} style={row}>
          <span style={muted}>{t.TxnRef} · {t.InvoiceNo} · {t.CustomerName} · {money(t.Amount)}{t.Note ? ` · ${t.Note}` : ""}</span>
          <span style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <StatusTag status={t.Status} />
            {t.Status !== "Success" && <button type="button" className="btn-ghost" onClick={() => reconcile(t)}>Đối soát</button>}
          </span>
        </div>
      ))}
    </GlassCard>
  );
};
