import { useState, useEffect, useCallback } from "react";
import { apiFetch, apiPatch } from "../../api/client";
import { useTableView } from "../../utils/tableView";
import { fmtVnd, fmtDateVi, unitVi, STATUS_VI } from "../../utils/format";
import { GlassSelect, IdBadge, StatusBadge, Modal, TableHeader, askConfirm, showToast } from "../../components/ui";
import { fmtDay } from "../../utils/promise";
import { DataTable } from "../../components/data/DataTable";
import { PageHeader } from "../../components/layout/PageHeader";

export const OrgRequests = ({ role }) => {
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [status, setStatus] = useState("");
  const [detail, setDetail] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    apiFetch("/customer-purchase-requests")
      .then(d => { setData(d); setLoading(false); })
      .catch(e => {
        const msg = e.message || "Không tải được yêu cầu mua hàng.";
        setError(msg);
        showToast(msg, "error");
        setLoading(false);
      });
  }, []);

  useEffect(() => { load(); }, [load]);

  const openDetail = async (row) => {
    try { setDetail(await apiFetch(`/customer-purchase-requests/${row.CPRID}`)); }
    catch (e) { showToast(e.message || "Không tải được chi tiết yêu cầu.", "error"); }
  };

  const cancel = async (row) => {
    if (!await askConfirm(`Hủy yêu cầu ${row.CPRID}?`)) return;
    setBusy(true);
    try {
      await apiPatch(`/customer-purchase-requests/${row.CPRID}/status`, { Status: "Cancelled" });
      showToast(`Đã hủy ${row.CPRID}.`);
      setDetail(null);
      load();
    } catch (e) { showToast(e.message || "Hủy yêu cầu thất bại.", "error"); }
    setBusy(false);
  };

  const approveInternal = async (row) => {
    if (!await askConfirm(`Duyệt nội bộ và gửi yêu cầu ${row.CPRID} cho nhà cung cấp trung tâm?`)) return;
    setBusy(true);
    try {
      await apiPatch(`/customer-purchase-requests/${row.CPRID}/status`, { Status: "Submitted" });
      showToast(`Đã duyệt nội bộ ${row.CPRID}.`);
      setDetail(null);
      load();
    } catch (e) { showToast(e.message || "Duyệt nội bộ thất bại.", "error"); }
    setBusy(false);
  };

  const canCancel = (r) =>
    (role === "org_manager" && ["Draft", "Submitted", "Approved"].includes(r.Status)) ||
    (role === "org_staff" && r.Status === "Draft");

  const filtered = data.filter(r => !status || r.Status === status);
  const value = data.filter(r => !["Rejected", "Cancelled"].includes(r.Status)).reduce((a, r) => a + Number(r.TotalEstimated || 0), 0);

  const tv = useTableView(filtered, {
    id: r => r.CPRID,
    date: r => String(r.CreatedAt || ""),
    by: r => r.RequestedByName,
    items: r => Number(r.ItemCount || 0),
    total: r => Number(r.TotalEstimated),
    status: r => STATUS_VI[r.Status] || r.Status,
  });

  const cols = [
    { label: "Mã yêu cầu", sort: "id" },
    { label: "Ngày tạo", sort: "date" },
    { label: "Người tạo", sort: "by" },
    { label: "Dòng hàng", sort: "items", align: "right" },
    { label: "Giá trị dự kiến", sort: "total", align: "right" },
    { label: "Trạng thái", sort: "status" },
    { label: "Thao tác" },
  ];

  return (
    <div className="fade-up">
      <PageHeader
        crumb="YÊU CẦU MUA HÀNG"
        title="Yêu cầu mua hàng của doanh nghiệp"
        sub={`${data.length} yêu cầu · Tổng giá trị dự kiến ${fmtVnd(value)}`}
        action={<button type="button" className="btn-ghost" onClick={load}>↻ Làm mới</button>}
      />

      <DataTable
        cols={cols}
        view={tv}
        loading={loading}
        error={error}
        onRetry={load}
        toolbar={
          <>
            <div style={{ flex: "1 1 240px", fontSize: 13, color: "var(--text-muted)" }}>
              Tạo yêu cầu mới tại mục <b>Danh mục sản phẩm</b>.
            </div>
            <div style={{ flex: "0 0 220px" }}>
              <GlassSelect aria-label="Lọc theo trạng thái" value={status} onChange={e => setStatus(e.target.value)}>
                <option value="">— Tất cả trạng thái —</option>
                {["Draft", "Submitted", "Approved", "Rejected", "Converted", "Cancelled"].map(s => (
                  <option key={s} value={s}>{s === "Draft" ? "Chờ quản lý duyệt" : (STATUS_VI[s] || s)}</option>
                ))}
              </GlassSelect>
            </div>
          </>
        }
        emptyProps={{ icon: "🧾", title: "Chưa có yêu cầu mua hàng", sub: "Chọn sản phẩm trong danh mục và gửi yêu cầu đầu tiên." }}
        renderRow={r => (
          <tr key={r.CPRID} className="trow" style={{ borderBottom: "1px solid var(--border)" }}>
            <td style={{ padding: "12px 16px", whiteSpace: "nowrap" }}><IdBadge id={r.CPRID} /></td>
            <td style={{ padding: "12px 16px", color: "var(--text-muted)", whiteSpace: "nowrap" }}>{fmtDateVi(r.CreatedAt)}</td>
            <td style={{ padding: "12px 16px", color: "var(--text-muted)", whiteSpace: "nowrap" }}>{r.RequestedByName || "—"}</td>
            <td className="tabular-nums" style={{ padding: "12px 16px", textAlign: "right" }}>{r.ItemCount || 0}</td>
            <td className="tabular-nums" style={{ padding: "12px 16px", textAlign: "right", fontWeight: 600, whiteSpace: "nowrap" }}>{fmtVnd(r.TotalEstimated)}</td>
            <td style={{ padding: "12px 16px" }}><StatusBadge status={r.Status} /></td>
            <td style={{ padding: "12px 16px", whiteSpace: "nowrap" }}>
              <button type="button" className="btn-ghost" onClick={() => openDetail(r)} style={{ fontSize: 12, padding: "5px 12px", marginRight: 8 }}>Xem</button>
              {role === "org_manager" && r.Status === "Draft" && (
                <button type="button" className="btn-primary" disabled={busy} onClick={() => approveInternal(r)} style={{ fontSize: 12, padding: "5px 12px", marginRight: 8 }}>Duyệt nội bộ</button>
              )}
              {canCancel(r) && (
                <button type="button" className="btn-danger" onClick={() => cancel(r)} style={{ fontSize: 12, padding: "5px 12px" }}>Hủy</button>
              )}
            </td>
          </tr>
        )}
      />

      {detail && (
        <Modal title={`Yêu cầu mua · ${detail.CPRID}`} onClose={() => setDetail(null)} wide>
          <div style={{ display: "flex", gap: 18, flexWrap: "wrap", alignItems: "center", marginBottom: 16, fontSize: 13 }}>
            <div><StatusBadge status={detail.Status} /></div>
            <div style={{ color: "var(--text-muted)" }}>Ngày tạo: {fmtDateVi(detail.CreatedAt)}</div>
            <div style={{ color: "var(--text-muted)" }}>Người tạo: {detail.RequestedByName || "—"}</div>
            {detail.RequestedDate && <div style={{ color: "var(--text-muted)" }}>Muốn nhận: {fmtDay(detail.RequestedDate)}</div>}
            <div className="tabular-nums">Tổng dự kiến: <b>{fmtVnd(detail.TotalEstimated)}</b></div>
          </div>
          {detail.Note && <div style={{ fontSize: 13, color: "var(--text-muted)", marginBottom: 12 }}>Ghi chú: {detail.Note}</div>}
          {detail.RejectReason && <div style={{ fontSize: 13, color: "var(--status-danger-fg)", marginBottom: 12 }}>Lý do từ chối: {detail.RejectReason}</div>}
          <div style={{ overflowX: "auto", border: "1px solid var(--border)", borderRadius: 10 }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
              <TableHeader cols={["Dòng", "Mã hàng", "Sản phẩm", "ĐVT", "Số lượng", "Đơn giá", "Thành tiền"]} />
              <tbody>
                {(detail.Items || []).map(i => (
                  <tr key={i.LineNo} style={{ borderBottom: "1px solid var(--border)" }}>
                    <td style={{ padding: "10px 16px", color: "var(--text-muted)" }}>{i.LineNo}</td>
                    <td style={{ padding: "10px 16px", whiteSpace: "nowrap" }}><IdBadge id={i.ProductID} /></td>
                    <td style={{ padding: "10px 16px", fontWeight: 600 }}>{i.ProductName}</td>
                    <td style={{ padding: "10px 16px", whiteSpace: "nowrap" }}>{i.Unit || unitVi(i)}</td>
                    <td className="tabular-nums" style={{ padding: "10px 16px", textAlign: "right" }}>{i.Quantity}</td>
                    <td className="tabular-nums" style={{ padding: "10px 16px", textAlign: "right", whiteSpace: "nowrap" }}>{fmtVnd(i.UnitPrice)}</td>
                    <td className="tabular-nums" style={{ padding: "10px 16px", textAlign: "right", fontWeight: 600, whiteSpace: "nowrap" }}>{fmtVnd(Number(i.UnitPrice) * Number(i.Quantity))}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div style={{ display: "flex", gap: 10, marginTop: 16 }}>
            {role === "org_manager" && detail.Status === "Draft" && (
              <button type="button" className="btn-primary" disabled={busy} onClick={() => approveInternal(detail)}>Duyệt nội bộ</button>
            )}
            {canCancel(detail) && (
              <button type="button" className="btn-danger" disabled={busy} onClick={() => cancel(detail)}>Hủy yêu cầu</button>
            )}
            <button type="button" className="btn-ghost" onClick={() => setDetail(null)}>Đóng</button>
          </div>
        </Modal>
      )}
    </div>
  );
};
