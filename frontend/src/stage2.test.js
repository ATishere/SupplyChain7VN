import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Orders, ToastContainer } from "./App";
import { AvailabilityModal } from "./components/orders/AvailabilityModal";
import { PromiseModal } from "./components/orders/PromiseModal";
import { PoScheduleModal } from "./components/purchasing/PoScheduleModal";
import { orderCreatePayload, orderUpdatePayload } from "./utils/orders";

let calls;
const mockApi = (routes) => {
  calls = [];
  global.fetch = jest.fn((url, opts = {}) => {
    const p = String(url).replace(/^.*\/api/, "");
    const key = `${opts.method || "GET"} ${p}`;
    calls.push({ key, body: opts.body && JSON.parse(opts.body) });
    const hit = key in routes ? routes[key] : [];
    return Promise.resolve(hit && hit.fail
      ? { ok: false, status: hit.status || 400, json: () => Promise.resolve({ error: hit.fail }) }
      : { ok: true, status: 200, json: () => Promise.resolve(hit) });
  });
};
afterEach(() => { delete global.fetch; });

const order = { OrderID: "ORD-1", OrderDate: "2026-12-01", Bill: 300, CustomerID: "C1", ProductID: "P1", Quantity: 40, Status: "Pending", ItemCount: 1, CreatedByUserID: 9 };
const promiseView = {
  OrderID: "ORD-1", OrderStatus: "Pending", RequestedDate: "2027-01-05", PromisedDate: null,
  Lines: [{
    LineNo: 1, ProductID: "P1", Quantity: 40, Status: "NeedsReconfirmation", PromisedDate: null,
    LastPromisedDate: "2027-01-01", CurrentEarliestDate: null,
    Revisions: [{ Revision: 1, Quantity: 40, PromisedDate: "2027-01-01", Reason: "PO trễ hẹn", CreatedBy: "admin", CreatedAt: "2026-12-20 10:00:00", Sources: { stock: [], po: [] } }],
  }],
};
const atp = {
  OrderID: "ORD-1", AsOf: "2026-12-22", RequestedDate: "2027-01-05", EarliestDate: null, Shortage: 35, MeetsRequestedDate: false,
  Lines: [{
    LineNo: 1, ProductID: "P1", Requested: 40, AvailableNow: 5, TotalAvailable: 5, EarliestDate: null, Shortage: 35, UnpromisedPendingDemand: 3,
    Sources: [
      { Type: "Stock", WarehouseID: "W001", Quantity: 5, ClaimedByPromises: 0, Available: 5, Allocated: 5, Date: "2026-12-22", Included: true },
      { Type: "PurchaseOrder", POID: "PO-5", LineNo: 1, Quantity: 20, ClaimedByPromises: 0, Available: 0, Allocated: 0, Date: "2026-12-17", Included: false, ReasonCode: "OVERDUE", Reason: "PO đã quá ngày dự kiến mà chưa nhận đủ" },
    ],
  }],
};
const routes = { "GET /orders/ORD-1/promise": promiseView, "GET /orders/ORD-1/atp": atp };

test("khả năng giao: giải thích nguồn bị loại, không bịa ngày, hiện cần xác nhận lại và lịch sử", async () => {
  mockApi({ ...routes, "POST /orders/ORD-1/shortage-pr": { PRID: "PR-9", message: "ok", Lines: [{ LineNo: 1, Shortage: 35, AlreadyRequested: 0, ExistingPRIDs: [], NewQuantity: 35 }] } });
  render(<><ToastContainer /><AvailabilityModal order={order} onClose={() => {}} /></>);

  expect(await screen.findByText("Cần xác nhận lại ngày giao.")).toBeInTheDocument();
  expect(screen.getByText("PO đã quá ngày dự kiến mà chưa nhận đủ")).toBeInTheDocument();
  expect(screen.getByText("Không tính")).toBeInTheDocument();
  expect(screen.getAllByText("Chưa xác định").length).toBeGreaterThan(0);
  expect(screen.getByText("Lý do: PO trễ hẹn")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Cập nhật ngày hứa" })).toBeInTheDocument();

  userEvent.click(screen.getByRole("button", { name: "Tạo yêu cầu mua phần thiếu" }));
  expect(await screen.findByText("Đã tạo PR-9, chờ duyệt tại mục Yêu cầu mua hàng.")).toBeInTheDocument();
  expect(calls.find(c => c.key === "POST /orders/ORD-1/shortage-pr").body).toEqual({});
});

test("duyệt thiếu hàng thì mở màn khả năng giao", async () => {
  mockApi({ ...routes, "GET /orders": [order], "PATCH /orders/ORD-1/status": { fail: "Sản phẩm P1 không đủ tồn kho (Còn 5, yêu cầu 40)", status: 409 } });
  render(<><ToastContainer /><Orders role="admin" userId={1} /></>);
  userEvent.click(await screen.findByRole("button", { name: "✓ Chấp nhận" }));
  const dialog = await screen.findByRole("dialog", { name: "Khả năng giao · ORD-1" });
  expect(within(dialog).getByRole("alert")).toHaveTextContent("Chưa duyệt được");
});

test("khách chỉ thấy ngày của đơn mình, không thấy nguồn", async () => {
  mockApi({ "GET /orders/ORD-1/promise": { ...promiseView, Lines: [{ LineNo: 1, ProductID: "P1", Quantity: 40, Status: "NeedsReconfirmation", PromisedDate: null, LastPromisedDate: "2027-01-01" }] } });
  render(<PromiseModal order={order} onClose={() => {}} />);
  expect(await screen.findByText("Đang xác nhận lại")).toBeInTheDocument();
  expect(screen.getByText(/01\/01\/2027.*không còn chắc chắn/)).toBeInTheDocument();
  expect(calls.map(c => c.key)).toEqual(["GET /orders/ORD-1/promise"]);
});

test("đổi ngày PO bắt buộc lý do; NCC chưa xác nhận gửi null", async () => {
  const po = { POID: "PO-5", Status: "Sent", Items: [{ LineNo: 1, ProductName: "Máy A", Quantity: 20, ReceivedQuantity: 0, ExpectedDate: "2026-12-30" }] };
  mockApi({ "PATCH /purchase-orders/PO-5/expected-date": { message: "Đã cập nhật ngày dự kiến", AffectedPromises: [{ OrderID: "ORD-1", OldDate: "2026-12-30", NewDate: null }] } });
  render(<><ToastContainer /><PoScheduleModal po={po} onClose={() => {}} /></>);

  const save = screen.getByRole("button", { name: "Lưu ngày mới" });
  userEvent.click(screen.getByRole("checkbox"));
  expect(save).toBeDisabled();
  userEvent.type(screen.getByLabelText("LÝ DO ĐỔI NGÀY (BẮT BUỘC)"), "NCC báo trễ");
  userEvent.click(save);
  expect(await screen.findByText("ORD-1: 30/12/2026 → chưa xác định")).toBeInTheDocument();
  expect(calls.find(c => c.key.startsWith("PATCH")).body).toEqual({ ExpectedDate: null, Reason: "NCC báo trễ" });
  await waitFor(() => expect(save).toBeDisabled());
});

test("ngày yêu cầu: tạo chỉ gửi khi có, sửa để trống thì xóa", () => {
  expect(orderCreatePayload({ RequestedDate: "" })).not.toHaveProperty("RequestedDate");
  expect(orderUpdatePayload({ RequestedDate: "" })).toHaveProperty("RequestedDate", null);
  expect(orderUpdatePayload({})).not.toHaveProperty("RequestedDate");
});
