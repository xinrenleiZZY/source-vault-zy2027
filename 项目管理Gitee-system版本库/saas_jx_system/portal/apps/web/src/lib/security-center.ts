import { api } from "@/lib/api";

export interface SecurityPolicy {
  tenant_id: number | null;
  enforce_initial_password: boolean;
  password_min_length: number;
  password_max_length: number;
  password_expire_days: number | null;
  user_lock_failures: number;
  ip_lock_failures: number;
  user_lock_minutes: number;
  ip_lock_minutes: number;
  reminder_channels: string[];
  status: "enabled" | "disabled";
  is_default: boolean;
  updated_at?: string | null;
  updated_by?: number | null;
}

export interface SecurityCase {
  id: number;
  case_no: string;
  tenant_id: number;
  case_type: string;
  severity: "info" | "warning" | "error" | "critical";
  target_type: "user" | "ip" | "session" | "system";
  target_id: string;
  target_label?: string | null;
  reason: string;
  status: "open" | "resolved" | "expired";
  occurred_at: string;
  expires_at?: string | null;
  resolved_at?: string | null;
  resolved_by?: number | null;
  resolution?: string | null;
  metadata?: Record<string, unknown>;
}

export const securityCenterApi = {
  async policy(): Promise<SecurityPolicy> {
    const response = await api.get<{ policy: SecurityPolicy }>(
      "/api/v1/iam/security/policy"
    );
    return response.policy;
  },

  async updatePolicy(policy: SecurityPolicy): Promise<SecurityPolicy> {
    const response = await api.put<{ policy: SecurityPolicy }>(
      "/api/v1/iam/security/policy",
      {
        enforce_initial_password: true,
        password_min_length: policy.password_min_length,
        password_max_length: policy.password_max_length,
        password_expire_days: policy.password_expire_days,
        user_lock_failures: policy.user_lock_failures,
        ip_lock_failures: policy.ip_lock_failures,
        user_lock_minutes: policy.user_lock_minutes,
        ip_lock_minutes: policy.ip_lock_minutes,
        reminder_channels: policy.reminder_channels,
      }
    );
    return response.policy;
  },

  async events(params: URLSearchParams): Promise<SecurityCase[]> {
    const response = await api.get<{ items: SecurityCase[] }>(
      `/api/v1/iam/security/events?${params.toString()}`
    );
    return response.items || [];
  },

  async resolve(id: number, resolution: string): Promise<void> {
    await api.post(`/api/v1/iam/security/events/${id}/resolve`, {
      resolution,
    });
  },

  async unlock(
    targetType: "user" | "ip",
    targetValue: string,
    reason: string
  ): Promise<void> {
    await api.post("/api/v1/iam/security/locks/unlock", {
      target_type: targetType,
      target_value: targetValue,
      reason,
    });
  },
};
