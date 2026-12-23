/** Behaviour thresholds as name and value rows, so nobody has to write JSON for a simple change. */
export interface ParameterRow { key: string; value: string }

const names: Record<string, string> = {
  hipMaxDeg: 'Góc hông lớn nhất (độ)', kneeMaxDeg: 'Góc gối lớn nhất (độ)',
};
export const parameterName = (key: string) => names[key] || '';

const parse = (text: string): unknown => { try { return JSON.parse(text); } catch { return text; } };
export function toRows(parameters: Record<string, unknown>): ParameterRow[] {
  return Object.entries(parameters).map(([key, value]) =>
    ({ key, value: typeof value === 'string' && typeof parse(value) === 'string' && !value.startsWith('"') ? value : JSON.stringify(value) }));
}
export function fromRows(rows: ParameterRow[]): Record<string, unknown> {
  const result: Record<string, unknown> = {};
  for (const row of rows) {
    const key = row.key.trim();
    if (!key && !row.value.trim()) continue;
    if (!key) throw new Error('Có tham số chưa đặt tên.');
    if (Object.hasOwn(result, key)) throw new Error(`Tham số ${key} bị trùng.`);
    // People here type decimals with a comma.
    result[key] = parse(/^-?\d+,\d+$/.test(row.value.trim()) ? row.value.trim().replace(',', '.') : row.value.trim());
  }
  return result;
}
export function fromJson(text: string): Record<string, unknown> {
  let value: unknown;
  try { value = JSON.parse(text); } catch { throw new Error('JSON chưa đúng cú pháp. Kiểm tra dấu ngoặc và dấu phẩy.'); }
  if (!value || Array.isArray(value) || typeof value !== 'object') throw new Error('JSON phải là một nhóm tên và giá trị, đặt trong dấu { }.');
  return value as Record<string, unknown>;
}
