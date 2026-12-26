// The launch token arrives after the # of the address. It is moved to sessionStorage so that F5 still works.
const KEY = "launch";
const fromAddress = window.location.hash.slice(1);
if (fromAddress) {
  sessionStorage.setItem(KEY, fromAddress);
  history.replaceState(null, "", "/");
}
const launchToken = sessionStorage.getItem(KEY) ?? "";

let session = "";
let onLocked: () => void = () => {};
let onLoggedOut: () => void = () => {};

export function setSession(token: string) {
  session = token;
}

export function onSessionChange(locked: () => void, loggedOut: () => void) {
  onLocked = locked;
  onLoggedOut = loggedOut;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
  ) {
    super(code);
  }
}

async function send(method: string, path: string, body?: unknown): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: {
        Authorization: `Bearer ${launchToken}`,
        "X-Session": session,
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "app_not_answering");
  }
  if (response.ok) return response;
  const code = ((await response.json().catch(() => ({}))) as { error?: string }).error ?? "internal_error";
  if (code === "session_locked") onLocked();
  if (code === "not_logged_in") onLoggedOut();
  throw new ApiError(response.status, code);
}

export async function get<T>(path: string): Promise<T> {
  return (await (await send("GET", path)).json()) as T;
}

export async function post<T = void>(path: string, body?: unknown): Promise<T> {
  const response = await send("POST", path, body);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export async function patch(path: string, body: unknown): Promise<void> {
  await send("PATCH", path, body);
}

export async function download(path: string, filename: string): Promise<void> {
  const url = URL.createObjectURL(await (await send("GET", path)).blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/** A download that the server only makes on request (POST). */
export async function fetchAndSave(path: string, filename: string): Promise<void> {
  const url = URL.createObjectURL(await (await send("POST", path)).blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
