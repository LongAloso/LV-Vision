import { defineConfig, loadEnv } from 'vite';
import vue from '@vitejs/plugin-vue';

const paths = ['/identityservice', '/cameraservice', '/alertservice', '/notificationservice',
  '/systemservice', '/reportservice', '/modelservice', '/detect', '/ws'];

export default defineConfig(({ mode }) => {
  // Set LV_GATEWAY_URL when the gateway is not published on its usual port.
  const target = loadEnv(mode, '.', 'LV_').LV_GATEWAY_URL || 'http://127.0.0.1:8888';
  return {
    plugins: [vue()],
    server: {
      port: 3000,
      proxy: Object.fromEntries(paths.map(path => [path, { target, ws: path === '/ws' }])),
    },
  };
});
