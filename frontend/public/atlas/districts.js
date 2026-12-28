// F22 uses the same snapshot, metric codes, weight and year as the map.
// Keep only verified district identifiers when restoring a shared URL.
let peerCodes=[]
function validPeers(codes){
 const peers=[...new Set(codes)].filter(c=>c!==code&&D.some(d=>d.c===c)).slice(0,3)
 return peers.length ? peers : [code==='500116'?'500101':'500116']
}
function selectedDistricts(){
 return [code,...peerCodes].map(c=>D.find(d=>d.c===c))
}
function districtColor(i){
 return (theme===1?['#67f3d9','#98baff','#ffbc83','#e8a6ff']:['#00766b','#355bc4','#b74d10','#9334a2'])[i]
}
function districtPeriod(y){
 return metric===0||metric===2 ? y+' 年' : (y-1)+'—'+y
}
// Group only like-for-like evaluation scores. The two ESA years use different methods.
function districtDates(){ return metric===2 ? [year] : years() }
function districtRank(d,y){
 return metric===2 ? d.e[y-2020][2+weight] : 1+D.filter(other=>value(other,y)>value(d,y)).length
}
function districtDelta(d,y){
 return Number((value(d,y)-value(district(),y)).toFixed(prec()))
}
function districtRefresh(target){
 render()
 $('.districtPanel '+target)?.focus({preventScroll:true})
}
function districtChange(i,c){
 const items=[code,...peerCodes]
 if(!D.some(d=>d.c===c)||items.includes(c)||i>items.length||i>=4)return
 items[i]=c
 code=items[0]
 peerCodes=items.slice(1)
 districtRefresh('#district-'+i)
}
function districtRemove(i){
 if(peerCodes.length<2||i<1||i>peerCodes.length)return
 peerCodes.splice(i-1,1)
 districtRefresh('#addDistrict')
}
function districtMetric(m){
 metric=m
 if(!years().includes(year))year=metric===2?2020:2018
 districtRefresh('#districtMetric')
}
function districtPicker(i,selected){
 const adding=i===selected.length
 const label=adding?'添加区县':i?'对比区县 '+i:'基准区县'
 const options=D.map(d=>`<option value="${d.c}" ${d===selected[i]?'selected':selected.includes(d)?'disabled':''}>${d.n}</option>`).join('')
 return `<label class="field"><select id="${adding?'addDistrict':'district-'+i}" aria-label="${label}" onchange="districtChange(${i},this.value)">
 ${adding?'<option value="">＋ 添加区县</option>':''}${options}</select>${ic('chevron-down',15)}</label>`
}
function districtCard(d,i,selected){
 const delta=districtDelta(d,year)
 const remove=i&&selected.length>2 ? btn('移除'+d.n,'districtRemove('+i+')','x','icon') : ''
 const compare=i ? btn('对照地图','goMap(metric,year,code,peerCodes['+(i-1)+'])','map','thin ink') : '基准区县'
 return `<div class="districtCard" style="--series:${districtColor(i)}">
 <div class="line"><i aria-hidden="true"></i>${districtPicker(i,selected)}${remove}</div>
 <div class="districtValue">${fmt(value(d),prec())} <small>${unit()}</small></div>
 <div class="line"><span>全市第 ${districtRank(d,year)} 名</span>${compare}</div>
 <small>${i?'较基准 '+(delta>0?'+':'')+fmt(delta,prec())+' '+unit():districtPeriod(year)+' · '+metrics[metric]}</small></div>`
}
function districtComparison(){
 const selected=selectedDistricts()
 const choices=[0,1,3,4,2].map(m=>`<option value="${m}" ${metric===m?'selected':''}>${metrics[m]}</option>`).join('')
 const periods=years().map(y=>`<option value="${y}" ${year===y?'selected':''}>${districtPeriod(y)}</option>`).join('')
 const headers=['时段',...selected.map(d=>d.n)]
 const rows=districtDates().map(y=>[districtPeriod(y),...selected.map(d=>fmt(value(d,y),prec()))])
 const note=metric===2?'两年算法版本不同，仅比较选定年与同一权重。':metric===0?'单期有效像元。':'相邻两年共同有效范围，年份按期末标注。'
 return `<section class="panel districtPanel">
 <div class="line"><h2>区县对比</h2><div class="tools">
 <label class="field"><select id="districtMetric" aria-label="对比指标" onchange="districtMetric(Number(this.value))">${choices}</select>${ic('chevron-down',15)}</label>
 <label class="field"><select id="districtYear" aria-label="对比时段" onchange="year=Number(this.value);districtRefresh('#districtYear')">${periods}</select>${ic('chevron-down',15)}</label>
 ${metric===2?seg(['熵权','等权'],weight,'setWeight'):''}
 ${selected.length<4?districtPicker(selected.length,selected):''}
 ${btn('导出对比 CSV','exportDistricts()','download')}</div></div>
 <div class="districtGrid" aria-live="polite">${selected.map((d,i)=>districtCard(d,i,selected)).join('')}</div>
 <div id="districtChart" role="img" aria-label="${metrics[metric]}区县对比，单位${unit()}，数据见下表"></div>
 <small>${mode()} · ${unit()}　${note}差值为各区县减去基准区县。</small>
 <details><summary>查看对比明细 · ${unit()}</summary>${table(headers,rows)}</details></section>`
}
function exportDistricts(){
 const rows=[['快照','运行','数据来源','时段','指标','单位','区县代码','区县','数值','全市排名','基准区县','较基准差值']]
 for(const y of districtDates()){
  for(const d of selectedDistricts()){
   rows.push([3,activeRun(),mode(),districtPeriod(y),metrics[metric],unit(),d.c,d.n,value(d,y).toFixed(prec()),districtRank(d,y),district().n,districtDelta(d,y).toFixed(prec())])
  }
 }
 csv('重庆区县对比-'+metrics[metric]+'-'+year,rows)
}
function startDistrictChart(){
 const el=$('#districtChart')
 if(!el||!window.echarts)return
 const dates=districtDates(),selected=selectedDistricts(),scores=metric===2
 const label=theme===1?'#c3d2f0':'#475971'
 const ec=overviewChart=echarts.init(el,null,{renderer:'svg'})
 const series=selected.map((d,i)=>({
   name:d.n,type:scores?'bar':'line',barMaxWidth:64,
   symbol:['circle','diamond','rect','triangle'][i],
   symbolSize:(_,p)=>dates[p.dataIndex]===year?12:7,
   itemStyle:{color:districtColor(i)},lineStyle:{width:2.5},
   data:dates.map(y=>value(d,y))
 }))
 ec.setOption({
  animation:false,grid:{left:6,right:20,top:20,bottom:6,containLabel:true},
  tooltip:{trigger:'axis',confine:true,renderMode:'richText',valueFormatter:v=>fmt(v,prec())+' '+unit()},
  xAxis:{type:'category',data:dates.map(y=>({value:String(y),textStyle:{color:y===year?districtColor(0):label,fontWeight:y===year?700:400}})),
    axisLabel:{hideOverlap:true,margin:12},boundaryGap:scores,axisTick:{show:false},axisLine:{onZero:false}},
  yAxis:{type:'value',scale:metric===0,splitNumber:4,axisLabel:{color:label},splitLine:{lineStyle:{color:theme===1?'#a5bfff30':'#23465a24',type:'dashed'}}},
  series
 })
 chartObserver=new ResizeObserver(()=>{if(overviewChart===ec)ec.resize()})
 chartObserver.observe(el)
}
