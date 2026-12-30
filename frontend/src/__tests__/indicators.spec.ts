import { afterEach, describe, expect, it, vi } from 'vitest'
import { analysisApi, type Run, type Metric } from '../api/analysis'
import { csvCell, indicatorCsv, liveIndicators, observationsAt, period, type Indicator } from '../components/atlas/indicators'

const field:Indicator={
  key:'gdp',unit:'亿元',group:'统计',label:'GDP',note:'同年',source:'统计表',section:false,
  values:{2020:{'11':2,'12':2,'13':0,'14':null}},
}
const names={'11':'甲','12':'乙','13':'丙','14':'丁'}
const metric:Metric={key:'gdp',label:'GDP',years:[2020],unit:'亿元',min:null,max:null}
const run={kind:'expansion',run_id:3,method_version:'test',snapshot_id:5,region_codes:['11','12']} as Run
const row={region_code:'11',year:2020,start_year:2015,unit:'亿元',metric:'gdp',value:0,evidence_key:'k'}

afterEach(()=>{vi.restoreAllMocks()})
describe('区县指标数据边界',()=>{
  it('并列名次、零与缺失分别处理',()=>{
    expect(observationsAt(field,2020,names).map(x=>x.rank)).toEqual([1,1,3,null])
    const csv=indicatorCsv(field,names,[2020],['11','13','14'])
    expect(csv).toContain('"丙",0,3,"甲",-2')
    expect(csv).toContain('"丁",,,"甲",,')
  })
  it('导出保护文本，保留负值数值类型',()=>{
    expect(csvCell(' =a')).toBe('"\' =a"')
    expect(csvCell('A,"B"')).toBe('"A,""B"""')
    expect(csvCell(-1.5)).toBe('-1.5')
  })
  it('读取完整分页，保留非相邻区间',async()=>{
    const read=vi.spyOn(analysisApi,'rows')
      .mockResolvedValueOnce({count:2,next:2,results:[row]})
      .mockResolvedValueOnce({count:2,next:null,results:[{...row,region_code:'12',value:4}]})
    const data=await liveIndicators(run,metric,names,new AbortController().signal)
    expect(read.mock.calls[1]?.[1]).toEqual({metric:'gdp',page:2})
    expect(data.fields[0]?.values[2020]).toEqual({'11':0,'12':4})
    expect(period(data.fields[0]!,2020)).toBe('2015–2020')
  })
  it('拒绝混用时段与重复记录',async()=>{
    const read=vi.spyOn(analysisApi,'rows')
    read.mockResolvedValueOnce({count:2,next:null,results:[row,{...row,region_code:'12',start_year:2018}]})
    await expect(liveIndicators(run,metric,names,new AbortController().signal)).rejects.toThrow('起始年份')
    read.mockResolvedValueOnce({count:2,next:null,results:[row,row]})
    await expect(liveIndicators(run,metric,names,new AbortController().signal)).rejects.toThrow('重复')
  })
})
