import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ToastContainer } from "./components/ui";
import { PayButton, PaymentReturn, GatewayTransactions } from "./components/finance/PayOnline";

let calls, data;
beforeEach(() => {
  calls = [];
  data = {
    "GET /orders/O1/payment": { Enabled: true, InvoiceNo: "INV-1", Outstanding: 5000, Transactions: [] },
    "POST /orders/O1/pay": { TxnRef: "SC1", PaymentUrl: "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html?x=1" },
    "GET /payments/vnpay/result/SC1": { TxnRef: "SC1", Amount: 5000, Status: "Pending", OrderID: "O1", InvoiceNo: "INV-1" },
    "GET /payments/vnpay/transactions": [{ TxnRef: "SC1", InvoiceNo: "INV-1", CustomerName: "A", Amount: 5000, Status: "Expired", Note: null }],
    "POST /payments/vnpay/transactions/SC1/reconcile": { Status: "Success" },
  };
  global.fetch = jest.fn((url, opts = {}) => {
    const key = `${opts.method || "GET"} ${String(url).split("/api")[1]}`;
    calls.push(key);
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(data[key]) });
  });
});
afterEach(() => { delete global.fetch; });

test("chỉ chuyển sang địa chỉ sandbox của VNPay", async () => {
  const go = jest.fn();
  render(<PayButton orderId="O1" go={go} />);
  await userEvent.click(screen.getByRole("button", { name: "Thanh toán" }));
  await userEvent.click(await screen.findByRole("button", { name: "Thanh toán qua VNPay" }));
  await waitFor(() => expect(go).toHaveBeenCalledWith(data["POST /orders/O1/pay"].PaymentUrl));
});

test("địa chỉ lạ thì không chuyển; chưa bật thì không có nút trả", async () => {
  data["POST /orders/O1/pay"] = { PaymentUrl: "https://evil.example/pay" };
  const go = jest.fn();
  const view = render(<PayButton orderId="O1" go={go} />);
  await userEvent.click(screen.getByRole("button", { name: "Thanh toán" }));
  await userEvent.click(await screen.findByRole("button", { name: "Thanh toán qua VNPay" }));
  expect(await screen.findByText("Địa chỉ thanh toán không hợp lệ.")).toBeInTheDocument();
  expect(go).not.toHaveBeenCalled();
  view.unmount();
  data["GET /orders/O1/payment"] = { ...data["GET /orders/O1/payment"], Enabled: false };
  render(<PayButton orderId="O1" />);
  await userEvent.click(screen.getByRole("button", { name: "Thanh toán" }));
  expect(await screen.findByText(/chưa được bật/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Thanh toán qua VNPay" })).not.toBeInTheDocument();
});

test("trang quay về hiển thị trạng thái của máy chủ", async () => {
  render(<PaymentReturn txnRef="SC1" onClose={() => {}} />);
  expect(await screen.findByText("Đang chờ")).toBeInTheDocument();
  expect(screen.queryByText("Đã thanh toán")).not.toBeInTheDocument();
});

test("admin đối soát một giao dịch", async () => {
  const changed = jest.fn();
  render(<><ToastContainer /><GatewayTransactions onChanged={changed} /></>);
  await userEvent.click(await screen.findByRole("button", { name: "Đối soát" }));
  await waitFor(() => expect(changed).toHaveBeenCalled());
  expect(calls).toContain("POST /payments/vnpay/transactions/SC1/reconcile");
});
