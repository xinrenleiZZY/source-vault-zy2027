import { useEffect, useRef } from 'react';
import { useLocation } from 'react-router-dom';
import {
  CLIENT_IP_HEADER,
  CLIENT_IP_SIGNATURE_HEADER,
  getClientIp,
} from '../utils/clientIp';

interface VisitorEvent {
  event_type: 'page_view' | 'click';
  path: string;
  page_title: string;
  target: string;
  referrer: string;
  client_at: number;
}

let lastRouteKey = '';
let lastRouteAt = 0;

function cleanText(value: string | null | undefined, limit = 120): string {
  return String(value || '').replace(/\s+/g, ' ').trim().slice(0, limit);
}

/** 批量上报页面访问与可交互元素点击；上报失败不影响业务操作。 */
export default function VisitorAuditTracker({ pageTitle }: { pageTitle: string }) {
  const location = useLocation();
  const queueRef = useRef<VisitorEvent[]>([]);
  const flushingRef = useRef(false);
  const pageTitleRef = useRef(pageTitle);
  pageTitleRef.current = pageTitle;

  const flush = async (keepalive = false) => {
    if (flushingRef.current || queueRef.current.length === 0) return;
    const events = queueRef.current.splice(0, 50);
    flushingRef.current = true;
    try {
      const proof = await getClientIp();
      await fetch('/api/audit/visits/batch', {
        method: 'POST',
        credentials: 'include',
        keepalive,
        headers: {
          'Content-Type': 'application/json',
          ...(proof ? {
            [CLIENT_IP_HEADER]: proof.ip,
            [CLIENT_IP_SIGNATURE_HEADER]: proof.signature,
          } : {}),
        },
        body: JSON.stringify({ events }),
      });
    } catch {
      // 审计采集不能阻塞或打断用户操作。
    } finally {
      flushingRef.current = false;
    }
  };

  const enqueue = (event: VisitorEvent) => {
    queueRef.current.push(event);
    if (queueRef.current.length >= 50) void flush();
  };

  useEffect(() => {
    const routeKey = location.pathname + location.search;
    const now = Date.now();
    // React 严格模式下首次挂载会重放一次 effect，避免同一访问写两条。
    if (lastRouteKey === routeKey && now - lastRouteAt < 1200) return;
    lastRouteKey = routeKey;
    lastRouteAt = now;
    enqueue({
      event_type: 'page_view',
      path: routeKey.slice(0, 1000),
      page_title: cleanText(pageTitleRef.current, 300),
      target: '',
      referrer: cleanText(document.referrer, 1000),
      client_at: now,
    });
  }, [location.pathname, location.search]);

  useEffect(() => {
    const onDocumentClick = (rawEvent: MouseEvent) => {
      const element = rawEvent.target instanceof Element
        ? rawEvent.target.closest<HTMLElement>('a,button,[role="button"],[role="menuitem"]')
        : null;
      if (!element || element.getAttribute('aria-disabled') === 'true'
        || (element instanceof HTMLButtonElement && element.disabled)) return;
      const label = cleanText(
        element.getAttribute('aria-label')
          || element.getAttribute('title')
          || element.textContent
          || element.getAttribute('href'),
        300,
      );
      if (!label) return;
      enqueue({
        event_type: 'click',
        path: (location.pathname + location.search).slice(0, 1000),
        page_title: cleanText(pageTitleRef.current, 300),
        target: label,
        referrer: '',
        client_at: Date.now(),
      });
    };
    document.addEventListener('click', onDocumentClick, true);
    return () => document.removeEventListener('click', onDocumentClick, true);
  }, [location.pathname, location.search]);

  useEffect(() => {
    const timer = window.setInterval(() => void flush(), 2500);
    const onPageHide = () => void flush(true);
    const onVisibility = () => {
      if (document.visibilityState === 'hidden') void flush(true);
    };
    window.addEventListener('pagehide', onPageHide);
    document.addEventListener('visibilitychange', onVisibility);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener('pagehide', onPageHide);
      document.removeEventListener('visibilitychange', onVisibility);
      void flush(true);
    };
  }, []);

  return null;
}
