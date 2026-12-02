import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { NAV } from "@/components/shell/nav";
import AddToCase from "@/features/evidence/AddToCase";
import CasesRoute from "@/pages/CasesRoute";

vi.mock("@/lib/publicDemo", () => ({ PUBLIC_DEMO: true }));

describe("public demo build", () => {
  it("does not offer to save investigations", () => {
    expect(NAV.flatMap((g) => g.items.map((i) => i.to))).not.toContain("/cases");
    const { container } = render(<AddToCase request={{ financial_features: { at: 1 }, mda_text: "" }} textSha="x" start={0} end={1} />);
    expect(container).toBeEmptyDOMElement();
    render(
      <MemoryRouter initialEntries={["/cases"]}>
        <CasesRoute />
      </MemoryRouter>,
    );
    expect(screen.getByText(/Saving investigations is turned off/)).toBeInTheDocument();
  });
});
