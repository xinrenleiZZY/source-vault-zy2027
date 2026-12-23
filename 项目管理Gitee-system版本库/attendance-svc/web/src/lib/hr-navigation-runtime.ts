export interface HrNavLink {
  key: string;
  href: string;
  label: string;
  icon: string;
  disabled?: boolean;
}

export interface HrNavSection {
  id: string;
  label: string;
  links: HrNavLink[];
}

export interface HrNavGroup {
  id: string;
  label: string;
  icon: string;
  links?: HrNavLink[];
  sections?: HrNavSection[];
}

export interface HrNavigation {
  direct_links: HrNavLink[];
  groups: HrNavGroup[];
}

export const EMPTY_NAVIGATION: HrNavigation = {
  direct_links: [],
  groups: [],
};

const ICONS: Record<string, string> = {
  workbench: "⌂",
  employees: "♙",
  employee: "▤",
  attendance: "◷",
  calendar: "▦",
  spark: "✦",
  edit: "✎",
  warning: "!",
  upload: "⇧",
  worktime: "∑",
  group: "◎",
  clock: "◷",
  rule: "◎",
  link: "⌁",
  recruitment: "♙",
  document: "▤",
  briefcase: "▥",
  people: "♙",
  message: "…",
  award: "★",
  check: "✓",
  reports: "▤",
  download: "⇩",
  settings: "⚙",
  company: "▥",
  sync: "↻",
  dictionary: "◇",
  logs: "☷",
  shield: "◎",
};

export function navIcon(name: string) {
  return ICONS[name] || "·";
}

export function navGroupLinks(group: HrNavGroup): HrNavLink[] {
  return [
    ...(group.links || []),
    ...(group.sections || []).flatMap((section) => section.links),
  ].filter((link) => !link.disabled);
}

export function navigationPageTitle(
  navigation: HrNavigation,
  pathname: string,
) {
  const direct = navigation.direct_links.find((link) => pathname === link.href);
  if (direct) return direct.label;
  for (const group of navigation.groups) {
    const link = navGroupLinks(group).find((item) => pathname === item.href);
    if (link) return link.label;
  }
  return "";
}

export function activeGroupId(
  groups: HrNavGroup[],
  pathname: string,
) {
  return groups.find((group) =>
    navGroupLinks(group).some(
      (link) =>
        pathname === link.href ||
        (link.href !== "/" && pathname.startsWith(`${link.href}/`)),
    ),
  )?.id;
}
