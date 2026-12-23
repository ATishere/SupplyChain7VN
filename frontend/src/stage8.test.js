import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ToastContainer, ConfirmHost } from "./components/ui";
import { Receivables } from "./components/finance/Receivables";
import { RejectModal } from "./components/orders/RejectModal";
import { navForRole } from "./auth/auth";

const INVOICE = {
  InvoiceNo: "INV-1", OrderID: "ORD-1", CustomerName: "Công ty A", IssueDate: "2026-01-05", Status: "Issued",
  GrandTotal: 1100, Receivable: 1100, Paid: 100, Outstanding: 1000,
  Payments: [{ PaymentID: 7, Amount: 100, Method: "CASH", Status: "Completed", ReferenceNo: null, VoidReason: null }],
};
let calls;
beforeEach(() => {
  calls = [];
  global.fetch = jest.fn((url, opts = {}) => {
    calls.push({ path: String(url).split("/api")[1], method: opts.method || "GET", body: opts.body ? JSON.parse(opts.body) : undefined });
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve([INVOICE]) });
  });
});
afterEach(() => { delete global.fetch; });
const posts = () => calls.filter(c => c.method === "POST");

test("chỉ admin thấy trang công nợ", () => {
  const has = role => navForRole(role).some(n => n.id === "receivables");
  expect([has("admin"), has("org_manager"), has("customer"), has("supplier")]).toEqual([true, false, false, false]);
});

test("ghi thu gửi số còn lại kèm khóa chống trùng", async () => {
  render(<><ToastContainer /><Receivables /></>);
  userEvent.click(await screen.findByRole("button", { name: "Thu tiền" }));
  userEvent.click(screen.getByRole("button", { name: "Ghi thu" }));
  await waitFor(() => expect(posts()).toHaveLength(1));
  expect(posts()[0].path).toBe("/invoices/INV-1/payments");
  expect(posts()[0].body).toMatchObject({ Amount: 1000, Method: "BANK_TRANSFER" });
  expect(posts()[0].body.ClientKey).toMatch(/^[A-Za-z0-9-]{8,40}$/);
});

test("hủy bút toán bắt buộc lý do", async () => {
  render(<><ToastContainer /><ConfirmHost /><Receivables /></>);
  userEvent.click(await screen.findByRole("button", { name: "Bút toán (1)" }));
  userEvent.click(screen.getByRole("button", { name: "Hủy bút toán" }));
  expect(screen.getByRole("button", { name: "Xác nhận hủy" })).toBeDisabled();
  userEvent.type(screen.getByLabelText("Lý do hủy"), "ghi nhầm");
  userEvent.click(screen.getByRole("button", { name: "Xác nhận hủy" }));
  await waitFor(() => expect(posts()).toHaveLength(1));
  expect(posts()[0]).toMatchObject({ path: "/payments/7/void", body: { Reason: "ghi nhầm" } });
});

test("từ chối đơn gửi mã lý do", async () => {
  const onReject = jest.fn();
  render(<RejectModal orderId="ORD-9" onClose={() => {}} onReject={onReject} />);
  userEvent.selectOptions(screen.getByLabelText("Lý do từ chối"), "OUT_OF_STOCK");
  userEvent.click(screen.getByRole("button", { name: "Xác nhận từ chối" }));
  expect(onReject).toHaveBeenCalledWith({ ReasonCode: "OUT_OF_STOCK", Reason: "" });
});
