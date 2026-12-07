import { createBrowserRouter, Navigate } from 'react-router-dom'

import { AppShell } from '../components/layout/AppShell'
import { LoginPage } from '../features/auth/LoginPage'
import { PermissionRoute } from '../features/auth/PermissionRoute'
import { ProtectedRoute } from '../features/auth/ProtectedRoute'
import { RegisterPage } from '../features/auth/RegisterPage'
import { DashboardPage } from '../features/dashboard/DashboardPage'
import { ModulePlaceholderPage } from '../features/shared/ModulePlaceholderPage'
import {
  LazyAgentDetailPage,
  LazyAgentsPage,
  LazyApprovalDetailPage,
  LazyApprovalsPage,
  LazyChatPage,
  LazyDocumentDetailPage,
  LazyDocumentsPage,
  LazyDocumentUploadPage,
  LazyLlmAdminPage,
  LazyKnowledgePage,
  LazyRoute,
  LazySafetyAdminPage,
  LazyToolsPage,
} from './LazyRoutes'

export const router = createBrowserRouter([
  {
    path: '/login',
    element: <LoginPage />,
  },
  {
    path: '/register',
    element: <RegisterPage />,
  },
  {
    path: '/',
    element: <ProtectedRoute />,
    children: [
      {
        element: <AppShell />,
        children: [
          { index: true, element: <Navigate to="/dashboard" replace /> },
          { path: 'dashboard', element: <DashboardPage /> },
          {
            path: 'chat/:conversationId?',
            element: (
              <LazyRoute>
                <LazyChatPage />
              </LazyRoute>
            ),
          },
          {
            path: 'knowledge',
            element: (
              <PermissionRoute permission="document:read">
                <LazyRoute>
                  <LazyKnowledgePage />
                </LazyRoute>
              </PermissionRoute>
            ),
          },
          {
            path: 'documents',
            element: (
              <PermissionRoute permission="document:read">
                <LazyRoute>
                  <LazyDocumentsPage />
                </LazyRoute>
              </PermissionRoute>
            ),
          },
          {
            path: 'documents/upload',
            element: (
              <PermissionRoute permission="document:manage">
                <LazyRoute>
                  <LazyDocumentUploadPage />
                </LazyRoute>
              </PermissionRoute>
            ),
          },
          {
            path: 'documents/:documentId',
            element: (
              <PermissionRoute permission="document:read">
                <LazyRoute>
                  <LazyDocumentDetailPage />
                </LazyRoute>
              </PermissionRoute>
            ),
          },
          {
            path: 'tools',
            element: (
              <PermissionRoute permission="tool:execute">
                <LazyRoute>
                  <LazyToolsPage />
                </LazyRoute>
              </PermissionRoute>
            ),
          },
          {
            path: 'agents',
            element: (
              <PermissionRoute permission="agent:execute">
                <LazyRoute>
                  <LazyAgentsPage />
                </LazyRoute>
              </PermissionRoute>
            ),
          },
          {
            path: 'agents/:executionId',
            element: (
              <PermissionRoute permission="agent:execute">
                <LazyRoute>
                  <LazyAgentDetailPage />
                </LazyRoute>
              </PermissionRoute>
            ),
          },
          {
            path: 'approvals',
            element: (
              <PermissionRoute permission="approval:review">
                <LazyRoute>
                  <LazyApprovalsPage />
                </LazyRoute>
              </PermissionRoute>
            ),
          },
          {
            path: 'approvals/history',
            element: (
              <PermissionRoute permission="approval:review">
                <LazyRoute>
                  <LazyApprovalsPage history />
                </LazyRoute>
              </PermissionRoute>
            ),
          },
          {
            path: 'approvals/:approvalId',
            element: (
              <PermissionRoute permission="approval:review">
                <LazyRoute>
                  <LazyApprovalDetailPage />
                </LazyRoute>
              </PermissionRoute>
            ),
          },
          {
            path: 'reports',
            element: (
              <ModulePlaceholderPage
                title="Reports"
                description="View structured investigation and management reports."
              />
            ),
          },
          {
            path: 'analytics',
            element: (
              <ModulePlaceholderPage
                title="Analytics"
                description="Monitor LLM, RAG, agent, and application performance."
              />
            ),
          },
          {
            path: 'admin/llm',
            element: (
              <PermissionRoute permission="admin:manage">
                <LazyRoute>
                  <LazyLlmAdminPage />
                </LazyRoute>
              </PermissionRoute>
            ),
          },
          {
            path: 'admin/guardrails',
            element: (
              <PermissionRoute permission="admin:manage">
                <LazyRoute>
                  <LazySafetyAdminPage />
                </LazyRoute>
              </PermissionRoute>
            ),
          },
          {
            path: 'admin/:section?',
            element: (
              <PermissionRoute permission="admin:manage">
                <ModulePlaceholderPage
                  title="Administration"
                  description="Manage users, models, prompts, tools, safety, and system settings."
                />
              </PermissionRoute>
            ),
          },
        ],
      },
    ],
  },
])

