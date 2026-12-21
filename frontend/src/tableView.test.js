import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useTableView, SortableHeader, TablePager } from "./tableView";

// qty = (i*7)%30 là hoán vị của 0..29 (7 nguyên tố cùng nhau với 30) nên có min 0, max 29
const makeRows = (n = 30) => Array.from({ length: n }, (_, i) => ({
  id: `R${String(i + 1).padStart(2, "0")}`,
  qty: (i * 7) % 30,
  name: i % 5 === 0 ? "" : `Ten ${i}`,
}));

const Demo = ({ data }) => {
  const tv = useTableView(data, { id: r => r.id, qty: r => r.qty, name: r => r.name }, null, 10);
  return (
    <div>
      <table>
        <SortableHeader view={tv} cols={[{ label: "Mã", sort: "id" }, { label: "SL", sort: "qty" }, { label: "Tên", sort: "name" }, "Thao tác"]} />
        <tbody>
          {tv.rows.map(r => (
            <tr key={r.id}><td>{r.id}</td><td>{r.qty}</td><td>{r.name}</td><td /></tr>
          ))}
        </tbody>
      </table>
      <TablePager view={tv} />
    </div>
  );
};

const bodyRows = () => within(document.querySelector("tbody")).getAllByRole("row");
const cell = (row, i) => within(row).getAllByRole("cell")[i].textContent;

test("hiển thị 10 dòng đầu và chuyển trang được", () => {
  render(<Demo data={makeRows()} />);
  expect(bodyRows()).toHaveLength(10);
  expect(screen.getByText("Hiển thị 1–10 / 30")).toBeInTheDocument();
  expect(screen.getByText("Trang 1 / 3")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Trang trước" })).toBeDisabled();

  userEvent.click(screen.getByRole("button", { name: "Trang sau" }));
  expect(cell(bodyRows()[0], 0)).toBe("R11");
  expect(screen.getByText("Hiển thị 11–20 / 30")).toBeInTheDocument();

  userEvent.click(screen.getByRole("button", { name: "Trang sau" }));
  expect(screen.getByRole("button", { name: "Trang sau" })).toBeDisabled();
});

test("bấm tiêu đề cột: tăng dần, giảm dần, rồi trả về thứ tự gốc", () => {
  render(<Demo data={makeRows()} />);
  const th = screen.getByRole("columnheader", { name: /SL/ });
  expect(th).toHaveAttribute("aria-sort", "none");

  userEvent.click(within(th).getByRole("button"));
  expect(th).toHaveAttribute("aria-sort", "ascending");
  expect(cell(bodyRows()[0], 1)).toBe("0");

  userEvent.click(within(th).getByRole("button"));
  expect(th).toHaveAttribute("aria-sort", "descending");
  expect(cell(bodyRows()[0], 1)).toBe("29");

  userEvent.click(within(th).getByRole("button"));
  expect(th).toHaveAttribute("aria-sort", "none");
  expect(cell(bodyRows()[0], 0)).toBe("R01");
});

test("ô trống luôn nằm cuối dù sắp xếp chiều nào", () => {
  render(<Demo data={makeRows()} />);
  const btn = within(screen.getByRole("columnheader", { name: /Tên/ })).getByRole("button");
  for (let pass = 0; pass < 2; pass++) {
    userEvent.click(btn);
    const names = bodyRows().map(r => cell(r, 2));
    expect(names.every(n => n !== "")).toBe(true);   // 24 dòng có tên > 10 dòng của trang 1
  }
});

test("sắp xếp tự nhiên theo số trong chuỗi (Ten 9 < Ten 10)", () => {
  const data = [{ id: "a", qty: 1, name: "Ten 10" }, { id: "b", qty: 2, name: "Ten 9" }, { id: "c", qty: 3, name: "Ten 100" }];
  render(<Demo data={data} />);
  userEvent.click(within(screen.getByRole("columnheader", { name: /Tên/ })).getByRole("button"));
  expect(bodyRows().map(r => cell(r, 2))).toEqual(["Ten 9", "Ten 10", "Ten 100"]);
});

test("đổi số dòng mỗi trang về trang đầu", () => {
  render(<Demo data={makeRows()} />);
  userEvent.click(screen.getByRole("button", { name: "Trang sau" }));
  userEvent.selectOptions(screen.getByLabelText(/Số dòng/), "25");
  expect(bodyRows()).toHaveLength(25);
  expect(screen.getByText("Hiển thị 1–25 / 30")).toBeInTheDocument();
});

test("ít dòng thì chỉ hiện số lượng, không hiện nút phân trang", () => {
  render(<Demo data={makeRows(5)} />);
  expect(screen.getByText("Hiển thị 1–5 / 5")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Trang sau" })).toBeNull();
});

test("không có dữ liệu thì không vẽ thanh phân trang", () => {
  render(<Demo data={[]} />);
  expect(screen.queryByText(/Hiển thị/)).toBeNull();
});
