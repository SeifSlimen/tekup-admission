import { Routes, Route, Navigate } from 'react-router-dom'
import { useAuth } from 'react-oidc-context'

import { Layout } from '@/components/layout/Layout'
import { LoadingSpinner } from '@/components/ui/loading-spinner'
import { Toaster } from '@/components/ui/toaster'
import { Dashboard } from '@/pages/Dashboard'
import { Applications } from '@/pages/Applications'
import { Documents } from '@/pages/Documents'
import { Settings } from '@/pages/Settings'
import { ValidationQueue } from '@/pages/ValidationQueue'
import { ValidationDetail } from '@/pages/ValidationDetail'
import { Reports } from '@/pages/Reports'
import { Login } from '@/pages/Login'

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const auth = useAuth()

  if (auth.isLoading) {
    return (
      <div className="flex h-screen items-center justify-center">
        <LoadingSpinner size="lg" />
      </div>
    )
  }

  if (!auth.isAuthenticated) {
    return <Navigate to="/login" replace />
  }

  return <>{children}</>
}

function App() {
  return (
    <>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route
          path="/*"
          element={
            <ProtectedRoute>
              <Layout>
                <Routes>
                  <Route path="/" element={<Dashboard />} />
                  <Route path="/applications" element={<Applications />} />
                  <Route path="/documents" element={<Documents />} />
                  <Route path="/validation" element={<ValidationQueue />} />
                  <Route path="/validation/:id" element={<ValidationDetail />} />
                  <Route path="/reports" element={<Reports />} />
                  <Route path="/settings" element={<Settings />} />
                </Routes>
              </Layout>
            </ProtectedRoute>
          }
        />
      </Routes>
      <Toaster />
    </>
  )
}

export default App
