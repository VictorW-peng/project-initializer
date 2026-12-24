import { defineModule } from '../../app/modules/module-contract';
import { resetChatIdentity } from './core';

export default defineModule({
  id: 'agent',
  devOnly: false,
  routes: [
    { path: '/chat', component: () => import('./AgentRoute'), shell: false, title: '智能助手' },
    { path: '/chat/*', component: () => import('./AgentRoute'), shell: false, title: '智能助手' },
  ],
  nav: [{ label: '智能助手', path: '/chat' }],
  onIdentityChange: (event) => {
    if (event.type === 'logout' || event.type === 'switch') {
      resetChatIdentity();
    }
  },
  devProxy: { prefix: '/api/agent', env: 'AGENT_PROXY_TARGET' },
});
