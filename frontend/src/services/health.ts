import type { ReadinessResponse } from "@/types/health";

import { apiGet } from "./api-client";

/** Readiness of the backend's dependencies. A 503 still carries the per-component report. */
export function getReadiness(signal?: AbortSignal): Promise<ReadinessResponse> {
  return apiGet<ReadinessResponse>("/health/ready", { acceptStatuses: [503], signal });
}
