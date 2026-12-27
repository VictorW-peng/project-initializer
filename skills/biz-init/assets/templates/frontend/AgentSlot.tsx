import { lazy, Suspense, useEffect, useLayoutEffect, useRef, useState } from 'react';

import { onChatReset } from './identity';

const Surface = lazy(() => import('./AgentSurface'));
const entries: Array<'drawer' | 'panel' | 'widget'> = @ENTRIES@;
const labels = { drawer: '智能助手', panel: '内嵌助手', widget: '悬浮助手' };

export default function AgentSlot() {
  const [active, setActive] = useState<string>();
  const trigger = useRef<HTMLButtonElement>(null);
  const [widget, setWidget] = useState(false);
  useEffect(() => onChatReset(() => {
    setActive(undefined);
    setWidget(false);
  }), []);
  useLayoutEffect(() => {
    if (active !== 'panel') return;
    function escape(event: KeyboardEvent) {
      if (event.key !== 'Escape' || event.defaultPrevented || event.isComposing || event.repeat) return;
      const target = event.target;
      if (target !== trigger.current && !(target instanceof Element && target.closest('.ledger-panel'))) return;
      event.preventDefault();
      setActive('');
      trigger.current?.focus({ preventScroll: true });
    }
    window.addEventListener('keydown', escape);
    return () => window.removeEventListener('keydown', escape);
  }, [active]);

  return (
    <>
      {entries.map((entry) => entry === 'widget' && widget ? null : (
        <button
          className="btn btn--secondary"
          key={entry}
          type="button"
          aria-expanded={active === entry}
          onClick={(event) => {
            trigger.current = event.currentTarget;
            event.currentTarget.focus();
            if (entry === 'widget') setWidget(true);
            setActive(active === entry || entry === 'widget' ? '' : entry);
          }}
        >
          {labels[entry]}
        </button>
      ))}
      {active !== undefined && (
        <Suspense fallback={<span role="status">正在加载助手…</span>}>
          <Surface active={active} widget={widget} close={() => setActive('')} />
        </Suspense>
      )}
    </>
  );
}
