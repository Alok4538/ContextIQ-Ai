// Mirrors backend/app/health/schemas.py

export interface ComponentStatus {
  status: "ok" | "error";
  latency_ms: number;
  detail: string | null;
}

export interface ReadinessResponse {
  status: "ok" | "degraded";
  checks: Record<string, ComponentStatus>;
}
