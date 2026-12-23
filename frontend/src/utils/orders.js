// Payload và quy tắc nghiệp vụ của đơn hàng / bản ghi sửa, khớp với backend/app.py.

const pick = (row, keys) => Object.fromEntries(
  keys.filter(k => row?.[k] !== undefined && row[k] !== null).map(k => [k, row[k]])
);

// Backend từ chối mọi trường ngoài danh sách (*_ALLOWED_UPDATE / ORDER_ALLOWED_CREATE),
// nên không được gửi nguyên dòng GET.
export const orderUpdatePayload = (form) => {
  const payload = pick(form, ["OrderDate", "Bill", "CustomerID", "ProductID", "Quantity", "VatRate", "PaymentMethod"]);
  // Không có khóa = giữ nguyên; ô để trống = xóa ngày yêu cầu (null).
  if (form.RequestedDate !== undefined) payload.RequestedDate = form.RequestedDate || null;
  return payload;
};

export const orderCreatePayload = (form) => {
  // Mã đơn do server sinh: không bao giờ gửi OrderID.
  const payload = pick(form, ["OrderDate", "Bill", "CustomerID", "ProductID", "Quantity", "VatRate", "VatAmount", "PaymentMethod"]);
  if (form.RequestedDate) payload.RequestedDate = form.RequestedDate;
  return { ...payload, Status: "Pending" };
};

export const customerUpdatePayload = (form) => ({
  CustomerName: form.CustomerName,
  ContactNumber: form.ContactNumber,
  Address: form.Address,
  TaxCode: form.TaxCode || "",
  CustomerType: form.CustomerType || "Individual",
});

export const inventoryUpdatePayload = (form) =>
  pick(form, ["ProductID", "WarehouseID", "QuantityAvailable"]);

// Thao tác admin theo trạng thái (backend: update_order_status, update_order, delete_order).
export const orderActions = (order) => {
  // Đã giao một phần thì không hủy được: đóng phần còn lại trong màn "Đợt giao".
  const shipped = Number(order.ShippedQuantity) || 0;
  if (shipped > 0 && shipped < Number(order.Quantity) && ["Accepted", "Processing"].includes(order.Status)) return ["complete"];
  switch (order.Status || "Pending") {
    case "Pending":
      // Backend chỉ sửa được đơn Pending một dòng hàng và chỉ xóa được đơn Pending.
      return ["accept", "reject", ...(Number(order.ItemCount) > 1 ? [] : ["edit"]), "delete"];
    case "Accepted":
      return ["process", "complete", "cancel"];
    case "Processing":
      return ["complete", "cancel"];
    default:
      return [];
  }
};

export const productSummary = (productName, order) => {
  const name = productName || order.ProductID || "—";
  const count = Number(order.ItemCount) || 1;
  if (count > 1) return `${name} +${count - 1} sản phẩm khác`;
  return Number(order.Quantity) > 1 ? `${name} × ${order.Quantity}` : name;
};

export const invoiceTotals = (items) => {
  const subtotal = items.reduce((a, i) => a + Number(i.LineAmount), 0);
  const vat = items.reduce((a, i) => a + Number(i.VatAmount), 0);
  return { subtotal, vat, total: subtotal + vat };
};

export const returnableQty = (item) =>
  Math.max(0, Number(item.DeliveredQuantity ?? item.Quantity) - (Number(item.ReturnedQuantity) || 0));
