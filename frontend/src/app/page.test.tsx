import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import Page from "./page";

describe("home page (slice 0 placeholder)", () => {
  it("renders the hoiho slice-0 copy", () => {
    render(<Page />);
    expect(screen.getByRole("heading", { name: /hoiho/i })).toBeInTheDocument();
    expect(screen.getByText(/slice 0/i)).toBeInTheDocument();
  });
});
