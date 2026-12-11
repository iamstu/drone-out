import { describe, expect, it } from "vitest";
import { evaluateGustMph } from "./flyability";

describe("evaluateGustMph", () => {
  it("classifies Mini drone gust limits", () => {
    expect(evaluateGustMph(11.9, "mini")).toBe("good");
    expect(evaluateGustMph(12, "mini")).toBe("marginal");
    expect(evaluateGustMph(18, "mini")).toBe("marginal");
    expect(evaluateGustMph(18.1, "mini")).toBe("nofly");
  });

  it("classifies Standard drone gust limits", () => {
    expect(evaluateGustMph(17.5, "standard")).toBe("good");
    expect(evaluateGustMph(20, "standard")).toBe("marginal");
    expect(evaluateGustMph(26, "standard")).toBe("nofly");
  });
});
