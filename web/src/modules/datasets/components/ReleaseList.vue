<script setup lang="ts">
import { ref } from 'vue';
import { http } from '../../../core/api/http';
import { can } from '../../../core/auth/session';
import { toastError } from '../../../core/feedback';
import { formatDateTime } from '../../../core/labels';
import { percent } from '../../models/domain/models';
import { donePercent, examNotes, lackingText, type Job, type Release } from '../domain/datasets';

const props = defineProps<{ datasetId: string; releases: Release[]; exams: Job[]; busy: boolean }>();
defineEmits<{ exam: [release: Release]; stop: [job: Job] }>();
const asking = ref(false);
const of = (release: Release) => props.exams.filter(exam => exam.releaseId === release.id);
const count = (release: Release, part: 'LEARN' | 'CHECK' | 'EXAM') => `${release.parts[part].pictures} ảnh, ${release.parts[part].sources} nguồn`;

async function download(release: Release) {
  asking.value = true;
  try {
    const { data } = await http.post<{ path: string }>(`/modelservice/releases/${release.id}/download`);
    const link = document.createElement('a');
    link.href = data.path; link.download = ''; link.click();
  } catch (cause) { toastError(cause); }
  finally { asking.value = false; }
}
</script>

<template>
  <article v-for="release in releases" :key="release.id" class="release">
    <header>
      <div><h3>Bản {{ release.number }}</h3><span class="muted small">{{ formatDateTime(release.createdAt) }}, {{ release.createdBy }}</span></div>
      <div v-if="can('Model.Manage')" class="page-actions">
        <button type="button" class="btn small" :disabled="asking" @click="download(release)"><i class="pi pi-download" aria-hidden="true" />Tải về</button>
        <RouterLink class="btn small" :to="{ path: '/trainings', query: { dataset: datasetId, release: release.id } }"><i class="pi pi-graduation-cap" aria-hidden="true" />Huấn luyện</RouterLink>
        <button type="button" class="btn small" :disabled="busy" @click="$emit('exam', release)"><i class="pi pi-check-square" aria-hidden="true" />Chấm model</button>
      </div>
    </header>
    <dl><div><dt>Phần học</dt><dd>{{ count(release, 'LEARN') }}</dd></div><div><dt>Phần chỉnh</dt><dd>{{ count(release, 'CHECK') }}</dd></div><div><dt>Phần thi</dt><dd>{{ count(release, 'EXAM') }}</dd></div></dl>
    <p v-for="line in [...lackingText(release), ...examNotes(of(release))]" :key="line" class="warn small"><i class="pi pi-exclamation-triangle" aria-hidden="true" /> {{ line }}</p>
    <div v-if="of(release).length" class="table-scroll"><table class="table stack">
      <thead><tr><th>Model đã chấm</th><th class="numeric">Tìm ra</th><th class="numeric">Báo đúng</th><th>Lúc</th></tr></thead>
      <tbody><tr v-for="exam in of(release)" :key="exam.id">
        <td data-label="Model"><span><strong>{{ exam.modelName }}</strong><br /><span class="muted small">Lấy khung chắc từ {{ Math.round(exam.confidence * 100) }}%</span></span></td>
        <template v-if="exam.result">
          <td class="numeric" data-label="Tìm ra"><span>{{ percent(exam.result.foundPercent) }}<br /><span class="muted small">{{ exam.result.found }}/{{ exam.result.real }} vật</span></span></td>
          <td class="numeric" data-label="Báo đúng"><span>{{ percent(exam.result.rightPercent) }}<br /><span class="muted small">{{ exam.result.found }}/{{ exam.result.said }} lần báo</span></span></td>
        </template>
        <td v-else colspan="2" data-label="Kết quả"><template v-if="exam.state === 'RUNNING'">Đang chấm {{ donePercent(exam) }}% <button v-if="can('Model.Manage')" type="button" class="link" @click="$emit('stop', exam)">Dừng</button></template><template v-else>{{ exam.state === 'STOPPED' ? 'Đã dừng giữa chừng' : exam.problem }}</template></td>
        <td data-label="Lúc">{{ formatDateTime(exam.finishedAt ?? exam.createdAt) }}</td>
      </tr></tbody>
    </table></div>
  </article>
</template>

<style scoped>
.release { padding: 12px; border-bottom: 1px solid var(--line); }
.release:last-child { border-bottom: 0; }
header { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 6px 14px; }
header > div:first-child { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 12px; }
dl { display: flex; flex-wrap: wrap; gap: 4px 26px; margin: 8px 0; }
dl div { display: flex; gap: 7px; } dt { color: var(--slate); } dd { margin: 0; font-weight: 700; }
.warn { margin-bottom: 6px; color: var(--warning); }
</style>
