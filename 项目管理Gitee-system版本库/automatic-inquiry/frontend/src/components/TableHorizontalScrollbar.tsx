import { useEffect, useRef, type RefObject } from 'react';

interface Props {
  containerRef: RefObject<HTMLElement | null>;
  label?: string;
}

/**
 * Ant Table 在固定列 + scroll.x 时，横向滚动条位于表格内容底部。
 * 这个组件把同一个 scrollLeft 同步到一个始终可见的外层横向滚动条，
 * 无需先纵向滚到表格末尾。
 */
export default function TableHorizontalScrollbar({
  containerRef,
  label = '表格横向滚动',
}: Props) {
  const barRef = useRef<HTMLDivElement>(null);
  const spacerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const root = containerRef.current;
    const bar = barRef.current;
    const spacer = spacerRef.current;
    if (!root || !bar || !spacer) return;

    let tableScroller: HTMLElement | null = null;
    let boundScroller: HTMLElement | null = null;
    let frame = 0;

    const findTableScroller = () => {
      const candidates = Array.from(
        root.querySelectorAll<HTMLElement>('.ant-table-content, .ant-table-body')
      );
      return candidates.find((node) => node.scrollWidth > node.clientWidth + 1)
        || candidates[0]
        || null;
    };

    const syncSize = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        tableScroller = findTableScroller();
        if (boundScroller !== tableScroller) {
          if (boundScroller) {
            boundScroller.removeEventListener('scroll', tableScroll);
            observer.unobserve(boundScroller);
          }
          boundScroller = tableScroller;
          if (boundScroller) {
            boundScroller.addEventListener('scroll', tableScroll, { passive: true });
            observer.observe(boundScroller);
          }
        }
        const width = tableScroller?.scrollWidth || 0;
        spacer.style.width = `${width}px`;
        const overflow = !!tableScroller && width > tableScroller.clientWidth + 1;
        bar.hidden = !overflow;
        if (!overflow) return;
        if (Math.abs(bar.scrollLeft - tableScroller!.scrollLeft) > 1) {
          bar.scrollLeft = tableScroller!.scrollLeft;
        }
      });
    };

    const tableScroll = () => {
      if (!tableScroller) return;
      if (Math.abs(bar.scrollLeft - tableScroller.scrollLeft) > 1) {
        bar.scrollLeft = tableScroller.scrollLeft;
      }
    };

    const outerScroll = () => {
      if (!tableScroller) return;
      if (Math.abs(tableScroller.scrollLeft - bar.scrollLeft) > 1) {
        tableScroller.scrollLeft = bar.scrollLeft;
      }
    };

    const observer = new ResizeObserver(syncSize);
    observer.observe(root);

    const mutation = new MutationObserver(syncSize);
    mutation.observe(root, { childList: true, subtree: true });

    bar.addEventListener('scroll', outerScroll, { passive: true });
    window.addEventListener('resize', syncSize);
    syncSize();

    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
      mutation.disconnect();
      boundScroller?.removeEventListener('scroll', tableScroll);
      bar.removeEventListener('scroll', outerScroll);
      window.removeEventListener('resize', syncSize);
    };
  }, [containerRef]);

  return (
    <div className="ais-table-hscroll" ref={barRef} tabIndex={0} aria-label={label}>
      <div className="ais-table-hscroll-spacer" ref={spacerRef} />
    </div>
  );
}
