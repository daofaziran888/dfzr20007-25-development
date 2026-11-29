import { request } from './client'
import type {
  HandoverLedgerResult,
  HandoverMutationResult,
  HandoverOrderResult,
  StartabilityResult,
} from '@/data/types'

/** 承接台账：全部回执（含历史/已撤回），用于追溯。 */
export async function listHandovers(): Promise<HandoverLedgerResult> {
  const response = await request('/api/restore-handover')
  if (!response.ok) throw new Error('修复承接台账读取失败')
  return await response.json()
}

/** 查询某张督办单当前承接情况与全部历史回执。 */
export async function getOrderHandover(rectifyId: number): Promise<HandoverOrderResult> {
  const response = await request(`/api/restore-handover/by-order/${rectifyId}`)
  if (!response.ok) throw new Error('督办承接情况读取失败')
  return await response.json()
}

/** 发起修复承接提请（幂等：重复调用返回同一可接手回执）。 */
export async function requestHandover(rectifyId: number): Promise<HandoverMutationResult> {
  const response = await request(`/api/restore-handover/request/${rectifyId}`, { method: 'POST' })
  return await response.json()
}

/** 治理队在修复页确认承接。 */
export async function acceptHandover(handoverId: number): Promise<HandoverMutationResult> {
  const response = await request(`/api/restore-handover/${handoverId}/accept`, { method: 'POST' })
  return await response.json()
}

/** 撤回承接，并把撤回结论同步回督办。 */
export async function withdrawHandover(
  handoverId: number,
  reason: string,
): Promise<HandoverMutationResult> {
  const response = await request(`/api/restore-handover/${handoverId}/withdraw`, {
    method: 'POST',
    body: JSON.stringify({ reason }),
  })
  return await response.json()
}

/** 查询修复项目当前可否开工及原因。 */
export async function getRestoreStartability(restoreId: number): Promise<StartabilityResult> {
  const response = await request(`/api/restore-handover/restore-startability/${restoreId}`)
  if (!response.ok) throw new Error('开工条件读取失败')
  return await response.json()
}
