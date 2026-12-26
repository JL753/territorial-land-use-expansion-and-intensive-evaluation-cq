export const workspaceNavigation = [
  { path: '/', title: '研究总览', symbol: '⌂', description: '查看研究状态、数据覆盖、质量提醒与最近成果', keywords: '首页 工作台 总览 快照 数据态势' },
  { path: '/map', title: '空间探索', symbol: '◎', description: '浏览二维专题地图、三维地形、时间变化与区县档案', keywords: '地图 空间 GIS 三维 3D 二维 2D 区县 边界' },
  { path: '/data', title: '数据中心', symbol: '▤', description: '导入资料、预检质量、核对冲突并管理数据快照', keywords: '数据 导入 上传 资料 栅格 统计 行政区 划分 冲突 版本 快照' },
  { path: '/analysis', title: '研究分析', symbol: '⌁', description: '执行扩张测度、集约利用评价、关联分析与研究扩展', keywords: '分析 扩张 建设用地 集约利用 TOPSIS 熵权 运行 计算' },
  { path: '/reports', title: '报告中心', symbol: '▧', description: '检索固定版本成果、复核证据并导出报告和数据', keywords: '报告 成果 导出 CSV GeoJSON ZIP 结果' },
  { path: '/assistant', title: '研究助手', symbol: '✳', description: '围绕已发布运行、指标定义和证据开展研究问答', keywords: 'AI 人工智能 助手 对话 模型 证据 引用 审批' },
] as const
