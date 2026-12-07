import { lazy, Suspense, type PropsWithChildren } from 'react'

const ChatPage = lazy(() =>
  import('../features/chat/ChatPage').then((module) => ({ default: module.ChatPage })),
)
const LlmAdminPage = lazy(() =>
  import('../features/admin/llm/LlmAdminPage').then((module) => ({
    default: module.LlmAdminPage,
  })),
)
const SafetyAdminPage = lazy(() =>
  import('../features/admin/safety/SafetyAdminPage').then((module) => ({
    default: module.SafetyAdminPage,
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
const AgentsPage = lazy(() =>
  import('../features/agents/AgentsPage').then((module) => ({
    default: module.AgentsPage,
  })),
)
const AgentDetailPage = lazy(() =>
  import('../features/agents/AgentDetailPage').then((module) => ({
    default: module.AgentDetailPage,
  })),
)
const ApprovalsPage = lazy(() =>
  import('../features/approvals/ApprovalsPage').then((module) => ({
    default: module.ApprovalsPage,
  })),
)
const ApprovalDetailPage = lazy(() =>
  import('../features/approvals/ApprovalDetailPage').then((module) => ({
    default: module.ApprovalDetailPage,
  })),
)
const ReportsPage = lazy(() =>
  import('../features/reports/ReportsPage').then((module) => ({
    default: module.ReportsPage,
  })),
)
const ReportDetailPage = lazy(() =>
  import('../features/reports/ReportDetailPage').then((module) => ({
    default: module.ReportDetailPage,
  })),
)
const AnalyticsPage = lazy(() =>
  import('../features/analytics/AnalyticsPage').then((module) => ({
    default: module.AnalyticsPage,
  })),
)
const ObservabilityPage = lazy(() =>
  import('../features/observability/ObservabilityPage').then((module) => ({
    default: module.ObservabilityPage,
  })),
)
const ProfilePage = lazy(() =>
  import('../features/profile/ProfilePage').then((module) => ({
    default: module.ProfilePage,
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

export function LazySafetyAdminPage() {
  return <SafetyAdminPage />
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

export function LazyAgentsPage() {
  return <AgentsPage />
}

export function LazyAgentDetailPage() {
  return <AgentDetailPage />
}

export function LazyApprovalsPage({ history = false }: { history?: boolean }) {
  return <ApprovalsPage history={history} />
}

export function LazyApprovalDetailPage() {
  return <ApprovalDetailPage />
}

export function LazyReportsPage() {
  return <ReportsPage />
}

export function LazyReportDetailPage() {
  return <ReportDetailPage />
}

export function LazyAnalyticsPage() {
  return <AnalyticsPage />
}

export function LazyObservabilityPage() {
  return <ObservabilityPage />
}

export function LazyProfilePage() {
  return <ProfilePage />
}
