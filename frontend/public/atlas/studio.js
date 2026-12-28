const sets=[[0],[20,21,22,24],[11,12,13,14,15,16,17,18,19],[8,2,3,4,5,6,7,9,10],[25,23,26,32],[27,28],[31,29,30,33,1],[34]]
titles[2]="研究分析";titles.push('系统管理','功能索引');symbols.push('settings-2','grid-2x2');titles[1]='空间探索';titles[5]='渝见 AI'
let fn=20,wipe=false,ref=2017,split=50,run=3,prior=4,neigh=4,limit=100,kind=0,searchTerm='',topic=0,compareCounty='500116'
const eq=(a,b)=>a===b?'on':'',esc=x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;'),id=n=>'F'+('0'+n).slice(-2),name=n=>atlasBridge.features[n-1]?.[0]||titles[page],summary=n=>atlasBridge.features[n-1][1],jump=(n,t=name(n),icon='',cls='btn')=>btn(t,'openF('+n+')',icon,cls),tip=t=>'<p class="sub space">'+t+'</p>',card=(h,t)=>'<section class="panel"><h2>'+h+'</h2><div class="space">'+t+'</div></section>',tag=t=>'<span class="tag">'+t+'</span>',actions=(...xs)=>'<div class="tools">'+xs.join('')+'</div>',info=(l,v)=>'<div class="line datum"><span>'+l+'</span><b>'+v+'</b></div>',dSel=()=>drop(D.map(d=>d.n),D.indexOf(district()),'pickDistrict'),how=n=>destinations[n]||n===1?'工作区':n===33?'操作指引':[14,15,16,17,18,19,21,22,23,24,26,27,28,31,32].includes(n)?'交互分析':'实证数据'
const bar=(n,v,p)=>'<div class="bar"><div class="line thin"><span>'+n+'</span><b>'+v+'</b></div><div class="track"><i class="'+(String(v).startsWith('-')?'down':'')+'" style="width:'+Math.max(1,p)+'%"></i></div></div>'
let pairedCode=null
let beforeCompare=null,byShift=false
const activeRun=()=>metric===2?(year===2021?6:3)+weight:1
// No simulated writes. All operations leave the immutable dataset before execution.
const destinations = {
 2:'/data', 3:'/data', 4:'/data', 5:'/data', 6:'/data?section=conflicts',
 7:'/data?section=versions',
 29:'/assistant', 30:'/analysis',
}
function openF(n){
 if (!atlasRoot) return
 if(n===1){atlasBridge.account();return}
 if (destinations[n]) {
   atlasBridge.navigate(destinations[n])
   return
 }
 if($('#modal').open)closePop()
 stopAtlas()
 if(wipe&&n!==21&&beforeCompare){
  if(n===20)({metric,year,tilt,zoom,angle,dx,dy}=beforeCompare)
  else tilt=beforeCompare.tilt
  beforeCompare=null
 }
 if(n===23&&prior===run)prior=run===4?3:4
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
function goMap(m,y,c=code,other=null){pairedCode=other;if(c!==code){zoom=1;dx=dy=0}wipe=false;beforeCompare=null;metric=m;year=y;code=c;openF(20)}
function choose(c){pairedCode=null;code=c;stopAtlas();if($('#modal').open)closePop();if(page===1&&geoView){refreshMap()}else goMap(metric,years().includes(year)?year:years().at(-1),c)}
function pickDistrict(i){pairedCode=null;code=D[i].c;render()}
function ask(){nav(5)}
function pickYear(i){year=years()[i];if(wipe){if(ref===year)ref=year===2017?2018:year-1;render();return}refreshMap()}
function refreshMap(){if($('.hoverRead'))$('.hoverRead').hidden=true;run=activeRun();remember();if(!geoView)return;$('.detail').innerHTML=profile();$('.timeline').innerHTML=timeline();$('.legend').innerHTML=legend();$('.maptitle').innerHTML=maptitle();if($('.intel'))$('.intel').innerHTML=intel();geoView.paint()}
function remember(){
 if(!atlasBridge)return
 let q=new URLSearchParams({style:['jade','night','paper'][theme],page:fn,county:code,year,metric,weight:weight?'equal':'entropy',run,view:tilt?'3d':'2d'})
 if(pairedCode&&fn===20)q.set('compare',pairedCode)
 if(wipe){q.set('ref',ref);q.set('split',split)}
 if(fn===15)q.set('period',patternYear)
 if(fn===16){q.set('base',factorYear);q.set('strata',strata)}
 if(fn===17)q.set('k',neigh)
 if(fn===18){q.set('target',horizon);q.set('rate',rate);q.set('allocation',allocation)}
 if(fn===19){q.set('interval',ruleY);q.set('threshold',limit)}
 if(fn===23)q.set('prior',prior)
 atlasBridge.sync(q)
}
function render(){
 clearOverviewChart()
 if([11,12,20,21,22,24].includes(fn)){run=activeRun();prior=metric===2?run+(weight?-1:1):3}

 if(!atlasRoot)return
 remember();geoView?.dispose();geoView=null;$('.atlas-host').className='atlas-host '+'studio '+['jade','night','print'][theme]+(expanded?' focus':'')+(fn===20||fn===21?' spatial':'')
 $('#root').innerHTML=`<div class="wrap">${subnav()}${content()}</div>`
 if(fn===31)void checkServices()
 if(fn===28||fn===32)void loadNote(run)
 if(!fn)startOverviewChart()
 if(fn===27){let el=$('#messages');if(el)el.scrollTop=el.scrollHeight}
 if(fn===20||fn===21){mountMap();$('.atlas').insertAdjacentHTML('beforeend',btn('渝见 AI','quickAsk()','sparkles','orb'))}
 
 if($('#draft')){let q=$('#draft'),k=run;if(edits[k]!=null)q.value=edits[k];q.oninput=()=>{edits[k]=q.value;markEdited(k)}}
 
}
function content(){
 if(fn===1)return ''
 if(!fn)return overview()+card('复核与演示',actions(jump(10),jump(14),jump(19),jump(31)))
 if(fn===34)return directory()
 if(fn===20||fn===21)return studioMap()
 if(fn===22)return dossier()
 if(fn===24)return evidence()
 if(fn===8)return library().replace('<section class="panel">',coverage()+'<section class="panel">')
 if(fn===25)return studyStrip()+reports()
 if(fn===27)return chatRoom()
 if(fn>=11&&fn<=13)return analysis()+(fn===11?expansion():fn===12?actions(jump(23),jump(17),jump(24)):matched())
 return title(name(fn),summary(fn),tag(id(fn)))+({9:providers,10:quality,14:shock,15:patternPanel,16:factorPanel,17:spatialStats,18:scenarioPanel,19:alerts,23:comparison,26:exportsPanel,28:draft,31:health,32:comments,33:recoveryGuide}[fn])()
}
function about(){popup('图集说明',tip('重庆市 38 区县固定快照 3。遥感建成类仅用于研究。使用顶栏切换本机资料库，执行导入、审批与复算。')+btn('影像与开源组件','credits()','book-open'))}
const directoryFilters=['全部','实证数据','交互分析','工作区','操作指引']
function directory(){
 return title('功能索引','F01 — F33　·　按编号、模块、功能或导出格式检索',btn('图集说明','about()','info'))+
   '<div class="tools space">'+seg(directoryFilters,kind,'setKind')+
   '<input type="search" aria-label="搜索功能编号或名称" class="entry finder" placeholder="搜索功能编号或名称" value="'+esc(searchTerm)+'" oninput="searchTerm=this.value;directoryRows()"></div><div id="directory">'+dirRows()+'</div>'
}
function setKind(i){kind=i;render()}
function directoryRows(){$('#directory').innerHTML=dirRows()}
function dirRows(){
 const term=searchTerm.trim().toLowerCase().replace(/^f?(\d{1,2})$/,(_,v)=>'f'+v.padStart(2,'0'))
 let count=0
 const groups=sets.slice(1,7).map((group,i)=>{
   const items=group.filter(n=>(!kind||how(n)===directoryFilters[kind])&&
     [id(n),titles[i+1],name(n),summary(n)].join(' ').toLowerCase().includes(term))
   count+=items.length
   if(!items.length)return ''
   return '<h2 class="space">'+titles[i+1]+'</h2><div class="catalog">'+items.map(n=>
     '<div class="panel"><div class="line"><small>'+id(n)+'</small>'+tag(how(n))+'</div><h3>'+name(n)+
     '</h3><div class="sub">'+summary(n)+'</div><div class="line"><small>'+
     (destinations[n]?'当前资料库':n===1||n===31||n===33?'系统管理':'重庆图集')+'</small>'+
     jump(n,'进入 '+id(n),'chevron-right','thin ink')+'</div></div>').join('')+'</div>'
 }).join('')
 return '<p role="status" class="sub space">'+(count?'匹配 '+count+' / 33 项':'没有匹配功能，请调整筛选。')+'</p>'+groups
}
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
 if(metric===2){
   const area=sum(D.map(d=>d.e[y-2020][6]))
   return '<div class="eyebrow">ESA　/　WorldCover</div><h2>全市评价截面</h2>'+
     info('年份',y)+info('权重',weight?'等权':'熵权')+info('有效样本',D.length+' 个区县')+
     info('建成类面积',fmt(area)+' km²')+info(district().n+' · 面积',fmt(district().e[y-2020][6])+' km²')+
     tip('人口和产业分子按同年匹配，各年独立评价。')+jump(14,'对照 IO 同年分类')
 }
return `<div class="eyebrow">CHONGQING　/　IO</div><h2>全市观测</h2><div><small>${y} 年 · 建成类面积</small><div class="big">${fmt(total(y,0))}<small>km²</small></div></div>${chart(all,allYears,280,126,y)}<div class="sectionTitle">相邻净变化 · km²</div><div>${changes.map((v,i)=>bar((2018+i)+' 年',(v>0?'+':'')+fmt(v),Math.abs(v)/36)).join('')}</div>${jump(19,'阈值预警','scan')}${jump(14,'查看分类突变','waypoints')}`}
function profile(){
 let partner=D.find(t=>fn===20&&t.c===pairedCode),d=district(),arr=sorted(),val=value(d),peaks=arr.slice(0,5),rank=arr.indexOf(d)+1,ev=metric===2,idx=year-2017
 return `<div class="panel lead"><div class="line countyHead"><button onclick="search()">${ic('map-pin',19)}<h2>${d.n}</h2>${ic('chevron-down',16)}</button>${tag('全市第 '+rank+' 名')}</div>
 ${partner?info(partner.n,fmt(value(partner),prec())+' '+unit())+info('两地相差',fmt(Math.abs(val-value(partner)),prec())+' '+unit()):''}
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

function expansion(){let d=district(),t=stats[code+'-'+year],f=flows[code+'-'+year]||[];return '<div class="grid space">'+card('分类转移 · '+d.n,dSel()+table(['前期','后期','km²'],f.sort((a,b)=>b[2]-a[2]).map(([x,y,z])=>[x,y,fmt(z,4)])))+card('扩张特征',info('年均增长率',t[0]?fmt(+t[0])+'%':'—')+info('重心位移',t[1]?fmt(+t[1])+' m':'—')+info('方向角',t[2]?fmt(+t[2])+'°':'—')+info('邻接 / 非邻接像元',t[3]+' / '+t[4])+info('邻接未知',t[5])+tip('区间变化仅使用两期共同有效像元。')+btn('查看净变化地图','goMap(1,year)','map'))+'</div>'}
function matched(){return '<div class="grid space">'+[10,13].map(n=>card('运行 #'+n+' · 匹配样本',table(['区县','强度 %','得分'],Object.entries(archive[n].rows).map(([c,v])=>{let t=Object.values(v)[0];return [D.find(x=>x.c===c).n,fmt(t.association_intensity_pct[0],4),fmt(t.association_topsis_score[0],4)]})))).join('')+'</div>'}
function quality(){return '<div class="tiles">'+tile('单期面积记录',266,'条','38 区县 × 7 年')+tile('相邻区间',228,'条','38 区县 × 6 组')+tile('2020 年 IO 完整覆盖',7,'/ 38','严格单期入评')+tile('2022 年 IO 完整覆盖',14,'/ 38','严格单期入评')+'</div>'+card('IO 单期有效覆盖率',tip('绿色为完整覆盖。点击任一值，切换到对应年度的区县地图。')+table(['区县',...allYears],D.map(d=>[d.n,...d.a.map((x,i)=>btn(x[5]===1?'完整':(100*x[5]).toFixed(4)+'%',"goMap(0,"+(2017+i)+",'"+d.c+"')",'',x[5]===1?'ink':'warm'))])))}
function providers(){return card('公开数据目录',tip('按用途查找资料。外部平台的版本、许可、坐标和分辨率需在下载前核对。')+actions(seg(['全部','分类','地形','统计','界线'],topic,'setTopic'))+table(['数据集','用途','现状','来源'],[['IO Annual LULC','分类','2017—2023','https://planetarycomputer.microsoft.com/dataset/io-lulc-annual-v02'],['ESA WorldCover','分类','2020 / 2021','https://esa-worldcover.org/en/data-access'],['CLCD','分类','待补齐','https://zenodo.org/records/8176941'],['UC Davis','地形','仅供相对起伏展示','https://geodata.ucdavis.edu/geodata/elv/'],['重庆统计年鉴','统计','人口与经济','https://tjj.cq.gov.cn/'],['DataV 重庆','界线','近似校正研究界线','https://geo.datav.aliyun.com/areas_v3/bound/500000_full.json']].filter(r=>!topic||r[1]===['','分类','地形','统计','界线'][topic]).map(([n,t,u,v])=>[n,t,u,'<a class="ink" target="_blank" rel="noopener" href="'+v+'">打开来源</a>'])))}
function setTopic(i){topic=i;render()}
function shock(){let d=district(),ix=kindYear-2020;return '<div class="grid">'+card('年度净变化 · IO',changes.map((v,i)=>bar(2017+i+' — '+(2018+i),fmt(v)+' km²',Math.abs(v)/36)).join('')+jump(19,'筛查区县','scan'))+card('同年两源对照',actions(dSel(),drop(['2020','2021'],ix,'sourceYear'))+info('全市 IO / WorldCover',fmt(all[ix+3]/sum(D.map(v=>v.e[ix][6])))+' 倍')+info(d.n+' · IO',fmt(d.a[ix+3][0])+' km²')+info('WorldCover',fmt(d.e[ix][6])+' km²')+info(d.n+' · 面积比',fmt(d.a[ix+3][0]/d.e[ix][6])+' 倍')+tip('分类口径和有效覆盖不同。两产品相减不能表示跨期扩张。CLCD 暂无同口径完整序列。')+jump(21,'打开 IO 双期卷帘'))+'</div>'}
let kindYear=2020,ruleY=2022
function sourceYear(i){kindYear=2020+i;render()}
function spatialStats(){let i=[4,6,8].indexOf(neigh);return actions(seg(['4 近邻','6 近邻','8 近邻'],i,'setK'),tag('ESA 2020 · 9999 次置换'))+'<div class="tiles space">'+tile('全局 Moran’s I',[.0746,.0603,.0288][i],'','质心近邻')+tile('双侧置换 p',[.0037,.0013,.0179][i],'','种子 20261217')+tile('通过校正',moran.filter(x=>+x['q'+neigh]<.05).length,'个','局部 BH q < 0.05')+tile('区县样本',38,'个','空间相关不代表因果')+'</div>'+card('局部统计量 · 已有脚本结果',table(['区县','局部 I','置换 p','BH q','局部关联'],moran.slice().sort((a,b)=>a['q'+neigh]-b['q'+neigh]).map(x=>[x.name,...['I','p','q'].map(k=>fmt(+x[k+neigh],4)),+x['q'+neigh]<.05?(x['I'+neigh]>0?'正向':'负向'):'未通过校正'])))}
function setK(i){neigh=[4,6,8][i];render()}
function alerts(){return card('分类突变筛查',actions(drop(allYears.slice(1).map(y=>y+' 年'),ruleY-2018,'setRuleY'),'<label class="flex">净变化绝对值 ≥ <input type="range" min="0" max="250" step="5" value="'+limit+'" oninput="limit=+this.value;updateAlerts()"><b id="threshold">'+limit+'</b> km²</label>')+tip('只对历史数据试算。阈值可调整，不发送通知，也不判断违法用地。')+'<div id="warnings">'+alertRows()+'</div>')}
function alertRows(){let a=D.filter(d=>Math.abs(d.a[ruleY-2017][1])>=limit).sort((a,b)=>Math.abs(b.a[ruleY-2017][1])-Math.abs(a.a[ruleY-2017][1]));return tag(a.length+' 个区县达到阈值')+table(['区县','净变化 km²','方向','定位'],a.map(d=>[d.n,fmt(d.a[ruleY-2017][1]),d.a[ruleY-2017][1]>0?'净增加':'净减少',btn('地图',"goMap(1,"+ruleY+",'"+d.c+"')",'map','ink')]))}
function updateAlerts(){remember();$('#threshold').textContent=limit;$('#warnings').innerHTML=alertRows()}
function setRuleY(i){ruleY=i+2018;render()}
const runSelect=(n,f)=>drop(runs.map((x,i)=>'#'+(i+1)+' '+x+' '+periods[i]),n-1,f)
function runPick(i){run=i+1;render()}
function priorPick(i){prior=i+1;render()}
function comparison(){let a=archive[run],b=archive[prior],keys=Object.keys(a.rows).filter(c=>b.rows[c]),allow=a.params.area_run_id&&a.params.area_run_id===b.params.area_run_id&&a.params.years[0]===b.params.years[0];return card('运行条件与样本',actions(runSelect(run,'runPick'),'<b>与</b>',runSelect(prior,'priorPick'))+table(['字段','#'+run,'#'+prior],[['快照','3','3'],['年份',periods[run-1],periods[prior-1]],['样本',Object.keys(a.rows).length,Object.keys(b.rows).length],['面积运行',a.params.area_run_id||'—',b.params.area_run_id||'—'],['权重',a.params.weight_mode||'—',b.params.weight_mode||'—']])+tip('共同样本 '+keys.length+' 个。预览仅载入快照 3，其他版本的变更请在快照管理中预演。')+(allow?table(['区县','左侧名次','右侧名次','相差名次'],keys.map(c=>{let x=Object.values(a.rows[c])[0].topsis_rank[0],y=Object.values(b.rows[c])[0].topsis_rank[0];return [D.find(d=>d.c===c).n,x,y,Math.abs(x-y)]}).sort((a,b)=>b[3]-a[3])):tip('仅在同年、同面积运行的评价之间比较名次。可选择 #3 和 #4。'))+jump(7))}
function report(i){run=i+1;let a=archive[run];popup('#'+run+'　'+runs[i],info('快照','3')+info('研究期',periods[i])+info('区县数',Object.keys(a.rows).length)+tip('固定输入与参数')+'<pre>'+esc(JSON.stringify(a.params,null,2))+'</pre>'+actions(jump(26,'导出结果','download'),jump(23,'运行对比'),jump(28,'撰写草稿')))}
function exportsPanel(){return card('导出归档结果',actions(runSelect(run,'runPick'),tag(Object.keys(archive[run].rows).length+' 个区县'))+tip('核验包内含当前运行的结果、参数、证据键和快照 3 的原件摘要清单。不包含源栅格及本机数据库。')+actions(btn('结果 CSV','resultCSV()','table-2'),btn('区县 GeoJSON','geoJSON()','map'),btn('核验包 ZIP','makeZip()','download','btn solid'))+'<p id="exportstate" role="status" class="sub space"></p>')+card('专题图',tip('输出当前地图指标的平面分级设色图，带年份、来源、图例和研究用途说明。')+actions(tag('地图 #'+activeRun()+' · '+year+' · '+mode()+' · '+metrics[metric]),run===activeRun()?btn('下载 SVG','mapSVG()','download'):btn('切回地图运行 #'+activeRun(),'run=activeRun();render()'),jump(20,'更改专题'))+(run!==activeRun()?tip('所选归档与地图运行不同，已暂停专题图导出。'):''))}
function rowsOut(){let a=[['区县码','区县','年份','指标','数值','证据键']];for(let [c,ys]of Object.entries(archive[run].rows))for(let [y,vs]of Object.entries(ys))for(let [m,[v,k]]of Object.entries(vs))a.push([c,D.find(d=>d.c===c).n,y,m,v,k]);return a}
function resultCSV(){csv('运行'+run,rowsOut())}
function geoJSON(){
 const features=D.filter(d=>archive[run].rows[d.c]).map(d=>{
   const coordinates=d.r.map((ring,index)=>{
     const points=ring.map(([x,y])=>[105.28333333+x/120,32.20833333-y/120])
     const area=points.slice(1).reduce((a,[x,y],i)=>a+points[i][0]*y-x*points[i][1],0)
     return (area>0)===(index===0)?points:points.reverse()
   })
   return {type:'Feature',properties:{name:d.n,code:d.c,run,snapshot:3,results:archive[run].rows[d.c]},
     geometry:{type:'Polygon',coordinates}}
 })
 download('运行'+run+'.geojson',JSON.stringify({type:'FeatureCollection',features}))
}
async function makeZip(){
 const n=run,state=$('#exportstate')
 if(!state||state.getAttribute('aria-busy')==='true')return
 state.setAttribute('aria-busy','true')
 state.textContent='正在打包运行 #'+n+'…'
 try{
   const files={
     'results.csv':'\ufeff'+rowsOut().map(x=>x.join(',')).join('\r\n'),
     'parameters.json':JSON.stringify(archive[n].params,null,2),
     'assets.json':JSON.stringify(assets,null,2),
     'readme.txt':'重庆市资料快照 3 · 运行 '+n+' · 结果核验包。未附栅格原件。'
   }
   const writer=new zip.ZipWriter(new zip.BlobWriter('application/zip'),{useWebWorkers:false,level:0})
   for(const [filename,body] of Object.entries(files)){
     await writer.add(filename,new zip.TextReader(body),{level:0})
   }
   const blob=await writer.close()
   if(!state.isConnected)return
   saveBlob('快照3_运行'+n+'.zip',blob)
   state.textContent='已生成运行 #'+n+' 的核验包。'
 }catch{
   state.textContent='核验包生成失败，请重试或单独导出结果。'
 }finally{state.removeAttribute('aria-busy')}
}
function mapSVG(){let y=years().includes(year)?year:years().at(-1);download('重庆市'+metrics[metric]+y+'.svg',`<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="880" viewBox="0 0 1000 880"><rect width="100%" height="100%" fill="white"/><text x="44" y="52" font-size="26">重庆市 · ${metrics[metric]}（${unit()}）　${y} 年</text><text x="44" y="83" font-size="16">${mode()}</text><g transform="translate(135 105) scale(1.2 1.37)">${D.map(d=>'<path d="'+d.r.map(r=>'M'+r.join('L')+'Z').join('')+'" fill="'+colour(value(d,y))+'" fill-rule="evenodd" stroke="white"/>').join('')}</g>${pal().map((x,i)=>'<rect x="'+(45+i*128)+'" y="790" width="128" height="12" fill="'+x+'"/><text x="'+(45+i*128)+'" y="825">'+(i?'≥ '+breaks()[i-1]:'＜ '+breaks()[0])+'</text>').join('')}<text x="45" y="860">DataV 近似校正界线 · 仅作区县研究 · 遥感建成类不等于法定建设用地</text></svg>`)}
// Derived from the fixed atlas only. Never write scenario output into observations.
let patternYear=2023, factorYear=2020, strata=4, horizon=2030, rate=1, allocation=0

function patternRows(d){
 return allYears.slice(1).map(y=>{
   const [adjacent,isolated,unknown]=stats[d.c+'-'+y].slice(3).map(Number)
   const known=adjacent+isolated
   const gains=(flows[d.c+'-'+y]||[]).filter(row=>row[1]==='建成区域'&&row[2]>0)
   const totalGain=sum(gains.map(row=>row[2]))
   const diversity=totalGain?sum(gains.map(row=>{
     const p=row[2]/totalGain
     return -p*Math.log(p)
   })):null
   return [d.c,d.n,y,adjacent,isolated,unknown,known?100*adjacent/known:null,diversity]
 })
}
function patternPanel(){
 const rows=patternRows(district())
 const now=rows[patternYear-2018]
 const gains=(flows[code+'-'+patternYear]||[]).filter(r=>r[1]==='建成区域'&&r[2]>0).sort((a,b)=>b[2]-a[2])
 const area=sum(gains.map(row=>row[2]))
 return actions(dSel(),drop(allYears.slice(1).map(y=>(y-1)+' — '+y),patternYear-2018,'patternPeriod'),
   btn('导出格局 CSV','exportPatterns()','download'),btn('转入地图','goMap(3,patternYear)','map'))+
   '<div class="grid space">'+card('新增像元的邻接结构',info('邻接占比',now[6]==null?'—':fmt(now[6])+'%')+
     info('邻接 / 非邻接',now[3]+' / '+now[4])+info('未知',now[5])+
     tip('以四邻域判断与原有建成类的邻接关系。未知像元不计入比例。'))+
   card('转入来源的多样性',info('Shannon 指数 H',fmt(now[7],4))+
     gains.map(([label,,v])=>bar(label,fmt(v)+' km²',100*v/area)).join('')+
     tip('H = −Σ p ln p，p 为各来源在转入面积中的份额。此处只描述转入构成，斑块数和破碎度需要原始栅格。'))+'</div>'+
   card('历年变化 · '+district().n,table(['期末年','邻接','非邻接','未知','邻接 %','来源 H'],
     rows.map(r=>[...r.slice(2,6),fmt(r[6]),fmt(r[7],4)])))
}
function patternPeriod(i){patternYear=2018+i;render()}
function exportPatterns(){
 csv('新增格局_2018-2023',[['区县码','区县','期末年','邻接','非邻接','未知','邻接占比%','转入来源H'],...D.flatMap(patternRows)])
}

const drivers=['常住人口承载强度','地均第二产业增加值','地均第三产业增加值']
function dispersion(values){
 const mean=sum(values)/values.length
 return sum(values.map(value=>(value-mean)**2))
}
function factorResult(k){
 // Base-year ESA intensities vs the following IO interval. Equal values stay together.
 const sample=D.map(d=>[d.e[factorYear-2020][7+k],d.a[factorYear+1-2017][4],d.n])
   .filter(([x,y])=>Number.isFinite(x)&&Number.isFinite(y)).sort((a,b)=>a[0]-b[0])
 const cuts=Array.from({length:strata-1},(_,i)=>sample[Math.ceil((i+1)*sample.length/strata)-1]?.[0])
 const groups=Array.from({length:strata},()=>[])
 for(const row of sample)groups[cuts.filter(c=>row[0]>c).length].push(row)
 const ss=rows=>dispersion(rows.map(r=>r[1]))
 const total=ss(sample)
 const filled=groups.filter(g=>g.length)
 return {q:total?1-sum(filled.map(ss))/total:null,groups:filled,n:sample.length}
}
// Predict each held-out county with parameters fitted solely on the remaining sample.
function validationErrors(result){
 const sample=result.groups.flat().sort((a,b)=>a[0]-b[0])
 const mean=values=>sum(values)/values.length
 if(sample.length<3)return [null,null,null]
 const errors=sample.map(([x,y],i)=>{
   const train=sample.filter((_,j)=>j!==i)
   const ys=train.map(row=>row[1])
   const mx=mean(train.map(row=>row[0])),my=mean(ys)
   const variance=dispersion(train.map(row=>row[0]))
   const slope=variance?sum(train.map(([a,b])=>(a-mx)*(b-my)))/variance:0
   let loss=dispersion(ys),prediction=my
   for(let j=5;j<=train.length-5;j++){
     const lo=train[j-1][0],hi=train[j][0]
     if(lo===hi)continue
     const a=ys.slice(0,j),b=ys.slice(j)
     const trial=dispersion(a)+dispersion(b)
     if(trial<loss){loss=trial;prediction=mean(x<=(lo+hi)/2?a:b)}
   }
   return [my,my+slope*(x-mx),prediction].map(v=>Math.abs(v-y))
 })
 return [0,1,2].map(i=>mean(errors.map(row=>row[i])))
}
function validationTable(results){
 const rows=results.map((r,i)=>[drivers[i],r.n,...validationErrors(r)])
 return card('留一区县交叉验证',table(['基期因子','样本','均值基准','一元线性回归','单层回归树'],
   rows.map(r=>[r[0],r[1],...r.slice(2).map(v=>fmt(v,4))]))+
   tip('表内为预测扩张强度的平均绝对误差（百分点），越小越好。每次留出一个区县，其余区县用于拟合。树按训练集平方误差选切点，每侧至少五县。这里比较同年区县间的预测表现，不代表跨年预测能力。')+
   btn('导出模型误差',"exportValidation()",'download'))
}
function exportValidation(){
 csv('模型验证_'+factorYear,[['基期','因子','样本量','基准_MAE','线性_MAE','回归树_MAE'],
   ...drivers.map((name,i)=>{const result=factorResult(i);return [factorYear,name,result.n,...validationErrors(result)]})])
}
function factorPanel(){
 const results=drivers.map((_,i)=>factorResult(i))
 return actions(seg(['2020 → 2021','2021 → 2022'],factorYear-2020,'basePeriod'),
   seg(['3 层','4 层','5 层'],strata-3,'setStrata'),btn('导出分层 CSV','exportGroups()','download'),
   btn('期末净变化','goMap(1,factorYear+1)','map'))+
   card('区县扩张强度的分层差异',results.map((r,i)=>bar(drivers[i],'q = '+fmt(r.q,4),100*r.q)).join('')+
     tip('按基期 ESA 建成类承载或产出强度分位分层，同值同层。以随后一年的 IO 扩张强度为因变量，q = 1 − 层内离差平方和 / 总离差平方和。跨源探索只描述组间差异，未经显著性检验，不能解释为因果。'))+
   validationTable(results)+
   card('分层明细',table(['因子','层次（低到高）','区县数','平均扩张强度 %','区县'],
     results.flatMap((r,i)=>r.groups.map((g,j)=>[drivers[i],j+1,g.length,fmt(sum(g.map(row=>row[1]))/g.length,4),g.map(row=>row[2]).join('、')]))))
}
function basePeriod(i){factorYear=2020+i;render()}
function setStrata(i){strata=i+3;render()}
function exportGroups(){
 csv('因子分层_'+factorYear,[['基期','因子','q','层次','区县','基期因子值','随后一年扩张强度%'],
   ...drivers.flatMap((title,i)=>{
     const result=factorResult(i)
     return result.groups.flatMap((group,j)=>group.map(([x,y,n])=>[factorYear,title,result.q,j+1,n,x,y]))
   })])
}

function projectedArea(d,pct,y){
 const bound=archive[1].rows[d.c][2023].county_area_km2[0]
 return Math.min(bound,d.a[6][0]*(1+pct/100)**(y-2023))
}
function distributedAreas(pct,y){
 const baseline=D.map(d=>d.a[6][0])
 const uniform=D.map(d=>projectedArea(d,pct,y))
 if(!allocation||pct<=0)return uniform
 const area=baseline.slice()
 const bounds=D.map(d=>archive[1].rows[d.c][2023].county_area_km2[0])
 // Hold total city demand constant, reallocate only the increment under district caps.
 const scores=D.map((d,i)=>{
   const [adj,other]=stats[d.c+'-2023'].slice(3,5).map(Number)
   return baseline[i]*(1+(adj+other?adj/(adj+other):0))
 })
 let remaining=sum(uniform)-sum(area)
 for(let pass=0;pass<D.length&&remaining>1e-8;pass++){
   const weights=scores.map((v,i)=>bounds[i]-area[i]>1e-10?v:0)
   const denominator=sum(weights)
   if(!denominator)break
   const demand=remaining
   weights.forEach((w,i)=>{
     const add=Math.max(0,Math.min(bounds[i]-area[i],demand*w/denominator))
     area[i]+=add;remaining-=add
   })
 }
 return area
}
function scenarioRows(){
 const paths=[rate-1,rate,rate+1].map(pct=>distributedAreas(pct,horizon))
 return D.map((d,i)=>[d.c,d.n,d.a[6][0],...paths.map(path=>path[i])])
}
function setAllocation(i){allocation=i;render()}
function scenarioMap(rows){
 const delta=rows.map(row=>row[4]-row[2])
 const bound=Math.max(...delta.map(Math.abs))
 const fill=value=>!value?'#99a9bd':value>0?'hsl(172 68% '+(76-46*value/bound)+'%)':'hsl(22 85% '+(79-43*Math.abs(value)/bound)+'%)'
 const shapes=D.map((d,i)=>'<path d="'+d.r.map(r=>'M'+r.join('L')+'Z').join('')+'" fill="'+fill(delta[i])+'" fill-rule="evenodd" stroke="white" stroke-width=".9"><title>'+d.n+' · '+fmt(delta[i])+' km²</title></path>').join('')
 return card(horizon+' 年 · 中方案相对 2023 年的面积变化',
   '<div class="grid"><svg viewBox="-12 -12 616 510" style="width:100%;max-height:350px" role="img" aria-label="区县情景变化分布">'+shapes+'</svg><div>'+
   tip('绿色表示增加，橙色表示减少，灰色表示持平。颜色越深表示绝对变化越大，指向区县可读数。')+
   info(district().n+' · 变化量',fmt(delta[D.indexOf(district())])+' km²')+
   tip('邻接优先按基期面积 ×（1 + 2023 年新增像元邻接占比）分配正增量，达到区县上限后转配。全市总量与同速方案一致，收缩时保持同速。结果为区县假设值，未模拟地块选址。')+'</div></div>')
}
function scenarioPanel(){
 const rows=scenarioRows()
 const years=Array.from({length:horizon-2022},(_,i)=>2023+i)
 const paths=[rate-1,rate,rate+1]
 const headings=['区县','2023 遥感分类',...paths.map(r=>fmt(r,1)+'% / 年')]
 return actions(seg(['同速变化','邻接优先'],allocation,'setAllocation'),dSel(),drop([2025,2030,2035,2040].map(y=>'目标年 '+y),[2025,2030,2035,2040].indexOf(horizon),'setHorizon'),
   drop(Array.from({length:17},(_,i)=>'中方案 '+fmt(i/2-3,1)+'% / 年'),(rate+3)*2,'setRate'),
   btn('导出情景 CSV','exportScenario()','download'))+
   '<div class="grid space">'+card(district().n+' · 中方案（km²）',
     chart(years.map(y=>distributedAreas(rate,y)[D.indexOf(district())]),years.map(y=>y===2023||y===horizon||y%5===0?y:''),510,190,horizon))+
   card(horizon+' 年 · 全市假设值',paths.map((r,i)=>info('年变化率 '+fmt(r,1)+'%',fmt(sum(rows.map(row=>row[i+3])))+' km²')).join('')+
     tip('按 2023 年 IO 建成类面积复利推演，单区县上限为其参考边界面积。高低方案上下浮动 1 个百分点。未引入规划约束，仅用于参数敏感性实验。'))+'</div>'+
   scenarioMap(rows)+
   card('区县情景对照 · km²',table(headings,rows.map(row=>[row[1],...row.slice(2).map(v=>fmt(v))])))
}
function setHorizon(i){horizon=[2025,2030,2035,2040][i];render()}
function setRate(i){rate=i/2-3;render()}
function exportScenario(){
 csv('情景假设_'+(allocation?'邻接优先_':'同速_')+horizon,[['区县码','区县','2023分类_km2',...[rate-1,rate,rate+1].map(r=>horizon+'年_年变化率'+r+'%_km2')],...scenarioRows()])
}
function draft(){let n=run,r=archive[n],draftText=runs[n-1]+'（'+periods[n-1]+'）\n\n基于重庆市资料快照 3、运行 #'+n+'，研究样本涉及 '+Object.keys(r.rows).length+' 个区县。'+(n===1?'2021—2022 年 IO 建成分类净增 3548.99 km²，下一年净减 672.25 km²。应回查影像和分类变化。':n===10||n===13?'共同有效范围完整的样本较少，相关系数为 '+(n===10?'0.50':'−0.20')+'，不能向全市外推。':n===2||n===5?'仅用于本年度存量描述，不跨算法版本推断变化。':'本组采用'+(r.params.weight_mode==='entropy'?'熵权':'等权')+' TOPSIS。承载强度和产出表现限于同组比较。')+'\n\n遥感建成类不能替代法定调查地类。';return card('选择运行并审校',actions(runSelect(run,'runPick'),tag('本地模板 · 无外部模型'))+noteActions(run)+'<textarea id="draft" maxlength="40000" rows="10" class="entry">'+draftText+'</textarea>'+actions(btn('下载当前草稿',"download('报告草稿.txt',$('#draft').value)",'download'),jump(32,'进入评审')))}
function comments(){return card('本地评审记录',actions(runSelect(run,'runPick'),drop(['研究者','指导教师','复核者'],role,'roleTo'))+noteActions(run)+'<textarea id="comment" maxlength="2000" class="entry" rows="3" placeholder="记录该运行需要复核的指标或来源"></textarea>'+actions(btn('新增批注','postComment()','plus','btn solid'),btn('下载评审记录','saveReview()','download'))+notes.filter(x=>x.n===run).map(x=>'<div class="box space">'+info(x.role,x.done?'已处理':'待复核')+tip(esc(x.msg))+btn(x.done?'重新打开':'标记处理','toggleNote('+notes.indexOf(x)+')')+'</div>').join(''))}
let role=0,notes=[]
const notebooks=new Map()
function noteActions(n){
 const item=notebooks.get(n)
 if(!item?.ready)return '<p role="status" id="noteMessage">'+(item?.error?'读取失败，请重试。'+btn('重试读取','loadNote(run)'):'正在读取个人记录…')+'</p>'
 return actions(btn('保存到我的账户','persistNote(run)','','btn solid'),
   '<span role="status" id="noteMessage">'+esc(item.message)+'</span>')+
   tip('按当前账户与归档运行保存草稿和批注。角色只用于标注，请在离开前保存。')
}
function markEdited(n){
 const item=notebooks.get(n)
 if(!item)return
 item.changed++
 item.message='有未保存修改'
 if(run===n&&$('#noteMessage'))$('#noteMessage').textContent=item.message
}
async function loadNote(n){
 if(notebooks.has(n)&&!notebooks.get(n).error)return
 const item={changed:0,ready:false,message:'尚未保存'}
 notebooks.set(n,item)
 const visible=()=>notebooks.get(n)===item&&atlasRoot&&run===n&&[28,32].includes(fn)
 if(visible())$('#root').querySelectorAll('#draft,#comment,button[onclick="postComment()"]').forEach(el=>el.disabled=true)
 try{
   const data=await atlasBridge.note(n)
   if(notebooks.get(n)!==item)return
   item.ready=true
   item.revision=data.revision
   item.message=data.revision?'已载入版本 '+data.revision:'尚未保存'
   if(data.draft)edits[n]=data.draft
   if(item.append){edits[n]=(edits[n]??item.base)+item.append;markEdited(n)}
   notes.push(...data.comments.map(c=>({...c,n})))
   if(visible())render()
 }catch{
   item.error=true
   if(visible())$('#noteMessage').outerHTML=noteActions(n)
 }
}
async function persistNote(n){
 const item=notebooks.get(n)
 if(!item?.ready||item.busy)return
 const changed=item.changed
 item.busy=true
 const show=msg=>{
   item.message=msg
   if(notebooks.get(n)===item&&run===n&&$('#noteMessage'))$('#noteMessage').textContent=msg
 }
 show('正在保存…')
 try{
   const data=await atlasBridge.note(n,{revision:item.revision,draft:edits[n]??(fn===28?$('#draft').value:''),
     comments:notes.filter(c=>c.n===n).map(({role,msg,done})=>({role,msg,done}))})
   item.revision=data.revision
   show(changed===item.changed?'已保存版本 '+data.revision:'有未保存修改')
 }catch(e){show(e.status===409?'版本冲突，请下载本页内容并刷新核对。':'保存失败，请检查登录和内容长度后重试。')}
 finally{item.busy=false}
}
function roleTo(i){role=i;render()}
function postComment(){let msg=$('#comment').value.trim();if(msg){notes.push({n:run,msg,role:['研究者','指导教师','复核者'][role],done:false});markEdited(run);render()}}
function saveReview(){
 const review=notes.filter(x=>x.n===run).map(({role,msg,done})=>({role,msg,done}))
 if(!review.length){popup('暂无评审记录',tip('请先为该运行新增批注。'));return}
 download('运行'+run+'_评审.json',JSON.stringify({snapshot:3,run,title:runs[run-1],review},null,2))
}
function toggleNote(i){notes[i].done=!notes[i].done;markEdited(run);render()}
function health(){
 return card('当前服务','<div id="services" role="status">正在查询服务状态…</div>'+
   actions(btn('重新检查','render()','refresh-cw'),jump(1,'账户与会话'),'<a class="btn" href="/admin/auth/user/" target="_blank" rel="noopener">账户管理 ↗</a>','<a class="btn" href="/admin/yujian/" target="_blank" rel="noopener">渝见 AI 模型设置 ↗</a>','<a class="btn" href="/admin/jobs/job/" target="_blank" rel="noopener">任务列表 ↗</a>')+
   tip('模型设置与全局任务列表仅限超级管理员。账户管理需要管理员权限。后台任务显示最近的工作进程心跳。'))+
   card('归档图集自检',table(['检查项','本地检查结果'],[['功能索引',new Set(sets.flat().filter(x=>x>0&&x<=33)).size+' / 33'],['区县边界',D.length+' / 38'],['归档摘要',Object.values(assets).filter(x=>/^[a-f0-9]{64}$/.test(x)).length+' / 12'],['单期观测',D.flatMap(d=>d.a).length+' / 266'],['运行记录',archive.filter(Boolean).length+' / 13'],['净变化平衡',D.flatMap(d=>d.a.slice(1)).filter(x=>Math.abs(x[2]-x[3]-x[1])<.00001).length+' / 228'],['DEM 加载',heightData?'已加载':'未就绪']])+actions(jump(33)))
}
const edits={}
function subnav(){
 if(!page||page===7||fn===20||fn===21)return ''
 const primary={
   2:[11,12,17,19],
   3:[8,9,10],
   6:[31,29,30,33]
 }
 const labels={8:'归档目录',9:'数据来源',10:'质量体检',26:'结果导出',27:'归档问答'}
 const tabs=(primary[page]||sets[page]).map(n=>
   '<button aria-pressed="'+(n===fn)+'" class="'+eq(n,fn)+'" onclick="openF('+n+')">'+(labels[n]||name(n))+'</button>')
 if(page===2){
   const extra=[13,14,15,16,18]
   tabs.push('<label class="field"><select aria-label="更多研究专题" onchange="if(this.value)openF(Number(this.value))">'+
     '<option value="">更多研究专题</option>'+extra.map(n=>'<option value="'+n+'" '+(n===fn?'selected':'')+'>'+name(n)+'</option>').join('')+'</select>'+ic('chevron-down',15)+'</label>')
 }
 return '<div class="tabs" role="group" aria-label="'+titles[page]+'功能">'+tabs.join('')+'</div>'+
   (page===3?'<div class="import-links"><strong>当前资料库</strong>'+
     jump(2,'上传与预检','plus')+jump(6,'冲突核对')+jump(7,'快照管理')+'</div>':'')
}
function miniMap(){
 return '<svg class="minimap" viewBox="-12 -12 616 510" aria-label="重庆区县专题图">'+D.map(d=>'<path fill="'+colour(value(d))+'" fill-rule="evenodd" stroke="white" stroke-width="1.8" d="'+d.r.map(r=>'M'+r.join('L')+'Z').join('')+'"><title>'+d.n+' '+fmt(value(d),prec())+'</title></path>').join('')+'<path d="'+district().r.map(r=>'M'+r.join('L')+'Z').join('')+'" fill="none" stroke="#f79131" stroke-width="5"/></svg>'
}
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

// One renderer per browser session. Its host, navigation and lifecycle belong to Vue.
window.landAtlas = {
 mount(root, bridge) {
   atlasRoot=root
   atlasBridge=bridge
   $('#modal').onclose=event=>{
     event.currentTarget.classList.remove('drawer','chatDrawer')
     if(page===1&&$('.timeline'))$('.timeline').innerHTML=timeline()
   }
   document.addEventListener('keydown',atlasEscape)
 },
 show(query, palette) {
   stopAtlas()
   const q=new URLSearchParams(query)
   theme=palette
   code=D.some(d=>d.c===q.get('county'))?q.get('county'):'500101'
   pairedCode=D.some(d=>d.c===q.get('compare')&&d.c!==code)?q.get('compare'):null
   metric=metrics[Number(q.get('metric'))]?Number(q.get('metric')):0
   weight=q.get('weight')==='equal'?1:0
   year=allYears.includes(Number(q.get('year')))?Number(q.get('year')):metric===2?2020:2023
   tilt=q.has('view')?q.get('view')==='3d':true
   ref=allYears.includes(Number(q.get('ref')))?Number(q.get('ref')):2017
   split=Number(q.get('split'))>=5&&Number(q.get('split'))<=95?Number(q.get('split')):50
   run=archive[Number(q.get('run'))]?Number(q.get('run')):activeRun()
   wipe=false
   beforeCompare=null
   if(ref===year)ref=year===2017?2018:year-1
   const read=(key,options,fallback)=>q.has(key)&&options.includes(Number(q.get(key)))?Number(q.get(key)):fallback
   const target=Number(q.get('page'))
   if(target===15)patternYear=read('period',allYears.slice(1),2023)
   if(target===16){
     factorYear=read('base',[2020,2021],2020)
     strata=read('strata',[3,4,5],4)
   }
   if(target===17)neigh=read('k',[4,6,8],4)
   if(target===18){
     allocation=read('allocation',[0,1],0)
     horizon=read('target',[2025,2030,2035,2040],2030)
     rate=read('rate',Array.from({length:17},(_,i)=>i/2-3),1)
   }
   if(target===19){
     ruleY=read('interval',allYears.slice(1),2022)
     limit=read('threshold',Array.from({length:51},(_,i)=>i*5),100)
   }
   if(target===23)prior=read('prior',runs.map((_,i)=>i+1),run===4?3:4)
   if($('#modal').open)closePop()
   if(target===1 || destinations[target]){
     openF(0)
     if(target===1)atlasBridge.account()
     else atlasBridge.navigate(destinations[target])
   }else openF(sets.flat().includes(target)?target:0)
 },
 search,
 credits,
 dispose() {
   stopAtlas()
   clearOverviewChart()
   geoView?.dispose()
   geoView=null
   document.removeEventListener('keydown',atlasEscape)
   atlasRoot=atlasBridge=null
   expanded=wipe=false
   beforeCompare=pairedCode=null
   chartMode=kind=source=filter=topic=role=0
   prior=4
   neigh=4
   limit=100
   byShift=false
   labels=relief=true
   compareCounty='500116'
   kindYear=2020
   ruleY=2022
   patternYear=2023
   factorYear=2020
   strata=4
   horizon=2030
   rate=1
   allocation=0
   historyQA=[]
   composeText=''
   notes=[]
   notebooks.clear()
   zoom=1
   dx=dy=angle=0
   searchTerm=''
   for(const key of Object.keys(edits))delete edits[key]
 }
}
