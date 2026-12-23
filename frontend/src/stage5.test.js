import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ToastContainer, ConfirmHost } from "./components/ui";
import { ShipmentModal } from "./components/orders/ShipmentModal";
import { orderActions } from "./utils/orders";

let calls;
const mockApi = (view) => {
  calls = [];
  global.fetch = jest.fn((url, opts = {}) => {
    calls.push({ path: String(url).split("/api")[1], method: opts.method || "GET", body: opts.body ? JSON.parse(opts.body) : undefined });
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(view) });
  });
};
const sent = (method, path) => calls.find(c => c.method === method && c.path === path);
const show = (isAdmin) => render(<><ToastContainer /><ConfirmHost /><ShipmentModal order={{ OrderID: "O1" }} isAdmin={isAdmin} onClose={() => {}} /></>);
afterEach(() => { delete global.fetch; });

const VIEW = {
  OrderID: "O1", OrderStatus: "Processing", State: "PartiallyShipped", Closure: null,
  Lines: [{ LineNo: 1, ProductID: "P1", ProductName: "Máy A", Ordered: 10, Shipped: 4, Planned: 2, Remaining: 6 }],
  Shipments: [{ ShipmentID: "SHP-2", Status: "Draft", WarehouseID: "W1", Items: [{ LineNo: 1, Quantity: 2 }] }],
  Plannable: [{ LineNo: 1, WarehouseID: "W1", Quantity: 4 }],
};

test("đơn giao một phần không còn nút hủy", () => {
  expect(orderActions({ Status: "Processing", Quantity: 10, ShippedQuantity: 4 })).toEqual(["complete"]);
  expect(orderActions({ Status: "Processing", Quantity: 10, ShippedQuantity: 0 })).toContain("cancel");
});

test("admin lập đợt với số lượng đã sửa và chuyển bước đợt", async () => {
  mockApi(VIEW);
  show(true);
  const input = await screen.findByLabelText("Số lượng dòng 1 kho W1");
  userEvent.clear(input);
  userEvent.type(input, "3");
  userEvent.click(screen.getByRole("button", { name: "Lập đợt giao từ W1" }));
  await waitFor(() => expect(sent("POST", "/orders/O1/shipments")).toBeTruthy());
  expect(sent("POST", "/orders/O1/shipments").body).toEqual({ WarehouseID: "W1", Items: [{ LineNo: 1, Quantity: 3 }] });
  await waitFor(() => expect(screen.getByRole("button", { name: "Bắt đầu soạn" })).not.toBeDisabled());
  userEvent.click(screen.getByRole("button", { name: "Bắt đầu soạn" }));
  await waitFor(() => expect(sent("PATCH", "/shipments/SHP-2/status")).toBeTruthy());
});

test("đóng phần còn lại phải có lý do và xác nhận", async () => {
  mockApi(VIEW);
  show(true);
  const close = await screen.findByRole("button", { name: "Đóng phần còn lại" });
  expect(close).toBeDisabled();
  userEvent.type(screen.getByLabelText("Lý do hủy đợt hoặc đóng đơn"), "khách đổi ý");
  userEvent.click(close);
  expect(sent("POST", "/orders/O1/close-short")).toBeUndefined();
});

test("khách chỉ xem, không có nút thao tác", async () => {
  mockApi({ ...VIEW, Plannable: undefined, Shipments: [{ ShipmentID: "SHP-2", Status: "Dispatched", Items: [{ LineNo: 1, Quantity: 4 }] }] });
  show(false);
  await screen.findByText("SHP-2");
  expect(screen.queryByRole("button", { name: /Xác nhận đã giao|Lập đợt|Đóng phần/ })).toBeNull();
});
