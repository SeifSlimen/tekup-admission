/**
 * Validation Detail Page
 *
 * Shows document with matches for validation.
 * Allows officers to approve, correct, or reject matches.
 */

import { useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import {
  CheckCircle,
  XCircle,
  AlertTriangle,
  ArrowLeft,
  Check,
  X,
  Edit2,
  Save,
  RotateCcw,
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
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
import { Progress } from "@/components/ui/progress";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { useToast } from "@/hooks/use-toast";

import {
  useApplication,
  useMatchingResults,
  useValidateApplication,
  useSelectAlternative,
} from "@/api";
import type { MatchDetail, ConfidenceTier, MatchCandidate } from "@/api/types";

// Confidence tier styling
const tierColors: Record<ConfidenceTier, string> = {
  high: "bg-green-100 text-green-800",
  medium: "bg-yellow-100 text-yellow-800",
  low: "bg-red-100 text-red-800",
};

function ConfidenceBar({ confidence }: { confidence: number }) {
  const percentage = confidence * 100;
  let color = "bg-red-500";
  if (percentage >= 85) color = "bg-green-500";
  else if (percentage >= 60) color = "bg-yellow-500";

  return (
    <div className="flex items-center gap-2">
      <Progress value={percentage} className="h-2 w-24" />
      <span className="text-xs font-medium">{percentage.toFixed(1)}%</span>
    </div>
  );
}

interface MatchRowProps {
  match: MatchDetail;
  onSelectAlternative: (matchId: string, courseId: string) => void;
  isUpdating: boolean;
}

function MatchRow({ match, onSelectAlternative, isUpdating }: MatchRowProps) {
  const [showAlternatives, setShowAlternatives] = useState(false);

  return (
    <>
      <TableRow>
        <TableCell>
          <div className="max-w-xs">
            <p className="font-medium truncate">{match.source_value}</p>
            <p className="text-xs text-muted-foreground">{match.match_type}</p>
          </div>
        </TableCell>
        <TableCell>
          <div className="max-w-xs">
            <p className="font-medium truncate">
              {match.matched_value || "-"}
            </p>
            {match.matched_course_id && (
              <p className="text-xs text-muted-foreground">
                ID: {match.matched_course_id.slice(0, 8)}...
              </p>
            )}
          </div>
        </TableCell>
        <TableCell>
          <ConfidenceBar confidence={match.combined_confidence} />
        </TableCell>
        <TableCell>
          <Badge className={tierColors[match.confidence_tier]}>
            {match.confidence_tier}
          </Badge>
        </TableCell>
        <TableCell>
          {match.is_validated ? (
            <Badge variant="outline" className="text-green-600">
              <Check className="mr-1 h-3 w-3" />
              Validated
            </Badge>
          ) : match.was_corrected ? (
            <Badge variant="outline" className="text-blue-600">
              <Edit2 className="mr-1 h-3 w-3" />
              Corrected
            </Badge>
          ) : (
            <Badge variant="outline" className="text-gray-500">
              Pending
            </Badge>
          )}
        </TableCell>
        <TableCell>
          {match.alternatives.length > 0 && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setShowAlternatives(!showAlternatives)}
              disabled={isUpdating}
            >
              {showAlternatives ? "Hide" : "Show"} ({match.alternatives.length})
            </Button>
          )}
        </TableCell>
      </TableRow>

      {/* Alternatives row */}
      {showAlternatives && match.alternatives.length > 0 && (
        <TableRow className="bg-muted/30">
          <TableCell colSpan={6}>
            <div className="p-2">
              <p className="text-sm font-medium mb-2">Alternative Matches:</p>
              <div className="space-y-1">
                {match.alternatives.map((alt) => (
                  <div
                    key={alt.course_id}
                    className="flex items-center justify-between p-2 rounded bg-background border"
                  >
                    <div>
                      <p className="font-medium">{alt.title}</p>
                      <p className="text-xs text-muted-foreground">
                        {alt.program} • {(alt.similarity * 100).toFixed(1)}%
                        similarity
                      </p>
                    </div>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        onSelectAlternative(match.id, alt.course_id)
                      }
                      disabled={isUpdating}
                    >
                      Select
                    </Button>
                  </div>
                ))}
              </div>
            </div>
          </TableCell>
        </TableRow>
      )}
    </>
  );
}

export function ValidationDetail() {
  const { t } = useTranslation();
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { toast } = useToast();

  const [showApproveDialog, setShowApproveDialog] = useState(false);
  const [showRejectDialog, setShowRejectDialog] = useState(false);
  const [validationNotes, setValidationNotes] = useState("");

  // Fetch data
  const { data: application, isLoading: appLoading } = useApplication(id);
  const { data: matchingResults, isLoading: matchesLoading } =
    useMatchingResults(id);

  // Mutations
  const validateMutation = useValidateApplication();
  const selectAlternativeMutation = useSelectAlternative();

  const isLoading = appLoading || matchesLoading;
  const isUpdating =
    validateMutation.isPending || selectAlternativeMutation.isPending;

  const handleApprove = async () => {
    if (!id) return;

    try {
      await validateMutation.mutateAsync({
        id,
        validation: {
          approved: true,
          notes: validationNotes || undefined,
        },
      });
      toast({
        title: "Document Approved",
        description: "The document has been validated and approved.",
      });
      navigate("/validation");
    } catch (error) {
      toast({
        title: "Error",
        description: "Failed to approve document. Please try again.",
        variant: "destructive",
      });
    }
    setShowApproveDialog(false);
  };

  const handleReject = async () => {
    if (!id) return;

    try {
      await validateMutation.mutateAsync({
        id,
        validation: {
          approved: false,
          notes: validationNotes || undefined,
        },
      });
      toast({
        title: "Document Rejected",
        description: "The document has been rejected.",
      });
      navigate("/validation");
    } catch (error) {
      toast({
        title: "Error",
        description: "Failed to reject document. Please try again.",
        variant: "destructive",
      });
    }
    setShowRejectDialog(false);
  };

  const handleSelectAlternative = async (
    matchId: string,
    courseId: string
  ) => {
    if (!id) return;

    try {
      await selectAlternativeMutation.mutateAsync({
        documentId: id,
        matchId,
        courseId,
      });
      toast({
        title: "Match Updated",
        description: "The alternative match has been selected.",
      });
    } catch (error) {
      toast({
        title: "Error",
        description: "Failed to update match. Please try again.",
        variant: "destructive",
      });
    }
  };

  if (isLoading) {
    return (
      <div className="flex h-96 items-center justify-center">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  if (!application) {
    return (
      <div className="flex h-96 flex-col items-center justify-center">
        <AlertTriangle className="mb-4 h-12 w-12 text-yellow-500" />
        <p className="text-lg font-medium">Document not found</p>
        <Button
          variant="outline"
          className="mt-4"
          onClick={() => navigate("/validation")}
        >
          <ArrowLeft className="mr-2 h-4 w-4" />
          Back to Queue
        </Button>
      </div>
    );
  }

  const matches = matchingResults?.matches || [];
  const summary = matchingResults?.summary;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-4">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => navigate("/validation")}
          >
            <ArrowLeft className="mr-2 h-4 w-4" />
            Back
          </Button>
          <div>
            <h1 className="text-2xl font-bold">
              {application.original_filename}
            </h1>
            <p className="text-muted-foreground">
              Uploaded {new Date(application.created_at).toLocaleString()}
            </p>
          </div>
        </div>
        <div className="flex gap-2">
          <Button
            variant="outline"
            onClick={() => setShowRejectDialog(true)}
            disabled={isUpdating}
          >
            <X className="mr-2 h-4 w-4" />
            Reject
          </Button>
          <Button onClick={() => setShowApproveDialog(true)} disabled={isUpdating}>
            <Check className="mr-2 h-4 w-4" />
            Approve
          </Button>
        </div>
      </div>

      {/* Document Info */}
      <div className="grid gap-4 md:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Status
            </CardTitle>
          </CardHeader>
          <CardContent>
            <Badge
              className={
                application.status === "needs_review"
                  ? "bg-yellow-100 text-yellow-800"
                  : "bg-gray-100"
              }
            >
              {application.status}
            </Badge>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Overall Confidence
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="flex items-center gap-2">
              <span className="text-2xl font-bold">
                {application.overall_confidence
                  ? (application.overall_confidence * 100).toFixed(1)
                  : "-"}
                %
              </span>
              {application.confidence_tier && (
                <Badge className={tierColors[application.confidence_tier]}>
                  {application.confidence_tier}
                </Badge>
              )}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Total Matches
            </CardTitle>
          </CardHeader>
          <CardContent>
            <span className="text-2xl font-bold">
              {summary?.total_matches || 0}
            </span>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Needs Review
            </CardTitle>
          </CardHeader>
          <CardContent>
            <span className="text-2xl font-bold">
              {(summary?.by_tier?.medium || 0) + (summary?.by_tier?.low || 0)}
            </span>
          </CardContent>
        </Card>
      </div>

      {/* Matches Table */}
      <Card>
        <CardHeader>
          <CardTitle>Extracted Matches</CardTitle>
        </CardHeader>
        <CardContent>
          {matches.length === 0 ? (
            <div className="flex h-32 items-center justify-center text-muted-foreground">
              No matches found for this document.
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Extracted Text</TableHead>
                  <TableHead>Matched Course</TableHead>
                  <TableHead>Confidence</TableHead>
                  <TableHead>Tier</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Alternatives</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {matches.map((match) => (
                  <MatchRow
                    key={match.id}
                    match={match}
                    onSelectAlternative={handleSelectAlternative}
                    isUpdating={isUpdating}
                  />
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      {/* Approve Dialog */}
      <Dialog open={showApproveDialog} onOpenChange={setShowApproveDialog}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Approve Document</DialogTitle>
            <DialogDescription>
              This will mark the document as approved and complete the
              validation process.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4">
            <div>
              <Label htmlFor="notes">Notes (optional)</Label>
              <Textarea
                id="notes"
                placeholder="Add any notes about this validation..."
                value={validationNotes}
                onChange={(e) => setValidationNotes(e.target.value)}
              />
            </div>
          </div>
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setShowApproveDialog(false)}
            >
              Cancel
            </Button>
            <Button onClick={handleApprove} disabled={validateMutation.isPending}>
              {validateMutation.isPending ? (
                <LoadingSpinner size="sm" className="mr-2" />
              ) : (
                <Check className="mr-2 h-4 w-4" />
              )}
              Approve
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Reject Dialog */}
      <Dialog open={showRejectDialog} onOpenChange={setShowRejectDialog}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Reject Document</DialogTitle>
            <DialogDescription>
              This will mark the document as rejected. Please provide a reason.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4">
            <div>
              <Label htmlFor="reject-notes">Reason for rejection</Label>
              <Textarea
                id="reject-notes"
                placeholder="Explain why this document is being rejected..."
                value={validationNotes}
                onChange={(e) => setValidationNotes(e.target.value)}
                required
              />
            </div>
          </div>
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setShowRejectDialog(false)}
            >
              Cancel
            </Button>
            <Button
              variant="destructive"
              onClick={handleReject}
              disabled={validateMutation.isPending}
            >
              {validateMutation.isPending ? (
                <LoadingSpinner size="sm" className="mr-2" />
              ) : (
                <X className="mr-2 h-4 w-4" />
              )}
              Reject
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
