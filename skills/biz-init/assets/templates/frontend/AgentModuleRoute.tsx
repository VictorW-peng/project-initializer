import { deploymentPaths } from '../../shared/config/deployment-paths';
import { useAppRuntime } from '../../shared/hooks/use-app-runtime';
import { businessToolRenderers, ChatPage, ChatProvider } from './index';

export default function AgentRoute() {
  const runtime = useAppRuntime();
  const paths = deploymentPaths(import.meta.env.BASE_URL);

  function getAuthHeaders(): Record<string, string> {
    const token = runtime.auth.getToken();
    return token ? { Authorization: `Bearer ${token}` } : {};
  }

  return (
    <ChatProvider
      baseUrl={paths.apiBaseUrl + '/agent'}
      getAuthHeaders={getAuthHeaders}
      credentials="same-origin"
      renderers={businessToolRenderers}
    >
      <ChatPage home={paths.base + 'chat'} />
    </ChatProvider>
  );
}
