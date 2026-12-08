import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { hasKey, isRtl, translate, untranslated } from "./i18n";

function sourceFiles(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const p = join(dir, e.name);
    if (e.isDirectory()) return sourceFiles(p);
    return /\.tsx?$/.test(e.name) && !/\.test\./.test(e.name) ? [p] : [];
  });
}

describe("translations", () => {
  it("every English key also exists in Hebrew and Arabic", () => {
    expect(untranslated("he")).toEqual([]);
    expect(untranslated("ar")).toEqual([]);
  });

  it("every literal t(\"key\") used in the screens exists in English", () => {
    const used = new Set<string>();
    for (const f of sourceFiles(join(__dirname))) {
      for (const m of readFileSync(f, "utf8").matchAll(/\bt\("([A-Za-z0-9_]+)"/g)) used.add(m[1]);
    }
    const missing = [...used].filter((k) => !hasKey(k));
    expect(missing).toEqual([]);
  });

  it("fills in {placeholders}", () => {
    expect(translate("en", "uptimeChecks", { n: 5, d: 30 })).toBe("5 checks in the last 30 days");
    expect(translate("he", "uptimeChecks", { n: 5, d: 30 })).toContain("5");
    expect(translate("ar", "soc2Progress", { n: 3, total: 20 })).toContain("20");
  });

  it("falls back to English, then to the key", () => {
    expect(translate("he", "no_such_key_at_all")).toBe("no_such_key_at_all");
  });

  it("right-to-left only for Hebrew and Arabic", () => {
    expect([isRtl("en"), isRtl("he"), isRtl("ar")]).toEqual([false, true, true]);
  });
});
