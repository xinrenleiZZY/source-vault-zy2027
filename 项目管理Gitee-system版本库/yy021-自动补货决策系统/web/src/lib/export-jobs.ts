/** 导出工单：提交后轮询进度，完成后自动触发一次浏览器下载 */

import { api, type ExportJob } from "@/lib/api";

export interface ExportJobWatch {
  /** 生成完成（downloadError 非空表示自动下载失败，可去导出中心手动下） */
  onDone?: (job: ExportJob, downloadError?: string) => void;
  /** 生成失败 */
  onFail?: (job: ExportJob) => void;
  /** 每次轮询到的最新状态（用于展示进度） */
  onTick?: (job: ExportJob) => void;
  intervalMs?: number;
  timeoutMs?: number;
}

const sleep = (ms: number) => new Promise(resolve => setTimeout(resolve, ms));

/**
 * 轮询导出工单直到终态：
 *   done   → 自动下载一次文件（浏览器保存），回调 onDone；
 *   failed → 回调 onFail；
 *   超时   → 返回 null（工单仍在后台生成，可去导出中心查看）。
 */
export async function watchExportJob(jobId: string, opts: ExportJobWatch = {}): Promise<ExportJob | null> {
  const { onDone, onFail, onTick, intervalMs = 2000, timeoutMs = 10 * 60 * 1000 } = opts;
  const deadline = Date.now() + timeoutMs;

  while (Date.now() < deadline) {
    await sleep(intervalMs);
    let job: ExportJob;
    try {
      job = await api.exportCenter.get(jobId);
    } catch {
      continue; // 网络抖动或服务重启中，继续等
    }
    onTick?.(job);

    if (job.status === "done") {
      let downloadError: string | undefined;
      if (job.downloadable) {
        try {
          await api.exportCenter.download(job.job_id, job.file_name || `${job.job_id}.csv`);
        } catch (e) {
          downloadError = e instanceof Error ? e.message : "下载失败";
        }
      } else {
        downloadError = "文件不可下载";
      }
      onDone?.(job, downloadError);
      return job;
    }
    if (job.status === "failed") {
      onFail?.(job);
      return job;
    }
  }
  return null;
}
