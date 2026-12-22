import { useState, useEffect, useCallback } from "react";
import { apiFetch, apiPost } from "../../api/client";
import { useTableView } from "../../utils/tableView";
import { fmtVnd, catVi, unitVi, CATS } from "../../utils/format";
import { GlassCard, GlassInput, GlassSelect, Label, IdBadge, TableHeader, showToast } from "../../components/ui";
import { todayIso } from "../../utils/promise";
import { DataTable } from "../../components/data/DataTable";
import { PageHeader } from "../../components/layout/PageHeader";

export const OrgCatalog = () => {
  const [products, setProducts] = useState([]);
  const [stock, setStock] = useState({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [cart, setCart] = useState({});
  const [note, setNote] = useState("");
  const [requestedDate, setRequestedDate] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.all([apiFetch("/products"), apiFetch("/inventory")])
      .then(([p, inv]) => {
        const byProduct = {};
        inv.forEach(i => { byProduct[i.ProductID] = (byProduct[i.ProductID] || 0) + Number(i.QuantityAvailable || 0); });
        setProducts(p);
        setStock(byProduct);
        setLoading(false);
      })
      .catch(e => {
        const msg = e.message || "Không tải được danh mục sản phẩm.";
        setError(msg);
        showToast(msg, "error");
        setLoading(false);
      });
  }, []);

  useEffect(() => { load(); }, [load]);

  const setQty = (productId, value) => {
    const qty = Math.max(0, Math.min(99999, parseInt(value, 10) || 0));
    setCart(prev => {
      const next = { ...prev };
      if (qty > 0) next[productId] = qty;
      else delete next[productId];
      return next;
    });
  };

  const lines = Object.entries(cart).map(([ProductID, Quantity]) => {
    const product = products.find(p => p.ProductID === ProductID) || {};
    return { ProductID, Quantity, ProductName: product.ProductName, UnitPrice: Number(product.UnitPrice || 0) };
  });
  const total = lines.reduce((a, l) => a + l.UnitPrice * l.Quantity, 0);

  const submit = async () => {
    if (lines.length === 0) { showToast("Chọn ít nhất một sản phẩm và số lượng.", "error"); return; }
    setSubmitting(true);
    try {
      const res = await apiPost("/customer-purchase-requests", {
        Items: lines.map(l => ({ ProductID: l.ProductID, Quantity: l.Quantity })),
        Note: note || undefined,
        RequestedDate: requestedDate || undefined,
      });
      showToast(`Đã gửi yêu cầu ${res.CPRID} · ${res.ItemCount} dòng hàng · ${fmtVnd(res.TotalEstimated)}.`);
      setCart({});
      setNote("");
      setRequestedDate("");
    } catch (e) { showToast(e.message || "Gửi yêu cầu mua hàng thất bại.", "error"); }
    setSubmitting(false);
  };

  const keyword = search.trim().toLowerCase();
  const filtered = products.filter(p =>
    (!category || catVi(p.Category) === category) &&
    (!keyword || String(p.ProductName || "").toLowerCase().includes(keyword) || String(p.ProductID || "").toLowerCase().includes(keyword))
  );

  const tv = useTableView(filtered, {
    id: r => r.ProductID,
    name: r => r.ProductName,
    cat: r => catVi(r.Category),
    price: r => Number(r.UnitPrice || 0),
    stock: r => stock[r.ProductID] || 0,
  });

  const cols = [
    { label: "Mã hàng", sort: "id" },
    { label: "Tên sản phẩm", sort: "name" },
    { label: "Danh mục", sort: "cat" },
    { label: "ĐVT" },
    { label: "Giá B2B", sort: "price", align: "right" },
    { label: "Tồn khả dụng", sort: "stock", align: "right" },
    { label: "Số lượng yêu cầu" },
  ];

  return (
    <div className="fade-up">
      <PageHeader
        crumb="DANH MỤC SẢN PHẨM"
        title="Danh mục hàng hóa B2B"
        sub={`${products.length} mặt hàng · Giá bán doanh nghiệp đã bao gồm chính sách B2B`}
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
            <div style={{ flex: "1 1 280px" }}>
              <GlassInput aria-label="Tìm sản phẩm" placeholder="🔍 Tìm theo mã hàng hoặc tên sản phẩm..." value={search} onChange={e => setSearch(e.target.value)} />
            </div>
            <div style={{ flex: "0 0 210px" }}>
              <GlassSelect aria-label="Lọc theo danh mục" value={category} onChange={e => setCategory(e.target.value)}>
                <option value="">— Tất cả danh mục —</option>
                {CATS.map(c => <option key={c} value={c}>{c}</option>)}
              </GlassSelect>
            </div>
          </>
        }
        emptyProps={{ icon: "📦", title: "Không có sản phẩm phù hợp", sub: "Thử từ khóa hoặc danh mục khác." }}
        renderRow={p => (
          <tr key={p.ProductID} className="trow" style={{ borderBottom: "1px solid var(--border)" }}>
            <td style={{ padding: "12px 16px", whiteSpace: "nowrap" }}><IdBadge id={p.ProductID} /></td>
            <td style={{ padding: "12px 16px", fontWeight: 600 }}>{p.ProductName}</td>
            <td style={{ padding: "12px 16px", whiteSpace: "nowrap" }}>{catVi(p.Category)}</td>
            <td style={{ padding: "12px 16px", whiteSpace: "nowrap" }}>{unitVi(p)}</td>
            <td className="tabular-nums" style={{ padding: "12px 16px", textAlign: "right", fontWeight: 600, whiteSpace: "nowrap" }}>{fmtVnd(p.UnitPrice)}</td>
            <td className="tabular-nums" style={{ padding: "12px 16px", textAlign: "right", whiteSpace: "nowrap" }}>{(stock[p.ProductID] || 0).toLocaleString("vi-VN")}</td>
            <td style={{ padding: "12px 16px", whiteSpace: "nowrap" }}>
              <input
                className="glass-input tabular-nums"
                aria-label={`Số lượng yêu cầu cho ${p.ProductName}`}
                type="number"
                min="0"
                step="1"
                style={{ width: 92, padding: "6px 10px", textAlign: "right" }}
                value={cart[p.ProductID] ?? ""}
                placeholder="0"
                onChange={e => setQty(p.ProductID, e.target.value)}
              />
            </td>
          </tr>
        )}
      />

      <GlassCard style={{ marginTop: 16, padding: 20 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12, flexWrap: "wrap", gap: 10 }}>
          <div style={{ fontFamily: "var(--font-head)", fontWeight: 600, fontSize: 15 }}>Danh sách yêu cầu mua ({lines.length} dòng)</div>
          <div className="tabular-nums" style={{ fontSize: 14 }}>
            Tổng giá trị dự kiến: <b style={{ color: "var(--primary-soft-text)", fontSize: 17 }}>{fmtVnd(total)}</b>
          </div>
        </div>
        {lines.length === 0 ? (
          <div style={{ fontSize: 13, color: "var(--text-muted)", padding: "8px 0" }}>
            Chưa chọn sản phẩm. Nhập số lượng ở bảng trên để thêm vào yêu cầu.
          </div>
        ) : (
          <div style={{ overflowX: "auto", marginBottom: 12, border: "1px solid var(--border)", borderRadius: 10 }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
              <TableHeader cols={["Mã hàng", "Sản phẩm", "Số lượng", "Đơn giá", "Thành tiền", ""]} />
              <tbody>
                {lines.map(l => (
                  <tr key={l.ProductID} style={{ borderBottom: "1px solid var(--border)" }}>
                    <td style={{ padding: "10px 16px", whiteSpace: "nowrap" }}><IdBadge id={l.ProductID} /></td>
                    <td style={{ padding: "10px 16px", fontWeight: 600 }}>{l.ProductName}</td>
                    <td className="tabular-nums" style={{ padding: "10px 16px", textAlign: "right" }}>{l.Quantity}</td>
                    <td className="tabular-nums" style={{ padding: "10px 16px", textAlign: "right", whiteSpace: "nowrap" }}>{fmtVnd(l.UnitPrice)}</td>
                    <td className="tabular-nums" style={{ padding: "10px 16px", textAlign: "right", fontWeight: 600, whiteSpace: "nowrap" }}>{fmtVnd(l.UnitPrice * l.Quantity)}</td>
                    <td style={{ padding: "10px 16px", textAlign: "right" }}>
                      <button type="button" className="btn-danger" style={{ fontSize: 11, padding: "4px 10px", minHeight: 28 }} onClick={() => setQty(l.ProductID, 0)}>Bỏ</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div style={{ display: "grid", gap: 12, marginTop: 8 }}>
          <div><Label>NGÀY MUỐN NHẬN HÀNG (KHÔNG BẮT BUỘC)</Label><GlassInput type="date" min={todayIso()} value={requestedDate} onChange={e => setRequestedDate(e.target.value)} /></div>
          <div><Label>GHI CHÚ CHO YÊU CẦU</Label><GlassInput value={note} onChange={e => setNote(e.target.value)} placeholder="Thời hạn giao hàng, địa điểm nhận, yêu cầu chứng từ..." /></div>
          <div>
            <button type="button" className="btn-primary" onClick={submit} disabled={submitting || lines.length === 0}>
              {submitting ? "Đang gửi..." : "Gửi yêu cầu mua hàng"}
            </button>
          </div>
        </div>
      </GlassCard>
    </div>
  );
};
