# UI_REDESIGN_REPORT — ChainSync Flat Design Redesign

**File chính:** `frontend/src/App.js` (1833 dòng, UTF-8 BOM + CRLF — giữ nguyên format gốc)
**Ngày:** 2026-10-12
**Phạm vi:** Chỉ sửa CSS/style (CSS global trong `<style>` + inline styles). **Không đụng tới logic nghiệp vụ.**

---

## 1. Yêu cầu 10 điểm → Trạng thái

| # | Yêu cầu | Thực hiện | Trạng thái |
|---|---------|-----------|------------|
| 1 | Background `#F5F7FA` | `body background` → `#F5F7FA`, xóa `.mesh-bg` + 4 orb + `@keyframes float`, bỏ component `<Bg/>` và 4 chỗ render, main area `background:"#F5F7FA"` | ✅ |
| 2 | Card trắng đặc | `.glass` → `#FFFFFF`, border `#E5E7EB`, radius 12, shadow `0 1px 3px rgba(0,0,0,0.08)`, bỏ `backdrop-filter` (0 occurrence còn lại); `.card-3d` bỏ transform 3D → hover nhẹ | ✅ |
| 3 | Sidebar/Header phẳng | Sidebar: shell trắng + `border-right:#E5E7EB`, head/foot rules `#E5E7EB`, bỏ glow logo; Landing nav: `#FFFFFF` + border; Portal header: `#FFFFFF` + border, bỏ blur | ✅ |
| 4 | Nút `#DA251D` | `.btn-primary` `#DA251D`/hover `#B71C1C`/radius 8; `.btn-ghost` trắng neutral; `.btn-danger`/`.btn-teal` outline phẳng; login/portal/CTA buttons radius 8, bỏ box-shadow glow | ✅ |
| 5 | Bảng dữ liệu | `TableHeader` `#F9FAFB`/`#374151`/600/12px; cell padding `12px 16px`; row border `#F3F4F6`; hover `#FAFAFA` | ✅ |
| 6 | Text colors | `--text:#1F2937`, `--muted:#6B7280` (CSS var mới) + hàng chục inline `#1F2937`/`#6B7280`/`#9CA3AF` thay gradient-text | ✅ |
| 7 | Badge/status phẳng | StatusBadge: Accepted `#DCFCE7`/`#166534`, Pending `#FEF3C7`/`#92400E`, Rejected `#FEE2E2`/`#991B1B`, radius 6; order accept btn, filter count, chips phẳng | ✅ |
| 8 | Biểu đồ desaturated | `pieColors = ["#E0574C","#EFC03A","#F7D575","#F0A040","#B0524A"]`; low-stock `#DC2626`; qty/warn colors `#DC2626`/`#D97706`/`#16A34A`; `CartesianGrid stroke #E5E7EB`, axis tick `fill #6B7280` | ✅ |
| 9 | Nav item phẳng | chữ `#4B5563`, hover `#F3F4F6`, active `#FEF2F2` + `border-left:3px solid #DA251D` + chữ `#DA251D`, bỏ gradient avatar/arrow | ✅ |
| 10 | Không gradient nền | Xác minh: CSS body/.glass/.nav-item/sidebar không còn gradient; còn lại chỉ là logo ⬡ (giữ nguyên theo yêu cầu), skeleton shimmer neutral, và prop `gradient` dùng cho accent bar **solid** | ✅ |

---

## 2. Các nhóm thay đổi (3 script, 121 nhóm thay thế, 0 lỗi)

### Script 1 — CSS global (10 nhóm)
`:root` palette mới, `.mesh-bg`/orbs xóa, `.glass` trắng đặc, `.card-3d` phẳng, `.glass-input` flat + focus ring đỏ, `.nav-item` phẳng, `.btn-primary/.btn-ghost/.btn-danger/.btn-teal` flat, prog/spinner/skeleton neutral, recharts tooltip/grid/text, `.order-id-btn` flat, `--text`/`--muted` vars.

### Script 2 — Component styles (27 nhóm)
Accent bar card: `gradient.split(",")[0]` solid (cao 3px, radius `12px 12px 0 0`) — giữ prop `gradient` nên không sinh warning `no-unused-vars`; Label/IdBadge/Toast; PageHeader card trắng + breadcrumb 13px `#6B7280`; Skeleton; StatCard value `#1F2937`; TableHeader; Modal overlay bỏ blur; StatusBadge; invoice styles; cell padding; row borders `#F3F4F6`.

### Script 3 — Page-level JSX (84 nhóm)
- **Bỏ `<Bg/>`** (mesh/orb) + 4 chỗ render
- **Wordmark** gradient text → `color:#DA251D` (x4)
- **Sidebar** (9 nhóm): shell trắng, rules, bỏ glow/badge đỏ cũ, avatar solid `#DA251D`, logout outline, main bg `#F5F7FA`
- **Landing** (20 nhóm): nav trắng, hero badge `#FEF2F2`, h1 bỏ gradient, CTA radius 8 bỏ glow, stats grid trắng, label `#DA251D`, feat bar/icon solid, step line trung tính + step number outline, final card radius 12 + bar solid, bỏ radial overlay, demo acct `#B45309`, footer rule
- **Login** (6 nhóm): bỏ glow logo/card, card radius 12, error box `#FEF2F2`, button radius 8
- **Customer Portal** (17 nhóm): icon/avatar/header phẳng, product card border `#E5E7EB` + bỏ transform, price text `#1F2937`, nút `#DA251D`, status colors chuẩn
- **Dashboard** (10 nhóm): live dot `#DA251D`, alert boxes `#FEF2F2`/`#FFFBEB`, pie/bars desaturated, recent amount neutral
- **Charts** (6): grid `#E5E7EB`, tick `#6B7280`
- **List pages** (10): chips radius 6, avatar khách hàng solid, tồn kho/kho màu chuẩn, progress `#16A34A`/`#D97706`/`#DC2626` bỏ gradient, order chip/accept/filter/hint

---

## 3. Xác minh (Verification)

| Check | Kết quả |
|-------|---------|
| File integrity (BOM `EF BB BF` + CRLF, 1833 dòng) | ✅ giữ nguyên |
| Mojibake (`�`) trong tiếng Việt | ✅ 0 |
| `backdrop-filter` / `backdropFilter` còn lại | ✅ 0 |
| `mesh-bg` / orb / `const Bg` còn lại | ✅ 0 |
| Gradient trong CSS body/.glass/.nav-item/sidebar | ✅ 0 (chỉ còn comment + skeleton shimmer neutral) |
| `python -m py_compile backend/app.py backend/db.py` | ✅ OK |
| `npm run build` (react-scripts 5.0.1) | ✅ Compiled successfully |
| `npm start` (dev server) | ✅ `webpack compiled` |

**Warning còn lại (có sẵn từ trước, không do thay đổi này sinh ra):**
- `unicode-bom` — file vốn đã có BOM từ đầu (giữ nguyên để không đổi byte format)
- `'blank' is assigned a value but never used` (L1570, Orders) — biếnunused có sẵn, thuộc logic nghiệp vụ nên không đụng tới

---

## 4. Quyết định thiết kế đã chốt

- **Logo ⬡** giữ nguyên gradient `135deg,#DA251D,#FFCD00` (yêu cầu: logo giữ nguyên)
- **Accent bar trên card** thay gradient bằng **solid color** lấy từ `gradient.split(",")[0]` — vẫn dùng prop nên không có ESLint warning
- **Skeleton shimmer** giữ `linear-gradient(90deg,#F3F4F6…)` vì đây là hiệu ứng loading neutral, không phải trang trí nền
- Palette chart desaturated đã chọn ở mục 1-8
