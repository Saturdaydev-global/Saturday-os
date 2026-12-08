// First installation is not an application update. Never force a reload.
export function observeWorkerUpdates(container: Pick<ServiceWorkerContainer, 'controller'|'addEventListener'|'removeEventListener'>, onUpdate: () => void): () => void {
  let previous = container.controller;
  const change = () => {
    const current = container.controller;
    if (previous && current && previous !== current) onUpdate();
    previous = current;
  };
  container.addEventListener('controllerchange', change);
  return () => container.removeEventListener('controllerchange', change);
}
