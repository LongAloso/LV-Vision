<script setup lang="ts">
/** The guide for a first-time user. Button names here are the ones on the screens: change both together. */
import { canOpen } from '../../core/auth/session';
import { blindAdvice, movedAdvice } from '../../core/cameraStatus';
import type { CameraProblem } from '../../core/cameraProblems';
import { problemText } from '../../core/cameraProblems';

interface Section { id: string; title: string; to?: string; open?: string; permission?: string; steps: string[]; note?: string }
const sections: Section[] = [
  { id: 'camera', title: 'Thêm camera', to: '/camera-management', open: 'Mở trang Camera', permission: 'Camera.Manage', steps: [
    'Chuẩn bị địa chỉ IP của camera và mật khẩu (hoặc mã trên tem dưới đáy camera). Camera phải cùng mạng với máy chủ và đã bật RTSP, có hãng ghi là “Xem trong mạng LAN”.',
    'Bấm Thêm camera, đặt tên dễ nhớ, chọn hãng, rồi điền địa chỉ IP và mật khẩu.',
    'Bấm Lưu và thử kết nối. Thường mất 5 đến 15 giây. Xem hình hiện ra có đúng camera bạn muốn không.',
    'Bấm Vẽ vùng giám sát. Camera có hình nhưng chưa có vùng thì không báo gì.',
  ] },
  { id: 'vung', title: 'Vẽ vùng giám sát', to: '/scenarios', open: 'Mở trang Vùng giám sát', permission: 'Camera.Manage', steps: [
    'Chọn camera, tìm hành vi cần theo dõi và bấm Thêm vùng.',
    'Bấm lên hình để đặt từng góc. Kéo chấm trắng để chỉnh góc, kéo chấm nhỏ giữa cạnh để thêm góc.',
    'Ngồi: vẽ trùm cả chỗ ngồi. Khu cấm, ngã và nằm bất động: vẽ sát mặt sàn, chừa giường và ghế dài ra ngoài.',
    'Chọn số giây trước khi báo. Số nhỏ báo nhanh hơn nhưng dễ báo cả người chỉ đi ngang.',
    'Chọn giờ giám sát nếu chỉ cần theo dõi vào một số giờ, rồi bấm Lưu vùng. Ngoài giờ đó vùng không báo gì, kể cả khi có người ngã.',
  ], note: 'Đừng vẽ hai vùng của cùng một hành vi chồng lên nhau: một người sẽ sinh hai cảnh báo.' },
  { id: 'canh-bao', title: 'Xử lý cảnh báo', to: '/alerts', open: 'Mở trang Cảnh báo', permission: 'Alert.Read', steps: [
    'Cảnh báo nghiêm trọng hiện thành dải đỏ ở đầu mọi trang và có chuông. Bấm Mở cảnh báo để xem ảnh và clip.',
    'Bấm Tôi đã xem để người khác biết đã có người lo. Cần người khác làm thì điền tên rồi bấm Giao việc.',
    'Xong việc thì chọn kết luận và bấm Đóng cảnh báo. Nếu hệ thống báo sai, bấm Báo nhầm: trang Báo cáo thống kê dùng số này để chỉ ra vùng hay báo sai.',
    'Bấm Ghi việc đã làm để lưu lại cách khắc phục.',
  ], note: 'Trình duyệt chỉ cho phát chuông sau khi bạn bấm vào trang ít nhất một lần. Bật hoặc tắt chuông ở biểu tượng chuông, góc trên bên phải.' },
  { id: 'model', title: 'Model AI', to: '/models', open: 'Mở trang Model AI', permission: 'Model.Read', steps: [
    'Bấm Thêm model và chọn file .onnx. Ghi rõ model học từ bộ ảnh nào và giấy phép.',
    'Bấm Thử trên ảnh để xem model khoanh đúng đồ vật không. Ảnh thử không được lưu lại.',
    'Bấm Chọn bản này khi đã hài lòng. Bản trước vẫn được giữ, bấm Quay lại bản này để dùng lại.',
  ], note: 'Hiện camera chưa dùng model ở trang này: các hành vi đang có chạy bằng model đi kèm phần mềm.' },
  { id: 'bo-anh', title: 'Bộ ảnh huấn luyện', to: '/datasets', open: 'Mở trang Bộ ảnh huấn luyện', permission: 'Model.Read', steps: [
    'Bấm Tạo bộ ảnh, ghi các loại cần khoanh. Sau đó bấm Thêm ảnh hoặc Thêm từ video, và ghi ảnh chụp ở đâu, ngày nào. Đã có sẵn bộ ảnh kèm nhãn thì bấm Nhập file zip.',
    'Nếu đã có model nhận ra loại đó, bấm AI khoanh sẵn. AI hay vẽ thiếu và vẽ thừa, nên mọi khung đều cần bạn xem lại.',
    'Bấm Xem và sửa nhãn. Kéo chuột để vẽ khung, rồi bấm Duyệt, Không có gì hoặc Không chắc. Mục Phím tắt và cách vẽ có các phím làm nhanh.',
    'Khi đã duyệt ảnh từ ít nhất 3 nơi hoặc 3 ngày khác nhau, bấm Chốt bản mới. Sau đó có thể bấm Chấm model để biết model tìm ra bao nhiêu và báo đúng bao nhiêu.',
    'Bấm Tải về để giữ một bản ảnh. Sao lưu của hệ thống chỉ giữ nhãn, không giữ ảnh. Khi cần, dùng Nhập file zip để lấy lại từ file đó.',
  ], note: 'Chỉ dùng ảnh bạn được phép dùng, và người trong ảnh đồng ý. Hệ thống không tự lấy hình từ camera vào đây.' },
  { id: 'huan-luyen', title: 'Huấn luyện model', to: '/trainings', open: 'Mở trang Huấn luyện model', permission: 'Model.Read', steps: [
    'Bật máy huấn luyện trên máy có card đồ họa NVIDIA và còn trống ít nhất 6 GB bộ nhớ. Trang này ghi rõ máy đang bật hay tắt và lệnh để bật.',
    'Bấm Huấn luyện mới, chọn bộ ảnh và bản đã chốt. Lần đầu nên chọn Nhanh và 30 vòng. Trang cho biết mất khoảng bao lâu.',
    'Muốn tắt máy thì bấm Tạm dừng và đợi hết vòng đang học. Bật lại rồi bấm Học tiếp.',
    'Học xong, model tự thi trên những ảnh nó chưa từng thấy và được so với bản đang chọn. Xem kỹ điểm của từng nơi chụp, nhất là chỗ của bạn.',
    'Hài lòng thì sang trang Model AI, bấm Thử trên ảnh rồi Chọn bản này.',
  ], note: 'Bản mới không bao giờ tự thay bản đang chọn. Dừng hẳn thì những gì đã học bị bỏ.' },
  { id: 'dien-thoai', title: 'Nhận tin trên điện thoại', to: '/phones', open: 'Mở trang Nhận tin trên điện thoại', permission: 'Alert.Manage', steps: [
    'Bấm Thêm người nhận, điền tên, chọn nhận cảnh báo nào và có kèm ảnh hay không, rồi bấm Tạo mã ghép.',
    'Trên điện thoại của người đó, mở Zalo, tìm đúng tên bot đang hiện và nhắn 6 số cho bot. Mã dùng một lần, trong 5 phút.',
    'Bấm Gửi thử để chắc tin tới nơi, rồi bật chuông riêng cho cuộc trò chuyện với bot trong Zalo.',
    'Camera mất kết nối quá 5 phút cũng có tin, và có tin khi nối lại được.',
  ], note: 'Cùng một camera và cùng một hành vi thì tối đa một tin mỗi 5 phút, tin sau ghi số lần đã xảy ra thêm.' },
  { id: 'tai-khoan', title: 'Tài khoản và mật khẩu', to: '/users', open: 'Mở trang Người dùng', permission: 'Users.Manage', steps: [
    'Đổi mật khẩu: bấm tên của bạn ở góc trên bên phải, chọn Đổi mật khẩu. Trên điện thoại, mục này nằm cuối Menu. Mật khẩu dùng quá 90 ngày thì phải đổi khi đăng nhập.',
    'Mỗi người nên có tài khoản riêng, để biết ai đã xem và xử lý cảnh báo.',
    'Người quản trị thêm người ở trang Người dùng, và đặt quyền chung cho cả nhóm ở trang Vai trò và quyền. Vai trò gần giống nhau thì bấm Nhân bản rồi sửa.',
    'Bấm vào một người để mở chi tiết. Ở thẻ Phân quyền, bạn gán vai trò, chép quyền từ người khác, hoặc cấp thêm quyền riêng cho một mình người đó. Thẻ Xem trước menu cho biết người đó sẽ thấy những trang nào.',
    'Thay đổi chỉ có hiệu lực sau khi bấm Lưu và nhập mật khẩu của bạn. Nên ghi lý do, để sau này xem lại ở Lịch sử thay đổi.',
    'Có người quên đăng xuất hoặc mất điện thoại thì bấm Buộc đăng xuất.',
    'Ai nghỉ việc thì khóa tài khoản. Người đó bị thoát ra, còn các cảnh báo đã xử lý vẫn giữ nguyên.',
  ] },
];
const problems = (['wrong_credentials', 'wrong_path', 'unreachable'] as CameraProblem[]).map(problemText);
const troubles = [
  ...problems.map(item => ({ sign: item.label, advice: item.advice })),
  { sign: 'Không nhìn thấy gì', advice: blindAdvice },
  { sign: 'Có thể đã bị xê dịch', advice: movedAdvice },
  { sign: 'Có hình, chưa có vùng', advice: 'Camera chạy bình thường nhưng chưa theo dõi gì. Hãy vẽ hoặc bật một vùng.' },
  { sign: 'Ngoài giờ giám sát', advice: 'Các vùng của camera đang ngoài giờ bạn đã chọn. Tới giờ, hệ thống tự theo dõi lại.' },
  { sign: 'Đang dừng', advice: 'Có người đã dừng camera. Bấm Bật lại trên ô hình.' },
  { sign: 'Dịch vụ nhận diện không phản hồi', advice: 'Không camera nào được giám sát. Báo ngay cho người quản lý máy chủ, và cử người trông trực tiếp trong lúc chờ.' },
];
</script>

<template>
  <section class="page-head"><div><h1><i class="pi pi-question-circle" aria-hidden="true" />Hướng dẫn sử dụng</h1><p>Các việc thường làm, theo thứ tự từ lúc mới cài.</p></div></section>
  <div class="card guide">
    <nav aria-label="Mục lục"><a v-for="item in sections" :key="item.id" :href="`#${item.id}`">{{ item.title }}</a><a href="#mat-hinh">Camera mất hình</a><a href="#gioi-han">Hệ thống chưa làm được gì</a></nav>
    <section v-for="item in sections" :id="item.id" :key="item.id">
      <h2>{{ item.title }}</h2>
      <ol><li v-for="step in item.steps" :key="step">{{ step }}</li></ol>
      <p v-if="item.note" class="muted">{{ item.note }}</p>
      <RouterLink v-if="item.to && canOpen(item.permission)" :to="item.to" class="btn small">{{ item.open }}</RouterLink>
    </section>
    <section id="mat-hinh">
      <h2>Camera mất hình</h2>
      <p>Tìm dòng chữ đang hiện trên ô camera. Hệ thống tự thử kết nối lại, nên sửa xong chỉ cần chờ một lát.</p>
      <dl><template v-for="item in troubles" :key="item.sign"><dt>{{ item.sign }}</dt><dd>{{ item.advice }}</dd></template></dl>
    </section>
    <section id="gioi-han">
      <h2>Hệ thống chưa làm được gì</h2>
      <ul>
        <li>Phát hiện ngã và nằm bất động còn thử nghiệm: <strong>có thể bỏ sót</strong>. Đừng dùng nó thay cho người trông.</li>
        <li>Người bị che khuất, ở quá xa hoặc trong chỗ quá tối có thể không được nhận ra.</li>
        <li>Tin gửi ra điện thoại <strong>có thể tới muộn hoặc không tới</strong>: điện thoại tắt tiếng, mất mạng, hoặc Zalo gặp lỗi.</li>
        <li>Máy chủ tắt, ngủ hoặc mất mạng thì <strong>không có giám sát và không có tin Zalo</strong>. Muốn nhận email khi đó, phải bật “Báo khi máy này tắt” ở trang Tình trạng hệ thống.</li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.guide { padding: 6px 18px 20px; line-height: 1.6; }
nav { display: flex; flex-wrap: wrap; gap: 4px 18px; padding: 8px 0; border-bottom: 1px solid var(--line); }
nav a { color: var(--brand-text); font-weight: 700; }
section { max-width: 76ch; margin-top: 18px; scroll-margin-top: calc(var(--under) + 50px); }
h2 { font-size: 1.1rem; margin-bottom: 4px; }
ol, ul { margin: 0 0 8px; padding-left: 22px; } li { margin: 3px 0; }
section > p { margin-bottom: 8px; }
dl { display: grid; grid-template-columns: minmax(150px, 230px) 1fr; gap: 6px 16px; margin: 0; }
dt { font-weight: 700; } dd { margin: 0; }
@media (max-width: 720px) { dl { grid-template-columns: 1fr; gap: 0; } dd { margin-bottom: 8px; } }
</style>
