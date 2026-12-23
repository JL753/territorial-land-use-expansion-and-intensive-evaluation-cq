const sets=[[0],[20,21,22,24],[11,12,13,14,15,16,17,18,19],[8,2,3,4,5,6,7,9,10],[25,23,26,32],[27,28],[31,29,30,33,1],[34]]
titles[2]="研究分析";titles.push('系统管理','功能索引');symbols.push('settings-2','grid-2x2');titles[1]='空间探索';titles[5]='研究助手'
let fn=20,wipe=false,ref=2017,split=50,sim={},logbook=[],run=3,prior=4,neigh=4,limit=100,kind=0,searchTerm='',topic=0,compareCounty='500116',importFile=null
const eq=(a,b)=>a===b?'on':'',esc=x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;'),id=n=>'F'+('0'+n).slice(-2),name=n=>B[n]?.[1]||titles[page],jump=(n,t=name(n),icon='',cls='btn')=>btn(t,'openF('+n+')',icon,cls),tip=t=>'<p class="sub space">'+t+'</p>',card=(h,t)=>'<section class="panel"><h2>'+h+'</h2><div class="space">'+t+'</div></section>',tag=t=>'<span class="tag">'+t+'</span>',actions=(...xs)=>'<div class="tools">'+xs.join('')+'</div>',info=(l,v)=>'<div class="line datum"><span>'+l+'</span><b>'+v+'</b></div>',dSel=()=>drop(D.map(d=>d.n),D.indexOf(district()),'pickDistrict'),how=n=>[2,3,4,5,6,7,15,16,18,27,28,29,30,32,33,1].includes(n)?'流程演示':[14,17,19,21,22,23,24,26,31].includes(n)?'交互试验':'实证数据'
const bar=(n,v,p)=>'<div class="bar"><div class="line thin"><span>'+n+'</span><b>'+v+'</b></div><div class="track"><i class="'+(String(v).startsWith('-')?'down':'')+'" style="width:'+Math.max(1,p)+'%"></i></div></div>'
let beforeCompare=null,byShift=false
const activeRun=()=>metric===2?(year===2021?6:3)+weight:1
function openF(n){
 if($('#modal').open)closePop()
 stop()
 if(wipe&&n!==21&&beforeCompare){
  if(n===20)({metric,year,tilt,zoom,angle,dx,dy}=beforeCompare)
  else tilt=beforeCompare.tilt
  beforeCompare=null
 }
 if(n===21&&!wipe){
  beforeCompare={metric,year,tilt,zoom,angle,dx,dy}
  tilt=false;metric=0;if(ref===year)ref=year===2017?2018:year-1
 }
 fn=n;page=sets.findIndex(a=>a.includes(fn));wipe=n===21;expanded=false
 if(n>=11&&n<=13){lab=n-11;if(n===12){metric=2;if(!years().includes(year))year=2020}else if(n===11){metric=1;if(year===2017)year=2018}}
 if(!years().includes(year))year=years().at(-1)
 render();window.scrollTo(0,0)
}
function nav(i){openF(sets[i][0])}
function setLab(i){openF(11+i)}
function styleTo(i){if(i===theme)return;let pos=window.scrollY;theme=i;render();window.scrollTo(0,pos)}
function goMap(m,y,c=code){if(c!==code){zoom=1;dx=dy=0}wipe=false;beforeCompare=null;metric=m;year=y;code=c;openF(20)}
function choose(c){code=c;stop();if($('#modal').open)closePop();if(page===1&&geoView){refreshMap()}else goMap(metric,years().includes(year)?year:years().at(-1),c)}
function pickDistrict(i){code=D[i].c;render()}
function ask(){nav(5)}
function pickYear(i){year=years()[i];if(wipe){if(ref===year)ref=year===2017?2018:year-1;render();return}refreshMap()}
function refreshMap(){if($('.hoverRead'))$('.hoverRead').hidden=true;run=activeRun();remember();if(!geoView)return;$('.detail').innerHTML=profile();$('.timeline').innerHTML=timeline();$('.legend').innerHTML=legend();$('.maptitle').innerHTML=maptitle();if($('.intel'))$('.intel').innerHTML=intel();geoView.paint()}
function remember(){
 if(!window.history)return
 let q=new URLSearchParams({style:['jade','night','paper'][theme],page:fn,county:code,year,metric,weight:weight?'equal':'entropy',run,view:tilt?'3d':'2d'})
 if(wipe){q.set('ref',ref);q.set('split',split)}
 try{window.history.replaceState(null,'','?'+q)}catch{}
}
function render(){
 clearOverviewChart()
 if([11,12,20,21,22,24].includes(fn)){run=activeRun();prior=metric===2?run+(weight?-1:1):3}

 remember();geoView?.dispose();document.body.className='studio '+['jade','night','print'][theme]+(expanded?' focus':'')+(fn===20||fn===21?' spatial':'')
 $('#root').innerHTML=`${rail()}<main>${masthead()}
 <div class="wrap">${subnav()}${content()}
 ${fn===20||fn===21?'':'<div class="foot"><span>重庆市 38 区县　·　资料快照 3　·　研究预览</span>'+(fn===27?'':jump(27,'渝见 AI','sparkles','assistant'))+'</div>'}</div></main>`
 if(!fn)startOverviewChart()
 if(fn===27){let el=$('#messages');if(el)el.scrollTop=el.scrollHeight}
 if(fn===20||fn===21){mountMap();$('.atlas').insertAdjacentHTML('beforeend',btn('渝见 AI','quickAsk()','sparkles','orb'))}
 if($('.tabs .on'))$('.tabs').scrollLeft=Math.max(0,$('.tabs .on').offsetLeft-260)
 if($('#draft')){let q=$('#draft'),k=run;if(edits[k]!=null)q.value=edits[k];q.oninput=()=>edits[k]=q.value}
 
}
function content(){
 if(fn===1)return welcome()
 if(!fn)return overview()+card('复核与演示',actions(jump(10),jump(14),jump(19),jump(31)))
 if(fn===34)return directory()
 if(fn===20||fn===21)return studioMap()
 if(fn===22)return dossier()
 if(fn===24)return evidence()
 if(fn===8)return library().replace('<section class="panel">',coverage()+'<section class="panel">')
 if(fn===25)return studyStrip()+reports()
 if(fn===27)return chatRoom()
 if(fn>=11&&fn<=13)return analysis()+(fn===11?expansion():fn===12?actions(jump(23),jump(17),jump(24)):matched())
 return title(name(fn),B[fn][4],tag(how(fn))+btn('设计说明','brief('+fn+')','info'))+({9:providers,10:quality,14:shock,17:spatialStats,19:alerts,23:comparison,26:exportsPanel,28:draft,31:health,32:comments}[fn]||workflow)()
}
function about(){popup('山城地研 · 三套方案',btn('影像与开源组件','credits()','book-open')+actions(...styles.map((v,i)=>btn(v,'closePop();styleTo('+i+')')))+tip('山水图志以地图选区为主。星夜指挥台同时对照全市变化和区县结果。实证研究室突出区县指标与方法核验。三套方案共用所有功能。')+tip('实证数据来自项目已发布的快照 3。交互试验在浏览器计算或读取归档结果。流程演示只在当前页面保存，不上传、审批或写入项目。')+jump(34,'打开完整功能索引','grid-2x2','btn solid'))}
function directory(){return title('功能索引','F01 — F33　·　按原始蓝图逐项查看用途、联动页面和实现范围',btn('预览说明','about()','info'))+'<div class="tools space">'+seg(['全部','实证数据','交互试验','流程演示'],kind,'setKind')+'<input type="search" class="entry finder" placeholder="搜索功能编号或名称" value="'+esc(searchTerm)+'" oninput="searchTerm=this.value;directoryRows()"></div><div id="directory">'+dirRows()+'</div>'}
function setKind(i){kind=i;render()}
function directoryRows(){$('#directory').innerHTML=dirRows()}
function dirRows(){return sets.slice(1,7).map((g,i)=>{let items=g.filter(n=>(!kind||how(n)===['','实证数据','交互试验','流程演示'][kind])&&B[n].join(' ').toLowerCase().includes(searchTerm.toLowerCase()));return items.length?'<h2 class="space">'+titles[i+1]+'</h2><div class="catalog">'+items.map(n=>`<div class="panel"><div class="line"><small>${id(n)}</small>${tag(how(n))}</div><h3>${name(n)}</h3><div class="sub">${B[n][3]}</div><div class="line">${btn('设计说明','brief('+n+')','info','thin mut')}${jump(n,'进入','','thin ink')}</div></div>`).join('')+'</div>':''}).join('')||tip('没有匹配功能，请调整筛选。')}
function brief(n){popup(id(n)+'　'+name(n),['需求','能力','用途','如何使用','关联功能','原蓝图状态'].map((k,i)=>'<h3>'+k+'</h3><p class="text space">'+esc(B[n][i+2])+'</p>').join('')+tag('本预览 · '+how(n))+jump(n,'打开页面'))}
function maptitle(){
 let label=['建成类空间分布','建成类净变化','集约利用评价','建成类转入分布','建成类转出分布'][metric]
 return `<h1>${wipe?'建成类面积对比':label}</h1><div class="mapmeta">${ic('map-pin',15)} 重庆市 <i></i> ${wipe?ref+' 与 '+year+' 年 · IO Annual LULC v02':subtitle()}</div>`
}
function studioMap(){
 return `<div class="maphead"><div class="maptitle">${maptitle()}</div><div class="tools">${drop(metrics,metric,'changeMetric')}${metric===2?seg(['熵权','等权'],weight,'setWeight'):''}${btn('图层','layers()','settings-2')}${btn(wipe?'退出对比':metric?'IO 面积卷帘':'卷帘对比',wipe?'openF(20)':'openF(21)','panels-top-left')}${btn('导出','exportMap()','download','btn solid')}</div></div>
 <div class="workspace">${theme===1?'<section class="intel">'+intel()+'</section>':''}
 <section class="panel atlas"><div class="stage"><div class="orbits" aria-hidden="true"><i></i><i></i><i></i></div><div class="terrain"></div><div class="hoverRead" hidden></div><div class="labels"></div>${wipe?'<div class="wipe"><input aria-label="卷帘位置" type="range" value="'+split+'" min="5" max="95" oninput="split=+this.value;remember();geoView.draw()"></div>':''}
 <div class="float">${wipe?'<div class="tools floater">'+drop(allYears.filter(y=>y!==year).map(y=>'左侧 '+y),allYears.filter(y=>y!==year).indexOf(ref),'refYear')+'<span class="thin">右侧 '+year+' 年</span></div>':viewSwitch()}</div>
 <div class="compass">N<svg width="30" height="36" viewBox="0 0 30 36"><path d="M15 1 27 32 15 25Z" fill="#84b6ad"/><path d="M15 1 3 32 15 25Z" fill="currentColor"/></svg></div>
 <div class="mapbuttons floater">${[['放大','magnify(1.25)','plus'],['缩小','magnify(.8)','minus'],['复位','resetMap()','crosshair'],[expanded?'退出全屏':'全屏','expanded=!expanded;render()',expanded?'minimize':'maximize']].map(v=>btn(...v,'icon')).join('')}</div>
 <div class="legend floater" role="button" tabindex="0" aria-label="查看完整分级图例" onclick="layers()" onkeydown="if(event.key==='Enter')layers()">${legend()}</div></div><div class="timeline flex">${timeline()}</div></section>
 <section class="detail">${profile()}</section></div>`
}
function changeMetric(m){beforeCompare=null;fn=20;setMetric(m)}
function refYear(i){ref=allYears.filter(y=>y!==year)[i];refreshMap()}
function intel(){let y=year
return `<div class="eyebrow">CHONGQING　/　IO</div><h2>全市观测</h2><div><small>${y} 年 · 建成类面积</small><div class="big">${fmt(total(y,0))}<small>km²</small></div></div>${chart(all,allYears,280,126,y)}<div class="sectionTitle">相邻净变化 · km²</div><div>${changes.map((v,i)=>bar((2018+i)+' 年',(v>0?'+':'')+fmt(v),Math.abs(v)/36)).join('')}</div>${jump(19,'阈值预警','scan')}${jump(14,'查看分类突变','waypoints')}`}
function profile(){
 let d=district(),arr=sorted(),val=value(d),peaks=arr.slice(0,5),rank=arr.indexOf(d)+1,ev=metric===2,idx=year-2017
 return `<div class="panel lead"><div class="line countyHead"><button onclick="search()">${ic('map-pin',19)}<h2>${d.n}</h2>${ic('chevron-down',16)}</button>${tag('全市第 '+rank+' 名')}</div>
 <div class="score"><small>${year} 年 · ${metrics[metric]}</small><button class="big" onclick="trace()" title="查看来源">${fmt(val,prec())}<small>${unit()}</small>${ic('info',15)}</button>${relativeRead(d)}</div>
 ${wipe?info(ref+' 年对照',fmt(value(d,ref))+' km²'):ev?'<div>'+info('熵权排名',d.e[year-2020][2])+info('等权排名',d.e[year-2020][3])+info('66 组权重范围',d.e[year-2020][4]+' — '+d.e[year-2020][5])+'</div>':'<div><div class="line"><b class="thin">年度趋势</b><small>'+years()[0]+' — 2023</small></div>'+chart(years().map(y=>value(d,y)),years(),300,102)+'</div>'}
 <div class="line profileLinks">${btn('区县档案','quickFile()','folder-open','thin ink')}${btn('证据追溯','trace()','network','thin ink')}</div></div>
 <div class="panel leaderboard"><div class="line"><h3>${ic("chart-column",17)} 区县排名</h3>${btn('全部 38 区县','rankAll()','table-2','thin mut')}</div><div class="ranks">${peaks.map((t,i)=>`<button class="rank ${t===d?'selectedRank ink':''}" onclick="choose('${t.c}')"><em>${i+1}</em><span>${short(t)}</span><span class="track"><i style="background:${value(t)<0?'var(--warm)':''};width:${100*Math.abs(value(t))/Math.max(.00001,...peaks.map(x=>Math.abs(value(x))))}%"></i></span><b>${fmt(value(t),prec())}</b></button>`).join('')}</div>${jump(ev?12:11,ev?'查看评价明细':'查看扩张分析','chart-no-axes-combined','btn researchLink')}</div>`
}
function dossier(){
 let d=district(),b=D.find(x=>x.c===compareCounty);if(d===b)b=D.find(x=>x!==d)
 return title(d.n+' · 区县档案','行政区划代码 '+code+'　·　重庆市',dSel()+jump(20,'定位地图','map')+jump(24,'查证据','network'))+
 '<div class="grid">'+card('IO 建成类面积 · km²',chart(d.a.map(x=>x[0]),allYears,470,175,2023)+info('2017 年',fmt(d.a[0][0]))+info('2023 年',fmt(d.a[6][0])))+
 card('WorldCover 评价',table(['年份','熵权','等权','排名范围'],d.e.map((e,i)=>[i+2020,fmt(e[0],4),fmt(e[1],4),e[4]+' – '+e[5]]))+tip('两版算法有差异，仅分别查看各年评价。')+jump(12,'查看 38 区县评价'))+'</div>'+
 card('与其他区县比较',actions(drop(D.map(x=>x.n),D.indexOf(b),'compareD'),tag('IO · 建成类面积 km²'))+table(['年份',d.n,b.n,'面积差'],allYears.map((y,i)=>[y,fmt(d.a[i][0]),fmt(b.a[i][0]),fmt(d.a[i][0]-b.a[i][0])])) )}
function compareD(i){compareCounty=D[i].c;render()}
function evidenceBody(){
 let d=district(),ev=metric===2,no=ev?(year===2020?3:6)+weight:1,m=['target_area_km2','net_area_km2','topsis_score','gain_area_km2','loss_area_km2'][metric],row=archive[no].rows[code][year][m],keys=['district.geojson',ev?'ESA'+year+'.tif':'IO_clean_'+year+'.tif'];if(ev)keys.push('CQ_yearbook_2021_2022_2023.csv');else if(metric)keys.push('IO_clean_'+(year-1)+'.tif')
 return '<div class="stack"><div class="box"><h3>'+d.n+' · '+year+' 年</h3>'+info(metrics[metric],fmt(row[0],prec())+' '+unit())+info('来源',mode())+'</div>'+info('运行 #'+no+(ev?'　←　面积 #'+(year===2020?2:5):''),'快照 3 · 边界 1')+'<h3>证据键</h3><code>'+row[1]+'</code><h3>归档输入 · SHA-256</h3>'+keys.map(k=>'<div><b class="thin">'+k+'</b><code>'+assets[k]+'</code></div>').join('')+actions(btn('查看参数','report('+(no-1)+')','file-text'),btn('核验包','run='+no+';openF(26)','download'))+'</div>'
}
function trace(){popup('证据追溯',evidenceBody());$('#modal').classList.add('drawer')}
function evidence(){if(!years().includes(year))year=years().at(-1);return title('证据追溯','区县数值与归档原件的对应关系',dSel()+jump(20,'返回地图'))+card('来源记录',evidenceBody())}
$('#modal').addEventListener('close',()=>$('#modal').classList.remove('drawer','chatDrawer'))
function expansion(){let d=district(),t=stats[code+'-'+year],f=flows[code+'-'+year]||[];return '<div class="grid space">'+card('分类转移 · '+d.n,dSel()+table(['前期','后期','km²'],f.sort((a,b)=>b[2]-a[2]).map(([x,y,z])=>[x,y,fmt(z,4)])))+card('扩张特征',info('年均增长率',t[0]?fmt(+t[0])+'%':'—')+info('重心位移',t[1]?fmt(+t[1])+' m':'—')+info('方向角',t[2]?fmt(+t[2])+'°':'—')+info('邻接 / 非邻接像元',t[3]+' / '+t[4])+info('邻接未知',t[5])+tip('区间变化仅使用两期共同有效像元。')+btn('查看净变化地图','goMap(1,year)','map'))+'</div>'}
function matched(){return '<div class="grid space">'+[10,13].map(n=>card('运行 #'+n+' · 匹配样本',table(['区县','强度 %','得分'],Object.entries(archive[n].rows).map(([c,v])=>{let t=Object.values(v)[0];return [D.find(x=>x.c===c).n,fmt(t.association_intensity_pct[0],4),fmt(t.association_topsis_score[0],4)]})))).join('')+'</div>'}
function quality(){return '<div class="tiles">'+tile('单期面积记录',266,'条','38 区县 × 7 年')+tile('相邻区间',228,'条','38 区县 × 6 组')+tile('2020 年 IO 完整覆盖',7,'/ 38','严格单期入评')+tile('2022 年 IO 完整覆盖',14,'/ 38','严格单期入评')+'</div>'+card('IO 单期有效覆盖率',tip('绿色为完整覆盖。点击任一值，切换到对应年度的区县地图。')+table(['区县',...allYears],D.map(d=>[d.n,...d.a.map((x,i)=>btn(x[5]===1?'完整':(100*x[5]).toFixed(4)+'%',"goMap(0,"+(2017+i)+",'"+d.c+"')",'',x[5]===1?'ink':'warm'))])))}
function providers(){return card('公开数据目录',tip('按用途查找资料。外部平台的版本、许可、坐标和分辨率需在下载前核对。')+actions(seg(['全部','分类','地形','统计','界线'],topic,'setTopic'))+table(['数据集','用途','现状','来源'],[['IO Annual LULC','分类','2017—2023','https://planetarycomputer.microsoft.com/dataset/io-lulc-annual-v02'],['ESA WorldCover','分类','2020 / 2021','https://esa-worldcover.org/en/data-access'],['CLCD','分类','待补齐','https://zenodo.org/records/8176941'],['UC Davis','地形','仅供相对起伏展示','https://geodata.ucdavis.edu/geodata/elv/'],['重庆统计年鉴','统计','人口与经济','https://tjj.cq.gov.cn/'],['DataV 重庆','界线','近似校正研究界线','https://geo.datav.aliyun.com/areas_v3/bound/500000_full.json']].filter(r=>!topic||r[1]===['','分类','地形','统计','界线'][topic]).map(([n,t,u,v])=>[n,t,u,'<a class="ink" target="_blank" rel="noopener" href="'+v+'">打开来源</a>'])))}
function setTopic(i){topic=i;render()}
function shock(){let d=district(),ix=kindYear-2020;return '<div class="grid">'+card('年度净变化 · IO',changes.map((v,i)=>bar(2017+i+' — '+(2018+i),fmt(v)+' km²',Math.abs(v)/36)).join('')+jump(19,'筛查区县','scan'))+card('同年两源对照',actions(dSel(),drop(['2020','2021'],ix,'sourceYear'))+info('IO',fmt(d.a[ix+3][0])+' km²')+info('WorldCover',fmt(d.e[ix][6])+' km²')+info('面积比',fmt(d.a[ix+3][0]/d.e[ix][6])+' 倍')+tip('分类口径和有效覆盖不同。两产品相减不能表示跨期扩张。CLCD 暂无同口径完整序列。')+jump(21,'打开 IO 双期卷帘'))+'</div>'}
let kindYear=2020,ruleY=2022
function sourceYear(i){kindYear=2020+i;render()}
function spatialStats(){let i=[4,6,8].indexOf(neigh);return actions(seg(['4 近邻','6 近邻','8 近邻'],i,'setK'),tag('ESA 2020 · 9999 次置换'))+'<div class="tiles space">'+tile('全局 Moran’s I',[.0746,.0603,.0288][i],'','质心近邻')+tile('双侧置换 p',[.0037,.0013,.0179][i],'','种子 20261217')+tile('通过校正',moran.filter(x=>+x['q'+neigh]<.05).length,'个','局部 BH q < 0.05')+tile('区县样本',38,'个','空间相关不代表因果')+'</div>'+card('局部统计量 · 已有脚本结果',table(['区县','局部 I','置换 p','BH q','局部关联'],moran.slice().sort((a,b)=>a['q'+neigh]-b['q'+neigh]).map(x=>[x.name,...['I','p','q'].map(k=>fmt(+x[k+neigh],4)),+x['q'+neigh]<.05?(x['I'+neigh]>0?'正向':'负向'):'未通过校正'])))}
function setK(i){neigh=[4,6,8][i];render()}
function alerts(){return card('分类突变筛查',actions(drop(allYears.slice(1).map(y=>y+' 年'),ruleY-2018,'setRuleY'),'<label class="flex">净变化绝对值 ≥ <input type="range" min="0" max="250" step="5" value="'+limit+'" oninput="limit=+this.value;updateAlerts()"><b id="threshold">'+limit+'</b> km²</label>')+tip('只对历史数据试算。阈值可调整，不发送通知，也不判断违法用地。')+'<div id="warnings">'+alertRows()+'</div>')}
function alertRows(){let a=D.filter(d=>Math.abs(d.a[ruleY-2017][1])>=limit).sort((a,b)=>Math.abs(b.a[ruleY-2017][1])-Math.abs(a.a[ruleY-2017][1]));return tag(a.length+' 个区县达到阈值')+table(['区县','净变化 km²','方向','定位'],a.map(d=>[d.n,fmt(d.a[ruleY-2017][1]),d.a[ruleY-2017][1]>0?'净增加':'净减少',btn('地图',"goMap(1,"+ruleY+",'"+d.c+"')",'map','ink')]))}
function updateAlerts(){$('#threshold').textContent=limit;$('#warnings').innerHTML=alertRows()}
function setRuleY(i){ruleY=i+2018;render()}
const runSelect=(n,f)=>drop(runs.map((x,i)=>'#'+(i+1)+' '+x+' '+periods[i]),n-1,f)
function runPick(i){run=i+1;render()}
function priorPick(i){prior=i+1;render()}
function comparison(){let a=archive[run],b=archive[prior],keys=Object.keys(a.rows).filter(c=>b.rows[c]),allow=a.params.area_run_id&&a.params.area_run_id===b.params.area_run_id&&a.params.years[0]===b.params.years[0];return card('运行条件与样本',actions(runSelect(run,'runPick'),'<b>与</b>',runSelect(prior,'priorPick'))+table(['字段','#'+run,'#'+prior],[['快照','3','3'],['年份',periods[run-1],periods[prior-1]],['样本',Object.keys(a.rows).length,Object.keys(b.rows).length],['面积运行',a.params.area_run_id||'—',b.params.area_run_id||'—'],['权重',a.params.weight_mode||'—',b.params.weight_mode||'—']])+tip('共同样本 '+keys.length+' 个。预览仅载入快照 3，其他版本的变更请在快照管理中预演。')+(allow?table(['区县','左侧名次','右侧名次','相差名次'],keys.map(c=>{let x=Object.values(a.rows[c])[0].topsis_rank[0],y=Object.values(b.rows[c])[0].topsis_rank[0];return [D.find(d=>d.c===c).n,x,y,Math.abs(x-y)]}).sort((a,b)=>b[3]-a[3])):tip('仅在同年、同面积运行的评价之间比较名次。可选择 #3 和 #4。'))+jump(7))}
function report(i){run=i+1;let a=archive[run];popup('#'+run+'　'+runs[i],info('快照','3')+info('研究期',periods[i])+info('区县数',Object.keys(a.rows).length)+tip('固定输入与参数')+'<pre>'+esc(JSON.stringify(a.params,null,2))+'</pre>'+actions(jump(26,'导出结果','download'),jump(23,'运行对比'),jump(28,'撰写草稿')))}
function exportsPanel(){return card('导出归档结果',actions(runSelect(run,'runPick'),tag(Object.keys(archive[run].rows).length+' 个区县'))+tip('核验包内含当前运行的结果、参数、证据键和快照 3 的原件摘要清单。源栅格及数据库仍保留在完整毕业设计包中。')+actions(btn('结果 CSV','resultCSV()','table-2'),btn('区县 GeoJSON','geoJSON()','map'),btn('核验包 ZIP','makeZip()','download','btn solid'))+'<p id="exportstate" class="sub space"></p>')+card('专题图',tip('输出当前地图指标的平面分级设色图，带年份、来源、图例和研究用途说明。')+actions(tag('地图 #'+activeRun()+' · '+year+' · '+mode()+' · '+metrics[metric]),run===activeRun()?btn('下载 SVG','mapSVG()','download'):btn('切回地图运行 #'+activeRun(),'run=activeRun();render()'),jump(20,'更改专题'))+(run!==activeRun()?tip('所选归档与地图运行不同，已暂停专题图导出。'):''))}
function rowsOut(){let a=[['区县码','区县','年份','指标','数值','证据键']];for(let [c,ys]of Object.entries(archive[run].rows))for(let [y,vs]of Object.entries(ys))for(let [m,[v,k]]of Object.entries(vs))a.push([c,D.find(d=>d.c===c).n,y,m,v,k]);return a}
function resultCSV(){csv('运行'+run,rowsOut())}
function geoJSON(){download('运行'+run+'.geojson',JSON.stringify({type:'FeatureCollection',features:D.filter(d=>archive[run].rows[d.c]).map(d=>({type:'Feature',properties:{name:d.n,code:d.c,run,results:archive[run].rows[d.c]},geometry:{type:'Polygon',coordinates:d.r.map(r=>r.map(([x,y])=>[105.28333333+x/120,32.20833333-y/120]))}}))}))}
async function makeZip(){let n=run,w=new zip.ZipWriter(new zip.BlobWriter('application/zip'),{useWebWorkers:false,level:0});for(let [k,v] of Object.entries({'results.csv':'\ufeff'+rowsOut().map(x=>x.join(',')).join('\r\n'),'parameters.json':JSON.stringify(archive[n].params,null,2),'assets.json':JSON.stringify(assets,null,2),'readme.txt':'重庆市资料快照 3 · 运行 '+n+' · 结果核验包。未附栅格原件。'}))await w.add(k,new zip.TextReader(v),{level:0});let a=document.createElement('a');a.href=URL.createObjectURL(await w.close());a.download='快照3_运行'+n+'.zip';a.click();if($('#exportstate'))$('#exportstate').textContent='已生成运行 #'+n+' 的核验包。'}
function mapSVG(){let y=years().includes(year)?year:years().at(-1);download('重庆市'+metrics[metric]+y+'.svg',`<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="880" viewBox="0 0 1000 880"><rect width="100%" height="100%" fill="white"/><text x="44" y="52" font-size="26">重庆市 · ${metrics[metric]}（${unit()}）　${y} 年</text><text x="44" y="83" font-size="16">${mode()}</text><g transform="translate(135 105) scale(1.2 1.37)">${D.map(d=>'<path d="'+d.r.map(r=>'M'+r.join('L')+'Z').join('')+'" fill="'+colour(value(d,y))+'" fill-rule="evenodd" stroke="white"/>').join('')}</g>${pal().map((x,i)=>'<rect x="'+(45+i*128)+'" y="790" width="128" height="12" fill="'+x+'"/><text x="'+(45+i*128)+'" y="825">'+(i?'≥ '+breaks()[i-1]:'＜ '+breaks()[0])+'</text>').join('')}<text x="45" y="860">DataV 近似校正界线 · 仅作区县研究 · 遥感建成类不等于法定建设用地</text></svg>`)}
const configs={
1:['登录与会话','演示身份',['研究人员','资料管理员','只读评审员'],'会话范围',['当前标签页','浏览器会话'],'进入演示工作区','不收集账号或密码，正式版使用 Django 服务端会话。'],
2:['选择本地资料','文件类型',['分类栅格 GeoTIFF','区县界线 GeoJSON','面板 CSV / XLSX','地形 DEM'],'上传方式',['新建批次','按编号续传'],'登记预检项','仅在本机显示文件名和大小，不传输文件。'],
3:['原件预检','核查对象',Object.keys(assets),'检查维度',['空间参考','类别与无数据','来源摘要'],'查看档案','读取本地归档清单，新增文件需要后端真实解析。'],
4:['声明统计口径','原始单位',['万人','人','万元','元'],'统计范围',['全区县','市辖区','城区'],'生成声明','统计范围不同时，保留原口径并转人工复核。'],
5:['字段映射建议','原始列',['常住人口（万人）','第二产业增加值（万元）','第三产业增加值（万元）'],'处理方式',['采用映射候选','人工复核','暂不使用'],'记录选择','这里演示表头规则映射，不调用外部 AI。'],
6:['核对冲突样例','冲突类型',['统计范围不一致','计量单位不一致','同年数据来源不同'],'复核决定',['保留两方并待核','采用原件 A','采用原件 B','排除冲突项'],'暂存复核意见','当前归档批次无未解冲突。本页使用独立演示案例，不改变研究数据。'],
7:['快照操作预演','来源版本',['快照 3 · 当前资料'],'目标版本',['快照 2 · 参考边界','快照 1 · 初始库'],'提交演示审批','回滚可能改变可用资料，已有运行仍绑定原快照。预览不切换真实指针。'],
15:['景观格局计算方案','栅格年份',allYears.map(y=>'IO '+y),'邻域方式',['八邻域','四邻域'],'保存景观方案','预览没有加载逐像元分类原件。斑块数、密度和连通性均待实际计算。'],
16:['驱动机制实验','研究方法',['地理探测器','随机森林 + SHAP','XGBoost + SHAP','GWR','GTWR'],'因变量',['年均扩张强度','净变化面积'],'检查输入条件','需统一驱动图层时空口径并验证空间分组。预览不提供拟合结果。'],
18:['规划情景配置','模拟方法',['CA-Markov','FLUS','PLUS'],'假设情景',['自然延续','生态优先','紧凑发展'],'保存假设','仅设计模型输入。缺少约束图层、精度验证和不确定性评估，不生成预测地块。'],
29:['管理审批演示','待审动作',['预演快照回滚','采用映射候选','提交复核决定'],'审批意见',['退回补充证据','批准本次预演','拒绝本次预演'],'记录审批意见','每次只对本次输入生效。此处为浏览器演示记录，不能代替服务器审计。'],
30:['任务编排与续跑','任务类型',['IO 年度分析','单期存量','评价计算'],'演示操作',['模拟暂停','模拟从检查点继续','模拟重新排队'],'演示任务操作','历史运行 #1 已完成 5580 个窗口。演示不会启动 Worker。'],
33:['部署与恢复演练','目标环境',['本机独立目录','私有服务器'],'操作类型',['备份清单','异库恢复演练','上线前检查'],'生成操作清单','不读取密钥、不触发部署或覆盖现有数据库。']}
function workflow(){
 let [h,k,opts,l,opts2,a,n]=configs[fn],s=sim[fn]??={a:0,b:0};let extra=''
 if(fn===2)extra='<input class="entry" type="file" accept=".tif,.tiff,.geojson,.csv,.xlsx" onchange="importFile=this.files[0];previewFile()"><p class="sub" id="picked">'+(importFile?esc(importFile.name):'未选择文件')+'</p>'+(s.b?'<input class="entry" id="resume" placeholder="输入演示续传编号">':'')
 if(fn===4)extra='<label>原表数值<input id="raw" type="number" class="entry" min="0" placeholder="输入非负数"></label>'
 if(fn===5)extra=info('候选字段',['population_resident','secondary','tertiary'][s.a])
 if(fn===6)extra=info('样例 A',['全区县','万人','年鉴初版'][s.a])+info('样例 B',['城区','人','修订版'][s.a])
 if(fn===7)extra=info('目标分类栅格','9 → 0')+info('目标边界',s.b?'1 → 0':'1 → 1')+info('目标统计事实','910 → 0')
 if([15,16,18].includes(fn))extra=(fn===15?dSel():'')+actions(...(fn===15?['NP','PD','AI','CONTAG','DIVISION','LPI']:fn===16?['人口','产业','坡度','夜间灯光','NDVI']:['生态保护红线','永久基本农田','开发边界']).map((x,i)=>'<label class="thin"><input class="factor" type="checkbox" value="'+x+'" '+(i<2?'checked':'')+'> '+x+'</label>'))+(fn===18?'<label>基期 2023 · 目标年<input class="entry" id="target" type="number" min="2024" value="2030"></label>':'')
 if(fn===29)extra=info('演示版本','快照 3')+tip(logbook.length?'最近操作　'+esc(logbook.at(-1)):'暂无本地操作，当前为示例审批。')
 if(fn===30)extra=info('演示检查点',s.a===0?'2,790 / 5,580':s.a===1?'465 / 930':'1 / 3')
 let next={1:20,2:3,3:4,4:5,5:6,6:29,7:29,15:20,16:9,18:9,29:7,30:31,33:31}[fn]
 return '<div class="grid">'+card(h,'<div class="stack"><div class="line">'+k+drop(opts,s.a,'optA')+'</div><div class="line">'+l+drop(opts2,s.b,'optB')+'</div>'+extra+tip(n)+btn(a,'simulate()','check','btn solid')+'<div id="simResult" aria-live="polite">'+(s.result||'')+'</div></div>')+card('操作说明',tag(id(fn)+' · '+B[fn][7])+tip(B[fn][3])+info('用途',B[fn][4])+tip(B[fn][5])+jump(next,'打开'+name(next),'panels-top-left')+(fn===29?'<h3 class="space">本次预演记录</h3>'+logbook.slice(-6).reverse().map(x=>tip(esc(x))).join(''):''))+'</div>'
}
function optA(i){sim[fn].a=i;sim[fn].result='';render()}
function optB(i){sim[fn].b=i;sim[fn].result='';render()}
function previewFile(){$('#picked').textContent=importFile?importFile.name+' · '+importFile.size+' 字节，仅本地':''}
function simulate(){
 let s=sim[fn],c=configs[fn],a=c[2][s.a],b=c[4][s.b],txt=a+' · '+b,summary='已保存在当前页面，未写入正式库。',vals=[...document.querySelectorAll('.factor:checked')].map(x=>x.value)
 if(fn===1){openF(0);return}
 if(fn===29&&s.a===2&&(!sim[6]?.result||!sim[6].b)){ $('#simResult').innerHTML=tip('请先处理待核冲突并暂存决定。')+jump(6,'返回核对');return }
 if(fn===6&&s.b===0){summary='待核冲突，需先确定复核意见。暂不提交复核审批。'}
 if(fn===2){if(!importFile||s.b&&!$('#resume').value.trim()){ $('#simResult').textContent='请补齐文件和所需编号。';return}summary='本地登记 '+importFile.name+' · '+importFile.size+' 字节。仅展示流程，未进行上传或内容预检。'}
 if(fn===3){summary=(s.b===2?assets[a]:a.startsWith('district')?'参考边界 · 近似坐标校正':a.startsWith('DEM')?'地形背景 · 垂直基准未核实':a.startsWith('CQ')?'统计面板 · 456 行':s.b===0?'EPSG:6933 · 30 m 网格':a.startsWith('IO')?'建成类 7 · 云类已剔除':'建成类 50 · 单期存量')}
 if(fn===4){let x=$('#raw').valueAsNumber;if(!Number.isFinite(x)||x<0){$('#simResult').textContent='请输入有效的非负数';return}summary='标准化结果　'+(x*[10000,1,1,.0001][s.a])+(s.a<2?' 人':' 万元')+' · '+b}
 if([15,16,18].includes(fn)){if(!vals.length||fn===18&&(!$('#target').value||!$('#target').validity.valid)){$('#simResult').textContent='请至少勾选一项，目标年份须晚于基期。';return}summary=(fn===15?district().n:fn===18?'目标 '+$('#target').value+' 年':'待补齐并核验驱动变量')+' · '+vals.join('、')+'。未计算模型结果。'}
 if(fn===33)summary=['停服 → 复制 state 与对应提交 → 校验摘要 → 单独保管密钥','创建隔离库 → 恢复副本 → 核对输入摘要 → 验证 97 条评分和 228 条变化','检查 HTTPS、反向代理、主机白名单、备份、权限与任务进程'][s.b]
 logbook.push(how(fn)+' · '+txt);s.result='<div class="box text"><b>'+esc(txt)+'</b><code>'+esc(summary)+'</code></div>';$('#simResult').innerHTML=s.result;if(fn===29)render()
}
function draft(){let n=run,r=archive[n],draftText=runs[n-1]+'（'+periods[n-1]+'）\n\n基于重庆市资料快照 3、运行 #'+n+'，研究样本涉及 '+Object.keys(r.rows).length+' 个区县。'+(n===1?'2021—2022 年 IO 建成分类净增 3548.99 km²，下一年净减 672.25 km²。应回查影像和分类变化。':n===10||n===13?'共同有效范围完整的样本较少，相关系数为 '+(n===10?'0.50':'−0.20')+'，不能向全市外推。':n===2||n===5?'仅用于本年度存量描述，不跨算法版本推断变化。':'本组采用'+(r.params.weight_mode==='entropy'?'熵权':'等权')+' TOPSIS。承载强度和产出表现限于同组比较。')+'\n\n遥感建成类不能替代法定调查地类。';return card('选择运行并审校',actions(runSelect(run,'runPick'),tag('本地模板 · 无外部模型'))+tip('在当前页面按运行暂存修改。刷新前请下载需要保留的草稿。')+'<textarea id="draft" rows="10" class="entry">'+draftText+'</textarea>'+actions(btn('下载当前草稿',"download('报告草稿.txt',$('#draft').value)",'download'),jump(32,'进入评审')))}
function comments(){return card('本地评审记录',actions(runSelect(run,'runPick'),drop(['研究者','指导教师','复核者'],role,'roleTo'))+tip('角色和批注仅供预演，不会发送给其他人。')+'<textarea id="comment" class="entry" rows="3" placeholder="记录该运行需要复核的指标或来源"></textarea>'+btn('新增批注','postComment()','plus','btn solid')+notes.filter(x=>x.n===run).map(x=>'<div class="box space">'+info(x.role,x.done?'已处理':'待复核')+tip(esc(x.msg))+btn(x.done?'重新打开':'标记处理','toggleNote('+notes.indexOf(x)+')')+'</div>').join(''))}
let role=0,notes=[]
function roleTo(i){role=i;render()}
function postComment(){let msg=$('#comment').value.trim();if(msg){notes.push({n:run,msg,role:['研究者','指导教师','复核者'][role],done:false});render()}}
function toggleNote(i){notes[i].done=!notes[i].done;render()}
function health(){return card('浏览器自检',tip('自检只验证当前预览载入的数据。服务器数据库、依赖与后台任务需要在真实环境执行。')+table(['检查项','本地检查结果'],[['功能索引',new Set(sets.flat().filter(x=>x>0&&x<=33)).size+' / 33'],['区县边界',D.length+' / 38'],['归档摘要',Object.values(assets).filter(x=>/^[a-f0-9]{64}$/.test(x)).length+' / 12'],['单期观测',D.flatMap(d=>d.a).length+' / 266'],['运行记录',archive.filter(Boolean).length+' / 13'],['净变化平衡',D.flatMap(d=>d.a.slice(1)).filter(x=>Math.abs(x[2]-x[3]-x[1])<.00001).length+' / 228'],['DEM 加载',heightData?'已加载':'未就绪'],['数据库与 Worker','未连接']])+actions(btn('重新检查','render()','refresh-cw'),jump(33)))}
const edits={}
function subnav(){
 if(!page||page===7||fn===20||fn===21)return ''
 const groups=page===2?[[11,12,13],[14,15,16,17],[18,19]]:page===3?[[8,9,10],[2,3,4,5,6,7]]:[sets[page]]
 const g=groups.findIndex(a=>a.includes(fn)),labels=page===2?['核心分析','空间专题','模拟与预警']:['资料与质量','数据入库']
 return (groups.length>1?'<div class="categories">'+groups.map((a,i)=>jump(a[0],labels[i],'',eq(i,g))).join('')+'</div>':'')+'<div class="tabs">'+groups[g].map((n,i)=>jump(n,(page===3&&g?'0'+(i+1)+'  ':'')+name(n),'',eq(n,fn))).join('')+'</div>'
}
function miniMap(){
 return '<svg class="minimap" viewBox="-12 -12 616 510" aria-label="重庆区县专题图">'+D.map(d=>'<path fill="'+colour(value(d))+'" fill-rule="evenodd" stroke="white" stroke-width="1.8" d="'+d.r.map(r=>'M'+r.join('L')+'Z').join('')+'"><title>'+d.n+' '+fmt(value(d),prec())+'</title></path>').join('')+'<path d="'+district().r.map(r=>'M'+r.join('L')+'Z').join('')+'" fill="none" stroke="#f79131" stroke-width="5"/></svg>'
}
function welcome(){return '<section class="welcome"><div class="heroMap">'+miniMap()+'<h2>重庆市建设用地扩张与集约利用评价</h2></div>'+workflow()+'</section>'}
function studyStrip(){return '<div class="study">'+miniMap()+'<div><small>当前地图　/　运行 #'+activeRun()+'　·　'+year+' 年</small><h2>'+district().n+' · '+metrics[metric]+'　'+fmt(value(district()),prec())+' '+unit()+'</h2><small>'+mode()+'</small></div>'+actions(btn('查看证据','trace()','network'),jump(20,'返回地图','map'))+'</div>'}
function rankFocus(){
 let d=district(),r=d.e[year-2020],delta=r[3]-r[2]
 return '<div class="study compare">'+miniMap()+'<div>'+dSel()+'<p class="sub">从熵权切到等权，'+(delta===0?'名次不变':(delta>0?'下降':'上升')+Math.abs(delta)+' 名')+'</p></div>'+[0,1].map(i=>'<button class="rankCard '+eq(weight,i)+'" onclick="setWeight('+i+')"><small>'+['熵权','等权'][i]+' · #'+((year===2020?3:6)+i)+'</small><strong>第 '+r[2+i]+' 名</strong><span>'+fmt(r[i],4)+' 分</span></button>').join('')+btn('追溯得分','trace()','network')+'</div>'
}
function coverage(){
 let rows=['IO 建成类','ESA 评价','统计面板'].map((t,i)=>'<div class="covrow"><b>'+t+'</b>'+allYears.map(y=>i===1&&![2020,2021].includes(y)||i===2&&y===2023?'<span>—</span>':btn(y+'',i===0?'goMap(0,'+y+')':i===1?'year='+y+';openF(12)':'facts('+y+')','',year===y?'hit':'')).join('')+'</div>').join('')
 return card('资料覆盖与分析入口',tip('点年份查看该期地图、集约评价或统计口径。横线表示没有相应资料或评价结果。')+'<div class="cov">'+rows+'</div>'+actions(jump(10,'质量体检','circle-check'),jump(9,'外部来源')))
}
function facts(y){popup(y+' 年 · 统计口径',info('常住人口','已归档')+info('产业指标',y<2020?'该年缺失':'已归档')+tip('人口覆盖 2011—2022 年，经济指标覆盖 2020—2022 年。归档年份不代表全部区县入评。')+jump(10,'检查样本覆盖'))}
function quickFile(){let d=district();popup(d.n+' · 区县档案',info('区划代码',code)+info(metrics[metric]+' · '+year,fmt(value(d),prec())+' '+unit())+chart(years().map(y=>value(d,y)),years(),330,140)+actions(btn('查证据','trace()','network'),jump(22,'双区县对照'),jump(metric===2?12:11,'研究分析')));$('#modal').classList.add('drawer')}
let requested=new URLSearchParams(location.search)
tilt=requested.has('view')?requested.get('view')==='3d':theme===1
if(requested.has('metric')&&metrics[+requested.get('metric')])metric=+requested.get('metric')
if(allYears.includes(+requested.get('ref')))ref=+requested.get('ref')
if(+requested.get('split')>=5&&+requested.get('split')<=95)split=+requested.get('split')
if(D.some(d=>d.c===requested.get('county')))code=requested.get('county')
if(allYears.includes(+requested.get('year')))year=+requested.get('year')
if(requested.get('weight')==='equal')weight=1
run=archive[+requested.get('run')]?+requested.get('run'):activeRun()
let target=Number(requested.get('page')??(design?20:0))
openF(sets.flat().includes(target)?target:20)
