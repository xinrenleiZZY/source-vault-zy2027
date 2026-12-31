/* Read-only 1688 WebIM collector used by the dedicated message-center bridge.
 *
 * This module intentionally reuses the already initialized `_imsdk` instance
 * in the logged-in chat page. It does not initialize authentication, create a
 * second WebSocket, switch conversations, or mark anything as read.
 */

import { attach, pickPage, evaluate } from '../../tools/qianniu/cdp-lib.mjs';

const CHAT_PATH = '/def_cbu_web_im/index.html';

const BOOTSTRAP = `(() => {
  const MC = window.__AIS_MC || (window.__AIS_MC = {
    queue: [], boundService: null, delegate: null, eventCount: 0,
    lastEventAt: 0, lastError: '', installedAt: Date.now()
  });
  MC.queue = Array.isArray(MC.queue) ? MC.queue : [];
  MC.eventCount = Number(MC.eventCount || 0);

  function sdkWindow() {
    let found = null;
    function walk(win, depth) {
      if (!win || depth > 4 || found) return;
      try {
        if (win._imsdk && typeof win._imsdk.getMessageService === 'function') {
          found = win;
          return;
        }
        Array.from(win.document.querySelectorAll('iframe')).forEach((frame) => {
          try { walk(frame.contentWindow, depth + 1); } catch {}
        });
      } catch {}
    }
    walk(window, 0);
    return found;
  }

  function safeObject(value) {
    if (value == null) return null;
    try {
      const text = JSON.stringify(value);
      if (!text || text.length > 80000) return null;
      return JSON.parse(text);
    } catch { return null; }
  }

  function normalizeNick(value) {
    let text = String(value || '').trim();
    text = text.replace(/^(?:cnalichn|cntaobao|cnalibaba|alibaba|enaliint|wangwang)/i, '');
    return text.replace(/^"+|"+$/g, '').trim();
  }

  function targetId(value) {
    if (typeof value === 'string' || typeof value === 'number') {
      return String(value).trim();
    }
    if (value && typeof value === 'object') {
      return String(
        value.targetId || value.uid || value.id || value.userId || ''
      ).trim();
    }
    return '';
  }

  function unwrapMessage(input) {
    let message = input;
    for (let depth = 0; depth < 4 && message && typeof message === 'object'; depth++) {
      if (message.code && message.code.messageId) return message;
      const next = message.message && typeof message.message === 'object'
        ? message.message
        : (message.messageData && typeof message.messageData === 'object'
          ? message.messageData : null);
      if (!next || next === message) break;
      message = next;
    }
    return message;
  }

  function messageText(message) {
    const original = message && message.originalData;
    if (original && typeof original === 'object' && typeof original.text === 'string') {
      return original.text.slice(0, 50000);
    }
    if (typeof message?.summary === 'string') return message.summary.slice(0, 50000);
    if (message?.content?.text && typeof message.content.text.content === 'string') {
      return message.content.text.content.slice(0, 50000);
    }
    if (message?.content?.text && typeof message.content.text === 'string') {
      return message.content.text.slice(0, 50000);
    }
    const nested = message?.originPaasMessageData?.message?.content;
    if (nested?.text && typeof nested.text.content === 'string') {
      return nested.text.content.slice(0, 50000);
    }
    if (nested?.text && typeof nested.text === 'string') {
      return nested.text.slice(0, 50000);
    }
    return '';
  }

  function serializeMessage(input) {
    const message = unwrapMessage(input && (input.message || input));
    if (!message || typeof message !== 'object') return null;
    const original = message.originalData;
    const originMessage = message.originPaasMessageData?.message || {};
    const ext = message.ext && typeof message.ext === 'object'
      ? message.ext
      : (message.extension && typeof message.extension === 'object'
        ? message.extension
        : (originMessage.extension && typeof originMessage.extension === 'object'
          ? originMessage.extension : {}));
    const sender = message.sender && typeof message.sender === 'object'
      ? message.sender : (originMessage.sender || {});
    const receiver = message.receiver && typeof message.receiver === 'object'
      ? message.receiver : {};
    const code = message.code && typeof message.code === 'object'
      ? message.code : {};
    let loginIdentityAvailable = false;
    let senderMatchesLogin = false;
    let senderMainMatchesLogin = false;
    let senderSameMaster = false;
    const canonicalSenderName = normalizeNick(
      ext.senderNickName || ext.sender_nick || message.senderName || sender.nick || ''
    ).slice(0, 500);
    const canonicalReceiverName = normalizeNick(
      ext.receiver_nick || ext.receiverNickName || message.receiverName || receiver.nick || ''
    ).slice(0, 500);
    try {
      const auth = window.__AIS_MC?.sdkWindow?._imsdk?.getAuthService?.();
      const rawLoginNick = String(auth?.getLoginNick?.() || '').trim();
      const loginNick = rawLoginNick.toLowerCase();
      const loginMaster = normalizeNick(rawLoginNick).split(':')[0].trim().toLowerCase();
      const loginUid = String(auth?.getLoginUid?.() || '').trim();
      const senderNames = [
        ext.senderNickName, ext.sender_nick, message.senderName, sender.nick,
      ].map(normalizeNick).map((value) => value.toLowerCase()).filter(Boolean);
      const senderMain = String(ext.senderMainUserId || '').trim();
      const senderUid = String(ext.senderUserId || '').trim();
      loginIdentityAvailable = !!(loginNick || loginUid);
      senderMatchesLogin = !!(loginNick && senderNames.includes(loginNick));
      senderMainMatchesLogin = !!(
        loginUid && ((senderMain && senderMain === loginUid) ||
                     (senderUid && senderUid === loginUid))
      );
      senderSameMaster = !!(
        loginMaster && senderNames.some((nick) => nick.split(':')[0].trim() === loginMaster)
      );
    } catch {}
    const sourceMessageId = String(
      code.messageId || message.messageId || originMessage.messageId || ''
    );
    const clientMessageId = String(
      code.clientId || message.clientId || message.uuid || originMessage.uuid || ''
    );
    const conversationCode = String(
      message.conversationCode || message.cid || message.messageData?.conversationCode ||
      message.originPaasMessageData?.message?.cid || ''
    );
    const sendTime = Number(
      message.sendTime || message.createAt || originMessage.createAt || 0
    );
    const imageUrl = original && typeof original === 'object'
      ? String(original.url || original.imageUrl || '') : '';
    return {
      sourceMessageId,
      clientMessageId,
      conversationCode,
      msgType: Number(message.msgType || 0),
      selfState: Number(message.selfState || 0),
      status: Number(message.status || 0),
      sendTime,
      senderId: targetId(sender) || targetId(message.sender) ||
        String(ext.senderUserId || ext.senderMainUserId || '').trim(),
      senderName: canonicalSenderName,
      receiverId: targetId(receiver) || targetId(message.receiver) ||
        String(ext.receiverUserId || ext.receiverMainUserId || '').trim(),
      receiverName: canonicalReceiverName,
      text: messageText(message),
      imageUrl,
      summary: String(message.summary || '').slice(0, 500),
      originalData: safeObject(original),
      ext: safeObject(ext),
      sourceType: String(message.sourceType || ext.pushMsgType || ''),
      loginIdentityAvailable,
      senderMatchesLogin,
      senderMainMatchesLogin,
      senderSameMaster,
    };
  }

  function enqueue(kind, value, meta) {
    try {
      const raw = Array.isArray(value) ? value
        : (value && (value.message || value.messages) ? (value.messages || [value.message]) : [value]);
      const messages = raw.map(serializeMessage).filter(Boolean);
      if (!messages.length) return;
      messages.forEach((message) => {
        if (MC.queue.length >= 2000) MC.queue.splice(0, MC.queue.length - 1500);
        MC.queue.push({
          kind: String(kind || 'message'),
          at: Date.now(),
          meta: safeObject(meta),
          message,
        });
      });
      MC.eventCount += messages.length;
      MC.lastEventAt = Date.now();
    } catch (error) {
      MC.lastError = String(error && error.message || error);
    }
  }

  const sdkWin = sdkWindow();
  let bound = false;
  if (sdkWin) {
    try {
      const service = sdkWin._imsdk.getMessageService();
      const delegate = MC.delegate && typeof MC.delegate === 'object'
        ? MC.delegate : {};
      delegate.onMessageArrive = (messages, ...rest) => enqueue('arrive', messages, rest);
      delegate.onMessageUpdate = (messages, ...rest) => enqueue('update', messages, rest);
      delegate.onMessageSend = (messages, ...rest) => enqueue('send', messages, rest);
      delegate.onMessageRevoke = (messages, ...rest) => enqueue('revoke', messages, rest);
      MC.delegate = delegate;
      if (service && MC.boundService !== service) {
        service.addDelegate(delegate);
        MC.boundService = service;
      }
      bound = !!(service && MC.boundService === service && MC.delegate);
      MC.lastError = '';
    } catch (error) {
      MC.lastError = String(error && error.message || error);
    }
  } else {
    MC.lastError = '_imsdk not found in the logged-in chat page';
  }

  const resources = ((sdkWin && sdkWin.performance) || performance)
    .getEntriesByType('resource').map((item) => String(item.name || ''));
  const bundle = resources.find((url) => /def_cbu_web_im_core\\/.+\\/js\\/index\\.js/i.test(url)) || '';
  const versionMatch = bundle.match(/def_cbu_web_im_core\\/([^/]+)\\/js\\/index\\.js/i);
  let login = null;
  try {
    if (sdkWin) {
      const auth = sdkWin._imsdk.getAuthService();
      login = typeof auth?.isLogin === 'function' ? !!auth.isLogin() : null;
    }
  } catch {}

  MC.serializeMessage = serializeMessage;
  MC.normalizeNick = normalizeNick;
  MC.collectorVersion = 3;
  MC.sdkWindow = sdkWin;
  return {
    available: !!sdkWin,
    bound,
    login,
    sdkVersion: versionMatch ? versionMatch[1] : '',
    queueSize: MC.queue.length,
    eventCount: MC.eventCount,
    lastEventAt: MC.lastEventAt,
    collectorVersion: MC.collectorVersion,
    lastError: MC.lastError || '',
  };
})()`;

const SERIALIZERS = `(() => {
  const MC = window.__AIS_MC;
  if (!MC) return null;
  function toPlain(value) {
    if (value == null) return null;
    try {
      const text = JSON.stringify(value);
      return text && text.length <= 80000 ? JSON.parse(text) : null;
    } catch { return null; }
  }
  MC.serializeConversation = function(conversation) {
    const content = conversation?.conversationContent || {};
    const summary = content.lastMessageSummary || {};
    const nested = summary.messageData || summary;
    const ext = conversation?.ext && typeof conversation.ext === 'object' ? conversation.ext : {};
    const single = conversation?.originPaasConversationData?.singleChatUserConversation || {};
    const singleExt = single.singleChatConversation?.extension || {};
    const normalize = MC.normalizeNick || ((value) => String(value || '').trim());
    let loginNick = '';
    try {
      loginNick = MC.sdkWindow?._imsdk?.getAuthService?.()?.getLoginNick?.() || '';
    } catch {}
    const conversationName = normalize(content.conversationName || '');
    return {
      conversationCode: String(conversation?.conversationCode || ''),
      // SDK target/self fields are occasionally reversed between accounts.
      // conversationName is the stable business display name; login identity
      // comes from AuthService, never from this ambiguous extension pair.
      name: conversationName,
      peer: conversationName,
      selfName: normalize(loginNick),
      unreadCount: Number(content.unReadNumber || 0),
      modifyTime: Number(conversation?.modifyTime || 0),
      orderTime: Number(conversation?.orderTime || 0),
      lastMessage: summary && Object.keys(summary).length ? MC.serializeMessage(nested) : null,
      raw: toPlain({
        channelType: conversation?.channelType,
        status: conversation?.status,
        remindType: conversation?.remindType,
        position: conversation?.position,
        ext,
      }),
    };
  };
  return true;
})()`;

const COMMAND_HELPERS = `(() => {
  const MC = window.__AIS_MC;
  const sdk = MC && MC.sdkWindow && MC.sdkWindow._imsdk;
  if (!sdk) return { error: '_imsdk not available' };
  if (typeof MC.serializeConversation !== 'function') return { error: 'serializer unavailable' };
  return true;
})()`;

async function withPage(fn) {
  const pages = (await import('../../tools/qianniu/cdp-lib.mjs')).listPages;
  const all = await pages();
  const page = all.find((item) => {
    try { return new URL(item.url || '').pathname.includes(CHAT_PATH); }
    catch { return String(item.url || '').includes(CHAT_PATH); }
  });
  if (!page) throw new Error('没有打开 1688 旺旺聊天页');
  const session = await attach(page);
  try {
    return await fn(session);
  } finally {
    session.close();
  }
}

async function ensureCollector(session) {
  const health = await evaluate(session, BOOTSTRAP);
  if (!health || !health.available) {
    throw new Error(health?.lastError || '_imsdk 不可用');
  }
  await evaluate(session, SERIALIZERS);
  await evaluate(session, COMMAND_HELPERS);
  return health;
}

export async function health() {
  return withPage(async (session) => {
    try {
      return await ensureCollector(session);
    } catch (error) {
      return {
        available: false,
        bound: false,
        login: false,
        sdkVersion: '',
        queueSize: 0,
        eventCount: 0,
        lastEventAt: 0,
        lastError: String(error?.message || error),
      };
    }
  });
}

export async function pollEvents({ limit = 200 } = {}) {
  return withPage(async (session) => {
    const healthState = await ensureCollector(session);
    const expression = `(() => {
      const mc = window.__AIS_MC;
      if (!mc) return { health: ${JSON.stringify(healthState)}, events: [] };
      const take = Math.max(1, Math.min(500, ${Number(limit) || 200}));
      const events = mc.queue.splice(0, take);
      return {
        health: {
          available: true,
          bound: !!mc.delegate,
          login: true,
          sdkVersion: ${JSON.stringify(String(healthState.sdkVersion || ''))},
          queueSize: mc.queue.length,
          eventCount: Number(mc.eventCount || 0),
          lastEventAt: Number(mc.lastEventAt || 0),
          lastError: String(mc.lastError || ''),
        },
        events,
      };
    })()`;
    return evaluate(session, expression);
  });
}

export async function listConversations() {
  return withPage(async (session) => {
    const healthState = await ensureCollector(session);
    const expression = `(async () => {
      const mc = window.__AIS_MC;
      const service = mc && mc.sdkWindow._imsdk.getConversationService();
      const conversations = await new Promise((resolve) => {
        const timer = setTimeout(() => resolve([]), 15000);
        try {
          service.listAllConversation({
            dataCallback(items) { clearTimeout(timer); resolve(items || []); },
            errorCallBack() { clearTimeout(timer); resolve([]); },
          });
        } catch { clearTimeout(timer); resolve([]); }
      });
      return {
        health: ${JSON.stringify(healthState)},
        conversations: conversations.map((item) => mc.serializeConversation(item)),
      };
    })()`;
    return evaluate(session, expression);
  });
}

export async function fetchHistory({
  conversationCode,
  cursor = null,
  count = 50,
} = {}) {
  if (!conversationCode) throw new Error('conversationCode 不能为空');
  return withPage(async (session) => {
    await ensureCollector(session);
    const args = JSON.stringify({
      conversationCode: String(conversationCode),
      cursor: cursor && typeof cursor === 'object'
        ? { sendTime: Number(cursor.sendTime || 0) }
        : null,
      count: Math.max(1, Math.min(200, Number(count) || 50)),
    });
    const expression = `(async () => {
      const mc = window.__AIS_MC;
      const args = ${args};
      const service = mc && mc.sdkWindow._imsdk.getMessageService();
      const result = await new Promise((resolve) => {
        const timer = setTimeout(() => resolve({ data: [], hasMore: false, error: 'timeout' }), 15000);
        try {
          service.listMessageWithConversationCode({
            conversationCode: args.conversationCode,
            cursor: args.cursor,
            fetchType: 1,
            count: args.count,
            dataCallback(value) {
              clearTimeout(timer);
              resolve({
                data: (value && value.data) || [],
                hasMore: !!(value && value.hasMore),
                dataInfo: value && value.dataInfo,
              });
            },
            errorCallBack(error) {
              clearTimeout(timer);
              resolve({ data: [], hasMore: false, error: String(error && error.err || error) });
            },
          });
        } catch (error) {
          clearTimeout(timer);
          resolve({ data: [], hasMore: false, error: String(error) });
        }
      });
      if (result.error) throw new Error(result.error);
      const messages = result.data.map((item) => mc.serializeMessage(item)).filter(Boolean);
      const oldest = messages[messages.length - 1];
      return {
        conversationCode: args.conversationCode,
        messages,
        hasMore: result.hasMore,
        nextCursor: oldest && oldest.sendTime ? { sendTime: oldest.sendTime } : null,
      };
    })()`;
    return evaluate(session, expression);
  });
}

