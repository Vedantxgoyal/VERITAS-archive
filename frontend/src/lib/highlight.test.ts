import { describe, expect, it } from "vitest";
import { citation, extractionMethod } from "./citation";
import { findAll, segments } from "./highlight";

// two characters outside the basic plane (2 UTF-16 units each), an accent and a dash before the words
const TEXT = "\u{1F4C8}\u{1D54D} résumé — Debt rose; debt fell. (a+b)";
const chars = Array.from(TEXT);
const at = (span: [number, number]) => chars.slice(...span).join("");

describe("findAll", () => {
  it("returns code point positions after characters that take two UTF-16 units", () => {
    const hits = findAll(TEXT, "debt");
    expect(hits.map(at)).toEqual(["Debt", "debt"]);
    expect(hits[0][0]).toBe(chars.indexOf("D"));
    expect(hits[0][0]).toBe(TEXT.indexOf("Debt") - 2);
  });

  it("matches symbols literally, ignores case with accents, and finds nothing for blank input", () => {
    expect(findAll(TEXT, "(a+b)").map(at)).toEqual(["(a+b)"]);
    expect(findAll(TEXT, "RÉSUMÉ").map(at)).toEqual(["résumé"]);
    expect(findAll(TEXT, "\u{1F4C8}").map(at)).toEqual(["\u{1F4C8}"]);
    expect(findAll(TEXT, "  ")).toEqual([]);
    expect(findAll(TEXT, "equity")).toEqual([]);
    expect(findAll("aaaa", "a", 3)).toHaveLength(3);
  });
});

describe("segments", () => {
  it("rebuilds the slice exactly and lists every kind covering each piece", () => {
    const [first] = findAll(TEXT, "debt rose");
    const parts = segments(chars, 2, chars.length, [
      { start: first[0], end: first[1], kind: "search" },
      { start: first[0], end: first[0] + 4, kind: "term" },
      { start: 0, end: 1, kind: "weight" }, // outside the slice
    ]);
    expect(parts.map((p) => p.text).join("")).toBe(chars.slice(2).join(""));
    expect(parts.filter((p) => p.kinds.length).map((p) => [p.text, p.kinds])).toEqual([
      ["Debt", ["search", "term"]],
      [" rose", ["search"]],
    ]);
  });

  it("clips a mark that starts before or ends after the slice", () => {
    const parts = segments(Array.from("abcdef"), 2, 4, [{ start: 0, end: 6, kind: "weight" }]);
    expect(parts).toEqual([{ start: 2, text: "cd", kinds: ["weight"] }]);
  });
});

describe("citation", () => {
  const source = { company: "Alpha Inc.", description: "Real historical filing from the research dataset.", fiscal_year: 2014, filing: { cik: 7, filename: "7_2014.htm", section: "Item 7" }, text_characters: 10, text_sha256: "abc" };

  it("names the company, year, file, position and text fingerprint", () => {
    expect(citation(source, 3, 9)).toBe("Alpha Inc., FY2014, MD&A (Item 7) text, file 7_2014.htm (CIK 7), characters 3-9 of the analysed text, text SHA-256 abc.");
    expect(citation(source, 3, 9, "Exact words")).toContain('"Exact words"\n\nAlpha Inc.');
  });

  it("does not claim a file or a year that is not known", () => {
    const typed = { ...source, company: "Unnamed company", description: "Entered or edited by the user; not verified against any filing.", fiscal_year: null, filing: null };
    expect(citation(typed, 0, 1)).toContain("fiscal year unknown, MD&A (Item 7) text, no source file");
    expect(extractionMethod(typed)).toMatch(/not checked against any filing/);
    expect(extractionMethod(source)).toMatch(/EDGAR-CORPUS/);
  });
});
