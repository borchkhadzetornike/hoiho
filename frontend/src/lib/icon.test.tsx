import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Icon } from "./icon";

describe("Icon", () => {
  it("is decorative by default (aria-hidden)", () => {
    const { container } = render(<Icon name="dns" />);
    const span = container.querySelector("span.material-symbols-outlined");
    expect(span).not.toBeNull();
    expect(span).toHaveAttribute("aria-hidden", "true");
    expect(span).toHaveTextContent("dns");
  });

  it("becomes role=img with aria-label when `label` is provided", () => {
    render(<Icon name="security" label="RBAC" />);
    const meaningful = screen.getByRole("img", { name: /rbac/i });
    expect(meaningful).toHaveTextContent("security");
    expect(meaningful).not.toHaveAttribute("aria-hidden");
  });

  it("forwards className to the span", () => {
    const { container } = render(<Icon name="dns" className="text-primary" />);
    expect(container.querySelector("span")).toHaveClass("text-primary");
  });
});
