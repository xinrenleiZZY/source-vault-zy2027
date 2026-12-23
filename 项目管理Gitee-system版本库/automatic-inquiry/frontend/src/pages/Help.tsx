import { useMemo, useState } from 'react';
import {
  Alert,
  Anchor,
  Button,
  Card,
  Checkbox,
  Col,
  Collapse,
  Descriptions,
  Empty,
  Input,
  Progress,
  Row,
  Select,
  Space,
  Steps,
  Table,
  Tag,
  Typography
} from 'antd';
import {
  ApiOutlined,
  BookOutlined,
  BugOutlined,
  ChromeOutlined,
  CheckCircleOutlined,
  CustomerServiceOutlined,
  FileExcelOutlined,
  PictureOutlined,
  PlayCircleOutlined,
  QuestionCircleOutlined,
  RocketOutlined,
  SafetyCertificateOutlined,
  TeamOutlined
} from '@ant-design/icons';
import { Link } from 'react-router-dom';

const { Title, Text, Paragraph } = Typography;

const NAV_ITEMS = [
  { key: 'help-newbie', href: '#help-newbie', title: '新手教程' },
  { key: 'help-start', href: '#help-start', title: '标准操作流程' },
  { key: 'help-pages', href: '#help-pages', title: '页面功能' },
  { key: 'help-task', href: '#help-task', title: '任务流程' },
  { key: 'help-compare', href: '#help-compare', title: '比价与客户' },
  { key: 'help-library', href: '#help-library', title: '图片与短语' },
  { key: 'help-ai', href: '#help-ai', title: 'AI 自动回复' },
  { key: 'help-troubleshooting', href: '#help-troubleshooting', title: '故障排查' },
  { key: 'help-faq', href: '#help-faq', title: '常见问题' },
  { key: 'help-safety', href: '#help-safety', title: '使用规范' }
];

const NEWBIE_CHECKLIST = [
  {
    key: 'login',
    title: '确认账户和权限',
    description: '已从企业门户进入系统，并知道自己使用的是哪个 1688 子账户。',
    path: '/monitor',
    action: '检查账户'
  },
  {
    key: 'browser',
    title: '确认三个浏览器实例正常',
    description: '状态监控中 Chrome、调试端口、1688 登录态和常驻监听均为正常。',
    path: '/monitor',
    action: '打开状态监控'
  },
  {
    key: 'image',
    title: '准备产品图片',
    description: '图片库中已有本次产品图，图片清晰且能正常预览。',
    path: '/images',
    action: '准备图片'
  },
  {
    key: 'phrase',
    title: '准备询价短语',
    description: '快捷短语包含产品信息、规格、数量和需要供应商回答的问题。',
    path: '/phrases',
    action: '准备短语'
  },
  {
    key: 'template',
    title: '选择业务参数方案',
    description: '已确认联系家数、超时、追问次数、运行时长和飞书目标群。',
    path: '/pricing-templates',
    action: '检查方案'
  },
  {
    key: 'task',
    title: '创建并核对任务',
    description: '任务名称、产品图、短语、运行账户和业务参数均正确。',
    path: '/campaigns',
    action: '创建任务'
  },
  {
    key: 'flow',
    title: '启动后确认进入流程',
    description: '任务中心能看到当前流程号、步骤状态和正在执行的子作业。',
    path: '/task-center',
    action: '查看任务中心'
  },
  {
    key: 'result',
    title: '核对结果并导出',
    description: '已检查客户回复、报价字段、比价表，并按需发送飞书或导出文件。',
    path: '/compare',
    action: '查看比价表'
  }
];

const FAQ_CATEGORIES = [
  '全部',
  '准备资料',
  '登录与浏览器',
  '启动与队列',
  '客户与结果',
  '飞书与导出',
  '故障排查'
];

const pageRows = [
  {
    page: '首页仪表盘',
    path: '/',
    purpose: '查看系统健康、客户/消息/报价数量、近 14 天消息趋势和最近业务事件。'
  },
  {
    page: '实时流程大屏',
    path: '/live-flow',
    purpose: '集中查看多账户正在运行的流程、账户在线状态、队列深度和近期完成情况。'
  },
  {
    page: '状态监控',
    path: '/monitor',
    purpose: '检查 Chrome、1688 登录、常驻监听和串行队列；执行启动、停止、体检和自动登录。'
  },
  {
    page: '任务列表',
    path: '/campaigns',
    purpose: '新建任务；主操作提供全自动比价、查看和终止当前流程；“更多”中提供任务结果详情、暂停/恢复、编辑、复制为新任务和归档。'
  },
  {
    page: '比价配置方案',
    path: '/pricing-templates',
    purpose: '保存商品搜索方式和常用业务参数，新建任务时一键套用。'
  },
  {
    page: '任务中心',
    path: '/task-center',
    purpose: '查看全自动流程的父流程、每一步状态、子作业和终止操作。'
  },
  {
    page: '日志中心',
    path: '/logs',
    purpose: '查询排队中、执行中和历史作业，查看进度、错误、日志和审计信息。'
  },
  {
    page: '比价表',
    path: '/compare',
    purpose: '对照页面价和真实报价，查看结论、达标情况，并导出 Excel 或 CSV。'
  },
  {
    page: '客户中心',
    path: '/customers',
    purpose: '查看客户台账、完整聊天记录、任务结果与信息收集状态。'
  },
  {
    page: '客户管理',
    path: '/customer-admin',
    purpose: '维护白名单、黑名单和放弃名单，可设为全局或指定任务生效。'
  },
  {
    page: '图片库',
    path: '/images',
    purpose: '上传、同步和管理产品图片；默认每页 8 张，可切换 8/20/100。'
  },
  {
    page: '快捷短语',
    path: '/phrases',
    purpose: '维护询价文字、配图和产品关键词；默认每页 5 条，可切换 5/10/20/50/100。'
  },
  {
    page: '知识库',
    path: '/knowledge',
    purpose: '查看固定回答、风险红线、字段映射、解析规则和最近命中记录。'
  },
  {
    page: '参数设置',
    path: '/settings',
    purpose: '配置发送数量、价格要求、队列粒度、发送间隔、每小时上限和免打扰时段。'
  },
  {
    page: 'IT 配置中心',
    path: '/it-config',
    purpose: '维护飞书机器人、目标群、AI 模型路由和系统集成参数。'
  },
  {
    page: '账户设置',
    path: '/account/settings',
    purpose: '调整当前门户账户的主题、语言、任务通知和最近事件通知。'
  }
];

const taskStatus = [
  { name: '草稿', value: 'draft', meaning: '任务已创建，尚未开始执行。' },
  { name: '任务已启用', value: 'running', meaning: '允许调度、采集和自动流程继续推进。' },
  { name: '已暂停', value: 'paused', meaning: '停止后续调度和追问；已联系、已采集和报价数据继续保留，恢复后不会自动重跑历史步骤。' },
  { name: '已停止', value: 'stopped', meaning: '任务流程停止，可按实际情况恢复或归档。' },
  { name: '已完成', value: 'done', meaning: '业务阶段完成，但仍可查看数据或补发飞书。' },
  { name: '已归档', value: 'archived', meaning: '终止并冻结为只读留档，自动导出最终比价表 CSV；不能继续启动、发送或追问，需先取消归档才能恢复操作。' }
];

const flowStatus = [
  { name: '待执行', value: 'pending', meaning: '步骤已排期，但还未到达计划执行时间。' },
  { name: '已入队', value: 'queued', meaning: '子作业已进入账户队列，等待该账户前一个动作完成。' },
  { name: '执行中', value: 'running', meaning: 'Worker 已领取作业，正在操作浏览器或执行后台处理。' },
  { name: '已完成', value: 'done', meaning: '该步骤已成功结束，系统会创建或排期下一步骤。' },
  { name: '失败', value: 'failed', meaning: '步骤发生错误；需要查看错误文本、子作业日志后再处理。' },
  { name: '已取消', value: 'canceled', meaning: '任务被暂停、终止或状态校验未通过；不会继续调度下一步骤。' }
];

const resultStatus = [
  { label: '待回复', color: 'blue', meaning: '已经联系，仍在等待供应商回复或补充信息。' },
  { label: '信息已集齐', color: 'green', meaning: '报价所需字段已经收齐，可以参与完整比价。' },
  { label: '不做此款', color: 'default', meaning: '供应商明确表示不做，停止继续追问。' },
  { label: '信息不全', color: 'orange', meaning: '追问达到上限仍未给出报价所需信息。' },
  { label: '需人工联系', color: 'red', meaning: '供应商要求联系负责人或转其他沟通方式。' }
];

const troubleshootingRows = [
  {
    symptom: '提示“已进入 NO2 队列，当前排在第 1 位”',
    check: '任务中心 → 当前流程的子作业',
    action: '表示作业已提交到账户队列，不一定已经开始操作浏览器。看到“执行中”后才表示 Worker 已取走作业。'
  },
  {
    symptom: '流程显示“已创建，等待后台调度”',
    check: '任务中心刷新的流程号、日志中心',
    action: '通常会在数秒内出现首个子作业；若长时间没有作业，检查队列深度和状态监控。'
  },
  {
    symptom: '任务显示“任务已启用”，但当前流程是“已取消”',
    check: '任务中心的流程下拉、创建时间',
    action: '你可能正在查看旧流程。选择列表中最新的流程号，再核对最新步骤和子作业。'
  },
  {
    symptom: '重新恢复任务后流程马上取消',
    check: '流程错误、状态监控',
    action: 'V1.4.0 起启动前会等待业务库状态同步；如仍出现，请记录流程号并检查状态同步和日志。'
  },
  {
    symptom: '客户有报价或询价记录，但聊天消息为 0',
    check: '客户中心 → 客户详情',
    action: '逐条聊天尚未入库时，系统仍会展示已保存的询价发送记录和报价记录。可点击“抓全历史”补抓。'
  },
  {
    symptom: '任务筛选后客户列表为空',
    check: '创建人、任务、跟进结果、日期范围',
    action: '先清空所有筛选，再只选任务号。注意日期筛选按会话最后一条消息时间计算。'
  },
  {
    symptom: '飞书显示发送成功但群里没找到',
    check: '任务绑定的应用机器人、目标群和群消息历史',
    action: '确认查看的是任务绑定的群，而不是系统默认群；必要时从任务结果重新发送。'
  },
  {
    symptom: '采集反复提示“会话列表里找不到”',
    check: '对应账户的浏览器页面、登录态和当前聊天页',
    action: '先确认调试 Chrome 仍打开 1688 旺旺聊天页。状态正常时等待下一轮采集，不要重复启动全自动。'
  }
];

const faqs = [
  {
    key: 'faq-monitor',
    category: '登录与浏览器',
    keywords: '浏览器 正常 1688 未登录 调试端口 滑块 验证码',
    label: '状态监控显示浏览器正常，但提示 1688 未登录',
    children: (
      <Paragraph>
        端口正常只代表 Chrome 调试实例在线，不代表登录态有效。请到
        <Link to="/monitor"> 状态监控 </Link>
        点击“一键登录”或“立即体检”。出现滑块或短信验证码时需要人工完成。
      </Paragraph>
    )
  },
  {
    key: 'faq-idle',
    category: '启动与队列',
    keywords: '任务已启用 进行中 没有消息 报价 采集 推进 补发',
    label: '任务显示“任务已启用”，但一直没有新消息或报价',
    children: (
      <Paragraph>
        先检查状态监控中的常驻监听和串行队列，再到任务中心确认最新全自动流程是否仍在执行。
        任务列表主操作只有“全自动比价 / 查看 / 终止”；如需结束当前执行，直接点“终止”。
        暂停只会停止后续调度，不会替代终止。如果是监听或页面失效，可刷新聊天页或收敛标签页。
      </Paragraph>
    )
  },
  {
    key: 'faq-queue',
    category: '启动与队列',
    keywords: '排队 队列 第1位 占用 浏览器 当前作业',
    label: '点击操作后提示“浏览器正被另一个流程占用”',
    children: (
      <Paragraph>
        系统只允许一个浏览器动作同时执行。请等待当前作业结束，不要重复启动任务或同时打开多个浏览器操作。
        可在任务中心或日志中心查看当前正在执行的作业。
      </Paragraph>
    )
  },
  {
    key: 'faq-task-flow',
    category: '启动与队列',
    keywords: '任务已启用 进行中 没有流程 流程未启动 当前流程 旧流程 已取消',
    label: '任务显示“任务已启用”，但看不到正在跑的流程',
    children: (
      <Paragraph>
        进入
        <Link to="/task-center"> 任务中心 </Link>
        ，先刷新任务和流程列表，再选择创建时间最新的流程。旧流程即使已取消也会保留在历史记录里；
        选中旧流程不代表当前任务仍在执行。“任务已启用”只表示允许调度，还需要存在活跃流程和子作业才会操作浏览器。
      </Paragraph>
    )
  },
  {
    key: 'faq-duration',
    category: '故障排查',
    keywords: '运行时长 274分钟 卡死 已取消 时间 增长',
    label: '已取消的流程为什么显示运行了很久',
    children: (
      <Paragraph>
        V1.4.0 起，已完成、失败和已取消的流程会使用流程状态更新时间作为结束时间。
        如果你仍看到已取消流程的用时持续增长，请刷新页面；若仍未更新，说明浏览器还缓存着旧版前端资源。
      </Paragraph>
    )
  },
  {
    key: 'faq-sso',
    category: '登录与浏览器',
    keywords: '登录 企业门户 SSO 自动跳转 登录失败 留在登录页',
    label: '打开登录页后为什么自动跳转企业门户',
    children: (
      <Paragraph>
        登录页会自动发起企业门户单点登录。认证成功后会回到原目标页面；门户不可用或授权失败时会返回本系统登录页并显示原因，
        不会无限跳转。可以点击“企业门户登录（SSO）”手动重试。
      </Paragraph>
    )
  },
  {
    key: 'faq-price',
    category: '客户与结果',
    keywords: '页面价 报价 不同 单价 比价 归一化',
    label: '页面价和真实报价为什么不同',
    children: (
      <Paragraph>
        页面价是商品搜索结果卡片上的参考价，真实报价来自供应商在聊天中的回复。
        系统会把“页面价+0.1”“按页面价减 2 元”等口径换算成可比单价，并据此判断高于、低于或持平。
      </Paragraph>
    )
  },
  {
    key: 'faq-drop',
    category: '客户与结果',
    keywords: '不做此款 停止追问 客户 AI 误判 恢复',
    label: '供应商说不做这款，系统还会继续问吗',
    children: (
      <Paragraph>
        不会。AI 或规则判断为“不做此款”后，该客户会进入停止追踪状态，不再主动追问。
        如果判断有误，可在客户管理中恢复，或手动补分析。
      </Paragraph>
    )
  },
  {
    key: 'faq-feishu',
    category: '飞书与导出',
    keywords: '飞书 比价表 没收到 推送 默认群 CSV 文件',
    label: '任务完成后没有收到飞书比价表',
    children: (
      <Paragraph>
        检查任务归档或推送时是否勾选飞书、默认群是否已配置。即使自动推送失败，也可在任务列表点击“推送飞书”手动补发，
        或在比价表页下载 Excel/CSV。
      </Paragraph>
    )
  },
  {
    key: 'faq-delete',
    category: '准备资料',
    keywords: '图片库 短语库 删除 页码 分页',
    label: '图片库或短语库删除后为什么页数发生变化',
    children: (
      <Paragraph>
        分页按删除后的最新总数自动计算。如果删除的是最后一页最后一条，页面会自动回到仍有数据的最后一页。
      </Paragraph>
    )
  },
  {
    key: 'faq-api',
    category: '故障排查',
    keywords: 'API 字段 接口 接入 文档',
    label: '需要接入系统或查看字段定义',
    children: (
      <Paragraph>
        打开账号菜单中的“API 文档”，或访问
        <Button type="link" href="/api-docs.html" target="_blank" rel="noopener"> 在线 API 文档 </Button>。
      </Paragraph>
    )
  }
];

const NEWBIE_STORAGE_KEY = 'ais.help.newbie-checklist';

export default function Help() {
  const [completed, setCompleted] = useState<string[]>(() => {
    try {
      const raw = localStorage.getItem(NEWBIE_STORAGE_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed.map(String) : [];
    } catch {
      return [];
    }
  });
  const [faqQuery, setFaqQuery] = useState('');
  const [faqCategory, setFaqCategory] = useState('全部');

  const completedCount = NEWBIE_CHECKLIST.filter((item) => completed.includes(item.key)).length;
  const completedPercent = Math.round((completedCount / NEWBIE_CHECKLIST.length) * 100);
  const filteredFaqs = useMemo(() => {
    const query = faqQuery.trim().toLowerCase();
    return faqs.filter((item) => {
      if (faqCategory !== '全部' && item.category !== faqCategory) return false;
      if (!query) return true;
      return `${item.label} ${item.category} ${item.keywords}`.toLowerCase().includes(query);
    });
  }, [faqCategory, faqQuery]);

  const toggleChecklist = (key: string, checked: boolean) => {
    setCompleted((current) => {
      const next = checked
        ? Array.from(new Set([...current, key]))
        : current.filter((item) => item !== key);
      try {
        localStorage.setItem(NEWBIE_STORAGE_KEY, JSON.stringify(next));
      } catch {
        /* 浏览器禁用本地存储时仍允许本页使用 */
      }
      return next;
    });
  };

  return (
    <div className="help-page">
      <style>{`
        .help-page .help-section { scroll-margin-top: 82px; margin-bottom: 16px; }
        .help-page .help-hero {
          overflow: hidden;
          border: 0;
          background:
            radial-gradient(circle at 92% 10%, rgba(59,111,224,.16), transparent 34%),
            linear-gradient(120deg, #edf4ff 0%, #f9fbff 55%, #ffffff 100%);
        }
        .help-page .help-hero-icon {
          width: 54px; height: 54px; border-radius: 16px; display: grid; place-items: center;
          color: #fff; font-size: 25px; background: linear-gradient(135deg,#2559d6,#67a1ff);
          box-shadow: 0 10px 26px rgba(37,89,214,.25);
        }
        .help-page .help-nav { position: sticky; top: 78px; }
        .help-page .help-nav .ant-anchor-wrapper { margin-left: -4px; }
        .help-page .help-nav .ant-anchor-ink::before { background: #dfe7f4; }
        .help-page .help-step-title { font-weight: 650; }
        .help-page .help-tip { border-radius: 10px; }
        .help-page .help-newbie-card {
          overflow: hidden;
          border: 1px solid rgba(59,111,224,.16);
          background:
            radial-gradient(circle at 100% 0%, rgba(122,90,248,.10), transparent 34%),
            linear-gradient(145deg, #ffffff 0%, #f8fbff 100%);
        }
        .help-page .help-checklist-item {
          height: 100%;
          border: 1px solid var(--border-subtle);
          border-radius: 12px;
          padding: 13px;
          background: var(--surface);
          transition: border-color .2s ease, box-shadow .2s ease;
        }
        .help-page .help-checklist-item.is-complete {
          border-color: rgba(24,160,88,.36);
          box-shadow: inset 0 0 0 1px rgba(24,160,88,.08);
        }
        .help-page .help-checklist-index {
          width: 26px; height: 26px; flex: none; border-radius: 50%;
          display: grid; place-items: center; font-size: 12px; font-weight: 700;
          color: #315fcf; background: #eaf1ff;
        }
        .help-page .help-faq-toolbar {
          display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 14px;
        }
        .help-page code { font-size: 12px; }
        @media (max-width: 991px) {
          .help-page .help-nav { position: static; }
        }
      `}</style>

      <Space direction="vertical" size={16} style={{ width: '100%' }}>
        <Card className="help-hero">
          <Row gutter={[24, 20]} align="middle">
            <Col xs={24} md={18}>
              <Space size={16} align="start">
                <div className="help-hero-icon"><QuestionCircleOutlined /></div>
                <div>
                  <Title level={2} style={{ margin: 0 }}>帮助中心与新手教程</Title>
                  <Paragraph style={{ margin: '8px 0 0', color: 'var(--ink-soft)', fontSize: 14 }}>
                    第一次使用请按“新手教程”逐项完成；熟悉后可从页面速查、故障排查和常见问题中快速找到操作说明。
                  </Paragraph>
                </div>
              </Space>
            </Col>
            <Col xs={24} md={6} style={{ textAlign: 'right' }}>
              <Space wrap>
                <Link to="/monitor"><Button icon={<ChromeOutlined />}>检查运行状态</Button></Link>
                <Link to="/campaigns"><Button type="primary" icon={<RocketOutlined />}>开始创建任务</Button></Link>
              </Space>
            </Col>
          </Row>
        </Card>

        <Alert
          className="help-tip"
          type="warning"
          showIcon
          message="首次使用建议先完成状态检查，并只联系 3～5 家商家验证效果"
          description="执行任务期间不要关闭调试 Chrome、停止监听或重复启动全自动。系统按账户使用串行队列执行搜图、联系商家、发送消息和采集回复。"
        />

        <Card
          id="help-newbie"
          className="help-section help-newbie-card"
          title={<Space><BookOutlined /><span>新手教程：第一次跑通询价任务</span></Space>}
          extra={
            <Space>
              <Text type="secondary">已完成 {completedCount}/{NEWBIE_CHECKLIST.length}</Text>
              <Progress
                percent={completedPercent}
                size="small"
                style={{ width: 130, margin: 0 }}
                strokeColor="#18a058"
              />
              {completedCount ? (
                <Button
                  size="small"
                  onClick={() => {
                    setCompleted([]);
                    try {
                      localStorage.removeItem(NEWBIE_STORAGE_KEY);
                    } catch {
                      /* 忽略本地存储异常 */
                    }
                  }}
                >
                  重置
                </Button>
              ) : null}
            </Space>
          }
        >
          <Space direction="vertical" size={14} style={{ width: '100%' }}>
            <Alert
              type="info"
              showIcon
              icon={<PlayCircleOutlined />}
              message="按顺序勾选下面 8 项，就完成一次可追踪、可复核的全自动询价"
              description="进度只保存在当前浏览器；更换电脑或清除浏览器数据后会重新开始。"
            />
            <Row gutter={[12, 12]}>
              {NEWBIE_CHECKLIST.map((item, index) => {
                const done = completed.includes(item.key);
                return (
                  <Col xs={24} md={12} xl={6} key={item.key}>
                    <div className={`help-checklist-item${done ? ' is-complete' : ''}`}>
                      <Space direction="vertical" size={10} style={{ width: '100%' }}>
                        <Space align="start" style={{ width: '100%', justifyContent: 'space-between' }}>
                          <Space align="start">
                            <span className="help-checklist-index">
                              {done ? <CheckCircleOutlined style={{ color: '#18a058' }} /> : index + 1}
                            </span>
                            <Checkbox
                              checked={done}
                              onChange={(event) => toggleChecklist(item.key, event.target.checked)}
                            >
                              <Text strong>{item.title}</Text>
                            </Checkbox>
                          </Space>
                        </Space>
                        <Text type="secondary" style={{ minHeight: 42, display: 'block', fontSize: 12.5 }}>
                          {item.description}
                        </Text>
                        <Link to={item.path}>
                          <Button size="small" type={done ? 'default' : 'primary'} ghost={!done}>
                            {item.action}
                          </Button>
                        </Link>
                      </Space>
                    </div>
                  </Col>
                );
              })}
            </Row>
            <Alert
              type="success"
              showIcon
              message="新手最容易忽略的三件事"
              description="① 先看当前账户是否已登录，而不是只看调试端口；② 队列第 1 位不等于已经开始操作浏览器；③ 任务状态为“任务已启用”不一定代表当前查看的是最新流程，务必核对流程号和创建时间。"
            />
          </Space>
        </Card>

        <Row gutter={[20, 20]}>
          <Col xs={24} lg={5}>
            <Card size="small" title="教程目录" className="help-nav">
              <Anchor affix={false} items={NAV_ITEMS} />
            </Card>
          </Col>

          <Col xs={24} lg={19}>
            <Card id="help-start" className="help-section" title="一、标准操作流程：完成一次全自动询价">
              <Steps
                direction="vertical"
                current={-1}
                items={[
                  {
                    title: <span className="help-step-title">登录并确认权限</span>,
                    description: '从企业门户进入系统。管理员/管理经理可修改参数和客户名单；普通用户可使用询价、比价和资料管理功能。'
                  },
                  {
                    title: <span className="help-step-title">检查浏览器与 1688 登录态</span>,
                    description: '进入“状态监控”，确认 Chrome、1688 账号、登录有效性、页面、监听、Bridge 和队列均正常。异常时先点“一键启动”或“立即体检”。'
                  },
                  {
                    title: <span className="help-step-title">准备产品图片和询价短语</span>,
                    description: '在“图片库”上传产品图，在“快捷短语”中维护询价文字、配图和产品关键词。图片和短语可以互相绑定；关键词搜索模式下图片仅用于发送，不参与搜索。'
                  },
                  {
                    title: <span className="help-step-title">选择或创建配置方案</span>,
                    description: '如有常用设置，可先在“比价配置方案”保存商品搜索方式和业务参数；临时需求也可以直接使用全局参数。'
                  },
                  {
                    title: <span className="help-step-title">创建比价任务</span>,
                    description: '进入“任务列表”新建任务，选择“以图搜图 + 关键词”或“关键词搜索”，再选择产品图和询价短语。关键词搜索模式必须填写关键词。'
                  },
                  {
                    title: <span className="help-step-title">执行“全自动比价”</span>,
                    description: '确认预览无误后启动。作业会先进入对应账户队列；提示“等待后台调度”或“当前第 1 位”时请耐心等待，不要重复点击。'
                  },
                  {
                    title: <span className="help-step-title">在任务中心核对最新流程</span>,
                    description: '确认流程号的创建时间是最新的，并查看当前步骤、子作业和进度。“任务已启用”只表示允许调度；真正是否在工作，要看最新流程和子作业是否为“执行中”。'
                  },
                  {
                    title: <span className="help-step-title">核对结果并归档</span>,
                    description: '在“客户中心”查看原始询价和往来记录，在“比价表”核对报价，按需发送飞书或下载 Excel/CSV。确认数据完整后再归档任务。'
                  }
                ]}
              />
            </Card>

            <Card id="help-pages" className="help-section" title="二、功能页面速查">
              <Table
                rowKey="path"
                size="small"
                pagination={false}
                dataSource={pageRows}
                columns={[
                  {
                    title: '页面',
                    dataIndex: 'page',
                    width: 145,
                    render: (value: string, row: { path: string }) => <Link to={row.path}>{value}</Link>
                  },
                  { title: '主要用途', dataIndex: 'purpose' }
                ]}
              />
            </Card>

            <Card id="help-task" className="help-section" title="三、任务状态与执行流程">
              <Space direction="vertical" size={16} style={{ width: '100%' }}>
                <Descriptions bordered size="small" column={{ xs: 1, md: 2 }}>
                  <Descriptions.Item label="已搜图">已完成图片上传和目标商品搜索。</Descriptions.Item>
                  <Descriptions.Item label="已联系">已打开商家会话并发送询价短语。</Descriptions.Item>
                  <Descriptions.Item label="已采集">已读取聊天回复并解析报价字段。</Descriptions.Item>
                  <Descriptions.Item label="待开始">任务已创建，尚未执行第一步。</Descriptions.Item>
                </Descriptions>
                <Table
                  rowKey="value"
                  size="small"
                  pagination={false}
                  dataSource={taskStatus}
                  columns={[
                    { title: '状态', dataIndex: 'name', width: 100, render: (v: string) => <Tag>{v}</Tag> },
                    { title: '内部值', dataIndex: 'value', width: 120, render: (v: string) => <Text code>{v}</Text> },
                    { title: '说明', dataIndex: 'meaning' }
                  ]}
                />
                <div>
                  <Text strong>全自动流程步骤状态</Text>
                  <Table
                    style={{ marginTop: 8 }}
                    rowKey="value"
                    size="small"
                    pagination={false}
                    dataSource={flowStatus}
                    columns={[
                      { title: '状态', dataIndex: 'name', width: 100, render: (v: string) => <Tag>{v}</Tag> },
                      { title: '内部值', dataIndex: 'value', width: 120, render: (v: string) => <Text code>{v}</Text> },
                      { title: '说明', dataIndex: 'meaning' }
                    ]}
                  />
                </div>
                <Alert
                  type="warning"
                  showIcon
                  message="“当前第 1 位”表示排队位置，不代表浏览器已经开始工作"
                  description="队列显示“第 1 位”时，作业已经提交到对应 1688 账户，但可能仍在等待正在执行的浏览器动作。只有子作业显示“执行中”并且进度开始变化，才表示 Worker 已领取该作业。"
                />
                <Alert
                  type="info"
                  showIcon
                  icon={<ApiOutlined />}
                  message="三种发送模式"
                  description="真实发送：send；只填聊天框不发：draft；只解析规划不操作浏览器：dry。首次调试或修改话术时建议先用 draft。"
                />
              </Space>
            </Card>

            <Card id="help-compare" className="help-section" title="四、比价表、客户结果与导出">
              <Space direction="vertical" size={16} style={{ width: '100%' }}>
                <Row gutter={[12, 12]}>
                  {resultStatus.map((item) => (
                    <Col xs={24} md={12} xl={8} key={item.label}>
                      <Card size="small">
                        <Space direction="vertical" size={4}>
                          <Tag color={item.color}>{item.label}</Tag>
                          <Text type="secondary">{item.meaning}</Text>
                        </Space>
                      </Card>
                    </Col>
                  ))}
                </Row>
                <Descriptions bordered size="small" column={1}>
                  <Descriptions.Item label="页面价">搜索结果商品卡上的参考价格。</Descriptions.Item>
                  <Descriptions.Item label="真实单价">从供应商聊天回复中解析并归一化后的可比价格。</Descriptions.Item>
                  <Descriptions.Item label="价格结论">系统自动判断高于、低于或与页面价持平，并额外标记是否达到预期价。</Descriptions.Item>
                  <Descriptions.Item label="简洁表">统一展示起订量、运费、工期、退款、次品率、保密协议和次品条款确认，便于横向比较。</Descriptions.Item>
                </Descriptions>
                <Alert
                  type="info"
                  showIcon
                  message="客户中心的筛选与聊天记录"
                  description="创建人、任务、跟进结果和日期筛选可以组合使用；日期按会话最后一条消息时间计算。若逐条聊天消息尚未入库，客户详情仍会展示已保存的询价发送记录和报价记录；发送状态 partial 表示图片和文字并非同时发送成功。"
                />
                <Space wrap>
                  <Link to="/compare"><Button icon={<FileExcelOutlined />}>打开比价表</Button></Link>
                  <Link to="/customers"><Button icon={<TeamOutlined />}>查看客户往来</Button></Link>
                </Space>
              </Space>
            </Card>

            <Card id="help-library" className="help-section" title="五、图片库、快捷短语与参数设置">
              <Row gutter={[16, 16]}>
                <Col xs={24} xl={8}>
                  <Card size="small" title={<Space><PictureOutlined />图片库</Space>}>
                    <Paragraph>支持上传、目录同步、图片修复、预览和绑定短语。图片库默认每页 8 张，可切换 8/20/100。</Paragraph>
                  </Card>
                </Col>
                <Col xs={24} xl={8}>
                  <Card size="small" title={<Space><RocketOutlined />快捷短语</Space>}>
                    <Paragraph>短语包含文字、配图、关键词和标签。关键词会用于结果页二次搜索，并在联系前辅助 AI 审核商品名称。</Paragraph>
                    <Paragraph>短语库默认每页 5 条，可切换 5/10/20/50/100。</Paragraph>
                  </Card>
                </Col>
                <Col xs={24} xl={8}>
                  <Card size="small" title={<Space><SafetyCertificateOutlined />参数护栏</Space>}>
                    <Paragraph>联系数量、同时处理会话数、发送间隔、每小时上限、免打扰和全局联系上限共同保护 1688 账号。</Paragraph>
                  </Card>
                </Col>
              </Row>
            </Card>

            <Card id="help-ai" className="help-section" title="六、AI 自动回复与人工介入">
              <Paragraph>
                AI 会根据供应商回复提取单价、起订量、运费、打样工期、大货工期、打样费金额及可退状态、次品率、保密协议和次品条款确认，
                同时判断供应商是否做目标产品。信息缺失时会自动追问；超过追问上限后进入“信息不全”或“需人工联系”。
              </Paragraph>
              <Alert
                type="info"
                showIcon
                message="AI 有规则和知识库兜底"
                description="高风险问题、固定报价承诺、砍价红线等内容以知识库规则为准。AI 判断异常时，可在客户中心查看原话、在知识库查看命中的规则，并人工恢复或终止追踪。"
              />
            </Card>

            <Card
              id="help-troubleshooting"
              className="help-section"
              title={<Space><BugOutlined /><span>七、故障排查：先判断状态，再决定是否重试</span></Space>}
            >
              <Space direction="vertical" size={14} style={{ width: '100%' }}>
                <Alert
                  type="warning"
                  showIcon
                  message="不要因为页面暂时没有变化就重复启动全自动"
                  description="重复点击不会让任务跑得更快，反而容易产生重复操作或排队等待。先在任务中心确认最新流程、当前步骤和子作业状态。"
                />
                <Table
                  rowKey="symptom"
                  size="small"
                  pagination={false}
                  scroll={{ x: 980 }}
                  dataSource={troubleshootingRows}
                  columns={[
                    { title: '现象', dataIndex: 'symptom', width: 260 },
                    { title: '先检查哪里', dataIndex: 'check', width: 220 },
                    { title: '处理建议', dataIndex: 'action' }
                  ]}
                />
                <Space wrap>
                  <Link to="/task-center"><Button icon={<CustomerServiceOutlined />}>打开任务中心</Button></Link>
                  <Link to="/logs"><Button>查看日志中心</Button></Link>
                  <Link to="/monitor"><Button icon={<ChromeOutlined />}>检查浏览器状态</Button></Link>
                </Space>
              </Space>
            </Card>

            <Card id="help-faq" className="help-section" title="八、常见问题">
              <div className="help-faq-toolbar">
                <Input.Search
                  allowClear
                  value={faqQuery}
                  onChange={(event) => setFaqQuery(event.target.value)}
                  placeholder="搜索问题，例如：排队、飞书、聊天记录"
                  style={{ width: 360, maxWidth: '100%' }}
                />
                <Select
                  value={faqCategory}
                  onChange={setFaqCategory}
                  style={{ width: 160 }}
                  options={FAQ_CATEGORIES.map((value) => ({ value, label: value }))}
                />
                <Tag color="blue">找到 {filteredFaqs.length} 条</Tag>
              </div>
              {filteredFaqs.length ? (
                <Collapse
                  items={filteredFaqs.map(({ key, label, children }) => ({ key, label, children }))}
                  defaultActiveKey={['faq-monitor']}
                />
              ) : (
                <Empty
                  description="没有匹配的问题，试试更短的关键词或切换分类"
                  image={Empty.PRESENTED_IMAGE_SIMPLE}
                />
              )}
            </Card>

            <Card id="help-safety" className="help-section" title="九、使用规范与安全边界">
              <Space direction="vertical" size={10}>
                <Text>• 一次只运行一个浏览器动作；任务列表统一点击“全自动比价”，已有流程运行时先点“终止”，不要并行重复启动或发送。</Text>
                <Text>• 修改报价话术、发送间隔或批量数量前，先确认 1688 当前风控和账号状态。</Text>
                <Text>• 短信验证码、滑块失败和特殊风控页面需要人工处理，系统不会绕过。</Text>
                <Text>• 黑名单和放弃名单会阻止后续联系与追问；“暂停”位于“更多”且不打断当前步骤；“终止”会取消当前流程并暂停任务；归档会冻结任务并导出最终 CSV。</Text>
                <Text>• 遇到失败先看“日志中心”的作业错误，再看“状态监控”和“客户中心”的原始会话。</Text>
              </Space>
            </Card>
          </Col>
        </Row>
      </Space>
    </div>
  );
}
