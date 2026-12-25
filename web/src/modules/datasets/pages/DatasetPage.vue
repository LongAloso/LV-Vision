<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { errorText, http } from '../../../core/api/http';
import { can } from '../../../core/auth/session';
import { confirmDanger, toast, toastError } from '../../../core/feedback';
import StateBlock from '../../../ui/StateBlock.vue';
import AddPictures from '../components/AddPictures.vue';
import DatasetForm from '../components/DatasetForm.vue';
import ImportZip from '../components/ImportZip.vue';
import ModelOrder from '../components/ModelOrder.vue';
import PictureThumb from '../components/PictureThumb.vue';
import ReleaseList from '../components/ReleaseList.vue';
import { donePercent, filters, type DatasetDetail, type Filter, type Job, type Picture, type Release } from '../domain/datasets';

const PAGE = 48; const POLL = 3000;
const route = useRoute(); const router = useRouter();
const url = computed(() => `/modelservice/datasets/${route.params.id}`);
const data = ref<DatasetDetail | null>(null); const error = ref('');
const filter = ref<Filter>('all'); const pictures = ref<Picture[]>([]); const more = ref(false); const listing = ref(false);
const open = ref<'' | 'pictures' | 'video' | 'zip' | 'edit' | 'label'>(''); const examining = ref<Release | null>(null); const busy = ref(false);
const labelling = computed(() => data.value?.labelling?.state === 'RUNNING' ? data.value.labelling : null);
const working = computed(() => !!labelling.value || !!data.value?.exams.some(exam => exam.state === 'RUNNING'));
const labelLink = (from?: Picture) => ({ path: `/datasets/${route.params.id}/label`, query: { filter: filter.value, ...(from ? { from: from.position } : {}) } });
let timer = 0; let latest = 0; let left = false;

async function load() {
  window.clearTimeout(timer);
  const wasLabelling = !!labelling.value;
  try { data.value = (await http.get<DatasetDetail>(url.value)).data; error.value = ''; }
  catch (cause) { if (!data.value) error.value = errorText(cause); }
  if (wasLabelling && !labelling.value) {
    if (data.value?.labelling?.state === 'DONE') toast(`AI đã xem xong ${data.value.labelling.done} ảnh. Khung AI vẽ cần bạn duyệt.`);
    await list(true);
  }
  if (!left && working.value) timer = window.setTimeout(load, POLL);
}
async function list(fresh: boolean) {
  const mine = ++latest; listing.value = true;
  try {
    const after = fresh ? 0 : pictures.value[pictures.value.length - 1].position;
    const { items } = (await http.get<{ items: Picture[] }>(`${url.value}/pictures`, { params: { filter: filter.value, after, limit: PAGE } })).data;
    if (mine !== latest) return;
    pictures.value = fresh ? items : [...pictures.value, ...items]; more.value = items.length === PAGE;
  } catch (cause) { if (mine === latest) toastError(cause); }
  finally { if (mine === latest) listing.value = false; }
}
async function run(request: () => Promise<unknown>, done: string) {
  busy.value = true;
  try { await request(); if (done) toast(done); } catch (cause) { toastError(cause); }
  busy.value = false;
}
const refresh = () => Promise.all([load(), list(true)]);
const stop = (job: Job) => run(() => http.post(`/modelservice/jobs/${job.id}/stop`), 'Đã dừng.').then(refresh);
async function release() {
  if (await confirmDanger({ title: 'Chốt bản mới?', body: `${data.value!.counts.approved} ảnh đã duyệt được chia thành phần học, phần chỉnh và phần thi. Bản đã chốt không sửa được. Nguồn ảnh đã vào phần thi thì về sau luôn ở phần thi.`, action: 'Chốt bản' }))
    await run(() => http.post(`${url.value}/releases`), 'Đã chốt bản mới.').then(load);
}
async function remove() {
  if (!await confirmDanger({ title: `Xóa bộ ảnh ${data.value!.name}?`, body: `Xóa hẳn ${data.value!.counts.all} ảnh, mọi khung đã vẽ và ${data.value!.releases.length} bản đã chốt. Không lấy lại được. Muốn giữ thì tải về trước.`, action: 'Xóa bộ ảnh' })) return;
  busy.value = true;
  try { await http.delete(url.value); toast('Đã xóa bộ ảnh.'); await router.push('/datasets'); }
  catch (cause) { toastError(cause); busy.value = false; }
}
function added(count: number) { open.value = ''; if (count) refresh(); }
watch(filter, () => list(true));
onMounted(refresh);
onUnmounted(() => { left = true; latest++; window.clearTimeout(timer); });
</script>

<template>
  <div v-if="!data" class="card"><StateBlock :kind="error ? 'error' : 'loading'" :text="error" @retry="refresh" /></div>
  <template v-else>
    <section class="page-head"><div><h1><RouterLink to="/datasets" aria-label="Về danh sách bộ ảnh"><i class="pi pi-arrow-left" aria-hidden="true" /></RouterLink>{{ data.name }}</h1><p>Cần khoanh: {{ data.classes.join(', ') }}</p></div>
      <div v-if="can('Model.Manage')" class="page-actions">
        <button type="button" class="btn" @click="open = 'pictures'"><i class="pi pi-plus" aria-hidden="true" />Thêm ảnh</button>
        <button type="button" class="btn" @click="open = 'video'"><i class="pi pi-video" aria-hidden="true" />Thêm từ video</button>
        <button type="button" class="btn" @click="open = 'zip'"><i class="pi pi-upload" aria-hidden="true" />Nhập file zip</button>
        <button type="button" class="btn" :disabled="working || !data.counts.new" @click="open = 'label'"><i class="pi pi-sparkles" aria-hidden="true" />AI khoanh sẵn</button>
        <button type="button" class="icon-btn" aria-label="Sửa thông tin" title="Sửa thông tin" @click="open = 'edit'"><i class="pi pi-pencil" aria-hidden="true" /></button>
        <button type="button" class="icon-btn" aria-label="Xóa bộ ảnh" title="Xóa bộ ảnh" :disabled="busy || working" @click="remove"><i class="pi pi-trash" aria-hidden="true" /></button>
      </div></section>
    <div v-if="labelling" class="notice" role="status"><i class="pi pi-spinner pi-spin" aria-hidden="true" /><div>AI đang khoanh {{ labelling.done }}/{{ labelling.total }} ảnh ({{ donePercent(labelling) }}%). Bạn có thể đóng trang này, việc vẫn chạy tiếp.</div><button v-if="can('Model.Manage')" type="button" class="link" @click="stop(labelling)">Dừng</button></div>
    <div v-else-if="data.labelling?.state === 'FAILED'" class="notice critical"><i class="pi pi-exclamation-circle" aria-hidden="true" /><div>Lần AI khoanh gần nhất bị dừng: {{ data.labelling.problem }}</div></div>

    <section class="card">
      <div class="card-head"><h2>Ảnh</h2><RouterLink v-if="pictures.length" class="btn primary small" :to="labelLink()">{{ can('Model.Manage') ? 'Xem và sửa nhãn' : 'Xem từng ảnh' }}</RouterLink></div>
      <div class="card-body">
        <div class="segmented" role="group" aria-label="Lọc ảnh"><button v-for="item in filters" :key="item.value" type="button" :aria-pressed="filter === item.value" @click="filter = item.value">{{ item.text }} ({{ data.counts[item.value] }})</button></div>
        <div v-if="pictures.length" class="grid"><RouterLink v-for="picture in pictures" :key="picture.id + picture.revision" :to="labelLink(picture)" :aria-label="`Mở ảnh từ ${picture.source}`"><PictureThumb :picture="picture" /></RouterLink></div>
        <StateBlock v-else-if="listing" kind="loading" />
        <StateBlock v-else kind="empty" icon="pi-images" :title="data.counts.all ? 'Không có ảnh nào ở mục này' : 'Bộ này chưa có ảnh'" :text="data.counts.all ? '' : 'Thêm ảnh hoặc lấy ảnh từ video. Chỉ dùng ảnh mà bạn được phép dùng.'" />
        <button v-if="more" type="button" class="btn block" :disabled="listing" @click="list(false)">{{ listing ? 'Đang tải…' : 'Xem thêm' }}</button>
      </div>
    </section>

    <section class="card">
      <div class="card-head"><h2>Các bản đã chốt</h2><button v-if="can('Model.Manage')" type="button" class="btn small" :disabled="busy || !data.counts.approved" @click="release"><i class="pi pi-lock" aria-hidden="true" />Chốt bản mới</button></div>
      <ReleaseList v-if="data.releases.length" :dataset-id="data.id" :releases="data.releases" :exams="data.exams" :busy="working" @exam="examining = $event" @stop="stop" />
      <p v-else class="card-body muted">Khi đã duyệt đủ ảnh từ ít nhất 3 nguồn khác nhau, hãy chốt một bản để dạy model và chấm điểm model.</p>
    </section>

    <AddPictures v-if="open === 'pictures' || open === 'video'" :dataset-id="data.id" :kind="open" :source-names="data.sourceNames" @close="added" />
    <ImportZip v-if="open === 'zip'" :dataset-id="data.id" :classes="data.classes" @close="added" />
    <DatasetForm v-if="open === 'edit'" :dataset="data" @close="open = ''" @saved="open = ''; load()" />
    <ModelOrder v-if="open === 'label'" title="AI khoanh sẵn" action="Bắt đầu khoanh" :url="`${url}/label`" :classes="data.classes" :sure="15"
      about="AI chỉ khoanh những ảnh chưa ai xem. Ảnh bạn đã xem hoặc sửa được giữ nguyên. Khung AI vẽ vẫn cần bạn duyệt."
      hint="Để thấp thì AI ít bỏ sót nhưng vẽ thừa. Xóa một khung thừa nhanh hơn tìm một vật bị sót." @close="open = ''" @started="open = ''; load()" />
    <ModelOrder v-if="examining" :title="`Chấm model bằng bản ${examining.number}`" action="Bắt đầu chấm" :url="`/modelservice/releases/${examining.id}/exams`" :classes="examining.classes" :sure="50"
      about="Model xem các ảnh của phần thi, rồi được so với khung bạn đã duyệt. Điểm chỉ đáng tin khi model chưa từng học các ảnh này."
      hint="Dùng đúng mức sẽ đặt khi model chạy thật, và giữ nguyên mức đó khi so hai model." @close="examining = null" @started="examining = null; load()" />
  </template>
</template>

<style scoped>
h1 a { margin-right: 4px; }
.card-body { display: grid; gap: 12px; }
.segmented { justify-self: start; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 12px 10px; }
.grid a { min-width: 0; border-radius: var(--radius-sm); }
.grid a:hover :deep(.shot) { outline: 2px solid var(--brand); }
</style>
