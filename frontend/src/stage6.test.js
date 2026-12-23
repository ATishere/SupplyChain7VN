import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ToastContainer } from "./components/ui";
import { LocationModal } from "./components/warehouses/LocationModal";

const LOCATIONS = [
  { Code: "DEFAULT", Status: "Active", Stock: [{ ProductID: "P1", ProductName: "Máy A", Quantity: 6 }] },
  { Code: "A-01", Status: "Active", Zone: "A", Stock: [] },
  { Code: "A-02", Status: "Inactive", Stock: [] },
];
let calls, failTransfer;
beforeEach(() => {
  calls = [];
  failTransfer = false;
  global.fetch = jest.fn((url, opts = {}) => {
    const path = String(url).split("/api")[1];
    const method = opts.method || "GET";
    calls.push({ path, method, body: opts.body ? JSON.parse(opts.body) : undefined });
    const fail = failTransfer && path.endsWith("/transfers");
    return Promise.resolve({ ok: !fail, status: fail ? 500 : 200, json: () => Promise.resolve(fail ? { error: "Lỗi mạng" } : LOCATIONS) });
  });
});
afterEach(() => { delete global.fetch; });
const show = () => render(<><ToastContainer /><LocationModal warehouse={{ WarehouseID: "W1", WarehouseName: "Kho 1" }} onClose={() => {}} /></>);
const transfers = () => calls.filter(c => c.method === "POST" && c.path === "/warehouses/W1/transfers");

const fill = async (quantity) => {
  userEvent.selectOptions(await screen.findByLabelText("Từ vị trí"), "DEFAULT");
  userEvent.selectOptions(screen.getByLabelText("Sản phẩm"), "P1");
  userEvent.selectOptions(screen.getByLabelText("Đến vị trí"), "A-01");
  userEvent.type(screen.getByLabelText("Số lượng chuyển"), quantity);
};

test("không cho chuyển quá số đang có ở vị trí nguồn, vị trí tắt không làm đích", async () => {
  show();
  await fill("7");
  expect(screen.getByRole("button", { name: "Chuyển" })).toBeDisabled();
  expect([...screen.getByLabelText("Đến vị trí").options].map(o => o.value)).toEqual(["", "A-01"]);
});

test("gửi lại sau lỗi giữ nguyên RequestKey", async () => {
  show();
  await fill("4");
  failTransfer = true;
  userEvent.click(screen.getByRole("button", { name: "Chuyển" }));
  await screen.findByRole("alert");
  failTransfer = false;
  userEvent.click(screen.getByRole("button", { name: "Chuyển" }));
  await waitFor(() => expect(transfers()).toHaveLength(2));
  const [a, b] = transfers().map(c => c.body);
  expect(a).toMatchObject({ ProductID: "P1", FromLocation: "DEFAULT", ToLocation: "A-01", Quantity: 4 });
  expect(a.RequestKey).toBeTruthy();
  expect(b.RequestKey).toBe(a.RequestKey);
});
