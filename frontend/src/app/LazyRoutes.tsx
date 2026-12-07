import { lazy, Suspense, type PropsWithChildren } from 'react'

const ChatPage = lazy(() =>
  import('../features/chat/ChatPage').then((module) => ({ default: module.ChatPage })),
)
const LlmAdminPage = lazy(() =>
  import('../features/admin/llm/LlmAdminPage').then((module) => ({
    default: module.LlmAdminPage,
  })),
)
const DocumentsPage = lazy(() =>
  import('../features/documents/DocumentsPage').then((module) => ({
    default: module.DocumentsPage,
  })),
)
const DocumentUploadPage = lazy(() =>
  import('../features/documents/DocumentUploadPage').then((module) => ({
    default: module.DocumentUploadPage,
  })),
)
const DocumentDetailPage = lazy(() =>
  import('../features/documents/DocumentDetailPage').then((module) => ({
    default: module.DocumentDetailPage,
  })),
)
const KnowledgePage = lazy(() =>
  import('../features/knowledge/KnowledgePage').then((module) => ({
    default: module.KnowledgePage,
  })),
)
const ToolsPage = lazy(() =>
  import('../features/tools/ToolsPage').then((module) => ({
    default: module.ToolsPage,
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

export function LazyDocumentsPage() {
  return <DocumentsPage />
}

export function LazyDocumentUploadPage() {
  return <DocumentUploadPage />
}

export function LazyDocumentDetailPage() {
  return <DocumentDetailPage />
}

export function LazyKnowledgePage() {
  return <KnowledgePage />
}

export function LazyToolsPage() {
  return <ToolsPage />
}
