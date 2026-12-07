import { withUnauthenticatedHandling } from "./client";
import type { ApiClient } from "./client";
import { createMockApi } from "./mock";

// Until the switch-over issue, `api` is always the in-memory mock. Any 401 NOT_AUTHENTICATED
// from it clears the session (see auth/AuthContext.tsx).
export const api: ApiClient = withUnauthenticatedHandling(createMockApi());

export { ApiError } from "./client";
export type { ApiClient } from "./client";
export { messageFor } from "./errors";
export type * from "./types";
