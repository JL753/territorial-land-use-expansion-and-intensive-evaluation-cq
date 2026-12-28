import { describe, expect, it } from 'vitest'
import { changeFence, observations, orderRows, rankingIntent, rankingMetric, type Observation } from '../components/atlas/projection'
import type { MapPage } from '../api/analysis'

describe('研究总览与渝见直查', () => {
  it.each(['倒数三位', '后3名', '最小的三个', '最低三位'])('%s 按从小到大取三行', text => {
    expect(rankingIntent(text)).toEqual({ ascending:true, limit:3 })
  })
  it('辨别降序，拒绝歧义及无效条数', () => {
    expect(rankingIntent('最大的两个区县')).toEqual({ascending:false,limit:2})
    expect(rankingIntent('倒数三位再取前五名')).toBeNull()
    expect(rankingIntent('前0名')).toBeNull()
    expect(rankingIntent('2024 年面积')).toBeNull()
  })
  it('按有效样本构造区间，小样本不下结论',()=>{
    expect(changeFence([0,1,2,3,4,5,6,NaN])).toBeNull()
    expect(changeFence([0,1,2,3,4,5,6,100])).toEqual({low:-3.5,high:10.5})
  })
  it('区分面积流向和指定位次',()=>{
    expect(rankingMetric('转入面积前三')).toBe('gain_area_km2')
    expect(rankingMetric('转出面积第二')).toBe('loss_area_km2')
    expect(rankingMetric('转入与转出排名')).toBe('ambiguous')
    expect(rankingIntent('第二名')).toEqual({ascending:false,limit:2,offset:1})
    expect(rankingIntent('倒数第3名')).toEqual({ascending:true,limit:3,offset:2})
  })
  it('保留有效零值，剔除缺测，不改动原顺序', () => {
    const values = [null,5,0,-1,6]
    const pages = [{features:values.map((value,index)=>({properties:{value,region_code:String(index)}}))}] as unknown as MapPage[]
    const rows:Observation[]=observations(pages)
    expect(orderRows(rows,true).map(r=>r.value)).toEqual([-1,0,5,6])
    expect(orderRows(rows,false).map(r=>r.value)).toEqual([6,5,0,-1])
    expect(rows[0]?.value).toBe(5)
  })
})
