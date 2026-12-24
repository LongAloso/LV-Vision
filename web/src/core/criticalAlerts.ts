/** Which critical alerts still need someone's eyes. Pure, so it can be tested without a browser. */
import type { Alert } from './api/types';

/** Older ones stay in the alert list, but no longer cover every page. */
export const KEEP_DAYS = 7;
const MAX_REMEMBERED = 300;

const needsEyes = (alert: Alert) => alert.severity === 'CRITICAL' && alert.status === 'NEW';

/** Someone who starts handling an alert (any status but NEW) takes it off everybody's screen. */
export function withUpdate(alerts: Alert[], changed: Alert): Alert[] {
  const others = alerts.filter(item => item.id !== changed.id);
  return needsEyes(changed) ? [changed, ...others] : others;
}

/** Newest first. */
export function waiting(alerts: Alert[], seen: readonly string[], now: number): Alert[] {
  const oldest = now - KEEP_DAYS * 86400000;
  return alerts.filter(item => needsEyes(item) && !seen.includes(item.id) && Date.parse(item.detectedAt) >= oldest)
    .sort((a, b) => Date.parse(b.detectedAt) - Date.parse(a.detectedAt));
}

export const remember = (seen: readonly string[], id: string): string[] =>
  [...seen.filter(item => item !== id), id].slice(-MAX_REMEMBERED);
