import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { Button } from "./Button";

describe("Button", () => {
  it("defaults to type=button to avoid accidental form submission", () => {
    render(<Button>Click</Button>);
    expect(screen.getByRole("button", { name: /click/i })).toHaveAttribute("type", "button");
  });

  it("invokes onClick when clicked", async () => {
    const user = userEvent.setup();
    const onClick = vi.fn();
    render(<Button onClick={onClick}>Go</Button>);
    await user.click(screen.getByRole("button", { name: /go/i }));
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it("does not fire onClick when disabled", async () => {
    const user = userEvent.setup();
    const onClick = vi.fn();
    render(
      <Button onClick={onClick} disabled>
        No
      </Button>,
    );
    await user.click(screen.getByRole("button", { name: /no/i }));
    expect(onClick).not.toHaveBeenCalled();
  });

  it("applies variant-specific classes", () => {
    const { rerender } = render(<Button variant="primary">A</Button>);
    expect(screen.getByRole("button")).toHaveClass("bg-primary-container");

    rerender(<Button variant="destructive">B</Button>);
    expect(screen.getByRole("button")).toHaveClass("text-error");
  });
});
