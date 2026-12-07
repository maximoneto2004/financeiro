import { get, request } from "../../lib/http";

export type ReportKind = "daily" | "weekly" | "monthly";

export interface ReportRun {
  id: number;
  kind: ReportKind;
  period_start: string;
  period_end: string;
  created_at: string;
  trigger: "manual" | "schedule";
  status: "saved" | "sent" | "error";
  sent_at: string | null;
  error: string | null;
  has_file: boolean;
}

export interface ReportsInfo {
  whatsapp_configured: boolean;
  auto: ReportKind[];
  daily_hour: number;
  weekly_day: string;
  weekly_hour: number;
  monthly_day: number;
  monthly_hour: number;
  runs: ReportRun[];
}

export const hubApi = {
  reports: () => get<ReportsInfo>("/api/reports"),
  generateReport: (kind: ReportKind, send: boolean, date?: string) =>
    request<ReportRun>("POST", `/api/reports/${kind}`, { body: { send, date: date ?? null } }),
  previewUrl: (kind: ReportKind, date?: string) =>
    `/api/reports/preview/${kind}${date ? `?date=${date}` : ""}`,
  pdfUrl: (id: number) => `/api/reports/${id}/pdf`,
};
