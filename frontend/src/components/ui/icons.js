// Bộ icon nét mảnh đồng nhất (24x24, stroke currentColor) thay cho emoji ở thanh menu.
const P = {
  dashboard: "M3 3h7v9H3zM14 3h7v5h-7zM14 12h7v9h-7zM3 16h7v5H3z",
  orgDashboard: "M3 3h7v9H3zM14 3h7v5h-7zM14 12h7v9h-7zM3 16h7v5H3z",
  suppliers: "M3 21V9l6 3V9l6 3V4h6v17zM8 17h1M13 17h1M17 17h1",
  products: "M21 8l-9-5-9 5v8l9 5 9-5zM3 8l9 5 9-5M12 13v8",
  orgCatalog: "M21 8l-9-5-9 5v8l9 5 9-5zM3 8l9 5 9-5M12 13v8",
  warehouses: "M3 10l9-6 9 6v10H3zM8 20v-6h8v6",
  customers: "M16 20v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 10a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM22 20v-2a4 4 0 0 0-3-3.9M16 2.1a4 4 0 0 1 0 7.8",
  orgMembers: "M16 20v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 10a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM22 20v-2a4 4 0 0 0-3-3.9M16 2.1a4 4 0 0 1 0 7.8",
  organizations: "M4 21V4h10v17M14 9h6v12M8 8h2M8 12h2M8 16h2M2 21h20",
  orgProfile: "M4 21V4h10v17M14 9h6v12M8 8h2M8 12h2M8 16h2M2 21h20",
  procurement: "M6 2h9l5 5v15H6zM14 2v6h6M9 13h8M9 17h8",
  orgRequests: "M6 2h9l5 5v15H6zM14 2v6h6M9 13h8M9 17h8",
  purchaseOrders: "M12 3v12M7 10l5 5 5-5M4 21h16",
  supplierOrders: "M12 3v12M7 10l5 5 5-5M4 21h16",
  rfqs: "M3 5h18v14H3zM3 6l9 7 9-7",
  supplierRfqs: "M3 5h18v14H3zM3 6l9 7 9-7",
  cpr: "M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z",
  orders: "M3 3h2l2.5 12h11L21 7H6M9 20a1 1 0 1 0 0-.01M18 20a1 1 0 1 0 0-.01",
  returns: "M9 14L4 9l5-5M4 9h11a5 5 0 0 1 0 10h-3",
  inventory: "M9 3h6v3H9zM6 5H5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-1M8 12h8M8 16h5",
  stocktake: "M9 11l3 3L22 4M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11",
  receivables: "M3 7h18v12H3zM3 11h18M7 15h4",
  approvals: "M9 12l2 2 4-4M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z",
  replenishment: "M21 12a9 9 0 0 1-15 6.7L3 16M3 12a9 9 0 0 1 15-6.7L21 8M21 3v5h-5M3 21v-5h5",
  supplierStats: "M3 3v18h18M7 15l4-4 3 3 6-7",
  production: "M3 21V9l6 4V9l6 4V5h6v16z",
  ledger: "M4 19.5A2.5 2.5 0 0 1 6.5 17H20V3H6.5A2.5 2.5 0 0 0 4 5.5zM4 19.5A2.5 2.5 0 0 0 6.5 22H20v-5",
  logout: "M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9",
  user: "M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z",
  search: "M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM21 21l-4.3-4.3",
  users: "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10zM12 12a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM8 17c.6-2 2.2-3 4-3s3.4 1 4 3",
  password: "M5 11h14v10H5zM8 11V7a4 4 0 0 1 8 0v4",
  panel: "M3 4h18v16H3zM9 4v16",
};

export const Icon = ({ name, size = 18, fallback = null }) => {
  const d = P[name];
  if (!d) return fallback ? <span aria-hidden="true">{fallback}</span> : null;
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false"
      style={{ flexShrink: 0 }}>
      <path d={d} />
    </svg>
  );
};
