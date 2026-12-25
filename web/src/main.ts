import { createApp } from 'vue';
import 'primeicons/primeicons.css';
import './styles/tokens.css';
import './styles/app.css';
import './styles/motion.css';
import './core/theme';
import App from './App.vue';
import { onSessionLost } from './core/api/http';
import { logout, session } from './core/auth/session';
import router from './router';

onSessionLost(() => {
  if (!session.token) return;
  logout();
  router.push({ path: '/login', query: { reason: 'session' } });
});

createApp(App).use(router).mount('#app');
