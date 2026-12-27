import { defineModule } from '../../app/modules/module-contract';
import { invalidateChat } from './identity';

export default defineModule({
  id: 'agent',
  devOnly: false,
@FIELDS@
  onIdentityChange: invalidateChat,
  devProxy: { prefix: '/api/agent', env: 'AGENT_PROXY_TARGET' },
});
