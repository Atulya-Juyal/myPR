import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { PrInputBar } from "@/components/PrInputBar";

const pushMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock }),
}));

describe("PrInputBar", () => {
  beforeEach(() => {
    pushMock.mockReset();
  });

  it("shows validation error on non-GitHub URLs and does not navigate", () => {
    render(<PrInputBar />);
    fireEvent.change(screen.getByLabelText("GitHub Pull Request URL"), {
      target: { value: "https://evil.com/org/repo/pull/1" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Run Review" }));

    expect(screen.getByRole("alert")).toHaveTextContent(/github\.com/i);
    expect(pushMock).not.toHaveBeenCalled();
  });

  it("navigates to /review with encoded canonical URL on valid submission", () => {
    render(<PrInputBar />);
    fireEvent.change(screen.getByLabelText("GitHub Pull Request URL"), {
      target: { value: "https://github.com/fastapi/fastapi/pull/123/" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Run Review" }));

    expect(pushMock).toHaveBeenCalledWith(
      "/review?url=https%3A%2F%2Fgithub.com%2Ffastapi%2Ffastapi%2Fpull%2F123",
    );
  });
});
