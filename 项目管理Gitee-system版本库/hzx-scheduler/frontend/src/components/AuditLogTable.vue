<template>
  <el-table
    :data="logs"
    :loading="loading"
    stripe
    :max-height="maxHeight"
    empty-text="暂无审计记录"
  >
    <el-table-column prop="ts" label="时间" width="180" />
    <el-table-column v-if="showTask" prop="task_name" label="任务" min-width="150" show-overflow-tooltip />
    <el-table-column prop="operator_name" label="操作者" min-width="110" show-overflow-tooltip>
      <template #default="{ row }">{{ row.operator_name || '—' }}</template>
    </el-table-column>
    <el-table-column label="动作" width="110">
      <template #default="{ row }">{{ actionText(row.action) }}</template>
    </el-table-column>
    <el-table-column label="状态" width="90" align="center">
      <template #default="{ row }">
        <el-tag size="small" :type="statusType(row.status)">
          {{ statusText(row.status) }}
        </el-tag>
      </template>
    </el-table-column>
    <el-table-column prop="ip_address" label="操作 IP" width="135" show-overflow-tooltip>
      <template #default="{ row }"><span class="mono">{{ row.ip_address || '—' }}</span></template>
    </el-table-column>
    <el-table-column prop="machine_ip" label="执行机器 IP" width="140" show-overflow-tooltip>
      <template #default="{ row }"><span class="mono">{{ row.machine_ip || '—' }}</span></template>
    </el-table-column>
    <el-table-column prop="details" label="详情" min-width="280" show-overflow-tooltip>
      <template #default="{ row }">{{ row.details || row.message || '—' }}</template>
    </el-table-column>
  </el-table>
</template>

<script setup>
defineProps({
  logs: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  showTask: { type: Boolean, default: false },
  maxHeight: { type: [Number, String], default: 480 }
})

const ACTION_LABELS = {
  'task.run': '执行任务',
  'task.create': '创建任务',
  'task.update': '编辑任务',
  'task.delete': '删除任务',
  'task.toggle': '启用/停用',
  'task.pin': '关注/取消关注',
  'task.logs.clear': '清空日志'
}

function actionText(action) {
  return ACTION_LABELS[action] || action || '—'
}

function statusType(status) {
  if (status === 'success') return 'success'
  if (status === 'fail' || status === 'failed') return 'danger'
  return 'info'
}

function statusText(status) {
  if (status === 'success') return '成功'
  if (status === 'fail' || status === 'failed') return '失败'
  return status || '—'
}
</script>
