import { useState, useEffect } from "react";
import { apiFetch, apiPost } from "../../api/client";
import { returnableQty } from "../../utils/orders";
import { GlassInput, GlassSelect, Label, Modal, Spinner, showToast } from "../ui";

export const ReturnModal = ({ order, onClose, onSubmitted }) => {
  const [items, setItems] = useState(null);
  const [error, setError] = useState("");
  const [lineNo, setLineNo] = useState("");
  const [quantity, setQuantity] = useState(1);
  const [reason, setReason] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    let cancelled = false;
    apiFetch(`/orders/${order.OrderID}`)
      .then(d => {
        if (cancelled) return;
        const lines = d.Items || [];
        setItems(lines);
        setLineNo(String(lines.find(i => returnableQty(i) > 0)?.LineNo ?? ""));
      })
      .catch(e => { if (!cancelled) setError(e.message || "Không tải được chi tiết đơn hàng."); });
    return () => { cancelled = true; };
  }, [order.OrderID]);

  const item = (items || []).find(i => String(i.LineNo) === lineNo);
  const max = item ? returnableQty(item) : 0;

  const submit = async () => {
    const qty = Number(quantity);
    if (!Number.isInteger(qty) || qty < 1) { showToast("Số lượng trả hàng phải lớn hơn 0.", "error"); return; }
    if (qty > max) { showToast(`Chỉ còn có thể trả ${max} sản phẩm ở dòng này.`, "error"); return; }
    if (!reason.trim()) { showToast("Vui lòng nhập lý do trả hàng.", "error"); return; }
    setSubmitting(true);
    try {
      const res = await apiPost("/returns", {
        OriginalOrderID: order.OrderID,
        ProductID: item.ProductID,
        Quantity: qty,
        Reason: reason.trim(),
      });
      showToast(`Đã gửi yêu cầu trả hàng ${res.ReturnID}.`);
      onSubmitted(res);
    } catch (e) {
      showToast(e.message || "Gửi yêu cầu trả hàng thất bại.", "error");
      setSubmitting(false);
    }
  };

  return (
    <Modal title={`Yêu cầu trả hàng · ${order.OrderID}`} onClose={onClose}>
      {error ? (
        <div role="alert" style={{ color: "var(--status-danger-fg)", fontSize: 13 }}>{error}</div>
      ) : items === null ? (
        <Spinner />
      ) : !item ? (
        <div style={{ color: "var(--text-muted)", fontSize: 13 }}>Đơn hàng này không còn sản phẩm nào có thể trả.</div>
      ) : (
        <div style={{ display: "grid", gap: 14 }}>
          <div>
            <Label>SẢN PHẨM TRẢ</Label>
            <GlassSelect value={lineNo} onChange={e => { setLineNo(e.target.value); setQuantity(1); }} style={{ width: "100%" }}>
              {items.map(i => (
                <option key={i.LineNo} value={String(i.LineNo)} disabled={returnableQty(i) === 0}>
                  {`${i.ProductName} · đã mua ${i.Quantity} ${i.Unit || ""} · còn trả được ${returnableQty(i)}`}
                </option>
              ))}
            </GlassSelect>
          </div>
          <div>
            <Label>SỐ LƯỢNG TRẢ</Label>
            <GlassInput type="number" min={1} step={1} max={max} value={quantity} onChange={e => setQuantity(e.target.value)} />
          </div>
          <div>
            <Label>LÝ DO TRẢ HÀNG</Label>
            <GlassInput value={reason} onChange={e => setReason(e.target.value)} placeholder="VD: Sản phẩm bị lỗi, giao sai mẫu..." />
          </div>
          <div style={{ display: "flex", gap: 10, marginTop: 4 }}>
            <button type="button" className="btn-primary" onClick={submit} disabled={submitting}>
              {submitting ? "Đang gửi..." : "Gửi yêu cầu"}
            </button>
            <button type="button" className="btn-ghost" onClick={onClose}>Hủy</button>
          </div>
        </div>
      )}
    </Modal>
  );
};
