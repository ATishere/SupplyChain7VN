import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SupplierPerformance } from "./components/purchasing/SupplierPerformance";
import { navForRole } from "./auth/auth";

const supplier = (over) => ({
  SupplierID: "S1", SupplierName: "NCC Một", DuePOs: 6, OnTimePOs: 3, OnTimeRate: 50, Enough: true, CompletedPOs: 6,
  AvgDelayDays: 2, MedianDelayDays: 1, FillRate: 90, FillLines: 6, ReceivedQuantity: 60, OverdueOpenPOs: 0, SentPOs: 6,
  RejectedPOs: 0, RfqInvited: 2, RfqResponded: 1, RfqMedianHours: 6, LeadTimeSamples: null, LeadTimeAvgDays: null,
  Risk: "HIGH", Flags: [{ Code: "ON_TIME_LOW", Text: "Đúng hạn dưới 80%" }],
  Trend: [{ Month: "2026-03", Due: 2, OnTime: 1 }], ...over,
});
const CARD = {
  Thresholds: { MinSample: 5, OnTimeMin: 80, FillMin: 95 },
  Suppliers: [supplier(), supplier({ SupplierID: "S2", SupplierName: "NCC Hai", DuePOs: 2, OnTimePOs: 2, OnTimeRate: 100,
    Enough: false, Risk: null, Flags: [] })],
};
let paths;
beforeEach(() => {
  paths = [];
  global.fetch = jest.fn((url) => {
    const path = String(url).split("/api")[1];
    paths.push(path);
    const body = path.startsWith("/supplier-performance/prices")
      ? [{ SupplierID: "S1", SupplierName: "NCC Một", Source: "PO", DocumentID: "PO-9", Date: "2026-03-05", UnitPrice: 1200, Quantity: 4 }]
      : path.startsWith("/supplier-performance") ? CARD : [{ ProductID: "P1", ProductName: "Hàng" }];
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) });
  });
});
afterEach(() => { delete global.fetch; });

test("chỉ admin thấy trang đánh giá nhà cung cấp", () => {
  const has = role => navForRole(role).some(n => n.id === "supplierStats");
  expect([has("admin"), has("org_manager"), has("customer"), has("supplier")]).toEqual([true, false, false, false]);
});

test("mẫu nhỏ không hiện tỷ lệ và không xếp mức; mở được xu hướng", async () => {
  render(<SupplierPerformance />);
  expect(await screen.findByText("50%")).toBeInTheDocument();
  expect(screen.queryByText("100%")).not.toBeInTheDocument();
  expect(screen.getByText("Chưa đủ dữ liệu")).toBeInTheDocument();
  expect(screen.getByText("Chưa xếp mức")).toBeInTheDocument();
  await userEvent.click(screen.getAllByRole("button", { name: "Xu hướng" })[0]);
  expect(screen.getByText("Tháng 03/2026: 1/2 đơn đúng hạn")).toBeInTheDocument();
});

test("chọn sản phẩm thì so lead time và hiện lịch sử giá", async () => {
  render(<SupplierPerformance />);
  await screen.findByText("50%");
  await userEvent.selectOptions(screen.getByLabelText("Sản phẩm"), "P1");
  expect(await screen.findByText("Đơn mua PO-9 · SL 4")).toBeInTheDocument();
  await waitFor(() => expect(paths).toContain("/supplier-performance?months=12&product_id=P1"));
  expect(screen.getByRole("columnheader", { name: "Lead time" })).toBeInTheDocument();
});
