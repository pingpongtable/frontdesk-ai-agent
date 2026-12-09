export interface Health {
  status: string;
  version: string;
}

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

export function createApiClient(baseUrl: string, getToken?: () => string | null) {
  async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers);
    headers.set("Accept", "application/json");
    const token = getToken?.();
    if (token) headers.set("Authorization", `Bearer ${token}`);
    const res = await fetch(`${baseUrl}${path}`, { ...init, headers });
    if (!res.ok) throw new ApiError(res.status, await res.text());
    return (await res.json()) as T;
  }

  return {
    request,
    health: () => request<Health>("/health"),
  };
}

export type ApiClient = ReturnType<typeof createApiClient>;
