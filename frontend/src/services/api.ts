export class RequestError extends Error {
  constructor(message: string, readonly status: number) { super(message); }
}

export async function request<T>(route: string, payload: object, signal?: AbortSignal): Promise<T> {
  const response = await fetch(route, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });
  const data = await response.json();
  if (!response.ok) throw new RequestError(data.error || "The machine is unavailable. Try again.", response.status);
  return data;
}
