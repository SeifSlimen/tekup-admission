import { useTranslation } from 'react-i18next'
import { FileText, Clock, CheckCircle, AlertCircle } from 'lucide-react'

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'

export function Dashboard() {
  const { t } = useTranslation()

  const stats = [
    {
      title: t('dashboard.totalApplications'),
      value: '0',
      icon: FileText,
      color: 'text-blue-500',
    },
    {
      title: t('dashboard.pendingReview'),
      value: '0',
      icon: Clock,
      color: 'text-amber-500',
    },
    {
      title: t('dashboard.approved'),
      value: '0',
      icon: CheckCircle,
      color: 'text-green-500',
    },
  ]

  return (
    <div className="space-y-6">
      <h1 className="text-3xl font-bold">{t('dashboard.title')}</h1>

      {/* Stats Grid */}
      <div className="grid gap-4 md:grid-cols-3">
        {stats.map((stat) => (
          <Card key={stat.title}>
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardTitle className="text-sm font-medium">{stat.title}</CardTitle>
              <stat.icon className={`h-4 w-4 ${stat.color}`} />
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">{stat.value}</div>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Recent Activity */}
      <Card>
        <CardHeader>
          <CardTitle>{t('dashboard.recentActivity')}</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-muted-foreground">{t('common.noData')}</p>
        </CardContent>
      </Card>
    </div>
  )
}
