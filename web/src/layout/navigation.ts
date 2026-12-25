export interface NavItem { label: string; to: string; icon: string; permission?: string }

/** Grouped by the job at hand; the group name also shows in the top bar and its pages become the tabs. */
export const navGroups: { title: string; items: NavItem[] }[] = [
  { title: 'Theo dõi', items: [
    { label: 'Giám sát camera', to: '/cameras', icon: 'pi-video', permission: 'Camera.Read' },
    { label: 'Cảnh báo', to: '/alerts', icon: 'pi-bell', permission: 'Alert.Read' },
    { label: 'Khắc phục', to: '/remediations', icon: 'pi-check-square', permission: 'Alert.Read' },
  ] },
  { title: 'Báo cáo', items: [
    { label: 'Tổng quan an toàn', to: '/safety-overview', icon: 'pi-chart-bar', permission: 'Alert.Read' },
    { label: 'Báo cáo thống kê', to: '/statistics', icon: 'pi-file-excel', permission: 'Alert.Read' },
  ] },
  { title: 'Thiết lập giám sát', items: [
    { label: 'Camera', to: '/camera-management', icon: 'pi-camera', permission: 'Camera.Read' },
    { label: 'Địa điểm', to: '/places', icon: 'pi-map-marker', permission: 'Camera.Read' },
    { label: 'Vùng giám sát', to: '/scenarios', icon: 'pi-pencil', permission: 'Camera.Read' },
    { label: 'Danh mục hành vi', to: '/behaviors', icon: 'pi-list', permission: 'Behavior.Read' },
  ] },
  { title: 'Huấn luyện AI', items: [
    { label: 'Model AI', to: '/models', icon: 'pi-microchip-ai', permission: 'Model.Read' },
    { label: 'Bộ ảnh huấn luyện', to: '/datasets', icon: 'pi-images', permission: 'Model.Read' },
    { label: 'Huấn luyện model', to: '/trainings', icon: 'pi-graduation-cap', permission: 'Model.Read' },
  ] },
  { title: 'Quản trị', items: [
    { label: 'Người dùng', to: '/users', icon: 'pi-users', permission: 'Users.Manage' },
    { label: 'Vai trò và quyền', to: '/roles', icon: 'pi-shield', permission: 'Roles.Manage' },
    { label: 'Nhận tin trên điện thoại', to: '/phones', icon: 'pi-mobile', permission: 'Alert.Manage' },
    { label: 'Tình trạng hệ thống', to: '/system', icon: 'pi-server', permission: 'Camera.Read' },
  ] },
  { title: 'Trợ giúp', items: [{ label: 'Hướng dẫn sử dụng', to: '/guide', icon: 'pi-question-circle' }] },
];

/** In the roadmap, with no service behind them yet. */
export const plannedItems = [
  'Giám sát quy trình', 'Thiết kế quy trình', 'Lịch sử FaceID', 'Nhận dạng nhân viên', 'Kết quả Pattern',
  'Mẫu Pattern', 'Thiết bị PLC', 'Nhật ký thao tác',
];
export const tabPaths = ['/cameras', '/alerts', '/remediations'];

/** Compares without Vietnamese marks, so "canh bao" finds "Cảnh báo". */
export const plain = (text: string) => text.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd');
