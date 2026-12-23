import { useState } from "react";
import { Modal, GlassInput, GlassSelect, Label } from "../ui";

export const REJECT_REASONS = [
  ["OUT_OF_STOCK", "Hết hàng / không đủ hàng"],
  ["PRICE", "Không thống nhất giá"],
  ["CREDIT", "Công nợ / thanh toán"],
  ["CUSTOMER_REQUEST", "Khách đề nghị"],
  ["OTHER", "Lý do khác"],
];

export const RejectModal = ({ orderId, onClose, onReject }) => {
  const [code, setCode] = useState("OTHER");
  const [note, setNote] = useState("");
  return (
    <Modal title={`Từ chối đơn ${orderId}`} onClose={onClose}>
      <div style={{ display: "grid", gap: 12 }}>
        <div><Label>LÝ DO</Label>
          <GlassSelect aria-label="Lý do từ chối" value={code} onChange={e => setCode(e.target.value)} style={{ width: "100%" }}>
            {REJECT_REASONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </GlassSelect>
        </div>
        <div><Label>GHI CHÚ</Label>
          <GlassInput aria-label="Ghi chú" maxLength={255} value={note} onChange={e => setNote(e.target.value)} style={{ width: "100%" }} />
        </div>
        <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
          <button type="button" className="btn-ghost" onClick={onClose}>Đóng</button>
          <button type="button" className="btn-danger" onClick={() => onReject({ ReasonCode: code, Reason: note.trim() })}>Xác nhận từ chối</button>
        </div>
      </div>
    </Modal>
  );
};
