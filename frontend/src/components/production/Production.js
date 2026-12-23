import { useState, useEffect, useCallback } from "react";
import { apiFetch, apiPost, apiPut, apiDel } from "../../api/client";
import { GlassCard, EmptyState, Spinner, GlassInput, GlassSelect, Label, showToast, askConfirm } from "../ui";
import { Tag, Notice, boxStyle, muted } from "../ui/notice";
import { PageHeader } from "../layout/PageHeader";

const day = (d) => (d ? String(d).slice(0, 10).split("-").reverse().join("/") : "—");
const newKey = () => `ui-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
const STATUS = { Open: ["Đang mở", "info"], Completed: ["Hoàn thành", "success"], Cancelled: ["Đã hủy", "danger"] };
const row = { display: "flex", flexWrap: "wrap", gap: 10, alignItems: "flex-end" };
const Field = ({ label, children }) => <div><Label>{label}</Label>{children}</div>;

const Quote = ({ recipes, onCreated, fail }) => {
  const [sku, setSku] = useState("");
  const [quantity, setQuantity] = useState("");
  const [wanted, setWanted] = useState("");
  const [result, setResult] = useState(null);
  const [key, setKey] = useState(newKey);
  const [busy, setBusy] = useState(false);
  const product = sku || recipes[0]?.ProductID || "";
  const reset = (set) => (e) => { set(e.target.value); setResult(null); setKey(newKey()); };
  const ask = async () => {
    setBusy(true);
    try {
      setResult(await apiFetch(`/ctp?product_id=${encodeURIComponent(product)}&quantity=${Number(quantity)}${wanted ? `&requested_date=${wanted}` : ""}`));
      fail("");
    } catch (e) { fail(e.message); }
    setBusy(false);
  };
  const create = async () => {
    setBusy(true);
    try {
      const made = await apiPost("/production-orders", { ProductID: result.ProductID, Quantity: result.ToProduce, ClientKey: key });
      showToast(`Đã tạo lệnh ${made.ProductionOrderID}, xong ngày ${day(made.DueDate)}.`);
      setResult(null); setKey(newKey()); fail(""); onCreated();
    } catch (e) { fail(e.message); }
    setBusy(false);
  };
  return (
    <GlassCard style={{ display: "grid", gap: 12 }}>
      <strong>Bao giờ giao được (CTP)</strong>
      <div style={row}>
        <Field label="THÀNH PHẨM">
          <GlassSelect aria-label="Thành phẩm" value={product} onChange={reset(setSku)}>
            {recipes.map(r => <option key={r.ProductID} value={r.ProductID}>{r.ProductID} · {r.ProductName}</option>)}
          </GlassSelect>
        </Field>
        <Field label="SỐ LƯỢNG"><GlassInput aria-label="Số lượng cần" type="number" min="1" value={quantity} onChange={reset(setQuantity)} /></Field>
        <Field label="NGÀY KHÁCH CẦN"><GlassInput aria-label="Ngày khách cần" type="date" value={wanted} onChange={reset(setWanted)} /></Field>
        <button type="button" className="btn-primary" disabled={busy || !product || !(Number(quantity) >= 1)} onClick={ask}>Tính</button>
      </div>
      {result && (
        <div style={{ ...boxStyle, display: "grid", gap: 8 }}>
          <div>
            <strong>{result.EarliestDate ? `Sớm nhất: ${day(result.EarliestDate)}` : "Chưa hứa được ngày"}</strong>{" "}
            {result.MeetsRequestedDate === true && <Tag tone="success">Kịp ngày khách cần</Tag>}
            {result.MeetsRequestedDate === false && <Tag tone="danger">Không kịp ngày khách cần</Tag>}
          </div>
          <div style={muted}>Có sẵn hoặc đang về: {result.FromAvailability} · Cần sản xuất: {result.ToProduce}{result.WorkCenterID ? ` · Tổ máy ${result.WorkCenterID}` : ""}</div>
          {result.Blocker && <Notice tone="danger">{result.Blocker}</Notice>}
          {result.Materials.map(m => (
            <div key={m.ProductID} style={muted}>
              {m.ProductID}: cần {m.Required}, từ kho {m.FromStock}, đang về {m.Incoming}
              {m.Shortage ? `, thiếu ${m.Shortage}` : `, đủ ngày ${day(m.ReadyDate)}`}
            </div>
          ))}
          {result.Schedule.length > 0 && <div style={muted}>Lịch máy: {result.Schedule.map(s => `${day(s.Date)} (${s.Minutes} phút)`).join(", ")}</div>}
          {result.ToProduce > 0 && result.EarliestDate &&
            <div><button type="button" className="btn-primary" disabled={busy} onClick={create}>Tạo lệnh sản xuất {result.ToProduce}</button></div>}
          <div style={muted}>Đây là tính toán theo số liệu lúc này, chưa giữ chỗ cho đến khi tạo lệnh.</div>
        </div>
      )}
    </GlassCard>
  );
};

const Orders = ({ orders, reload, fail }) => {
  const [cancelling, setCancelling] = useState(null);
  const [reason, setReason] = useState("");
  const act = async (path, body, done) => {
    try { await apiPost(path, body); showToast(done); setCancelling(null); fail(""); reload(); }
    catch (e) { fail(e.message); }
  };
  if (!orders.length) return <GlassCard><EmptyState title="Chưa có lệnh sản xuất" sub="Khai báo tổ máy và định mức bên dưới, rồi tính CTP để tạo lệnh." /></GlassCard>;
  return orders.map(o => (
    <GlassCard key={o.ProductionOrderID} style={{ display: "grid", gap: 6 }}>
      <div style={{ ...row, justifyContent: "space-between", alignItems: "center" }}>
        <strong>{o.ProductionOrderID} · {o.ProductID} × {o.Quantity}</strong>
        <span style={muted}>{o.WorkCenterID} · {day(o.StartDate)} → {day(o.DueDate)}</span>
        <Tag tone={STATUS[o.Status][1]}>{STATUS[o.Status][0]}</Tag>
      </div>
      <div style={muted}>{o.Materials.map(m => o.Status === "Open" ? `${m.ProductID}: giữ ${m.Reserved}/${m.Required}`
        : `${m.ProductID}: ${o.Status === "Completed" ? "đã dùng" : "định dùng"} ${m.Required}`).join(" · ")}</div>
      {o.MaterialLate && <Notice tone="warning">Nguyên liệu không về kịp ngày bắt đầu, cần xếp lại lịch.</Notice>}
      {o.Status === "Open" && (
        <div style={row}>
          <button type="button" className="btn-primary" onClick={() => act(`/production-orders/${o.ProductionOrderID}/complete`, {}, "Đã nhập kho thành phẩm.")}>Hoàn thành</button>
          <button type="button" className="btn-ghost" onClick={() => act(`/production-orders/${o.ProductionOrderID}/reschedule`, {}, "Đã xếp lại lịch.")}>Xếp lại lịch</button>
          <button type="button" className="btn-danger" onClick={() => { setCancelling(o.ProductionOrderID); setReason(""); }}>Hủy lệnh</button>
          {cancelling === o.ProductionOrderID && <>
            <GlassInput aria-label="Lý do hủy lệnh" placeholder="Lý do hủy" maxLength={255} value={reason} onChange={e => setReason(e.target.value)} />
            <button type="button" className="btn-danger" disabled={!reason.trim()} onClick={() => act(`/production-orders/${o.ProductionOrderID}/cancel`, { Reason: reason.trim() }, "Đã hủy lệnh.")}>Xác nhận hủy</button>
          </>}
        </div>
      )}
    </GlassCard>
  ));
};

const Setup = ({ centers, recipes, products, warehouses, reload, fail }) => {
  const [center, setCenter] = useState({ WorkCenterID: "", Name: "", WarehouseID: "", MinutesPerDay: "480" });
  const [recipe, setRecipe] = useState({ ProductID: "", WorkCenterID: "", SetupMinutes: "0", MinutesPerUnit: "", Items: [{ ProductID: "", Quantity: "1" }] });
  const save = async (work, done) => {
    try { await work(); showToast(done); fail(""); reload(); }
    catch (e) { fail(e.message); }
  };
  const addCenter = () => save(() => apiPost("/work-centers", { ...center, WarehouseID: center.WarehouseID || warehouses[0]?.WarehouseID, MinutesPerDay: Number(center.MinutesPerDay) }), "Đã thêm tổ máy.");
  const target = recipe.ProductID || products[0]?.ProductID || "";
  const addRecipe = () => save(() => apiPut(`/recipes/${target}`, {
    WorkCenterID: recipe.WorkCenterID || centers[0]?.WorkCenterID, SetupMinutes: Number(recipe.SetupMinutes), MinutesPerUnit: Number(recipe.MinutesPerUnit),
    Items: recipe.Items.filter(i => i.ProductID).map(i => ({ ProductID: i.ProductID, Quantity: Number(i.Quantity) })),
  }), "Đã lưu định mức.");
  const remove = async (sku) => {
    if (await askConfirm(`Xóa định mức của ${sku}? Lệnh đang mở không bị ảnh hưởng.`)) save(() => apiDel(`/recipes/${sku}`), "Đã xóa định mức.");
  };
  const setItem = (n, field, value) => setRecipe({ ...recipe, Items: recipe.Items.map((i, k) => (k === n ? { ...i, [field]: value } : i)) });
  const options = products.map(p => <option key={p.ProductID} value={p.ProductID}>{p.ProductID} · {p.ProductName}</option>);
  return (
    <>
      <GlassCard style={{ display: "grid", gap: 10 }}>
        <strong>Tổ máy</strong>
        {centers.map(c => <div key={c.WorkCenterID} style={muted}>{c.WorkCenterID} · {c.Name} · kho {c.WarehouseID} · {c.MinutesPerDay} phút/ngày</div>)}
        <div style={row}>
          <Field label="MÃ"><GlassInput aria-label="Mã tổ máy" value={center.WorkCenterID} onChange={e => setCenter({ ...center, WorkCenterID: e.target.value })} /></Field>
          <Field label="TÊN"><GlassInput aria-label="Tên tổ máy" value={center.Name} onChange={e => setCenter({ ...center, Name: e.target.value })} /></Field>
          <Field label="KHO"><GlassSelect aria-label="Kho của tổ máy" value={center.WarehouseID} onChange={e => setCenter({ ...center, WarehouseID: e.target.value })}>
            {warehouses.map(w => <option key={w.WarehouseID} value={w.WarehouseID}>{w.WarehouseID}</option>)}
          </GlassSelect></Field>
          <Field label="PHÚT/NGÀY"><GlassInput aria-label="Phút mỗi ngày" type="number" min="1" max="1440" value={center.MinutesPerDay} onChange={e => setCenter({ ...center, MinutesPerDay: e.target.value })} /></Field>
          <button type="button" className="btn-ghost" disabled={!center.WorkCenterID.trim() || !center.Name.trim()} onClick={addCenter}>Thêm tổ máy</button>
        </div>
      </GlassCard>
      <GlassCard style={{ display: "grid", gap: 10 }}>
        <strong>Định mức (một cấp)</strong>
        {recipes.map(r => (
          <div key={r.ProductID} style={{ ...row, alignItems: "center" }}>
            <span style={muted}>{r.ProductID}: {r.Items.map(i => `${i.Quantity} × ${i.ProductID}`).join(", ")} · {r.WorkCenterID} · {r.MinutesPerUnit} phút/sp</span>
            <button type="button" className="btn-ghost" onClick={() => remove(r.ProductID)}>Xóa</button>
          </div>
        ))}
        <div style={row}>
          <Field label="THÀNH PHẨM"><GlassSelect aria-label="Thành phẩm định mức" value={target} onChange={e => setRecipe({ ...recipe, ProductID: e.target.value })}>{options}</GlassSelect></Field>
          <Field label="TỔ MÁY"><GlassSelect aria-label="Tổ máy định mức" value={recipe.WorkCenterID} onChange={e => setRecipe({ ...recipe, WorkCenterID: e.target.value })}>
            {centers.map(c => <option key={c.WorkCenterID} value={c.WorkCenterID}>{c.WorkCenterID}</option>)}
          </GlassSelect></Field>
          <Field label="PHÚT CHUẨN BỊ"><GlassInput aria-label="Phút chuẩn bị" type="number" min="0" value={recipe.SetupMinutes} onChange={e => setRecipe({ ...recipe, SetupMinutes: e.target.value })} /></Field>
          <Field label="PHÚT MỖI SẢN PHẨM"><GlassInput aria-label="Phút mỗi sản phẩm" type="number" min="1" value={recipe.MinutesPerUnit} onChange={e => setRecipe({ ...recipe, MinutesPerUnit: e.target.value })} /></Field>
        </div>
        {recipe.Items.map((item, n) => (
          <div key={n} style={row}>
            <Field label="NGUYÊN LIỆU"><GlassSelect aria-label={`Nguyên liệu ${n + 1}`} value={item.ProductID} onChange={e => setItem(n, "ProductID", e.target.value)}><option value="">— chọn —</option>{options}</GlassSelect></Field>
            <Field label="ĐỊNH MỨC"><GlassInput aria-label={`Định mức ${n + 1}`} type="number" min="1" value={item.Quantity} onChange={e => setItem(n, "Quantity", e.target.value)} /></Field>
          </div>
        ))}
        <div style={row}>
          <button type="button" className="btn-ghost" onClick={() => setRecipe({ ...recipe, Items: [...recipe.Items, { ProductID: "", Quantity: "1" }] })}>+ Nguyên liệu</button>
          <button type="button" className="btn-primary" disabled={!centers.length || !(Number(recipe.MinutesPerUnit) >= 1) || !recipe.Items.some(i => i.ProductID)} onClick={addRecipe}>Lưu định mức</button>
        </div>
      </GlassCard>
    </>
  );
};

export const Production = () => {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    try {
      const [centers, recipes, orders, products, warehouses] = await Promise.all(
        ["/work-centers", "/recipes", "/production-orders", "/products", "/warehouses"].map(apiFetch));
      setData({ centers, recipes, orders, products, warehouses });
    } catch (e) { setError(e.message || "Không tải được dữ liệu sản xuất."); }
  }, []);
  useEffect(() => { load(); }, [load]);
  return (
    <div style={{ display: "grid", gap: 16 }}>
      <PageHeader crumb="KHO" title="Sản xuất (CTP)" sub="Định mức một cấp, một công đoạn, nghỉ Chủ nhật. Số liệu do người dùng nhập." />
      {error && <Notice tone="danger" role="alert">{error}</Notice>}
      {!data && !error && <Spinner />}
      {data && <>
        {data.recipes.length > 0 && <Quote recipes={data.recipes} onCreated={load} fail={setError} />}
        <Orders orders={data.orders} reload={load} fail={setError} />
        <Setup {...data} reload={load} fail={setError} />
      </>}
    </div>
  );
};
