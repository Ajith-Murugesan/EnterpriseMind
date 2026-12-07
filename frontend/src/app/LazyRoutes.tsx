import { lazy, Suspense, type PropsWithChildren } from 'react'

const ChatPage = lazy(() =>
  import('../features/chat/ChatPage').then((module) => ({ default: module.ChatPage })),
)
const LlmAdminPage = lazy(() =>
  import('../features/admin/llm/LlmAdminPage').then((module) => ({
    default: module.LlmAdminPage,
  })),
)

export function LazyRoute({ children }: PropsWithChildren) {
  return (
    <Suspense fallback={<main className="session-loading">Loading module…</main>}>
      {children}
    </Suspense>
  )
}

export function LazyChatPage() {
  return <ChatPage />
}

export function LazyLlmAdminPage() {
  return <LlmAdminPage />
}
