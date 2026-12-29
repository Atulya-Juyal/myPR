"use client";

import { AlertOctagon, RotateCcw } from "lucide-react";
import { Component, type ReactNode } from "react";

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
}

export class ReviewErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false };

  static getDerivedStateFromError(): State {
    return { hasError: true };
  }

  componentDidCatch() {
    // Contained gracefully; user can reload or retry.
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="mx-auto mt-16 max-w-xl border border-border-strong bg-surface p-8 text-center">
          <AlertOctagon className="mx-auto h-7 w-7 text-sev-critical" aria-hidden="true" />
          <h2 className="mt-3 font-display text-[22px] font-bold text-ink">
            Something went wrong rendering this check-set.
          </h2>
          <p className="mt-1 text-xs text-ink-muted">
            Your workspace crashed unexpectedly. Click below to reset the view.
          </p>
          <button
            type="button"
            onClick={() => this.setState({ hasError: false })}
            className="mt-5 inline-flex cursor-pointer items-center gap-2 border border-accent bg-accent px-4 py-2 text-xs font-semibold text-on-primary transition hover:bg-accent-hover"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            Reload workspace
          </button>
        </div>
      );
    }

    return this.props.children;
  }
}
