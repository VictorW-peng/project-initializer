import { useEffect, useRef, type ReactNode } from 'react';

import { deploymentPaths } from '../../shared/config/deployment-paths';
import { useAppRuntime } from '../../shared/hooks/use-app-runtime';
import { watchChat } from './identity';
import { businessOutputRenderers, businessToolRenderers, ChatProvider, resetChatIdentity } from './index';

export default function AgentProvider({ children }: { children: ReactNode }) {
  const runtime = useAppRuntime();
  const paths = deploymentPaths(import.meta.env.BASE_URL);
  const binding = useRef<ReturnType<typeof watchChat> | undefined>(undefined);
  // Suspense hides layout effects during /me checks, but chat requests can still invalidate identity.
  useEffect(() => {
    const current = watchChat(resetChatIdentity);
    binding.current = current;
    return current.dispose;
  }, []);

  return (
    <ChatProvider
      baseUrl={paths.apiBaseUrl + '/agent'}
      credentials="same-origin"
      getAuthHeaders={() => ({ 'X-App-Client': 'browser' })}
      onIdentityInvalidated={() => {
        if (binding.current?.invalidate()) void runtime.auth.session?.recheck();
      }}
      theme="light"
      renderers={businessToolRenderers}
      outputRenderers={businessOutputRenderers}
    >
      {children}
    </ChatProvider>
  );
}
