import { useState, useEffect, useCallback } from "react";
import { apiFetch, apiPost, apiPut } from "../../api/client";
import { GlassCard, EmptyState, Spinner, GlassInput, GlassSelect, Label, showToast } from "../ui";
import { Tag, Notice, Facts, boxStyle, muted } from "../ui/notice";
import { PageHeader } from "../layout/PageHeader";

const STATUS = { REORDER: ["Cần đặt", "warning"], EXCESS: ["Tồn dư", "info"], SLOW: ["Bán chậm", "neutral"], OK: ["Đủ hàng", "success"] };
const day = (d) => (d ? String(d).slice(0, 10).split("-").reverse().join("/") : "—");
const num = (v) => (v == null ? "—" : Number(v).toLocaleString("vi-VN"));
const newKey = () => `ui-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
const row = { display: "flex", flexWrap: "wrap", gap: 10, alignItems: "flex-end" };
const POLICY = [["MinOrderQty", "Đặt tối thiểu (MOQ)"], ["PackSize", "Quy cách đóng gói"], ["ReviewDays", "Chu kỳ xem xét (ngày)"]];

const PolicyForm = ({ item, onSaved, fail }) => {
  const [form, setForm] = useState(item.Policy);
  const save = async () => {
    try {
      await apiPut(`/replenishment/${encodeURIComponent(item.ProductID)}/policy`,
        Object.fromEntries(Object.entries(form).map(([k, v]) => [k, Number(v)])));
      showToast("Đã lưu thông số đặt hàng."); onSaved();
    } catch (e) { fail(e.message); }
  };
  return (
    <div style={{ ...boxStyle, ...row }}>
      {POLICY.map(([key, label]) => (
        <div key={key}><Label>{label}</Label>
          <GlassInput aria-label={label} type="number" min="1" value={form[key]} onChange={e => setForm({ ...form, [key]: e.target.value })} />
        </div>
      ))}
      <div><Label>Mức phục vụ</Label>
        <GlassSelect aria-label="Mức phục vụ" value={form.ServiceLevel} onChange={e => setForm({ ...form, ServiceLevel: e.target.value })}>
          {[90, 95, 99].map(v => <option key={v} value={v}>{v}%</option>)}
        </GlassSelect>
      </div>
      <button type="button" className="btn-primary" onClick={save}>Lưu thông số</button>
    </div>
  );
};

const Card = ({ item, reload, fail }) => {
  const [quantity, setQuantity] = useState(String(item.SuggestedQuantity || ""));
  const [reason, setReason] = useState("");
  const [dismissing, setDismissing] = useState(false);
  const [editing, setEditing] = useState(false);
  const [key, setKey] = useState(newKey);
  const [busy, setBusy] = useState(false);
  const send = async (body) => {
    setBusy(true);
    try {
      const done = await apiPost(`/replenishment/${encodeURIComponent(item.ProductID)}/decision`, { ...body, ClientKey: key });
      showToast(done.PRID ? `Đã tạo ${done.PRID}, chờ duyệt ở trang Mua hàng.` : "Đã bỏ qua đề xuất.");
      setKey(newKey()); setDismissing(false); fail(""); reload();
    } catch (e) { fail(e.message); }
    setBusy(false);
  };
  const [label, tone] = STATUS[item.Status];
  return (
    <GlassCard style={{ display: "grid", gap: 10 }}>
      <div style={{ ...row, justifyContent: "space-between", alignItems: "center" }}>
        <strong>{item.ProductID} · {item.ProductName}</strong>
        <div style={row}>
          {item.StockoutRisk && <Tag tone="danger">Nguy cơ thiếu trước khi hàng về</Tag>}
          {item.Basis === "MANUAL" && <Tag>Theo ngưỡng đặt tay</Tag>}
          <Tag tone={tone}>{label}</Tag>
        </div>
      </div>
      <Facts items={[
        ["Khả dụng", num(item.Available)], ["Đang về", num(item.Incoming)], ["Đang đặt", num(item.Pipeline)],
        ["Cam kết chưa giữ", num(item.Committed)], ["Vị thế tồn", num(item.Position)],
        ["Điểm đặt hàng", num(item.ReorderPoint ?? item.ReorderLevel)], ["Tồn an toàn", num(item.SafetyStock)],
        ["Số ngày đủ bán", num(item.DaysOfInventory)], ["Vòng quay/năm (ước tính)", num(item.TurnoverPerYear)],
        ["Dự kiến thiếu", day(item.StockoutDate)], ["Nên đặt trước", day(item.OrderByDate)],
        ...(item.ExcessQuantity ? [["Vượt 180 ngày bán", num(item.ExcessQuantity)]] : []),
      ]} />
      <ul style={{ ...muted, margin: 0, paddingLeft: 18 }}>{item.Reasons.map(r => <li key={r}>{r}</li>)}</ul>
      {item.Dismissed && <Notice>Đã bỏ qua ngày {day(item.Dismissed.DecidedAt)}: {item.Dismissed.Reason}</Notice>}
      <div style={row}>
        {item.Status === "REORDER" && !item.Manufactured && (
          <>
            <div><Label>Số lượng mua</Label>
              <GlassInput aria-label={`Số lượng mua ${item.ProductID}`} type="number" min="1" value={quantity} onChange={e => setQuantity(e.target.value)} />
            </div>
            <button type="button" className="btn-primary" disabled={busy || !(Number(quantity) >= 1)}
              onClick={() => send({ Decision: "Accept", Quantity: Number(quantity) })}>Tạo yêu cầu mua</button>
            <button type="button" className="btn-ghost" onClick={() => setDismissing(!dismissing)}>Bỏ qua</button>
          </>
        )}
        {item.Status === "REORDER" && item.Manufactured && <Notice tone="info">Hàng tự sản xuất: lập lệnh ở trang Sản xuất (CTP).</Notice>}
        <button type="button" className="btn-ghost" aria-expanded={editing} onClick={() => setEditing(!editing)}>Thông số đặt hàng</button>
        {item.EstimatedValue != null && <span style={muted}>Ước tính {num(item.EstimatedValue)} ₫</span>}
      </div>
      {dismissing && (
        <div style={row}>
          <GlassInput aria-label="Lý do bỏ qua" placeholder="Lý do bỏ qua" maxLength={255} value={reason} onChange={e => setReason(e.target.value)} style={{ flex: 1 }} />
          <button type="button" className="btn-danger" disabled={busy || !reason.trim()}
            onClick={() => send({ Decision: "Dismiss", Reason: reason.trim() })}>Xác nhận bỏ qua</button>
        </div>
      )}
      {editing && <PolicyForm item={item} fail={fail} onSaved={() => { setEditing(false); reload(); }} />}
    </GlassCard>
  );
};

export const Replenishment = () => {
  const [data, setData] = useState(null);
  const [filter, setFilter] = useState("REORDER");
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const load = useCallback(async () => {
    try { setData(await apiFetch("/replenishment")); setLoadError(""); }
    catch (e) { setLoadError(e.message || "Không tải được."); }
  }, []);
  useEffect(() => { load(); }, [load]);
  const items = data?.Items || [];
  const shown = items.filter(i => !filter || i.Status === filter);
  return (
    <div style={{ display: "grid", gap: 16 }}>
      <PageHeader crumb="MUA HÀNG" title="Đề xuất nhập hàng"
        sub="Tính bằng thống kê cơ bản từ lịch sử bán, không phải AI. Chỉ tạo yêu cầu mua chờ duyệt, không tự đặt hàng." />
      <div><Label>HIỂN THỊ</Label>
        <GlassSelect aria-label="Hiển thị" value={filter} onChange={e => setFilter(e.target.value)}>
          {Object.entries(STATUS).map(([value, [label]]) => (
            <option key={value} value={value}>{label} ({items.filter(i => i.Status === value).length})</option>
          ))}
          <option value="">Tất cả ({items.length})</option>
        </GlassSelect>
      </div>
      {loadError && <Notice tone="danger" role="alert">{loadError} <button type="button" className="btn-ghost" onClick={load}>Thử lại</button></Notice>}
      {error && <Notice tone="danger" role="alert">{error}</Notice>}
      {!data && !loadError && <Spinner />}
      {data && shown.length === 0 && <GlassCard><EmptyState title="Không có sản phẩm nào ở mục này" /></GlassCard>}
      {shown.map(i => <Card key={`${i.ProductID}-${i.SuggestedQuantity}`} item={i} reload={load} fail={setError} />)}
    </div>
  );
};
