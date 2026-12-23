import { Tag } from "../ui/notice";
import { unitVi } from "../../utils/format";
import { fmtDay } from "../../utils/promise";

// Hạn nộp là thời điểm UTC từ máy chủ; hiển thị theo giờ máy người xem.
export const fmtWhen = (iso) => iso ? new Date(iso).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" }) : "—";

const STATUS = {
  Draft: ["Nháp", "neutral"], Published: ["Đang nhận báo giá", "info"], Open: ["Đang nhận báo giá", "info"],
  Closed: ["Đã đóng nhận", "warning"], Awarded: ["Đã trao thầu", "success"], Cancelled: ["Đã hủy", "neutral"],
  Won: ["Bạn được chọn", "success"], Lost: ["Không được chọn", "neutral"],
};
export const RfqStatus = ({ status }) => <Tag tone={STATUS[status]?.[1]}>{STATUS[status]?.[0] || status}</Tag>;

export const itemLabel = (i) =>
  `Dòng ${i.LineNo}: ${i.ProductName} (${i.ProductID}) · cần ${i.Quantity} ${unitVi(i.Unit)}${i.NeededDate ? ` trước ${fmtDay(i.NeededDate)}` : ""}`;
