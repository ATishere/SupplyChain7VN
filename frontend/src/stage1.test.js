import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { Orders, Returns, PurchaseRequisitions, Organizations, ToastContainer } from "./App";
import { Accounts, eligibleCustomers } from "./pages/admin/Accounts";
import { OrgCatalog } from "./pages/org/OrgCatalog";
import { ChangePasswordModal } from "./components/account/ChangePasswordModal";
import { passwordError } from "./utils/password";

let routes, calls;
const mockApi = (map) => {
  routes = map;
  calls = [];
  global.fetch = jest.fn((url, opts = {}) => {
    const path = String(url).split("/api")[1];
    const method = opts.method || "GET";
    calls.push({ path, method, body: opts.body ? JSON.parse(opts.body) : undefined });
    const data = routes[`${method} ${path}`] ?? [];
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(data) });
  });
};
const sent = (method, path) => calls.find(c => c.method === method && c.path === path);
const show = (ui, at = "/") => render(<MemoryRouter initialEntries={[at]}><ToastContainer />{ui}</MemoryRouter>);
afterEach(() => { delete global.fetch; });

test("admin mở form thêm đơn bằng nút, không có ô mã đơn và không gửi OrderID", async () => {
  mockApi({
    "GET /customers": [{ CustomerID: "C1", CustomerName: "An" }],
    "GET /products": [{ ProductID: "P1", ProductName: "Máy A", UnitPrice: 100 }],
    "POST /orders": { OrderID: "ORD-9" },
  });
  show(<Orders role="admin" userId={1} />);
  const add = await screen.findByRole("button", { name: "+ Thêm đơn hàng" });
  await waitFor(() => expect(add).toBeEnabled());
  userEvent.click(add);
  expect(screen.queryByText(/MÃ ĐƠN HÀNG/)).toBeNull();
  userEvent.click(screen.getByRole("button", { name: "Lưu đơn hàng" }));
  await waitFor(() => expect(sent("POST", "/orders")).toBeTruthy());
  expect(sent("POST", "/orders").body).toMatchObject({ CustomerID: "C1", ProductID: "P1", Quantity: 1, Bill: 100, VatAmount: 10 });
  expect(sent("POST", "/orders").body).not.toHaveProperty("OrderID");
});

test("đơn do chính mình tạo: ẩn nút Chấp nhận, vẫn từ chối được", async () => {
  mockApi({ "GET /orders": [{ OrderID: "ORD-1", OrderDate: "2026-12-01", Status: "Pending", CreatedByUserID: 7 }] });
  show(<Orders role="admin" userId={7} />);
  expect(await screen.findByText(/cần người khác duyệt/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Chấp nhận/ })).toBeNull();
  expect(screen.getByRole("button", { name: "✗ Từ chối" })).toBeInTheDocument();
});

test("PR của mình ẩn nút Duyệt, PR của người khác vẫn duyệt được", async () => {
  mockApi({ "GET /purchase-requisitions": [
    { PRID: "PR-1", Status: "Pending_Approval", CreatedByUserID: 7, Items: [] },
    { PRID: "PR-2", Status: "Pending_Approval", CreatedByUserID: 8, Items: [] },
  ] });
  show(<PurchaseRequisitions userId={7} />);
  await screen.findByText("PR-1");
  expect(screen.getAllByRole("button", { name: "Duyệt" })).toHaveLength(1);
});

test("trang trả hàng của tổ chức không gọi /warehouses và không ghi đã hoàn tiền", async () => {
  mockApi({ "GET /returns": [{ ReturnID: "R1", Status: "Received", RefundStatus: "Pending", RefundAmount: 5 }] });
  show(<Returns role="org_manager" />);
  expect(await screen.findByText("Chờ hoàn tiền")).toBeInTheDocument();
  expect(screen.queryByText(/đã hoàn tiền/i)).toBeNull();
  expect(sent("GET", "/warehouses")).toBeUndefined();
});

test("danh mục tổ chức không gọi /suppliers", async () => {
  mockApi({
    "GET /products": [{ ProductID: "P1", ProductName: "Máy A", UnitPrice: 100 }],
    "GET /inventory": [{ ProductID: "P1", QuantityAvailable: 4 }],
  });
  show(<OrgCatalog />);
  expect(await screen.findByText("Máy A")).toBeInTheDocument();
  expect(sent("GET", "/suppliers")).toBeUndefined();
  expect(screen.queryByText("Nhà cung cấp")).toBeNull();
});

test("tạo tổ chức không có ô mã và không gửi mã", async () => {
  mockApi({ "POST /organizations": { OrganizationID: "ORG-1" } });
  show(<Organizations />);
  userEvent.click(await screen.findByRole("button", { name: "+ Thêm tổ chức" }));
  expect(screen.queryByText("MÃ TỔ CHỨC")).toBeNull();
  userEvent.type(screen.getByLabelText("TÊN DOANH NGHIỆP *"), "Cty A");
  userEvent.click(screen.getByRole("button", { name: "Lưu tổ chức" }));
  await waitFor(() => expect(sent("POST", "/organizations")).toBeTruthy());
  const body = sent("POST", "/organizations").body;
  expect(body).not.toHaveProperty("OrganizationCode");
  expect(body).not.toHaveProperty("OrganizationID");
});

const USERS = [
  { Username: "admin", Role: "admin", Status: "Active", FullName: "Một" },
  { Username: "admin2", Role: "admin", Status: "Active", FullName: "Hai" },
  { Username: "kh", Role: "customer", Status: "Active", CustomerID: "C1", CustomerName: "An" },
];
const CUSTOMERS = [
  { CustomerID: "C1", CustomerName: "An", CustomerType: "Individual" },
  { CustomerID: "C2", CustomerName: "Bình", CustomerType: "Individual" },
  { CustomerID: "O1", CustomerName: "Cty", CustomerType: "Business" },
];

test("khách được gắn đúng loại theo vai trò", () => {
  const ids = (role) => eligibleCustomers(CUSTOMERS, USERS, role).map(c => c.CustomerID);
  expect(ids("customer")).toEqual(["C2"]);
  expect(ids("org_manager")).toEqual(["O1"]);
  expect(ids("admin")).toEqual([]);
});

test("không đặt lại mật khẩu admin, không tự khóa mình", async () => {
  mockApi({ "GET /admin/users": USERS, "GET /customers": CUSTOMERS });
  show(<Accounts username="admin" />);
  await screen.findByText("admin2");
  const row = (name) => within(screen.getByText(name).closest("tr"));
  expect(row("admin").queryByRole("button", { name: "Khóa" })).toBeNull();
  expect(row("admin2").queryByRole("button", { name: "Đặt lại mật khẩu" })).toBeNull();
  expect(row("admin2").getByRole("button", { name: "Khóa" })).toBeInTheDocument();
  expect(row("kh").getByRole("button", { name: "Đặt lại mật khẩu" })).toBeInTheDocument();
});

test("cấp tài khoản từ liên kết khách hàng: điền sẵn và gửi đúng payload", async () => {
  mockApi({ "GET /admin/users": USERS, "GET /customers": CUSTOMERS, "POST /admin/users": {} });
  show(<Accounts username="admin" />, "/users?customer=O1");
  userEvent.type(await screen.findByLabelText("TÊN ĐĂNG NHẬP * (chữ, số, . _ -)"), "cty.ql");
  userEvent.type(screen.getByLabelText(/^MẬT KHẨU/), "Test-only-pass-1");
  userEvent.click(screen.getByRole("button", { name: "Lưu" }));
  await waitFor(() => expect(sent("POST", "/admin/users")).toBeTruthy());
  expect(sent("POST", "/admin/users").body).toEqual({
    Username: "cty.ql", Password: "Test-only-pass-1", FullName: "Cty", Role: "org_manager", CustomerID: "O1",
  });
});

test("quy tắc mật khẩu: 10 ký tự, 72 byte", () => {
  expect(passwordError("a".repeat(9))).toBeTruthy();
  expect(passwordError("a".repeat(72))).toBeNull();
  expect(passwordError("ệ".repeat(25))).toMatch(/72 byte/);
});

test("đổi mật khẩu gửi đúng trường rồi yêu cầu đăng nhập lại", async () => {
  mockApi({ "POST /auth/change-password": { message: "Đã đổi" } });
  const onDone = jest.fn();
  show(<ChangePasswordModal onClose={() => {}} onDone={onDone} />);
  userEvent.type(screen.getByLabelText("MẬT KHẨU HIỆN TẠI"), "old-test-pass");
  userEvent.type(screen.getByLabelText(/^MẬT KHẨU MỚI/), "new-test-pass-1");
  userEvent.type(screen.getByLabelText("NHẬP LẠI MẬT KHẨU MỚI"), "new-test-pass-1");
  userEvent.click(screen.getByRole("button", { name: "Đổi mật khẩu" }));
  userEvent.click(await screen.findByRole("button", { name: "Đăng nhập lại" }));
  expect(onDone).toHaveBeenCalled();
  expect(sent("POST", "/auth/change-password").body).toEqual({ current_password: "old-test-pass", new_password: "new-test-pass-1" });
});
