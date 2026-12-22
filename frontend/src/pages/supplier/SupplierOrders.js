import { useState, useEffect, useCallback } from "react";
import { apiFetch, apiPost } from "../../api/client";
import { useTableView } from "../../utils/tableView";
import { fmtVnd, unitVi } from "../../utils/format";
import { fmtDay, todayIso } from "../../utils/promise";
import { GlassInput, GlassSelect, Label, IdBadge, StatusBadge, Modal, askConfirm, showToast } from "../../components/ui";
import { Tag, Notice, boxStyle, muted } from "../../components/ui/notice";
import { DataTable } from "../../components/data/DataTable";
import { PageHeader } from "../../components/layout/PageHeader";
import { ResponseList } from "../../components/purchasing/SupplierResponses";

const CONFIRMATION = {
  Confirmed: { text: "Đã xác nhận", tone: "success" },
  Rejected: { text: "Đã từ chối", tone: "danger" },
  Unconfirmed: { text: "Chờ xác nhận", tone: "warning" },
};
const remaining = (i) => Math.max(0, Number(i.Quantity) - Number(i.ReceivedQuantity || 0));

const SupplierOrderModal = ({ po, onClose, onChanged }) => {
  const [rejectReason, setRejectReason] = useState("");
  const [date, setDate] = useState("");
  const [lineNo, setLineNo] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const canConfirm = po.CanRespond && po.Confirmation !== "Confirmed";
  const canReject = po.CanRespond && po.Status === "Sent" && po.Confirmation === "Unconfirmed";

  const send = async (path, body, done) => {
    setBusy(true);
    try {
      const res = await apiPost(`/supplier/purchase-orders/${po.POID}/${path}`, body);
      showToast(res.message || "Đã gửi.");
      done?.();
      await onChanged();
    } catch (e) { showToast(e.message || "Gửi không thành công.", "error"); }
    setBusy(false);
  };
  const confirm = async () => {
    if (await askConfirm(`Bạn đồng ý cung cấp đơn ${po.POID}?`)) send("respond", { Action: "Confirm" });
  };

  return (
    <Modal title={`Đơn mua ${po.POID}`} onClose={onClose} wide>
      <div style={{ display: "grid", gap: 14 }}>
        <div style={{ ...boxStyle, fontSize: 13, display: "grid", gap: 4 }}>
          <div>Ngày đặt: {fmtDay(po.OrderDate)} · Ngày giao dự kiến: {po.ExpectedDate ? fmtDay(po.ExpectedDate) : "chưa có"}</div>
          <div>Giao đến: {po.WarehouseName ? `${po.WarehouseName}${po.WarehouseAddress ? `, ${po.WarehouseAddress}` : ""}` : "bên mua sẽ thông báo"}</div>
        </div>
        {po.ClosedShort && <Notice>Bên mua đã đóng đơn: phần chưa giao không cần giao nữa.</Notice>}
        <ul style={{ listStyle: "none", display: "grid", gap: 6 }}>
          {po.Items.map(i => (
            <li key={i.LineNo} style={{ ...boxStyle, display: "flex", flexWrap: "wrap", gap: 8, justifyContent: "space-between" }}>
              <div>
                <div style={{ fontSize: 13, fontWeight: 600 }}>Dòng {i.LineNo}: {i.ProductName} ({i.ProductID})</div>
                <div style={muted}>Đặt {i.Quantity} {unitVi(i.Unit)} · đã giao {i.ReceivedQuantity} · còn {remaining(i)}</div>
              </div>
              <div style={{ textAlign: "right", fontSize: 13 }}>
                <div>{fmtVnd(i.UnitPrice)} × {i.Quantity} = {fmtVnd(i.LineTotal)}</div>
                <div style={muted}>{i.ExpectedDate ? `Dự kiến ${fmtDay(i.ExpectedDate)}` : "Chưa có ngày"}</div>
              </div>
            </li>
          ))}
        </ul>
        <div style={{ fontSize: 13, textAlign: "right" }}>
          Tiền hàng {fmtVnd(po.TotalAmount)} · VAT {fmtVnd(po.TaxAmount)} · Vận chuyển {fmtVnd(po.ShippingFee)}
        </div>

        {canConfirm && (
          <div><button type="button" className="btn-primary" disabled={busy} onClick={confirm}>Xác nhận đơn</button></div>
        )}
        {canReject && (
          <div style={{ ...boxStyle, display: "grid", gap: 8 }}>
            <Label>LÝ DO TỪ CHỐI</Label>
            <GlassInput aria-label="Lý do từ chối" value={rejectReason} maxLength={255} onChange={e => setRejectReason(e.target.value)} />
            <div><button type="button" className="btn-danger" disabled={busy || !rejectReason.trim()}
              onClick={() => send("respond", { Action: "Reject", Note: rejectReason.trim() }, () => setRejectReason(""))}>Từ chối đơn</button></div>
          </div>
        )}
        {po.CanRespond && (
          <div style={{ ...boxStyle, display: "grid", gap: 10 }}>
            <h3 style={{ fontSize: 14 }}>Đề xuất ngày giao khác</h3>
            <div style={muted}>Ngày chỉ thay đổi sau khi bên mua duyệt.</div>
            <div>
              <Label>ÁP DỤNG CHO</Label>
              <GlassSelect aria-label="Áp dụng cho" value={lineNo} onChange={e => setLineNo(e.target.value)}>
                <option value="">Mọi dòng còn phải giao</option>
                {po.Items.filter(i => remaining(i) > 0).map(i => <option key={i.LineNo} value={i.LineNo}>Dòng {i.LineNo}: {i.ProductName}</option>)}
              </GlassSelect>
            </div>
            <div><Label>NGÀY ĐỀ XUẤT</Label><GlassInput aria-label="Ngày đề xuất" type="date" min={todayIso()} value={date} onChange={e => setDate(e.target.value)} /></div>
            <div><Label>LÝ DO (BẮT BUỘC)</Label><GlassInput aria-label="Lý do đề xuất" value={reason} maxLength={255} onChange={e => setReason(e.target.value)} /></div>
            <div><button type="button" className="btn-teal" disabled={busy || !date || !reason.trim()}
              onClick={() => send("propose-date", { ProposedDate: date, Reason: reason.trim(), ...(lineNo ? { LineNo: Number(lineNo) } : {}) },
                () => { setDate(""); setReason(""); })}>Gửi đề xuất</button></div>
          </div>
        )}
        <div>
          <h3 style={{ fontSize: 14, marginBottom: 6 }}>Lịch sử phản hồi</h3>
          <ResponseList list={po.Responses} />
        </div>
        <div><button type="button" className="btn-ghost" onClick={onClose}>Đóng</button></div>
      </div>
    </Modal>
  );
};

export const SupplierOrders = () => {
  const [data, setData] = useState([]);
  const [me, setMe] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [openId, setOpenId] = useState(null);

  const load = useCallback(() => apiFetch("/supplier/purchase-orders")
    .then(list => { setData(Array.isArray(list) ? list : []); setError(null); })
    .catch(e => setError(e.message || "Không tải được đơn mua."))
    .finally(() => setLoading(false)), []);
  useEffect(() => {
    load();
    apiFetch("/supplier/me").then(setMe).catch(() => {});
  }, [load]);

  const tv = useTableView(data, {
    id: r => r.POID, date: r => r.OrderDate, expected: r => r.ExpectedDate || "", amount: r => Number(r.TotalAmount), status: r => r.Status,
  });
  const waiting = data.filter(p => p.CanRespond && p.Confirmation === "Unconfirmed").length;
  const open = data.find(p => p.POID === openId);

  return (
    <div className="fade-up">
      <PageHeader crumb="CỔNG NHÀ CUNG CẤP" title="Đơn mua hàng"
        sub={`${me?.SupplierName || "Nhà cung cấp"} · ${data.length} đơn · ${waiting} chờ xác nhận`} />
      <DataTable
        cols={[{ label: "Mã đơn", sort: "id" }, { label: "Ngày đặt", sort: "date" }, { label: "Giao dự kiến", sort: "expected" },
          { label: "Tổng tiền", sort: "amount", align: "right" }, { label: "Trạng thái", sort: "status" }, { label: "Phản hồi" }, { label: "Thao tác" }]}
        view={tv} loading={loading} error={error} onRetry={load}
        emptyProps={{ icon: "📥", title: "Chưa có đơn mua nào được gửi cho bạn" }}
        renderRow={p => (
          <tr key={p.POID} className="trow" style={{ borderBottom: "1px solid var(--border)" }}>
            <td style={{ padding: "12px 16px", whiteSpace: "nowrap" }}><IdBadge id={p.POID} /></td>
            <td style={{ padding: "12px 16px" }}>{fmtDay(p.OrderDate)}</td>
            <td style={{ padding: "12px 16px" }}>{p.ExpectedDate ? fmtDay(p.ExpectedDate) : "Chưa có ngày"}</td>
            <td style={{ padding: "12px 16px", textAlign: "right", fontWeight: 700, whiteSpace: "nowrap" }}>{fmtVnd(p.TotalAmount)}</td>
            <td style={{ padding: "12px 16px" }}><StatusBadge status={p.Status} />{p.ClosedShort && <Tag tone="warning">Đã đóng</Tag>}</td>
            <td style={{ padding: "12px 16px", whiteSpace: "nowrap" }}><Tag tone={CONFIRMATION[p.Confirmation]?.tone}>{CONFIRMATION[p.Confirmation]?.text}</Tag></td>
            <td style={{ padding: "12px 16px" }}>
              <button type="button" className="btn-ghost" style={{ fontSize: 12, padding: "5px 12px" }} onClick={() => setOpenId(p.POID)}>Xem đơn</button>
            </td>
          </tr>
        )}
      />
      {open && <SupplierOrderModal po={open} onClose={() => setOpenId(null)} onChanged={load} />}
    </div>
  );
};
