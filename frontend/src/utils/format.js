export const fmtVnd = (n) => `${Math.round(parseFloat(n) || 0).toLocaleString("vi-VN")} ₫`;

export const fmtDateVi = (val) => {
  if (!val) return "—";
  const d = new Date(val);
  if (Number.isNaN(d.getTime())) return String(val);
  return d.toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric" });
};

export const CAT_VI = {
  Machinery: "Máy móc",
  "Raw Materials": "Nguyên liệu",
  Components: "Linh kiện",
  Packaging: "Bao bì",
};

export const catVi = (c) => CAT_VI[c] || c || "—";

export const UNIT_BY_CAT = {
  "Máy móc": "Chiếc", "Nguyên liệu": "Bao", "Bao bì": "Thùng", "Linh kiện": "Bộ",
  Machinery: "Chiếc", "Raw Materials": "Bao", Packaging: "Thùng", Components: "Bộ",
};

export const unitVi = (p) => {
  const u = String(p?.Unit || "").trim();
  return u && u.toLowerCase() !== "u" ? u : (UNIT_BY_CAT[p?.Category] || "Cái");
};

export const CATS = ["Máy móc", "Nguyên liệu", "Bao bì", "Linh kiện"];

export const CAT_GRAD = {
  "Máy móc": "#C81E1E,#FFE082", "Nguyên liệu": "#FFE082,#C81E1E",
  "Linh kiện": "#FFCD00,#C81E1E", "Bao bì": "#FF8F00,#FFCD00",
  Machinery: "#C81E1E,#FFE082", "Raw Materials": "#FFE082,#C81E1E",
  Components: "#FFCD00,#C81E1E", Packaging: "#FF8F00,#FFCD00",
};

export const STATUS_VI = {
  Accepted: "Đã duyệt", Pending: "Chờ duyệt", Rejected: "Từ chối", Cancelled: "Đã hủy",
  Ordered: "Đã đặt", Received: "Đã nhận", Draft: "Nháp", Pending_Approval: "Chờ duyệt",
  Approved: "Đã duyệt", In_Progress: "Đang kiểm", Completed: "Hoàn tất",
  Submitted: "Chờ duyệt", Converted: "Đã chuyển SO", Sent: "Đã gửi NCC",
  Partially_Received: "Nhận một phần", Processing: "Đang xử lý",
  Active: "Hoạt động", Inactive: "Ngừng hoạt động",
};

export const ROLE_VI = {
  admin: "Quản trị viên",
  org_manager: "Quản lý tổ chức",
  org_staff: "Nhân viên tổ chức",
  customer: "Khách hàng",
  supplier: "Nhà cung cấp",
};

export const TXN_VI = {
  GoodsReceipt: "Nhập hàng (GRN)",
  SalesIssue: "Xuất bán",
  SalesReturn: "Khách trả hàng",
  ManualAdjustment: "Điều chỉnh tay",
  StocktakeAdjustment: "Điều chỉnh kiểm kê",
  OpeningBalance: "Tồn đầu kỳ",
  IssueReversal: "Hoàn kho do hủy đơn",
  BinTransfer: "Chuyển vị trí",
  ProductionIssue: "Xuất cho sản xuất",
  ProductionReceipt: "Nhập thành phẩm",
};
