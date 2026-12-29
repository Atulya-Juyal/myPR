import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BackendStatusBadge } from "@/components/BackendStatusBadge";

describe("BackendStatusBadge", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows Engine ready when /api/health returns 200", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          status: "ok",
          service: "pr-lens-backend",
          version: "0.1.0",
          environment: "test",
        }),
      }),
    );

    render(<BackendStatusBadge />);
    await waitFor(() => {
      expect(screen.getByText("Engine ready")).toBeInTheDocument();
    });
  });

  it("shows Backend offline when /api/health fails", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("network down")));

    render(<BackendStatusBadge />);
    await waitFor(() => {
      expect(screen.getByText("Backend offline")).toBeInTheDocument();
    });
  });
});
