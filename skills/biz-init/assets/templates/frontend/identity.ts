// The registry must not load the chat bundle before the first open.
const listeners = new Set<() => void>();

export function onChatReset(listener: () => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

// The host can unmount the page while rechecking /me. Keep this gate in memory across that remount.
export const pageHome = @PAGE_HOME@;
const pageListeners = new Set<() => void>();
let paused = false;
let appHome = '';

export function registerChatHome(path: string) {
  appHome = path.toLowerCase();
}

export function onPageChange(listener: () => void) {
  pageListeners.add(listener);
  return () => { pageListeners.delete(listener); };
}

export function isPagePaused() {
  return paused;
}

// Match the host router's case-insensitive, decoded segments. Encoded slashes stay in their segment.
function currentRoute() {
  const path = location.pathname;
  try {
    return path.split('/').map((part) => decodeURIComponent(part).replaceAll('/', '%2F')).join('/').toLowerCase();
  } catch {
    return path.toLowerCase();
  }
}

function setPagePaused(value: boolean) {
  const path = currentRoute();
  const home = pageHome.toLowerCase();
  if (home && (path === home || path.startsWith(home + '/'))) {
    history.replaceState(history.state, '', pageHome);
  } else if (!appHome || path.replace(/\/+$/, '') !== appHome) {
    return;
  }
  paused = value;
  for (const listener of pageListeners) listener();
}

export function resumePage() {
  setPagePaused(false);
}

export function invalidateChat(event?: { type: string }) {
  // Initial session restoration must preserve a valid direct conversation link.
  if (event?.type === 'login' && !listeners.size) return;
  for (const listener of listeners) listener();
  setPagePaused(true);
}

export function watchChat(reset: () => void) {
  let active = true;
  const unsubscribe = onChatReset(() => {
    if (!active) return;
    active = false;
    reset();
  });
  return {
    invalidate() {
      if (!active) return false;
      invalidateChat();
      return true;
    },
    dispose() {
      active = false;
      unsubscribe();
    },
  };
}
