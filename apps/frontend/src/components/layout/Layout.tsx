import { useTranslation } from 'react-i18next'
import { useAuth } from 'react-oidc-context'
import { Link, useLocation } from 'react-router-dom'
import {
  LayoutDashboard,
  FileText,
  Upload,
  Settings,
  LogOut,
  Menu,
  Globe,
  ClipboardCheck,
  BarChart3,
} from 'lucide-react'

import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

interface LayoutProps {
  children: React.ReactNode
}

export function Layout({ children }: LayoutProps) {
  const { t, i18n } = useTranslation()
  const auth = useAuth()
  const location = useLocation()

  const navItems = [
    { path: '/', icon: LayoutDashboard, label: t('nav.dashboard') },
    { path: '/applications', icon: FileText, label: t('nav.applications') },
    { path: '/documents', icon: Upload, label: t('nav.documents') },
    { path: '/validation', icon: ClipboardCheck, label: t('nav.validation', 'Validation Queue') },
    { path: '/reports', icon: BarChart3, label: t('nav.reports', 'Reports') },
    { path: '/settings', icon: Settings, label: t('nav.settings') },
  ]

  const isActivePath = (itemPath: string) => {
    if (itemPath === '/') {
      return location.pathname === '/'
    }
    return location.pathname.startsWith(itemPath)
  }

  const toggleLanguage = () => {
    const newLang = i18n.language === 'en' ? 'fr' : 'en'
    i18n.changeLanguage(newLang)
  }

  const handleLogout = () => {
    auth.signoutRedirect()
  }

  return (
    <div className="min-h-screen bg-background">
      {/* Sidebar */}
      <aside className="fixed inset-y-0 left-0 z-50 w-64 border-r bg-card">
        <div className="flex h-16 items-center border-b px-6">
          <h1 className="text-lg font-semibold">{t('app.name')}</h1>
        </div>

        <nav className="flex flex-col gap-1 p-4">
          {navItems.map((item) => (
            <Link
              key={item.path}
              to={item.path}
              className={cn(
                'flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors',
                isActivePath(item.path)
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground'
              )}
            >
              <item.icon className="h-4 w-4" />
              {item.label}
            </Link>
          ))}
        </nav>

        <div className="absolute bottom-0 left-0 right-0 border-t p-4">
          <div className="flex items-center justify-between">
            <Button variant="ghost" size="sm" onClick={toggleLanguage}>
              <Globe className="mr-2 h-4 w-4" />
              {i18n.language.toUpperCase()}
            </Button>
            <Button variant="ghost" size="sm" onClick={handleLogout}>
              <LogOut className="mr-2 h-4 w-4" />
              {t('nav.logout')}
            </Button>
          </div>
        </div>
      </aside>

      {/* Main content */}
      <main className="pl-64">
        {/* Header */}
        <header className="sticky top-0 z-40 flex h-16 items-center border-b bg-background px-6">
          <div className="flex flex-1 items-center justify-end gap-4">
            <span className="text-sm text-muted-foreground">
              {t('auth.welcome', { name: auth.user?.profile?.name || 'User' })}
            </span>
          </div>
        </header>

        {/* Page content */}
        <div className="p-6">{children}</div>
      </main>
    </div>
  )
}
