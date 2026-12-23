import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ToastContainer } from "./components/ui";
import { Replenishment } from "./components/purchasing/Replenishment";
import { navForRole } from "./auth/auth";

const item = (over) => ({
  ProductID: "P1", ProductName: "Hàng một", Status: "REORDER", Basis: "HISTORY", Manufactured: false, Available: 20,
  Incoming: 0, Pipeline: 0, Committed: 0, Position: 20, ReorderPoint: 46, ReorderLevel: 50, SafetyStock: 26,
  DaysOfInventory: 10, TurnoverPerYear: 36, StockoutDate: "2026-03-12", OrderByDate: "2026-03-02", ExcessQuantity: 0,
  SuggestedQuantity: 86, EstimatedValue: null, StockoutRisk: false, Reasons: ["Lý do A"], Dismissed: null,
  Policy: { MinOrderQty: 1, PackSize: 1, ServiceLevel: 95, ReviewDays: 30 }, ...over,
});
let calls;
beforeEach(() => {
  calls = [];
  global.fetch = jest.fn((url, opts = {}) => {
    const path = String(url).split("/api")[1];
    calls.push({ path, method: opts.method || "GET", body: opts.body ? JSON.parse(opts.body) : undefined });
    const body = opts.method === "POST" ? { PRID: "PR-9" }
      : { Items: [item(), item({ ProductID: "P2", ProductName: "Hàng hai", Status: "OK", SuggestedQuantity: 0 }),
        item({ ProductID: "P3", ProductName: "Tự làm", Manufactured: true })] };
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) });
  });
});
afterEach(() => { delete global.fetch; });
const sent = () => calls.filter(c => c.method !== "GET");

test("chỉ admin thấy trang đề xuất nhập hàng", () => {
  const has = role => navForRole(role).some(n => n.id === "replenishment");
  expect([has("admin"), has("org_manager"), has("customer"), has("supplier")]).toEqual([true, false, false, false]);
});

test("mặc định chỉ hiện hàng cần đặt; nhận đề xuất gửi số lượng đã sửa kèm khóa chống trùng", async () => {
  render(<><ToastContainer /><Replenishment /></>);
  const box = await screen.findByLabelText("Số lượng mua P1");
  expect(screen.queryByText("P2 · Hàng hai")).not.toBeInTheDocument();
  expect(screen.queryByLabelText("Số lượng mua P3")).not.toBeInTheDocument();
  await userEvent.clear(box);
  await userEvent.type(box, "90");
  await userEvent.click(screen.getByRole("button", { name: "Tạo yêu cầu mua" }));
  await waitFor(() => expect(sent()).toHaveLength(1));
  expect(sent()[0]).toMatchObject({ path: "/replenishment/P1/decision", body: { Decision: "Accept", Quantity: 90 } });
  expect(sent()[0].body.ClientKey).toMatch(/^ui-/);
});

test("bỏ qua bắt buộc có lý do", async () => {
  render(<><ToastContainer /><Replenishment /></>);
  await userEvent.click(await screen.findByRole("button", { name: "Bỏ qua" }));
  const confirm = screen.getByRole("button", { name: "Xác nhận bỏ qua" });
  expect(confirm).toBeDisabled();
  await userEvent.type(screen.getByLabelText("Lý do bỏ qua"), "chờ giá");
  await userEvent.click(confirm);
  await waitFor(() => expect(sent()).toHaveLength(1));
  expect(sent()[0].body).toMatchObject({ Decision: "Dismiss", Reason: "chờ giá" });
});
