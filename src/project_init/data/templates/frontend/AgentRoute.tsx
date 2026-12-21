import { AuthGuard } from '../shared/components/auth-guard/AuthGuard';
import { deploymentPaths } from '../shared/config/deployment-paths';
import { useAppRuntime } from '../shared/hooks/use-app-runtime';
import { businessToolRenderers, ChatPage, ChatProvider } from './agent';

export function Component() {
  const runtime = useAppRuntime();
  const paths = deploymentPaths(import.meta.env.BASE_URL);

  function getAuthHeaders(): Record<string, string> {
    const token = runtime.auth.getToken();
    return token ? { Authorization: `Bearer ${token}` } : {};
  }

  return (
    <AuthGuard>
      <ChatProvider
        baseUrl={paths.apiBaseUrl + '/agent'}
        getAuthHeaders={getAuthHeaders}
        credentials="same-origin"
        renderers={businessToolRenderers}
      >
        <ChatPage home={paths.base + 'chat'} />
      </ChatProvider>
    </AuthGuard>
  );
}
