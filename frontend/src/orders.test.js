import fs from "fs";
import path from "path";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { InvoiceModal, Orders, Stocktake, ToastContainer } from "./App";
import { ReturnModal } from "./components/orders/ReturnModal";
import {
  orderUpdatePayload, orderCreatePayload, customerUpdatePayload, inventoryUpdatePayload,
  orderActions, productSummary,
} from "./utils/orders";
import { TXN_VI } from "./utils/format";

const backend = (file) => fs.readFileSync(path.join(__dirname, "../../backend", file), "utf8");
const allowed = (name) => {
  const m = backend("app.py").match(new RegExp(`^${name}\\s*=\\s*\\{([^}]*)\\}`, "m"));
  return [...m[1].matchAll(/'(\w+)'/g)].map(x => x[1]);
};

// Dòng GET đầy đủ, gồm cả các trường backend không nhận khi ghi.
const orderRow = {
  OrderID: "ORD-1", OrderDate: "2026-12-01", Bill: 300, CustomerID: "C1", ProductID: "P1", Quantity: 2,
  Status: "Pending", InvoiceNumber: null, VatRate: 10, VatAmount: 30, PaymentMethod: "Tiền mặt",
  OrganizationID: null, SourceCPRID: null, CreatedByUserID: 1, CustomerName: "An", OrganizationName: null, ItemCount: 1,
};

describe("hợp đồng payload với backend", () => {
  test.each([
    ["ORDER_ALLOWED_UPDATE", orderUpdatePayload(orderRow)],
    ["ORDER_ALLOWED_CREATE", orderCreatePayload(orderRow)],
    ["CUSTOMER_ALLOWED_UPDATE", customerUpdatePayload({
      CustomerID: "C1", CustomerName: "An", ContactNumber: "09", Address: "HN", TaxCode: "01",
      CustomerType: "Business", Email: "a@b.c", OrganizationID: "C1",
    })],
    ["INVENTORY_ALLOWED_UPDATE", inventoryUpdatePayload({
      InventoryID: "1", QuantityAvailable: 0, QuantityReserved: 0, ProductID: "P1", WarehouseID: "W1",
    })],
  ])("chỉ gửi trường nằm trong %s", (name, payload) => {
    const keys = Object.keys(payload);
    expect(keys.length).toBeGreaterThan(0);
    expect(allowed(name)).toEqual(expect.arrayContaining(keys));
  });

  test("giữ loại khách hàng, MST và tồn kho bằng 0; không gửi mã đơn", () => {
    expect(customerUpdatePayload({ CustomerType: "Business", TaxCode: "01" })).toMatchObject({ CustomerType: "Business", TaxCode: "01" });
    expect(inventoryUpdatePayload({ QuantityAvailable: 0 })).toHaveProperty("QuantityAvailable", 0);
    expect(orderCreatePayload({ OrderID: "ORD-9" })).not.toHaveProperty("OrderID");
  });

  test("tên loại giao dịch kho khớp schema_v2.sql", () => {
    // Migration 049 thay ràng buộc của schema gốc, nên đối chiếu với định nghĩa mới nhất.
    const m = backend("db_v2/migrations/049_movement_production.sql").match(/movement_type IN\s*\(([^)]*)\)/);
    const types = [...m[1].matchAll(/'(\w+)'/g)].map(x => x[1]);
    expect(Object.keys(TXN_VI).sort()).toEqual(types.sort());
  });
});

test.each([
  ["Pending", ["accept", "reject", "edit", "delete"]],
  ["Accepted", ["process", "complete", "cancel"]],
  ["Processing", ["complete", "cancel"]],
  ["Completed", []],
  ["Rejected", []],
  ["Cancelled", []],
])("thao tác của đơn %s", (Status, expected) => {
  expect(orderActions({ Status, ItemCount: 1 })).toEqual(expected);
});

test("đơn nhiều dòng không có nút sửa và hiện 'sản phẩm khác'", () => {
  expect(orderActions({ Status: "Pending", ItemCount: 2 })).not.toContain("edit");
  expect(productSummary("Máy A", { Quantity: 12, ItemCount: 2 })).toBe("Máy A +1 sản phẩm khác");
});

const detail = {
  ...orderRow, Status: "Completed", ItemCount: 2, Quantity: 12, InvoiceNumber: "INV-2026-0007",
  Items: [
    { LineNo: 1, ProductID: "P1", ProductName: "Máy A", Unit: "Chiếc", Quantity: 2, UnitPrice: 100, VatRate: 10, LineAmount: 200, VatAmount: 20, ReturnedQuantity: 2 },
    { LineNo: 2, ProductID: "P2", ProductName: "Bao B", Unit: "Bao", Quantity: 10, UnitPrice: 30, VatRate: 8, LineAmount: 300, VatAmount: 24, ReturnedQuantity: 4 },
  ],
};

let calls;
const mockApi = (routes) => {
  calls = [];
  global.fetch = jest.fn((url, opts = {}) => {
    const p = String(url).replace(/^.*\/api/, "");
    const key = `${opts.method || "GET"} ${p}`;
    calls.push({ key, body: opts.body && JSON.parse(opts.body) });
    const hit = key in routes ? routes[key] : [];
    return Promise.resolve(hit && hit.fail
      ? { ok: false, status: 400, json: () => Promise.resolve({ error: hit.fail }) }
      : { ok: true, status: 200, json: () => Promise.resolve(hit) });
  });
};
afterEach(() => { delete global.fetch; });

test("hóa đơn nhiều dòng dùng giá đã lưu, số hóa đơn thật và tổng theo dòng", async () => {
  mockApi({ "GET /orders/ORD-1": detail });
  render(<InvoiceModal order={{ ...orderRow, ItemCount: 2 }} onClose={() => {}} />);

  expect(await screen.findByText("Máy A")).toBeInTheDocument();
  expect(screen.getByText("Bao B")).toBeInTheDocument();
  expect(screen.getByText("#INV-2026-0007")).toBeInTheDocument();
  expect(screen.queryByText(/INV-ORD-1/)).toBeNull();
  expect(screen.getByTestId("invoice-total")).toHaveTextContent("544 ₫");
});

test("form trả hàng gửi ProductID của dòng được chọn và chặn vượt số còn lại", async () => {
  mockApi({ "GET /orders/ORD-1": detail, "POST /returns": { ReturnID: "RTN-1" } });
  const onSubmitted = jest.fn();
  render(<><ToastContainer /><ReturnModal order={detail} onClose={() => {}} onSubmitted={onSubmitted} /></>);

  const qty = await screen.findByLabelText("SỐ LƯỢNG TRẢ");
  expect(screen.getByLabelText("SẢN PHẨM TRẢ")).toHaveValue("2");   // dòng 1 đã trả hết
  expect(qty).toHaveAttribute("max", "6");
  userEvent.type(screen.getByLabelText("LÝ DO TRẢ HÀNG"), "lỗi");
  userEvent.clear(qty); userEvent.type(qty, "7");
  userEvent.click(screen.getByRole("button", { name: "Gửi yêu cầu" }));
  expect(calls.some(c => c.key === "POST /returns")).toBe(false);

  userEvent.clear(qty); userEvent.type(qty, "3");
  userEvent.click(screen.getByRole("button", { name: "Gửi yêu cầu" }));
  await waitFor(() => expect(onSubmitted).toHaveBeenCalled());
  expect(calls.find(c => c.key === "POST /returns").body)
    .toEqual({ OriginalOrderID: "ORD-1", ProductID: "P2", Quantity: 3, Reason: "lỗi" });
});

const listed = (Status, n) => ({ ...orderRow, OrderID: `ORD-${n}`, Status });
const rowOf = (id) => screen.getByRole("button", { name: new RegExp(`${id}$`) }).closest("tr");
const names = (row) => within(row).queryAllByRole("button").slice(1).map(b => b.textContent);

test("trang đơn hàng của admin hiện đúng nút theo trạng thái, hủy phải xác nhận", async () => {
  mockApi({ "GET /orders": [listed("Pending", 1), listed("Accepted", 2), listed("Processing", 3), listed("Completed", 4)] });
  render(<><ToastContainer /><Orders role="admin" /></>);
  await screen.findByRole("button", { name: /ORD-1$/ });

  expect(names(rowOf("ORD-1"))).toEqual(["Khả năng giao", "✓ Chấp nhận", "✗ Từ chối", "Sửa", "Xóa"]);
  expect(names(rowOf("ORD-2"))).toEqual(["Lịch sử giao", "Đợt giao", "Đang xử lý", "Hoàn tất", "Hủy đơn"]);
  expect(names(rowOf("ORD-3"))).toEqual(["Lịch sử giao", "Đợt giao", "Hoàn tất", "Hủy đơn"]);
  expect(names(rowOf("ORD-4"))).toEqual(["Lịch sử giao", "Đợt giao"]);

  userEvent.click(within(rowOf("ORD-2")).getByRole("button", { name: "Hủy đơn" }));
  await screen.findByRole("dialog", { name: "Xác nhận" });
  expect(calls.some(c => c.key.startsWith("PATCH"))).toBe(false);
  userEvent.click(screen.getByRole("button", { name: "Xác nhận" }));
  await waitFor(() => expect(calls.some(c => c.key === "PATCH /orders/ORD-2/status")).toBe(true));
});

test("người dùng tổ chức chỉ có nút trả hàng ở đơn Completed", async () => {
  mockApi({ "GET /orders": [listed("Accepted", 2), listed("Completed", 4)] });
  render(<Orders role="org_staff" />);
  await screen.findByRole("button", { name: /ORD-4$/ });
  expect(names(rowOf("ORD-4"))).toEqual(["Ngày giao", "Thanh toán", "Đợt giao", "Trả hàng"]);
  expect(names(rowOf("ORD-2"))).toEqual(["Ngày giao", "Thanh toán", "Đợt giao"]);
});

const session = {
  SessionID: "STK-1", WarehouseName: "Kho 1", Status: "Draft", ItemCount: 2, CreatedAt: "2026-12-01",
  items: [
    { ProductID: "P1", ProductName: "Máy A", SystemQuantity: 10, ActualQuantity: null },
    { ProductID: "P2", ProductName: "Bao B", SystemQuantity: 5, ActualQuantity: null },
  ],
};

const completeStocktake = async (patchResult) => {
  mockApi({
    "GET /stocktake-sessions": [session],
    "GET /stocktake-sessions/STK-1": session,
    "PATCH /stocktake-sessions/STK-1/items": patchResult,
    "PATCH /stocktake-sessions/STK-1/complete": { AdjustedCount: 1 },
  });
  render(<><ToastContainer /><Stocktake /></>);
  userEvent.click(await screen.findByRole("button", { name: "Kiểm kê" }));
  const [first] = await screen.findAllByRole("spinbutton");
  userEvent.type(first, "9");
  userEvent.click(screen.getByRole("button", { name: "Hoàn tất kiểm kê" }));
  userEvent.click(await screen.findByRole("button", { name: "Xác nhận" }));
};

test("hoàn tất kiểm kê lưu số đã đếm trước", async () => {
  await completeStocktake({ Updated: 1 });
  await waitFor(() => expect(calls.some(c => c.key.endsWith("/complete"))).toBe(true));
  const patches = calls.filter(c => c.key.startsWith("PATCH"));
  expect(patches[0].body).toEqual({ Items: [{ ProductID: "P1", ActualQuantity: 9 }] });
  expect(patches[1].key).toBe("PATCH /stocktake-sessions/STK-1/complete");
});

test("lưu thất bại thì không hoàn tất kiểm kê", async () => {
  await completeStocktake({ fail: "Lỗi lưu" });
  expect(await screen.findByText("Lỗi lưu")).toBeInTheDocument();
  expect(calls.some(c => c.key.endsWith("/complete"))).toBe(false);
});
