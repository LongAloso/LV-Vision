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
      { path: 'system', component: () => import('../modules/system/pages/SystemHealth.vue'), meta: { title: 'Tình trạng hệ thống', permission: 'Camera.Read' } },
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
  const allowed = router.getRoutes().find(item => item.meta.permission && canOpen(item.meta.permission));
  return allowed?.path || '/no-access';
});
router.afterEach(to => { document.title = `${to.meta.title} · LV-Vision`; });

export default router;
