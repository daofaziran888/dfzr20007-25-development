<template>
  <section class="handover-panel" data-testid="repair-handover-panel">
    <header class="handover-head">
      <div>
        <h3>修复承接回执</h3>
        <p class="page-desc">
          {{ mode === 'order' ? '为本次督办提请修复承接，回执在刷新或重新进入后仍可继续办理。' : '治理队在此受理承接回执，并据此判断项目可否开工。' }}
        </p>
      </div>
      <button class="btn ghost" type="button" data-testid="handover-refresh" @click="reload">刷新承接</button>
    </header>

    <p v-if="message" class="handover-message" :class="messageKind" data-testid="handover-message">{{ message }}</p>

    <!-- 督办工作台模式 -->
    <div v-if="mode === 'order'" class="handover-body">
      <div v-if="active" class="handover-card" :data-status="active.status">
        <div class="handover-card-row">
          <strong>{{ active.承接编号 }}</strong>
          <span class="handover-tag">{{ active.status }}</span>
        </div>
        <p class="handover-scope">督办范围：{{ active.督办范围 || '—' }}</p>
        <p class="handover-meta">受理单位：{{ active.受理单位 || '—' }}　修复项目：{{ active.修复编号 || '待受理生成' }}</p>
        <p class="handover-meta">提请时间：{{ active.提请时间 }}　承接时间：{{ active.承接时间 || '—' }}</p>
        <div class="handover-actions">
          <button
            class="btn"
            type="button"
            :data-testid="`handover-withdraw-${active.id}`"
            :disabled="busy"
            @click="onWithdraw(active.id)"
          >
            撤回承接
          </button>
        </div>
      </div>
      <div v-else class="handover-empty" data-testid="handover-empty">
        <span v-if="withdrawConclusion">上次承接已撤回：{{ withdrawConclusion }}</span>
        <span v-else>当前没有可接手的承接回执。</span>
        <button
          class="btn primary"
          type="button"
          data-testid="handover-request"
          :disabled="busy"
          @click="onRequest"
        >
          提请修复承接
        </button>
      </div>
    </div>

    <!-- 生态修复工作台模式 -->
    <div v-else class="handover-body">
      <div v-if="startability" class="handover-card" :data-status="startability.can_start ? '已承接' : '待承接'">
        <div class="handover-card-row">
          <strong>{{ startability.handover?.承接编号 ?? '无承接回执' }}</strong>
          <span class="handover-tag" :class="{ open: startability.can_start, blocked: !startability.can_start }">
            {{ startability.can_start ? '可开工' : '不可开工' }}
          </span>
        </div>
        <p class="handover-meta">{{ startability.reason }}</p>
      </div>
      <div v-for="pending in pendingHandovers" :key="pending.id" class="handover-card" data-status="待承接">
        <div class="handover-card-row">
          <strong>{{ pending.承接编号 }}</strong>
          <span class="handover-tag">待承接</span>
        </div>
        <p class="handover-scope">督办范围：{{ pending.督办范围 || '—' }}</p>
        <p class="handover-meta">来源督办：{{ pending.督办编号 }}　受理单位：{{ pending.受理单位 }}</p>
        <div class="handover-actions">
          <button
            class="btn primary"
            type="button"
            :data-testid="`handover-accept-${pending.id}`"
            :disabled="busy"
            @click="onAccept(pending.id)"
          >
            确认修复承接
          </button>
        </div>
      </div>
      <p v-if="!pendingHandovers.length && !startability?.handover" class="handover-empty">暂无需本队受理的承接回执。</p>
    </div>

    <div v-if="history.length" class="handover-history">
      <h4>承接追溯（{{ history.length }}）</h4>
      <table class="data-table">
        <thead>
          <tr><th>承接编号</th><th>来源督办</th><th>修复项目</th><th>状态</th><th>撤回结论</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in history" :key="row.id" :data-testid="`handover-history-${row.id}`">
            <td>{{ row.承接编号 }}</td>
            <td>{{ row.督办编号 }}</td>
            <td>{{ row.修复编号 || '—' }}</td>
            <td>{{ row.status }}</td>
            <td>{{ row.撤回结论 || '—' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import {
  acceptHandover,
  getOrderHandover,
  getRestoreStartability,
  listHandovers,
  requestHandover,
  withdrawHandover,
} from '@/api/handover'
import type { HandoverRow, StartabilityResult } from '@/data/types'

const emit = defineEmits<{ (event: 'reload'): void }>()

const props = defineProps<{
  mode: 'order' | 'restore'
  /** order 模式：督办单 id；restore 模式：修复项目 id */
  entityId: number
}>()

const busy = ref(false)
const message = ref('')
const messageKind = ref<'ok' | 'err'>('ok')
const active = ref<HandoverRow | null>(null)
const history = ref<HandoverRow[]>([])
const withdrawConclusion = ref('')
const startability = ref<StartabilityResult | null>(null)

function flash(text: string, ok = true) {
  message.value = text
  messageKind.value = ok ? 'ok' : 'err'
}

/** restore 模式下，全部等待本队受理（待承接）的回执，构成治理队受理收件箱。 */
const pendingHandovers = computed(() => history.value.filter((row) => row.status === '待承接'))

async function reload() {
  message.value = ''
  try {
    if (props.mode === 'order') {
      const data = await getOrderHandover(props.entityId)
      active.value = data.active
      history.value = data.history
      withdrawConclusion.value = data.withdraw_conclusion ?? ''
    } else {
      const [start, ledger] = await Promise.all([
        getRestoreStartability(props.entityId),
        listHandovers(),
      ])
      startability.value = start
      history.value = ledger.items
    }
  } catch (error) {
    flash(error instanceof Error ? error.message : '承接数据读取失败', false)
  }
}

async function onRequest() {
  busy.value = true
  try {
    const result = await requestHandover(props.entityId)
    flash(result.message, result.ok)
    await reload()
    emit('reload')
  } catch (error) {
    flash(error instanceof Error ? error.message : '提请失败', false)
  } finally {
    busy.value = false
  }
}

async function onAccept(handoverId: number) {
  busy.value = true
  try {
    const result = await acceptHandover(handoverId)
    flash(result.message, result.ok)
    await reload()
    emit('reload')
  } catch (error) {
    flash(error instanceof Error ? error.message : '受理失败', false)
  } finally {
    busy.value = false
  }
}

async function onWithdraw(handoverId: number) {
  const reason = window.prompt('请填写撤回承接的实际结论（将同步回督办单）', '治理范围与相邻督办重叠，撤回本次承接')
  if (reason === null) return
  busy.value = true
  try {
    const result = await withdrawHandover(handoverId, reason)
    flash(result.message, result.ok)
    await reload()
    emit('reload')
  } catch (error) {
    flash(error instanceof Error ? error.message : '撤回失败', false)
  } finally {
    busy.value = false
  }
}

watch(() => [props.mode, props.entityId], reload)
onMounted(reload)

defineExpose({ reload })
</script>
