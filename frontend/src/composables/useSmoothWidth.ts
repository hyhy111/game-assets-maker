import { computed, onActivated, onBeforeUnmount, onDeactivated, onMounted, ref, type ComponentPublicInstance, type CSSProperties, type Ref } from 'vue';

export type SmoothWidthTarget = HTMLElement | ComponentPublicInstance | null;

function resolveElement(target: SmoothWidthTarget): HTMLElement | null {
  if (!target) return null;
  if (typeof HTMLElement !== 'undefined' && target instanceof HTMLElement) return target;
  const candidate = (target as { $el?: unknown }).$el;
  return typeof HTMLElement !== 'undefined' && candidate instanceof HTMLElement ? candidate : null;
}

/**
 * Compute total border-box width from an unconstrained inner content width and host padding/border.
 */
export function computeSmoothBoxWidth(
  contentWidth: number,
  styles: Pick<CSSStyleDeclaration, 'paddingLeft' | 'paddingRight' | 'borderLeftWidth' | 'borderRightWidth'>,
): number | null {
  if (!Number.isFinite(contentWidth) || contentWidth <= 0) return null;
  const chromeWidth =
    (parseFloat(styles.paddingLeft) || 0)
    + (parseFloat(styles.paddingRight) || 0)
    + (parseFloat(styles.borderLeftWidth) || 0)
    + (parseFloat(styles.borderRightWidth) || 0);
  return Math.ceil(contentWidth + chromeWidth);
}

/**
 * Smoothly animate horizontal width transitions when a button's dynamic label changes.
 */
export function useSmoothWidth(
  triggerRef: Ref<SmoothWidthTarget>,
  contentRef: Ref<HTMLElement | null>,
) {
  const widthPx = ref<number | null>(null);
  const readyToAnimate = ref(false);
  let observer: ResizeObserver | null = null;
  let rafId: number | null = null;

  const syncWidth = () => {
    const trigger = resolveElement(triggerRef.value);
    const content = contentRef.value;
    if (!trigger || !content || typeof getComputedStyle === 'undefined') return;
    const next = computeSmoothBoxWidth(content.getBoundingClientRect().width, getComputedStyle(trigger));
    if (next === null || next === widthPx.value) return;
    const hadInitial = widthPx.value !== null;
    widthPx.value = next;
    if (!hadInitial && !readyToAnimate.value && typeof requestAnimationFrame !== 'undefined') {
      // Enable width transitions only after the first measured width has settled.
      rafId = requestAnimationFrame(() => {
        rafId = null;
        readyToAnimate.value = true;
      });
    }
  };

  const attach = () => {
    if (observer || typeof ResizeObserver === 'undefined') return;
    const content = contentRef.value;
    if (!content) return;
    observer = new ResizeObserver(() => syncWidth());
    observer.observe(content);
    syncWidth();
  };

  const detach = () => {
    observer?.disconnect();
    observer = null;
    if (rafId !== null && typeof cancelAnimationFrame !== 'undefined') {
      cancelAnimationFrame(rafId);
      rafId = null;
    }
    readyToAnimate.value = false;
  };

  onMounted(attach);
  onActivated(attach);
  onDeactivated(detach);
  onBeforeUnmount(detach);

  const smoothStyle = computed<CSSProperties | undefined>(() => {
    if (widthPx.value === null) return undefined;
    return {
      width: `${widthPx.value}px`,
      transitionProperty: readyToAnimate.value
        ? 'width, background-color, border-color, color'
        : 'background-color, border-color, color',
      transitionDuration: '220ms',
      transitionTimingFunction: 'cubic-bezier(0.22, 1, 0.36, 1)',
    };
  });

  return { smoothStyle };
}
