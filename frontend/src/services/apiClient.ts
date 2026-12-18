export const API_BASE = '/api';

export type ApiErrorBody = {
  detail?: string;
  log_id?: string;
  error?: {
    message?: string;
    log_id?: string;
  };
};

export class ApiError extends Error {
  log_id?: string;
  status?: number;

  constructor(message: string, status?: number, log_id?: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.log_id = log_id;
  }
}

export async function request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const url = `${API_BASE}${endpoint}`;
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  };

  const response = await fetch(url, { ...options, headers });

  if (response.status === 204) {
    return {} as T;
  }

  let data: unknown = {};
  try {
    data = await response.json();
  } catch {
    // Empty or non-JSON body
  }

  if (!response.ok) {
    const errBody = (typeof data === 'object' && data !== null ? data : {}) as ApiErrorBody;
    const errorMsg = errBody.detail || errBody.error?.message || response.statusText || 'An error occurred';
    const logId = errBody.log_id || errBody.error?.log_id;
    throw new ApiError(errorMsg, response.status, logId);
  }

  return data as T;
}
