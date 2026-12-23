import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ToastContainer, ConfirmHost } from "./components/ui";
import { Approvals } from "./components/approvals/Approvals";
import { navForRole } from "./auth/auth";

const item = (over) => ({
  ApprovalID: 1, DocType: "PR", DocumentID: "PR-1", Amount: 3000, Status: "Pending", CreatedBy: "admin", StepNo: 1,
  StepName: "Trưởng mua hàng", StepCount: 2, Approvers: ["boss"], CanDecide: true, WaitingHours: 30, Overdue: true,
  ResubmitLines: [], ...over,
});
const DATA = {
  "/approvals": { Pending: [item(), item({ ApprovalID: 2, DocumentID: "PO-2", DocType: "PO", CanDecide: false, Overdue: false })],
    Recent: [item({ ApprovalID: 3, DocumentID: "PR-3", Status: "Returned", CanDecide: false, Overdue: false,
      WaitingHours: null, ResubmitLines: [{ LineNo: 1, ProductID: "P1", Quantity: 8 }] })] },
  "/workflows": { Users: ["admin", "boss"], Workflows: [{ DocType: "PR", Active: false, Version: null, Steps: [] },
    { DocType: "PO", Active: false, Version: null, Steps: [] }] },
  "/delegations": { Users: ["admin", "boss"], Delegations: [] },
};
let calls;
beforeEach(() => {
  calls = [];
  global.fetch = jest.fn((url, opts = {}) => {
    const path = String(url).split("/api")[1];
    calls.push({ path, method: opts.method || "GET", body: opts.body ? JSON.parse(opts.body) : undefined });
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(opts.method === "POST" ? {} : DATA[path]) });
  });
});
afterEach(() => { delete global.fetch; });
const posts = () => calls.filter(c => c.method === "POST");
const open = () => render(<><ToastContainer /><ConfirmHost /><Approvals /></>);

test("chỉ admin thấy trang phê duyệt", () => {
  const has = role => navForRole(role).some(n => n.id === "approvals");
  expect([has("admin"), has("org_manager"), has("customer"), has("supplier")]).toEqual([true, false, false, false]);
});

test("chỉ chứng từ mình được duyệt mới có nút; từ chối bắt buộc ghi chú; gửi đúng bước", async () => {
  open();
  expect(await screen.findByText("Quá hạn duyệt")).toBeInTheDocument();
  expect(screen.getAllByRole("button", { name: "Duyệt" })).toHaveLength(1);
  expect(screen.getByRole("button", { name: "Từ chối" })).toBeDisabled();
  await userEvent.click(screen.getByRole("button", { name: "Duyệt" }));
  await waitFor(() => expect(posts()).toHaveLength(1));
  expect(posts()[0]).toMatchObject({ path: "/approvals/1/decision", body: { Decision: "Approve", StepNo: 1 } });
});

test("yêu cầu bị trả lại được sửa số lượng rồi trình lại", async () => {
  open();
  const box = await screen.findByLabelText("Số lượng P1");
  await userEvent.clear(box);
  await userEvent.type(box, "3");
  await userEvent.click(screen.getByRole("button", { name: "Sửa và trình lại" }));
  await waitFor(() => expect(posts()).toHaveLength(1));
  expect(posts()[0]).toMatchObject({ path: "/purchase-requisitions/PR-3/resubmit", body: { Items: [{ LineNo: 1, Quantity: 3 }] } });
});

test("trình lại xong thì ô sửa biến mất", async () => {
  open();
  await screen.findByRole("button", { name: "Sửa và trình lại" });
  const before = DATA["/approvals"];
  DATA["/approvals"] = { ...before, Recent: [{ ...before.Recent[0], ResubmitLines: [] }] };
  await userEvent.click(screen.getByRole("button", { name: "Sửa và trình lại" }));
  await waitFor(() => expect(screen.queryByRole("button", { name: "Sửa và trình lại" })).not.toBeInTheDocument());
  DATA["/approvals"] = before;
});

test("bật quy trình gửi đúng danh sách người duyệt, bước đầu luôn từ 0", async () => {
  open();
  await userEvent.click((await screen.findAllByRole("button", { name: "Thêm bước" }))[0]);
  const publish = screen.getAllByRole("button", { name: "Bật quy trình này" })[0];
  expect(publish).toBeDisabled();
  await userEvent.type(screen.getByLabelText("PR tên bước 1"), "Duyệt mua");
  await userEvent.click(screen.getByRole("checkbox", { name: "boss" }));
  await userEvent.click(publish);
  await waitFor(() => expect(posts()).toHaveLength(1));
  expect(posts()[0].body).toEqual({ DocType: "PR", Steps: [{ Name: "Duyệt mua", MinAmount: 0, DueHours: 24, Approvers: ["boss"] }] });
});
