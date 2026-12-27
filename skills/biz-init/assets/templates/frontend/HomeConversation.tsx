import AgentProvider from './AgentProvider';
import { ChatPanel, useChatBinding } from './index';

function Panel() {
  const binding = useChatBinding({ key: 'home' });
  return <ChatPanel binding={binding} />;
}

export default function HomeConversation() {
  return (
    <section aria-label="智能助手" style={{ height: 'calc(100dvh - 112px)', minHeight: 320 }}>
      <AgentProvider><Panel /></AgentProvider>
    </section>
  );
}
