/** 纯前端数据层的公共类型：与全栈版后端返回的结构保持一致，换回后端时页面不用改。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}

/** 修复承接回执：督办单与生态修复之间可追溯的承接关系。 */
export type HandoverRow = {
  id: number
  承接编号: string
  rectify_order_id: number
  eco_restore_id: number | null
  status: '待承接' | '已承接' | '已撤回' | string
  pending: boolean
  abnormal: boolean
  督办编号: string
  修复编号: string
  督办范围: string
  受理单位: string
  提请时间: string
  承接时间: string
  撤回时间: string
  撤回结论: string
  负责人: string
  备注说明: string
}

export type HandoverLedgerResult = {
  items: HandoverRow[]
  total: number
}

export type HandoverOrderResult = {
  rectify_id: number
  rectify_no: string
  scope: string
  active: HandoverRow | null
  history: HandoverRow[]
  withdraw_conclusion: string | null
}

export type HandoverMutationResult = {
  ok: boolean
  created?: boolean
  message: string
  entry: HandoverRow
}

export type StartabilityResult = {
  restore_id: number
  can_start: boolean
  reason: string
  handover: HandoverRow | null
}
