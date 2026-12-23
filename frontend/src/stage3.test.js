import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { PurchaseOrders, ToastContainer } from "./App";
import { SupplierOrders } from "./pages/supplier/SupplierOrders";
import { navForRole, homePageFor, isKnownRole } from "./auth/auth";

let routes, calls;
const mockApi = (map) => {
  routes = map;
  calls = [];
  global.fetch = jest.fn((url, opts = {}) => {
    const path = String(url).split("/api")[1];
    const method = opts.method || "GET";
    calls.push({ path, method, body: opts.body ? JSON.parse(opts.body) : undefined });
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(routes[`${method} ${path}`] ?? []) });
  });
};
const sent = (method, path) => calls.find(c => c.method === method && c.path === path);
const show = (ui) => render(<MemoryRouter><ToastContainer />{ui}</MemoryRouter>);
afterEach(() => { delete global.fetch; });

const PO = {
  POID: "PO-1", OrderDate: "2030-01-01", Status: "Sent", CanRespond: true, ExpectedDate: null,
  Confirmation: "Unconfirmed", Responses: [], TotalAmount: 5000, TaxAmount: 500, ShippingFee: 0,
  Items: [{ LineNo: 1, ProductID: "P1", ProductName: "Máy A", Unit: "cai", Quantity: 5, ReceivedQuantity: 0, UnitPrice: 1000, LineTotal: 5000 }],
};

test("nhà cung cấp chỉ có menu đơn mua", () => {
  expect(isKnownRole("supplier")).toBe(true);
  expect(homePageFor("supplier")).toBe("supplierOrders");
  expect(navForRole("supplier").map(n => n.id)).toEqual(["supplierOrders", "supplierRfqs"]);
});

test("nhà cung cấp đề xuất ngày: gửi đúng nội dung và không gọi API nội bộ", async () => {
  mockApi({ "GET /supplier/purchase-orders": [PO] });
  show(<SupplierOrders />);
  userEvent.click(await screen.findByRole("button", { name: "Xem đơn" }));
  const send = screen.getByRole("button", { name: "Gửi đề xuất" });
  expect(send).toBeDisabled();
  userEvent.type(screen.getByLabelText("Ngày đề xuất"), "2030-02-01");
  userEvent.type(screen.getByLabelText("Lý do đề xuất"), "kẹt cảng");
  userEvent.click(send);
  await waitFor(() => expect(sent("POST", "/supplier/purchase-orders/PO-1/propose-date")).toBeTruthy());
  expect(sent("POST", "/supplier/purchase-orders/PO-1/propose-date").body).toEqual({ ProposedDate: "2030-02-01", Reason: "kẹt cảng" });
  expect(calls.every(c => c.path.startsWith("/supplier/"))).toBe(true);
});

test("đơn đã xác nhận thì không còn nút xác nhận hay từ chối", async () => {
  mockApi({ "GET /supplier/purchase-orders": [{ ...PO, Confirmation: "Confirmed" }] });
  show(<SupplierOrders />);
  userEvent.click(await screen.findByRole("button", { name: "Xem đơn" }));
  expect(screen.queryByRole("button", { name: "Xác nhận đơn" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Từ chối đơn" })).toBeNull();
});

test("admin thấy đề xuất chờ duyệt; từ chối phải có lý do, duyệt gửi đúng quyết định", async () => {
  mockApi({
    "GET /purchase-orders": [{ POID: "PO-1", SupplierName: "NCC", Status: "Sent", SentAt: "2030-01-01", OrderDate: "2030-01-01",
      TotalAmount: 5000, Items: [], SupplierConfirmation: "Unconfirmed", PendingProposals: 1 }],
    "GET /purchase-orders/PO-1/supplier-responses": [{ ResponseID: 7, Kind: "PROPOSE_DATE", ProposedDate: "2030-02-01", Note: "kẹt cảng", Pending: true }],
    "POST /purchase-orders/PO-1/date-proposals/7/decision": { AffectedPromises: [] },
  });
  show(<PurchaseOrders />);
  expect(await screen.findByText("Đề xuất ngày chờ duyệt")).toBeInTheDocument();
  userEvent.click(screen.getByRole("button", { name: "Phản hồi NCC" }));
  expect(await screen.findByRole("button", { name: "Từ chối đề xuất" })).toBeDisabled();
  userEvent.click(screen.getByRole("button", { name: "Duyệt ngày này" }));
  await waitFor(() => expect(sent("POST", "/purchase-orders/PO-1/date-proposals/7/decision")).toBeTruthy());
  expect(sent("POST", "/purchase-orders/PO-1/date-proposals/7/decision").body).toEqual({ Decision: "Approve" });
});
