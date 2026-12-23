import { ref } from 'vue';
import { errorText, http } from '../../../core/api/http';
import type { ReportSummary } from '../../../core/api/types';

export type ReportFilters = Partial<Record<'from' | 'to' | 'cameraId' | 'behaviorCode' | 'severity', string>>;

export function useReport() {
  const report = ref<ReportSummary | null>(null);
  const loading = ref(false); const error = ref('');
  /** The filters behind the numbers on screen, so an export always matches them. */
  const applied = ref('');
  let latest = 0;
  async function load(filters: ReportFilters = {}) {
    const turn = ++latest;
    const query = new URLSearchParams(Object.entries(filters).filter(([, value]) => value)).toString();
    loading.value = true;
    try {
      const { data } = await http.get<ReportSummary>(`/reportservice/statistics?${query}`);
      if (turn === latest) { report.value = data; applied.value = query; error.value = ''; }
    } catch (cause) { if (turn === latest) error.value = errorText(cause); }
    finally { if (turn === latest) loading.value = false; }
  }
  return { report, loading, error, applied, load };
}
