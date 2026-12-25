import { createRouter, createWebHistory } from 'vue-router';
import { canOpen, loadUser, session } from '../core/auth/session';

declare module 'vue-router' {
  interface RouteMeta { title: string; permission?: string; public?: boolean }
}

const router = createRouter({
  history: createWebHistory(),
  scrollBehavior: (to, from, saved) => saved || (to.path === from.path ? false : { top: 0 }),
  routes: [
    { path: '/login', component: () => import('../modules/auth/Login.vue'), meta: { title: 'Đăng nhập', public: true } },
    { path: '/', component: () => import('../layout/AppLayout.vue'), children: [
      { path: '', redirect: '/cameras' },
      { path: 'cameras', component: () => import('../modules/cameras/pages/CameraMonitor.vue'), meta: { title: 'Giám sát camera', permission: 'Camera.Read' } },
      { path: 'camera-management', component: () => import('../modules/cameras/pages/CameraManagement.vue'), meta: { title: 'Camera', permission: 'Camera.Read' } },
      { path: 'places', component: () => import('../modules/cameras/pages/PlaceManager.vue'), meta: { title: 'Địa điểm', permission: 'Camera.Read' } },
      { path: 'scenarios', component: () => import('../modules/cameras/pages/ScenarioManager.vue'), meta: { title: 'Vùng giám sát', permission: 'Camera.Read' } },
      { path: 'alerts', component: () => import('../modules/behavior/pages/BehaviorEvents.vue'), meta: { title: 'Cảnh báo', permission: 'Alert.Read' } },
      { path: 'behaviors', component: () => import('../modules/behavior/pages/BehaviorTypes.vue'), meta: { title: 'Danh mục hành vi', permission: 'Behavior.Read' } },
      { path: 'remediations', component: () => import('../modules/remediation/pages/RemediationList.vue'), meta: { title: 'Khắc phục', permission: 'Alert.Read' } },
      { path: 'safety-overview', component: () => import('../modules/reports/pages/SafetyOverview.vue'), meta: { title: 'Tổng quan an toàn', permission: 'Alert.Read' } },
      { path: 'statistics', component: () => import('../modules/reports/pages/StatisticsReport.vue'), meta: { title: 'Báo cáo thống kê', permission: 'Alert.Read' } },
      { path: 'models', component: () => import('../modules/models/pages/ModelManager.vue'), meta: { title: 'Model AI', permission: 'Model.Read' } },
      { path: 'datasets', component: () => import('../modules/datasets/pages/DatasetList.vue'), meta: { title: 'Bộ ảnh huấn luyện', permission: 'Model.Read' } },
      { path: 'datasets/:id', component: () => import('../modules/datasets/pages/DatasetPage.vue'), meta: { title: 'Bộ ảnh huấn luyện', permission: 'Model.Read' } },
      { path: 'datasets/:id/label', component: () => import('../modules/datasets/pages/LabelPictures.vue'), meta: { title: 'Sửa nhãn', permission: 'Model.Read' } },
      { path: 'trainings', component: () => import('../modules/training/pages/TrainingPage.vue'), meta: { title: 'Huấn luyện model', permission: 'Model.Read' } },
      { path: 'phones', component: () => import('../modules/phones/pages/PhoneManager.vue'), meta: { title: 'Nhận tin trên điện thoại', permission: 'Alert.Manage' } },
      { path: 'users', component: () => import('../modules/accounts/pages/UserManager.vue'), meta: { title: 'Người dùng', permission: 'Users.Manage' } },
      { path: 'roles', component: () => import('../modules/accounts/pages/RoleManager.vue'), meta: { title: 'Vai trò và quyền', permission: 'Roles.Manage' } },
      { path: 'system', component: () => import('../modules/system/pages/SystemHealth.vue'), meta: { title: 'Tình trạng hệ thống', permission: 'Camera.Read' } },
      { path: 'guide', component: () => import('../modules/guide/UserGuide.vue'), meta: { title: 'Hướng dẫn sử dụng' } },
      { path: 'no-access', component: () => import('../layout/NoAccess.vue'), meta: { title: 'Chưa có quyền' } },
    ] },
    { path: '/:pathMatch(.*)*', redirect: '/cameras' },
  ],
});

router.beforeEach(async to => {
  if (to.meta.public) return session.token ? '/cameras' : true;
  const signIn = { path: '/login', query: to.path === '/cameras' ? {} : { next: to.fullPath } };
  if (!session.token) return signIn;
  if (!session.user && !await loadUser()) return signIn;
  if (canOpen(to.meta.permission)) return true;
  const allowed = router.getRoutes().find(item => item.meta.permission && !item.path.includes(':') && canOpen(item.meta.permission));
  return allowed?.path || '/no-access';
});
router.afterEach(to => { document.title = `${to.meta.title} · LV Vision`; });

/**
 * After an update the page files have new names, so a page left open cannot load the next one and every
 * link looks dead. Load the new version at the address asked for, but not over and over if that fails too.
 */
let fileMissing = false;
window.addEventListener('vite:preloadError', () => { fileMissing = true; });
router.onError((_error, to) => {
  const last = Number(sessionStorage.getItem('lv-vision-reloaded'));
  if (!fileMissing || Date.now() - last < 15000) return;
  sessionStorage.setItem('lv-vision-reloaded', String(Date.now()));
  window.location.assign(to.fullPath);
});

export default router;
