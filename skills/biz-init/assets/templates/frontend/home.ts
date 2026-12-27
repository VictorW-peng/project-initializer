import { defineModule } from '../../app/modules/module-contract';

// Keep the authenticated shell available even without chat permission.
export default defineModule({
  id: 'home',
  devOnly: false,
  routes: [{ path: '/app', component: () => import('./AgentHome'), title: '智能助手' }],
});
