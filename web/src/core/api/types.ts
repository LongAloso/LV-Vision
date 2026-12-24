import type { Schedule } from '../schedule';

export interface Page<T> { items: T[]; page: number; pageSize: number; total: number }
export interface Camera {
  id: string; name: string; placeId: string | null; placeName?: string | null;
  isActive: boolean; targetFps: number; fps: number; p50Ms: number; p95Ms: number;
  workerId: string | null; statusUpdatedAt: string; referenceFrameUrl: string | null;
}
export interface Place { id: string; name: string; floor: string | null; description: string | null; plcDevice: string | null }
export interface Scenario {
  id: string; cameraId: string; behaviorCode: string; behaviorVersion: string;
  zoneId: string; zonePolygon: number[][]; zoneMode: 'ANY' | 'ALL';
  /** Size of the picture the zone was drawn on; null for zones from before this was kept. */
  frameWidth: number | null; frameHeight: number | null;
  /** Seconds before an alert; null uses the behaviour's default. */
  dwellSeconds: number | null;
  /** Hours the zone is watched; null is day and night. */
  schedule: Schedule | null;
  detectorUrl: string; enabled: boolean;
}
export interface DetectorCapability { behaviorCode: string; detectorUrl: string }
export interface Alert {
  id: string; title: string; cameraId: string; cameraName: string; placeId: string | null;
  placeName: string | null; behaviorCode: string; behaviorVersion: string; behaviorName: string;
  severity: 'INFO' | 'WARNING' | 'CRITICAL'; zoneId: string; confidence: number;
  posture: string; bbox: number[]; skeleton: number[][]; metrics: Record<string, unknown>;
  snapshotUrl: string; clipUrl: string | null; clipStatus: string; detectedAt: string;
  status: string; assignee: string | null; reason: string | null;
  remediations?: Remediation[];
}
export interface Remediation { id: string; alertId: string; description: string; person: string; result: string; createdAt: string }
export interface Behavior {
  id: string; code: string; nameVi: string; nameEn: string; detectTemplate: string;
  severity: 'INFO' | 'WARNING' | 'CRITICAL'; zoneType: string; version: string;
  isActive: boolean; isSystem: boolean; parameters: Record<string, unknown>;
}
export interface Notification { id: string; alertId: string; title: string; severity: string; createdAt: string; isRead: boolean }
/** The watcher outside the house that sends an email when this computer goes silent. */
export interface Outside { configured: boolean; problem: string | null; broken: string[]; lastSentAt: string | null }
export interface Health {
  outside: Outside;
  services: { name: string; status: string; detail: string; latencyMs: number | null }[];
  cameras: Camera[]; workers: { cameraId: string; state?: string; fps?: number }[];
  redisQueues: { name: string; length: number | null }[]; plcDevices: unknown[];
  resources: { scope: string; cpuPercent: number; memoryPercent: number; diskPercent: number; gpu: unknown };
  storage: { retentionDays: number; usedBytes: number; freeBytes: number; estimated30DayBytes: number | null; cleanupEnabled: boolean; expiredFiles?: number | null; expiredBytes?: number | null };
}
export interface ReportSummary {
  from: string; to: string; timezone: 'Asia/Ho_Chi_Minh'; total: number; open: number;
  critical: number; falsePositive: number;
  /** Alerts somebody closed or marked as wrong; the only ones that say how often the system is wrong. */
  handled: number;
  daily: { day: string; count: number }[];
  bySeverity: { severity: string; count: number }[];
  byStatus: { status: string; count: number }[];
  byBehavior: { code: string; name: string; count: number; handled: number; falsePositive: number }[];
  byCamera: { id: string; name: string; count: number; handled: number; falsePositive: number }[];
}
