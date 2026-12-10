import { SystemStatus } from "@/components/dashboard/system-status";

// Temporary development home page; the real landing page is built in Phase 10.
export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col gap-8 px-6 py-16">
      <header className="flex flex-col gap-2">
        <h1 className="text-3xl font-semibold tracking-tight">ContextIQ AI</h1>
        <p className="text-zinc-600 dark:text-zinc-400">
          Ask questions across your documents and get answers with citations.
        </p>
      </header>
      <SystemStatus />
    </main>
  );
}
