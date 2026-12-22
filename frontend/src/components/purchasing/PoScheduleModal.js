import { useState, useEffect, useCallback } from "react";
import { apiFetch, apiPatch, apiPost } from "../../api/client";
import { Modal, GlassInput, GlassSelect, Label, showToast } from "../ui";
import { Tag, Notice, boxStyle, muted } from "../ui/notice";
import { fmtDay, todayIso } from "../../utils/promise";

const EXCLUDED = {
  NOT_SENT: "chưa gửi nhà cung cấp", NO_DATE: "chưa có ngày dự kiến", OVERDUE: "đã quá ngày dự kiến",
  CLOSED_SHORT: "đã đóng thiếu", WAREHOUSE_INACTIVE: "kho ngừng hoạt động",
};

const Affected = ({ list }) => !list ? null : (
  <Notice tone="info" role="status">
    {list.length === 0 ? "Không có lời hứa giao hàng nào bị thay đổi." : (
      <>
        <b>Lời hứa bị tính lại:</b>
        {list.map((a, i) => (
          <div key={i}>{a.OrderID}: {a.OldDate ? fmtDay(a.OldDate) : "chưa có ngày"} → {a.NewDate ? fmtDay(a.NewDate) : "chưa xác định"}</div>
        ))}
      </>
    )}
  </Notice>
);

// Ngày về từng dòng PO, đổi ngày (bắt buộc lý do), lịch sử và đóng thiếu.
export const PoScheduleModal = ({ po, onClose, onChanged }) => {
  const [items, setItems] = useState(po.Items || []);
  const [history, setHistory] = useState([]);
  const [lineNo, setLineNo] = useState("");
  const [date, setDate] = useState("");
  const [unknown, setUnknown] = useState(false);
  const [reason, setReason] = useState("");
  const [closeReason, setCloseReason] = useState("");
  const [closed, setClosed] = useState(Boolean(po.ClosedShort));
  const [affected, setAffected] = useState(null);
  const [busy, setBusy] = useState(false);

  const editable = !closed && ["Draft", "Ordered", "Sent", "Partially_Received"].includes(po.Status);
  const outstanding = (i) => closed ? 0 : Math.max(0, Number(i.Quantity) - Number(i.ReceivedQuantity || 0));

  const loadHistory = useCallback(() => apiFetch(`/purchase-orders/${po.POID}/expected-date-history`)
    .then(h => setHistory(Array.isArray(h) ? h : []))
    .catch(e => showToast(e.message || "Không tải được lịch sử ngày.", "error")), [po.POID]);
  useEffect(() => { loadHistory(); }, [loadHistory]);

  const run = async (action) => {
    setBusy(true);
    try {
      const res = await action();
      setAffected(res.AffectedPromises || []);
      showToast(res.message || "Đã cập nhật.");
      onChanged?.();
      const list = await apiFetch("/purchase-orders");
      const fresh = (Array.isArray(list) ? list : []).find(x => x.POID === po.POID);
      if (fresh) { setItems(fresh.Items || []); setClosed(Boolean(fresh.ClosedShort)); }
      await loadHistory();
    } catch (e) { showToast(e.message || "Thao tác thất bại.", "error"); }
    setBusy(false);
  };

  const saveDate = () => run(async () => {
    const res = await apiPatch(`/purchase-orders/${po.POID}/expected-date`, {
      ExpectedDate: unknown ? null : date, Reason: reason.trim(), ...(lineNo ? { LineNo: Number(lineNo) } : {}),
    });
    setReason("");
    return res;
  });

  const closeShort = () => run(async () => {
    const res = await apiPost(`/purchase-orders/${po.POID}/close-short`, { Reason: closeReason.trim() });
    setClosed(true);
    return res;
  });

  return (
    <Modal title={`Ngày giao · ${po.POID}`} onClose={onClose} wide>
      <div style={{ display: "grid", gap: 14 }}>
        {closed && <Notice>Đã đóng (thiếu){po.CloseReason ? `: ${po.CloseReason}` : ""}. Phần chưa nhận sẽ không về nữa.</Notice>}
        <ul style={{ listStyle: "none", display: "grid", gap: 6 }}>
          {items.map(i => (
            <li key={i.LineNo} style={{ ...boxStyle, display: "flex", flexWrap: "wrap", gap: 8, justifyContent: "space-between" }}>
              <div>
                <div style={{ fontSize: 13, fontWeight: 600 }}>Dòng {i.LineNo}: {i.ProductName}</div>
                <div style={muted}>Đặt {i.Quantity} · đã nhận {i.ReceivedQuantity || 0} · còn chờ {outstanding(i)}</div>
              </div>
              <div style={{ textAlign: "right", fontSize: 13 }}>
                <div>{i.ExpectedDate ? `Dự kiến ${fmtDay(i.ExpectedDate)}` : "Chưa có ngày dự kiến"}</div>
                {outstanding(i) > 0 && i.ExcludedFromATP && <Tag tone="warning">Không tính vào nguồn: {EXCLUDED[i.ExcludedFromATP] || i.ExcludedFromATP}</Tag>}
              </div>
            </li>
          ))}
        </ul>
        <Affected list={affected} />
        {editable && (
          <div style={{ ...boxStyle, display: "grid", gap: 10 }}>
            <h3 style={{ fontSize: 14 }}>Đổi ngày dự kiến</h3>
            <div>
              <Label>ÁP DỤNG CHO</Label>
              <GlassSelect value={lineNo} onChange={e => setLineNo(e.target.value)}>
                <option value="">Mọi dòng còn chờ nhận</option>
                {items.filter(i => outstanding(i) > 0).map(i => <option key={i.LineNo} value={i.LineNo}>Dòng {i.LineNo}: {i.ProductName}</option>)}
              </GlassSelect>
            </div>
            <div>
              <Label>NGÀY DỰ KIẾN MỚI</Label>
              <GlassInput type="date" value={unknown ? "" : date} min={todayIso()} disabled={unknown} onChange={e => setDate(e.target.value)} />
            </div>
            <label style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 13, minHeight: 24 }}>
              <input type="checkbox" checked={unknown} onChange={e => setUnknown(e.target.checked)} />
              Nhà cung cấp chưa xác nhận ngày
            </label>
            <div>
              <Label>LÝ DO ĐỔI NGÀY (BẮT BUỘC)</Label>
              <GlassInput value={reason} maxLength={255} required onChange={e => setReason(e.target.value)} />
            </div>
            <div>
              <button type="button" className="btn-primary" disabled={busy || !reason.trim() || (!unknown && !date)} onClick={saveDate}>Lưu ngày mới</button>
            </div>
          </div>
        )}
        {!closed && po.Status === "Partially_Received" && (
          <div style={{ ...boxStyle, display: "grid", gap: 10 }}>
            <h3 style={{ fontSize: 14 }}>Đóng thiếu</h3>
            <div style={muted}>Dùng khi nhà cung cấp không giao phần còn lại. Không thể hoàn tác; phần còn lại bị loại khỏi nguồn cung.</div>
            <div>
              <Label>LÝ DO ĐÓNG THIẾU (BẮT BUỘC)</Label>
              <GlassInput value={closeReason} maxLength={255} required onChange={e => setCloseReason(e.target.value)} />
            </div>
            <div><button type="button" className="btn-danger" disabled={busy || !closeReason.trim()} onClick={closeShort}>Đóng thiếu đơn mua</button></div>
          </div>
        )}
        <div>
          <h3 style={{ fontSize: 14, marginBottom: 6 }}>Lịch sử đổi ngày</h3>
          {history.length === 0 ? <div style={muted}>Chưa đổi ngày lần nào.</div> : (
            <ol style={{ listStyle: "none", display: "grid", gap: 6 }}>
              {[...history].reverse().map((h, i) => (
                <li key={i} style={boxStyle}>
                  <div style={{ fontSize: 13, fontWeight: 600 }}>Dòng {h.LineNo}: {h.OldDate ? fmtDay(h.OldDate) : "chưa có ngày"} → {h.NewDate ? fmtDay(h.NewDate) : "chưa xác nhận"}</div>
                  <div style={{ fontSize: 13 }}>Lý do: {h.Reason}</div>
                  <div style={muted}>{h.ChangedBy || "—"} · {fmtDay(h.ChangedAt)}</div>
                </li>
              ))}
            </ol>
          )}
        </div>
        <div><button type="button" className="btn-ghost" onClick={onClose}>Đóng</button></div>
      </div>
    </Modal>
  );
};
