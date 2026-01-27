/**
 * Validation Queue Page
 *
 * Displays documents needing human review with confidence tiers.
 * Allows officers to validate, correct, or reject matches.
 */

import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import {
  CheckCircle,
  XCircle,
  AlertTriangle,
  Eye,
  ChevronLeft,
  ChevronRight,
  Filter,
} from "lucide-react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { LoadingSpinner } from "@/components/ui/loading-spinner";

import { useValidationQueue, useApplicationStats } from "@/api";
import type { ApplicationSummary, ConfidenceTier } from "@/api/types";

// Confidence tier colors
const tierColors: Record<ConfidenceTier, string> = {
  high: "bg-green-100 text-green-800 border-green-200",
  medium: "bg-yellow-100 text-yellow-800 border-yellow-200",
  low: "bg-red-100 text-red-800 border-red-200",
};

const tierIcons: Record<ConfidenceTier, typeof CheckCircle> = {
  high: CheckCircle,
  medium: AlertTriangle,
  low: XCircle,
};

function ConfidenceBadge({ tier }: { tier: ConfidenceTier | null }) {
  if (!tier) return <Badge variant="outline">Unknown</Badge>;

  const Icon = tierIcons[tier];
  return (
    <Badge className={tierColors[tier]}>
      <Icon className="mr-1 h-3 w-3" />
      {tier.charAt(0).toUpperCase() + tier.slice(1)}
    </Badge>
  );
}

function QueueTable({
  applications,
  isLoading,
  onView,
}: {
  applications: ApplicationSummary[];
  isLoading: boolean;
  onView: (id: string) => void;
}) {
  const { t } = useTranslation();

  if (isLoading) {
    return (
      <div className="flex h-64 items-center justify-center">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  if (applications.length === 0) {
    return (
      <div className="flex h-64 flex-col items-center justify-center text-muted-foreground">
        <CheckCircle className="mb-4 h-12 w-12 text-green-500" />
        <p className="text-lg font-medium">
          {t("validation.noItemsInQueue", "No items in queue")}
        </p>
        <p className="text-sm">
          {t(
            "validation.allCaughtUp",
            "All documents have been processed or approved"
          )}
        </p>
      </div>
    );
  }

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>{t("validation.document", "Document")}</TableHead>
          <TableHead>{t("validation.type", "Type")}</TableHead>
          <TableHead>{t("validation.confidence", "Confidence")}</TableHead>
          <TableHead>{t("validation.matches", "Matches")}</TableHead>
          <TableHead>{t("validation.uploadedAt", "Uploaded")}</TableHead>
          <TableHead>{t("validation.assignedTo", "Assigned To")}</TableHead>
          <TableHead className="text-right">
            {t("common.actions", "Actions")}
          </TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {applications.map((app) => (
          <TableRow key={app.id} className="cursor-pointer hover:bg-muted/50">
            <TableCell>
              <div>
                <p className="font-medium">{app.original_filename}</p>
                <p className="text-xs text-muted-foreground">
                  {app.id.slice(0, 8)}...
                </p>
              </div>
            </TableCell>
            <TableCell>
              <Badge variant="outline">{app.document_type || "Unknown"}</Badge>
            </TableCell>
            <TableCell>
              <div className="flex flex-col gap-1">
                <ConfidenceBadge tier={app.confidence_tier} />
                {app.overall_confidence && (
                  <span className="text-xs text-muted-foreground">
                    {(app.overall_confidence * 100).toFixed(1)}%
                  </span>
                )}
              </div>
            </TableCell>
            <TableCell>{app.match_count}</TableCell>
            <TableCell>
              {new Date(app.created_at).toLocaleDateString()}
            </TableCell>
            <TableCell>{app.assigned_to || "-"}</TableCell>
            <TableCell className="text-right">
              <Button
                variant="outline"
                size="sm"
                onClick={() => onView(app.id)}
              >
                <Eye className="mr-1 h-4 w-4" />
                {t("common.view", "View")}
              </Button>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

export function ValidationQueue() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [tierFilter, setTierFilter] = useState<string>("all");
  const [page, setPage] = useState(0);
  const pageSize = 20;

  // Fetch queue data
  const { data, isLoading, error } = useValidationQueue({
    skip: page * pageSize,
    limit: pageSize,
    confidence_tier: tierFilter !== "all" ? tierFilter : undefined,
  });

  // Fetch stats for summary cards
  const { data: stats } = useApplicationStats();

  const handleView = (id: string) => {
    navigate(`/validation/${id}`);
  };

  const handleNextPage = () => {
    if (data?.has_more) {
      setPage((p) => p + 1);
    }
  };

  const handlePrevPage = () => {
    if (page > 0) {
      setPage((p) => p - 1);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold">
            {t("validation.title", "Validation Queue")}
          </h1>
          <p className="text-muted-foreground">
            {t(
              "validation.subtitle",
              "Review and validate documents requiring human review"
            )}
          </p>
        </div>
      </div>

      {/* Summary Cards */}
      <div className="grid gap-4 md:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              {t("validation.queueTotal", "In Queue")}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{stats?.queue_count || 0}</div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              {t("validation.highConfidence", "High Confidence")}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="flex items-center gap-2">
              <div className="text-2xl font-bold text-green-600">
                {stats?.by_confidence_tier?.high || 0}
              </div>
              <CheckCircle className="h-5 w-5 text-green-500" />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              {t("validation.mediumConfidence", "Medium Confidence")}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="flex items-center gap-2">
              <div className="text-2xl font-bold text-yellow-600">
                {stats?.by_confidence_tier?.medium || 0}
              </div>
              <AlertTriangle className="h-5 w-5 text-yellow-500" />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              {t("validation.lowConfidence", "Low Confidence")}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="flex items-center gap-2">
              <div className="text-2xl font-bold text-red-600">
                {stats?.by_confidence_tier?.low || 0}
              </div>
              <XCircle className="h-5 w-5 text-red-500" />
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Filters and Table */}
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <CardTitle>
              {t("validation.pendingDocuments", "Pending Documents")}
            </CardTitle>
            <div className="flex items-center gap-2">
              <Filter className="h-4 w-4 text-muted-foreground" />
              <Select value={tierFilter} onValueChange={setTierFilter}>
                <SelectTrigger className="w-40">
                  <SelectValue
                    placeholder={t("validation.filterByTier", "Filter by tier")}
                  />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">
                    {t("common.all", "All Tiers")}
                  </SelectItem>
                  <SelectItem value="medium">
                    {t("validation.mediumOnly", "Medium Only")}
                  </SelectItem>
                  <SelectItem value="low">
                    {t("validation.lowOnly", "Low Only")}
                  </SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          {error ? (
            <div className="flex h-64 items-center justify-center text-red-500">
              <AlertTriangle className="mr-2 h-5 w-5" />
              {t("common.error", "Error loading data")}
            </div>
          ) : (
            <>
              <QueueTable
                applications={data?.applications || []}
                isLoading={isLoading}
                onView={handleView}
              />

              {/* Pagination */}
              {data && data.total > 0 && (
                <div className="mt-4 flex items-center justify-between">
                  <p className="text-sm text-muted-foreground">
                    {t("common.showing", "Showing")} {page * pageSize + 1}-
                    {Math.min((page + 1) * pageSize, data.total)}{" "}
                    {t("common.of", "of")} {data.total}
                  </p>
                  <div className="flex gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={handlePrevPage}
                      disabled={page === 0}
                    >
                      <ChevronLeft className="h-4 w-4" />
                      {t("common.previous", "Previous")}
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={handleNextPage}
                      disabled={!data.has_more}
                    >
                      {t("common.next", "Next")}
                      <ChevronRight className="h-4 w-4" />
                    </Button>
                  </div>
                </div>
              )}
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
