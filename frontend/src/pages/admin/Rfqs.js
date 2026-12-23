import { useState, useEffect, useCallback } from "react";
import { apiFetch, apiPost } from "../../api/client";
import { getAuth } from "../../auth/auth";
import { useTableView } from "../../utils/tableView";
import { fmtVnd } from "../../utils/format";
import { fmtDay } from "../../utils/promise";
import { GlassInput, GlassSelect, Label, IdBadge, Modal, askConfirm, showToast } from "../../components/ui";
import { Tag, Notice, boxStyle, muted } from "../../components/ui/notice";
import { DataTable } from "../../components/data/DataTable";
import { LineItemsEditor } from "../../components/data/LineItemsEditor";
import { PageHeader } from "../../components/layout/PageHeader";
import { RfqStatus, fmtWhen, itemLabel } from "../../components/purchasing/rfqShared";

const list = (v) => (Array.isArray(v) ? v : []);

const CreateRfqModal = ({ onClose, onCreated }) => {
  const [title, setTitle] = useState("");
  const [deadline, setDeadline] = useState("");
  const [note, setNote] = useState("");
  const [prid, setPrid] = useState("");
  const [warehouse, setWarehouse] = useState("");
  const [items, setItems] = useState([{ ProductID: "", Quantity: 1 }]);
  const [chosen, setChosen] = useState([]);
  const [refs, setRefs] = useState({ products: [], suppliers: [], warehouses: [], requisitions: [] });
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    Promise.all(["/products", "/suppliers", "/warehouses", "/purchase-requisitions"].map(p => apiFetch(p).catch(() => [])))
      .then(([products, suppliers, warehouses, requisitions]) => setRefs({
        products: list(products), suppliers: list(suppliers), warehouses: list(warehouses),
        requisitions: list(requisitions).filter(r => r.Status === "Approved"),
      }));
  }, []);

  const lines = items.filter(i => i.ProductID);
  const ready = title.trim() && deadline && (prid || lines.length > 0);
  const toggle = (id) => setChosen(c => (c.includes(id) ? c.filter(x => x !== id) : [...c, id]));

  const create = async () => {
    setBusy(true);
    try {
      const res = await apiPost("/rfqs", {
        Title: title.trim(), Deadline: new Date(deadline).toISOString(), Suppliers: chosen,
        ...(note.trim() ? { Note: note.trim() } : {}),
        ...(warehouse ? { WarehouseID: warehouse } : {}),
        ...(prid ? { PRID: prid } : { Items: lines.map(i => ({ ProductID: i.ProductID, Quantity: Number(i.Quantity) })) }),
      });
      showToast(res.message || "Đã tạo.");
      await onCreated(res.RFQID);
    } catch (e) { showToast(e.message || "Không tạo được RFQ.", "error"); setBusy(false); }
  };

  return (
    <Modal title="Tạo yêu cầu báo giá" onClose={onClose} wide>
      <div style={{ display: "grid", gap: 12 }}>
        <div><Label>TÊN YÊU CẦU</Label><GlassInput aria-label="Tên yêu cầu" maxLength={150} value={title} onChange={e => setTitle(e.target.value)} /></div>
        <div><Label>HẠN NỘP BÁO GIÁ (GIỜ MÁY BẠN)</Label><GlassInput aria-label="Hạn nộp" type="datetime-local" value={deadline} onChange={e => setDeadline(e.target.value)} /></div>
        <div>
          <Label>LẤY DÒNG HÀNG TỪ YÊU CẦU MUA ĐÃ DUYỆT (KHÔNG BẮT BUỘC)</Label>
          <GlassSelect aria-label="Yêu cầu mua" value={prid} onChange={e => setPrid(e.target.value)}>
            <option value="">Nhập dòng hàng thủ công</option>
            {refs.requisitions.map(r => <option key={r.PRID} value={r.PRID}>{r.PRID}</option>)}
          </GlassSelect>
        </div>
        {!prid && <LineItemsEditor items={items} products={refs.products} onChange={setItems} />}
        <div>
          <Label>KHO NHẬN</Label>
          <GlassSelect aria-label="Kho nhận" value={warehouse} onChange={e => setWarehouse(e.target.value)}>
            <option value="">Chưa xác định</option>
            {refs.warehouses.map(w => <option key={w.WarehouseID} value={w.WarehouseID}>{w.WarehouseName}</option>)}
          </GlassSelect>
        </div>
        <fieldset style={{ ...boxStyle, display: "flex", flexWrap: "wrap", gap: 12 }}>
          <legend style={{ fontSize: 12, fontWeight: 600 }}>Mời nhà cung cấp</legend>
          {refs.suppliers.map(s => (
            <label key={s.SupplierID} style={{ fontSize: 13, display: "flex", gap: 6, alignItems: "center" }}>
              <input type="checkbox" checked={chosen.includes(s.SupplierID)} onChange={() => toggle(s.SupplierID)} />
              {s.SupplierName}
            </label>
          ))}
        </fieldset>
        <div><Label>GHI CHÚ NỘI BỘ (NHÀ CUNG CẤP KHÔNG THẤY)</Label><GlassInput aria-label="Ghi chú nội bộ" maxLength={255} value={note} onChange={e => setNote(e.target.value)} /></div>
        <div style={{ display: "flex", gap: 8 }}>
          <button type="button" className="btn-primary" disabled={busy || !ready} onClick={create}>Lưu nháp</button>
          <button type="button" className="btn-ghost" onClick={onClose}>Hủy bỏ</button>
        </div>
      </div>
    </Modal>
  );
};

const QuoteCard = ({ quote, items, canAward, onAward }) => (
  <li style={{ ...boxStyle, display: "grid", gap: 6, fontSize: 13 }}>
    <div style={{ display: "flex", flexWrap: "wrap", gap: 8, justifyContent: "space-between" }}>
      <strong>{quote.SupplierName}</strong>
      <strong className="tabular-nums">{fmtVnd(quote.GrandTotal)} (gồm VAT)</strong>
    </div>
    <div style={muted}>
      Phiên bản {quote.Version} · giao {fmtDay(quote.DeliveryDate)}
      {quote.LeadTimeDays != null ? ` · lead time ${quote.LeadTimeDays} ngày` : ""}{quote.Note ? ` · ${quote.Note}` : ""}
    </div>
    {quote.Items.map(l => (
      <div key={l.LineNo} style={muted}>
        {items.find(i => i.LineNo === l.LineNo)?.ProductName}: {fmtVnd(l.UnitPrice)} · VAT {l.VatRate}%
        {l.MinQuantity ? ` · tối thiểu ${l.MinQuantity}` : ""}
      </div>
    ))}
    {quote.Issues.map(text => <Tag key={text} tone="danger">{text}</Tag>)}
    {onAward && (
      <div><button type="button" className="btn-primary" disabled={!canAward || quote.Issues.length > 0}
        onClick={() => onAward(quote)}>Trao thầu cho {quote.SupplierName}</button></div>
    )}
  </li>
);

const RfqModal = ({ rfqId, onClose, onChanged }) => {
  const [rfq, setRfq] = useState(null);
  const [reason, setReason] = useState("");
  const [stopReason, setStopReason] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => apiFetch(`/rfqs/${rfqId}`).then(setRfq)
    .catch(e => showToast(e.message || "Không tải được RFQ.", "error")), [rfqId]);
  useEffect(() => { load(); }, [load]);

  const act = async (action, body) => {
    setBusy(true);
    try {
      const res = await apiPost(`/rfqs/${rfqId}/${action}`, body);
      showToast(res.message || "Đã cập nhật.");
      setStopReason("");
      await load();
      await onChanged();
    } catch (e) { showToast(e.message || "Thao tác thất bại.", "error"); }
    setBusy(false);
  };
  const award = async (quote) => {
    const ok = await askConfirm(`Trao thầu cho ${quote.SupplierName} và tạo đơn mua ${fmtVnd(quote.GrandTotal)}?`, { confirmLabel: "Đồng ý" });
    if (ok) act("award", { QuoteID: quote.QuoteID, Reason: reason.trim() });
  };

  const own = rfq && rfq.CreatedBy === getAuth()?.username;
  const awarding = rfq?.Status === "Closed";

  return (
    <Modal title={`RFQ ${rfqId}`} onClose={onClose} wide>
      {!rfq ? <div style={muted}>Đang tải…</div> : (
        <div style={{ display: "grid", gap: 14 }}>
          <div style={{ ...boxStyle, fontSize: 13, display: "grid", gap: 4 }}>
            <div style={{ fontWeight: 600 }}>{rfq.Title} <RfqStatus status={rfq.Status} /></div>
            <div>Hạn nộp: {fmtWhen(rfq.Deadline)} · Người lập: {rfq.CreatedBy || "—"}{rfq.PRID ? ` · Từ ${rfq.PRID}` : ""}</div>
            <div>Đã mời: {rfq.Invites.map(s => s.SupplierName).join(", ") || "chưa mời ai"}</div>
            {rfq.Note && <div>Ghi chú nội bộ: {rfq.Note}</div>}
            {rfq.CloseReason && <div>Lý do đóng/hủy: {rfq.CloseReason}</div>}
          </div>
          <ul style={{ listStyle: "none", display: "grid", gap: 6 }}>
            {rfq.Items.map(i => <li key={i.LineNo} style={{ ...boxStyle, fontSize: 13 }}>{itemLabel(i)}</li>)}
          </ul>
          {rfq.Award && (
            <Notice tone="info">Đã chọn {rfq.Award.SupplierName}, đơn {rfq.Award.POID}. Lý do: {rfq.Award.Reason} ({rfq.Award.By}). Nhớ gửi đơn cho nhà cung cấp ở mục Nhập hàng.</Notice>
          )}

          <div>
            <h3 style={{ fontSize: 14, marginBottom: 6 }}>Báo giá ({rfq.Quotes.length})</h3>
            {!rfq.PricesVisible && <Notice tone="info">Giá được giấu cho đến khi đóng nhận báo giá.</Notice>}
            {awarding && own && <Notice>Bạn lập RFQ này nên một quản trị viên khác phải trao thầu.</Notice>}
            {awarding && !own && (
              <div style={{ margin: "8px 0" }}>
                <Label>LÝ DO CHỌN (BẮT BUỘC)</Label>
                <GlassInput aria-label="Lý do chọn" maxLength={255} value={reason} onChange={e => setReason(e.target.value)} />
              </div>
            )}
            <ul style={{ listStyle: "none", display: "grid", gap: 8 }}>
              {rfq.Quotes.map(q => rfq.PricesVisible
                ? <QuoteCard key={q.SupplierID} quote={q} items={rfq.Items} canAward={!busy && !own && !!reason.trim()} onAward={awarding ? award : null} />
                : <li key={q.SupplierID} style={{ ...boxStyle, fontSize: 13 }}>{q.SupplierName} · phiên bản {q.Version} · nộp {fmtWhen(q.SubmittedAt)}</li>)}
            </ul>
          </div>

          {rfq.Status === "Draft" && (
            <div><button type="button" className="btn-primary" disabled={busy} onClick={() => act("publish", {})}>Phát hành cho nhà cung cấp</button></div>
          )}
          {["Draft", "Published", "Closed"].includes(rfq.Status) && (
            <div style={{ ...boxStyle, display: "grid", gap: 8 }}>
              <Label>LÝ DO ĐÓNG SỚM HOẶC HỦY</Label>
              <GlassInput aria-label="Lý do đóng hoặc hủy" maxLength={255} value={stopReason} onChange={e => setStopReason(e.target.value)} />
              <div style={{ display: "flex", gap: 8 }}>
                {rfq.Status === "Published" && (
                  <button type="button" className="btn-teal" disabled={busy || !stopReason.trim()} onClick={() => act("close", { Reason: stopReason.trim() })}>Đóng nhận sớm</button>
                )}
                <button type="button" className="btn-danger" disabled={busy || !stopReason.trim()} onClick={() => act("cancel", { Reason: stopReason.trim() })}>Hủy RFQ</button>
              </div>
            </div>
          )}
          <div><button type="button" className="btn-ghost" onClick={onClose}>Đóng cửa sổ</button></div>
        </div>
      )}
    </Modal>
  );
};

export const Rfqs = () => {
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [openId, setOpenId] = useState(null);
  const [creating, setCreating] = useState(false);

  const load = useCallback(() => apiFetch("/rfqs")
    .then(r => { setData(list(r)); setError(null); })
    .catch(e => setError(e.message || "Không tải được danh sách RFQ."))
    .finally(() => setLoading(false)), []);
  useEffect(() => { load(); }, [load]);

  const tv = useTableView(data, { id: r => r.RFQID, title: r => r.Title, deadline: r => r.Deadline, status: r => r.Status });

  return (
    <div className="fade-up">
      <PageHeader crumb="MUA HÀNG" title="Báo giá (RFQ)" sub={`${data.length} yêu cầu · ${data.filter(r => r.Status === "Closed").length} chờ trao thầu`}
        action={<button type="button" className="btn-primary" onClick={() => setCreating(true)}>+ Tạo RFQ</button>} />
      <DataTable
        cols={[{ label: "Mã", sort: "id" }, { label: "Nội dung", sort: "title" }, { label: "Hạn nộp", sort: "deadline" },
          { label: "Trạng thái", sort: "status" }, { label: "Báo giá" }, { label: "Đơn mua" }, { label: "Thao tác" }]}
        view={tv} loading={loading} error={error} onRetry={load}
        emptyProps={{ icon: "📨", title: "Chưa có yêu cầu báo giá" }}
        renderRow={r => (
          <tr key={r.RFQID} className="trow" style={{ borderBottom: "1px solid var(--border)" }}>
            <td style={{ padding: "12px 16px", whiteSpace: "nowrap" }}><IdBadge id={r.RFQID} /></td>
            <td style={{ padding: "12px 16px" }}>{r.Title}</td>
            <td style={{ padding: "12px 16px", whiteSpace: "nowrap" }}>{fmtWhen(r.Deadline)}</td>
            <td style={{ padding: "12px 16px", whiteSpace: "nowrap" }}><RfqStatus status={r.Status} /></td>
            <td style={{ padding: "12px 16px" }}>{r.QuoteCount}/{r.InvitedCount}</td>
            <td style={{ padding: "12px 16px", whiteSpace: "nowrap" }}>{r.POID || "—"}</td>
            <td style={{ padding: "12px 16px" }}>
              <button type="button" className="btn-ghost" aria-label={`Xem ${r.RFQID}`} style={{ fontSize: 12, padding: "5px 12px" }} onClick={() => setOpenId(r.RFQID)}>Xem</button>
            </td>
          </tr>
        )}
      />
      {creating && <CreateRfqModal onClose={() => setCreating(false)} onCreated={async (id) => { setCreating(false); await load(); setOpenId(id); }} />}
      {openId && <RfqModal rfqId={openId} onClose={() => setOpenId(null)} onChanged={load} />}
    </div>
  );
};
