// The research renderer is mounted inside the authenticated Vue workspace.
let atlasRoot = null, atlasBridge = null
const $=s=>atlasRoot?.querySelector(s),ic=(k,w=18)=>`<svg width="${w}" height="${w}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[k]}</svg>`,btn=(name,action,icon='',cls='btn')=>`<button class="${cls}" title="${name}" aria-label="${name}" onclick="${action.replaceAll('"','&quot;')}">${icon?ic(icon):''}${['icon','play'].includes(cls)?'':name}</button>`,seg=(list,sel,fn)=>'<div class="seg">'+list.map((v,i)=>btn(v,fn+'('+i+')','',sel===i?'on':'')).join('')+'</div>',drop=(list,v,fn)=>`<label class="field"><select aria-label="${list[v]}" onchange="${fn}(this.selectedIndex)">${list.map((x,i)=>'<option '+(i==v?'selected':'')+'>'+x+'</option>').join('')}</select>${ic('chevron-down',15)}</label>`,fmt=(n,d=2)=>n==null?'—':n.toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d}),sum=a=>a.reduce((x,y)=>x+y,0)
const titles=['研究总览','三维空间','分析实验室','数据中心','报告中心','研究助手'],symbols=['layout-dashboard','boxes','chart-no-axes-combined','database','files','sparkles'],styles=['山水图志','星夜指挥台','实证研究室'],metrics=['建成类面积','净变化面积','集约利用得分','建成类转入','建成类转出'],units=['km²','km²','分','km²','km²'],allYears=[2017,2018,2019,2020,2021,2022,2023]
const design=new URLSearchParams(location.search).get('style');let theme=design==='jade'?0:design==='paper'?2:1,page=1,year=design==='paper'?2020:2023,code='500101',metric=design==='paper'?2:0,weight=0,timer=null,lab=design==='paper'?1:0,source=0,filter=0,expanded=false
const district=()=>D.find(d=>d.c===code),short=d=>d.n.length>5?d.n.slice(0,2):d.n,years=()=>metric===2?[2020,2021]:allYears.slice(metric?1:0),value=(d,y=year)=>metric===2?d.e[y-2020][weight]:d.a[y-2017][[0,1,0,2,3][metric]],sorted=()=>D.slice().sort((a,b)=>value(b)-value(a)),unit=()=>units[metric],prec=()=>metric===2?4:2,mode=()=>metric===2?'ESA WorldCover · '+['熵权','等权'][weight]+' TOPSIS':'IO Annual LULC v02',pal=()=>metric===1?['#b95334','#eb935d','#ffd6a5','#ccefe5','#75cbb7','#119884','#09596a']:theme===2?['#e3eaf9','#c5d6f8','#9eb9ed','#7598e1','#4d73c2','#354f9d','#1f346e']:theme===1?['#213959','#245889','#2177ad','#139bb9','#16bdca','#45daca','#a6ffe1']:['#d7eabc','#a9dbb0','#70c6a1','#34ac91','#108a7a','#08635f','#083e47'],breaks=()=>metric===0?[150,300,450,600,750,900]:metric===2?[.04,.06,.08,.1,.15,.2]:metric===1?[-100,-50,0,25,50,100]:[10,20,40,60,100,150],colour=x=>pal()[breaks().filter(b=>x>=b).length]
function stopAtlas(){clearInterval(timer);timer=null}
function setMetric(m){beforeCompare=null;fn=20;stopAtlas();wipe=false;metric=m;if(!years().includes(year))year=years().at(-1);render()}
function setWeight(i){weight=i;render()}
function play(){if(timer)stopAtlas();else timer=setInterval(()=>pickYear((years().indexOf(year)+1)%years().length),1550);$('.timeline').innerHTML=timeline()}
function title(t,p,tools=''){return `<div class="title"><div><h1>${t}</h1><p>${p}</p></div><div class="tools">${tools}</div></div>`}
function subtitle(){return (metric&&metric!==2?(year-1)+' — '+year:year+' 年')+'　·　'+mode()+'　·　'+(metric===2?'38 个区县':'30 m 网格')}
function legend(){return `<b>${metrics[metric]}（${unit()}）</b><div class="ramp">${pal().map(x=>'<i style="background:'+x+'"></i>').join('')}</div><div class="line"><small>＜ ${breaks()[0]}</small><small>≥ ${breaks().at(-1)}</small></div>`}
function timeline(){
 const ys=years(),index=ys.indexOf(year)
 return btn(timer?'暂停':'播放年份','play()',timer?'pause':'play','play')+'<div class="years" style="--progress:'+(100*index/(ys.length-1))+'%">'+ys.map((y,i)=>'<button aria-pressed="'+(i===index)+'" class="'+(i===index?'on':i<index?'past':'')+'" onclick="pickYear('+i+')">'+y+'</button>').join('')+'</div>'
}
function setTilt(i){tilt=i===0;wipe=false;render()}
function chart(data,xs,w=310,h=110,selected=year){
 let lo=Math.min(...data),hi=Math.max(...data),pad=(hi-lo||1)*.14,X=i=>10+(w-20)*i/(data.length-1),Y=v=>9+(h-37)*(hi+pad-v)/(hi-lo+2*pad),pts=data.map((v,i)=>X(i)+','+Y(v)).join(' '),id='a'+Math.random().toString(36).slice(2)
 return `<svg class="trend" viewBox="0 0 ${w} ${h}" style="color:var(--sea)"><defs><linearGradient id="${id}" x1="0%" y1="0%" x2="0%" y2="100%"><stop stop-color="currentColor" stop-opacity=".30"/><stop offset="1" stop-color="currentColor" stop-opacity=".01"/></linearGradient></defs>${[0,.5,1].map(i=>'<path stroke="var(--edge)" stroke-dasharray="4 4" d="M10 '+Y(lo+(hi-lo)*i)+'h'+(w-20)+'"/>').join('')}<polygon points="10,${h-22} ${pts} ${w-10},${h-22}" fill="url(#${id})"/><polyline points="${pts}" fill="none" stroke="currentColor" stroke-linejoin="round" stroke-width="2.45"/>${data.map((v,i)=>`<circle cx="${X(i)}" cy="${Y(v)}" r="${xs[i]===selected?5:3.3}" fill="${xs[i]===selected?'currentColor':'var(--paper)'}" stroke="currentColor" stroke-width="2"><title>${xs[i]} 年 · ${fmt(v,v<1&&v>0?4:2)}</title></circle><text x="${X(i)}" y="${h-3}" font-size="${w>400?14:12}" text-anchor="middle" fill="var(--mut)">${xs[i]}</text>`).join('')}</svg>`
}
const tile=(t,n,u,b)=>`<div class="panel tile"><span class="thin mut">${ic(tileSymbol(t),18)}${t}</span><div class="big">${n}<small>${u}</small></div><small>${b}</small></div>`,table=(heads,rows)=>`<div class="tablebox"><table><thead><tr>${heads.map(x=>'<th>'+x+'</th>').join('')}</tr></thead><tbody>${rows.map(r=>'<tr>'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`,total=(y,k)=>sum(D.map(d=>d.a[y-2017][k])),all=allYears.map(y=>total(y,0)),changes=allYears.slice(1).map(y=>total(y,1))
function cityIndicator(m,k,label) {
 const dates=k ? allYears.slice(1) : allYears
 const series=dates.map(y=>total(y,k))
 const index=dates.indexOf(year)
 const period=k ? (year-1)+'—'+year : year+' 年'
 const title=(index<0 ? year+' 年' : period)+' '+label
 const min=Math.min(...series), range=Math.max(...series)-min || 1
 const points=series.map((v,i)=>[4+72*i/(series.length-1),29-24*(v-min)/range])
 const spark=index<0 ? '' : `<svg class="spark" viewBox="0 0 80 34" aria-hidden="true">
    <polyline points="${points.join(' ')}" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>
    <circle cx="${points[index][0]}" cy="${points[index][1]}" r="3.5" fill="currentColor"/></svg>`
 return `<button class="panel tile cityIndicator" ${index<0?'disabled':'onclick="goMap('+m+','+year+')"'} title="${index<0?'首年暂无上期数据':'在地图查看'+title}">
  <span class="thin mut">${ic(tileSymbol(label))}${title}</span>
  <span class="big">${fmt(series[index])}<small>${index<0?'':'km²'}</small></span>
  <small>${index<0?'首年无上期数据':k?'两期共同有效范围':'IO · 单期有效像元'}</small>${spark}</button>`
}
function annualFinding() {
 const i=year-2017
 const ordered=D.slice().sort((a,b)=>b.a[i][0]-a.a[i][0])
 if(!i) return ['2017 年 · 起始年度',ordered[0].n+'建成类面积最大，为 '+fmt(ordered[0].a[i][0])+' km²。','goMap(0,2017,"'+ordered[0].c+'")']
 const net=changes[i-1], increased=D.filter(d=>d.a[i][1]>0).length
 const caution=year===2022||year===2023?'分类跳变待核验。':''
 return [(year-1)+' — '+year+' 年', '全市净'+(net<0?'减':'增')+fmt(Math.abs(net))+' km²，'+increased+' 个区县净增。'+caution,'goMap(1,'+year+')']
}
function overview(){
 const indicators=[[0,0,'建成类面积'],[1,1,'净变化'],[3,2,'转入面积'],[4,3,'转出面积']]
 const findings=[annualFinding(),
   ['2020 年两源对照','IO 识别的建成类面积约为 WorldCover 的 7.16 倍。','kindYear=2020;openF(14)'],
   ['渝北区 · 权重敏感性','采用等权后由第 14 名变为第 26 名。','code="500112";year=2020;openF(12)']]
 return `<div class="tiles cityStats" aria-live="polite">${indicators.map(args=>cityIndicator(...args)).join('')}</div>
 <div class="grid">${trendPanel()}
 <section class="panel findings"><h2>研究发现</h2><div class="space stack">${findings.map(([k,t,f])=>`<button class="box line" style="white-space:normal;text-align:left" onclick="${esc(f)}"><span><b>${k}</b><br><small>${t}</small></span>${ic('chevron-right')}</button>`).join('')}</div></section></div>
 <section class="panel"><div class="line"><h2>区间变化明细</h2>${btn('研究分析','nav(2)','chart-column')}</div>${table(['区间','转入 km²','转出 km²','净变化 km²','专题地图'],changes.map((v,i)=>[2017+i+' — '+(2018+i),fmt(total(i+2018,2)),fmt(total(i+2018,3)),fmt(v),btn('查看','goMap(1,'+(2018+i)+')','map','thin ink')]))}</section>`
}
function analysis(){
 let intro=title(['建设用地扩张','集约利用评价','扩张与集约关联'][lab],['两期共同有效范围 · IO Annual LULC','ESA WorldCover · TOPSIS · 38 个区县','同源产品匹配 · 区县样本'][lab],lab===2?'':btn('运行 #'+activeRun()+' · 查证据','trace()','network'))
 if(lab===2)return intro+`<section class="panel"><h2>扩张强度与期末集约利用得分</h2><p class="mut space">使用同源 IO 产品，仅匹配共同范围完整且期末得分有效的区县。</p>${table(['区间','期末入评','最终匹配','Spearman ρ','运行'],[['2019 — 2020','7 个','3 个','0.50','#10'],['2021 — 2022','14 个','5 个','−0.20','#13']])}<p class="box space warm">两期样本数量少且成员不同，无法据此推断全市的变化规律或因果关系。</p>${btn('查看运行档案','nav(4)','files')}</section>`
 let ev=lab===1,ys=ev?[2020,2021]:allYears.slice(1);if(!ys.includes(year))year=ys.at(-1)
 let ix=year-2020,rows=D.map(d=>ev?[d.n,...d.e[ix].slice(0,6)]:[d.n,...d.a[year-2017].slice(1,5),d.a[year-2017][6]*100]).sort((a,b)=>ev&&byShift?Math.abs(b[3]-b[4])-Math.abs(a[3]-a[4]):b[ev?weight+1:1]-a[ev?weight+1:1])
 let heads=ev?['区县','熵权得分','等权得分','熵权排名','等权排名','最佳排名','最末排名']:['区县','净变化 km²','转入 km²','转出 km²','年均强度 %','共同覆盖 %']
 return intro+`<div class="panel line tools space"><div class="tools">${drop(ys.map(y=>ev?y+' 年':y-1+' — '+y),ys.indexOf(year),'labYear')}${ev?seg(['熵权','等权'],weight,'setWeight')+btn(byShift?'恢复得分排序':'按名次变化排序','byShift=!byShift;render()'):''}<small>${ev?'ESA WorldCover · 38 区县':'IO · 最低覆盖 95%'}</small></div><div class="tools">${btn('看地图','goMap('+(ev?2:1)+',year)','map')+btn('导出 CSV','labDownload()','download','btn solid')}</div></div>
 ${ev?rankFocus():studyStrip()}${ev?`<div class="grid"><section class="panel"><h2>${weight?'等权':'熵权'} TOPSIS · 指标权重</h2>${['常住人口承载强度','地均第二产业增加值','地均第三产业增加值'].map((s,i)=>{let v=weight?33.33:[[12.47,11.06,76.47],[13.15,10.15,76.71]][ix][i];return '<div class="space"><div class="line thin">'+s+'<b>'+v+'%</b></div><div class="track"><i style="width:'+v+'%"></i></div></div>'}).join('')}</section><section class="panel"><h2>权重敏感性</h2><div class="big space">${ix?'0.959':'0.953'}<small>Spearman ρ</small></div><p class="text">两种方案最多相差 ${ix?10:12} 名。表中最佳和最末排名来自 66 组离散权重，等权另行计算。</p></section></div>`:`<div class="tiles">${tile('建成类净变化',fmt(total(year,1)),'km²','共同覆盖内转入减转出')+tile('转入',fmt(total(year,2)),'km²','非建成转为建成')+tile('转出',fmt(total(year,3)),'km²','建成转为非建成')+tile('净增加区县',rows.filter(v=>v[1]>0).length,'/ 38','按净变化大于零统计')}</div>`}
 <section class="panel"><div class="line"><h2>区县结果明细</h2><small>选择区县定位至地图</small></div>${table(heads,rows.map(r=>r.map((v,i)=>!i?btn(v,"goMap("+(ev?2:1)+",year,'"+D.find(d=>d.n===v).c+"')",'','ink'):ev&&i>2?v:fmt(v,ev?4:2))))}</section>`
}
function labYear(i){year=(lab?2020:2018)+i;render()}
function labDownload(){let rows=[...atlasRoot.querySelectorAll('.tablebox tr')].map(tr=>[...tr.cells].map(t=>t.innerText.replaceAll(',','')));csv('区县分析'+year+'运行'+activeRun(),[['快照 3','运行 #'+activeRun(),mode(),year],...rows.slice(0,39)])}
const sources=[['重庆市 38 区县参考边界','参考边界','DataV · 近似校正','GeoJSON'],['人口与经济统计面板','2011—2022','重庆统计年鉴 · 910 项事实','CSV'],['重庆相对地形','约 30 角秒','UC Davis · 高程','GeoTIFF'],...[2020,2021].map((y,i)=>['WorldCover '+(i?'v200':'v100'),y,'ESA · 第 50 类','GeoTIFF']),...allYears.map(y=>['IO Annual LULC v02',y,'Esri / Impact Observatory / Microsoft','GeoTIFF'])]
function library(){return title('数据中心','快照 3 · 已归档的研究资料',btn('导出清单','csv("数据目录",[[ "文件","时期或规格","来源","格式"],...sources])','download'))+`<div class="tiles">${tile('归档原件',12,'份','两个导入批次')+tile('分类栅格',9,'期','IO 7 期 · ESA 2 期')+tile('统计面板',456,'行','人口与经济共 910 项事实')+tile('参考区县',38,'个','1 份边界 · 1 份地形')}</div><section class="panel"><div class="line tools"><h2>资料目录</h2>${seg(['全部','分类栅格','统计面板','边界与地形'],source,'srcTo')}</div>${table(['名称','时期或规格','来源与口径','文件格式'],sources.filter((s,i)=>[true,i>2,i===1,i===0||i===2][source]))}<p class="sub space">遥感建成类用于区县研究，不能作为法定建设用地认定依据。统计面板的人口覆盖 2011—2022 年，经济指标覆盖 2020—2022 年。</p></section>`}
function srcTo(i){source=i;render()}
const runs=['IO 年度扩张变化','WorldCover 存量','WorldCover 熵权评价','WorldCover 等权评价','WorldCover 存量','WorldCover 熵权评价','WorldCover 等权评价','IO 熵权评价','IO 等权评价','IO 扩张与集约关联','IO 熵权评价','IO 等权评价','IO 扩张与集约关联'],periods=['2017—2023',2020,2020,2020,2021,2021,2021,2020,2020,'2019—2020',2022,2022,'2021—2022']
function reports(){return title('报告中心','已发布运行 · 固定快照 3 · 重庆市参考边界 1',btn('打印','window.print()','printer'))+`<section class="panel"><div class="line tools"><h2>运行档案</h2>${seg(['全部','扩张与存量','评价','关联'],filter,'filterTo')}</div>${table(['运行','研究内容','时期','样本区县','状态','摘要'],runs.map((t,i)=>['#'+(i+1),t,periods[i],[38,38,38,38,38,38,38,7,7,3,14,14,5][i],'<span class="tag">已发布</span>',btn('查看','report('+i+')','file-text','thin ink')]).filter((r,i)=>!filter||filter===(r[1].includes('关联')?3:r[1].includes('评价')?2:1)))}</section>`}
function filterTo(i){filter=i;render()}
function popup(t,html){stopAtlas();$('#modal').classList.remove('chatDrawer');let m=$('#modal');m.innerHTML='<div class="line"><h2>'+t+'</h2>'+btn('关闭','closePop()','x','icon')+'</div><div class="space">'+html+'</div>';m.showModal()}
function closePop(){$('#modal').close();if(page===1&&$('.timeline'))$('.timeline').innerHTML=timeline()}
function search(){popup('搜索区县与功能','<input class="entry" id="query" placeholder="区县、行政代码或功能名" oninput="fillSearch(this.value)"><div class="pick"></div>');fillSearch('');$('#query').focus()}
function fillSearch(raw){
 let t=raw.trim().slice(0,45),exact=D.filter(d=>(d.n+d.c).includes(t))
 let items=exact.length?exact:countyLookup.search(t,{limit:5}).map(x=>x.item)
 let list=t?new Fuse(atlasBridge.features.map((b,i)=>({i:i+1,key:id(i+1)+' '+name(i+1)})),{keys:['key'],threshold:.35,ignoreLocation:true}).search(t,{limit:6}):[]
 $('.pick').innerHTML=list.map(({item})=>jump(item.i,name(item.i),'','shortcut')).join('')+items.map(d=>btn(short(d),"choose('"+d.c+"')",'','')).join('')||'未找到相关项'
}
function layers(){popup('专题图层',`<p class="sub">选择实际研究指标，地图颜色按下列区间划分。</p><div class="tools space">${metrics.map((m,i)=>btn(m,'closePop();setMetric('+i+')','',i===metric?'btn solid':'btn')).join('')}</div><div class="stack">${pal().map((c,i)=>'<div class="flex thin"><span style="background:'+c+';width:32px;height:14px;border-radius:3px"></span>'+(i?breaks()[i-1]+' ≤ 数值':'数值')+(i===6?'':' ＜ '+breaks()[i])+' '+unit()+'</div>').join('')}</div><div class="space">${btn(relief?'关闭地形晕渲':'开启地形晕渲','relief=!relief;closePop();geoView.paint()','mountain-snow')+btn(labels?'隐藏区县名':'显示区县名','labels=!labels;closePop();geoView.draw()','eye')}</div><p class="sub">区划边界取自 DataV，经近似坐标校正。高程仅表达相对起伏。拖动可平移，滚轮可缩放。</p>`)}
function rankAll(){popup(metrics[metric]+' · '+year+' 年',table(['排名','区县',unit()],sorted().map((d,i)=>[i+1,btn(d.n,"choose('"+d.c+"')",'','ink'),fmt(value(d),prec())])))}
function saveBlob(filename,blob){
 const a=document.createElement('a')
 a.href=URL.createObjectURL(blob)
 a.download=filename
 a.click()
 setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
function download(n,s){
 const format=n.split('.').pop().toLowerCase()
 const type=({geojson:'application/geo+json',json:'application/json',csv:'text/csv',svg:'image/svg+xml'})[format]||'text/plain'
 saveBlob(n,new Blob([format==='csv'?'\ufeff':'',s],{type:type+';charset=utf-8'}))
}
function csv(n,rows){download(n+'.csv',rows.map(r=>r.join(',')).join('\r\n'))}
function exportMap(){csv(year+'年'+metrics[metric],[['区县码','区县','年份','来源','运行',metrics[metric]+'('+unit()+')','排名'],...sorted().map((d,i)=>[d.c,d.n,year,mode(),activeRun(),value(d),i+1])])}
