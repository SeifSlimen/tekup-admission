/**
 * Applications API Hooks
 *
 * TanStack Query hooks for application (document) management.
 */

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import apiClient from "./client";
import type {
  ApplicationListResponse,
  ApplicationDetail,
  ApplicationStats,
  ValidationRequest,
} from "./types";

// Query keys
export const applicationKeys = {
  all: ["applications"] as const,
  lists: () => [...applicationKeys.all, "list"] as const,
  list: (filters: Record<string, unknown>) =>
    [...applicationKeys.lists(), filters] as const,
  queue: (filters: Record<string, unknown>) =>
    [...applicationKeys.all, "queue", filters] as const,
  details: () => [...applicationKeys.all, "detail"] as const,
  detail: (id: string) => [...applicationKeys.details(), id] as const,
  stats: () => [...applicationKeys.all, "stats"] as const,
};

// ===================
// Query Hooks
// ===================

interface ListApplicationsParams {
  skip?: number;
  limit?: number;
  status?: string;
  confidence_tier?: string;
  assigned_to?: string;
  created_by?: string;
  needs_review?: boolean;
  search?: string;
}

export function useApplications(params: ListApplicationsParams = {}) {
  return useQuery({
    queryKey: applicationKeys.list(params),
    queryFn: async () => {
      const { data } = await apiClient.get<ApplicationListResponse>(
        "/applications",
        { params }
      );
      return data;
    },
  });
}

export function useValidationQueue(
  params: { skip?: number; limit?: number; confidence_tier?: string } = {}
) {
  return useQuery({
    queryKey: applicationKeys.queue(params),
    queryFn: async () => {
      const { data } = await apiClient.get<ApplicationListResponse>(
        "/applications/queue",
        { params }
      );
      return data;
    },
    // Refetch every 30 seconds for queue updates
    refetchInterval: 30000,
  });
}

export function useApplication(id: string | undefined) {
  return useQuery({
    queryKey: applicationKeys.detail(id || ""),
    queryFn: async () => {
      const { data } = await apiClient.get<ApplicationDetail>(
        `/applications/${id}`
      );
      return data;
    },
    enabled: !!id,
  });
}

export function useApplicationStats() {
  return useQuery({
    queryKey: applicationKeys.stats(),
    queryFn: async () => {
      const { data } = await apiClient.get<ApplicationStats>(
        "/applications/stats"
      );
      return data;
    },
    // Cache for 1 minute
    staleTime: 60 * 1000,
  });
}

// ===================
// Mutation Hooks
// ===================

export function useUpdateApplication() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({
      id,
      update,
    }: {
      id: string;
      update: { assigned_to?: string; document_type?: string; status?: string };
    }) => {
      const { data } = await apiClient.patch(`/applications/${id}`, update);
      return data;
    },
    onSuccess: (_, { id }) => {
      queryClient.invalidateQueries({ queryKey: applicationKeys.detail(id) });
      queryClient.invalidateQueries({ queryKey: applicationKeys.lists() });
    },
  });
}

export function useValidateApplication() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({
      id,
      validation,
    }: {
      id: string;
      validation: ValidationRequest;
    }) => {
      const { data } = await apiClient.post(
        `/applications/${id}/validate`,
        validation
      );
      return data;
    },
    onSuccess: (_, { id }) => {
      queryClient.invalidateQueries({ queryKey: applicationKeys.detail(id) });
      queryClient.invalidateQueries({ queryKey: applicationKeys.lists() });
      queryClient.invalidateQueries({ queryKey: applicationKeys.queue({}) });
      queryClient.invalidateQueries({ queryKey: applicationKeys.stats() });
    },
  });
}

export function useAssignApplication() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({ id, assignee }: { id: string; assignee: string }) => {
      const { data } = await apiClient.post(
        `/applications/${id}/assign`,
        null,
        { params: { assignee } }
      );
      return data;
    },
    onSuccess: (_, { id }) => {
      queryClient.invalidateQueries({ queryKey: applicationKeys.detail(id) });
      queryClient.invalidateQueries({ queryKey: applicationKeys.lists() });
    },
  });
}

export function useDeleteApplication() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (id: string) => {
      await apiClient.delete(`/applications/${id}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: applicationKeys.all });
    },
  });
}
