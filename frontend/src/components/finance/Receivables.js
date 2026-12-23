import { useState, useEffect, useCallback } from "react";
import { apiFetch, apiPost } from "../../api/client";
import { GlassCard, EmptyState, Modal, Spinner, GlassInput, GlassSelect, Label, showToast } from "../ui";
import { Tag, Notice, boxStyle, muted } from "../ui/notice";
import { PageHeader } from "../layout/PageHeader";
import { GatewayTransactions } from "./PayOnline";

const METHODS = { BANK_TRANSFER: "Chuyển khoản", CASH: "Tiền mặt", EWALLET: "Ví điện tử", VNPAY: "VNPay" };
const money = (n) => `${Number(n || 0).toLocaleString("vi-VN")} ₫`;
// Một khóa cho một lần mở hộp thoại: bấm lại hay mạng gửi lại không tạo bút toán thứ hai.
const newKey = () => `ui-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;

const PayModal = ({ invoice, onClose, onSaved }) => {
  const [key] = useState(newKey);
  const [amount, setAmount] = useState(String(invoice.Outstanding));
  const [method, setMethod] = useState("BANK_TRANSFER");
  const [reference, setReference] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const save = async () => {
    setBusy(true);
    try {
      await apiPost(`/invoices/${invoice.InvoiceNo}/payments`,
        { Amount: Number(amount), Method: method, ReferenceNo: reference.trim(), ClientKey: key });
      showToast("Đã ghi thu.");
      onSaved();
    } catch (e) { setError(e.message || "Không ghi được."); setBusy(false); }
  };
  return (
    <Modal title={`Thu tiền · ${invoice.InvoiceNo}`} onClose={onClose}>
      <div style={{ display: "grid", gap: 12 }}>
        {error && <Notice tone="danger" role="alert">{error}</Notice>}
        <div style={muted}>Còn phải thu {money(invoice.Outstanding)}.</div>
        <div><Label>SỐ TIỀN</Label>
          <GlassInput aria-label="Số tiền" type="number" min="0" value={amount} onChange={e => setAmount(e.target.value)} style={{ width: "100%" }} />
        </div>
        <div><Label>PHƯƠNG THỨC</Label>
          <GlassSelect aria-label="Phương thức" value={method} onChange={e => setMethod(e.target.value)} style={{ width: "100%" }}>
            {Object.entries(METHODS).filter(([value]) => value !== "VNPAY").map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </GlassSelect>
        </div>
        <div><Label>SỐ THAM CHIẾU</Label>
          <GlassInput aria-label="Số tham chiếu" maxLength={60} value={reference} onChange={e => setReference(e.target.value)} style={{ width: "100%" }} />
        </div>
        <div style={{ display: "flex", justifyContent: "flex-end" }}>
          <button type="button" className="btn-primary" disabled={busy || !(Number(amount) > 0)} onClick={save}>Ghi thu</button>
        </div>
      </div>
    </Modal>
  );
};

const PaymentsModal = ({ invoice, onClose, onSaved }) => {
  const [voiding, setVoiding] = useState(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const confirm = async () => {
    try {
      await apiPost(`/payments/${voiding}/void`, { Reason: reason.trim() });
      showToast("Đã hủy bút toán thu.");
      onSaved();
    } catch (e) { setError(e.message || "Không hủy được."); }
  };
  return (
    <Modal title={`Bút toán thu · ${invoice.InvoiceNo}`} onClose={onClose}>
      <div style={{ display: "grid", gap: 10 }}>
        {error && <Notice tone="danger" role="alert">{error}</Notice>}
        {invoice.Payments.map(p => (
          <div key={p.PaymentID} style={{ ...boxStyle, display: "grid", gap: 6 }}>
            <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
              <strong>{money(p.Amount)}</strong>
              <span style={muted}>{METHODS[p.Method] || p.Method}{p.ReferenceNo ? ` · ${p.ReferenceNo}` : ""}{p.PaidAt ? ` · ${String(p.PaidAt).slice(0, 10)}` : ""}</span>
              {p.Status === "Void" ? <Tag tone="danger">Đã hủy</Tag>
                : p.Method !== "VNPAY" && <button type="button" className="btn-danger" onClick={() => { setVoiding(p.PaymentID); setReason(""); }}>Hủy bút toán</button>}
            </div>
            {p.VoidReason && <div style={muted}>Lý do hủy: {p.VoidReason}</div>}
            {voiding === p.PaymentID && (
              <div style={{ display: "flex", gap: 8 }}>
                <GlassInput aria-label="Lý do hủy" placeholder="Lý do hủy" maxLength={255} value={reason} onChange={e => setReason(e.target.value)} style={{ flex: 1 }} />
                <button type="button" className="btn-danger" disabled={!reason.trim()} onClick={confirm}>Xác nhận hủy</button>
              </div>
            )}
          </div>
        ))}
      </div>
    </Modal>
  );
};

export const Receivables = () => {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  const [paying, setPaying] = useState(null);
  const [viewing, setViewing] = useState(null);
  const load = useCallback(async () => {
    try { setRows(await apiFetch("/receivables")); setError(""); }
    catch (e) { setError(e.message || "Không tải được công nợ."); }
  }, []);
  useEffect(() => { load(); }, [load]);
  const saved = () => { setPaying(null); setViewing(null); load(); };
  const outstanding = (rows || []).reduce((sum, r) => sum + Number(r.Outstanding || 0), 0);
  return (
    <div style={{ display: "grid", gap: 16 }}>
      <PageHeader crumb="BÁN HÀNG" title="Công nợ phải thu"
        sub={rows ? `Còn phải thu ${money(outstanding)} trên ${rows.length} hóa đơn nội bộ` : "Hóa đơn nội bộ, không phải hóa đơn điện tử"} />
      {error && <Notice tone="danger" role="alert">{error} <button type="button" className="btn-ghost" onClick={load}>Thử lại</button></Notice>}
      {!rows && !error && <Spinner />}
      {rows && rows.length === 0 && <GlassCard><EmptyState title="Chưa có hóa đơn" sub="Hóa đơn được lập khi duyệt đơn hàng." /></GlassCard>}
      {rows && rows.map(r => (
        <GlassCard key={r.InvoiceNo} style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "center", justifyContent: "space-between" }}>
          <div>
            <div style={{ fontWeight: 600 }}>{r.InvoiceNo} · {r.OrderID}</div>
            <div style={muted}>{r.CustomerName} · {r.IssueDate}</div>
          </div>
          <div style={muted}>Phải thu {money(r.Receivable)} · Đã thu {money(r.Paid)} · Còn {money(r.Outstanding)}</div>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            {r.Status === "Cancelled" ? <Tag tone="danger">Đã hủy</Tag>
              : Number(r.Outstanding) <= 0 ? <Tag tone="success">Đã thu đủ</Tag>
                : <button type="button" className="btn-primary" onClick={() => setPaying(r)}>Thu tiền</button>}
            {r.Payments.length > 0 && <button type="button" className="btn-ghost" onClick={() => setViewing(r)}>Bút toán ({r.Payments.length})</button>}
          </div>
        </GlassCard>
      ))}
      <GatewayTransactions onChanged={load} />
      {paying && <PayModal invoice={paying} onClose={() => setPaying(null)} onSaved={saved} />}
      {viewing && <PaymentsModal invoice={viewing} onClose={() => setViewing(null)} onSaved={saved} />}
    </div>
  );
};
