import dayjs from 'dayjs';
import utc from 'dayjs/plugin/utc';
import timezone from 'dayjs/plugin/timezone';

dayjs.extend(utc);
dayjs.extend(timezone);

export const DEFAULT_TIME_ZONE = 'Asia/Shanghai';
export const TIME_ZONE_OPTIONS = [
  { value: 'Asia/Shanghai', label: '北京时间（UTC+8）' },
  { value: 'America/New_York', label: '美国东部时间' },
  { value: 'America/Chicago', label: '美国中部时间' },
  { value: 'America/Denver', label: '美国山地时间' },
  { value: 'America/Los_Angeles', label: '美国太平洋时间' },
  { value: 'America/Santiago', label: '圣地亚哥时间' },
  { value: 'Europe/London', label: '伦敦时间' },
  { value: 'Asia/Tokyo', label: '东京时间' },
  { value: 'UTC', label: 'UTC' },
] as const;

let activeTimeZone = DEFAULT_TIME_ZONE;

export const getActiveTimeZone = () => activeTimeZone;

export const setActiveTimeZone = (value?: string | null) => {
  const next = String(value || '').trim();
  if (!next) {
    activeTimeZone = DEFAULT_TIME_ZONE;
    return activeTimeZone;
  }
  try {
    new Intl.DateTimeFormat('en', { timeZone: next }).format(new Date());
    activeTimeZone = next;
  } catch {
    activeTimeZone = DEFAULT_TIME_ZONE;
  }
  return activeTimeZone;
};

const toTimestamp = (v?: number | string | null): number | null => {
  if (v === null || v === undefined || v === '') return null;
  const numeric = typeof v === 'number' ? v : Number(v);
  if (Number.isFinite(numeric)) return numeric < 1e11 ? numeric * 1000 : numeric;
  const parsed = Date.parse(String(v));
  return Number.isFinite(parsed) ? parsed : null;
};

const datePartMap = (date: Date) => Object.fromEntries(
  new Intl.DateTimeFormat('en-CA', {
    timeZone: activeTimeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(date).map((part) => [part.type, part.value]),
);

export const fmtTime = (v?: number | string | null, withSecond = true): string => {
  const timestamp = toTimestamp(v);
  if (timestamp === null) return v === null || v === undefined || v === '' ? '-' : String(v);
  const parts = datePartMap(new Date(timestamp));
  return `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:${parts.minute}` +
    (withSecond ? `:${parts.second}` : '');
};

export const fmtClock = (v?: number | string | null): string => {
  const timestamp = toTimestamp(v);
  if (timestamp === null) return '-';
  const parts = datePartMap(new Date(timestamp));
  return `${parts.hour}:${parts.minute}`;
};

export const fmtFileStamp = (v?: number | string | null): string =>
  fmtTime(v, true).replace(/[-:]/g, '').replace(' ', '-');

export const dayjsInTimeZone = (v?: dayjs.ConfigType) => (
  v === undefined || v === null ? dayjs().tz(activeTimeZone) : dayjs(v).tz(activeTimeZone)
);

export const fmtMoney = (v?: number | null, digits = 4): string =>
  v === null || v === undefined ? '-' : Number(v).toFixed(digits).replace(/0+$/, '').replace(/\.$/, '');

export const basisLabel = (b?: string | null): string =>
  ({ absolute: '直接报价', page_plus: '页面价加价', page_minus: '页面价减价', page_same: '与页面价相同' } as Record<string, string>)[
    String(b || '')
  ] || (b || '-');

export const statusLabel = (s?: string | null): string =>
  ({ running: '任务已启用', paused: '已暂停', done: '已完成', archived: '已归档', draft: '草稿', stopped: '已停止' } as Record<
    string,
    string
  >)[String(s || '')] || (s || '-');

export const stageLabel = (s?: string | null): string =>
  ({ searched: '已搜图', contacted: '已联系', collected: '已采集', pending: '待开始' } as Record<string, string>)[
    String(s || '')
  ] || (s || '待开始');

export const verdictColor = (v?: string): string =>
  v === '已报价' ? 'blue'
  : v === '低于页面价' ? 'green'
  : v === '高于页面价' ? 'red'
  : v === '与页面价持平' ? 'blue'
  : v === '需人工联系' ? 'orange'
  : (v === '不做此款' || v === '信息不全') ? 'default'
  : 'default';

export const bytes = (n?: number): string => {
  if (!n) return '-';
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(2)} MB`;
};
