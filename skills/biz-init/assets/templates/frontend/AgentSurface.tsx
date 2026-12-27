import { useLayoutEffect, useState } from 'react';
import { createPortal } from 'react-dom';

import AgentProvider from './AgentProvider';
import { ChatDrawer, ChatPanel, ChatWidget, useChatBinding } from './index';
import './agent-host.css';

type Props = { active: string; widget: boolean; close: () => void };

function Views({ active, widget, close }: Props) {
  const binding = useChatBinding({ key: 'ledger' });
  const viewport = document.querySelector('main.main-viewport');
  const [opened, setOpened] = useState(() => new Set([active]));
  if (active && !opened.has(active)) setOpened(new Set(opened).add(active));
  useLayoutEffect(() => {
    if (active === 'panel') viewport?.querySelector('.ledger-panel')?.scrollIntoView({ block: 'nearest' });
  }, [active, viewport]);

  return (
    <>
      {opened.has('drawer') && <ChatDrawer binding={binding} open={active === 'drawer'} onClose={close} />}
      {opened.has('panel') && viewport && createPortal(
        <section className="ledger-panel" hidden={active !== 'panel'} aria-label="内嵌助手">
          <ChatPanel binding={binding} />
        </section>,
        viewport,
      )}
      {widget && <ChatWidget binding={binding} defaultOpen />}
    </>
  );
}

export default function AgentSurface(props: Props) {
  return createPortal(
    <div className="ledger-assistant">
      <AgentProvider><Views {...props} /></AgentProvider>
    </div>,
    document.body,
  );
}
