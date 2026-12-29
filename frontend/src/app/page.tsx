import { AsciiDiffSheets } from "@/components/AsciiDiffSheets";
import { AuthMenu } from "@/components/AuthMenu";
import { BackendStatusBadge } from "@/components/BackendStatusBadge";
import { BrandLogo } from "@/components/BrandLogo";
import { PrInputBar } from "@/components/PrInputBar";
import { RegistrationMark } from "@/components/RegistrationMark";
import { SamplePrPicker } from "@/components/SamplePrPicker";
import { ThemeToggle } from "@/components/ThemeToggle";

export default function HomePage() {
  return (
    <div className="drafting-sheet-frame flex min-h-screen flex-col items-center justify-center bg-canvas px-4 py-6 text-ink sm:px-6">
      <div className="relative z-10 w-full max-w-[1360px]">
        {/* Outer Drafting Sheet Border */}
        <div className="relative border border-border-strong bg-surface">
          <RegistrationMark className="absolute -top-[7px] -left-[7px]" />
          <RegistrationMark className="absolute -top-[7px] -right-[7px]" />

          {/* Architectural Title-Block Header */}
          <header className="flex flex-wrap items-stretch justify-between border-b border-border-strong bg-surface">
            <div className="flex items-center gap-2.5 border-r border-border-subtle px-4 py-3 sm:gap-3 sm:px-5 sm:py-3.5">
              <BrandLogo size="md" />
              <span className="font-display text-[24px] font-bold leading-none tracking-tight text-ink sm:text-[26px]">
                myPR
              </span>
            </div>

            <div className="flex flex-1 items-stretch justify-end">
              <div className="hidden items-center border-l border-border-subtle px-4 font-mono text-[12px] text-ink-muted sm:flex">
                v0.1.0
              </div>
              <div className="flex items-center border-l border-border-subtle px-0 sm:px-1.5">
                <BackendStatusBadge />
              </div>
              <div className="flex items-center border-l border-border-subtle">
                <ThemeToggle />
              </div>
              <AuthMenu />
            </div>
          </header>

          {/* Split Hero Sheet Band: Headline + URL Left, Live ASCII Scanner Right */}
          <section className="grid grid-cols-1 border-b border-border-strong lg:grid-cols-12">
            <div className="flex flex-col justify-center gap-6 border-b border-border-subtle px-6 py-9 sm:px-8 sm:py-11 lg:col-span-6 lg:border-r lg:border-b-0">
              <div className="space-y-3">
                <h1 className="max-w-xl font-display text-[44px] font-bold leading-[1.02] tracking-tight text-balance text-ink sm:text-[54px]">
                  Line-by-line code review, verified against every hunk.
                </h1>
                <p className="max-w-[52ch] text-[14px] leading-relaxed text-ink-muted">
                  Paste a public GitHub Pull Request URL to stream grounded findings and copyable
                  patches, or launch one of the live sandbox samples below.
                </p>
              </div>

              <div className="flex flex-col gap-3">
                <PrInputBar />
                <p className="text-[12px] text-ink-subtle">
                  Public GitHub PRs · Deterministic hunk verification · Copyable suggested patches
                </p>
              </div>
            </div>

            <div className="lg:col-span-6">
              <AsciiDiffSheets />
            </div>
          </section>

          {/* Labeled Sample Sandbox Band */}
          <section aria-labelledby="sandbox-samples-heading" className="bg-surface">
            <div className="flex flex-wrap items-baseline justify-between gap-2 px-5 py-3.5 sm:px-6">
              <h2
                id="sandbox-samples-heading"
                className="font-display text-[22px] font-bold leading-none tracking-tight text-ink"
              >
                Sample sandbox PRs
              </h2>
              <p className="font-mono text-[11px] text-ink-subtle">
                Pre-loaded fixtures · Runs live through the pipeline · No GitHub token needed
              </p>
            </div>

            <SamplePrPicker />
          </section>

          <RegistrationMark className="absolute -bottom-[7px] -left-[7px]" />
          <RegistrationMark className="absolute -bottom-[7px] -right-[7px]" />
        </div>
      </div>
    </div>
  );
}
