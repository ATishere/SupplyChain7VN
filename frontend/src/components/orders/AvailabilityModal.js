import { useState, useEffect, useCallback } from "react";
import { apiFetch, apiPost } from "../../api/client";
import { Modal, GlassInput, GlassSelect, Label, Spinner, showToast } from "../ui";
import { Tag, Notice, Facts, boxStyle, muted } from "../ui/notice";
import { fmtDay, PROMISE_STATE } from "../../utils/promise";

const sourceName = (s) => s.Type === "Stock" ? `Kho ${s.WarehouseID}` : s.Type === "Production" ? `Lệnh ${s.ProductionOrderID}` : `${s.POID}${s.LineNo ? ` · dòng ${s.LineNo}` : ""}`;

const sourceVerdict = (s) => {
  if (!s.Included) return { tone: "danger", label: "Không tính", why: s.Reason || s.ReasonCode };
  if (s.Allocated > 0) return { tone: "success", label: `Dùng ${s.Allocated} cho đơn này`, why: null };
  if (s.Available > 0) return { tone: "info", label: "Được tính, chưa cần dùng", why: null };
  return { tone: "neutral", label: "Hết phần trống", why: "Đã hứa cho đơn khác xếp trước" };
};

const Source = ({ s }) => {
  const v = sourceVerdict(s);
  return (
    <li style={{ ...boxStyle, display: "flex", flexWrap: "wrap", gap: 8, justifyContent: "space-between", alignItems: "center" }}>
      <div>
        <div style={{ fontWeight: 600, fontSize: 13 }}>{sourceName(s)}</div>
        <div style={muted}>
          Số lượng {s.Quantity}{s.ClaimedByPromises > 0 ? ` · đã hứa cho đơn khác ${s.ClaimedByPromises}` : ""}
          {" · "}{s.Type === "Stock" ? "đang ở kho" : s.Date ? `dự kiến về ${fmtDay(s.Date)}` : "chưa có ngày về"}
        </div>
      </div>
      <div style={{ textAlign: "right" }}>
        <Tag tone={v.tone}>{v.label}</Tag>
        {v.why && <div style={muted}>{v.why}</div>}
      </div>
    </li>
  );
};

const revisionSources = (r) => [
  ...(r.Sources?.stock || []).map(x => `kho ${x.warehouse}: ${x.quantity}`),
  ...(r.Sources?.po || []).map(x => `${x.po}: ${x.quantity} (về ${fmtDay(x.date)})`),
].join("; ");

const History = ({ line }) => {
  const revisions = [...(line?.Revisions || [])].reverse();
  if (!revisions.length) return <div style={muted}>Chưa có lịch sử lời hứa.</div>;
  return (
    <details>
      <summary style={{ cursor: "pointer", fontSize: 13, fontWeight: 600 }}>Lịch sử lời hứa ({revisions.length})</summary>
      <ol style={{ listStyle: "none", display: "grid", gap: 6, marginTop: 8 }}>
        {revisions.map(r => (
          <li key={r.Revision} style={boxStyle}>
            <div style={{ fontSize: 13, fontWeight: 600 }}>Lần {r.Revision}: {r.PromisedDate ? `hứa ${fmtDay(r.PromisedDate)}` : "chưa xác định được ngày"} · SL {r.Quantity}</div>
            <div style={{ fontSize: 13 }}>Lý do: {r.Reason || "—"}</div>
            <div style={muted}>{r.CreatedBy || "Hệ thống"} · {fmtDay(r.CreatedAt)}{revisionSources(r) ? ` · nguồn: ${revisionSources(r)}` : ""}</div>
          </li>
        ))}
      </ol>
    </details>
  );
};

const LineCard = ({ name, atp, promise }) => {
  const state = PROMISE_STATE[promise?.Status];
  return (
    <section aria-label={name} style={{ ...boxStyle, display: "grid", gap: 10 }}>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8, justifyContent: "space-between" }}>
        <h3 style={{ fontSize: 14 }}>{name}{promise ? ` · SL ${promise.Quantity}` : atp ? ` · SL ${atp.Requested}` : ""}</h3>
        {state && <Tag tone={state.tone}>{state.label}{promise.PromisedDate ? `: ${fmtDay(promise.PromisedDate)}` : ""}</Tag>}
      </div>
      {promise?.Status === "NeedsReconfirmation" && (
        <Notice>
          Số liệu đã đổi nên ngày {fmtDay(promise.LastPromisedDate)} không còn chắc chắn.
          {" "}{promise.CurrentEarliestDate ? `Theo số liệu hiện tại: ${fmtDay(promise.CurrentEarliestDate)}.` : "Hiện chưa xác định được ngày mới."}
        </Notice>
      )}
      {atp && (
        <>
          <Facts items={[
            ["Còn trống trong kho", atp.AvailableNow],
            ["Tổng nguồn dùng được", atp.TotalAvailable],
            ["Sớm nhất đủ hàng", atp.EarliestDate ? fmtDay(atp.EarliestDate) : "Chưa xác định"],
            ["Còn thiếu", atp.Shortage],
          ]} />
          {atp.UnpromisedPendingDemand > 0 && (
            <Notice>Còn {atp.UnpromisedPendingDemand} đơn vị thuộc đơn chờ duyệt khác chưa được hứa ngày, <b>chưa bị trừ</b> vào số trên.</Notice>
          )}
          <div style={{ fontSize: 12, fontWeight: 700 }}>Nguồn cung</div>
          {atp.Sources?.length ? (
            <ul style={{ listStyle: "none", display: "grid", gap: 6 }}>
              {atp.Sources.map((s, i) => <Source key={i} s={s} />)}
            </ul>
          ) : <div style={muted}>Không có tồn kho hay đơn mua nào cho sản phẩm này.</div>}
        </>
      )}
      <History line={promise} />
    </section>
  );
};

// Màn "Khả năng giao" (chỉ admin): giải thích nguồn hàng, ghi lời hứa, lập PR phần thiếu, xem lịch sử.
export const AvailabilityModal = ({ order, products = [], notice, onClose, onChanged }) => {
  const oid = order.OrderID;
  const pending = order.Status === "Pending";
  const [atp, setAtp] = useState(null);
  const [promise, setPromise] = useState(null);
  const [warehouses, setWarehouses] = useState([]);
  const [warehouseID, setWarehouseID] = useState("");
  const [reason, setReason] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    setError("");
    return Promise.all([apiFetch(`/orders/${oid}/promise`), pending ? apiFetch(`/orders/${oid}/atp`) : null])
      .then(([p, a]) => { setPromise(p); setAtp(a); })
      .catch(e => setError(e.message || "Không tải được thông tin khả năng giao."));
  }, [oid, pending]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (pending) apiFetch("/warehouses").then(setWarehouses).catch(() => setWarehouses([]));
  }, [pending]);

  const run = async (action) => {
    setBusy(true);
    try {
      await action();
      await load();
      onChanged?.();
    } catch (e) { showToast(e.message || "Thao tác thất bại.", "error"); }
    setBusy(false);
  };

  const record = () => run(async () => {
    const view = await apiPost(`/orders/${oid}/promise`, reason.trim() ? { Reason: reason.trim() } : {});
    setPromise(view);
    setReason("");
    showToast(view?.PromisedDate ? `Đã ghi ngày hứa ${fmtDay(view.PromisedDate)}.` : "Đã ghi nhận, nhưng chưa xác định được ngày giao.");
  });

  const createPr = () => run(async () => {
    const res = await apiPost(`/orders/${oid}/shortage-pr`, warehouseID ? { WarehouseID: warehouseID } : {});
    setResult(res);
    showToast(res.PRID ? `Đã tạo yêu cầu mua ${res.PRID} (chờ duyệt).` : res.message);
  });

  const nameOf = (id) => products.find(p => p.ProductID === id)?.ProductName || id;
  const lines = (promise?.Lines?.length ? promise.Lines : atp?.Lines) || [];
  const promised = promise?.Lines?.some(l => l.Status !== "NotPromised");
  const needsReconfirm = promise?.Lines?.some(l => l.Status === "NeedsReconfirmation");
  const requested = promise?.RequestedDate || atp?.RequestedDate;

  return (
    <Modal title={`Khả năng giao · ${oid}`} onClose={onClose} wide>
      <div style={{ display: "grid", gap: 14 }}>
        {notice && <Notice tone="danger" role="alert">{notice}</Notice>}
        {error && (
          <Notice tone="danger" role="alert">{error} <button type="button" className="btn-ghost" onClick={load}>Thử lại</button></Notice>
        )}
        {!promise && !error && <Spinner />}
        {promise && (
          <>
            {needsReconfirm && <Notice><b>Cần xác nhận lại ngày giao.</b> Bấm "Cập nhật ngày hứa" sau khi kiểm tra nguồn bên dưới.</Notice>}
            <Facts items={[
              ["Khách muốn nhận", requested ? fmtDay(requested) : "Không yêu cầu"],
              ["Ngày đã hứa", promise.PromisedDate ? fmtDay(promise.PromisedDate) : "Chưa có"],
              ...(atp ? [
                ["Sớm nhất đủ cả đơn", atp.EarliestDate ? fmtDay(atp.EarliestDate) : "Chưa xác định"],
                ["Tổng còn thiếu", atp.Shortage],
              ] : []),
            ]} />
            {atp && requested && (
              atp.MeetsRequestedDate ? <Notice tone="success">Theo số liệu hiện tại có thể đủ hàng trước ngày khách muốn.</Notice>
                : <Notice>{atp.EarliestDate ? `Sớm nhất ${fmtDay(atp.EarliestDate)}, trễ hơn ngày khách muốn.` : "Chưa đủ cơ sở để nói có kịp ngày khách muốn hay không."}</Notice>
            )}
            {atp && <div style={muted}>Tính đến {fmtDay(atp.AsOf)}. Ngày về của đơn mua là ngày dự kiến, có thể thay đổi. Lời hứa không giữ hàng; hàng chỉ được giữ khi duyệt đơn (cần đủ tồn trong kho).</div>}
            {lines.map(l => (
              <LineCard key={l.LineNo} name={`Dòng ${l.LineNo}: ${nameOf(l.ProductID)}`}
                atp={atp?.Lines?.find(a => a.LineNo === l.LineNo)}
                promise={promise.Lines?.find(p => p.LineNo === l.LineNo)} />
            ))}
            {atp && (
              <div style={{ ...boxStyle, display: "grid", gap: 10 }}>
                <div>
                  <Label>GHI CHÚ CHO LẦN XÁC NHẬN (KHÔNG BẮT BUỘC)</Label>
                  <GlassInput value={reason} maxLength={255} onChange={e => setReason(e.target.value)} />
                </div>
                <div>
                  <button type="button" className="btn-primary" disabled={busy} onClick={record}>{promised ? "Cập nhật ngày hứa" : "Ghi nhận ngày hứa"}</button>
                </div>
                {atp.Shortage > 0 && (
                  <>
                    <div>
                      <Label>KHO NHẬN HÀNG MUA BỔ SUNG</Label>
                      <GlassSelect value={warehouseID} onChange={e => setWarehouseID(e.target.value)}>
                        <option value="">Chưa chọn</option>
                        {warehouses.map(w => <option key={w.WarehouseID} value={w.WarehouseID}>{w.WarehouseID} · {w.WarehouseName}</option>)}
                      </GlassSelect>
                    </div>
                    <div>
                      <button type="button" className="btn-teal" disabled={busy} onClick={createPr}>Tạo yêu cầu mua phần thiếu</button>
                      <div style={muted}>Chỉ mua phần thiếu chưa có yêu cầu; bấm lại không tạo trùng.</div>
                    </div>
                  </>
                )}
              </div>
            )}
            {result && (
              <Notice tone="info" role="status">
                <b>{result.PRID ? `Đã tạo ${result.PRID}, chờ duyệt tại mục Yêu cầu mua hàng.` : result.message}</b>
                {(result.Lines || []).map(l => (
                  <div key={l.LineNo}>Dòng {l.LineNo}: thiếu {l.Shortage}, đã yêu cầu trước {l.AlreadyRequested}{l.ExistingPRIDs?.length ? ` (${l.ExistingPRIDs.join(", ")})` : ""}, tạo mới {l.NewQuantity}.</div>
                ))}
              </Notice>
            )}
          </>
        )}
        <div><button type="button" className="btn-ghost" onClick={onClose}>Đóng</button></div>
      </div>
    </Modal>
  );
};
