import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ToastContainer } from "./components/ui";
import { LotsModal, parseLots } from "./components/warehouses/Lots";

test("đọc danh sách lô và serial nhập tay", () => {
  expect(parseLots("LO1, 4, 2027-01-31\n\n LO2,6 ", false)).toEqual([
    { Code: "LO1", Quantity: 4, ExpiryDate: "2027-01-31" }, { Code: "LO2", Quantity: 6 }]);
  expect(parseLots("SN1\nSN2, 2027-05-01", true)).toEqual([
    { Code: "SN1", Quantity: 1 }, { Code: "SN2", Quantity: 1, ExpiryDate: "2027-05-01" }]);
  expect(parseLots("LO3", false)).toEqual([{ Code: "LO3", Quantity: 0 }]);   // thiếu số lượng: backend từ chối
});

const LOT = { ProductID: "P1", ProductName: "Thuốc A", LotCode: "L1", WarehouseID: "W1", Quantity: 3, ExpiryDate: "2026-01-01", Status: "Expired" };
let calls;
beforeEach(() => {
  calls = [];
  global.fetch = jest.fn((url, opts = {}) => {
    calls.push({ path: String(url).split("/api")[1], method: opts.method || "GET", body: opts.body ? JSON.parse(opts.body) : undefined });
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve([LOT]) });
  });
});
afterEach(() => { delete global.fetch; });

test("hủy hàng hết hạn gửi đúng lô, kho và lý do", async () => {
  render(<><ToastContainer /><LotsModal onClose={() => {}} /></>);
  expect(await screen.findByText("Hết hạn")).toBeInTheDocument();
  userEvent.click(screen.getByRole("button", { name: "Hủy hàng" }));
  userEvent.click(screen.getByRole("button", { name: "Xác nhận hủy" }));
  await waitFor(() => expect(calls.some(c => c.method === "POST")).toBe(true));
  expect(calls.find(c => c.method === "POST")).toEqual({
    path: "/lots/write-off", method: "POST",
    body: { ProductID: "P1", WarehouseID: "W1", LotCode: "L1", Quantity: 3, Reason: "Hết hạn" },
  });
});
