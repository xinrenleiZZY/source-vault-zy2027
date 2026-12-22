interface TaskCodeSource {
  id?: number | null;
  task_no?: string | null;
  task_short_no?: string | null;
}

interface CampaignSearchSource extends TaskCodeSource {
  name?: string | null;
  account_id?: string | null;
  account_name?: string | null;
  created_by?: string | null;
  created_by_name?: string | null;
}

/** 列表和任务中心统一显示的短编号。 */
export function taskShortCode(task?: TaskCodeSource | null): string {
  if (task?.task_short_no) return task.task_short_no;
  return task?.id ? `#${task.id}` : '#-';
}

/** 任务详情展示完整编号。 */
export function taskFullCode(task?: TaskCodeSource | null): string {
  return task?.task_no || (task?.id ? `#${task.id}` : '-');
}

/** 任务选择器支持按编号、名称、账户或创建人模糊匹配。 */
export function campaignMatchesSearch(
  campaign?: CampaignSearchSource | null,
  query?: string | null
): boolean {
  const needles = String(query || '')
    .trim()
    .toLocaleLowerCase('zh-CN')
    .split(/\s+/)
    .filter(Boolean);
  if (!needles.length) return true;
  const searchable = [
    taskFullCode(campaign),
    taskShortCode(campaign),
    campaign?.id,
    campaign?.name,
    campaign?.account_name,
    campaign?.account_id,
    campaign?.created_by_name,
    campaign?.created_by
  ].join(' ').toLocaleLowerCase('zh-CN');
  return needles.every((needle) => searchable.includes(needle));
}

/** 门户账户展示名；完整用户名放在提示信息里。 */
export function portalOperatorName(
  name?: string | null,
  username?: string | null
): string {
  return String(name || username || '').trim() || '-';
}
