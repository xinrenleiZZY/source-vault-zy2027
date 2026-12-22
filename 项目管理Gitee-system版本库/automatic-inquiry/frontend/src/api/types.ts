export interface UserInfo {
  id: number | null;
  username: string;
  display_name?: string | null;
  avatar_url?: string | null;
  roles: string[];
  positions: string[];
  permissions: string[];
  has_all_data_scope?: boolean;
  tenant_id?: number | string | null;
  primary_org_id?: number | string | null;
}

export interface Job {
  id: string;
  type: string;
  status: 'queued' | 'running' | 'done' | 'failed' | 'canceled';
  progress?: { step?: number; text?: string; at?: number } | null;
  result?: unknown;
  error?: string | null;
  created_by?: string | null;
  created_at?: number;
  started_at?: number;
  finished_at?: number;
  payload?: Record<string, unknown>;
}

export interface AiCallTrace {
  id: number;
  request_id: string;
  epoch: number;
  finished_at?: number | null;
  elapsed_ms?: number | null;
  source: string;
  endpoint?: string | null;
  model?: string | null;
  status: string;
  http_status?: number | null;
  attempts?: number | null;
  campaign_id?: number | null;
  conv_key?: string | null;
  job_id?: string | null;
  request_chars?: number | null;
  request_hash?: string | null;
  request_json?: string | null;
  response_text?: string | null;
  response_content?: string | null;
  usage_json?: string | null;
  prompt_tokens?: number | null;
  completion_tokens?: number | null;
  total_tokens?: number | null;
  error?: string | null;
  meta_json?: string | null;
  account_id?: string | null;
  provider_id?: string | null;
  provider_name?: string | null;
  model_config_id?: number | null;
  portal_user_id?: number | null;
  portal_username?: string | null;
  estimated_cost?: number | null;
  currency?: string | null;
}

export interface AiProvider {
  provider_id: string;
  name: string;
  protocol: string;
  base_url: string;
  enabled: number | boolean;
  has_api_key: boolean;
  config?: Record<string, unknown>;
  created_at?: number;
  updated_at?: number;
}

export interface AiModel {
  id: number;
  provider_id: string;
  provider_name: string;
  base_url: string;
  protocol: string;
  model_key: string;
  display_name: string;
  context_window?: number | null;
  max_output_tokens: number;
  supports_vision: boolean;
  supports_json: boolean;
  input_price?: number | null;
  output_price?: number | null;
  currency: string;
  enabled: boolean;
  is_default: boolean;
  config?: Record<string, unknown>;
}

export interface AiUsageSummary {
  calls: number;
  success_calls: number;
  failed_calls: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  estimated_cost: number;
  avg_elapsed_ms: number;
}

export interface AiUsage {
  range?: { from: number; to: number };
  summary: AiUsageSummary;
  by_day: Array<{ day: string; calls: number; total_tokens: number; estimated_cost: number }>;
  by_provider: Array<{ provider_id: string; provider_name: string; calls: number; total_tokens: number; estimated_cost: number }>;
  by_model: Array<{ model_config_id: number | null; provider_id: string; provider_name: string; model: string; calls: number; total_tokens: number; estimated_cost: number }>;
  by_source: Array<{ source: string; calls: number; total_tokens: number; estimated_cost: number }>;
  by_account: Array<{ account_id: string; calls: number; total_tokens: number; estimated_cost: number }>;
  items: AiCallTrace[];
}

export interface FlowStep {
  id: string;
  flow_id: string;
  campaign_id: number;
  step_no: number;
  kind: string;
  payload?: Record<string, unknown>;
  status: string;
  run_after?: number;
  attempts?: number;
  result?: unknown;
  error?: string | null;
  created_at?: number;
  updated_at?: number;
  jobs?: Job[];
}

export interface FlowRun {
  id: string;
  campaign_id: number;
  task_no?: string;
  task_short_no?: string;
  status: string;
  payload?: Record<string, unknown>;
  created_at?: number;
  updated_at?: number;
  campaign_name?: string;
  campaign_status?: string;
  campaign_stage?: string;
  account_id?: string;
  account_name?: string;
  account_port?: number;
  total_steps?: number;
  done_steps?: number;
  failed_steps?: number;
  current_kind?: string | null;
  current_step_no?: number | null;
  created_by?: string;
  created_by_name?: string;
}

export interface Counts {
  conversations: number;
  messages: number;
  events: number;
  campaigns: number;
  image_contacts: number;
  phrase_sends: number;
  supplier_quotes: number;
  offer_prices: number;
  auto_replies: number;
  image_library: number;
  phrase_library: number;
}

export interface CompareRow {
  id: number;
  campaign_id?: number | null;
  campaign_name?: string | null;
  created_by?: string | null;
  created_by_name?: string | null;
  conv_key?: string | null;
  supplier_wangwang?: string | null;
  product_image?: string | null;
  phrase?: string | null;
  page_price?: string | null;
  page_price_num?: number | null;
  raw_text?: string | null;
  unit_price?: string | null;
  unit_price_final?: number | null;
  price_basis?: string | null;
  diff?: number | null;
  diff_pct?: number | null;
  verdict?: string;
  meets_target?: boolean | null;
  moq?: string | null;
  freight?: string | null;
  sample_lead_time?: string | null;
  bulk_lead_time?: string | null;
  sample_fee_refundable?: string | null;
  price_incl_sample_fee?: string | null;
  defect_rate?: string | null;
  nda?: string | null;
  defect_terms_confirmation?: string | null;
  defect_terms_risk?: boolean;
  remark?: string | null;
  status?: string | null;
  is_dropped?: boolean;
  is_need_human?: boolean;
  is_give_up?: boolean;
  not_doing_reason?: string | null;
  handoff_contact?: string | null;
  updated_at?: number | null;
  summary_fields?: {
    moq?: string;
    freight?: string;
    sample_lead_time?: string;
    bulk_lead_time?: string;
    sample_fee_refundable?: string;
    price_incl_sample_fee?: string;
    defect_rate?: string;
    nda?: string;
    defect_terms_confirmation?: string;
  };
}

export interface Campaign {
  id: number;
  name: string;
  task_no?: string;
  task_short_no?: string;
  created_by?: string;
  created_by_name?: string;
  launched_by?: string;
  launched_by_name?: string;
  launched_at?: number | null;
  account_id?: string;
  account_name?: string;
  account_port?: number;
  image_file?: string | null;
  image_id?: string | null;
  search_mode?: 'image_keyword' | 'keyword';
  search_keyword?: string;
  search_url?: string;
  search_page_cursor?: number;
  phrase_id?: string | null;
  phrase_text?: string | null;
  status?: string | null;
  stage?: string | null;
  active_flow_id?: string | null;
  active_flow_status?: string | null;
  created_at?: number | null;
  updated_at?: number | null;
  note?: string | null;
  contact_count?: number;
  quote_count?: number;
  priced_count?: number;
  offer_count?: number;
  contacts?: Array<Record<string, unknown>>;
  quotes?: Array<Record<string, unknown>>;
  offers?: Array<Record<string, unknown>>;
  /** 本任务显式覆盖的业务参数（留空的字段不会出现在这里） */
  params_override?: Record<string, unknown>;
  /** 真正生效的业务参数 = 全局默认 ← 本任务覆盖 */
  params_effective?: Record<string, unknown>;
  params_customized?: boolean;
  template_id?: number | null;
  feishu_app_id?: string;
  feishu_chat_id?: string;
  preflight?: {
    campaign_id: number;
    input_hash?: string;
    status?: 'ready' | 'blocked' | string;
    summary?: string;
    model?: string;
    created_at?: number;
    updated_at?: number;
    analysis?: {
      launch_allowed?: boolean;
      summary?: string;
      core_product?: string;
      merchant_product_name?: string;
      requirements?: Record<string, string>;
      conflicts?: Array<{
        field?: string;
        severity?: 'high' | 'medium' | 'low' | string;
        message?: string;
        fix?: string;
      }>;
      missing_fields?: string[];
      blocking_reasons?: string[];
    };
  } | null;
}

export interface PricingTemplate {
  id: number;
  name: string;
  description?: string;
  search_mode: 'image_keyword' | 'keyword';
  send_mode: 'send' | 'draft' | 'dry';
  inquiry_count: number;
  slice_per_round: number;
  expected_price?: number | null;
  expected_price_note?: string;
  max_followups: number;
  duration_sec: number;
  reply_timeout_sec: number;
  feishu_app_id?: string;
  feishu_chat_id?: string;
  created_by?: string;
  updated_by?: string;
  created_at?: number;
  updated_at?: number;
}

export interface Customer {
  conv_key: string;
  name: string;
  peer?: string | null;
  is_self?: boolean;
  msg_count?: number;
  in_count?: number;
  out_count?: number;
  last_text?: string | null;
  last_at?: number | null;
  quote_count?: number;
  best_price?: number | null;
  last_price?: number | null;
  phrase_ids?: string | null;
  image_ids?: string | null;
  campaign_ids?: string | null;
  created_by?: string | null;
  created_by_name?: string | null;
  created_by_list?: string[];
  list_type?: string | null;
  flag_note?: string | null;
  /** 名单的适用范围：0 = 全部任务；>0 = 只对该任务生效 */
  flag_scope?: number | null;
  quote_status?: string | null;
  task_state?: string | null;
  task_decision?: string | null;
  result_status?: 'waiting' | 'complete' | 'dropped' | 'needs_human' | 'give_up';
  result_label?: string;
  result_reason?: string;
  result_detail?: string;
}

export interface ChatMessage {
  id: number;
  direction: 'in' | 'out';
  sender?: string | null;
  text?: string | null;
  image_url?: string | null;
  ui_time?: string | null;
  msg_epoch?: number | null;
  captured_at?: number | null;
}

export interface Phrase {
  id: string;
  name: string;
  text: string;
  image: string;
    /** 产品关键词：搜图后在 1688「结果中搜索」里再筛一次 */
    keyword?: string;
  tags?: string[];
  enabled?: boolean;
  created_by?: string;
  created_by_name?: string;
}

export interface LibraryImage {
  path: string;
  fileName: string;
  base: string;
  size: number;
  hash: string;
  phrase_id?: string | null;
  status?: string | null;
  image_id?: string | null;
  last_run_at?: number | null;
  note?: string | null;
  created_by?: string;
  created_by_name?: string;
}

export interface Settings {
  send_mode: string;
  inquiry_count: number;
  max_inquiry_count: number;
  expected_price: number | null;
  expected_price_note: string;
  slice_per_round: number;
  min_interval_ms: number;
  max_per_hour: number;
  quiet_hours_start: number | null;
  quiet_hours_end: number | null;
  auto_refresh_min: number;
  scheduler_round_sec: number;
  /** 调试实例用的 chrome.exe 路径（"" = 自动检测；在「状态监控」页修改） */
  chrome_exe?: string;
}

export interface ListFlag {
  conv_key: string;
  conv_name?: string | null;
  list_type: 'whitelist' | 'blacklist' | 'dropped';
  note?: string | null;
  updated_at?: number;
  /** 适用范围：0 = 全部任务；>0 = 只对该任务生效 */
  campaign_id?: number;
  /** 带 campaign_id 查询时：这条是否是当前生效的那条（任务级覆盖全局级） */
  effective?: boolean;
}

export interface Flows {
  monitor: {
    pid: number | null;
    alive: boolean;
    log_tail: string[];
    interval_sec: number;
    refresh_min: number;
  };
  queue: {
    running: boolean;
    paused: boolean;
    depth: number;
    current: { id: string; type: string; started_at: number } | null;
    currents?: Array<{ id: string; type: string; account_id: string; started_at: number }>;
    lanes?: Record<string, { running: boolean; depth: number; current: { id: string; type: string; account_id: string; started_at: number } | null }>;
    concurrency?: number;
    processed: number;
    failed: number;
  };
  bridge: { running: boolean; pid: number | null; calls: number; restarts: number; last_error?: string | null };
}

export interface BrowserAccountInfo {
  id: string;
  name: string;
  username: string;
  profile_dir: string;
  cdp_base: string;
  cdp_port: number;
  credentials_own: boolean;
  using_fallback_credentials: boolean;
  enabled: boolean;
}

export interface BrowserAccountStatus {
  account: BrowserAccountInfo;
  cdp: BrowserStatus['cdp'];
  login: BrowserLogin;
  verdict: BrowserVerdict;
  checks?: BrowserCheck[];
  overall?: BrowserStatus['overall'];
  pages: BrowserTab[];
  counts: Record<string, number>;
  chat?: Record<string, unknown> | null;
  queue: {
    running: boolean;
    depth: number;
    current: { id: string; type: string; account_id: string; started_at: number } | null;
  };
  monitor: {
    ok?: boolean;
    alive?: boolean;
    pid?: number | null;
    tail?: string[];
    shared_from?: string;
    note?: string;
  };
}

/* ------------------------- 状态监控（1688 浏览器 / 登录态） ------------------------- */

export type CheckLevel = 'ok' | 'warn' | 'bad' | 'idle';

/** 一条检测项：判定与文案都由后端算好，前端只负责显示 */
export interface BrowserCheck {
  key: string;
  label: string;
  ok: boolean;
  level: CheckLevel;
  detail: string;
}

export interface BrowserTab {
  id: string;
  kind: 'chat' | 'search' | 'results' | 'other';
  kind_cn: string;
  title: string;
  url: string;
  imageId?: string;
  chatUid?: string;
  is_login_page?: boolean;
}

export interface BrowserLogin {
  logged_in?: boolean;
  validity?: string;
  account?: string;
  member_id?: string;
  cookie_count?: number;
  markers?: string[];
  weak_markers?: string[];
  login_page_tabs?: number;
  nearest_expiry?: number | null;
  reason?: string;
  cookie_login?: boolean;
  server?: {
    ok?: boolean;
    logged_in?: boolean;
    status?: number;
    final_url?: string;
    checked_url?: string;
    login_redirect?: boolean;
    error?: string;
    cached?: boolean;
    elapsed_ms?: number;
  };
  items?: Array<{ name: string; domain: string; expires: number; session: boolean }>;
}

export interface BrowserVerdict {
  state?: string;
  ok?: boolean;
  label?: string;
  reason?: string;
}

export interface BrowserStatus {
  at: number | null;
  overall: { ok: boolean; label: string; reason: string; failed: string[]; warnings: string[] };
  checks: BrowserCheck[];
  cdp: { reachable?: boolean; base?: string; browser?: string; protocol?: string; error?: string | null };
  login: BrowserLogin;
  verdict: BrowserVerdict;
  pages: BrowserTab[];
  counts: Record<string, number>;
  chat?: Record<string, unknown> | null;
  /** 登录页当前状态（自动滑块失败或等待短信验证码时，这里说明卡在哪一步） */
  login_page?: BrowserLoginPageState | null;
  chat_note?: string | null;
  probe_error?: string | null;
  chrome?: {
    ok?: boolean;
    action?: string;
    error?: string | null;
    note?: string | null;
    launched?: boolean;
    killed?: number[];
    profileDir?: string;
    debugChrome?: { count?: number; mainPid?: number | null; pids?: number[]; startedAt?: string | null };
  };
  /** chrome.exe 路径：页面设置 / 环境变量 / 自动检测 */
  chrome_path?: BrowserChromePath;
  monitor: Flows['monitor'];
  queue: Flows['queue'];
  target: {
    cdp_base: string;
    cdp_port: number;
    profile_dir: string;
    start_url: string;
    control_script: string;
    control_script_exists: boolean;
  };
}

export interface BrowserChromePath {
  /** 页面里保存的值（空 = 没设过） */
  configured: string;
  /** setting = 页面设置，env = 环境变量 CHROME_EXE，auto = 自动检测 */
  source: 'setting' | 'env' | 'auto';
  source_cn: string;
  /** 实际会用的那个路径 */
  resolved: string;
  exists: boolean;
  candidates: string[];
  profile_dir: string;
  env_value: string;
  error?: string | null;
}

/** 登录页当前状态（「立即体检」时读一次，用于说明卡在哪一步） */
export interface BrowserLoginPageState {
  target_id?: string;
  url?: string;
  user_filled?: boolean;
  pass_filled?: boolean;
  user_value?: string;
  submit_visible?: boolean;
  slider_visible?: boolean;
  risk_verify?: boolean;
  sms_visible?: boolean;
  keep_visible?: boolean;
  error_text?: string;
  hint?: string;
  error?: string;
  verdict?: { state: string; detail: string };
}

/** 1688 登录凭证：密码只回"有没有存"，永不回显 */
export interface BrowserLoginInfo {
  account: string;
  has_password: boolean;
  note: string;
  credentials_own?: boolean;
  using_fallback_credentials?: boolean;
}

export interface BrowserStep {
  step: string;
  ok: boolean;
  detail: string;
}
