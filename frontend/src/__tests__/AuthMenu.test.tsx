import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AuthMenu } from "@/components/AuthMenu";
import { AuthProvider } from "@/components/AuthProvider";

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
}));

describe("AuthMenu", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("stays hidden when auth is disabled on backend", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          enabled: false,
          authenticated: false,
          user: null,
          csrf_token: null,
          app_install_url: null,
        }),
      }),
    );

    const { container } = render(
      <AuthProvider>
        <AuthMenu />
      </AuthProvider>,
    );
    await waitFor(() => {
      expect(container.firstChild).toBeNull();
    });
  });

  it("renders Sign in link when auth is enabled and signed out", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          enabled: true,
          authenticated: false,
          user: null,
          csrf_token: null,
          app_install_url: "https://github.com/apps/mypr/installations/new",
        }),
      }),
    );

    render(
      <AuthProvider>
        <AuthMenu />
      </AuthProvider>,
    );
    await waitFor(() => {
      expect(screen.getByRole("link", { name: /Sign in/i })).toHaveAttribute(
        "href",
        expect.stringContaining("/api/auth/github/login"),
      );
    });
  });

  it("shows signed-in menu and opens My repos & PRs drawer", async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes("/api/auth/status")) {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            enabled: true,
            authenticated: true,
            user: {
              id: 1,
              github_user_id: 42,
              login: "octo",
              name: "Octo",
              avatar_url: null,
            },
            csrf_token: "csrf-abc",
            app_install_url: "https://github.com/apps/mypr/installations/new",
          }),
        });
      }
      if (url.includes("/pulls")) {
        return Promise.resolve({
          ok: true,
          json: async () => ({ repo: "octo/private-app", pulls: [] }),
        });
      }
      return Promise.resolve({
        ok: true,
        json: async () => ({
          repos: [
            {
              id: 10,
              full_name: "octo/private-app",
              owner: "octo",
              name: "private-app",
              private: true,
              description: "Private test repo",
              default_branch: "main",
              html_url: "https://github.com/octo/private-app",
              updated_at: null,
              open_issues_count: 1,
            },
          ],
          installations_connected: 1,
          app_install_url: "https://github.com/apps/mypr/installations/new",
        }),
      });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <AuthProvider>
        <AuthMenu />
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText("@octo")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /@octo/i }));
    fireEvent.click(screen.getByRole("menuitem", { name: /My repos & PRs/i }));

    await waitFor(() => {
      expect(screen.getByText("Your GitHub repositories")).toBeInTheDocument();
      expect(screen.getByText("octo/private-app")).toBeInTheDocument();
    });
  });
});
