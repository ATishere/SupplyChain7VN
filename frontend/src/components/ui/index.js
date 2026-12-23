import { createPortal } from "react-dom";
import { useState, useEffect, useRef } from "react";
import { STATUS_VI } from "../../utils/format";
import { subscribeServerStatus } from "../../api/client";

let _uiSeq = 0;
const _modalStack = [];
const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export const Button = ({ variant = "primary", className = "", type = "button", children, ...props }) => {
  const cls = variant === "ghost" ? "btn-ghost" : variant === "danger" ? "btn-danger" : variant === "teal" ? "btn-teal" : "btn-primary";
  return <button type={type} className={`${cls} ${className}`.trim()} {...props}>{children}</button>;
};

export const GlassCard = ({ children, style: s = {}, gradient }) => (
  <div className="glass" style={{ padding: 24, position: "relative", overflow: "hidden", ...s }}>
    {children}
  </div>
);

export const Card3D = ({ children, style: s = {}, gradient }) => (
  <div className="glass card-3d" style={{ padding: 24, position: "relative", overflow: "hidden", ...s }}>
    {children}
  </div>
);

export const GlassInput = (props) => <input className="glass-input" {...props} />;
export const GlassSelect = ({ children, ...props }) => <select className="glass-input" {...props}>{children}</select>;

// Gắn nhãn với ô nhập liền sau nó trong cùng khối cha để bấm nhãn focus được ô và trình đọc màn hình đọc đúng tên ô.
export const Label = ({ children, htmlFor }) => {
  const ref = useRef(null);
  useEffect(() => {
    if (htmlFor) return;
    const lab = ref.current;
    const parent = lab && lab.parentElement;
    if (!parent) return;
    const field = [...parent.querySelectorAll("input, select, textarea")]
      .find(el => lab.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING);
    if (!field) return;
    if (!field.id) field.id = `fld-${++_uiSeq}`;
    lab.htmlFor = field.id;
  });
  return (
    <label ref={ref} htmlFor={htmlFor} style={{ fontSize: 11, color: "var(--text-muted)", letterSpacing: 0.6, display: "block", marginBottom: 6, fontWeight: 600 }}>
      {children}
    </label>
  );
};

export const ProfileRow = ({ label, value }) => (
  <div>
    <Label>{label}</Label>
    <div style={{ padding: "10px 14px", background: "var(--surface-subtle)", border: "1px solid var(--border)", borderRadius: 8, fontSize: 14, color: "var(--text)" }}>
      {value || "—"}
    </div>
  </div>
);

export const IdBadge = ({ id }) => (
  <span style={{ background: "var(--primary-soft)", color: "var(--primary-soft-text)", border: "1px solid var(--primary-soft-border)", borderRadius: 6, padding: "2px 8px", fontSize: 11, fontWeight: 600 }}>
    {id}
  </span>
);

export const Spinner = () => <div className="spinner" role="status" aria-label="Đang tải" />;

export const Modal = ({ title, onClose, children, wide }) => {
  const dialogRef = useRef(null);
  const closeRef = useRef(onClose);
  closeRef.current = onClose;
  const idRef = useRef(null);
  if (!idRef.current) idRef.current = `modal-title-${++_uiSeq}`;

  useEffect(() => {
    const el = dialogRef.current;
    const prev = document.activeElement;
    const token = {};
    _modalStack.push(token);
    if (el && !el.contains(document.activeElement)) el.focus();
    const onKey = (e) => {
      if (_modalStack[_modalStack.length - 1] !== token) return;
      if (e.key === "Escape") { e.preventDefault(); if (closeRef.current) closeRef.current(); return; }
      if (e.key !== "Tab" || !el) return;
      const items = [...el.querySelectorAll(FOCUSABLE)].filter(n => n.getClientRects().length > 0);
      if (!items.length) { e.preventDefault(); el.focus(); return; }
      const first = items[0], last = items[items.length - 1], active = document.activeElement;
      if (e.shiftKey && (active === first || active === el)) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && active === last) { e.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      const i = _modalStack.indexOf(token);
      if (i >= 0) _modalStack.splice(i, 1);
      if (prev && prev.focus && document.contains(prev)) prev.focus();
    };
  }, []);

  // Đưa ra document.body: trang có class fade-up giữ transform nên position:fixed bị tính theo khung trang.
  return createPortal(
    <div style={{ position: "fixed", inset: 0, background: "var(--backdrop)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000 }}>
      <div ref={dialogRef} role="dialog" aria-modal="true" aria-labelledby={idRef.current} tabIndex={-1} className="glass fade-up"
        style={{ outline: "none", padding: 28, width: wide ? 900 : 620, maxWidth: "95vw", maxHeight: "90vh", overflowY: "auto", borderRadius: 12, boxShadow: "var(--shadow-lg)" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 22 }}>
          <span id={idRef.current} style={{ fontFamily: "var(--font-head)", fontSize: 20, fontWeight: 600, color: "var(--text)" }}>{title}</span>
          <button type="button" aria-label="Đóng" onClick={onClose}
            style={{ background: "var(--surface)", border: "1px solid var(--border-input)", color: "var(--text-secondary)", cursor: "pointer", borderRadius: 8, width: 32, height: 32, fontSize: 18, display: "flex", alignItems: "center", justifyContent: "center" }}>
            ×
          </button>
        </div>
        {children}
      </div>
    </div>,
    document.body
  );
};

const _confirmRef = { fn: null };
export const askConfirm = (message, opts = {}) => new Promise(resolve => {
  if (_confirmRef.fn) _confirmRef.fn({ message, resolve, ...opts });
  else resolve(window.confirm(message));
});

export const ConfirmHost = () => {
  const [req, setReq] = useState(null);
  _confirmRef.fn = setReq;
  if (!req) return null;
  const danger = req.danger ?? /hủy/i.test(req.message);
  const done = (ok) => { req.resolve(ok); setReq(null); };
  return (
    <Modal title={req.title || "Xác nhận"} onClose={() => done(false)}>
      <p style={{ fontSize: 14, lineHeight: 1.6, color: "var(--text-secondary)", marginBottom: 22 }}>{req.message}</p>
      <div style={{ display: "flex", justifyContent: "flex-end", gap: 10 }}>
        <button type="button" className="btn-ghost" autoFocus onClick={() => done(false)}>Quay lại</button>
        <button type="button" className={danger ? "btn-danger" : "btn-primary"} onClick={() => done(true)}>{req.confirmLabel || "Xác nhận"}</button>
      </div>
    </Modal>
  );
};

const _toastRef = { fn: null };
export const showToast = (msg, type = "success") => _toastRef.fn?.(msg, type);

export const ToastContainer = () => {
  const [toasts, setToasts] = useState([]);
  _toastRef.fn = (msg, type) => {
    const id = Date.now() + Math.random();
    setToasts(t => [...t, { id, msg, type }]);
    setTimeout(() => setToasts(t => t.filter(x => x.id !== id)), 3500);
  };
  return (
    <>
      <div role="status" aria-live="polite" style={{ position: "fixed", top: 24, right: 24, zIndex: 9999, display: "flex", flexDirection: "column", gap: 10, pointerEvents: "none" }}>
        {toasts.map(t => (
          <div key={t.id} className="glass fade-up" style={{
            display: "flex", alignItems: "center", gap: 12,
            padding: "12px 16px", borderRadius: 12, minWidth: 270,
            background: t.type === "success" ? "var(--status-success-bg)" : "var(--status-danger-bg)",
            border: `1px solid ${t.type === "success" ? "var(--status-success-border)" : "var(--status-danger-border)"}`,
          }}>
            <div style={{
              width: 24, height: 24, borderRadius: "50%", display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0,
              background: "var(--surface)",
              color: t.type === "success" ? "var(--status-success-fg)" : "var(--status-danger-fg)",
              fontSize: 13, fontWeight: 700,
            }}>
              {t.type === "success" ? "✓" : "✕"}
            </div>
            <span style={{ fontSize: 13, fontWeight: 500, color: t.type === "success" ? "var(--status-success-fg)" : "var(--status-danger-fg)" }}>{t.msg}</span>
          </div>
        ))}
      </div>
      <ConfirmHost />
    </>
  );
};

export const EmptyState = ({ icon = "📭", title = "Không có dữ liệu", sub = "", action, actionLabel = "Thêm mới" }) => (
  <div style={{ padding: "56px 20px", textAlign: "center" }}>
    <div style={{ fontSize: 44, marginBottom: 14, opacity: 0.6 }} aria-hidden="true">{icon}</div>
    <div style={{ fontFamily: "var(--font-head)", fontSize: 17, fontWeight: 600, marginBottom: 8, color: "var(--text)" }}>{title}</div>
    {sub && <div style={{ color: "var(--text-muted)", fontSize: 13, maxWidth: 320, margin: "0 auto 22px" }}>{sub}</div>}
    {action && <button type="button" className="btn-primary" onClick={action} style={{ padding: "9px 22px", fontSize: 13 }}>{actionLabel}</button>}
  </div>
);

export const SkeletonRow = () => (
  <tr style={{ borderBottom: "1px solid var(--border)" }}>
    {[180, 140, 110, 80, 90].map((w, i) => (
      <td key={i} style={{ padding: "12px 16px" }}>
        <div className="skeleton" style={{ height: 14, width: w, borderRadius: 6 }} />
      </td>
    ))}
  </tr>
);

export const SkeletonCard = ({ h = 160 }) => <div className="skeleton" style={{ height: h, borderRadius: 12 }} />;

export const TableHeader = ({ cols }) => (
  <thead>
    <tr style={{ background: "var(--surface-subtle)", borderBottom: "1px solid var(--border)" }}>
      {cols.map(h => <th key={h} scope="col" style={{ padding: "12px 16px", textAlign: "left", fontSize: 12, letterSpacing: 0.3, color: "var(--text-secondary)", fontWeight: 600 }}>{h}</th>)}
    </tr>
  </thead>
);

export const CustomTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null;
  return (
    <div style={{ background: "var(--surface)", border: "1px solid var(--border)", borderRadius: 8, boxShadow: "var(--shadow-sm)", padding: "10px 14px", fontFamily: "var(--font-body)" }}>
      <div style={{ color: "var(--text-muted)", fontSize: 11, marginBottom: 4 }}>{label}</div>
      {payload.map((p, i) => <div key={i} style={{ color: p.color, fontSize: 13, fontWeight: 600 }}>{p.name}: {p.value}</div>)}
    </div>
  );
};

const STATUS_TONE = {
  Accepted: "success", Approved: "success", Received: "success", Completed: "success", Active: "success",
  Pending: "warning", Pending_Approval: "warning", Submitted: "warning", Partially_Received: "warning",
  Ordered: "info", In_Progress: "info", Converted: "info", Sent: "info", Processing: "info",
  Rejected: "danger",
  Draft: "neutral", Cancelled: "neutral", Inactive: "neutral",
};

export const StatusBadge = ({ status }) => {
  const s = status || "Accepted";
  const tone = STATUS_TONE[s] || "neutral";
  return (
    <span style={{
      display: "inline-flex", alignItems: "center", gap: 5,
      background: `var(--status-${tone}-bg)`,
      color: `var(--status-${tone}-fg)`,
      border: `1px solid var(--status-${tone}-border)`,
      padding: "3px 10px", borderRadius: 6, fontSize: 11, fontWeight: 600, whiteSpace: "nowrap",
    }}>
      {STATUS_VI[s] || s}
    </span>
  );
};

export const StarRating = ({ value }) => {
  const rating = Math.max(0, Math.min(5, Math.round(Number(value) || 0)));
  return (
    <span title={`${Number(value) || 0}/5`} style={{ color: "#F59E0B", letterSpacing: 1, whiteSpace: "nowrap" }}>
      {"★".repeat(rating)}{"☆".repeat(5 - rating)}
    </span>
  );
};

// Người lập chứng từ không được tự duyệt (backend: SELF_APPROVAL).
export const isOwnDocument = (creatorId, userId) =>
  creatorId != null && userId != null && Number(creatorId) === Number(userId);

export const SelfApprovalHint = () => (
  <span style={{ fontSize: 11, color: "var(--text-muted)", alignSelf: "center" }}>Bạn lập phiếu này, cần người khác duyệt</span>
);

export const ColdStartBanner = () => {
  const [status, setStatus] = useState({ waking: false, slowCount: 0 });
  useEffect(() => subscribeServerStatus(setStatus), []);
  if (!status.waking) return null;
  return (
    <div role="status" aria-live="polite" style={{
      marginBottom: 16, padding: "10px 14px", borderRadius: 8,
      background: "var(--status-warning-bg)", color: "var(--status-warning-fg)",
      border: "1px solid var(--status-warning-border)",
      display: "flex", alignItems: "center", gap: 10, fontSize: 13, fontWeight: 500,
    }}>
      <span className="blink" aria-hidden="true">⏳</span>
      <span>Đang đánh thức máy chủ dữ liệu (lần gọi đầu có thể mất ~60 giây)...</span>
    </div>
  );
};
