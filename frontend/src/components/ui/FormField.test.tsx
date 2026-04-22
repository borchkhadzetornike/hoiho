import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { FormField } from "./FormField";
import { Input } from "./Input";

describe("FormField", () => {
  it("wires label to control via htmlFor/id", () => {
    render(
      <FormField label="Email">
        {(p) => <Input {...p} type="email" />}
      </FormField>,
    );
    const input = screen.getByLabelText(/email/i);
    expect(input).toBeInTheDocument();
    expect(input.tagName).toBe("INPUT");
  });

  it("shows error, marks the input invalid, and announces via role=alert", () => {
    render(
      <FormField label="Password" error="At least 12 characters.">
        {(p) => <Input {...p} type="password" />}
      </FormField>,
    );
    const input = screen.getByLabelText(/password/i);
    expect(input).toHaveAttribute("aria-invalid", "true");
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent(/at least 12 characters/i);
    expect(input.getAttribute("aria-describedby")).toBe(alert.id);
  });

  it("shows a muted hint when there is no error", () => {
    render(
      <FormField label="Email" hint="Your work address.">
        {(p) => <Input {...p} type="email" />}
      </FormField>,
    );
    expect(screen.getByText(/your work address/i)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByLabelText(/email/i)).not.toHaveAttribute("aria-invalid");
  });
});
