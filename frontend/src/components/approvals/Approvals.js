import { useState, useEffect, useCallback } from "react";
import { apiFetch, apiPost } from "../../api/client";
import { GlassCard, EmptyState, Spinner, GlassInput, GlassSelect, Label, showToast, askConfirm } from "../ui";
import { Tag, Notice, boxStyle, muted } from "../ui/notice";
import { PageHeader } from "../layout/PageHeader";

const TYPE = { PR: "Yêu cầu mua", PO: "Đơn mua" };
const STATUS = { Pending: ["Chờ duyệt", "warning"], Approved: ["Đã duyệt", "success"], Rejected: ["Từ chối", "danger"],
  Returned: ["Trả lại để sửa", "info"], Cancelled: ["Đã hủy", "neutral"] };
const ACTION = { Approve: "Duyệt", Reject: "Từ chối", Return: "Trả lại" };
const money = (n) => `${Number(n || 0).toLocaleString("vi-VN")} ₫`;
const day = (d) => (d ? String(d).slice(0, 10).split("-").reverse().join("/") : "—");
const row = { display: "flex", flexWrap: "wrap", gap: 10, alignItems: "flex-end" };
const between = { ...row, justifyContent: "space-between", alignItems: "center" };

const Item = ({ item, reload, fail }) => {
  const [note, setNote] = useState("");
  const [history, setHistory] = useState(null);
  const [lines, setLines] = useState(item.ResubmitLines);
  const [busy, setBusy] = useState(false);
  const run = async (path, body, done) => {
    setBusy(true);
    try { await apiPost(path, body); showToast(done); fail(""); reload(); }
    catch (e) { fail(e.message); }
    setBusy(false);
  };
  const decide = (Decision) => run(`/approvals/${item.ApprovalID}/decision`,
    { Decision, StepNo: item.StepNo, ...(note.trim() ? { Note: note.trim() } : {}) }, `Đã ghi: ${ACTION[Decision]} ${item.DocumentID}.`);
  const toggle = async () => {
    if (history) return setHistory(null);
    try { setHistory((await apiFetch(`/approvals/${item.ApprovalID}`)).History); }
    catch (e) { fail(e.message); }
  };
  const [label, tone] = STATUS[item.Status];
  return (
    <GlassCard style={{ display: "grid", gap: 8 }}>
      <div style={between}>
        <strong>{TYPE[item.DocType]} {item.DocumentID} · {money(item.Amount)}{item.DocType === "PR" ? " (ước tính)" : ""}</strong>
        <div style={row}>
          {item.Overdue && <Tag tone="danger">Quá hạn duyệt</Tag>}
          <Tag tone={tone}>{label}</Tag>
        </div>
      </div>
      <div style={muted}>
        Người tạo {item.CreatedBy || "—"} · Bước {item.StepNo}/{item.StepCount}: {item.StepName} · Người duyệt: {item.Approvers.join(", ")}
        {item.WaitingHours != null && ` · Đã chờ ${item.WaitingHours} giờ`}
      </div>
      {item.CanDecide && (
        <div style={row}>
          <GlassInput aria-label={`Ghi chú ${item.DocumentID}`} placeholder="Ghi chú (bắt buộc khi từ chối hoặc trả lại)" maxLength={255}
            value={note} onChange={e => setNote(e.target.value)} style={{ flex: 1, minWidth: 220 }} />
          <button type="button" className="btn-primary" disabled={busy} onClick={() => decide("Approve")}>Duyệt</button>
          {item.DocType === "PR" && <button type="button" className="btn-ghost" disabled={busy || !note.trim()} onClick={() => decide("Return")}>Trả lại</button>}
          <button type="button" className="btn-danger" disabled={busy || !note.trim()} onClick={() => decide("Reject")}>Từ chối</button>
        </div>
      )}
      {lines.length > 0 && (
        <div style={{ ...boxStyle, ...row }}>
          {lines.map((line, n) => (
            <div key={line.LineNo}><Label>{line.ProductID}</Label>
              <GlassInput aria-label={`Số lượng ${line.ProductID}`} type="number" min="1" value={line.Quantity}
                onChange={e => setLines(lines.map((l, i) => (i === n ? { ...l, Quantity: e.target.value } : l)))} />
            </div>
          ))}
          <button type="button" className="btn-primary" disabled={busy || lines.some(l => !(Number(l.Quantity) >= 1))}
            onClick={() => run(`/purchase-requisitions/${item.DocumentID}/resubmit`,
              { Items: lines.map(l => ({ LineNo: l.LineNo, Quantity: Number(l.Quantity) })) }, `Đã trình lại ${item.DocumentID}.`)}>
            Sửa và trình lại
          </button>
        </div>
      )}
      <div><button type="button" className="btn-ghost" aria-expanded={!!history} onClick={toggle}>Lịch sử</button></div>
      {history && history.length === 0 && <div style={muted}>Chưa ai quyết định.</div>}
      {history && history.map((h, n) => (
        <div key={n} style={muted}>Bước {h.StepNo}: {h.Actor}{h.OnBehalfOf ? ` thay ${h.OnBehalfOf}` : ""} · {ACTION[h.Action]} · {day(h.At)}{h.Note ? ` · ${h.Note}` : ""}</div>
      ))}
    </GlassCard>
  );
};

const emptyStep = () => ({ Name: "", MinAmount: 0, DueHours: 24, Approvers: [] });

const Definition = ({ flow, users, reload, fail }) => {
  const [steps, setSteps] = useState(flow.Steps);
  const set = (n, patch) => setSteps(steps.map((s, i) => (i === n ? { ...s, ...patch } : s)));
  const publish = async () => {
    try {
      await apiPost("/workflows", { DocType: flow.DocType, Steps: steps.map((s, n) => ({
        Name: s.Name.trim(), MinAmount: n === 0 ? 0 : Number(s.MinAmount), DueHours: Number(s.DueHours), Approvers: s.Approvers })) });
      showToast("Đã bật quy trình mới. Chứng từ tạo từ bây giờ theo quy trình này."); fail(""); reload();
    } catch (e) { fail(e.message); }
  };
  const off = async () => {
    if (!await askConfirm(`Tắt quy trình ${TYPE[flow.DocType]}? Chứng từ mới sẽ duyệt theo cách cũ.`)) return;
    try { await apiPost(`/workflows/${flow.DocType}/disable`, {}); showToast("Đã tắt quy trình."); setSteps([]); reload(); }
    catch (e) { fail(e.message); }
  };
  return (
    <GlassCard style={{ display: "grid", gap: 10 }}>
      <div style={between}>
        <strong>Quy trình {TYPE[flow.DocType]}</strong>
        {flow.Active ? <Tag tone="success">Đang bật · phiên bản {flow.Version}</Tag> : <Tag>Chưa bật (duyệt theo cách cũ)</Tag>}
      </div>
      {steps.map((s, n) => (
        <div key={n} style={{ ...boxStyle, ...row }}>
          <div><Label>TÊN BƯỚC {n + 1}</Label>
            <GlassInput aria-label={`${flow.DocType} tên bước ${n + 1}`} maxLength={100} value={s.Name} onChange={e => set(n, { Name: e.target.value })} />
          </div>
          <div><Label>ÁP DỤNG TỪ (₫)</Label>
            <GlassInput aria-label={`${flow.DocType} ngưỡng bước ${n + 1}`} type="number" min="0" disabled={n === 0} value={n === 0 ? 0 : s.MinAmount} onChange={e => set(n, { MinAmount: e.target.value })} />
          </div>
          <div><Label>HẠN (GIỜ)</Label>
            <GlassInput aria-label={`${flow.DocType} hạn bước ${n + 1}`} type="number" min="1" max="720" value={s.DueHours} onChange={e => set(n, { DueHours: e.target.value })} />
          </div>
          <fieldset style={{ border: 0, padding: 0 }}>
            <legend style={muted}>Người duyệt</legend>
            {users.map(u => (
              <label key={u} style={{ marginRight: 10, fontSize: 13 }}>
                <input type="checkbox" checked={s.Approvers.includes(u)}
                  onChange={e => set(n, { Approvers: e.target.checked ? [...s.Approvers, u] : s.Approvers.filter(a => a !== u) })} /> {u}
              </label>
            ))}
          </fieldset>
          <button type="button" className="btn-ghost" onClick={() => setSteps(steps.filter((_, i) => i !== n))}>Bỏ bước</button>
        </div>
      ))}
      <div style={row}>
        <button type="button" className="btn-ghost" disabled={steps.length >= 5} onClick={() => setSteps([...steps, emptyStep()])}>Thêm bước</button>
        <button type="button" className="btn-primary" onClick={publish}
          disabled={!steps.length || steps.some(s => !s.Name.trim() || !s.Approvers.length)}>Bật quy trình này</button>
        {flow.Active && <button type="button" className="btn-danger" onClick={off}>Tắt quy trình</button>}
      </div>
    </GlassCard>
  );
};

const Delegations = ({ data, reload, fail }) => {
  const [form, setForm] = useState({ ToUser: "", StartDate: "", EndDate: "", Reason: "" });
  const change = (key) => (e) => setForm({ ...form, [key]: e.target.value });
  const save = async (path, body, done) => {
    try { await apiPost(path, body); showToast(done); fail(""); reload(); }
    catch (e) { fail(e.message); }
  };
  return (
    <GlassCard style={{ display: "grid", gap: 10 }}>
      <strong>Ủy quyền duyệt</strong>
      <div style={row}>
        <div><Label>NGƯỜI NHẬN</Label>
          <GlassSelect aria-label="Người nhận ủy quyền" value={form.ToUser} onChange={change("ToUser")}>
            <option value="">Chọn</option>
            {data.Users.map(u => <option key={u} value={u}>{u}</option>)}
          </GlassSelect>
        </div>
        <div><Label>TỪ NGÀY</Label><GlassInput aria-label="Ủy quyền từ ngày" type="date" value={form.StartDate} onChange={change("StartDate")} /></div>
        <div><Label>ĐẾN NGÀY</Label><GlassInput aria-label="Ủy quyền đến ngày" type="date" value={form.EndDate} onChange={change("EndDate")} /></div>
        <div><Label>LÝ DO</Label><GlassInput aria-label="Lý do ủy quyền" maxLength={255} value={form.Reason} onChange={change("Reason")} /></div>
        <button type="button" className="btn-primary" disabled={!Object.values(form).every(v => v.trim())}
          onClick={() => save("/delegations", form, "Đã ủy quyền.")}>Ủy quyền</button>
      </div>
      {data.Delegations.map(d => (
        <div key={d.DelegationID} style={between}>
          <span style={muted}>{d.FromUser} → {d.ToUser} · {day(d.StartDate)} đến {day(d.EndDate)} · {d.Reason}</span>
          {d.Mine && <button type="button" className="btn-ghost" onClick={() => save(`/delegations/${d.DelegationID}/revoke`, {}, "Đã thu hồi.")}>Thu hồi</button>}
        </div>
      ))}
    </GlassCard>
  );
};

export const Approvals = () => {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const load = useCallback(async () => {
    try {
      const [inbox, flows, delegations] = await Promise.all([apiFetch("/approvals"), apiFetch("/workflows"), apiFetch("/delegations")]);
      setData({ inbox, flows, delegations }); setLoadError("");
    } catch (e) { setLoadError(e.message || "Không tải được."); }
  }, []);
  useEffect(() => { load(); }, [load]);
  const list = (items) => items.map(i => <Item key={`${i.ApprovalID}-${i.StepNo}-${i.Status}-${i.ResubmitLines.length}`} item={i} reload={load} fail={setError} />);
  return (
    <div style={{ display: "grid", gap: 16 }}>
      <PageHeader crumb="MUA HÀNG" title="Phê duyệt"
        sub="Quy trình nhiều bước cho yêu cầu mua và đơn mua. Không ai tự duyệt chứng từ của mình." />
      {loadError && <Notice tone="danger" role="alert">{loadError} <button type="button" className="btn-ghost" onClick={load}>Thử lại</button></Notice>}
      {error && <Notice tone="danger" role="alert">{error}</Notice>}
      {!data && !loadError && <Spinner />}
      {data && (
        <>
          <h2 style={{ fontSize: 16 }}>Đang chờ ({data.inbox.Pending.length})</h2>
          {data.inbox.Pending.length === 0 && <GlassCard><EmptyState title="Không có chứng từ nào đang chờ" /></GlassCard>}
          {list(data.inbox.Pending)}
          {data.inbox.Recent.length > 0 && <><h2 style={{ fontSize: 16 }}>Gần đây</h2>{list(data.inbox.Recent)}</>}
          <h2 style={{ fontSize: 16 }}>Cấu hình</h2>
          {data.flows.Workflows.map(f => <Definition key={`${f.DocType}-${f.Version}-${f.Active}`} flow={f} users={data.flows.Users} reload={load} fail={setError} />)}
          <Delegations data={data.delegations} reload={load} fail={setError} />
        </>
      )}
    </div>
  );
};
