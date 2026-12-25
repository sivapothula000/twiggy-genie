import { describe, expect, it } from "vitest";
import { resolveApiBaseUrl } from "./api";


describe("API base URL configuration", () => {
  it("uses localhost fallback in development", () => {
    expect(resolveApiBaseUrl("", "development")).toBe("http://127.0.0.1:8000");
  });

  it("requires a configured URL in production", () => {
    expect(() => resolveApiBaseUrl("", "production")).toThrow("VITE_API_BASE_URL");
  });

  it("normalizes trailing slashes", () => {
    expect(resolveApiBaseUrl("https://example.test///", "production")).toBe("https://example.test");
  });
});
