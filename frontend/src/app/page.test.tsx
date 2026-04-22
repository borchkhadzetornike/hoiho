import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import Page from "./page";

describe("home page", () => {
  it("renders the hoiho heading", () => {
    render(<Page />);
    expect(screen.getByRole("heading", { name: /hoiho/i, level: 1 })).toBeInTheDocument();
  });

  it("links to the design system gallery", () => {
    render(<Page />);
    const link = screen.getByRole("link", { name: /open the gallery/i });
    expect(link).toHaveAttribute("href", "/design-system");
  });
});
