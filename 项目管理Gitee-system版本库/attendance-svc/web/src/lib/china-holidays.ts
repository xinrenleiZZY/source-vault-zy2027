import type { CalendarDate, CalendarDateInput } from "@/lib/attendance-api";

type DayType = CalendarDate["day_type"];

interface HolidayRange {
  name: string;
  start: string;
  end: string;
  type: DayType;
}

const officialHolidays: Record<number, HolidayRange[]> = {
  2025: [
    { name: "元旦", start: "2025-01-01", end: "2025-01-01", type: "STATUTORY_HOLIDAY" },
    { name: "春节", start: "2025-01-28", end: "2025-02-04", type: "STATUTORY_HOLIDAY" },
    { name: "春节调休补班", start: "2025-01-26", end: "2025-01-26", type: "MAKEUP_WORKDAY" },
    { name: "春节调休补班", start: "2025-02-08", end: "2025-02-08", type: "MAKEUP_WORKDAY" },
    { name: "清明节", start: "2025-04-04", end: "2025-04-06", type: "STATUTORY_HOLIDAY" },
    { name: "劳动节", start: "2025-05-01", end: "2025-05-05", type: "STATUTORY_HOLIDAY" },
    { name: "劳动节调休补班", start: "2025-04-27", end: "2025-04-27", type: "MAKEUP_WORKDAY" },
    { name: "端午节", start: "2025-05-31", end: "2025-06-02", type: "STATUTORY_HOLIDAY" },
    { name: "国庆节、中秋节", start: "2025-10-01", end: "2025-10-08", type: "STATUTORY_HOLIDAY" },
    { name: "国庆节调休补班", start: "2025-09-28", end: "2025-09-28", type: "MAKEUP_WORKDAY" },
    { name: "国庆节调休补班", start: "2025-10-11", end: "2025-10-11", type: "MAKEUP_WORKDAY" },
  ],
  2026: [
    { name: "元旦", start: "2026-01-01", end: "2026-01-03", type: "STATUTORY_HOLIDAY" },
    { name: "元旦调休补班", start: "2026-01-04", end: "2026-01-04", type: "MAKEUP_WORKDAY" },
    { name: "春节", start: "2026-02-15", end: "2026-02-23", type: "STATUTORY_HOLIDAY" },
    { name: "春节调休补班", start: "2026-02-14", end: "2026-02-14", type: "MAKEUP_WORKDAY" },
    { name: "春节调休补班", start: "2026-02-28", end: "2026-02-28", type: "MAKEUP_WORKDAY" },
    { name: "清明节", start: "2026-04-04", end: "2026-04-06", type: "STATUTORY_HOLIDAY" },
    { name: "劳动节", start: "2026-05-01", end: "2026-05-05", type: "STATUTORY_HOLIDAY" },
    { name: "劳动节调休补班", start: "2026-05-09", end: "2026-05-09", type: "MAKEUP_WORKDAY" },
    { name: "端午节", start: "2026-06-19", end: "2026-06-21", type: "STATUTORY_HOLIDAY" },
    { name: "中秋节", start: "2026-09-25", end: "2026-09-27", type: "STATUTORY_HOLIDAY" },
    { name: "国庆节", start: "2026-10-01", end: "2026-10-07", type: "STATUTORY_HOLIDAY" },
    { name: "国庆节调休补班", start: "2026-09-20", end: "2026-09-20", type: "MAKEUP_WORKDAY" },
    { name: "国庆节调休补班", start: "2026-10-10", end: "2026-10-10", type: "MAKEUP_WORKDAY" },
  ],
  2027: [
    { name: "元旦", start: "2027-01-01", end: "2027-01-03", type: "STATUTORY_HOLIDAY" },
    { name: "春节", start: "2027-02-05", end: "2027-02-13", type: "STATUTORY_HOLIDAY" },
    { name: "春节调休补班", start: "2027-01-31", end: "2027-01-31", type: "MAKEUP_WORKDAY" },
    { name: "春节调休补班", start: "2027-02-14", end: "2027-02-14", type: "MAKEUP_WORKDAY" },
    { name: "清明节", start: "2027-04-03", end: "2027-04-05", type: "STATUTORY_HOLIDAY" },
    { name: "劳动节", start: "2027-05-01", end: "2027-05-05", type: "STATUTORY_HOLIDAY" },
    { name: "劳动节调休补班", start: "2027-05-08", end: "2027-05-08", type: "MAKEUP_WORKDAY" },
    { name: "端午节", start: "2027-06-09", end: "2027-06-09", type: "STATUTORY_HOLIDAY" },
    { name: "中秋节", start: "2027-09-15", end: "2027-09-15", type: "STATUTORY_HOLIDAY" },
    { name: "国庆节", start: "2027-10-01", end: "2027-10-07", type: "STATUTORY_HOLIDAY" },
    { name: "国庆节调休补班", start: "2027-09-26", end: "2027-09-26", type: "MAKEUP_WORKDAY" },
    { name: "国庆节调休补班", start: "2027-10-09", end: "2027-10-09", type: "MAKEUP_WORKDAY" },
  ],
};

function expandRange(start: string, end: string) {
  const result: string[] = [];
  const cursor = new Date(`${start}T00:00:00`);
  const last = new Date(`${end}T00:00:00`);
  while (cursor <= last) {
    result.push(
      `${cursor.getFullYear()}-${String(cursor.getMonth() + 1).padStart(
        2,
        "0",
      )}-${String(cursor.getDate()).padStart(2, "0")}`,
    );
    cursor.setDate(cursor.getDate() + 1);
  }
  return result;
}

export const CHINA_GENERAL_HOLIDAY_YEARS = Object.keys(officialHolidays)
  .map(Number)
  .sort();

export const CHINA_GENERAL_HOLIDAYS: CalendarDateInput[] = CHINA_GENERAL_HOLIDAY_YEARS
  .flatMap((year) =>
    officialHolidays[year].flatMap((range) =>
      expandRange(range.start, range.end).map((work_date) => ({
        work_date,
        day_type: range.type,
        name: range.name,
        scope_type: "COMPANY" as const,
        scopes: [],
      })),
    ),
  )
  .sort((a, b) => a.work_date.localeCompare(b.work_date));

export const CHINA_HOLIDAY_SOURCE =
  "国务院办公厅 2025—2027 年部分节假日安排通知";
