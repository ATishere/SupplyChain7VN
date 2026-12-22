import { useState, useEffect, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { apiFetch } from "../../api/client";
import { fmtVnd, fmtDateVi } from "../../utils/format";
import { GlassCard, IdBadge, StatusBadge, EmptyState, SkeletonCard, TableHeader, showToast } from "../../components/ui";
import { StatCard } from "../../components/data/StatCard";
import { PageHeader } from "../../components/layout/PageHeader";

export const OrgDashboard = () => {
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    apiFetch("/dashboard/org")
      .then(d => { setData(d); setLoading(false); })
      .catch(e => {
        const msg = e.message || "Không tải được tổng quan tổ chức.";
        setError(msg);
        showToast(msg, "error");
        setLoading(false);
      });
  }, []);

  useEffect(() => { load(); }, [load]);

  if (loading) {
    return (
      <div className="fade-up">
        <SkeletonCard h={84} />
        <div style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: 16, marginTop: 16, marginBottom: 16 }}>
          {[1, 2, 3, 4].map(i => <SkeletonCard key={i} h={118} />)}
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
          <SkeletonCard h={220} />
          <SkeletonCard h={220} />
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <GlassCard style={{ textAlign: "center", padding: 32 }}>
        <div style={{ color: "var(--status-danger-fg)", fontWeight: 600, marginBottom: 10 }}>{error}</div>
        <button type="button" className="btn-ghost" onClick={load}>↻ Thử lại</button>
      </GlassCard>
    );
  }

  if (!data) {
    return <EmptyState icon="🏢" title="Không có dữ liệu tổ chức" sub="Liên hệ quản trị viên để được gán vào tổ chức." />;
  }

  const org = data.organization || {};
  const T = data.totals || {};
  const recentRequests = data.recentRequests || [];
  const recentOrders = data.recentOrders || [];
  const recentReturns = data.recentReturns || [];

  return (
    <div className="fade-up">
      <PageHeader
        crumb="TỔ CHỨC"
        title={org.OrganizationName || "Tổng quan tổ chức"}
        sub={`${org.OrganizationID || ""} · ${org.OrganizationType || "Doanh nghiệp"} · MST ${org.TaxCode || "—"} · ${T.MemberCount ?? 0} thành viên`}
        action={<button type="button" className="btn-ghost" onClick={load}>↻ Làm mới</button>}
      />

      {/* 4 KPI cards dùng trực tiếp các trường từ /api/dashboard/org -> totals */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: 16, marginBottom: 16 }}>
        <StatCard label="Đơn đang xử lý" value={T.ActiveOrders ?? 0} sub="Chờ duyệt / Đã duyệt / Đang xử lý" gradient="#0EA5E9" icon="🛒" />
        <StatCard label="Tổng chi tiêu" value={fmtVnd(T.TotalSpend ?? 0)} sub={`${T.TotalOrders ?? 0} đơn hợp lệ`} gradient="#10B981" icon="💰" />
        <StatCard label="Yêu cầu mua chờ duyệt" value={T.PendingRequests ?? 0} sub={`${T.ApprovedRequests ?? 0} yêu cầu đã duyệt`} gradient="#F59E0B" icon="🧾" />
        <StatCard label="Trả hàng chờ xử lý" value={T.PendingReturns ?? 0} sub="Đang chờ duyệt" gradient="#8B5CF6" icon="↩" />
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16, marginBottom: 16 }}>
        <GlassCard style={{ padding: 0, overflow: "hidden" }}>
          <div style={{ padding: "14px 18px", borderBottom: "1px solid var(--border)", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span style={{ fontWeight: 600 }}>🧾 Yêu cầu mua gần đây</span>
            <button type="button" className="btn-ghost" style={{ minHeight: 28, padding: "4px 10px", fontSize: 12 }} onClick={() => navigate("/orgRequests")}>
              Xem tất cả →
            </button>
          </div>
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
              <TableHeader cols={["Mã", "Ngày", "Giá trị", "Trạng thái"]} />
              <tbody>
                {recentRequests.map(r => (
                  <tr key={r.CPRID} className="trow" style={{ borderBottom: "1px solid var(--border)" }}>
                    <td style={{ padding: "10px 16px" }}><IdBadge id={r.CPRID} /></td>
                    <td style={{ padding: "10px 16px", color: "var(--text-muted)", whiteSpace: "nowrap" }}>{fmtDateVi(r.RequestDate)}</td>
                    <td className="tabular-nums" style={{ padding: "10px 16px", textAlign: "right", fontWeight: 600, whiteSpace: "nowrap" }}>{fmtVnd(r.TotalEstimated)}</td>
                    <td style={{ padding: "10px 16px" }}><StatusBadge status={r.Status} /></td>
                  </tr>
                ))}
                {recentRequests.length === 0 && (
                  <tr><td colSpan={4} style={{ padding: 20, color: "var(--text-muted)", textAlign: "center" }}>Chưa có yêu cầu mua hàng.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </GlassCard>

        <GlassCard style={{ padding: 0, overflow: "hidden" }}>
          <div style={{ padding: "14px 18px", borderBottom: "1px solid var(--border)", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span style={{ fontWeight: 600 }}>🛒 Đơn hàng gần đây</span>
            <button type="button" className="btn-ghost" style={{ minHeight: 28, padding: "4px 10px", fontSize: 12 }} onClick={() => navigate("/orders")}>
              Xem tất cả →
            </button>
          </div>
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
              <TableHeader cols={["Mã", "Ngày", "Số tiền", "Trạng thái"]} />
              <tbody>
                {recentOrders.map(o => (
                  <tr key={o.OrderID} className="trow" style={{ borderBottom: "1px solid var(--border)" }}>
                    <td style={{ padding: "10px 16px" }}><IdBadge id={o.OrderID} /></td>
                    <td style={{ padding: "10px 16px", color: "var(--text-muted)", whiteSpace: "nowrap" }}>{fmtDateVi(o.OrderDate)}</td>
                    <td className="tabular-nums" style={{ padding: "10px 16px", textAlign: "right", fontWeight: 600, whiteSpace: "nowrap" }}>{fmtVnd(o.Bill)}</td>
                    <td style={{ padding: "10px 16px" }}><StatusBadge status={o.Status} /></td>
                  </tr>
                ))}
                {recentOrders.length === 0 && (
                  <tr><td colSpan={4} style={{ padding: 20, color: "var(--text-muted)", textAlign: "center" }}>Chưa có đơn hàng.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </GlassCard>
      </div>

      <GlassCard style={{ padding: 0, overflow: "hidden" }}>
        <div style={{ padding: "14px 18px", borderBottom: "1px solid var(--border)", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <span style={{ fontWeight: 600 }}>↩ Trả hàng gần đây</span>
          <button type="button" className="btn-ghost" style={{ minHeight: 28, padding: "4px 10px", fontSize: 12 }} onClick={() => navigate("/returns")}>
            Xem tất cả →
          </button>
        </div>
        <div style={{ overflowX: "auto" }}>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
            <TableHeader cols={["Mã trả", "Đơn gốc", "Sản phẩm", "SL", "Hoàn tiền", "Trạng thái"]} />
            <tbody>
              {recentReturns.map(r => (
                <tr key={r.ReturnID} className="trow" style={{ borderBottom: "1px solid var(--border)" }}>
                  <td style={{ padding: "10px 16px" }}><IdBadge id={r.ReturnID} /></td>
                  <td style={{ padding: "10px 16px", color: "var(--text-muted)" }}>{r.OriginalOrderID}</td>
                  <td style={{ padding: "10px 16px", fontWeight: 600 }}>{r.ProductID}</td>
                  <td className="tabular-nums" style={{ padding: "10px 16px", textAlign: "right" }}>{r.Quantity}</td>
                  <td className="tabular-nums" style={{ padding: "10px 16px", textAlign: "right", fontWeight: 600 }}>
                    {r.Status === "Rejected" ? "—" : fmtVnd(r.RefundAmount)}
                  </td>
                  <td style={{ padding: "10px 16px" }}><StatusBadge status={r.Status} /></td>
                </tr>
              ))}
              {recentReturns.length === 0 && (
                <tr><td colSpan={6} style={{ padding: 20, color: "var(--text-muted)", textAlign: "center" }}>Chưa có yêu cầu trả hàng.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </GlassCard>
    </div>
  );
};
