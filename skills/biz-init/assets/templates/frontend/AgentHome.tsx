import { lazy, Suspense, useSyncExternalStore } from 'react';

import { useCan } from '../../shared/hooks/use-permission';
import { isPagePaused, onPageChange, registerChatHome, resumePage } from './identity';

const Conversation = lazy(() => import('./HomeConversation'));
registerChatHome(import.meta.env.BASE_URL + 'app');

export default function AgentHome() {
  const allowed = useCan('business:agent:use');
  const paused = useSyncExternalStore(onPageChange, isPagePaused);
  if (!allowed) {
    return (
      <section className="surface-card state-card">
        <h1>尚未获得助手权限</h1>
        <p>请联系应用管理员。可在右上角用户菜单查看可用操作或退出登录。</p>
      </section>
    );
  }
  if (paused) {
    return (
      <section className="surface-card state-card">
        <p role="status">登录状态需要重新确认，已关闭原对话。</p>
        <button type="button" className="btn btn--primary" onClick={resumePage}>重新打开助手</button>
      </section>
    );
  }
  return (
    <Suspense fallback={<p aria-busy="true">正在加载助手…</p>}>
      <Conversation />
    </Suspense>
  );
}
