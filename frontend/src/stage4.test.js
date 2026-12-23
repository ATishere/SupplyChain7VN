import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { ToastContainer, ConfirmHost } from "./components/ui";
import { Rfqs } from "./pages/admin/Rfqs";
import { SupplierRfqs } from "./pages/supplier/SupplierRfqs";
import { navForRole } from "./auth/auth";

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
const show = (ui) => render(<MemoryRouter><ToastContainer /><ConfirmHost />{ui}</MemoryRouter>);
afterEach(() => { delete global.fetch; localStorage.clear(); });

const ITEMS = [
  { LineNo: 1, ProductID: "P1", ProductName: "Máy A", Unit: "cai", Quantity: 10 },
  { LineNo: 2, ProductID: "P2", ProductName: "Máy B", Unit: "cai", Quantity: 4 },
];
const OPEN = { RFQID: "RFQ-1", Title: "Linh kiện", Deadline: "2030-01-10T10:00:00Z", Status: "Open", POID: null, Items: ITEMS, Quotes: [] };

test("menu: admin có mục báo giá, nhà cung cấp có đơn mua và báo giá", () => {
  expect(navForRole("admin").map(n => n.id)).toContain("rfqs");
  expect(navForRole("supplier").map(n => n.id)).toEqual(["supplierOrders", "supplierRfqs"]);
});

test("nhà cung cấp phải nhập giá mọi dòng rồi mới gửi được", async () => {
  mockApi({ "GET /supplier/rfqs": [OPEN], "POST /supplier/rfqs/RFQ-1/quotes": { Version: 1 } });
  show(<SupplierRfqs />);
  userEvent.click(await screen.findByRole("button", { name: "Xem yêu cầu" }));
  const send = screen.getByRole("button", { name: "Gửi báo giá" });
  userEvent.type(screen.getByLabelText("Ngày giao"), "2030-02-01");
  userEvent.type(screen.getByLabelText("Đơn giá dòng 1"), "900");
  expect(send).toBeDisabled();
  userEvent.type(screen.getByLabelText("Đơn giá dòng 2"), "1800");
  userEvent.click(send);
  await waitFor(() => expect(sent("POST", "/supplier/rfqs/RFQ-1/quotes")).toBeTruthy());
  expect(sent("POST", "/supplier/rfqs/RFQ-1/quotes").body).toEqual({
    DeliveryDate: "2030-02-01",
    Items: [{ LineNo: 1, UnitPrice: 900 }, { LineNo: 2, UnitPrice: 1800 }],
  });
  expect(calls.every(c => c.path.startsWith("/supplier/"))).toBe(true);
});

test("RFQ đã đóng thì nhà cung cấp không còn form gửi", async () => {
  mockApi({ "GET /supplier/rfqs": [{ ...OPEN, Status: "Closed" }] });
  show(<SupplierRfqs />);
  userEvent.click(await screen.findByRole("button", { name: "Xem yêu cầu" }));
  expect(screen.queryByRole("button", { name: "Gửi báo giá" })).toBeNull();
});

const ADMIN_RFQ = {
  RFQID: "RFQ-1", Title: "Linh kiện", Deadline: "2030-01-10T10:00:00Z", Status: "Closed", CreatedBy: "lan",
  PricesVisible: true, Items: ITEMS, Invites: [{ SupplierID: "S1", SupplierName: "NCC Một" }], Award: null,
  Quotes: [
    { QuoteID: 5, SupplierID: "S1", SupplierName: "NCC Một", Version: 1, DeliveryDate: "2030-02-01", GrandTotal: 100, Issues: [], Items: [{ LineNo: 1, UnitPrice: 5, VatRate: 10 }, { LineNo: 2, UnitPrice: 6, VatRate: 10 }] },
    { QuoteID: 6, SupplierID: "S2", SupplierName: "NCC Hai", Version: 1, DeliveryDate: "2030-02-01", GrandTotal: 90, Issues: ["Ngày giao đã qua"], Items: [{ LineNo: 1, UnitPrice: 4, VatRate: 10 }, { LineNo: 2, UnitPrice: 5, VatRate: 10 }] },
  ],
};
const adminRoutes = (rfq) => ({
  "GET /rfqs": [{ RFQID: "RFQ-1", Title: "Linh kiện", Status: rfq.Status, Deadline: rfq.Deadline, ItemCount: 2, InvitedCount: 2, QuoteCount: 2 }],
  "GET /rfqs/RFQ-1": rfq,
  "POST /rfqs/RFQ-1/award": { POID: "PO-9" },
});

test("trao thầu cần lý do; báo giá không hợp lệ không chọn được", async () => {
  localStorage.setItem("auth", JSON.stringify({ username: "hung" }));
  mockApi(adminRoutes(ADMIN_RFQ));
  show(<Rfqs />);
  userEvent.click(await screen.findByRole("button", { name: "Xem RFQ-1" }));
  const good = await screen.findByRole("button", { name: "Trao thầu cho NCC Một" });
  expect(screen.getByRole("button", { name: "Trao thầu cho NCC Hai" })).toBeDisabled();
  expect(good).toBeDisabled();
  userEvent.type(screen.getByLabelText("Lý do chọn"), "giao chắc hơn");
  userEvent.click(good);
  userEvent.click(await screen.findByRole("button", { name: "Đồng ý" }));
  await waitFor(() => expect(sent("POST", "/rfqs/RFQ-1/award")).toBeTruthy());
  expect(sent("POST", "/rfqs/RFQ-1/award").body).toEqual({ QuoteID: 5, Reason: "giao chắc hơn" });
});

test("người tạo RFQ không có nút trao thầu dùng được", async () => {
  localStorage.setItem("auth", JSON.stringify({ username: "lan" }));
  mockApi(adminRoutes(ADMIN_RFQ));
  show(<Rfqs />);
  userEvent.click(await screen.findByRole("button", { name: "Xem RFQ-1" }));
  expect(await screen.findByRole("button", { name: "Trao thầu cho NCC Một" })).toBeDisabled();
  expect(screen.getByText(/quản trị viên khác phải trao thầu/)).toBeInTheDocument();
  expect(screen.queryByLabelText("Lý do chọn")).toBeNull();
});

test("trước khi đóng, admin không thấy giá", async () => {
  mockApi(adminRoutes({ ...ADMIN_RFQ, Status: "Published", PricesVisible: false,
    Quotes: [{ SupplierID: "S1", SupplierName: "NCC Một", Version: 2, SubmittedAt: "2030-01-02T00:00:00Z" }] }));
  show(<Rfqs />);
  userEvent.click(await screen.findByRole("button", { name: "Xem RFQ-1" }));
  expect(await screen.findByText(/Giá được giấu/)).toBeInTheDocument();
  expect(screen.getByText(/NCC Một · phiên bản 2/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Trao thầu/ })).toBeNull();
});
