import { useEffect, useMemo, useRef, useState } from 'react';
import { Alert, Button, Card, Col, Empty, Image, Pagination, Popconfirm, Progress, Row, Select, Space, Tag, Typography, Upload, message } from 'antd';
import { DeleteOutlined, FolderOpenOutlined, SyncOutlined, ToolOutlined, UploadOutlined } from '@ant-design/icons';
import { useQuery, useQueryClient } from '@tanstack/react-query';

import { del, detailOf, get, post } from '../api/client';
import type { LibraryImage, Phrase } from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { useNotifications } from '../notifications/NotificationContext';
import { bytes } from '../utils/format';
import { useFixedText } from '../i18n/fixedText';
import { portalOperatorName } from '../utils/taskCode';

const imgUrl = (p: string) => `/api/library/file?path=${encodeURIComponent(p)}`;
const MAX_IMAGE_BYTES = 30 * 1024 * 1024;

type UploadResponse = {
  saved: string;
  name: string;
  duplicate?: boolean;
  indexed?: boolean;
  index_pending?: boolean;
  index_error?: string;
};

class UploadHttpError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

const sleep = (ms: number) => new Promise((resolve) => window.setTimeout(resolve, ms));

function uploadOnce(file: File, onProgress: (percent: number) => void): Promise<UploadResponse> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', '/api/library/images/upload');
    xhr.withCredentials = true;
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(Math.max(1, Math.min(99, Math.round((event.loaded / event.total) * 100))));
    };
    xhr.onerror = () => reject(new Error('网络连接中断，正在重试'));
    xhr.ontimeout = () => reject(new Error('上传超时，正在重试'));
    xhr.onload = () => {
      let body: any = {};
      try {
        body = xhr.responseText ? JSON.parse(xhr.responseText) : {};
      } catch {
        body = {};
      }
      if (xhr.status >= 200 && xhr.status < 300 && body?.saved) {
        onProgress(100);
        resolve(body as UploadResponse);
        return;
      }
      const fallback = xhr.status === 413
        ? '图片过大，服务端拒绝接收'
        : `上传失败：HTTP ${xhr.status || '未知'}`;
      reject(new UploadHttpError(String(body?.detail || fallback), xhr.status));
    };
    const form = new FormData();
    form.append('file', file);
    xhr.send(form);
  });
}

async function uploadWithRetry(file: File, onProgress: (percent: number) => void): Promise<UploadResponse> {
  const retryableStatuses = new Set([0, 408, 425, 429, 500, 502, 503, 504]);
  let lastError: unknown;
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      return await uploadOnce(file, onProgress);
    } catch (error) {
      lastError = error;
      const status = error instanceof UploadHttpError ? error.status : 0;
      if (!retryableStatuses.has(status) || attempt === 2) break;
      onProgress(0);
      await sleep(700 * (attempt + 1));
    }
  }
  throw lastError;
}

export default function Images() {
  const tf = useFixedText();
  const qc = useQueryClient();
  const { user, can, hasAllDataScope } = useAuth();
  const { notifications, notify, acknowledge } = useNotifications();
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadPercent, setUploadPercent] = useState(0);
  const uploadLock = useRef(false);
  const [creatorFilter, setCreatorFilter] = useState<string | undefined>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(8);

  const data = useQuery({
    queryKey: ['library-images'],
    queryFn: () => get<{ dir: string; items: LibraryImage[]; total: number; phrases: Phrase[] }>('/api/library/images')
  });

  useEffect(() => {
    const h = () => void qc.invalidateQueries();
    window.addEventListener('ais:refresh', h);
    return () => window.removeEventListener('ais:refresh', h);
  }, [qc]);

  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ['library-images'] });
    void qc.invalidateQueries({ queryKey: ['phrases'] });
  };

  const sync = async () => {
    setBusy(true);
    try {
      const r = await post<{ total: number; added: number }>('/api/library/images/sync');
      message.success(`已同步：共 ${r.total} 张，新增 ${r.added} 张`);
      refresh();
    } catch (e) {
      message.error(detailOf(e));
    } finally {
      setBusy(false);
    }
  };

  const upload = async (file: File) => {
    if (uploadLock.current) return false;
    if (file.size > MAX_IMAGE_BYTES) {
      message.error('图片不能超过 30MB');
      return false;
    }
    uploadLock.current = true;
    setUploading(true);
    setUploadPercent(0);
    try {
      const body = await uploadWithRetry(file, setUploadPercent);
      if (body.duplicate) message.info(`${body.name} 已存在，无需重复上传`);
      else if (body.index_pending) message.warning(`${file.name} 已上传，后台正在补做入库`);
      else message.success(`已上传 ${file.name}`);
      refresh();
    } catch (e) {
      message.error(detailOf(e));
    } finally {
      uploadLock.current = false;
      setUploading(false);
      setUploadPercent(0);
    }
    return false;
  };

  const bind = async (path: string, phraseId?: string) => {
    try {
      const r = await post<{ phraseId: string | null; cleared?: boolean }>('/api/library/images/bind', {
        image_path: path,
        phrase_id: phraseId || null
      });
      message.success(r?.cleared ? '已清除绑定' : `已绑定：${r?.phraseId || ''}`);
    } catch (e) {
      message.error(detailOf(e));
    } finally {
      // 成功失败都刷新，避免界面和库里不一致
      refresh();
    }
  };

  const repair = async () => {
    setBusy(true);
    try {
      const r = await post<{ removed_junk: number; fixed: number; missing_files: string[]; total_in_db: number }>(
        '/api/library/images/repair'
      );
      message.success(
        `体检完成：清理幽灵行 ${r.removed_junk} 条 · 修复文件信息 ${r.fixed} 条 · 磁盘缺失 ${r.missing_files.length} 张 · 库内共 ${r.total_in_db} 条`
      );
      refresh();
    } catch (e) {
      message.error(detailOf(e));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (path: string) => {
    try {
      await del('/api/library/images', { path });
      message.success('已删除图片文件');
      refresh();
    } catch (e) {
      message.error(detailOf(e));
    }
  };

  const phrases = data.data?.phrases || [];
  const allImages = data.data?.items || [];
  const creatorOptions = useMemo(() => {
    const names = new Map<string, string>();
    const remember = (username?: string | null, displayName?: string | null) => {
      const key = String(username || '').trim();
      if (!key) return;
      const display = portalOperatorName(displayName, key);
      names.set(key, display === key ? key : `${display} · ${key}`);
    };
    remember(user?.username, user?.display_name);
    for (const image of allImages) {
      remember(image.created_by, image.created_by_name);
    }
    return Array.from(names, ([value, label]) => ({
      value,
      label: value === user?.username ? `${label}（我）` : label
    })).sort((a, b) => a.label.localeCompare(b.label, 'zh-CN'));
  }, [allImages, user?.display_name, user?.username]);
  const images = useMemo(
    () => allImages.filter((img) => !creatorFilter || img.created_by === creatorFilter),
    [allImages, creatorFilter]
  );
  const pageCount = Math.max(1, Math.ceil(images.length / pageSize));
  const currentPage = Math.min(page, pageCount);
  const pageImages = images.slice((currentPage - 1) * pageSize, currentPage * pageSize);

  useEffect(() => {
    if (page > pageCount) setPage(pageCount);
  }, [page, pageCount]);

  useEffect(() => {
    if (user?.username) setCreatorFilter(user.username);
  }, [user?.username]);

  useEffect(() => {
    setPage(1);
  }, [creatorFilter]);

  useEffect(() => {
    notify({
      id: 'page-help:images',
      type: 'info',
      title: tf('图片库 = 一个本地文件夹'),
      description: `${tf('直接把图片丢进目录、或在这里上传即可；点「同步」把新图片登记进库。每张图可以绑定一条快捷短语，任务启动时默认用绑定短语的图（也可在任务里单独覆盖）。当前目录：')}${data.data?.dir || '加载中…'}`,
      href: '/images'
    });
  }, [data.data?.dir, notify, tf]);
  const showHelpNotice = !notifications.some(
    (item) => item.id === 'page-help:images' && item.acknowledged
  );

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      {showHelpNotice ? (
        <Alert
          type="info"
          showIcon
          message={tf('图片库 = 一个本地文件夹')}
          description={(
            <span>
              {tf('直接把图片丢进目录、或在这里上传即可；点「同步」把新图片登记进库。每张图可以绑定一条快捷短语，任务启动时默认用绑定短语的图（也可在任务里单独覆盖）。当前目录：')}
              <Typography.Text code copyable style={{ marginLeft: 6 }}>
                {data.data?.dir || '-'}
              </Typography.Text>
            </span>
          )}
          action={(
            <Button size="small" onClick={() => acknowledge('page-help:images')}>
              {tf('我知道了')}
            </Button>
          )}
        />
      ) : null}
      <Card
        title={`${tf('图片库')} (${data.data?.total ?? 0})`}
        extra={
          <Space>
            <Button icon={<FolderOpenOutlined />} onClick={() => void navigator.clipboard?.writeText(data.data?.dir || '')}>
              {tf('复制目录路径')}
            </Button>
            <Button icon={<SyncOutlined />} loading={busy} disabled={!hasAllDataScope} onClick={sync}>
              {tf('同步文件夹')}
            </Button>
            <Button icon={<ToolOutlined />} loading={busy} disabled={!hasAllDataScope} onClick={repair}>
              {tf('修复图片库')}
            </Button>
            <Upload beforeUpload={upload} showUploadList={false} accept="image/jpeg,image/png,image/webp,image/bmp,image/gif" disabled={uploading}>
              <Button type="primary" icon={<UploadOutlined />} loading={uploading} disabled={!can('ais:image:create') || uploading}>
                {uploading ? `上传中 ${uploadPercent}%` : tf('上传图片')}
              </Button>
            </Upload>
          </Space>
        }
      >
        {uploading ? (
          <Progress percent={uploadPercent} status="active" showInfo={false} style={{ marginBottom: 12 }} />
        ) : null}
        <div className="library-filter-bar">
          <Select
            allowClear
            showSearch
            className="library-creator-filter"
            placeholder={tf('全部创建人')}
            value={creatorFilter}
            optionFilterProp="label"
            onChange={(value?: string) => setCreatorFilter(value)}
            options={creatorOptions}
          />
          <Typography.Text type="secondary" className="library-filter-summary">
            筛选结果 {images.length} / 全部 {allImages.length}
          </Typography.Text>
        </div>
        {images.length ? (
          <>
            <Row gutter={[16, 16]}>
              {pageImages.map((img) => (
                <Col xs={24} sm={12} lg={8} xl={6} key={img.path}>
                  <div className="ais-img-card">
                    <div className="ais-img-thumb">
                      <Image src={imgUrl(img.path)} alt={img.fileName} preview={{ mask: '预览' }} style={{ maxHeight: '100%' }} />
                    </div>
                    <div style={{ padding: '10px 12px', display: 'flex', flexDirection: 'column', gap: 8, flex: 1 }}>
                      <Space direction="vertical" size={2}>
                        <Typography.Text strong ellipsis style={{ fontSize: 13 }}>
                          {img.fileName}
                        </Typography.Text>
                        <Typography.Text style={{ fontSize: 11, color: 'var(--ink-muted)' }}>
                          {bytes(img.size)} · {img.hash}
                        </Typography.Text>
                      </Space>
                      <Space size={4} wrap>
                        <Tag color={img.created_by === user?.username ? 'blue' : 'default'}>
                          创建人 {img.created_by
                            ? portalOperatorName(img.created_by_name, img.created_by)
                            : '未记录'}
                        </Tag>
                        {img.status ? <Tag color={img.status === 'done' ? 'green' : 'blue'}>{img.status}</Tag> : null}
                        {img.image_id ? <Tag>imageId {String(img.image_id).slice(0, 8)}…</Tag> : null}
                      </Space>
                      <Select
                        size="small"
                        allowClear
                        placeholder="绑定快捷短语"
                        value={img.phrase_id || undefined}
                        style={{ width: '100%' }}
                        disabled={!can('ais:image:update')}
                        onChange={(v) => bind(img.path, v)}
                        options={phrases.map((p) => ({ value: p.id, label: p.name }))}
                      />
                      <div style={{ marginTop: 'auto', textAlign: 'right' }}>
                        <Popconfirm title="确认删除这个图片文件？" onConfirm={() => remove(img.path)}>
                          <Button size="small" danger type="text" disabled={!can('ais:image:delete')} icon={<DeleteOutlined />}>
                            删除
                          </Button>
                        </Popconfirm>
                      </div>
                    </div>
                  </div>
                </Col>
              ))}
            </Row>
            <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 20 }}>
              <Pagination
                current={currentPage}
                pageSize={pageSize}
                total={images.length}
                showSizeChanger
                pageSizeOptions={[8, 20, 100]}
                showTotal={(total, range) => `第 ${range[0]}-${range[1]} 张 / 共 ${total} 张`}
                onChange={(nextPage, nextPageSize) => {
                  if (nextPageSize !== pageSize) {
                    setPageSize(nextPageSize);
                    setPage(1);
                  } else {
                    setPage(nextPage);
                  }
                }}
              />
            </div>
          </>
        ) : (
          <Empty
            description={creatorFilter
              ? '当前创建人筛选下没有图片；清除创建人筛选可查看全部'
              : '图片库为空，先上传或把图片放进目录后点「同步文件夹」'}
            style={{ padding: 50 }}
          />
        )}
      </Card>
    </Space>
  );
}
