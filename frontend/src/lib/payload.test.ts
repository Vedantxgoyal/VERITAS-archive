import { describe, expect, it } from "vitest";
import { buildRequest, hasProblems, parseItems, toDraft, validate } from "./payload";

const TEXT = "x".repeat(300);

describe("payload", () => {
  it("omits blanks and non-numbers and parses thousands separators", () => {
    expect(parseItems({ at: "1,000.5", sale: "", rect: "abc", lt: " 20 " })).toEqual({ at: 1000.5, lt: 20 });
  });

  it("only sends previous-year items when some are given", () => {
    expect(buildRequest({ at: "10" }, { at: "" }, "x").previous_year_features).toBeUndefined();
    expect(buildRequest({ at: "10" }, { at: "9" }, "x").previous_year_features).toEqual({ at: 9 });
  });

  it("sends supplied ratios only when some are given and flags bad ones", () => {
    expect(buildRequest({ at: "10" }, {}, "x").supplied_ratios).toBeUndefined();
    expect(buildRequest({ at: "10" }, {}, "x", { dch_rec: "0.2", soft_assets: "" }).supplied_ratios).toEqual({ dch_rec: 0.2 });
    expect(validate({ at: "5" }, {}, TEXT, { dch_rec: "x" }).fields["ratio.dch_rec"]).toBe("Enter a number");
  });

  it("round-trips demo items through the form", () => {
    expect(parseItems(toDraft({ at: 905.3, sale: 812.6 }))).toEqual({ at: 905.3, sale: 812.6 });
  });

  it("requires total assets and MD&A text", () => {
    const p = validate({}, {}, "");
    expect(p.fields["current.at"]).toMatch(/required/);
    expect(p.mda).toBe("Please provide MD&A text.");
    expect(validate({ at: "5" }, {}, "short").mda).toMatch(/at least 200/);
    expect(hasProblems(validate({ at: "5" }, {}, TEXT))).toBe(false);
  });

  it("flags non-numeric and non-positive inputs per field", () => {
    const p = validate({ at: "-3", rect: "abc" }, { sale: "1e" }, TEXT);
    expect(p.fields["current.at"]).toBeDefined();
    expect(p.fields["current.rect"]).toBe("Enter a number");
    expect(p.fields["previous.sale"]).toBe("Enter a number");
  });
});
