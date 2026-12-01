export const SESSION_EXPIRED = 'vip:session-expired';

export async function apiFetch(input: RequestInfo | URL, init?: RequestInit) {
  const response = await fetch(input, { ...init, credentials: 'same-origin' });
  if (response.status === 401) window.dispatchEvent(new Event(SESSION_EXPIRED));
  return response;
}
