import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { FileText, Clock, CheckCircle, AlertTriangle, TrendingUp, ArrowRight } from 'lucide-react'

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Progress } from '@/components/ui/progress'
import { LoadingSpinner } from '@/components/ui/loading-spinner'

import { useApplicationStats, useValidationQueue, useMatchingStats } from '@/api'

export function Dashboard() {
  const { t } = useTranslation()
  const navigate = useNavigate()

  // Fetch real data
  const { data: appStats, isLoading: appLoading } = useApplicationStats()
  const { data: queueData, isLoading: queueLoading } = useValidationQueue({ limit: 5 })
  const { data: matchStats, isLoading: matchLoading } = useMatchingStats()

  const isLoading = appLoading || queueLoading || matchLoading

  // Stats cards data
  const stats = [
    {
      title: t('dashboard.totalApplications'),
      value: appStats?.total_documents || 0,
      icon: FileText,
      color: 'text-blue-500',
    },
    {
      title: t('dashboard.pendingReview'),
      value: appStats?.queue_count || 0,
      icon: Clock,
      color: 'text-amber-500',
    },
    {
      title: t('dashboard.approved'),
      value: appStats?.by_status?.approved || 0,
      icon: CheckCircle,
      color: 'text-green-500',
    },
    {
      title: t('dashboard.automationRate', 'Automation Rate'),
      value: `${appStats?.automation_rate || 0}%`,
      icon: TrendingUp,
      color: 'text-purple-500',
    },
  ]

  if (isLoading) {
    return (
      <div className="flex h-96 items-center justify-center">
        <LoadingSpinner size="lg" />
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <h1 className="text-3xl font-bold">{t('dashboard.title')}</h1>

      {/* Stats Grid */}
      <div className="grid gap-4 md:grid-cols-4">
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

      {/* Confidence Distribution */}
      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>{t('dashboard.confidenceDistribution', 'Confidence Distribution')}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <div className="flex justify-between text-sm">
                <span className="flex items-center gap-2">
                  <div className="h-3 w-3 rounded-full bg-green-500" />
                  High ({'>'}85%)
                </span>
                <span className="font-medium">{appStats?.by_confidence_tier?.high || 0}</span>
              </div>
              <Progress value={
                appStats?.total_documents
                  ? ((appStats.by_confidence_tier?.high || 0) / appStats.total_documents) * 100
                  : 0
              } className="h-2 bg-green-100" />
            </div>
            <div className="space-y-2">
              <div className="flex justify-between text-sm">
                <span className="flex items-center gap-2">
                  <div className="h-3 w-3 rounded-full bg-yellow-500" />
                  Medium (60-85%)
                </span>
                <span className="font-medium">{appStats?.by_confidence_tier?.medium || 0}</span>
              </div>
              <Progress value={
                appStats?.total_documents
                  ? ((appStats.by_confidence_tier?.medium || 0) / appStats.total_documents) * 100
                  : 0
              } className="h-2 bg-yellow-100" />
            </div>
            <div className="space-y-2">
              <div className="flex justify-between text-sm">
                <span className="flex items-center gap-2">
                  <div className="h-3 w-3 rounded-full bg-red-500" />
                  Low ({'<'}60%)
                </span>
                <span className="font-medium">{appStats?.by_confidence_tier?.low || 0}</span>
              </div>
              <Progress value={
                appStats?.total_documents
                  ? ((appStats.by_confidence_tier?.low || 0) / appStats.total_documents) * 100
                  : 0
              } className="h-2 bg-red-100" />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>{t('dashboard.matchingQuality', 'Matching Quality')}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex justify-between items-center">
              <span className="text-sm text-muted-foreground">Total Matches</span>
              <span className="text-2xl font-bold">{matchStats?.total_matches || 0}</span>
            </div>
            <div className="flex justify-between items-center">
              <span className="text-sm text-muted-foreground">Average Confidence</span>
              <span className="text-2xl font-bold">{matchStats?.avg_confidence || 0}%</span>
            </div>
            <div className="flex justify-between items-center">
              <span className="text-sm text-muted-foreground">Accuracy Rate</span>
              <span className="text-2xl font-bold text-green-600">{matchStats?.accuracy_rate || 100}%</span>
            </div>
            <div className="flex justify-between items-center">
              <span className="text-sm text-muted-foreground">Correction Rate</span>
              <span className="text-2xl font-bold text-amber-600">{matchStats?.correction_rate || 0}%</span>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Validation Queue Preview */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>{t('dashboard.validationQueue', 'Validation Queue')}</CardTitle>
          <Button variant="ghost" size="sm" onClick={() => navigate('/validation')}>
            View All
            <ArrowRight className="ml-2 h-4 w-4" />
          </Button>
        </CardHeader>
        <CardContent>
          {!queueData?.applications?.length ? (
            <div className="flex flex-col items-center justify-center py-8 text-muted-foreground">
              <CheckCircle className="mb-2 h-8 w-8 text-green-500" />
              <p>{t('dashboard.noQueueItems', 'No items in queue - all caught up!')}</p>
            </div>
          ) : (
            <div className="space-y-2">
              {queueData.applications.slice(0, 5).map((app) => (
                <div
                  key={app.id}
                  className="flex items-center justify-between p-3 rounded-lg border hover:bg-muted/50 cursor-pointer"
                  onClick={() => navigate(`/validation/${app.id}`)}
                >
                  <div>
                    <p className="font-medium">{app.original_filename}</p>
                    <p className="text-sm text-muted-foreground">
                      {app.match_count} matches • {new Date(app.created_at).toLocaleDateString()}
                    </p>
                  </div>
                  <Badge
                    className={
                      app.confidence_tier === 'high'
                        ? 'bg-green-100 text-green-800'
                        : app.confidence_tier === 'medium'
                        ? 'bg-yellow-100 text-yellow-800'
                        : 'bg-red-100 text-red-800'
                    }
                  >
                    {app.confidence_tier || 'unknown'}
                  </Badge>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
