import { useState, useEffect, useCallback, Fragment } from "react";
import { CSVLink } from "react-csv";
import { apiFetch } from "../../api/client";
import { GlassCard, EmptyState, Spinner, GlassSelect, Label } from "../ui";
import { Tag, Notice, muted } from "../ui/notice";
import { PageHeader } from "../layout/PageHeader";

const RISK = { LOW: ["Thấp", "success"], WATCH: ["Cần theo dõi", "warning"], HIGH: ["Cao", "danger"] };
const day = (d) => String(d).slice(0, 10).split("-").reverse().join("/");
const value = (v, unit = "") => (v == null ? "—" : `${Number(v).toLocaleString("vi-VN")}${unit}`);
const cell = { padding: "10px 12px", textAlign: "left", borderBottom: "1px solid var(--border)", verticalAlign: "top" };

// Cột của file báo cáo: số thô, kèm cỡ mẫu để người đọc tự đánh giá độ tin cậy.
const CSV_COLUMNS = [
  ["SupplierID", "Mã NCC"], ["SupplierName", "Nhà cung cấp"], ["DuePOs", "PO đã đánh giá"], ["OnTimePOs", "PO đúng hạn"],
  ["OnTimeRate", "Đúng hạn %"], ["CompletedPOs", "PO đã nhận đủ"], ["AvgDelayDays", "Trễ trung bình (ngày)"],
  ["MedianDelayDays", "Trễ trung vị (ngày)"], ["FillRate", "Đáp ứng %"], ["FillLines", "Dòng tính đáp ứng"],
  ["ReceivedQuantity", "Số lượng đã nhận"], ["OverdueOpenPOs", "PO quá hạn còn mở"], ["SentPOs", "PO đã gửi"],
  ["RejectedPOs", "PO bị từ chối"], ["RfqInvited", "Lời mời RFQ"], ["RfqResponded", "Đã trả lời"],
  ["RfqMedianHours", "Giờ trả lời (trung vị)"], ["LeadTimeSamples", "Mẫu lead time"], ["LeadTimeAvgDays", "Lead time TB (ngày)"],
].map(([key, label]) => ({ key, label }));

const Prices = ({ rows }) => (
  <GlassCard style={{ display: "grid", gap: 6 }}>
    <strong>Lịch sử giá (trước VAT)</strong>
    {rows.length === 0 && <div style={muted}>Chưa có giá nào cho sản phẩm này.</div>}
    {rows.map((p, n) => (
      <div key={n} style={{ display: "flex", flexWrap: "wrap", gap: 12, fontSize: 13 }}>
        <span>{day(p.Date)}</span><span>{p.SupplierName}</span>
        <strong>{value(p.UnitPrice, " ₫")}</strong>
        <span style={muted}>{p.Source === "PO" ? "Đơn mua" : "Báo giá"} {p.DocumentID} · SL {p.Quantity}</span>
      </div>
    ))}
  </GlassCard>
);

export const SupplierPerformance = () => {
  const [months, setMonths] = useState("12");
  const [product, setProduct] = useState("");
  const [products, setProducts] = useState([]);
  const [data, setData] = useState(null);
  const [prices, setPrices] = useState([]);
  const [open, setOpen] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => { apiFetch("/products").then(setProducts).catch(() => setProducts([])); }, []);
  const load = useCallback(async () => {
    setData(null);
    const sku = encodeURIComponent(product);
    try {
      const [card, history] = await Promise.all([
        apiFetch(`/supplier-performance?months=${months}${product ? `&product_id=${sku}` : ""}`),
        product ? apiFetch(`/supplier-performance/prices?product_id=${sku}`) : Promise.resolve([]),
      ]);
      setData(card); setPrices(history); setError("");
    } catch (e) { setError(e.message || "Không tải được."); }
  }, [months, product]);
  useEffect(() => { load(); }, [load]);

  const rows = data?.Suppliers || [];
  const min = data?.Thresholds.MinSample;
  return (
    <div style={{ display: "grid", gap: 16 }}>
      <PageHeader crumb="MUA HÀNG" title="Đánh giá nhà cung cấp"
        sub="Tính từ đơn mua, phiếu nhập và báo giá. So với ngày hẹn ban đầu; hệ thống không tự loại nhà cung cấp."
        action={rows.length > 0 && (
          <CSVLink data={rows} headers={CSV_COLUMNS} filename={`danh-gia-ncc-${months}-thang.csv`} bom className="btn-teal"
            style={{ textDecoration: "none" }}>Xuất báo cáo</CSVLink>
        )} />
      <div style={{ display: "flex", flexWrap: "wrap", gap: 12 }}>
        <div><Label>KỲ XEM</Label>
          <GlassSelect aria-label="Kỳ xem" value={months} onChange={e => setMonths(e.target.value)}>
            {["3", "6", "12", "24"].map(m => <option key={m} value={m}>{m} tháng</option>)}
          </GlassSelect>
        </div>
        <div><Label>SẢN PHẨM</Label>
          <GlassSelect aria-label="Sản phẩm" value={product} onChange={e => setProduct(e.target.value)}>
            <option value="">Tất cả sản phẩm</option>
            {products.map(p => <option key={p.ProductID} value={p.ProductID}>{p.ProductID} · {p.ProductName}</option>)}
          </GlassSelect>
        </div>
      </div>
      {!product && <div style={muted}>Chọn một sản phẩm để so lead time và giá giữa các nhà cung cấp cùng bán sản phẩm đó.</div>}
      {error && <Notice tone="danger" role="alert">{error} <button type="button" className="btn-ghost" onClick={load}>Thử lại</button></Notice>}
      {!data && !error && <Spinner />}
      {data && rows.length === 0 && <GlassCard><EmptyState title="Chưa có nhà cung cấp nào cho sản phẩm này" /></GlassCard>}
      {rows.length > 0 && (
        <GlassCard style={{ overflowX: "auto", padding: 0 }}>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
            <thead>
              <tr>{["Nhà cung cấp", "Đúng hạn", "Ngày trễ (TB / trung vị)", "Đáp ứng", "Trả lời RFQ", ...(product ? ["Lead time"] : []), "Rủi ro", ""]
                .map((h, n) => <th key={n} style={{ ...cell, fontSize: 11, color: "var(--text-muted)" }}>{h}</th>)}</tr>
            </thead>
            <tbody>
              {rows.map(r => (
                <Fragment key={r.SupplierID}>
                  <tr>
                    <td style={cell}><strong>{r.SupplierName}</strong><div style={muted}>{r.SupplierID}</div></td>
                    <td style={cell}>
                      {r.Enough ? <strong>{value(r.OnTimeRate, "%")}</strong> : <span style={muted}>Chưa đủ dữ liệu</span>}
                      <div style={muted}>{r.OnTimePOs}/{r.DuePOs} đơn mua</div>
                    </td>
                    <td style={cell}>{value(r.AvgDelayDays)} / {value(r.MedianDelayDays)}<div style={muted}>{r.CompletedPOs} đơn đã nhận đủ</div></td>
                    <td style={cell}>{value(r.FillRate, "%")}<div style={muted}>{r.FillLines} dòng</div></td>
                    <td style={cell}>{r.RfqResponded}/{r.RfqInvited}<div style={muted}>{r.RfqMedianHours == null ? "—" : `${value(r.RfqMedianHours)} giờ`}</div></td>
                    {product && <td style={cell}>{value(r.LeadTimeAvgDays, " ngày")}<div style={muted}>{r.LeadTimeSamples} mẫu</div></td>}
                    <td style={cell}>
                      {r.Risk ? <Tag tone={RISK[r.Risk][1]}>{RISK[r.Risk][0]}</Tag> : <span style={muted}>Chưa xếp mức</span>}
                      {r.Flags.map(f => <div key={f.Code} style={muted}>{f.Text}</div>)}
                    </td>
                    <td style={cell}>
                      <button type="button" className="btn-ghost" aria-expanded={open === r.SupplierID}
                        onClick={() => setOpen(open === r.SupplierID ? null : r.SupplierID)}>Xu hướng</button>
                    </td>
                  </tr>
                  {open === r.SupplierID && (
                    <tr><td style={cell} colSpan={product ? 8 : 7}>
                      {r.Trend.length === 0 && <span style={muted}>Chưa có đơn mua nào đến hạn trong kỳ.</span>}
                      {r.Trend.map(t => (
                        <div key={t.Month} style={muted}>Tháng {t.Month.slice(5)}/{t.Month.slice(0, 4)}: {t.OnTime}/{t.Due} đơn đúng hạn</div>
                      ))}
                      <div style={muted}>Đã gửi {r.SentPOs} đơn, bị từ chối {r.RejectedPOs}; quá hạn còn mở {r.OverdueOpenPOs}; đã nhận {value(r.ReceivedQuantity)} đơn vị.</div>
                    </td></tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </GlassCard>
      )}
      {data && product && <Prices rows={prices} />}
      {data && (
        <div style={muted}>
          Dưới {min} đơn mua đã đánh giá thì không xếp mức rủi ro. Cảnh báo khi đúng hạn dưới {data.Thresholds.OnTimeMin}%,
          đáp ứng dưới {data.Thresholds.FillMin}%, có đơn quá hạn, bị từ chối nhiều hoặc đúng hạn giảm rõ.
          Chưa ghi nhận số hàng bị từ chối khi nhận, nên không có tỷ lệ lỗi.
        </div>
      )}
    </div>
  );
};
