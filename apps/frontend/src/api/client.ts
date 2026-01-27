/**
 * API Client Configuration
 *
 * Centralized axios instance with auth interceptors and base URL configuration.
 */

import axios, { AxiosError, AxiosRequestConfig, AxiosResponse } from "axios";

// API base URL from environment or default
const API_BASE_URL = import.meta.env.VITE_API_URL || "/api/v1";

// Create axios instance
export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    "Content-Type": "application/json",
  },
  timeout: 30000,
});

// Request interceptor to add auth token
apiClient.interceptors.request.use(
  (config) => {
    // Get token from memory (Keycloak stores it)
    const token = sessionStorage.getItem("kc_token");
    if (token && config.headers) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Response interceptor for error handling
apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    if (error.response?.status === 401) {
      // Token expired - trigger re-login
      // Keycloak will handle this via the AuthProvider
      console.warn("Authentication token expired");
    }
    return Promise.reject(error);
  }
);

// Generic API response types
export interface ApiResponse<T> {
  data: T;
  message?: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  skip: number;
  limit: number;
  has_more: boolean;
}

export interface ApiError {
  detail: string;
  status_code: number;
}

// Helper to extract error message
export function getErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const axiosError = error as AxiosError<ApiError>;
    return axiosError.response?.data?.detail || axiosError.message;
  }
  if (error instanceof Error) {
    return error.message;
  }
  return "An unexpected error occurred";
}

export default apiClient;
