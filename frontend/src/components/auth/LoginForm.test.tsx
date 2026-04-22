import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api-client";

const replace = vi.fn();
const refresh = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace, refresh, push: vi.fn(), back: vi.fn(), forward: vi.fn() }),
}));

const login = vi.fn();
const getMe = vi.fn();

vi.mock("@/lib/api-client", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api-client")>("@/lib/api-client");
  return {
    ...actual,
    login: (...args: Parameters<typeof actual.login>) => login(...args),
    getMe: (...args: Parameters<typeof actual.getMe>) => getMe(...args),
  };
});

import { LoginForm } from "./LoginForm";

describe("LoginForm", () => {
  beforeEach(() => {
    replace.mockReset();
    refresh.mockReset();
    login.mockReset();
    getMe.mockReset();
  });

  it("shows validation errors on empty submit", async () => {
    const user = userEvent.setup();
    render(<LoginForm />);

    await user.click(screen.getByRole("button", { name: /sign in/i }));

    expect(await screen.findByText(/email is required/i)).toBeInTheDocument();
    expect(screen.getByText(/password is required/i)).toBeInTheDocument();
    expect(login).not.toHaveBeenCalled();
  });

  it("rejects invalid email formatting", async () => {
    const user = userEvent.setup();
    render(<LoginForm />);

    await user.type(screen.getByLabelText(/email/i), "nope");
    await user.type(screen.getByLabelText(/password/i), "somepassword");
    await user.click(screen.getByRole("button", { name: /sign in/i }));

    expect(await screen.findByText(/valid email/i)).toBeInTheDocument();
    expect(login).not.toHaveBeenCalled();
  });

  it("redirects to /change-password when must_change_password is true", async () => {
    login.mockResolvedValueOnce({ ok: true });
    getMe.mockResolvedValueOnce({
      id: "u1",
      email: "admin@example.test",
      role: "superuser",
      is_active: true,
      must_change_password: true,
      last_login_at: null,
      created_at: "2026-04-22T00:00:00Z",
    });

    const user = userEvent.setup();
    render(<LoginForm />);

    await user.type(screen.getByLabelText(/email/i), "admin@example.test");
    await user.type(screen.getByLabelText(/password/i), "test-password-1234");
    await user.click(screen.getByRole("button", { name: /sign in/i }));

    await waitFor(() => {
      expect(replace).toHaveBeenCalledWith("/change-password");
    });
  });

  it("redirects to /me when must_change_password is false", async () => {
    login.mockResolvedValueOnce({ ok: true });
    getMe.mockResolvedValueOnce({
      id: "u1",
      email: "user@example.test",
      role: "user",
      is_active: true,
      must_change_password: false,
      last_login_at: "2026-04-20T12:00:00Z",
      created_at: "2026-04-01T00:00:00Z",
    });

    const user = userEvent.setup();
    render(<LoginForm />);

    await user.type(screen.getByLabelText(/email/i), "user@example.test");
    await user.type(screen.getByLabelText(/password/i), "correcthorsebatterystaple");
    await user.click(screen.getByRole("button", { name: /sign in/i }));

    await waitFor(() => {
      expect(replace).toHaveBeenCalledWith("/me");
    });
  });

  it("surfaces INVALID_CREDENTIALS with a human message", async () => {
    login.mockRejectedValueOnce(
      new ApiError(401, "INVALID_CREDENTIALS", "Invalid email or password."),
    );

    const user = userEvent.setup();
    render(<LoginForm />);

    await user.type(screen.getByLabelText(/email/i), "user@example.test");
    await user.type(screen.getByLabelText(/password/i), "wrongpassword");
    await user.click(screen.getByRole("button", { name: /sign in/i }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/email or password is incorrect/i);
    expect(getMe).not.toHaveBeenCalled();
    expect(replace).not.toHaveBeenCalled();
  });

  it("surfaces RATE_LIMITED with a wait-it-out message", async () => {
    login.mockRejectedValueOnce(
      new ApiError(429, "RATE_LIMITED", "Too many attempts."),
    );

    const user = userEvent.setup();
    render(<LoginForm />);

    await user.type(screen.getByLabelText(/email/i), "user@example.test");
    await user.type(screen.getByLabelText(/password/i), "correcthorsebatterystaple");
    await user.click(screen.getByRole("button", { name: /sign in/i }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/too many attempts/i);
    expect(alert).toHaveTextContent(/15 minutes/i);
  });
});
