<script setup lang="ts">
/** The exam of the new version next to the one that was in use, on the same pictures. */
import { computed } from 'vue';
import { percent } from '../../models/domain/models';
import { FEW } from '../../datasets/domain/datasets';
import { verdict, type ExamResult, type Training } from '../domain/trainings';

const props = defineProps<{ item: Training }>();
const rows = computed(() => [props.item.exam, props.item.before].filter((exam): exam is ExamResult => !!exam));
</script>

<template>
  <div v-if="item.exam" class="result">
    <p><strong>{{ verdict(item) }}</strong> <span v-if="item.exam.real < FEW" class="muted">Phần thi mới có {{ item.exam.real }} vật nên điểm còn dao động nhiều.</span></p>
    <div class="table-scroll"><table class="table stack">
      <thead><tr><th>Model</th><th class="numeric">Tìm ra</th><th class="numeric">Báo đúng</th><th class="numeric">Lấy khung chắc từ</th></tr></thead>
      <tbody><tr v-for="(exam, index) in rows" :key="index">
        <td data-label="Model"><span><strong>{{ exam.modelName }}</strong><br /><span class="muted small">{{ index ? 'Bản đang chọn lúc đó' : 'Bản vừa học xong' }}</span></span></td>
        <td class="numeric" data-label="Tìm ra"><span>{{ percent(exam.foundPercent) }}<br /><span class="muted small">{{ exam.found }}/{{ exam.real }} vật</span></span></td>
        <td class="numeric" data-label="Báo đúng"><span>{{ percent(exam.rightPercent) }}<br /><span class="muted small">{{ exam.found }}/{{ exam.said }} lần báo</span></span></td>
        <td class="numeric" data-label="Lấy khung chắc từ">{{ Math.round(exam.confidence * 100) }}%</td></tr></tbody>
    </table></div>
    <details><summary class="link">Điểm của từng loại và từng nơi</summary>
      <div class="table-scroll"><table class="table stack">
        <thead><tr><th>Loại hoặc nơi chụp</th><th class="numeric">Tìm ra</th><th class="numeric">Báo đúng</th></tr></thead>
        <tbody>
          <tr v-for="kind in item.exam.kinds" :key="`kind-${kind.kind}`"><td data-label="Loại"><strong>{{ item.classes[kind.kind] }}</strong></td><td class="numeric" data-label="Tìm ra">{{ kind.real ? `${percent(kind.foundPercent)} (${kind.found}/${kind.real})` : 'Không có trong phần thi' }}</td><td class="numeric" data-label="Báo đúng">{{ kind.said ? percent(kind.rightPercent) : 'Không báo lần nào' }}</td></tr>
          <tr v-for="source in item.exam.sources" :key="`source-${source.name}`"><td data-label="Nơi chụp">{{ source.name }} <span class="muted small">{{ source.pictures }} ảnh</span></td><td class="numeric" data-label="Tìm ra">{{ source.real ? `${percent(source.foundPercent)} (${source.found}/${source.real})` : 'Không có vật' }}</td><td class="numeric" data-label="Báo đúng">{{ source.said ? percent(source.rightPercent) : 'Không báo lần nào' }}</td></tr>
        </tbody>
      </table></div></details>
    <p class="muted small">Bản mới đang chờ duyệt, chưa thay bản nào. Bạn chọn dùng ở trang <RouterLink class="link" to="/models">Model AI</RouterLink>.</p>
  </div>
</template>

<style scoped>
.result { display: grid; gap: 10px; }
.result p { margin: 0; }
summary { cursor: pointer; width: fit-content; margin-bottom: 8px; }
</style>
