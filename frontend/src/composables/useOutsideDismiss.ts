import { onActivated, onBeforeUnmount, onDeactivated, onMounted, type Ref } from 'vue';

export interface DismissibleContainer {
  contains(target: Node | null): boolean;
}

/**
 * Determine whether a pointerdown outside the container should close an open panel.
 */
export function shouldDismissOnOutsidePointerDown(
  isOpen: boolean,
  container: DismissibleContainer | null,
  target: Node | null,
): boolean {
  if (!isOpen) return false;
  if (target && container?.contains(target)) return false;
  return true;
}

/**
 * Dismiss an open dropdown or popover when pointerdown happens outside its container.
 */
export function useOutsideDismiss(
  containerRef: Ref<HTMLElement | null>,
  open: Ref<boolean>,
): void {
  let listening = false;

  const handlePointerDown = (event: PointerEvent) => {
    if (shouldDismissOnOutsidePointerDown(open.value, containerRef.value, event.target as Node | null)) {
      open.value = false;
    }
  };

  const attach = () => {
    if (listening || typeof document === 'undefined') return;
    // Capture so inner stopPropagation handlers cannot prevent dismissing an open panel.
    document.addEventListener('pointerdown', handlePointerDown, { capture: true });
    listening = true;
  };

  const detach = () => {
    if (!listening || typeof document === 'undefined') return;
    document.removeEventListener('pointerdown', handlePointerDown, { capture: true });
    listening = false;
  };

  onMounted(attach);
  onActivated(attach);
  onDeactivated(() => {
    open.value = false;
    detach();
  });
  onBeforeUnmount(() => {
    open.value = false;
    detach();
  });
}
