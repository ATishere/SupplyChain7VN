import { useState, useEffect, useCallback } from "react";
import { apiFetch, apiPost } from "../../api/client";
import { Modal, GlassInput, Label, showToast } from "../ui";
import { Tag, Notice, boxStyle, muted } from "../ui/notice";
import { fmtDay } from "../../utils/promise";

export const CONFIRMATION = {
  Confirmed: { text: "NCC đã xác nhận", tone: "success" },
  Rejected: { text: "NCC từ chối", tone: "danger" },
  Unconfirmed: { text: "NCC chưa xác nhận", tone: "info" },
};

const describe = (r) => {
  if (r.Kind === "CONFIRM") return "Xác nhận đơn";
  if (r.Kind === "REJECT") return "Từ chối đơn";
  return `Đề xuất giao ${fmtDay(r.ProposedDate)}${r.LineNo ? ` (dòng ${r.LineNo})` : ""}`;
};

const outcome = (r) => {
  if (r.Kind !== "PROPOSE_DATE") return null;
  if (r.Decision === "Approved") return <Tag tone="success">Đã duyệt</Tag>;
  if (r.Decision === "Rejected") return <Tag tone="danger">Đã từ chối{r.DecisionReason ? `: ${r.DecisionReason}` : ""}</Tag>;
  return r.Pending ? <Tag tone="warning">Chờ duyệt</Tag> : <Tag tone="info">Đã có đề xuất mới hơn</Tag>;
};

// Lịch sử phản hồi, dùng chung cho cổng nhà cung cấp và màn đơn mua của quản trị viên.
export const ResponseList = ({ list, children }) => list.length === 0 ? <div style={muted}>Chưa có phản hồi.</div> : (
  <ol style={{ listStyle: "none", display: "grid", gap: 6 }}>
    {[...list].reverse().map(r => (
      <li key={r.ResponseID} style={boxStyle}>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", fontSize: 13, fontWeight: 600 }}>
          {describe(r)} {outcome(r)}
        </div>
        {r.Note && <div style={{ fontSize: 13 }}>Ghi chú: {r.Note}</div>}
        <div style={muted}>{r.By || "—"} · {fmtDay(r.CreatedAt)}</div>
        {children && children(r)}
      </li>
    ))}
  </ol>
);

// Quản trị viên xem phản hồi và quyết định đề xuất ngày.
export const SupplierResponsesModal = ({ po, onClose, onChanged }) => {
  const [list, setList] = useState([]);
  const [reason, setReason] = useState("");
  const [affected, setAffected] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => apiFetch(`/purchase-orders/${po.POID}/supplier-responses`)
    .then(r => setList(Array.isArray(r) ? r : []))
    .catch(e => showToast(e.message || "Không tải được phản hồi.", "error")), [po.POID]);
  useEffect(() => { load(); }, [load]);

  const decide = async (r, Decision) => {
    setBusy(true);
    try {
      const res = await apiPost(`/purchase-orders/${po.POID}/date-proposals/${r.ResponseID}/decision`,
        { Decision, ...(reason.trim() ? { Reason: reason.trim() } : {}) });
      showToast(res.message || "Đã cập nhật.");
      if (Decision === "Approve") setAffected(res.AffectedPromises || []);
      setReason("");
      onChanged?.();
      await load();
    } catch (e) { showToast(e.message || "Thao tác thất bại.", "error"); }
    setBusy(false);
  };

  return (
    <Modal title={`Phản hồi nhà cung cấp · ${po.POID}`} onClose={onClose} wide>
      <div style={{ display: "grid", gap: 14 }}>
        {po.SupplierConfirmation === "Rejected" && (
          <Notice>Nhà cung cấp đã từ chối đơn này. Đơn vẫn được tính là nguồn cung cho đến khi bạn hủy đơn.</Notice>
        )}
        {affected && (
          <Notice tone="info" role="status">
            {affected.length === 0 ? "Không có lời hứa giao hàng nào bị thay đổi." : affected.map((a, i) => (
              <div key={i}>{a.OrderID}: {a.OldDate ? fmtDay(a.OldDate) : "chưa có ngày"} → {a.NewDate ? fmtDay(a.NewDate) : "chưa xác định"}</div>
            ))}
          </Notice>
        )}
        <ResponseList list={list}>
          {r => r.Pending && (
            <div style={{ display: "grid", gap: 8, marginTop: 8 }}>
              <div>
                <Label>LÝ DO (BẮT BUỘC KHI TỪ CHỐI, NHÀ CUNG CẤP SẼ THẤY)</Label>
                <GlassInput value={reason} maxLength={255} onChange={e => setReason(e.target.value)} />
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <button type="button" className="btn-primary" disabled={busy} onClick={() => decide(r, "Approve")}>Duyệt ngày này</button>
                <button type="button" className="btn-danger" disabled={busy || !reason.trim()} onClick={() => decide(r, "Reject")}>Từ chối đề xuất</button>
              </div>
            </div>
          )}
        </ResponseList>
        <div><button type="button" className="btn-ghost" onClick={onClose}>Đóng</button></div>
      </div>
    </Modal>
  );
};
