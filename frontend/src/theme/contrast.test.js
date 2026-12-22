import fs from "fs";
import path from "path";

const parseHex = (hex) => {
  const clean = hex.replace("#", "").trim();
  const full = clean.length === 3 ? clean.split("").map((c) => c + c).join("") : clean;
  const n = parseInt(full, 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
};

const luminance = ([r, g, b]) => {
  const [rs, gs, bs] = [r, g, b].map((v) => {
    const s = v / 255;
    return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
  });
  return 0.2126 * rs + 0.7152 * gs + 0.0722 * bs;
};

const contrastRatio = (fgHex, bgHex) => {
  const l1 = luminance(parseHex(fgHex));
  const l2 = luminance(parseHex(bgHex));
  const [bright, dark] = l1 >= l2 ? [l1, l2] : [l2, l1];
  return (bright + 0.05) / (dark + 0.05);
};

const extractVars = (block) => {
  const vars = {};
  const re = /(--[a-z0-9-]+)\s*:\s*([^;]+);/gi;
  let m;
  while ((m = re.exec(block)) !== null) vars[m[1]] = m[2].trim();
  return vars;
};

test("WCAG 2.2 AA: mọi cặp màu chữ/nền và viền input ở Light & Dark mode đạt chuẩn tương phản", () => {
  const css = fs.readFileSync(path.join(__dirname, "tokens.css"), "utf8");
  const rootMatch = css.match(/:root\s*\{([\s\S]*?)\n\}/);
  const darkMatch = css.match(/\[data-theme="dark"\]\s*\{([\s\S]*?)\n\}/);
  expect(rootMatch).not.toBeNull();
  expect(darkMatch).not.toBeNull();

  const light = extractVars(rootMatch[1]);
  const dark = extractVars(darkMatch[1]);

  const checkTheme = (name, t) => {
    const textPairs = [
      ["--text on --surface", t["--text"], t["--surface"]],
      ["--text on --bg", t["--text"], t["--bg"]],
      ["--text-secondary on --surface", t["--text-secondary"], t["--surface"]],
      ["--text-muted on --surface", t["--text-muted"], t["--surface"]],
      ["--text-muted on --bg", t["--text-muted"], t["--bg"]],
      ["--primary-fg on --primary", t["--primary-fg"], t["--primary"]],
      ["--primary-fg on --primary-hover", t["--primary-fg"], t["--primary-hover"]],
      ["--primary-soft-text on --primary-soft", t["--primary-soft-text"], t["--primary-soft"]],
      ["status-success", t["--status-success-fg"], t["--status-success-bg"]],
      ["status-warning", t["--status-warning-fg"], t["--status-warning-bg"]],
      ["status-info", t["--status-info-fg"], t["--status-info-bg"]],
      ["status-danger", t["--status-danger-fg"], t["--status-danger-bg"]],
      ["status-neutral", t["--status-neutral-fg"], t["--status-neutral-bg"]],
    ];

    for (const [label, fg, bg] of textPairs) {
      const ratio = contrastRatio(fg, bg);
      expect({ theme: name, label, ratio: Number(ratio.toFixed(2)) }).toEqual(
        expect.objectContaining({ ratio: expect.any(Number) })
      );
      expect(ratio).toBeGreaterThanOrEqual(4.5);
    }

    // WCAG 1.4.11 Non-text contrast (>= 3.0) cho viền ô nhập trên nền surface
    const borderRatio = contrastRatio(t["--border-input"], t["--surface"]);
    expect(borderRatio).toBeGreaterThanOrEqual(3.0);
  };

  checkTheme("light", light);
  checkTheme("dark", dark);
});
