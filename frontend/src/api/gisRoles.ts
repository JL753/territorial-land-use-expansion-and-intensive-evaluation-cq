export const gisRoleLabels = {
  data: '资料研究', spatial: '空间研究', evaluation: '评价运行',
  evidence: '证据核验', report: '报告读取', governance: '目录治理',
} as const

export type GISRole = keyof typeof gisRoleLabels
export const isGISRole = (value: unknown): value is GISRole => typeof value === 'string' && Object.hasOwn(gisRoleLabels, value)
