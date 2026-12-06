import { createBrowserRouter, Navigate } from 'react-router-dom'

import { AppShell } from '../components/layout/AppShell'
import { LlmAdminPage } from '../features/admin/llm/LlmAdminPage'
import { LoginPage } from '../features/auth/LoginPage'
import { PermissionRoute } from '../features/auth/PermissionRoute'
import { ProtectedRoute } from '../features/auth/ProtectedRoute'
import { RegisterPage } from '../features/auth/RegisterPage'
import { DashboardPage } from '../features/dashboard/DashboardPage'
import { ModulePlaceholderPage } from '../features/shared/ModulePlaceholderPage'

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
            path: 'chat',
            element: (
              <ModulePlaceholderPage
                title="AI Assistant"
                description="Conversational AI, streaming, and grounded enterprise responses."
              />
            ),
          },
          {
            path: 'knowledge',
            element: (
              <ModulePlaceholderPage
                title="Knowledge"
                description="Search authorized enterprise documents with evidence and citations."
              />
            ),
          },
          {
            path: 'documents',
            element: (
              <ModulePlaceholderPage
                title="Documents"
                description="Upload, process, and manage enterprise knowledge sources."
              />
            ),
          },
          {
            path: 'agents',
            element: (
              <ModulePlaceholderPage
                title="Agent runs"
                description="Execute and inspect bounded multi-agent workflows."
              />
            ),
          },
          {
            path: 'approvals',
            element: (
              <ModulePlaceholderPage
                title="Approvals"
                description="Review sensitive AI-prepared actions before execution."
              />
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
                <LlmAdminPage />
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

