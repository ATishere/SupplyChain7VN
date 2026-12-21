import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { Modal, Label, GlassInput, askConfirm, ToastContainer } from "./App";

test("Label gắn với ô nhập liền sau: tìm được ô theo tên nhãn", () => {
  render(
    <div>
      <div><Label>TÊN KHÁCH</Label><GlassInput defaultValue="An" /></div>
      <div><Label>ĐỊA CHỈ</Label><GlassInput defaultValue="Hà Nội" /></div>
    </div>
  );
  expect(screen.getByLabelText("TÊN KHÁCH")).toHaveValue("An");
  expect(screen.getByLabelText("ĐỊA CHỈ")).toHaveValue("Hà Nội");
});

test("Label đặt cạnh nhau trong cùng một khối vẫn gắn đúng ô của mình", () => {
  render(<div><Label>MỘT</Label><GlassInput defaultValue="1" /><Label>HAI</Label><GlassInput defaultValue="2" /></div>);
  expect(screen.getByLabelText("MỘT")).toHaveValue("1");
  expect(screen.getByLabelText("HAI")).toHaveValue("2");
});

const Host = () => {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button onClick={() => setOpen(true)}>Mở</button>
      {open && <Modal title="Tiêu đề hộp thoại" onClose={() => setOpen(false)}><input aria-label="ô" /></Modal>}
    </>
  );
};

test("Modal là dialog có tên, nhận focus, Esc đóng và trả focus về nút đã mở", () => {
  render(<Host />);
  const opener = screen.getByRole("button", { name: "Mở" });
  userEvent.click(opener);

  const dialog = screen.getByRole("dialog", { name: "Tiêu đề hộp thoại" });
  expect(dialog).toHaveAttribute("aria-modal", "true");
  expect(dialog).toHaveFocus();

  fireEvent.keyDown(document, { key: "Escape" });
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(opener).toHaveFocus();
});

test("nút Đóng của Modal có tên truy cập", () => {
  render(<Modal title="T" onClose={() => {}}>x</Modal>);
  expect(screen.getByRole("button", { name: "Đóng" })).toBeInTheDocument();
});

test("hai hộp thoại chồng nhau: Esc chỉ đóng hộp thoại trên cùng", () => {
  const closeA = jest.fn(), closeB = jest.fn();
  render(
    <>
      <Modal title="A" onClose={closeA}>a</Modal>
      <Modal title="B" onClose={closeB}>b</Modal>
    </>
  );
  fireEvent.keyDown(document, { key: "Escape" });
  expect(closeB).toHaveBeenCalledTimes(1);
  expect(closeA).not.toHaveBeenCalled();
});

const Ask = ({ message, onResult }) => (
  <button onClick={async () => onResult(await askConfirm(message))}>Chạy</button>
);

test("askConfirm trả true khi bấm Xác nhận", async () => {
  const onResult = jest.fn();
  render(<><ToastContainer /><Ask message="Gửi đơn PO1 tới nhà cung cấp?" onResult={onResult} /></>);
  userEvent.click(screen.getByRole("button", { name: "Chạy" }));

  const dialog = await screen.findByRole("dialog", { name: "Xác nhận" });
  expect(dialog).toHaveTextContent("Gửi đơn PO1 tới nhà cung cấp?");
  const ok = screen.getByRole("button", { name: "Xác nhận" });
  expect(ok).toHaveClass("btn-primary");
  userEvent.click(ok);

  await waitFor(() => expect(onResult).toHaveBeenCalledWith(true));
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("askConfirm trả false khi bấm Esc, và nút xác nhận màu nguy hiểm với thao tác hủy", async () => {
  const onResult = jest.fn();
  render(<><ToastContainer /><Ask message="Hủy yêu cầu CPR1?" onResult={onResult} /></>);
  userEvent.click(screen.getByRole("button", { name: "Chạy" }));

  await screen.findByRole("dialog");
  expect(screen.getByRole("button", { name: "Xác nhận" })).toHaveClass("btn-danger");
  expect(screen.getByRole("button", { name: "Quay lại" })).toHaveFocus();   // mặc định focus nút an toàn

  fireEvent.keyDown(document, { key: "Escape" });
  await waitFor(() => expect(onResult).toHaveBeenCalledWith(false));
});

test("vùng thông báo là live region để trình đọc màn hình đọc toast", () => {
  render(<ToastContainer />);
  expect(screen.getByRole("status")).toHaveAttribute("aria-live", "polite");
});
