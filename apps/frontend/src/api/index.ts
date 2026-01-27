/**
 * API Module Index
 *
 * Re-exports all API hooks and types for convenient imports.
 */

// Client
export { default as apiClient, getErrorMessage } from "./client";

// Types
export type * from "./types";

// Application hooks
export {
  applicationKeys,
  useApplications,
  useValidationQueue,
  useApplication,
  useApplicationStats,
  useUpdateApplication,
  useValidateApplication,
  useAssignApplication,
  useDeleteApplication,
} from "./applications";

// Matching hooks
export {
  matchingKeys,
  useMatchingResults,
  useMatchDetail,
  useMatchingStats,
  useCourseSearch,
  useRunMatching,
  useSelectAlternative,
  useSubmitCorrection,
} from "./matching";

// Document hooks
export {
  documentKeys,
  useDocumentPages,
  useDocumentPreviewUrl,
  useUploadDocument,
  useReprocessDocument,
  useDeleteDocument,
} from "./documents";
