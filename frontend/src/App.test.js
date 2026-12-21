import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router-dom";
import App from "./App";

const b64 = (o) => Buffer.from(JSON.stringify(o)).toString("base64")
  .replace(/=+$/, "").replace(/\+/g, "-").replace(/\//g, "_");
const fakeJwt = (claims) => `${b64({ alg: "none" })}.${b64(claims)}.sig`;

const Probe = () => <div data-testid="path">{useLocation().pathname}</div>;

const renderAt = (path) => render(
  <MemoryRouter initialEntries={[path]}>
    <App />
    <Probe />
  </MemoryRouter>
);

beforeEach(() => {
  localStorage.clear();
  localStorage.setItem("token", fakeJwt({
    sub: "admin", username: "admin", role: "admin", exp: Math.floor(Date.now() / 1000) + 3600,
  }));
  global.fetch = jest.fn((url) => Promise.resolve({
    ok: true,
    status: 200,
    json: () => Promise.resolve(String(url).includes("/auth/me") ? { Role: "admin", FullName: "Admin" } : []),
  }));
});

afterEach(() => { delete global.fetch; });

test("mở thẳng một URL thì hiển thị đúng trang và đánh dấu mục menu đang chọn", async () => {
  renderAt("/suppliers");
  const link = await screen.findByRole("link", { name: /Nhà cung cấp/ });
  expect(link).toHaveAttribute("aria-current", "page");
  expect(screen.getByRole("link", { name: /Đơn hàng/ })).not.toHaveAttribute("aria-current");
  expect(screen.getByTestId("path")).toHaveTextContent("/suppliers");
});

test("bấm menu đổi URL và đổi trang, không tải lại", async () => {
  renderAt("/suppliers");
  await screen.findByRole("link", { name: /Nhà cung cấp/ });

  userEvent.click(screen.getByRole("link", { name: /Đơn hàng/ }));

  await waitFor(() => expect(screen.getByTestId("path")).toHaveTextContent("/orders"));
  expect(screen.getByRole("link", { name: /Đơn hàng/ })).toHaveAttribute("aria-current", "page");
  expect(screen.getByRole("link", { name: /Nhà cung cấp/ })).not.toHaveAttribute("aria-current");
});

test("vai trò không có quyền vào trang đó bị chuyển về trang chủ của vai trò", async () => {
  localStorage.setItem("token", fakeJwt({
    sub: "mgr", username: "mgr", role: "org_manager", organization_id: "ORG1",
    exp: Math.floor(Date.now() / 1000) + 3600,
  }));
  global.fetch = jest.fn((url) => Promise.resolve({
    ok: true, status: 200,
    json: () => Promise.resolve(String(url).includes("/auth/me") ? { Role: "org_manager" } : []),
  }));
  renderAt("/suppliers");   // trang của admin
  await waitFor(() => expect(screen.getByTestId("path")).toHaveTextContent("/orgDashboard"));
});

test("menu admin được nhóm theo nghiệp vụ", async () => {
  renderAt("/suppliers");
  await screen.findByRole("link", { name: /Nhà cung cấp/ });
  ["DANH MỤC", "MUA HÀNG", "BÁN HÀNG", "KHO"].forEach(g => expect(screen.getByText(g)).toBeInTheDocument());
  expect(screen.queryByText("ĐIỀU HƯỚNG")).toBeNull();
});

test("nút ☰ mở/đóng menu trên màn hình nhỏ và menu tự đóng khi chuyển trang", async () => {
  renderAt("/suppliers");
  await screen.findByRole("link", { name: /Nhà cung cấp/ });
  const sidebar = document.getElementById("app-sidebar");
  expect(sidebar).not.toHaveClass("open");

  const toggle = screen.getByRole("button", { name: "Mở menu", hidden: true })   // jsdom không đánh giá @media nên nút ☰ bị coi là ẩn;
  expect(toggle).toHaveAttribute("aria-expanded", "false");
  userEvent.click(toggle);
  expect(sidebar).toHaveClass("open");
  expect(screen.getByRole("button", { name: "Đóng menu", hidden: true })).toHaveAttribute("aria-expanded", "true");

  userEvent.click(screen.getByRole("link", { name: /Đơn hàng/ }));
  await waitFor(() => expect(sidebar).not.toHaveClass("open"));
});

test("nút đăng xuất và vùng nội dung chính có tên truy cập", async () => {
  renderAt("/suppliers");
  await screen.findByRole("link", { name: /Nhà cung cấp/ });
  expect(screen.getByRole("button", { name: "Đăng xuất" })).toBeInTheDocument();
  expect(screen.getByRole("main")).toBeInTheDocument();
  expect(screen.getByRole("navigation", { name: "Điều hướng chính" })).toBeInTheDocument();
});
