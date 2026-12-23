import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ToastContainer, ConfirmHost } from "./components/ui";
import { Production } from "./components/production/Production";
import { navForRole } from "./auth/auth";

const QUOTE = {
  ProductID: "FG", ToProduce: 3, FromAvailability: 2, EarliestDate: "2026-03-10", MeetsRequestedDate: null,
  WorkCenterID: "WC1", Blocker: null, Schedule: [{ Date: "2026-03-10", Minutes: 30 }],
  Materials: [{ ProductID: "M1", Required: 6, FromStock: 6, Incoming: 0, Shortage: 0, ReadyDate: "2026-03-09" }],
};
const DATA = {
  "/work-centers": [{ WorkCenterID: "WC1", Name: "Tổ 1", WarehouseID: "W1", MinutesPerDay: 480 }],
  "/recipes": [{ ProductID: "FG", ProductName: "Thành phẩm", WorkCenterID: "WC1", MinutesPerUnit: 10, Items: [{ ProductID: "M1", Quantity: 2 }] }],
  "/production-orders": [{ ProductionOrderID: "MO-1", ProductID: "FG", Quantity: 1, Status: "Open", WorkCenterID: "WC1",
    StartDate: "2026-03-02", DueDate: "2026-03-02", MaterialLate: true, Materials: [{ ProductID: "M1", Required: 2, Reserved: 0 }] }],
  "/products": [{ ProductID: "FG", ProductName: "Thành phẩm" }, { ProductID: "M1", ProductName: "Phôi" }],
  "/warehouses": [{ WarehouseID: "W1" }],
};
let calls;
beforeEach(() => {
  calls = [];
  global.fetch = jest.fn((url, opts = {}) => {
    const path = String(url).split("/api")[1];
    calls.push({ path, method: opts.method || "GET", body: opts.body ? JSON.parse(opts.body) : undefined });
    const body = path.startsWith("/ctp") ? QUOTE : (opts.method === "POST" ? { ProductionOrderID: "MO-2", DueDate: "2026-03-10" } : DATA[path]);
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) });
  });
});
afterEach(() => { delete global.fetch; });
const posts = () => calls.filter(c => c.method === "POST");

test("chỉ admin thấy trang sản xuất", () => {
  const has = role => navForRole(role).some(n => n.id === "production");
  expect([has("admin"), has("org_manager"), has("customer"), has("supplier")]).toEqual([true, false, false, false]);
});

test("tính CTP rồi tạo lệnh cho đúng phần cần sản xuất, kèm khóa chống trùng", async () => {
  render(<><ToastContainer /><Production /></>);
  await userEvent.type(await screen.findByLabelText("Số lượng cần"), "5");
  await userEvent.click(screen.getByRole("button", { name: "Tính" }));
  expect(await screen.findByText("Sớm nhất: 10/03/2026")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Tạo lệnh sản xuất 3" }));
  await waitFor(() => expect(posts()).toHaveLength(1));
  expect(posts()[0].body).toMatchObject({ ProductID: "FG", Quantity: 3 });
  expect(posts()[0].body.ClientKey).toMatch(/^ui-/);
});

test("lệnh thiếu nguyên liệu được cảnh báo và hủy lệnh bắt buộc có lý do", async () => {
  render(<><ToastContainer /><ConfirmHost /><Production /></>);
  expect(await screen.findByText(/không về kịp ngày bắt đầu/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Hủy lệnh" }));
  const confirm = screen.getByRole("button", { name: "Xác nhận hủy" });
  expect(confirm).toBeDisabled();
  await userEvent.type(screen.getByLabelText("Lý do hủy lệnh"), "khách hủy");
  await userEvent.click(confirm);
  await waitFor(() => expect(posts()).toHaveLength(1));
  expect(posts()[0]).toMatchObject({ path: "/production-orders/MO-1/cancel", body: { Reason: "khách hủy" } });
});
