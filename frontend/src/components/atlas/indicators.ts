import { analysisApi, type Metric, type Run } from '../../api/analysis'

export interface Indicator {
  key:string
  label:string
  unit:string
  group:string
  note:string
  source:string
  section:boolean
  values:Record<number, Record<string,number|null>>
  starts?:Record<number,number>
}
export interface Dataset {
  names:Record<string,string>
  fields:Indicator[]
}

export async function archivedIndicators(signal:AbortSignal):Promise<Dataset>{
  const response=await fetch('/atlas/indicators.json',{signal,credentials:'same-origin',cache:'no-store'})
  if(!response.ok) throw new Error('重庆档案读取失败')
  const data:Dataset=await response.json()
  if(!data.fields?.length || !data.names) throw new Error('指标目录不完整')
  return data
}

// Download only one published metric. Follow page numbers, never next-page URLs.
export async function liveIndicators(run:Run, metric:Metric, names:Record<string,string>, signal:AbortSignal):Promise<Dataset>{
  const values:Indicator['values']={}
  const starts:Record<number,number>={}
  const allowed=new Set(run.region_codes)
  const check=new Set<number>()
  let expected:number|undefined
  let seen=0
  for(let page=1; ;page++){
    if(page>500||signal.aborted)throw new Error('结果分页超出范围')
    const result=await analysisApi.rows(run.run_id,{metric:metric.key,page},signal)
    expected??=result.count
    if(result.count!==expected)throw new Error('运行行数变化，请重新读取')
    for(const row of result.results){
      if(row.metric!==metric.key||row.unit!==metric.unit||!metric.years.includes(row.year)||
        (allowed.size&&!allowed.has(row.region_code))||!/^\d+$/.test(row.region_code)||
        (row.value!==null&&!Number.isFinite(row.value)))throw new Error('结果与选定指标不一致')
      const bucket=values[row.year]??={}
      if(Object.hasOwn(bucket,row.region_code))throw new Error('区县数据重复')
      const start=row.start_year??row.year
      if(check.has(row.year)&&starts[row.year]!==start)throw new Error('存在不同起始年份的区间')
      starts[row.year]=start
      check.add(row.year)
      bucket[row.region_code]=row.value
      seen++
    }
    if(result.next===null)break
    if(!result.results.length||seen>=expected)throw new Error('分页信息异常')
  }
  if(seen!==expected||!seen)throw new Error('未取得完整的指标结果')
  const section=run.kind!=='expansion'
  return {names,fields:[{
    key:metric.key,label:metric.label,unit:metric.unit,values,starts,section,
    group:'当前资料库',source:'快照 #'+run.snapshot_id+' · 运行 #'+run.run_id+' · '+run.method_version,
    note:section?'当前运行仅按同一时段比较。':'仅比较本次已发布运行的区县数据。变化指标按期末年标注。',
  }]}
}

export function observationsAt(field:Indicator,year:number,names:Dataset['names']){
  const entries=Object.entries(field.values[year]??{})
  const sign=field.key.endsWith('_rank')?1:-1
  entries.sort(([a,x],[b,y])=>{
    if(x===null||y===null)return Number(x===null)-Number(y===null)||a.localeCompare(b)
    return sign*(x-y)||a.localeCompare(b)
  })
  let rank=0
  return entries.map(([code,value],i)=>{
    if(!i||entries[i-1]?.[1]!==value)rank=i+1
    return {code,name:names[code]||code,value,rank:value===null?null:rank}
  })
}

export function period(field:Indicator,y:number){
  const start=field.starts?.[y]??(field.group==='用地与扩张' && !(2017 in field.values)?y-1:y)
  return start===y?String(y):start+'–'+y
}

export function csvCell(value:string|number|null){
  if(value==null)return ''
  if(typeof value==='number')return String(value)
  const safe=/^\s*[=+@-]|^[\t\r\n]/.test(value)?"'"+value:value
  return '"'+safe.replaceAll('"','""')+'"'
}

export function indicatorCsv(field:Indicator,names:Dataset['names'],years:number[],codes?:string[]){
  const rows:(string|number|null)[][]=[['资料','类别','指标','单位','时段','区划码','区县','数值','有效样本排名','基准区县','较基准差值','口径']]
  for(const y of years){
    const base=codes?.[0]
    const ref=base?field.values[y]?.[base]:null
    const data=observationsAt(field,y,names)
    const indexed=new Map(data.map(row=>[row.code,row]))
    for(const code of codes??data.map(d=>d.code)){
      const row=indexed.get(code)
      const value=row?.value??null
      rows.push([field.source,field.group,field.label,field.unit,period(field,y),code,names[code]||code,
        value,row?.rank??null,base?names[base]||base:'',value==null||ref==null?null:Number((value-ref).toPrecision(12)),field.note])
    }
  }
  return '\uFEFF'+rows.map(row=>row.map(csvCell).join(',')).join('\r\n')
}

export function saveResult(name:string,type:string,content:string){
  const url=URL.createObjectURL(new Blob([content],{type:type+';charset=utf-8'}))
  const a=document.createElement('a')
  a.href=url
  a.download=name.replace(/[\\/:*?"<>|]/g,'_')
  a.click()
  window.setTimeout(()=>URL.revokeObjectURL(url),5000)
}
