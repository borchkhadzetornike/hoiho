import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api-client";

const replace = vi.fn();
const refresh = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace, refresh, push: vi.fn(), back: vi.fn(), forward: vi.fn() }),
}));

const createCluster = vi.fn();
const updateCluster = vi.fn();

vi.mock("@/lib/api-client", async () => {
  const actual =
    await vi.importActual<typeof import("@/lib/api-client")>("@/lib/api-client");
  return {
    ...actual,
    createCluster: (...args: Parameters<typeof actual.createCluster>) =>
      createCluster(...args),
    updateCluster: (...args: Parameters<typeof actual.updateCluster>) =>
      updateCluster(...args),
  };
});

import { ClusterForm } from "./ClusterForm";

describe("ClusterForm — create", () => {
  beforeEach(() => {
    replace.mockReset();
    refresh.mockReset();
    createCluster.mockReset();
    updateCluster.mockReset();
  });

  it("requires name, URL, user, password on submit", async () => {
    const user = userEvent.setup();
    render(<ClusterForm />);
    await user.click(screen.getByRole("button", { name: /create cluster/i }));

    expect(await screen.findByText(/name is required/i)).toBeInTheDocument();
    expect(screen.getByText(/url is required/i)).toBeInTheDocument();
    expect(screen.getByText(/read user is required/i)).toBeInTheDocument();
    expect(screen.getByText(/password is required/i)).toBeInTheDocument();
    expect(createCluster).not.toHaveBeenCalled();
  });

  it("rejects URLs that don't start with http(s)", async () => {
    const user = userEvent.setup();
    render(<ClusterForm />);
    await user.type(screen.getByLabelText(/name/i), "prod-eu");
    await user.type(screen.getByLabelText(/^read url/i), "clickhouse:8123");
    await user.type(screen.getByLabelText(/read user/i), "hoiho_ro");
    await user.type(screen.getByLabelText(/^read password/i), "secret-1234");

    await user.click(screen.getByRole("button", { name: /create cluster/i }));

    expect(await screen.findByText(/http:\/\/ or https:\/\//i)).toBeInTheDocument();
    expect(createCluster).not.toHaveBeenCalled();
  });

  it("submits a happy-path create and routes to /clusters", async () => {
    createCluster.mockResolvedValueOnce({
      id: "c1",
      name: "prod-eu",
      tier: "prod",
      ro_url: "http://ch:8123",
      ro_user: "hoiho_ro",
      notes: null,
      is_active: true,
      created_by: "u1",
      created_at: "2026-04-23T00:00:00Z",
      updated_at: "2026-04-23T00:00:00Z",
    });
    const user = userEvent.setup();
    render(<ClusterForm />);

    await user.type(screen.getByLabelText(/name/i), "prod-eu");
    await user.selectOptions(screen.getByLabelText(/tier/i), "prod");
    await user.type(screen.getByLabelText(/^read url/i), "http://ch:8123");
    await user.type(screen.getByLabelText(/read user/i), "hoiho_ro");
    await user.type(screen.getByLabelText(/^read password/i), "ro-secret-1234");
    await user.click(screen.getByRole("button", { name: /create cluster/i }));

    await waitFor(() => {
      expect(createCluster).toHaveBeenCalledTimes(1);
    });
    expect(createCluster).toHaveBeenCalledWith({
      name: "prod-eu",
      tier: "prod",
      ro_url: "http://ch:8123",
      ro_user: "hoiho_ro",
      ro_password: "ro-secret-1234",
      notes: null,
    });
    expect(replace).toHaveBeenCalledWith("/clusters");
  });

  it("surfaces CLUSTER_NAME_TAKEN as a clear message", async () => {
    createCluster.mockRejectedValueOnce(
      new ApiError(409, "CLUSTER_NAME_TAKEN", "A cluster with that name already exists."),
    );
    const user = userEvent.setup();
    render(<ClusterForm />);

    await user.type(screen.getByLabelText(/name/i), "dup");
    await user.type(screen.getByLabelText(/^read url/i), "http://ch:8123");
    await user.type(screen.getByLabelText(/read user/i), "hoiho_ro");
    await user.type(screen.getByLabelText(/^read password/i), "ro-secret-1234");
    await user.click(screen.getByRole("button", { name: /create cluster/i }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/already exists/i);
    expect(replace).not.toHaveBeenCalled();
  });
});

describe("ClusterForm — edit", () => {
  beforeEach(() => {
    replace.mockReset();
    refresh.mockReset();
    createCluster.mockReset();
    updateCluster.mockReset();
  });

  const existing = {
    id: "c1",
    name: "prod-eu",
    tier: "prod",
    ro_url: "http://ch:8123",
    ro_user: "hoiho_ro",
    notes: "EU region",
    is_active: true,
    created_by: "u1",
    created_at: "2026-04-23T00:00:00Z",
    updated_at: "2026-04-23T00:00:00Z",
  };

  it("does not require ro_password on edit (omit = keep existing)", async () => {
    updateCluster.mockResolvedValueOnce(existing);
    const user = userEvent.setup();
    render(<ClusterForm initial={existing} />);

    await user.click(screen.getByRole("button", { name: /save changes/i }));

    await waitFor(() => {
      expect(updateCluster).toHaveBeenCalledTimes(1);
    });
    const call = updateCluster.mock.calls[0]!;
    const [id, payload] = call;
    expect(id).toBe("c1");
    // ro_password omitted because the user didn't type a new one.
    expect(payload).not.toHaveProperty("ro_password");
  });

  it("includes ro_password when the user types one", async () => {
    updateCluster.mockResolvedValueOnce(existing);
    const user = userEvent.setup();
    render(<ClusterForm initial={existing} />);

    await user.type(
      screen.getByLabelText(/new read password/i),
      "rotated-1234567890",
    );
    await user.click(screen.getByRole("button", { name: /save changes/i }));

    await waitFor(() => {
      expect(updateCluster).toHaveBeenCalledTimes(1);
    });
    const call = updateCluster.mock.calls[0]!;
    const [, payload] = call;
    expect(payload).toMatchObject({ ro_password: "rotated-1234567890" });
  });
});
