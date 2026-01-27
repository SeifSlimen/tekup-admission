/**
 * Matching API Hooks
 *
 * TanStack Query hooks for matching operations.
 */

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import apiClient from "./client";
import type {
  MatchingResultsResponse,
  MatchDetail,
  MatchingStats,
  CourseSearchResult,
} from "./types";
import { applicationKeys } from "./applications";

// Query keys
export const matchingKeys = {
  all: ["matching"] as const,
  results: (documentId: string) =>
    [...matchingKeys.all, "results", documentId] as const,
  match: (documentId: string, matchId: string) =>
    [...matchingKeys.all, "match", documentId, matchId] as const,
  stats: () => [...matchingKeys.all, "stats"] as const,
  search: (query: string) => [...matchingKeys.all, "search", query] as const,
};

// ===================
// Query Hooks
// ===================

export function useMatchingResults(documentId: string | undefined) {
  return useQuery({
    queryKey: matchingKeys.results(documentId || ""),
    queryFn: async () => {
      const { data } = await apiClient.get<MatchingResultsResponse>(
        `/matching/${documentId}/results`
      );
      return data;
    },
    enabled: !!documentId,
  });
}

export function useMatchDetail(
  documentId: string | undefined,
  matchId: string | undefined
) {
  return useQuery({
    queryKey: matchingKeys.match(documentId || "", matchId || ""),
    queryFn: async () => {
      const { data } = await apiClient.get<MatchDetail>(
        `/matching/${documentId}/match/${matchId}`
      );
      return data;
    },
    enabled: !!documentId && !!matchId,
  });
}

export function useMatchingStats() {
  return useQuery({
    queryKey: matchingKeys.stats(),
    queryFn: async () => {
      const { data } = await apiClient.get<MatchingStats>("/matching/stats");
      return data;
    },
    staleTime: 60 * 1000,
  });
}

export function useCourseSearch(query: string, program?: string) {
  return useQuery({
    queryKey: matchingKeys.search(query),
    queryFn: async () => {
      const { data } = await apiClient.post<{
        query: string;
        results: CourseSearchResult[];
        total: number;
      }>("/matching/search/courses", null, {
        params: { query, program, limit: 10 },
      });
      return data.results;
    },
    enabled: query.length >= 2,
    staleTime: 5 * 60 * 1000, // Cache search results for 5 minutes
  });
}

// ===================
// Mutation Hooks
// ===================

export function useRunMatching() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({
      documentId,
      force = false,
    }: {
      documentId: string;
      force?: boolean;
    }) => {
      const { data } = await apiClient.post(
        `/matching/${documentId}/run`,
        null,
        { params: { force } }
      );
      return data;
    },
    onSuccess: (_, { documentId }) => {
      queryClient.invalidateQueries({
        queryKey: matchingKeys.results(documentId),
      });
      queryClient.invalidateQueries({
        queryKey: applicationKeys.detail(documentId),
      });
    },
  });
}

export function useSelectAlternative() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({
      documentId,
      matchId,
      courseId,
    }: {
      documentId: string;
      matchId: string;
      courseId: string;
    }) => {
      const { data } = await apiClient.post(
        `/matching/${documentId}/match/${matchId}/select-alternative`,
        null,
        { params: { course_id: courseId } }
      );
      return data;
    },
    onSuccess: (_, { documentId, matchId }) => {
      queryClient.invalidateQueries({
        queryKey: matchingKeys.results(documentId),
      });
      queryClient.invalidateQueries({
        queryKey: matchingKeys.match(documentId, matchId),
      });
      queryClient.invalidateQueries({
        queryKey: applicationKeys.detail(documentId),
      });
    },
  });
}

export function useSubmitCorrection() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({
      matchId,
      correctedCourseId,
      correctedValue,
      notes,
    }: {
      matchId: string;
      correctedCourseId?: string;
      correctedValue?: string;
      notes?: string;
    }) => {
      const { data } = await apiClient.post("/matching/corrections", {
        match_id: matchId,
        corrected_course_id: correctedCourseId,
        corrected_value: correctedValue,
        notes,
      });
      return data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: matchingKeys.all });
      queryClient.invalidateQueries({ queryKey: applicationKeys.all });
    },
  });
}
