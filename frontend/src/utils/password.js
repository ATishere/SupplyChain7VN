// Khớp validate_new_password (backend/core_utils.py): tối thiểu 10 ký tự, tối đa 72 byte (bcrypt).
export const MIN_PASSWORD_LENGTH = 10;
export const MAX_PASSWORD_BYTES = 72;
export const PASSWORD_HINT = `tối thiểu ${MIN_PASSWORD_LENGTH} ký tự, tối đa ${MAX_PASSWORD_BYTES} byte`;

const utf8Bytes = (s) => unescape(encodeURIComponent(s)).length;

export const passwordError = (pw = "") => {
  if (pw.length < MIN_PASSWORD_LENGTH) return `Mật khẩu phải có ít nhất ${MIN_PASSWORD_LENGTH} ký tự`;
  if (utf8Bytes(pw) > MAX_PASSWORD_BYTES) return `Mật khẩu tối đa ${MAX_PASSWORD_BYTES} byte (tiếng Việt có dấu tốn 2-3 byte/ký tự)`;
  return null;
};
