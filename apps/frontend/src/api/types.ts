/**
 * API Type Definitions
 *
 * TypeScript interfaces matching the backend Pydantic schemas.
 */

// ===================
// Common Types
// ===================

export type ConfidenceTier = "high" | "medium" | "low";

export type DocumentStatus =
  | "uploaded"
  | "queued"
  | "processing"
  | "needs_review"
  | "approved"
  | "rejected"
  | "failed"
  | "unprocessable";

// ===================
// Application Types
// ===================

export interface ApplicationSummary {
  id: string;
  filename: string;
  original_filename: string;
  status: DocumentStatus;
  confidence_tier: ConfidenceTier | null;
  overall_confidence: number | null;
  created_at: string;
  created_by: string;
  assigned_to: string | null;
  document_type: string | null;
  page_count: number | null;
  match_count: number;
  needs_review: boolean;
}

export interface ApplicationListResponse {
  applications: ApplicationSummary[];
  total: number;
  skip: number;
  limit: number;
  has_more: boolean;
}

export interface ExtractionSummary {
  id: string;
  field_type: string;
  field_value: string;
  normalized_value: string | null;
  page_number: number | null;
  bounding_box: BoundingBox | null;
  ocr_confidence: number;
}

export interface BoundingBox {
  x: number;
  y: number;
  width: number;
  height: number;
  page?: number;
}

export interface MatchSummary {
  id: string;
  match_type: string;
  source_value: string;
  matched_value: string | null;
  similarity_score: number;
  combined_confidence: number;
  confidence_tier: ConfidenceTier;
  is_validated: boolean;
  was_corrected: boolean;
  alternatives_count: number;
}

export interface ApplicationDetail {
  id: string;
  filename: string;
  original_filename: string;
  content_type: string;
  file_size: number;
  storage_bucket: string;
  storage_key: string;
  status: DocumentStatus;
  confidence_tier: ConfidenceTier | null;
  overall_confidence: number | null;
  created_at: string;
  updated_at: string;
  created_by: string;
  assigned_to: string | null;
  document_type: string | null;
  page_count: number | null;
  language: string | null;
  error_message: string | null;
  error_code: string | null;
  extractions: ExtractionSummary[];
  matches: MatchSummary[];
}

export interface ApplicationStats {
  total_documents: number;
  by_status: Record<string, number>;
  by_confidence_tier: Record<string, number>;
  queue_count: number;
  automation_rate: number;
  processed_today: number;
}

export interface ValidationRequest {
  approved: boolean;
  notes?: string;
  corrected_matches?: MatchCorrection[];
}

export interface MatchCorrection {
  match_id: string;
  corrected_value?: string;
  corrected_reference_id?: string;
}

// ===================
// Matching Types
// ===================

export interface MatchCandidate {
  course_id: string;
  title: string;
  course_code: string | null;
  program: string;
  similarity: number;
  rank: number;
}

export interface MatchDetail {
  id: string;
  document_id: string;
  extraction_id: string | null;
  match_type: string;
  source_value: string;
  matched_value: string | null;
  matched_course_id: string | null;
  similarity_score: number;
  combined_confidence: number;
  confidence_tier: ConfidenceTier;
  score_ocr: number | null;
  score_semantic: number | null;
  score_history: number | null;
  is_validated: boolean;
  is_verified: boolean;
  was_corrected: boolean;
  alternatives: MatchCandidate[];
  created_at: string;
}

export interface MatchingResultsResponse {
  document_id: string;
  status: string;
  overall_confidence: number | null;
  confidence_tier: ConfidenceTier | null;
  matches: MatchDetail[];
  summary: {
    total_matches: number;
    avg_confidence: number;
    by_tier: Record<ConfidenceTier, number>;
    needs_review: boolean;
  };
}

export interface MatchingStats {
  total_matches: number;
  by_tier: Record<string, number>;
  validated_count: number;
  corrected_count: number;
  correction_rate: number;
  avg_confidence: number;
  accuracy_rate: number;
}

// ===================
// Document Types
// ===================

export interface DocumentUploadResponse {
  id: string;
  filename: string;
  status: DocumentStatus;
  message: string;
}

export interface DocumentPage {
  page_number: number;
  image_url: string;
  ocr_text: string | null;
  ocr_confidence: number | null;
}

// ===================
// Correction Types
// ===================

export interface CorrectionSummary {
  id: string;
  original_text: string;
  corrected_text: string | null;
  corrected_course_title: string | null;
  correction_type: string;
  field_type: string;
  program: string | null;
  usage_count: number;
  is_verified: boolean;
  created_at: string;
}

export interface CorrectionStats {
  total_corrections: number;
  total_uses: number;
  avg_uses: number;
  verified_count: number;
  used_count: number;
}

export interface AdminThresholds {
  id: string;
  program: string | null;
  field_type: string | null;
  threshold_high: number;
  threshold_medium: number;
  correction_auto_apply: number;
  correction_boost_min: number;
  correction_boost_max: number;
  correction_boost_value: number;
  audit_sample_rate: number;
}

// ===================
// Curriculum Types
// ===================

export interface ReferenceCourse {
  id: string;
  title: string;
  course_code: string | null;
  program: string;
  credits: number | null;
  description: string | null;
  is_active: boolean;
}

export interface CourseSearchResult {
  id: string;
  title: string;
  code: string | null;
  program: string;
  similarity: number;
}
