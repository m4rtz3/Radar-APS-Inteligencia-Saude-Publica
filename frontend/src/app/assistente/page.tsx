import { Suspense } from "react";

import { ChatWorkspace } from "@/components/chat-workspace";

export default function AssistantPage() {
  return (
    <Suspense
      fallback={
        <main className="mx-auto flex min-h-[calc(100vh-112px)] w-full max-w-[1500px] items-start px-4 pb-8 pt-5 text-sm text-slate-500 sm:px-6 sm:pt-6 md:min-h-[calc(100vh-72px)] lg:px-8 lg:pt-8">
          <p className="w-full rounded-sm border border-slate-200 bg-white px-4 py-3">
            Carregando assistente…
          </p>
        </main>
      }
    >
      <ChatWorkspace />
    </Suspense>
  );
}
