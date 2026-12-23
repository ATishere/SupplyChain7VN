// Nhãn và định dạng cho ngày giao. Nguyên tắc: không hiển thị chắc chắn hơn dữ liệu.

// Ngày YYYY-MM-DD đổi thẳng sang dd/mm/yyyy (tránh lệch múi giờ của new Date()).
export const fmtDay = (v) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(v || "");
  return m ? `${m[3]}/${m[2]}/${m[1]}` : "—";
};

export const todayIso = () => {
  const d = new Date();
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
};

export const PROMISE_STATE = {
  NotPromised: { label: "Chưa xác nhận ngày", tone: "neutral" },
  Confirmed: { label: "Đã xác nhận ngày", tone: "success" },
  NotDetermined: { label: "Chưa xác định được ngày", tone: "warning" },
  NeedsReconfirmation: { label: "Đang xác nhận lại", tone: "warning" },
  Reserved: { label: "Đã giữ hàng", tone: "success" },
  Fulfilled: { label: "Đã giao", tone: "success" },
  Void: { label: "Đơn đã hủy", tone: "neutral" },
};

// Trạng thái đáng chú ý nhất của cả đơn.
const WORST = ["NeedsReconfirmation", "NotDetermined", "NotPromised", "Confirmed", "Reserved", "Fulfilled", "Void"];
export const orderPromiseState = (view) => {
  const states = (view?.Lines || []).map(l => l.Status);
  return WORST.find(s => states.includes(s)) || null;
};
