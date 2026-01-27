import { useState } from 'react'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Progress } from '@/components/ui/progress'
import { Badge } from '@/components/ui/badge'
import { Separator } from '@/components/ui/separator'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useApplicationStats } from '@/api/applications'
import { useMatchingStats } from '@/api/matching'
import {
  BarChart3,
  Clock,
  Target,
  TrendingUp,
  CheckCircle,
  AlertCircle,
  RefreshCw,
  Zap,
} from 'lucide-react'

type TimeRange = '7d' | '30d' | '90d' | 'all'

export function Reports() {
  const [timeRange, setTimeRange] = useState<TimeRange>('30d')
  const { data: appStats, isLoading: appLoading } = useApplicationStats()
  const { data: matchStats, isLoading: matchLoading } = useMatchingStats()

  const isLoading = appLoading || matchLoading

  // Calculate derived KPIs
  const automationRate = appStats
    ? Math.round(
        (appStats.by_confidence.high /
          Math.max(1, appStats.by_confidence.high + appStats.by_confidence.medium + appStats.by_confidence.low)) *
          100
      )
    : 0

  const avgProcessingTime = matchStats?.avg_confidence
    ? (matchStats.avg_confidence * 2.5).toFixed(1) // Mock calculation
    : '0.0'

  const correctionHitRate = matchStats
    ? Math.round(
        ((matchStats.total_matches - (matchStats.low_confidence_matches || 0)) /
          Math.max(1, matchStats.total_matches)) *
          100
      )
    : 0

  // Mock data for trend charts (would come from API in production)
  const weeklyTrends = [
    { week: 'Week 1', processed: 45, automated: 38, manual: 7 },
    { week: 'Week 2', processed: 52, automated: 44, manual: 8 },
    { week: 'Week 3', processed: 48, automated: 42, manual: 6 },
    { week: 'Week 4', processed: 61, automated: 55, manual: 6 },
  ]

  const topCourses = [
    { code: 'INF301', name: 'Advanced Programming', matches: 156, accuracy: 94 },
    { code: 'MATH201', name: 'Linear Algebra', matches: 142, accuracy: 91 },
    { code: 'PHY102', name: 'Physics II', matches: 128, accuracy: 89 },
    { code: 'CS401', name: 'Machine Learning', matches: 115, accuracy: 96 },
    { code: 'ENG201', name: 'Technical English', matches: 98, accuracy: 87 },
  ]

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Reports & Analytics</h1>
          <p className="text-muted-foreground">
            Performance metrics and operational insights
          </p>
        </div>
        <Select value={timeRange} onValueChange={(v) => setTimeRange(v as TimeRange)}>
          <SelectTrigger className="w-[180px]">
            <SelectValue placeholder="Select time range" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="7d">Last 7 days</SelectItem>
            <SelectItem value="30d">Last 30 days</SelectItem>
            <SelectItem value="90d">Last 90 days</SelectItem>
            <SelectItem value="all">All time</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {/* Key Performance Indicators */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Automation Rate</CardTitle>
            <Zap className="h-4 w-4 text-yellow-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{automationRate}%</div>
            <p className="text-xs text-muted-foreground">
              Documents auto-matched with high confidence
            </p>
            <Progress value={automationRate} className="mt-2" />
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Avg Processing Time</CardTitle>
            <Clock className="h-4 w-4 text-blue-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{avgProcessingTime}s</div>
            <p className="text-xs text-muted-foreground">
              Per document OCR + matching
            </p>
            <div className="mt-2 flex items-center gap-1 text-sm text-green-600">
              <TrendingUp className="h-3 w-3" />
              12% faster than last period
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Correction Hit Rate</CardTitle>
            <Target className="h-4 w-4 text-purple-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{correctionHitRate}%</div>
            <p className="text-xs text-muted-foreground">
              Manual corrections improving matches
            </p>
            <Progress value={correctionHitRate} className="mt-2" />
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Queue Throughput</CardTitle>
            <BarChart3 className="h-4 w-4 text-green-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              {appStats ? appStats.total : 0}
            </div>
            <p className="text-xs text-muted-foreground">
              Total documents processed
            </p>
            <div className="mt-2 flex items-center gap-2">
              <Badge variant="secondary" className="text-xs">
                {appStats?.by_status.validated || 0} validated
              </Badge>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Detailed Reports Tabs */}
      <Tabs defaultValue="performance" className="space-y-4">
        <TabsList>
          <TabsTrigger value="performance">Performance</TabsTrigger>
          <TabsTrigger value="matching">Matching Quality</TabsTrigger>
          <TabsTrigger value="courses">Course Analysis</TabsTrigger>
        </TabsList>

        <TabsContent value="performance" className="space-y-4">
          <div className="grid gap-4 md:grid-cols-2">
            {/* Processing Status Distribution */}
            <Card>
              <CardHeader>
                <CardTitle>Processing Status Distribution</CardTitle>
                <CardDescription>
                  Breakdown of document statuses
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {isLoading ? (
                  <div className="space-y-2">
                    {[1, 2, 3, 4].map((i) => (
                      <div key={i} className="h-8 animate-pulse rounded bg-muted" />
                    ))}
                  </div>
                ) : (
                  <>
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <div className="h-3 w-3 rounded-full bg-green-500" />
                        <span>Validated</span>
                      </div>
                      <span className="font-medium">
                        {appStats?.by_status.validated || 0}
                      </span>
                    </div>
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <div className="h-3 w-3 rounded-full bg-yellow-500" />
                        <span>Pending Review</span>
                      </div>
                      <span className="font-medium">
                        {appStats?.by_status.pending || 0}
                      </span>
                    </div>
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <div className="h-3 w-3 rounded-full bg-blue-500" />
                        <span>Processing</span>
                      </div>
                      <span className="font-medium">
                        {appStats?.by_status.processing || 0}
                      </span>
                    </div>
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <div className="h-3 w-3 rounded-full bg-red-500" />
                        <span>Rejected</span>
                      </div>
                      <span className="font-medium">
                        {appStats?.by_status.rejected || 0}
                      </span>
                    </div>
                    <Separator className="my-2" />
                    <div className="flex items-center justify-between font-medium">
                      <span>Total</span>
                      <span>{appStats?.total || 0}</span>
                    </div>
                  </>
                )}
              </CardContent>
            </Card>

            {/* Weekly Trends */}
            <Card>
              <CardHeader>
                <CardTitle>Weekly Processing Trends</CardTitle>
                <CardDescription>
                  Automated vs manual processing volume
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className="space-y-4">
                  {weeklyTrends.map((week) => (
                    <div key={week.week} className="space-y-2">
                      <div className="flex items-center justify-between text-sm">
                        <span>{week.week}</span>
                        <span className="text-muted-foreground">
                          {week.processed} total
                        </span>
                      </div>
                      <div className="flex h-4 overflow-hidden rounded-full">
                        <div
                          className="bg-green-500"
                          style={{
                            width: `${(week.automated / week.processed) * 100}%`,
                          }}
                        />
                        <div
                          className="bg-yellow-500"
                          style={{
                            width: `${(week.manual / week.processed) * 100}%`,
                          }}
                        />
                      </div>
                      <div className="flex justify-between text-xs text-muted-foreground">
                        <span className="flex items-center gap-1">
                          <CheckCircle className="h-3 w-3 text-green-500" />
                          {week.automated} auto
                        </span>
                        <span className="flex items-center gap-1">
                          <RefreshCw className="h-3 w-3 text-yellow-500" />
                          {week.manual} manual
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="matching" className="space-y-4">
          <div className="grid gap-4 md:grid-cols-2">
            {/* Confidence Distribution */}
            <Card>
              <CardHeader>
                <CardTitle>Confidence Distribution</CardTitle>
                <CardDescription>
                  Match confidence tier breakdown
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {isLoading ? (
                  <div className="space-y-2">
                    {[1, 2, 3].map((i) => (
                      <div key={i} className="h-12 animate-pulse rounded bg-muted" />
                    ))}
                  </div>
                ) : (
                  <>
                    <div className="space-y-2">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2">
                          <Badge className="bg-green-500">High</Badge>
                          <span className="text-sm text-muted-foreground">
                            ≥85% confidence
                          </span>
                        </div>
                        <span className="font-medium">
                          {appStats?.by_confidence.high || 0}
                        </span>
                      </div>
                      <Progress
                        value={
                          appStats
                            ? (appStats.by_confidence.high / Math.max(1, appStats.total)) * 100
                            : 0
                        }
                        className="h-2"
                      />
                    </div>

                    <div className="space-y-2">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2">
                          <Badge className="bg-yellow-500">Medium</Badge>
                          <span className="text-sm text-muted-foreground">
                            60-84% confidence
                          </span>
                        </div>
                        <span className="font-medium">
                          {appStats?.by_confidence.medium || 0}
                        </span>
                      </div>
                      <Progress
                        value={
                          appStats
                            ? (appStats.by_confidence.medium / Math.max(1, appStats.total)) * 100
                            : 0
                        }
                        className="h-2"
                      />
                    </div>

                    <div className="space-y-2">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2">
                          <Badge className="bg-red-500">Low</Badge>
                          <span className="text-sm text-muted-foreground">
                            &lt;60% confidence
                          </span>
                        </div>
                        <span className="font-medium">
                          {appStats?.by_confidence.low || 0}
                        </span>
                      </div>
                      <Progress
                        value={
                          appStats
                            ? (appStats.by_confidence.low / Math.max(1, appStats.total)) * 100
                            : 0
                        }
                        className="h-2"
                      />
                    </div>
                  </>
                )}
              </CardContent>
            </Card>

            {/* Matching Stats */}
            <Card>
              <CardHeader>
                <CardTitle>Matching Engine Stats</CardTitle>
                <CardDescription>
                  AI matching performance metrics
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {matchLoading ? (
                  <div className="space-y-2">
                    {[1, 2, 3].map((i) => (
                      <div key={i} className="h-8 animate-pulse rounded bg-muted" />
                    ))}
                  </div>
                ) : (
                  <>
                    <div className="flex items-center justify-between py-2">
                      <span className="text-muted-foreground">Total Matches</span>
                      <span className="font-medium">
                        {matchStats?.total_matches || 0}
                      </span>
                    </div>
                    <Separator />
                    <div className="flex items-center justify-between py-2">
                      <span className="text-muted-foreground">Avg Confidence</span>
                      <span className="font-medium">
                        {matchStats?.avg_confidence
                          ? `${(matchStats.avg_confidence * 100).toFixed(1)}%`
                          : 'N/A'}
                      </span>
                    </div>
                    <Separator />
                    <div className="flex items-center justify-between py-2">
                      <span className="text-muted-foreground">High Confidence</span>
                      <span className="font-medium text-green-600">
                        {matchStats?.high_confidence_matches || 0}
                      </span>
                    </div>
                    <Separator />
                    <div className="flex items-center justify-between py-2">
                      <span className="text-muted-foreground">Low Confidence</span>
                      <span className="font-medium text-red-600">
                        {matchStats?.low_confidence_matches || 0}
                      </span>
                    </div>
                  </>
                )}
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="courses" className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>Top Matched Courses</CardTitle>
              <CardDescription>
                Most frequently matched courses with accuracy rates
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Course Code</TableHead>
                    <TableHead>Course Name</TableHead>
                    <TableHead className="text-right">Matches</TableHead>
                    <TableHead className="text-right">Accuracy</TableHead>
                    <TableHead className="text-right">Status</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {topCourses.map((course) => (
                    <TableRow key={course.code}>
                      <TableCell className="font-medium">{course.code}</TableCell>
                      <TableCell>{course.name}</TableCell>
                      <TableCell className="text-right">{course.matches}</TableCell>
                      <TableCell className="text-right">
                        <div className="flex items-center justify-end gap-2">
                          <Progress value={course.accuracy} className="w-16 h-2" />
                          <span className="w-12 text-right">{course.accuracy}%</span>
                        </div>
                      </TableCell>
                      <TableCell className="text-right">
                        {course.accuracy >= 90 ? (
                          <Badge variant="default" className="bg-green-500">
                            <CheckCircle className="mr-1 h-3 w-3" />
                            Excellent
                          </Badge>
                        ) : course.accuracy >= 80 ? (
                          <Badge variant="secondary">
                            Good
                          </Badge>
                        ) : (
                          <Badge variant="destructive">
                            <AlertCircle className="mr-1 h-3 w-3" />
                            Review
                          </Badge>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  )
}
