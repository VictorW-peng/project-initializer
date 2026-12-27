import { useSyncExternalStore } from 'react';

import AgentProvider from './AgentProvider';
import { isPagePaused, onPageChange, pageHome, resumePage } from './identity';
import { ChatPage } from './index';

export default function AgentRoute() {
  const paused = useSyncExternalStore(onPageChange, isPagePaused);
  if (paused) {
    return (
      <main>
        <p role="status">登录状态需要重新确认，已关闭原对话。</p>
        <button type="button" className="btn btn--primary" onClick={resumePage}>重新打开助手</button>
      </main>
    );
  }
  return (
    <AgentProvider>
      <ChatPage home={pageHome} />
    </AgentProvider>
  );
}
