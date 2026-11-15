# ⚠️ CẢNH BÁO BẢO MẬT

**CẢNH BÁO:** File `.env` cũ đã từng bị push lên Git, chứa mật khẩu DB Aiven và JWT Key. Cần đổi mật khẩu trên Aiven Console và đổi `JWT_SECRET_KEY` trong file `.env` mới. Chạy lệnh `git rm --cached .env` để ngắt theo dõi.

## Hành động bắt buộc

1. **Đổi mật khẩu DB** trên Aiven Console (hoặc chuyển sang DB local mới).
2. **Sinh JWT key mới** và cập nhật `.env`:

   ```bash
   python -c "import secrets; print(secrets.token_hex(32))"
   ```

3. **Ngắt theo dõi `.env`** (nếu còn bị track):

   ```bash
   git rm --cached .env
   ```

4. **Xóa lịch sử Git cũ trên GitHub** — xóa/tạo lại repository rồi push lại từ đầu.

5. **Kiểm tra lại:** `git ls-files` chỉ được chứa `.env.example`, không chứa `.env`.

> Lưu ý: xóa lịch sử commit **không** làm secret hết bị lộ. Bắt buộc phải rotate mật khẩu DB và JWT key như trên.
