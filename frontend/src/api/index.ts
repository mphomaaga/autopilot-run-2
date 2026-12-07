import { withUnauthenticatedHandling } from "./client";
import type { ApiClient } from "./client";
import { createHttpApi } from "./http";
import { createMockApi } from "./mock";

// The real client (fetch on /api/...), unless the build sets VITE_USE_MOCK=true, which uses the
// in-memory mock. Any 401 NOT_AUTHENTICATED from either clears the session (auth/AuthContext.tsx).
export const api: ApiClient =
  import.meta.env.VITE_USE_MOCK === "true"
    ? withUnauthenticatedHandling(createMockApi())
    : createHttpApi();

export { ApiError, RequestFailedError } from "./client";
export type { ApiClient } from "./client";
export { messageFor } from "./errors";
export type * from "./types";
