import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import ScrollArea from "./components/ui/ScrollArea";

const json = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
const openAt = (path: string) => {
  window.history.pushState({}, "", path);
  return render(<App />);
};

describe("keyboard and screen-reader access", () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.stubGlobal("fetch", vi.fn((url: string) => (url.endsWith("/health") ? json({ status: "ok", model_loaded: true }) : json({}, 404))));
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it.each([
    ["/ask/current", "Ask the filing"],
    ["/evidence/current", "Evidence explorer"],
  ])("gives %s one page title even with nothing to show", async (path, title) => {
    openAt(path);
    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent(title);
    expect(screen.getByRole("heading", { level: 2, name: "No analysis yet" })).toBeInTheDocument();
  });

  it("moves focus to the new page's content after navigation, but not on the first load", async () => {
    openAt("/ask/current");
    await screen.findByRole("heading", { level: 1 });
    expect(document.activeElement).toBe(document.body);
    fireEvent.click(screen.getByRole("link", { name: "Choose a company" }));
    expect(document.activeElement).toBe(screen.getByRole("main"));
  });

  it("makes a box reachable by keyboard only while its content does not fit", () => {
    const { unmount } = render(<ScrollArea label="Wide table">content</ScrollArea>);
    expect(screen.queryByRole("region")).not.toBeInTheDocument();
    unmount();
    vi.spyOn(HTMLElement.prototype, "scrollWidth", "get").mockReturnValue(900);
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(300);
    render(<ScrollArea label="Wide table">content</ScrollArea>);
    expect(screen.getByRole("region", { name: "Wide table" })).toHaveAttribute("tabindex", "0");
  });
});
