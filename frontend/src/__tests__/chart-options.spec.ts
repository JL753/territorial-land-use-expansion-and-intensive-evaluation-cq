import type { Charts, Run } from '../api/analysis'
import { sensitivityOption } from '../components/analysis/chartOptions'

it('敏感性矩阵将样本落在实际区县、年份坐标，以名次跨度而非绝对名次着色', () => {
  const run = { run_id: 7, snapshot_id: 9, method_version: 'test', region_codes: ['990101', '990102'] } as Run
  const sensitivity = { combinations: 2, rank_ranges: [
    { region_code: '990102', year: 2020, min_rank: 2, max_rank: 2, evidence_key: 'a'.repeat(64) },
    { region_code: '990101', year: 2015, min_rank: 1, max_rank: 2, evidence_key: 'b'.repeat(64) },
    { region_code: '990101', year: 2020, min_rank: 1, max_rank: 1, evidence_key: 'c'.repeat(64) },
  ] } satisfies NonNullable<Charts['sensitivity']>
  const chart = sensitivityOption(run, sensitivity)
  expect(chart.xAxis).toMatchObject({ data: [2015, 2020] })
  expect(chart.yAxis).toMatchObject({ data: ['990101', '990102'] })
  expect(chart.series?.[0]?.data).toEqual(expect.arrayContaining([
    expect.objectContaining({ value: [0, 0, 2], year: 2015, region_code: '990101' }),
    expect.objectContaining({ value: [1, 0, 1], year: 2020, region_code: '990101' }),
    expect.objectContaining({ value: [1, 1, 1], year: 2020, region_code: '990102' }),
  ]))
})
