import { useState, useEffect, useCallback } from "react";
import { apiFetch, apiPost } from "../../api/client";
import { useTableView } from "../../utils/tableView";
import { fmtVnd } from "../../utils/format";
import { fmtDay, todayIso } from "../../utils/promise";
import { GlassInput, Label, IdBadge, Modal, showToast } from "../../components/ui";
import { Notice, boxStyle, muted } from "../../components/ui/notice";
import { DataTable } from "../../components/data/DataTable";
import { PageHeader } from "../../components/layout/PageHeader";
import { RfqStatus, fmtWhen, itemLabel } from "../../components/purchasing/rfqShared";

const num = (v) => (v === "" || v === undefined ? undefined : Number(v));

const QuoteForm = ({ rfq, onSent }) => {
  const latest = rfq.Quotes[rfq.Quotes.length - 1];
  const [date, setDate] = useState(latest?.DeliveryDate || "");
  const [lead, setLead] = useState(latest?.LeadTimeDays ?? "");
  const [note, setNote] = useState(latest?.Note || "");
  const [lines, setLines] = useState(() => Object.fromEntries((latest?.Items || []).map(i =>
    [i.LineNo, { UnitPrice: String(i.UnitPrice), VatRate: String(i.VatRate), MinQuantity: String(i.MinQuantity || "") }])));
  const [busy, setBusy] = useState(false);
  const set = (lineNo, key, value) => setLines(all => ({ ...all, [lineNo]: { ...all[lineNo], [key]: value } }));
  const ready = date && rfq.Items.every(i => Number(lines[i.LineNo]?.UnitPrice) > 0);

  const send = async () => {
    setBusy(true);
    try {
      const res = await apiPost(`/supplier/rfqs/${rfq.RFQID}/quotes`, {
        DeliveryDate: date,
        ...(lead !== "" ? { LeadTimeDays: Number(lead) } : {}),
        ...(note.trim() ? { Note: note.trim() } : {}),
        Items: rfq.Items.map(i => {
          const l = lines[i.LineNo] || {};
          return { LineNo: i.LineNo, UnitPrice: Number(l.UnitPrice), VatRate: num(l.VatRate), MinQuantity: num(l.MinQuantity) };
        }),
      });
      showToast(res.message || "Đã gửi báo giá.");
      await onSent();
    } catch (e) { showToast(e.message || "Gửi không thành công.", "error"); }
    setBusy(false);
  };

  return (
    <div style={{ ...boxStyle, display: "grid", gap: 10 }}>
      <h3 style={{ fontSize: 14 }}>{latest ? "Nộp bản báo giá mới" : "Báo giá của bạn"}</h3>
      <div style={muted}>Đơn giá là bắt buộc cho mọi dòng. Bỏ trống VAT thì dùng thuế suất của sản phẩm.</div>
      {rfq.Items.map(i => (
        <fieldset key={i.LineNo} style={{ border: "none", display: "grid", gap: 6, gridTemplateColumns: "repeat(auto-fit, minmax(130px, 1fr))" }}>
          <legend style={{ fontSize: 13, fontWeight: 600, marginBottom: 4 }}>{itemLabel(i)}</legend>
          {[["UnitPrice", "Đơn giá"], ["VatRate", "VAT %"], ["MinQuantity", "Số tối thiểu"]].map(([key, text]) => (
            <div key={key}>
              <Label>{text.toUpperCase()}</Label>
              <GlassInput aria-label={`${text} dòng ${i.LineNo}`} type="number" min="0" value={lines[i.LineNo]?.[key] ?? ""}
                onChange={e => set(i.LineNo, key, e.target.value)} />
            </div>
          ))}
        </fieldset>
      ))}
      <div><Label>NGÀY GIAO</Label><GlassInput aria-label="Ngày giao" type="date" min={todayIso()} value={date} onChange={e => setDate(e.target.value)} /></div>
      <div><Label>SỐ NGÀY CHUẨN BỊ HÀNG (LEAD TIME)</Label><GlassInput aria-label="Lead time" type="number" min="0" value={lead} onChange={e => setLead(e.target.value)} /></div>
      <div><Label>GHI CHÚ</Label><GlassInput aria-label="Ghi chú báo giá" maxLength={255} value={note} onChange={e => setNote(e.target.value)} /></div>
      <div><button type="button" className="btn-primary" disabled={busy || !ready} onClick={send}>Gửi báo giá</button></div>
    </div>
  );
};

const SupplierRfqModal = ({ rfq, onClose, onChanged }) => (
  <Modal title={`Yêu cầu báo giá ${rfq.RFQID}`} onClose={onClose} wide>
    <div style={{ display: "grid", gap: 14 }}>
      <div style={{ ...boxStyle, fontSize: 13, display: "grid", gap: 4 }}>
        <div style={{ fontWeight: 600 }}>{rfq.Title}</div>
        <div>Hạn nộp: {fmtWhen(rfq.Deadline)} <RfqStatus status={rfq.Status} /></div>
      </div>
      <ul style={{ listStyle: "none", display: "grid", gap: 6 }}>
        {rfq.Items.map(i => <li key={i.LineNo} style={{ ...boxStyle, fontSize: 13 }}>{itemLabel(i)}</li>)}
      </ul>
      {rfq.Status === "Won" && (
        <Notice tone="info">{rfq.POID ? `Bên mua đã gửi đơn ${rfq.POID}; xác nhận ở mục Đơn mua hàng.` : "Bên mua đã chọn báo giá của bạn. Đơn mua sẽ xuất hiện khi được gửi."}</Notice>
      )}
      {rfq.Status === "Open" && <QuoteForm key={rfq.Quotes.length} rfq={rfq} onSent={onChanged} />}
      <div>
        <h3 style={{ fontSize: 14, marginBottom: 6 }}>Các bản đã nộp</h3>
        {rfq.Quotes.length === 0 ? <div style={muted}>Chưa nộp báo giá.</div> : (
          <ol style={{ listStyle: "none", display: "grid", gap: 6 }}>
            {[...rfq.Quotes].reverse().map(q => (
              <li key={q.Version} style={{ ...boxStyle, fontSize: 13 }}>
                <div style={{ fontWeight: 600 }}>Phiên bản {q.Version} · {fmtVnd(q.GrandTotal)} (gồm VAT)</div>
                <div style={muted}>Nộp {fmtWhen(q.SubmittedAt)} · giao {fmtDay(q.DeliveryDate)}{q.Note ? ` · ${q.Note}` : ""}</div>
              </li>
            ))}
          </ol>
        )}
      </div>
      <div><button type="button" className="btn-ghost" onClick={onClose}>Đóng</button></div>
    </div>
  </Modal>
);

export const SupplierRfqs = () => {
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [openId, setOpenId] = useState(null);

  const load = useCallback(() => apiFetch("/supplier/rfqs")
    .then(list => { setData(Array.isArray(list) ? list : []); setError(null); })
    .catch(e => setError(e.message || "Không tải được yêu cầu báo giá."))
    .finally(() => setLoading(false)), []);
  useEffect(() => { load(); }, [load]);

  const tv = useTableView(data, { id: r => r.RFQID, title: r => r.Title, deadline: r => r.Deadline, status: r => r.Status });
  const waiting = data.filter(r => r.Status === "Open" && r.Quotes.length === 0).length;
  const open = data.find(r => r.RFQID === openId);

  return (
    <div className="fade-up">
      <PageHeader crumb="CỔNG NHÀ CUNG CẤP" title="Yêu cầu báo giá" sub={`${data.length} yêu cầu · ${waiting} chưa báo giá`} />
      <DataTable
        cols={[{ label: "Mã", sort: "id" }, { label: "Nội dung", sort: "title" }, { label: "Hạn nộp", sort: "deadline" },
          { label: "Trạng thái", sort: "status" }, { label: "Đã nộp" }, { label: "Thao tác" }]}
        view={tv} loading={loading} error={error} onRetry={load}
        emptyProps={{ icon: "📨", title: "Chưa có yêu cầu báo giá nào mời bạn" }}
        renderRow={r => (
          <tr key={r.RFQID} className="trow" style={{ borderBottom: "1px solid var(--border)" }}>
            <td style={{ padding: "12px 16px", whiteSpace: "nowrap" }}><IdBadge id={r.RFQID} /></td>
            <td style={{ padding: "12px 16px" }}>{r.Title}</td>
            <td style={{ padding: "12px 16px", whiteSpace: "nowrap" }}>{fmtWhen(r.Deadline)}</td>
            <td style={{ padding: "12px 16px", whiteSpace: "nowrap" }}><RfqStatus status={r.Status} /></td>
            <td style={{ padding: "12px 16px" }}>{r.Quotes.length ? `${r.Quotes.length} bản` : "Chưa"}</td>
            <td style={{ padding: "12px 16px" }}>
              <button type="button" className="btn-ghost" style={{ fontSize: 12, padding: "5px 12px", whiteSpace: "nowrap" }} onClick={() => setOpenId(r.RFQID)}>Xem yêu cầu</button>
            </td>
          </tr>
        )}
      />
      {open && <SupplierRfqModal rfq={open} onClose={() => setOpenId(null)} onChanged={load} />}
    </div>
  );
};
