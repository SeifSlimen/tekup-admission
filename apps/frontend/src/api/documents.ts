/**
 * Documents API Hooks
 *
 * TanStack Query hooks for document upload and management.
 */

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import apiClient from "./client";
import type { DocumentUploadResponse, DocumentPage } from "./types";
import { applicationKeys } from "./applications";

// Query keys
export const documentKeys = {
  all: ["documents"] as const,
  pages: (documentId: string) =>
    [...documentKeys.all, "pages", documentId] as const,
  page: (documentId: string, pageNumber: number) =>
    [...documentKeys.pages(documentId), pageNumber] as const,
  preview: (documentId: string) =>
    [...documentKeys.all, "preview", documentId] as const,
};

// ===================
// Query Hooks
// ===================

export function useDocumentPages(documentId: string | undefined) {
  return useQuery({
    queryKey: documentKeys.pages(documentId || ""),
    queryFn: async () => {
      const { data } = await apiClient.get<{ pages: DocumentPage[] }>(
        `/documents/${documentId}/pages`
      );
      return data.pages;
    },
    enabled: !!documentId,
  });
}

export function useDocumentPreviewUrl(documentId: string | undefined) {
  return useQuery({
    queryKey: documentKeys.preview(documentId || ""),
    queryFn: async () => {
      const { data } = await apiClient.get<{ url: string; expires_at: string }>(
        `/documents/${documentId}/preview-url`
      );
      return data.url;
    },
    enabled: !!documentId,
    staleTime: 5 * 60 * 1000, // URLs are valid for some time
  });
}

// ===================
// Mutation Hooks
// ===================

export function useUploadDocument() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({
      file,
      documentType,
      onProgress,
    }: {
      file: File;
      documentType?: string;
      onProgress?: (progress: number) => void;
    }) => {
      const formData = new FormData();
      formData.append("file", file);
      if (documentType) {
        formData.append("document_type", documentType);
      }

      const { data } = await apiClient.post<DocumentUploadResponse>(
        "/documents/upload",
        formData,
        {
          headers: {
            "Content-Type": "multipart/form-data",
          },
          onUploadProgress: (progressEvent) => {
            if (onProgress && progressEvent.total) {
              const progress = Math.round(
                (progressEvent.loaded * 100) / progressEvent.total
              );
              onProgress(progress);
            }
          },
        }
      );
      return data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: applicationKeys.all });
    },
  });
}

export function useReprocessDocument() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (documentId: string) => {
      const { data } = await apiClient.post(
        `/documents/${documentId}/reprocess`
      );
      return data;
    },
    onSuccess: (_, documentId) => {
      queryClient.invalidateQueries({
        queryKey: applicationKeys.detail(documentId),
      });
      queryClient.invalidateQueries({ queryKey: documentKeys.pages(documentId) });
    },
  });
}

export function useDeleteDocument() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (documentId: string) => {
      await apiClient.delete(`/documents/${documentId}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: applicationKeys.all });
    },
  });
}
